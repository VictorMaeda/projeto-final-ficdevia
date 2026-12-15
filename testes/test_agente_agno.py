"""Loop Agno real com transporte OpenAI simulado e permissões reais de ferramentas."""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import pytest
from agno.models.openai import OpenAIChat
from openai import OpenAI
from sqlalchemy import func, select

from backend.agente.adaptador_rf05 import AdaptadorRecuperacaoRF05
from backend.agente.contratos import ConsultaDocumental, Evidencia, FerramentasPortal, ResultadoAgente
from backend.agente.coordenador import (
    CoordenadorAgno,
    ORIENTACAO_FORA_DE_ESCOPO,
    ORIENTACAO_REVISAO,
    VERSAO_PROMPT,
)
from backend.agente.ferramentas import criar_ferramentas
from backend.agente.fontes_banco import catalogo_do_banco, servicos_do_banco, RecuperadorPostgresSilo
from backend.banco.modelos import EventoAuditoria, MensagemChat, Solicitacao, Usuario
from backend.servicos.autenticacao import criar_usuario
from engenharia_dados.banco.modelos_dados import DimServicoSeduc
from engenharia_dados.storage.silo_cliente import ClienteSilo
from testes.test_integracao_web_dados import _criar_cliente


def ferramentas_exemplo():
    return FerramentasPortal(
        catalogo=lambda termo: [Evidencia(id="SERVICO-SED01", title="Ficha de matrícula", content="Procure a unidade escolar.", url="#/servicos")],
        protocolo=lambda numero: {"autorizado": False},
        indicadores=lambda: {"autorizado": False},
    )


def modelo_simulado(*, referencias=None, ferramenta="consultar_servicos", argumentos=None):
    requests = []
    def responder(request):
        payload = json.loads(request.content)
        requests.append(payload)
        if len(requests) == 1:
            message = {"role": "assistant", "content": None, "tool_calls": [{
                "id": "call-1", "type": "function", "function": {
                    "name": ferramenta, "arguments": json.dumps(argumentos or {"termo": "matrícula"})}}]}
            finish = "tool_calls"
        else:
            message = {"role": "assistant", "content": json.dumps({
                "texto": "Procure a unidade escolar para seguir com o atendimento.",
                "referencias": referencias if referencias is not None else ["SERVICO-SED01"],
                "necessita_revisao": False})}
            finish = "stop"
        return httpx.Response(200, json={"id": "chatcmpl-teste", "object": "chat.completion",
            "created": 1, "model": "gpt-4o-mini", "choices": [{"index": 0, "message": message, "finish_reason": finish}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20}})
    client = OpenAI(api_key="chave-ficticia", http_client=httpx.Client(transport=httpx.MockTransport(responder)))
    return OpenAIChat(id="gpt-4o-mini", client=client, max_retries=0), requests, client


def test_agno_executa_ferramenta_e_valida_fontes_sem_rede():
    model, requests, client = modelo_simulado()
    try:
        agent = CoordenadorAgno(ferramentas_exemplo(), modelo="gpt-4o-mini", chave="", model=model)
        resultado = agent.responder("Como solicitar matrícula?", [])
        assert resultado.texto.startswith("Procure")
        assert resultado.ferramentas == ["consultar_servicos"]
        assert resultado.fontes == [{"id": "SERVICO-SED01", "title": "Ficha de matrícula", "url": "#/servicos"}]
        assert len(requests) == 2
        assert any(message['role'] == 'tool' for message in requests[1]['messages'])
        assert requests[0]['tools']
    finally:
        client.close()


def test_citacao_inventada_bloqueia_resposta_do_modelo():
    model, _, client = modelo_simulado(referencias=["NORMA-INVENTADA"])
    try:
        agent = CoordenadorAgno(ferramentas_exemplo(), modelo="gpt-4o-mini", chave="", model=model)
        resposta = agent.responder("matrícula", [])
        assert resposta.texto == ORIENTACAO_REVISAO
        assert resposta.revisao_necessaria and not resposta.fontes
    finally:
        client.close()


def test_ferramenta_documental_nao_expoe_candidatas_pendentes_de_revisao():
    class Recuperador:
        def buscar(self, pergunta, servico=None):
            return ConsultaDocumental(estado="revisao_necessaria", evidencias=[
                Evidencia(id="CANDIDATA", title="Não aprovada", content="Conteúdo pendente de revisão.")])
    ferramentas = ferramentas_exemplo()
    ferramentas.recuperador = Recuperador()
    model, requests, client = modelo_simulado(referencias=["CANDIDATA"], ferramenta="recuperar_documentos", argumentos={"pergunta": "norma", "servico": "SED01"})
    try:
        resposta = CoordenadorAgno(ferramentas, modelo="gpt-4o-mini", chave="", model=model).responder("norma", [])
        assert resposta.revisao_necessaria
        assert resposta.fontes == []
        tool = next(m for m in requests[1]['messages'] if m['role'] == 'tool')
        assert "Conteúdo pendente" not in tool['content']
    finally:
        client.close()


def test_chat_sem_chave_informa_indisponibilidade_e_registra_auditoria(tmp_path):
    client, _ = _criar_cliente(tmp_path)
    client.app.state.config_dados.openai_api_key = None
    with client:
        assert client.post('/api/auth/login', json={'email': 'cidadao@demo.local', 'password': 'demo1234'}).status_code == 200
        result = client.post('/api/chat/mensagens', json={'message': 'Como faço matrícula?'})
        assert result.status_code == 503
        assert result.json()['mode'] == 'indisponivel'
        with client.app.state.session_factory() as session:
            event = session.scalar(select(EventoAuditoria).where(EventoAuditoria.etapa == 'agente_chat'))
            assert event.status == 'falha'
            assert event.erro == 'agente_indisponivel'
            assert session.scalar(select(func.count(MensagemChat.id))) == 2


def test_mesmo_agente_nao_recebe_permissoes_de_outro_perfil(tmp_path):
    client, _ = _criar_cliente(tmp_path)
    calls = []
    class CoordenadorTeste:
        def __init__(self, tools):
            self.tools = tools
        def responder(self, message, history):
            calls.append((message, history, self.tools.indicadores()))
            return ResultadoAgente(texto="Orientação do agente.", modelo="modelo-teste", versao_prompt=VERSAO_PROMPT)
    client.app.state.agente_factory = CoordenadorTeste
    with client:
        for email, permitido in [('cidadao@demo.local', False), ('servidor@demo.local', True), ('admin@demo.local', True)]:
            assert client.post('/api/auth/login', json={'email': email, 'password': 'demo1234'}).status_code == 200
            response = client.post('/api/chat/mensagens', json={'message': 'Mostre os indicadores'})
            assert response.status_code == 200
            assert response.json()['mode'] == 'agno'
            assert calls[-1][2]['autorizado'] is permitido
            assert calls[-1][1] == []  # Histórico de outra conta não é repassado.
        # Agora a segunda mensagem do mesmo usuário recebe apenas sua conversa.
        assert client.post('/api/chat/mensagens', json={'message': 'Explique melhor'}).status_code == 200
        assert len(calls[-1][1]) == 2


def test_ferramenta_de_protocolo_isola_cidadaos_e_omite_dados_pessoais(tmp_path):
    client, _ = _criar_cliente(tmp_path)
    with client:
        with client.app.state.session_factory.begin() as session:
            owner = session.scalar(select(Usuario).where(Usuario.email == 'cidadao@demo.local'))
            other = criar_usuario(session, nome='Outra pessoa', email='outra@teste.local', senha='senha1234', perfil='cidadao')
            session.add(Solicitacao(protocolo='SEDUC-2026-TESTE', solicitante_id=owner.solicitante_id,
                texto_solicitacao='Descrição privada que não deve sair na ferramenta.'))
            session.flush()
            tools = criar_ferramentas(session, other, calcular_indicadores=lambda s: {})
            assert tools.protocolo('SEDUC-2026-TESTE') == {'autorizado': False}
            owner_tools = criar_ferramentas(session, owner, calcular_indicadores=lambda s: {})
            response = owner_tools.protocolo('SEDUC-2026-TESTE')
            assert response['autorizado'] is True
            assert 'Descrição privada' not in json.dumps(response)
            assert 'email' not in response and 'nome' not in response


def test_chat_encadeia_agno_e_persiste_modelo_fontes_e_auditoria(tmp_path):
    client, _ = _criar_cliente(tmp_path)
    engine = client.app.state.engine
    engine.update_execution_options(schema_translate_map={'analytics_gold': None})
    DimServicoSeduc.__table__.create(engine, checkfirst=True)
    with client.app.state.session_factory.begin() as session:
        session.add(DimServicoSeduc(codigo='SED01', nome='Matrícula',
            descricao='Informação efetivamente cadastrada no SQL do teste.', publico_alvo='Estudantes'))
    model, requests, openai_client = modelo_simulado()
    client.app.state.agente_factory = lambda tools: CoordenadorAgno(tools, modelo='gpt-4o-mini', chave='', model=model)
    try:
        with client:
            client.post('/api/auth/login', json={'email': 'cidadao@demo.local', 'password': 'demo1234'})
            response = client.post('/api/chat/mensagens', json={'message': 'Como solicitar matrícula?'})
            assert response.status_code == 200
            assert response.json()['mode'] == 'agno'
            assert response.json()['sources'][0]['id'] == 'SERVICO-SED01'
            assert len(requests) == 2
            with client.app.state.session_factory() as session:
                event = session.scalar(select(EventoAuditoria).where(EventoAuditoria.etapa == 'agente_chat'))
                assert event.status == 'concluida'
                assert event.detalhes['ferramentas'] == ['consultar_servicos']
                answer = session.scalar(select(MensagemChat).where(MensagemChat.papel == 'assistente'))
                assert answer.modelo == 'gpt-4o-mini'
                assert answer.versao_prompt == VERSAO_PROMPT
                assert answer.fontes[0]['id'] == 'SERVICO-SED01'
    finally:
        openai_client.close()


def test_catalogo_ausente_nao_recupera_fichas_locais(tmp_path):
    client, _ = _criar_cliente(tmp_path)
    with client:
        with client.app.state.session_factory() as session:
            assert catalogo_do_banco(session, 'matrícula') == []
            assert servicos_do_banco(session) == []
        assert client.get('/api/servicos').json()['items'] == []


def test_servicos_refletem_apenas_registros_do_banco(tmp_path):
    client, _ = _criar_cliente(tmp_path)
    engine = client.app.state.engine
    engine.update_execution_options(schema_translate_map={'analytics_gold': None})
    DimServicoSeduc.__table__.create(engine, checkfirst=True)
    with client:
        with client.app.state.session_factory.begin() as session:
            session.add(DimServicoSeduc(codigo='SED01', nome='Matrícula cadastrada no banco',
                descricao='Descrição exclusiva desta base.', publico_alvo='Estudantes'))
        items = client.get('/api/servicos').json()['items']
        assert len(items) == 1
        assert items[0]['title'] == 'Matrícula cadastrada no banco'
        assert items[0]['description'] == 'Descrição exclusiva desta base.'
        assert items[0]['guidance'] == ''
        assert items[0]['documents'] == []
        with client.app.state.session_factory() as session:
            evidence = catalogo_do_banco(session, 'matricula')
            assert len(evidence) == 1
            assert 'Descrição exclusiva desta base.' in evidence[0].content
        with client.app.state.session_factory.begin() as session:
            session.get(DimServicoSeduc, 'SED01').descricao = 'Conteúdo atualizado diretamente na base.'
        assert client.get('/api/servicos').json()['items'][0]['description'] == 'Conteúdo atualizado diretamente na base.'


def test_recuperacao_nao_tem_implementacao_local_como_fallback(tmp_path):
    client, _ = _criar_cliente(tmp_path)
    with client:
        adapter = client.app.state.recuperador_documental
        assert isinstance(adapter, AdaptadorRecuperacaoRF05)
        assert adapter.buscar('matrícula').estado == 'indisponivel'


@pytest.mark.parametrize('validacao,estado', [
    (True, 'evidencia'), (False, 'revisao_necessaria'),
    (RuntimeError('armazenamento fora do ar'), 'indisponivel'),
])
def test_recuperacao_so_expoe_trecho_apos_conferir_original(monkeypatch, validacao, estado):
    engine = MagicMock()
    engine.dialect.name = 'postgresql'
    connection = engine.begin.return_value.__enter__.return_value
    connection.execute.return_value.mappings.return_value.all.return_value = [{
        'id': 12, 'identificador': 'DOC-01', 'titulo': 'Documento cadastrado',
        'conteudo': 'Conteúdo presente no SQL.', 'versao_documento': 2,
        'caminho_silo': 's3a://bronze/acervo/documento.pdf', 'sha256': 'a' * 64,
        'tamanho_bytes': 25,
    }]
    monkeypatch.setattr('backend.agente.fontes_banco.inspect', lambda conn: SimpleNamespace(has_table=lambda *a, **kw: True))
    storage = MagicMock()
    if isinstance(validacao, Exception):
        storage.validar_objeto.side_effect = validacao
    else:
        storage.validar_objeto.return_value = validacao
    result = RecuperadorPostgresSilo(engine, storage, ('bronze',)).buscar('matrícula', 'SED01')
    assert result.estado == estado
    storage.validar_objeto.assert_called_once_with('bronze', 'acervo/documento.pdf', sha256='a' * 64, tamanho_bytes=25)
    if estado == 'evidencia':
        assert result.evidencias[0].content == 'Conteúdo presente no SQL.'
        assert result.evidencias[0].url == '/api/acervo/DOC-01/documento'
    else:
        assert result.evidencias == []


def test_silo_confere_tamanho_e_hash_dos_metadados():
    storage = ClienteSilo.__new__(ClienteSilo)
    storage._s3 = MagicMock()
    storage._s3.head_object.return_value = {'ContentLength': 25, 'Metadata': {'sha256': 'a' * 64}}
    assert storage.validar_objeto('bronze', 'doc.pdf', sha256='a' * 64, tamanho_bytes=25)
    assert not storage.validar_objeto('bronze', 'doc.pdf', sha256='b' * 64, tamanho_bytes=25)
    assert not storage.validar_objeto('bronze', 'doc.pdf', sha256='a' * 64, tamanho_bytes=26)


def test_catalogo_ignora_stopwords_e_nao_retorna_servicos_para_assunto_fora_de_contexto(tmp_path):
    client, _ = _criar_cliente(tmp_path)
    engine = client.app.state.engine
    engine.update_execution_options(schema_translate_map={'analytics_gold': None})
    DimServicoSeduc.__table__.create(engine, checkfirst=True)
    with client.app.state.session_factory.begin() as session:
        session.add(DimServicoSeduc(
            codigo='SED01',
            nome='Matrícula escolar',
            descricao='Como realizar matrícula de estudantes para a rede estadual.',
            publico_alvo='Estudantes e responsáveis',
        ))
    with client.app.state.session_factory() as session:
        assert catalogo_do_banco(session, 'como fazer receita de bolo para cafe') == []
        assert catalogo_do_banco(session, 'de para com') == []
        assert len(catalogo_do_banco(session, 'matricula escolar')) == 1
        assert len(catalogo_do_banco(session, 'listar servicos')) == 1


def test_agente_bloqueia_resposta_quando_modelo_marca_fora_de_escopo():
    def responder(request):
        message = {"role": "assistant", "content": json.dumps({
            "texto": "Aqui vai uma receita de bolo de chocolate...",
            "referencias": ["SERVICO-SED01"],
            "necessita_revisao": False,
            "fora_de_escopo": True,
        })}
        return httpx.Response(200, json={"id": "chatcmpl-escopo", "object": "chat.completion",
            "created": 1, "model": "gpt-4o-mini", "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20}})
    http_client = OpenAI(api_key="chave-ficticia", http_client=httpx.Client(transport=httpx.MockTransport(responder)))
    model = OpenAIChat(id="gpt-4o-mini", client=http_client, max_retries=0)
    try:
        resultado = CoordenadorAgno(ferramentas_exemplo(), modelo="gpt-4o-mini", chave="", model=model).responder(
            "Como fazer receita de bolo?", []
        )
        assert resultado.texto == ORIENTACAO_FORA_DE_ESCOPO
        assert resultado.fontes == []
        assert resultado.revisao_necessaria is False
    finally:
        http_client.close()

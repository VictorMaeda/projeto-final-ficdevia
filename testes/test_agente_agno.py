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


def test_chat_orienta_eja_documentos_e_vagas_sem_chamar_modelo(tmp_path):
    client, _ = _criar_cliente(tmp_path)
    model = MagicMock()
    client.app.state.agente_factory = lambda ferramentas: CoordenadorAgno(
        ferramentas, modelo="teste", chave="", model=model,
    )
    with client:
        login = client.post("/api/auth/login", json={
            "email": "cidadao@demo.local", "password": "demo1234",
        })
        assert login.status_code == 200

        def perguntar(mensagem):
            resposta = client.post("/api/chat/mensagens", json={"message": mensagem})
            assert resposta.status_code == 200
            dados = resposta.json()
            assert dados["mode"] == "orientacao" and not dados["escalated"]
            return dados

        eja = perguntar("Quero saber sobre a EJA.")
        assert "Educação de Jovens e Adultos" in eja["text"]
        docs = perguntar("Quais documentos devo apresentar?")
        assert "EJA" in docs["text"] and "certificação" in docs["text"]
        assert "CPF" not in docs["text"]
        vagas = perguntar("quero saber quais escolas tem vaga para o 4 ano")
        assert "Em qual município" in vagas["text"]
        assert vagas["sources"][0]["url"].endswith("/hwmconsultavagas.aspx")
        with client.app.state.session_factory() as session:
            eventos = session.scalars(select(EventoAuditoria).where(
                EventoAuditoria.etapa == "agente_chat",
            )).all()
            assert len(eventos) == 3
            assert all(ev.modelo is None and ev.ferramenta == "orientacao_chat" for ev in eventos)
    assert not model.mock_calls


def test_busca_vazia_nao_descarta_evidencia_da_segunda_tentativa(monkeypatch):
    class Recuperador:
        def __init__(self):
            self.servicos = []

        def buscar(self, pergunta, servico):
            self.servicos.append(servico)
            if len(self.servicos) == 1:
                return ConsultaDocumental(estado="ausente")
            return ConsultaDocumental(estado="evidencia", evidencias=[
                Evidencia(id="NORMA-EJA", title="Norma da EJA", content="Orientação de matrícula."),
            ])

    recuperador = Recuperador()
    ferramentas = ferramentas_exemplo()
    ferramentas.recuperador = recuperador

    class AgenteTeste:
        def __init__(self, *, tools, **kwargs):
            self.recuperar = next(tool for tool in tools if tool.__name__ == "recuperar_documentos")

        def run(self, entrada):
            self.recuperar("matrícula", "SED01")
            self.recuperar("requisitos para ingressar na EJA")
            return SimpleNamespace(content={"texto": "Consulte a norma da EJA.",
                                            "referencias": ["NORMA-EJA"], "necessita_revisao": False})

    monkeypatch.setattr("backend.agente.coordenador.Agent", AgenteTeste)
    agente = CoordenadorAgno(ferramentas, modelo="teste", chave="", model=object())
    resposta = agente.responder("matrícula no ensino médio", [
        {"papel": "usuario", "conteudo": "Quero saber sobre a EJA."},
        {"papel": "assistente", "conteudo": "Você quer matrícula ou certificação?"},
        {"papel": "usuario", "conteudo": "Quais documentos devo apresentar?"},
    ])
    assert recuperador.servicos == ["SED08", "SED08"]
    assert not resposta.revisao_necessaria
    assert [fonte["id"] for fonte in resposta.fontes] == ["NORMA-EJA"]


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
        with client.app.state.session_factory.begin() as session:
            registro = session.get(DimServicoSeduc, 'SED01')
            registro.nome = 'Matricula escolar'
            registro.publico_alvo = 'Estudantes e responsaveis legais'
        item = client.get('/api/servicos').json()['items'][0]
        assert item['title'] == 'Matrícula escolar'
        assert item['audience'] == 'Estudantes e responsáveis legais'
        assert item['description'] == 'Conteúdo atualizado diretamente na base.'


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


@pytest.mark.parametrize("pergunta", [
    "Consegue me dizer quais escolas tem vagas pro meu filho estudar?",
    "Oi, tô procurando uma vaga na escola pra minha filha!",
    "Quais escolas têm vagas?",
    "Tem vaga para o 4º ano?",
])
def test_vagas_em_linguagem_natural(pergunta):
    agente = CoordenadorAgno(ferramentas_exemplo(), modelo="teste", chave="", model=object())
    resposta = agente.responder(pergunta, [])
    assert "município" in resposta.texto
    assert not resposta.revisao_necessaria and resposta.modelo is None
    assert resposta.fontes[0]["id"] == "WEB_SED07_01"


def test_chat_vagas_consulta_censo_e_mantem_contexto_sem_garantir_disponibilidade(tmp_path):
    from engenharia_dados.banco.modelos_dados import DimEscolaMt

    client, _ = _criar_cliente(tmp_path)
    engine = client.app.state.engine
    engine.update_execution_options(schema_translate_map={"analytics_gold": None})
    DimEscolaMt.__table__.create(engine, checkfirst=True)
    with client.app.state.session_factory.begin() as session:
        for i, (cidade, situacao, ciclo) in enumerate([
            ("Cuiabá", "1", "Iniciais"), ("Cuiabá", "1", "Finais"),
            ("Cuiabá", "3", "Iniciais"), ("Sinop", "1", "Iniciais"),
        ]):
            session.add(DimEscolaMt(
                co_entidade=str(i), no_entidade=f"Escola {i}", no_municipio=cidade,
                co_municipio="1", dependencia_adm="Estadual", situacao_funcionamento=situacao,
                etapas_ofertadas=[f"Ensino Fundamental - Anos {ciclo}"], ano_censo=2025,
            ))
    client.app.state.agente_factory = lambda ferramentas: CoordenadorAgno(
        ferramentas, modelo="teste", chave="", model=object(),
    )
    with client:
        client.post("/api/auth/login", json={"email": "cidadao@demo.local", "password": "demo1234"})

        def enviar(mensagem):
            response = client.post("/api/chat/mensagens", json={"message": mensagem})
            assert response.status_code == 200
            data = response.json()
            assert data["mode"] == "orientacao" and not data["escalated"]
            return data

        assert "Estou por aqui" in enviar("teste")["text"]
        inicio = enviar("Consegue me dizer quais escolas tem vagas pro meu filho estudar?")
        assert "município" in inicio["text"] and "série" in inicio["text"]
        assert "Cuiabá" in enviar("cuiaba")["text"]
        resposta = enviar("4º ano")
        assert "Escola 0" in resposta["text"] and "4º ano" in resposta["text"]
        assert all(f"Escola {i}" not in resposta["text"] for i in (1, 2, 3))
        assert "não informa vagas" in resposta["text"]
        assert "municipio=Cuiab%C3%A1" in resposta["sources"][1]["url"]
        lista = client.get("/api/escolas?" + resposta["sources"][1]["url"].split("?")[1])
        assert lista.status_code == 200
        assert lista.json()["items"][0]["name"] == "Escola 0"
        assert "Escola 3" in enviar("E em Sinop?")["text"]
        assert "Escola 1" in enviar("quais escolas têm vagas pro sétimo ano em Cuiabá?")["text"]
        assert "EJA" in enviar("Quero saber sobre a EJA")["text"]


def test_pedido_de_esclarecimento_sem_fonte_nao_publica_texto_livre(monkeypatch):
    class AgenteTeste:
        def __init__(self, **kwargs):
            pass

        def run(self, entrada):
            return SimpleNamespace(content={"texto": "Há 10 vagas confirmadas.",
                                            "referencias": [], "esclarecimento": "vagas"})

    monkeypatch.setattr("backend.agente.coordenador.Agent", AgenteTeste)
    agente = CoordenadorAgno(ferramentas_exemplo(), modelo="teste", chave="", model=object())
    resposta = agente.responder("Onde ainda consigo uma vaga?", [])
    assert "10 vagas" not in resposta.texto
    assert "município" in resposta.texto
    assert not resposta.revisao_necessaria and resposta.modelo == "teste"


@pytest.mark.parametrize("mensagem", [
    "Quais escolas têm vagas de emprego para professor?",
    "teste de programação em Python",
    "está sendo usado a key?",
])
def test_orientacao_nao_intercepta_outros_assuntos(mensagem):
    from backend.agente.orientacao_chat import orientar_chat

    assert orientar_chat(mensagem, [], VERSAO_PROMPT, ferramentas_exemplo()) is None


def test_chat_esclarece_protocolo_sem_numero_e_solicita_complementacao(tmp_path):
    from backend.banco.modelos import Pendencia

    client, _ = _criar_cliente(tmp_path)
    with client:
        assert client.post('/api/auth/login', json={'email': 'cidadao@demo.local', 'password': 'demo1234'}).status_code == 200
        # 1. Nenhuma solicitacao ainda
        r0 = client.post('/api/chat/mensagens', json={'message': 'quero saber oq houve com esssa solicitacao'})
        assert r0.status_code == 200
        assert 'assistente virtual' in r0.json()['text'].lower()
        assert 'não encontrei solicitações' in r0.json()['text'].lower()

        # 2. Uma solicitacao aguardando complementacao -> lista pendencia e link
        with client.app.state.session_factory.begin() as session:
            owner = session.scalar(select(Usuario).where(Usuario.email == 'cidadao@demo.local'))
            sol1 = Solicitacao(
                protocolo='SEDUC-2026-000101-AAAA',
                solicitante_id=owner.solicitante_id,
                categoria='SED01',
                situacao='aguardando_complementacao',
                texto_solicitacao='Texto privado do cidadao.',
            )
            session.add(sol1)
            session.flush()
            session.add(Pendencia(solicitacao_id=sol1.id, descricao='Confirme o turno desejado.'))

        r1 = client.post('/api/chat/mensagens', json={'message': 'o que houve com essa solicitação?'})
        assert r1.status_code == 200
        body1 = r1.json()
        assert 'SEDUC-2026-000101-AAAA' in body1['text']
        assert 'Confirme o turno desejado.' in body1['text']
        assert 'Texto privado' not in body1['text']
        assert any(s['url'].startswith('#/solicitacao/') for s in body1['sources'])

        # 3. Duas solicitacoes -> pergunta de qual protocolo se trata
        with client.app.state.session_factory.begin() as session:
            owner = session.scalar(select(Usuario).where(Usuario.email == 'cidadao@demo.local'))
            sol2 = Solicitacao(
                protocolo='SEDUC-2026-000102-BBBB',
                solicitante_id=owner.solicitante_id,
                categoria='SED04',
                situacao='respondida',
            )
            session.add(sol2)

        r2 = client.post('/api/chat/mensagens', json={'message': 'quero saber oq houve com esssa solicitacao'})
        assert r2.status_code == 200
        body2 = r2.json()
        assert 'de qual delas' in body2['text'].lower()
        assert 'SEDUC-2026-000101-AAAA' in body2['text']
        assert 'SEDUC-2026-000102-BBBB' in body2['text']
        assert len(body2['sources']) == 2

        # 4. Outro cidadao nao ve protocolos do primeiro
        with client.app.state.session_factory.begin() as session:
            criar_usuario(session, nome='Outro Cidadao', email='outro2@teste.local', senha='senha1234', perfil='cidadao')
        client.post('/api/auth/logout')
        assert client.post('/api/auth/login', json={'email': 'outro2@teste.local', 'password': 'senha1234'}).status_code == 200
        r3 = client.post('/api/chat/mensagens', json={'message': 'quero saber oq houve com esssa solicitacao'})
        assert r3.status_code == 200
        assert 'SEDUC-2026-000101-AAAA' not in r3.json()['text']


def test_sinonimos_e_erros_digitacao_no_catalogo_chat_e_rag(tmp_path, monkeypatch):
    from backend.agente.orientacao_chat import orientar_chat, servico_do_chat
    from backend.dominio.seduc.servicos import CATALOGO_SERVICOS_SEDUC, expandir_consulta_seduc

    client, _ = _criar_cliente(tmp_path)
    engine = client.app.state.engine
    engine.update_execution_options(schema_translate_map={'analytics_gold': None})
    DimServicoSeduc.__table__.create(engine, checkfirst=True)
    with client:
        with client.app.state.session_factory.begin() as session:
            for item in CATALOGO_SERVICOS_SEDUC:
                session.add(DimServicoSeduc(**item))

        with client.app.state.session_factory() as session:
            assert catalogo_do_banco(session, 'diploma')[0].id == 'SERVICO-SED05'
            assert catalogo_do_banco(session, 'atestado de conclusao')[0].id == 'SERVICO-SED05'
            assert catalogo_do_banco(session, 'certificado de conslusao')[0].id == 'SERVICO-SED05'
            assert catalogo_do_banco(session, 'atestado de escolaridade')[0].id == 'SERVICO-SED06'
            assert catalogo_do_banco(session, 'boletim')[0].id == 'SERVICO-SED04'
            assert catalogo_do_banco(session, 'supletivo')[0].id == 'SERVICO-SED08'
            assert catalogo_do_banco(session, 'aee')[0].id == 'SERVICO-SED09'

        # Expansao para RAG corrige typos e adiciona nome oficial do servico
        expandida = expandir_consulta_seduc('quero meu diploma de conslusao')
        assert 'conclusao' in expandida
        assert 'Certificado de conclusão' in expandida

        # Contexto e continuacao de chat reconhecem sinonimos
        assert servico_do_chat('preciso do meu diploma', []) == 'SED05'
        assert servico_do_chat('certificado de conslusao', []) == 'SED05'
        hist = [{'papel': 'usuario', 'conteudo': 'Quero meu diploma'}]
        assert orientar_chat('Quais os documentos?', hist, VERSAO_PROMPT, ferramentas_exemplo()) is None
        assert servico_do_chat('Quais os documentos?', hist) == 'SED05'

        # Coordenador envia consulta expandida com sinonimo/typo ao recuperador
        chamadas_busca = []

        class Recuperador:
            def buscar(self, pergunta, servico=None):
                chamadas_busca.append((pergunta, servico))
                return ConsultaDocumental(
                    estado='evidencia',
                    evidencias=[Evidencia(id='DOC-DIP', title='Certificado', content='Norma de emissão.')],
                )

        ferramentas = ferramentas_exemplo()
        ferramentas.recuperador = Recuperador()

        class AgenteTeste:
            def __init__(self, *, tools, **kwargs):
                self.recuperar = next(t for t in tools if t.__name__ == 'recuperar_documentos')

            def run(self, entrada):
                self.recuperar('como tirar meu diploma?')
                self.recuperar('certificado de conslusao')
                return SimpleNamespace(
                    content={'texto': 'Consulte a norma de certificado.', 'referencias': ['DOC-DIP'], 'necessita_revisao': False}
                )

        monkeypatch.setattr('backend.agente.coordenador.Agent', AgenteTeste)
        agente = CoordenadorAgno(ferramentas, modelo='teste', chave='', model=object())
        resp = agente.responder('como tirar meu diploma?', [])
        assert chamadas_busca[0][1] == 'SED05'
        assert 'Certificado de conclusão' in chamadas_busca[0][0]
        assert 'conclusao' in chamadas_busca[1][0]
        assert resp.fontes[0]['id'] == 'DOC-DIP'

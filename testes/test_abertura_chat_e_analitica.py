# Testes do agente de abertura guiada por chat e do acesso da minuta individual ao analytics_gold
import json
from unittest.mock import Mock, patch

import httpx
from openai import OpenAI
from sqlalchemy import select

from backend.agente.abertura_atendimento import AgenteAberturaAtendimento
from backend.agente.contratos import ConsultaDocumental
from backend.banco.modelos import EventoAuditoria, Solicitacao
from backend.servicos.minuta_individual import (
    ProvedorOpenAIAnaliticoSQL,
    precisa_consulta_analitica,
)
from testes.test_integracao_web_dados import _criar_cliente


def test_abertura_protocolo_cumpre_fases_obrigatorias_antes_de_enviar() -> None:
    agente = AgenteAberturaAtendimento()

    p0 = agente.avancar("Quero fazer matrícula escolar.", usuario_nome="Leonardo")
    assert p0.draft_state.service_id == "SED01"
    assert p0.draft_state.fase_atual == "servico_e_objetivo"
    assert not p0.draft_state.pronto_para_enviar

    p1 = agente.avancar(
        "Registro de pedido",
        historico=[{"role": "user", "text": "Quero fazer matrícula escolar."}],
        rascunho=p0.draft_state,
        usuario_nome="Leonardo",
    )
    assert p1.draft_state.purpose == "Registro de pedido"
    assert p1.draft_state.fase_atual == "beneficiario"
    assert not p1.draft_state.pronto_para_enviar

    p2 = agente.avancar(
        "Para meu filho Lucas Silva, sou Mãe / pai.",
        historico=[{"role": "user", "text": "Quero fazer matrícula escolar."}],
        rascunho=p1.draft_state,
        usuario_nome="Leonardo",
    )
    assert p2.draft_state.beneficiary == "other"
    assert p2.draft_state.student == "Lucas Silva"
    assert p2.draft_state.relationship == "Mãe / pai"
    assert p2.draft_state.fase_atual == "dados_obrigatorios"
    assert "Município" in p2.draft_state.campos_faltantes
    assert not p2.draft_state.pronto_para_enviar

    p3 = agente.avancar(
        "Em Cuiabá, ano letivo 2027, Ensino Médio, Novo na rede.",
        historico=[],
        rascunho=p2.draft_state,
        usuario_nome="Leonardo",
    )
    # Mesmo com campos obrigatorios preenchidos, pergunta contexto antes de liberar envio
    assert p3.draft_state.fase_atual == "esclarecimento_contexto"
    assert not p3.draft_state.pronto_para_enviar

    p4 = agente.avancar(
        "Ele precisa de vaga no turno noturno e gostaria de saber prazos na região central.",
        historico=[],
        rascunho=p3.draft_state,
        usuario_nome="Leonardo",
    )
    assert p4.draft_state.fase_atual == "confirmacao_envio"
    assert p4.draft_state.pronto_para_enviar
    assert all(f.status == "concluida" for f in p4.draft_state.fases[:-1])


def test_abertura_com_ia_bloqueia_envio_prematuro_e_mascara_pii() -> None:
    provedor = Mock()
    provedor.conduzir.return_value = {
        "service_id": "SED08",
        "purpose": "Orientação",
        "beneficiary": "self",
        "student": "Leonardo",
        "relationship": "Próprio estudante",
        "fields": {"objetivo": "Estudar na EJA", "etapa": "EJA Médio"},
        "description": "Quero estudar na EJA Médio.",
        "contexto_suficiente": True,
        "resposta_assistente": "Resumo pronto para envio.",
    }
    agente = AgenteAberturaAtendimento(provedor=provedor)
    res = agente.avancar(
        "Quero estudar na EJA Médio, meu CPF é 123.456.789-01.",
        usuario_nome="Leonardo",
    )
    payload_ia = provedor.conduzir.call_args.args[0]
    assert "123.456.789-01" not in json.dumps(payload_ia, ensure_ascii=False)
    # SED08 exige 'municipio'; o backend nao permite pular a fase de dados_obrigatorios
    assert res.draft_state.fase_atual == "dados_obrigatorios"
    assert "Município" in res.draft_state.campos_faltantes
    assert not res.draft_state.pronto_para_enviar


def test_endpoint_assistente_abertura_e_criacao_via_web_chat(tmp_path) -> None:
    client, _ = _criar_cliente(tmp_path)
    provedor = Mock()
    provedor.conduzir.return_value = {
        "service_id": "SED08",
        "purpose": "Orientação",
        "beneficiary": "self",
        "student": "Cidadao Demo",
        "relationship": "Próprio estudante",
        "fields": {"objetivo": "Estudar na EJA", "municipio": "Cuiabá", "etapa": "EJA Médio"},
        "description": "Gostaria de saber as escolas que oferecem EJA de nível médio.",
        "contexto_suficiente": True,
        "resposta_assistente": "Tudo pronto. Confirme o resumo para protocolar.",
    }
    client.app.state.agente_abertura_factory = lambda: AgenteAberturaAtendimento(provedor=provedor)

    with client:
        assert (
            client.post(
                "/api/auth/login",
                json={"email": "cidadao@demo.local", "password": "demo1234"},
            ).status_code
            == 200
        )
        triagem = client.post(
            "/api/solicitacoes/assistente",
            json={
                "message": "Quero escolas com EJA médio em Cuiabá.",
                "history": [],
                "draft": {},
            },
        )
        assert triagem.status_code == 200
        dados = triagem.json()
        assert dados["mode"] == "agno"
        assert dados["draft_state"]["pronto_para_enviar"] is True

        criacao = client.post(
            "/api/solicitacoes",
            json={
                "service_id": dados["draft_state"]["service_id"],
                "purpose": dados["draft_state"]["purpose"],
                "description": dados["draft_state"]["description"],
                "student": dados["draft_state"]["student"],
                "relationship": dados["draft_state"]["relationship"],
                "fields": dados["draft_state"]["fields"],
                "source": "web_chat",
            },
        )
        assert criacao.status_code == 201
        sol_id = criacao.json()["id"]

        with client.app.state.session_factory() as sessao:
            sol = sessao.get(Solicitacao, sol_id)
            assert sol is not None and sol.canal_origem == "web_chat"
            evento = sessao.scalar(
                select(EventoAuditoria).where(EventoAuditoria.etapa == "abertura_chat")
            )
            assert evento is not None and evento.status == "concluida"


def test_minuta_individual_consulta_analytics_gold_para_eja_e_ideb(tmp_path) -> None:
    assert precisa_consulta_analitica(
        "Gostaria de saber as escolas que oferecem EJA de nivel medio e as 10 melhores por ideb",
        "SED08",
    )

    chamadas_openai: list[dict] = []

    def responder_openai(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        chamadas_openai.append(payload)
        passo = len(chamadas_openai)
        if passo == 1:
            msg = {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "call-list",
                        "type": "function",
                        "function": {"name": "listar_tabelas_analiticas", "arguments": "{}"},
                    }
                ],
            }
            finish = "tool_calls"
        elif passo == 2:
            sql = (
                "SELECT e.no_entidade, e.no_municipio, i.ideb_observado, i.ano "
                "FROM analytics_gold.dim_escola_mt e "
                "JOIN analytics_gold.fato_ideb_escola_mt i ON i.co_entidade = e.co_entidade "
                "WHERE e.etapas_ofertadas::text ILIKE '%EJA%' AND i.etapa = 'ensino_medio' "
                "ORDER BY i.ideb_observado DESC LIMIT 10"
            )
            msg = {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "call-sql",
                        "type": "function",
                        "function": {
                            "name": "consultar_dados_analiticos",
                            "arguments": json.dumps({"sql": sql}),
                        },
                    }
                ],
            }
            finish = "tool_calls"
        else:
            msg = {
                "role": "assistant",
                "content": json.dumps(
                    {
                        "resumo": "Escolas com EJA e IDEB de Ensino Medio obtidas.",
                        "limitacoes": "Base nao registra turno/horario noturno.",
                    }
                ),
            }
            finish = "stop"
        return httpx.Response(
            200,
            json={
                "id": f"chatcmpl-sql-{passo}",
                "object": "chat.completion",
                "created": 1,
                "model": "gpt-4o-mini",
                "choices": [{"index": 0, "message": msg, "finish_reason": finish}],
            },
        )

    http_mock = httpx.Client(transport=httpx.MockTransport(responder_openai))
    openai_fake = OpenAI(api_key="chave-ficticia", http_client=http_mock)

    def executor_sql_fake(sql: str) -> dict:
        assert "analytics_gold.dim_escola_mt" in sql
        return {
            "colunas": ["no_entidade", "no_municipio", "ideb_observado", "ano"],
            "total_retornado": 2,
            "limite_aplicado": 30,
            "linhas": [
                {
                    "no_entidade": "EE PRESIDENTE MEDICI",
                    "no_municipio": "CUIABA",
                    "ideb_observado": 5.4,
                    "ano": 2023,
                },
                {
                    "no_entidade": "EE LICEU CUIABANO",
                    "no_municipio": "CUIABA",
                    "ideb_observado": 5.1,
                    "ano": 2023,
                },
            ],
        }

    client, _ = _criar_cliente(tmp_path)
    recuperador = Mock()
    recuperador.buscar.return_value = ConsultaDocumental(estado="ausente", evidencias=[])
    provedor_redacao = Mock()
    provedor_redacao.gerar.return_value = {
        "resultado_proposto": "Apresentar lista de escolas EJA por IDEB e ressalvar turno",
        "minuta_resposta": (
            "As escolas com EJA e melhor IDEB no Ensino Médio incluem EE Presidente Médici (5,4) "
            "e EE Liceu Cuiabano (5,1) [ANALYTICS_GOLD]. Confirme a oferta noturna diretamente na unidade."
        ),
        "referencias": ["ANALYTICS_GOLD"],
    }

    client.app.state.recuperador_documental = recuperador
    client.app.state.provedor_minuta_individual = provedor_redacao
    client.app.state.executor_sql_minuta = executor_sql_fake
    client.app.state.provedor_sql_minuta = ProvedorOpenAIAnaliticoSQL(
        chave="chave-ficticia", modelo="gpt-4o-mini", timeout=10.0
    )

    try:
        with patch("backend.servicos.minuta_individual.OpenAI", return_value=openai_fake), client:
            assert (
                client.post(
                    "/api/auth/login",
                    json={"email": "cidadao@demo.local", "password": "demo1234"},
                ).status_code
                == 200
            )
            req = client.post(
                "/api/solicitacoes",
                json={
                    "service_id": "SED08",
                    "purpose": "Orientação",
                    "description": (
                        "Gostaria de saber as escolas que oferecem EJA de nivel medio "
                        "nos horarios noturnos. Se possivel, liste as 10 melhores por ideb."
                    ),
                    "fields": {"objetivo": "Estudar na EJA", "municipio": "Cuiabá", "etapa": "EJA Médio"},
                },
            ).json()["id"]

            envio = client.post(f"/api/solicitacoes/{req}/envio")
            assert envio.status_code == 200
            assert (
                client.post(
                    "/api/auth/login",
                    json={"email": "servidor@demo.local", "password": "demo1234"},
                ).status_code
                == 200
            )
            detalhe = client.get(f"/api/solicitacoes/{req}").json()
            minuta = detalhe["analysis"]["minuta_resposta"]
            assert "EE Presidente Médici" in minuta and "[1]" in minuta
            assert any(f.get("id") == "ANALYTICS_GOLD" for f in detalhe["analysis"]["fontes"])

            with client.app.state.session_factory() as sessao:
                ev_sql = sessao.scalar(
                    select(EventoAuditoria).where(EventoAuditoria.etapa == "recuperacao_analitica")
                )
                assert ev_sql is not None and ev_sql.status == "concluida"
    finally:
        http_mock.close()

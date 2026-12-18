from datetime import UTC, datetime
from unittest.mock import Mock

import pytest
from sqlalchemy import func, select

from backend.agente.contratos import ConsultaDocumental, Evidencia, ResultadoAgente
from backend.banco.modelos import (
    DicionarioRespostaTabela,
    EventoAuditoria,
    ExecucaoAgente,
    ExtracaoDocumento,
    RelatorioGerencial,
    Solicitacao,
    Usuario,
)
from testes.test_integracao_web_dados import _criar_cliente


def login(client, perfil="cidadao"):
    assert (
        client.post(
            "/api/auth/login",
            json={
                "email": f"{perfil}@demo.local",
                "password": "demo1234",
            },
        ).status_code
        == 200
    )


def abrir_pedido(client):
    resposta = client.post(
        "/api/solicitacoes",
        json={
            "service_id": "SED10",
            "purpose": "Orientação",
            "description": "Preciso conferir os documentos para matrícula. CPF 123.456.789-01.",
            "student": "Estudante Fictício",
            "fields": {
                "ano_letivo": "2027",
                "municipio": "Cuiabá",
                "etapa": "Ensino Fundamental",
                "serie": "6º ano",
                "situacao": "Novo ingresso",
            },
        },
    )
    assert resposta.status_code == 201
    return resposta.json()["id"]


def test_falha_redacao_persiste_checkpoint_e_retoma_sem_duplicar(tmp_path):
    client, _ = _criar_cliente(tmp_path)
    recuperador = Mock()
    recuperador.buscar.return_value = ConsultaDocumental(
        estado="evidencia",
        evidencias=[
            Evidencia(id="DOC-1", title="Manual", content="Confira os documentos com a escola."),
        ],
    )
    provedor = Mock()
    provedor.gerar.side_effect = [
        RuntimeError("falha externa"),
        {
            "resultado_proposto": "Conferir documentação",
            "minuta_resposta": "Consulte a escola [DOC-1].",
            "referencias": ["DOC-1"],
        },
    ]
    client.app.state.recuperador_documental = recuperador
    client.app.state.provedor_minuta_individual = provedor
    with client:
        login(client)
        req = abrir_pedido(client)
        client.post(
            f"/api/solicitacoes/{req}/anexos",
            files=[
                (
                    "files",
                    ("dados.json", b'{"municipio":"Cuiaba","documento":"RG"}', "application/json"),
                ),
            ],
        )
        erro = client.post(f"/api/solicitacoes/{req}/envio")
        assert erro.status_code == 503 and erro.json()["retryable"]
        with client.app.state.session_factory() as sessao:
            execucao = sessao.scalar(select(ExecucaoAgente))
            assert execucao.estado == "erro" and execucao.tentativa == 1
            assert set(execucao.checkpoint["resultados"]) == {"extrair_validar", "recuperar_fontes"}
            assert sessao.scalar(select(func.count(ExtracaoDocumento.id))) == 1
            evento = sessao.scalar(select(EventoAuditoria).where(EventoAuditoria.status == "falha"))
            assert evento.execucao_id == execucao.id and evento.versao_prompt
        retomada = client.post(f"/api/solicitacoes/{req}/retomar")
        assert retomada.status_code == 200
        assert retomada.json()["response"] is None
        assert recuperador.buscar.call_count == 2
        assert "123.456.789-01" not in recuperador.buscar.call_args.args[0]
        with client.app.state.session_factory() as sessao:
            execucao = sessao.scalar(select(ExecucaoAgente))
            assert execucao.estado == "revisao_humana" and execucao.tentativa == 2
            assert execucao.chamadas == 6
            assert sessao.scalar(select(func.count(DicionarioRespostaTabela.id))) == 1
            assert sessao.scalar(select(func.count(ExtracaoDocumento.id))) == 1
        assert client.post(f"/api/solicitacoes/{req}/retomar").status_code == 409
        login(client, "servidor")
        detalhe = client.get(f"/api/solicitacoes/{req}").json()
        assert "Consulte a escola [1]." in detalhe["analysis"]["minuta_resposta"]
        assert "[DOC-1]" not in detalhe["analysis"]["minuta_resposta"]
        assert any(f.get("id") == "DOC-1" for f in detalhe["analysis"]["fontes"])


def test_campos_de_colunas_distintas_preservam_origem(tmp_path):
    client, _ = _criar_cliente(tmp_path)
    client.app.state.recuperador_documental = Mock(buscar=Mock(return_value=ConsultaDocumental(estado="ausente")))
    with client:
        login(client)
        rota = f"/api/solicitacoes/{abrir_pedido(client)}"
        arquivo = ("pedido.csv", "municipio,documento\nCuiabá,RG".encode(), "text/csv")
        assert client.post(f"{rota}/anexos", files={"files": arquivo}).status_code == 201
        assert client.post(f"{rota}/envio").status_code == 200
        login(client, "servidor")
        analise = client.get(rota).json()["analysis"]
        campos = analise["dados_extraidos"]["campos_estruturados"]
        assert campos["municipio"] == "Cuiabá"
        assert campos["documentos_mencionados"] == ["RG"]
        origem = next(v["origem"] for v in analise["verificacoes"] if v.get("campo") == "documentos_mencionados")
        assert origem["linha"] == 2 and origem["arquivo"] == "pedido.csv"
        assert "registro" not in origem


def test_anexo_arbitrario_nao_dispensa_campo_obrigatorio(tmp_path):
    client, _ = _criar_cliente(tmp_path)
    with client:
        login(client)
        req = abrir_pedido(client)
        client.post(
            f"/api/solicitacoes/{req}/anexos",
            files=[
                ("files", ("qualquer.json", b'{"outro":"conteudo"}', "application/json")),
            ],
        )
        assert client.post(f"/api/solicitacoes/{req}/envio").status_code == 200
        login(client, "servidor")
        analise = client.get(f"/api/solicitacoes/{req}").json()["analysis"]
        assert any("Documentos mencionados" in p for p in analise["pendencias"])


@pytest.mark.parametrize("filtros", [{}, {"fim": "2026-12-01"}, {"inicio": "2026-01-01"}])
def test_relatorio_periodo_corresponde_a_todos_os_registros_contados(tmp_path, filtros):
    client, _ = _criar_cliente(tmp_path)
    with client:
        login(client, "servidor")
        with client.app.state.session_factory.begin() as sessao:
            usuario = sessao.scalar(select(Usuario).where(Usuario.email == "cidadao@demo.local"))
            sessao.add(
                Solicitacao(
                    protocolo="PERIODO-ANTIGO",
                    solicitante_id=usuario.solicitante_id,
                    categoria="SED01",
                    criado_em=datetime(2026, 2, 1, 15, tzinfo=UTC),
                )
            )
        resposta = client.post("/api/relatorios", json={"filters": filtros})
        assert resposta.status_code == 201
        snapshot = resposta.json()["snapshot"]
        assert snapshot["total"] == 1
        assert snapshot["filters"]["inicio"] <= "2026-02-01" <= snapshot["filters"]["fim"]
        with client.app.state.session_factory() as sessao:
            rel = sessao.scalar(select(RelatorioGerencial))
            criado = datetime(2026, 2, 1, 15)
            assert rel.periodo_inicio <= criado <= rel.periodo_fim


def test_chat_minimiza_mensagem_e_historico_antes_do_coordenador(tmp_path):
    client, _ = _criar_cliente(tmp_path)
    chamadas = []

    class AgenteTeste:
        def __init__(self, ferramentas):
            pass

        def responder(self, mensagem, historico):
            chamadas.append((mensagem, historico))
            return ResultadoAgente(
                texto="Informe o serviço desejado.", modelo="teste", versao_prompt="teste"
            )

    client.app.state.agente_factory = AgenteTeste
    with client:
        login(client)
        assert (
            client.post(
                "/api/chat/mensagens",
                json={"message": "CPF 123.456.789-01 email pessoa@teste.local"},
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/chat/mensagens", json={"message": "Como solicitar matrícula?"}
            ).status_code
            == 200
        )
    assert "123.456.789-01" not in str(chamadas)
    assert "pessoa@teste.local" not in str(chamadas)


def test_limite_de_tentativas_encaminha_para_revisao_e_isola_outro_cidadao(tmp_path):
    client, _ = _criar_cliente(tmp_path)
    recuperador = Mock()
    recuperador.buscar.return_value = ConsultaDocumental(
        estado="evidencia",
        evidencias=[
            Evidencia(id="DOC-1", title="Manual", content="Confira os documentos."),
        ],
    )
    provedor = Mock()
    provedor.gerar.side_effect = RuntimeError("falha externa")
    client.app.state.recuperador_documental = recuperador
    client.app.state.provedor_minuta_individual = provedor
    with client:
        login(client)
        req = abrir_pedido(client)
        assert client.post(f"/api/solicitacoes/{req}/envio").status_code == 503
        client.post("/api/auth/logout")
        client.post(
            "/api/auth/cadastro",
            json={
                "name": "Outro cidadão",
                "email": "outro@teste.local",
                "password": "senha123456",
            },
        )
        assert client.post(f"/api/solicitacoes/{req}/retomar").status_code == 403
        login(client)
        assert client.post(f"/api/solicitacoes/{req}/retomar").status_code == 503
        ultima = client.post(f"/api/solicitacoes/{req}/retomar")
        assert ultima.status_code == 503 and not ultima.json()["retryable"]
        assert client.post(f"/api/solicitacoes/{req}/retomar").status_code == 409
        with client.app.state.session_factory() as sessao:
            execucao = sessao.scalar(select(ExecucaoAgente))
            assert execucao.tentativa == 3 and execucao.estado == "revisao_humana"
            assert sessao.scalar(select(func.count(DicionarioRespostaTabela.id))) == 1


def test_falha_na_extracao_pode_ser_retomada_sem_perder_protocolo(tmp_path, monkeypatch):
    from engenharia_dados.extracao.estruturador_solicitacao import ProcessadorSolicitacaoDados

    client, _ = _criar_cliente(tmp_path)
    original = ProcessadorSolicitacaoDados.processar_solicitacao
    falha = Mock(side_effect=TimeoutError("falha simulada"))
    with client:
        login(client)
        req = abrir_pedido(client)
        monkeypatch.setattr(ProcessadorSolicitacaoDados, "processar_solicitacao", falha)
        assert client.post(f"/api/solicitacoes/{req}/envio").status_code == 503
        detalhe = client.get(f"/api/solicitacoes/{req}").json()
        assert detalhe["status"] == "erro_processamento" and detalhe["processing"]["retryable"]
        monkeypatch.setattr(ProcessadorSolicitacaoDados, "processar_solicitacao", original)
        assert client.post(f"/api/solicitacoes/{req}/retomar").status_code == 200
        with client.app.state.session_factory() as sessao:
            assert sessao.scalar(select(func.count(Solicitacao.id))) == 1
            assert sessao.scalar(select(func.count(DicionarioRespostaTabela.id))) == 1


def test_audio_gravado_fica_local_e_busca_usa_somente_categoria(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from engenharia_dados.extracao import extratores
    from engenharia_dados.extracao.openai_adaptador import AdaptadorOpenAI

    client, _ = _criar_cliente(tmp_path)
    client.app.state.config.permitir_texto_cidadao_ia_externa = False
    client.app.state.config_dados.extraction_audio_provider = "openai"
    externo = Mock()
    local = Mock()
    local.transcribe.return_value = ([SimpleNamespace(
        text="Preciso da segunda via do histórico. Contato pessoa@teste.local.",
    )], None)
    monkeypatch.setattr(AdaptadorOpenAI, "transcrever_audio", externo)
    monkeypatch.setattr(extratores, "_obter_whisper_local", lambda: local)
    recuperador = Mock()
    recuperador.buscar.return_value = ConsultaDocumental(
        estado="evidencia", evidencias=[Evidencia(id="DOC-1", title="Manual", content="Consulte a escola.")],
    )
    provedor = Mock()
    provedor.gerar.return_value = {
        "resultado_proposto": "Orientar",
        "minuta_resposta": "Consulte a escola [DOC-1].",
        "referencias": ["DOC-1"],
    }
    client.app.state.recuperador_documental = recuperador
    client.app.state.provedor_minuta_individual = provedor
    with client:
        login(client)
        pedido = abrir_pedido(client)
        rota = f"/api/solicitacoes/{pedido}"
        gravacao = b"\x1a\x45\xdf\xa3webm"
        enviado = client.post(f"{rota}/anexos", files={"files": ("gravacao.webm", gravacao, "audio/webm")})
        assert enviado.status_code == 201
        assert client.post(f"{rota}/envio").status_code == 200
        externo.assert_not_called()
        local.transcribe.assert_called_once()
        consulta = recuperador.buscar.call_args.args[0]
        trecho = provedor.gerar.call_args.args[0]["anexos"][0]["trechos"][0]["texto"]
        assert consulta.startswith("SED")
        assert "segunda via do histórico" not in consulta
        assert "segunda via do histórico" in trecho
        assert "pessoa@teste.local" not in trecho
        with client.app.state.session_factory() as sessao:
            extracao = sessao.scalar(select(ExtracaoDocumento))
            assert extracao.metodo == "transcricao"
            assert extracao.texto_extraido == trecho


def test_minuta_invalida_encaminha_para_revisao_com_fontes(tmp_path):
    client, _ = _criar_cliente(tmp_path)
    recuperador = Mock()
    recuperador.buscar.return_value = ConsultaDocumental(
        estado="evidencia",
        evidencias=[Evidencia(id="DOC-1", title="Manual", content="Consulte a escola.")],
    )
    provedor = Mock()
    provedor.gerar.side_effect = ValueError("Resposta inválida do modelo")
    client.app.state.recuperador_documental = recuperador
    client.app.state.provedor_minuta_individual = provedor
    with client:
        login(client)
        pedido = abrir_pedido(client)
        client.post(
            f"/api/solicitacoes/{pedido}/anexos",
            files=[("files", ("dados.json", b'{"municipio":"Cuiaba"}', "application/json"))],
        )
        resposta = client.post(f"/api/solicitacoes/{pedido}/envio")
        assert resposta.status_code == 200
        assert resposta.json()["status"] in {"aguardando_revisao", "aguardando_complementacao"}
        with client.app.state.session_factory() as sessao:
            evento = sessao.scalar(select(EventoAuditoria).where(EventoAuditoria.etapa == "minuta_individual"))
            assert evento.detalhes["falha_redacao"] == "ValueError"
            assert evento.detalhes["origem"] == "deterministica"


def test_falha_estruturacao_ia_preserva_pedido_para_analise(tmp_path, monkeypatch):
    from httpx import Request
    from openai import APIConnectionError

    client, _ = _criar_cliente(tmp_path)
    client.app.state.config.agente_ativo = True
    client.app.state.config.permitir_texto_cidadao_ia_externa = True
    adaptador = Mock()
    adaptador.disponivel = True
    adaptador.extrair_campos_solicitacao.side_effect = APIConnectionError(
        request=Request("POST", "https://example.invalid")
    )
    monkeypatch.setattr(
        "engenharia_dados.extracao.estruturador_solicitacao.AdaptadorOpenAI",
        lambda config: adaptador,
    )
    with client:
        login(client)
        pedido = abrir_pedido(client)
        resposta = client.post(f"/api/solicitacoes/{pedido}/envio")
        assert resposta.status_code == 200
        assert resposta.json()["status"] in {"aguardando_revisao", "aguardando_complementacao"}
        with client.app.state.session_factory() as sessao:
            dicionario = sessao.scalar(select(DicionarioRespostaTabela))
            assert any("Estruturação por IA indisponível" in obs for obs in dicionario.dados_json["observacoes_internas"])


def test_historico_de_situacao_mascara_cpf_no_motivo(tmp_path):
    from backend.banco.modelos import HistoricoEstado
    from backend.servicos.estados import mudar_estado

    client, _ = _criar_cliente(tmp_path)
    with client:
        login(client)
        pedido = abrir_pedido(client)
        with client.app.state.session_factory.begin() as sessao:
            sol = sessao.get(Solicitacao, int(pedido))
            mudar_estado(sessao, sol, "em_processamento", motivo="CPF 123.456.789-01")
            motivo = sessao.scalar(
                select(HistoricoEstado.motivo)
                .where(HistoricoEstado.solicitacao_id == int(pedido))
                .order_by(HistoricoEstado.id.desc())
            )
            assert motivo == "CPF [CPF_MASCARADO]"


def test_retomar_pedido_legado_em_erro_com_dicionario_preserva_versoes_e_encaminha(tmp_path):
    from backend.esquemas.dicionario_resposta import DicionarioResposta
    from backend.servicos.estados import mudar_estado

    client, _ = _criar_cliente(tmp_path)
    with client:
        login(client)
        pedido = abrir_pedido(client)
        with client.app.state.session_factory.begin() as sessao:
            sol = sessao.get(Solicitacao, int(pedido))
            dic_legado = DicionarioResposta(
                protocolo=sol.protocolo,
                categoria=sol.categoria,
                situacao="erro_processamento",
                versao=1,
            )
            sessao.add(
                DicionarioRespostaTabela(
                    solicitacao_id=sol.id,
                    versao=1,
                    categoria=sol.categoria,
                    situacao="erro_processamento",
                    dados_json=dic_legado.model_dump(mode="json"),
                    publicavel=False,
                )
            )
            mudar_estado(sessao, sol, "em_processamento", motivo="Falha legada")
            mudar_estado(sessao, sol, "erro_processamento", motivo="Sem execucao registrada")

        detalhe_antes = client.get(f"/api/solicitacoes/{pedido}").json()
        assert detalhe_antes["status"] == "erro_processamento"
        assert detalhe_antes["processing"] == {"interrupted": True, "retryable": True}

        retomada = client.post(f"/api/solicitacoes/{pedido}/retomar")
        assert retomada.status_code == 200
        corpo = retomada.json()
        assert corpo["status"] in {"aguardando_revisao", "aguardando_complementacao"}
        assert corpo["version"] == 2
        with client.app.state.session_factory() as sessao:
            versoes = list(
                sessao.scalars(
                    select(DicionarioRespostaTabela.versao)
                    .where(DicionarioRespostaTabela.solicitacao_id == int(pedido))
                    .order_by(DicionarioRespostaTabela.versao)
                ).all()
            )
            assert versoes == [1, 2]


def test_reabrir_revisao_em_erro_com_execucao_v1_concluida_abre_versao_2(tmp_path):
    from backend.banco.modelos import ExecucaoAgente
    from backend.esquemas.dicionario_resposta import DicionarioResposta
    from backend.servicos.estados import mudar_estado

    client, _ = _criar_cliente(tmp_path)
    with client:
        login(client)
        pedido = abrir_pedido(client)
        with client.app.state.session_factory.begin() as sessao:
            sol = sessao.get(Solicitacao, int(pedido))
            dic_legado = DicionarioResposta(
                protocolo=sol.protocolo,
                categoria=sol.categoria,
                situacao="erro_processamento",
                versao=1,
            )
            sessao.add(
                DicionarioRespostaTabela(
                    solicitacao_id=sol.id,
                    versao=1,
                    categoria=sol.categoria,
                    situacao="erro_processamento",
                    dados_json=dic_legado.model_dump(mode="json"),
                    publicavel=False,
                )
            )
            sessao.add(
                ExecucaoAgente(
                    solicitacao_id=sol.id,
                    chave_idempotencia=f"atendimento_individual:{sol.id}:v1",
                    tarefa="atendimento_individual",
                    estado="revisao_humana",
                    tentativa=1,
                    checkpoint={"versao": 1, "resultados": {}},
                )
            )
            mudar_estado(sessao, sol, "em_processamento", motivo="Falha anterior")
            mudar_estado(sessao, sol, "erro_processamento", motivo="Revertido para erro")

        login(client, "servidor")
        reaberta = client.post(
            f"/api/solicitacoes/{pedido}/correcoes",
            json={"version": 1, "reason": "Reabrir para nova tentativa"},
        )
        assert reaberta.status_code == 200
        corpo = reaberta.json()
        assert corpo["status"] in {"aguardando_revisao", "aguardando_complementacao"}
        assert corpo["version"] == 2

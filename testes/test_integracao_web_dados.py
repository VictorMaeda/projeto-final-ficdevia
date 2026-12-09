"""Compatibilidade entre o portal de Gabriel e a base de dados de Leonardo."""

from copy import deepcopy

import pytest
from sqlalchemy import func, select

from backend.domain import SERVICES, STATUS, USERS, seed_data
from backend.integracao_dados import dicionario_da_solicitacao, resposta_publica_da_solicitacao
from backend.server import APIError, public_record, transition
from engenharia_dados.banco import Solicitante, abrir_sessao, criar_engine_banco, criar_fabrica_sessao, criar_tabelas
from engenharia_dados.banco.repositorios import ErroAcessoNegado, RepositorioDicionario, RepositorioSolicitacao, RepositorioSolicitante
from engenharia_dados.dominio.seduc import CodigoServico
from engenharia_dados.esquemas import DecisaoRevisao, DicionarioResposta, NovaSolicitacao, NovoSolicitante, SituacaoSolicitacao
from engenharia_dados.servicos import mudar_estado, validar_transicao


def approved_record():
    return next(record for record in seed_data()["requests"] if record["status"] == "respondida")


def test_catalogue_and_statuses_share_the_data_domain():
    assert {item["id"] for item in SERVICES} == {item.value for item in CodigoServico if item != CodigoServico.OUTROS}
    assert set(STATUS) == {item.value for item in SituacaoSolicitacao}


def test_web_analysis_can_be_consumed_by_shared_schema():
    for record in seed_data()["requests"]:
        validated = DicionarioResposta.model_validate(record["analysis"])
        assert validated.protocolo == record["protocol"]
        assert validated.versao == record["version"]
        assert validated.situacao.value == record["status"]
        assert all(isinstance(check, dict) for check in validated.verificacoes)


def test_previous_json_format_stays_readable_without_mutating_input():
    record = approved_record()
    record["analysis"] = {
        "minuta_resposta": record["response"]["text"],
        "dados_extraidos": record["fields"],
        "verificacoes": ["Formulário recebido; nenhum OCR executado."],
        "fontes": record["response"]["sources"],
    }
    original = deepcopy(record)
    dictionary = dicionario_da_solicitacao(record)
    assert dictionary.verificacoes[0]["origem"] == "demonstracao"
    assert resposta_publica_da_solicitacao(record)["text"] == record["response"]["text"]
    assert record == original


@pytest.mark.parametrize("corruption", ["version", "text", "missing_review"])
def test_inconsistent_response_is_never_released(corruption):
    record = approved_record()
    if corruption == "version":
        record["version"] += 1
    elif corruption == "text":
        record["response"]["text"] = "Texto alterado fora da revisão."
    else:
        record["reviews"] = []
    user = next(user for user in USERS if user["id"] == record["owner_id"])
    result = public_record(record, user)
    assert result["response"] is None
    assert result["response_unavailable"] is True
    assert "analysis" not in result


def test_reopening_uses_the_same_state_machine_as_sql():
    record = approved_record()
    previous_version = record["version"]
    actor = next(user for user in USERS if user["role"] == "revisor")
    with pytest.raises(APIError):
        transition(record, "aguardando_revisao", actor)
    start = len(record["history"])
    for target in ["em_correcao", "em_processamento", "aguardando_revisao"]:
        transition(record, target, actor)
    assert record["version"] == previous_version + 1
    for event in record["history"][start:]:
        validar_transicao(event["situacao_anterior"], event["situacao_nova"])


def test_web_dictionary_works_in_original_sql_repositories():
    engine = criar_engine_banco("sqlite:///:memory:", exibir_sql=False)
    try:
        criar_tabelas(engine)
        factory = criar_fabrica_sessao(engine)
        with abrir_sessao(factory) as session:
            requester = RepositorioSolicitante(session).criar_ou_buscar(
                NovoSolicitante(nome="Pessoa fictícia", identificador_externo="pessoa-teste", email="pessoa@demo.local")
            )
            record = next(r for r in seed_data()["requests"] if r["status"] == "aguardando_revisao")
            request = RepositorioSolicitacao(session).criar(
                NovaSolicitacao(solicitante_id=requester.id, categoria=CodigoServico(record["service_id"]), texto_solicitacao=record["description"])
            )
            mudar_estado(session, request, SituacaoSolicitacao.EM_PROCESSAMENTO)
            mudar_estado(session, request, SituacaoSolicitacao.AGUARDANDO_REVISAO)
            record.update(protocol=request.protocolo, version=request.versao_atual)
            repository = RepositorioDicionario(session)
            repository.salvar_versao(request, dicionario_da_solicitacao(record))
            assert repository.buscar_resposta_publica(request.protocolo, solicitante_id=requester.id) is None
            repository.registrar_revisao(
                request,
                decisao=DecisaoRevisao.APROVADA,
                revisor_id="revisor-teste",
                revisor_nome="Revisor fictício",
                justificativa="Contrato do portal conferido.",
                minuta_editada="Orientação fictícia aprovada no repositório SQL.",
            )
            response = repository.buscar_resposta_publica(request.protocolo, solicitante_id=requester.id)
            assert response.resposta_final == "Orientação fictícia aprovada no repositório SQL."
            with pytest.raises(ErroAcessoNegado):
                repository.buscar_resposta_publica(request.protocolo, solicitante_id=requester.id + 1000)
    finally:
        engine.dispose()


def test_original_sql_transaction_rolls_back_on_failure():
    engine = criar_engine_banco("sqlite:///:memory:", exibir_sql=False)
    try:
        criar_tabelas(engine)
        factory = criar_fabrica_sessao(engine)
        with pytest.raises(RuntimeError):
            with abrir_sessao(factory) as session:
                RepositorioSolicitante(session).criar_ou_buscar(
                    NovoSolicitante(nome="Pessoa de rollback", identificador_externo="rollback-teste")
                )
                raise RuntimeError("Falha simulada antes de concluir.")
        with abrir_sessao(factory) as session:
            assert session.scalar(select(func.count(Solicitante.id))) == 0
    finally:
        engine.dispose()

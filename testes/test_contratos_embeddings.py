import math

import pytest

from engenharia_dados import recuperacao
from engenharia_dados.recuperacao import (
    AdaptadorEmbeddings,
    ErroContratoEmbedding,
    RespostaEmbeddings,
    SolicitacaoEmbedding,
)


def test_contratos_embeddings_estao_no_export_publico() -> None:
    assert all(nome in recuperacao.__all__ for nome in (
        "AdaptadorEmbeddings", "ErroContratoEmbedding", "RespostaEmbeddings", "SolicitacaoEmbedding"
    ))
    assert recuperacao.AdaptadorEmbeddings is AdaptadorEmbeddings
    assert recuperacao.ErroContratoEmbedding is ErroContratoEmbedding


def _solicitacao() -> SolicitacaoEmbedding:
    return SolicitacaoEmbedding(("primeiro", "segundo"), "modelo-teste", 3)


def test_adaptador_preserva_ordem_e_dimensao_sem_chamar_dependencia_externa() -> None:
    resposta = AdaptadorEmbeddings.validar(
        _solicitacao(), ((1.0, 2.0, 3.0), (4.0, 5.0, 6.0)), modelo_codigo="modelo-teste", dimensoes=3
    )
    assert resposta == RespostaEmbeddings("modelo-teste", 3, ((1.0, 2.0, 3.0), (4.0, 5.0, 6.0)))


@pytest.mark.parametrize("vetores", [((1.0, 2.0, 3.0),), ((1.0, 2.0, 3.0, 4.0), (1.0, 2.0, 3.0, 4.0))])
def test_rejeita_quantidade_ou_dimensao_incompativel(vetores) -> None:
    with pytest.raises(ErroContratoEmbedding):
        AdaptadorEmbeddings.validar(_solicitacao(), vetores, modelo_codigo="modelo-teste", dimensoes=3)


def test_rejeita_modelo_ou_dimensao_diferentes() -> None:
    with pytest.raises(ErroContratoEmbedding):
        AdaptadorEmbeddings.validar(_solicitacao(), ((1.0, 2.0, 3.0), (4.0, 5.0, 6.0)), modelo_codigo="outro", dimensoes=3)
    with pytest.raises(ErroContratoEmbedding):
        AdaptadorEmbeddings.validar(_solicitacao(), ((1.0, 2.0, 3.0), (4.0, 5.0, 6.0)), modelo_codigo="modelo-teste", dimensoes=4)


@pytest.mark.parametrize("valor", [float("nan"), float("inf"), "1", True])
def test_rejeita_valores_nao_finitos_ou_nao_numericos(valor) -> None:
    with pytest.raises(ErroContratoEmbedding):
        AdaptadorEmbeddings.validar(_solicitacao(), ((valor, 2.0, 3.0), (4.0, 5.0, 6.0)), modelo_codigo="modelo-teste", dimensoes=3)


def test_dtos_rejeitam_modelo_e_dimensao_invalidos() -> None:
    with pytest.raises(ErroContratoEmbedding):
        SolicitacaoEmbedding(("texto",), "", 3)
    with pytest.raises(ErroContratoEmbedding):
        SolicitacaoEmbedding(("texto",), "modelo", 0)


def test_estruturas_sao_imutaveis() -> None:
    resposta = AdaptadorEmbeddings.validar(
        _solicitacao(), ((1.0, 2.0, 3.0), (4.0, 5.0, 6.0)), modelo_codigo="modelo-teste", dimensoes=3
    )
    with pytest.raises(AttributeError):
        resposta.dimensoes = 2
    assert math.isfinite(resposta.vetores[0][0])

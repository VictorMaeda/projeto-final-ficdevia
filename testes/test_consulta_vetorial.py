from types import SimpleNamespace

import pytest

from engenharia_dados.recuperacao import (
    AdaptadorConsultaVetorial,
    SolicitacaoConsultaVetorial,
    TrechoVetorial,
)


def test_solicitacao_valida_modelo_dimensao_e_limite() -> None:
    solicitacao = SolicitacaoConsultaVetorial("modelo", 3, (1.0, 2.0, 3.0), 10)
    assert solicitacao.limite == 10


@pytest.mark.parametrize("limite", [0, 101])
def test_solicitacao_rejeita_limite_fora_do_contrato(limite: int) -> None:
    with pytest.raises(ValueError):
        SolicitacaoConsultaVetorial("modelo", 3, (1.0, 2.0, 3.0), limite)


def test_solicitacao_rejeita_vetor_invalido() -> None:
    with pytest.raises(ValueError):
        SolicitacaoConsultaVetorial("modelo", 2, (1.0,), 5)


def test_adaptador_preserva_linhas_e_distancia() -> None:
    linhas = (
        SimpleNamespace(trecho_id=2, conteudo="B", identificador="doc-b", titulo=None, url_origem=None, distancia=0.2),
        (1, "A", "doc-a", "Título", "https://a", 0.1),
    )
    assert AdaptadorConsultaVetorial.adaptar(linhas) == (
        TrechoVetorial(2, "B", "doc-b", None, None, 0.2),
        TrechoVetorial(1, "A", "doc-a", "Título", "https://a", 0.1),
    )


def test_adaptador_aceita_resposta_vazia() -> None:
    assert AdaptadorConsultaVetorial.adaptar(()) == ()


def test_adaptador_rejeita_linha_incompleta() -> None:
    with pytest.raises(ValueError):
        AdaptadorConsultaVetorial.adaptar([(1, "texto")])

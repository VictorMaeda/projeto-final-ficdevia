from engenharia_dados.recuperacao import (
    EstadoRecuperacao,
    TrechoVetorial,
    adaptar_trechos_vetoriais,
)


def _trecho(numero: int) -> TrechoVetorial:
    return TrechoVetorial(numero, f"conteudo {numero}", f"doc-{numero}", None, None, numero / 10)


def test_vazio_produz_ausencia_com_revisao() -> None:
    resultado = adaptar_trechos_vetoriais(())
    assert resultado.estado is EstadoRecuperacao.AUSENCIA
    assert resultado.revisao_necessaria is True
    assert resultado.evidencias == ()
    assert resultado.citacoes == ()
    assert resultado.detalhes == {"trechos": []}


def test_trechos_produzem_resultado_nao_confiavel_sem_evidencias() -> None:
    resultado = adaptar_trechos_vetoriais((_trecho(1), _trecho(2)))
    assert resultado.estado is EstadoRecuperacao.NAO_CONFIAVEL
    assert resultado.revisao_necessaria is True
    assert resultado.evidencias == ()
    assert resultado.citacoes == ()
    assert resultado.motivo is not None


def test_preserva_campos_reais_e_ordem_sem_expor_chunk_id() -> None:
    trechos = (
        TrechoVetorial(7, "A", "id-a", "Título", "https://a", 0.2),
        TrechoVetorial(8, "B", "id-b", None, None, 0.4),
    )
    resultado = adaptar_trechos_vetoriais(trechos)
    assert resultado.detalhes["trechos"] == [
        {
            "trecho_id": 7,
            "conteudo": "A",
            "identificador": "id-a",
            "titulo": "Título",
            "url_origem": "https://a",
            "distancia": 0.2,
        },
        {
            "trecho_id": 8,
            "conteudo": "B",
            "identificador": "id-b",
            "titulo": None,
            "url_origem": None,
            "distancia": 0.4,
        },
    ]
    assert all("chunk_id" not in trecho for trecho in resultado.detalhes["trechos"])


def test_resultado_nao_compartilha_referencias_mutaveis() -> None:
    trechos = [_trecho(1)]
    resultado = adaptar_trechos_vetoriais(trechos)
    trechos.append(_trecho(2))
    assert len(resultado.detalhes["trechos"]) == 1


def test_rejeita_entrada_que_nao_contem_trechos_vetoriais() -> None:
    try:
        adaptar_trechos_vetoriais((object(),))
    except TypeError as erro:
        assert "TrechoVetorial" in str(erro)
    else:
        raise AssertionError("entrada inválida deveria ser rejeitada")

from engenharia_dados.recuperacao import (
    CitacaoRecuperada,
    EstadoRecuperacao,
    EvidenciaRecuperada,
    TrechoVetorial,
    promover_trechos_com_proveniencia,
)


def _evidencia(conteudo: str, ordem: int = 0) -> EvidenciaRecuperada:
    return EvidenciaRecuperada(
        versao_documento_id=1,
        chunk_id="a" * 64,
        chunk_fingerprint="b" * 64,
        generation_id="c" * 64,
        conteudo=conteudo,
        ordem=ordem,
        fonte_autorizada=True,
        fonte_vigente=True,
        fonte_confiavel=True,
    )


def test_promove_um_trecho_com_vinculo_explicito() -> None:
    trecho = TrechoVetorial(7, "A", "doc-a", None, None, 0.2)
    resultado = promover_trechos_com_proveniencia((trecho,), {7: _evidencia("A")})
    assert resultado.estado is EstadoRecuperacao.EVIDENCIA
    assert resultado.evidencias == (_evidencia("A"),)
    assert resultado.citacoes == ()


def test_preserva_ordem_e_agrega_citacoes() -> None:
    citacao = CitacaoRecuperada(1, "a" * 64, 2, "b" * 64, 0)
    primeira = _evidencia("A", 1)
    segunda = EvidenciaRecuperada(
        versao_documento_id=1,
        chunk_id="d" * 64,
        chunk_fingerprint="e" * 64,
        generation_id="f" * 64,
        conteudo="B",
        ordem=2,
        citacoes=(citacao,),
        fonte_autorizada=True,
        fonte_vigente=True,
        fonte_confiavel=True,
    )
    resultado = promover_trechos_com_proveniencia(
        (TrechoVetorial(2, "B", "b", None, None, 0.2), TrechoVetorial(1, "A", "a", None, None, 0.1)),
        {1: primeira, 2: segunda},
    )
    assert resultado.evidencias == (segunda, primeira)
    assert resultado.citacoes == (citacao,)


def test_vinculo_ausente_produz_conflito_sem_evidencias() -> None:
    resultado = promover_trechos_com_proveniencia((TrechoVetorial(1, "A", "a", None, None, 0.1),), {})
    assert resultado.estado is EstadoRecuperacao.CONFLITO
    assert resultado.revisao_necessaria is True
    assert resultado.evidencias == ()


def test_conteudo_divergente_produz_conflito() -> None:
    trecho = TrechoVetorial(1, "A", "a", None, None, 0.1)
    resultado = promover_trechos_com_proveniencia((trecho,), {1: _evidencia("B")})
    assert resultado.estado is EstadoRecuperacao.CONFLITO
    assert resultado.evidencias == ()


def test_evidencia_extra_nao_e_usada_nem_altera_a_ordem() -> None:
    primeira = _evidencia("A")
    extra = _evidencia("extra", 3)
    resultado = promover_trechos_com_proveniencia(
        (TrechoVetorial(1, "A", "a", None, None, 0.1),),
        {1: primeira, 99: extra},
    )
    assert resultado.estado is EstadoRecuperacao.EVIDENCIA
    assert resultado.evidencias == (primeira,)


def test_ids_duplicados_produzem_conflito() -> None:
    trecho = TrechoVetorial(1, "A", "a", None, None, 0.1)
    resultado = promover_trechos_com_proveniencia((trecho, trecho), {1: _evidencia("A")})
    assert resultado.estado is EstadoRecuperacao.CONFLITO


def test_vazio_permanece_ausencia() -> None:
    resultado = promover_trechos_com_proveniencia((), {})
    assert resultado.estado is EstadoRecuperacao.AUSENCIA
    assert resultado.evidencias == ()


def test_entrada_nao_e_mutada() -> None:
    trecho = TrechoVetorial(1, "A", "a", None, None, 0.1)
    evidencias = {1: _evidencia("A")}
    resultado = promover_trechos_com_proveniencia([trecho], evidencias)
    assert resultado.evidencias[0] is evidencias[1]
    assert evidencias == {1: _evidencia("A")}

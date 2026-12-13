import pytest

from engenharia_dados.recuperacao import (
    EntradaRecuperacao,
    EstadoRecuperacao,
    EvidenciaRecuperada,
    RecuperadorVetorialMemoria,
    TrechoVetorial,
)


def _entrada() -> EntradaRecuperacao:
    return EntradaRecuperacao("consulta", limite=3, fontes=("fonte-a",))


def _evidencia(conteudo: str, servicos: tuple[str, ...] = ()) -> EvidenciaRecuperada:
    return EvidenciaRecuperada(
        1, "a" * 64, "b" * 64, "c" * 64, conteudo, 0,
        codigo_documento="fonte-a",
        servicos_relacionados=servicos,
        fonte_autorizada=True, fonte_vigente=True, fonte_confiavel=True,
    )


def test_encaminha_entrada_e_promove_com_proveniencia() -> None:
    recebido = []
    trecho = TrechoVetorial(1, "conteúdo", "doc", None, None, 0.1)

    def executor(entrada: EntradaRecuperacao) -> tuple[TrechoVetorial, ...]:
        recebido.append(entrada)
        return (trecho,)

    resultado = RecuperadorVetorialMemoria(executor, {1: _evidencia("conteúdo")}).recuperar(_entrada())
    assert recebido == [_entrada()]
    assert resultado.estado is EstadoRecuperacao.EVIDENCIA


def test_sem_trechos_retorna_ausencia() -> None:
    resultado = RecuperadorVetorialMemoria(lambda _: (), {}).recuperar(_entrada())
    assert resultado.estado is EstadoRecuperacao.AUSENCIA


def test_sem_proveniencia_retorna_conflito() -> None:
    trecho = TrechoVetorial(1, "conteúdo", "doc", None, None, 0.1)
    resultado = RecuperadorVetorialMemoria(lambda _: (trecho,), {}).recuperar(_entrada())
    assert resultado.estado is EstadoRecuperacao.CONFLITO


def test_preserva_entrada_completa_para_executor() -> None:
    entrada = _entrada()
    recebido = []
    RecuperadorVetorialMemoria(lambda valor: recebido.append(valor) or (), {}).recuperar(entrada)
    assert recebido[0] is entrada
    assert entrada.fontes == ("fonte-a",)
    assert entrada.limite == 3


def test_propaga_erro_do_executor() -> None:
    def executor(_: EntradaRecuperacao) -> tuple[TrechoVetorial, ...]:
        raise RuntimeError("indisponível")

    with pytest.raises(RuntimeError, match="indisponível"):
        RecuperadorVetorialMemoria(executor, {}).recuperar(_entrada())


def test_aplica_limite_e_filtros_de_entrada() -> None:
    evidencias = {
        numero: EvidenciaRecuperada(
            1, f"{numero:064x}", "b" * 64, "c" * 64, f"{numero}", numero,
            codigo_documento="fonte-a", fonte_autorizada=True, fonte_vigente=True, fonte_confiavel=True,
        )
        for numero in (1, 2, 3)
    }
    trechos = tuple(TrechoVetorial(numero, str(numero), f"doc-{numero}", None, None, 0.1) for numero in (1, 2, 3))
    resultado = RecuperadorVetorialMemoria(lambda _: trechos, evidencias).recuperar(
        EntradaRecuperacao("consulta", limite=2, fontes=("fonte-a",), versoes_documento=(1,))
    )
    assert resultado.estado is EstadoRecuperacao.EVIDENCIA
    assert len(resultado.evidencias) == 2


def test_politicas_obrigatorias_sao_rejeitadas() -> None:
    with pytest.raises(ValueError, match="politicas"):
        RecuperadorVetorialMemoria(lambda _: (), {}).recuperar(
            EntradaRecuperacao("consulta", exigir_vigente=False)
        )
    with pytest.raises(ValueError, match="politicas"):
        RecuperadorVetorialMemoria(lambda _: (), {}).recuperar(
            EntradaRecuperacao("consulta", excluir_nao_confiavel=False)
        )


def test_aplica_filtro_de_servico() -> None:
    trecho = TrechoVetorial(1, "conteúdo", "doc", None, None, 0.1)
    recuperador = RecuperadorVetorialMemoria(
        lambda _: (trecho,),
        {1: _evidencia("conteúdo", ("educacao",))},
    )
    resultado = recuperador.recuperar(EntradaRecuperacao("consulta", servico="saude"))
    assert resultado.estado is EstadoRecuperacao.AUSENCIA


def test_rejeita_entrada_invalida() -> None:
    recuperador = RecuperadorVetorialMemoria(lambda _: (), {})
    with pytest.raises(TypeError, match="EntradaRecuperacao"):
        recuperador.recuperar(object())

from engenharia_dados.agentes import FerramentaRecuperacaoVetorial
from engenharia_dados.agentes.contratos_coordenacao import EntradaFerramenta, StatusFerramenta
from engenharia_dados.recuperacao import (
    EntradaRecuperacao,
    EstadoRecuperacao,
    EvidenciaRecuperada,
    RecuperadorVetorialMemoria,
    TrechoVetorial,
)


def _evidencia(conteudo: str) -> EvidenciaRecuperada:
    return EvidenciaRecuperada(
        1, "a" * 64, "b" * 64, "c" * 64, conteudo, 0,
        codigo_documento="fonte-a",
        fonte_autorizada=True, fonte_vigente=True, fonte_confiavel=True,
    )


def _recuperador(linhas: tuple[tuple[object, ...], ...], evidencias: dict[int, EvidenciaRecuperada]) -> RecuperadorVetorialMemoria:
    ferramenta = FerramentaRecuperacaoVetorial(lambda _: linhas)

    def executor(_: EntradaRecuperacao) -> tuple[TrechoVetorial, ...]:
        resultado = ferramenta.executar(
            EntradaFerramenta(
                "recuperacao_vetorial",
                "buscar_acervo_vetorial",
                {"modelo_codigo": "modelo", "dimensoes": 2, "vetor": [0.1, 0.2], "limite": 5},
                "correlacao",
            )
        )
        assert resultado.status is StatusFerramenta.SUCESSO
        assert resultado.saida is not None
        return tuple(TrechoVetorial(**item) for item in resultado.saida["trechos"])

    return RecuperadorVetorialMemoria(executor, evidencias)


def test_ferramenta_e_recuperador_compoem_fluxo_com_evidencia() -> None:
    recuperador = _recuperador(((7, "conteudo", "doc", None, None, 0.1),), {7: _evidencia("conteudo")})
    resultado = recuperador.recuperar(EntradaRecuperacao("consulta"))
    assert resultado.estado is EstadoRecuperacao.EVIDENCIA
    assert resultado.evidencias[0].conteudo == "conteudo"


def test_composicao_preserva_ausencia() -> None:
    resultado = _recuperador((), {}).recuperar(EntradaRecuperacao("consulta"))
    assert resultado.estado is EstadoRecuperacao.AUSENCIA
    assert resultado.revisao_necessaria is True


def test_composicao_preserva_conflito_de_proveniencia() -> None:
    resultado = _recuperador(((7, "conteudo", "doc", None, None, 0.1),), {}).recuperar(
        EntradaRecuperacao("consulta")
    )
    assert resultado.estado is EstadoRecuperacao.CONFLITO
    assert resultado.evidencias == ()

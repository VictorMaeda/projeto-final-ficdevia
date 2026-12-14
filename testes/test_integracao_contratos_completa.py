from datetime import date

import pytest

from engenharia_dados.agentes import ErroFerramenta, ResultadoFerramenta, StatusFerramenta
from engenharia_dados.recuperacao import (
    CitacaoRecuperada,
    EstadoRecuperacao,
    EvidenciaRecuperada,
    adaptar_resultado_ferramenta_recuperacao,
    construir_resposta_fundamentada,
)
from engenharia_dados.relatorios import (
    EstadoIndicadores,
    FiltrosIndicadores,
    PeriodoIndicadores,
    RespostaMinutaEstruturada,
    SnapshotIndicadores,
    apresentar_minuta_gerencial,
    gerar_minuta_gerencial_estruturada,
)


def _evidencia():
    citacao = CitacaoRecuperada(1, "a" * 64, 7, "b" * 64, 0)
    return EvidenciaRecuperada(
        1,
        "a" * 64,
        "c" * 64,
        "d" * 64,
        "conteudo normativo",
        0,
        citacoes=(citacao,),
        codigo_documento="DOC-1",
        fonte_autorizada=True,
        fonte_vigente=True,
        fonte_confiavel=True,
    )


class ProvedorMinutaFake:
    def __init__(self, resposta):
        self.resposta = resposta

    def gerar_minuta(self, instrucao):
        return self.resposta


def test_fluxo_completo_preserva_evidencia_e_minuta():
    evidencia = _evidencia()
    recuperacao = adaptar_resultado_ferramenta_recuperacao(
        ResultadoFerramenta(StatusFerramenta.SUCESSO, evidencias=(evidencia,), citacoes=evidencia.citacoes)
    )
    resposta = construir_resposta_fundamentada("Resposta apoiada.", recuperacao, limitacoes=("revisar",))
    assert resposta.resultado.evidencias[0].chunk_id == "a" * 64
    assert resposta.resultado.citacoes[0].versao_documento_id == 1

    snapshot = SnapshotIndicadores(
        PeriodoIndicadores(date(2026, 1, 1), date(2026, 1, 31)),
        FiltrosIndicadores(("educacao",)),
        "gold-v1",
        {"total": 2},
        {"registros": 2},
    )
    minuta = gerar_minuta_gerencial_estruturada(
        snapshot,
        ProvedorMinutaFake(RespostaMinutaEstruturada("Total: 2.", {"total": 2})),
        limitacoes=("sem causalidade",),
    )
    apresentada = apresentar_minuta_gerencial(minuta)
    assert apresentada.indicadores == (("total", 2),)
    assert apresentada.versao_dados == "gold-v1"
    assert apresentada.limitacoes == ("sem causalidade",)


@pytest.mark.parametrize(
    "status,erro",
    [
        (StatusFerramenta.FALHA, ErroFerramenta("FALHA", "fonte indisponível")),
        (StatusFerramenta.REVISAO_HUMANA, ErroFerramenta("CONFLITO", "fontes divergentes")),
    ],
)
def test_fluxo_completo_preserva_revisao_sem_evidencia(status, erro):
    recuperacao = adaptar_resultado_ferramenta_recuperacao(ResultadoFerramenta(status, erro=erro))
    resposta = construir_resposta_fundamentada("Revisar antes de concluir.", recuperacao)
    assert resposta.revisao_necessaria is True
    assert resposta.resultado.estado in (EstadoRecuperacao.NAO_CONFIAVEL, EstadoRecuperacao.CONFLITO)
    assert not resposta.resultado.evidencias


def test_fluxo_completo_preserva_ausencia_de_indicadores():
    snapshot = SnapshotIndicadores(
        PeriodoIndicadores(date(2026, 1, 1), date(2026, 1, 31)),
        FiltrosIndicadores(),
        "gold-v1",
        estado=EstadoIndicadores.AUSENTE,
        revisao_necessaria=True,
        motivo="sem dados Gold",
    )
    minuta = gerar_minuta_gerencial_estruturada(
        snapshot,
        ProvedorMinutaFake(RespostaMinutaEstruturada("Revisar dados.", {})),
    )
    apresentada = apresentar_minuta_gerencial(minuta)
    assert apresentada.revisao_necessaria is True
    assert apresentada.motivo == "sem dados Gold"
    assert apresentada.indicadores == ()

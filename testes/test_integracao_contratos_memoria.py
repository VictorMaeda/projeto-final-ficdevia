from datetime import date

from engenharia_dados.agentes import ErroFerramenta, ResultadoFerramenta, StatusFerramenta
from engenharia_dados.recuperacao import (
    CitacaoRecuperada,
    EstadoRecuperacao,
    EvidenciaRecuperada,
    adaptar_resultado_ferramenta_recuperacao,
)
from engenharia_dados.relatorios import (
    EstadoIndicadores,
    FiltrosIndicadores,
    MinutaGerencial,
    PeriodoIndicadores,
    SnapshotIndicadores,
    adaptar_metricas_gold,
    apresentar_minuta_gerencial,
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


def test_composicao_em_memoria_preserva_proveniencia_e_apresentacao():
    evidencia = _evidencia()
    recuperacao = adaptar_resultado_ferramenta_recuperacao(
        ResultadoFerramenta(StatusFerramenta.SUCESSO, evidencias=(evidencia,), citacoes=evidencia.citacoes)
    )
    assert recuperacao.estado is EstadoRecuperacao.EVIDENCIA
    assert recuperacao.evidencias[0].chunk_id == evidencia.chunk_id
    assert recuperacao.citacoes[0].versao_documento_id == evidencia.versao_documento_id

    snapshot = adaptar_metricas_gold(
        [{
            "data_ref": date(2026, 1, 1),
            "categoria": "educacao",
            "situacao": "aberta",
            "canal_origem": "web",
            "total_solicitacoes": 2,
            "total_duplicadas_evitadas": 0,
            "total_pendencias": 1,
            "total_dados_ausentes": 0,
            "tempo_medio_processamento_ms": 10,
            "denominador_total": 2,
        }],
        periodo=PeriodoIndicadores(date(2026, 1, 1), date(2026, 1, 31)),
        filtros=FiltrosIndicadores(("educacao",)),
        versao_dados="gold-v1",
        batch_id="batch-1",
    )
    apresentada = apresentar_minuta_gerencial(MinutaGerencial(snapshot, "Resumo", ("sem causalidade",)))
    assert apresentada.versao_dados == "gold-v1"
    assert apresentada.periodo.inicio == date(2026, 1, 1)
    assert apresentada.filtros.categorias == ("educacao",)
    assert apresentada.limitacoes == ("sem causalidade",)


def test_composicao_preserva_ausencia_conflito_e_revisao():
    ausencia = adaptar_resultado_ferramenta_recuperacao(ResultadoFerramenta(StatusFerramenta.SUCESSO))
    assert ausencia.estado is EstadoRecuperacao.AUSENCIA
    assert ausencia.revisao_necessaria is True

    erro = ErroFerramenta("CONFLITO", "fontes divergentes")
    conflito = adaptar_resultado_ferramenta_recuperacao(ResultadoFerramenta(StatusFerramenta.REVISAO_HUMANA, erro=erro))
    assert conflito.estado is EstadoRecuperacao.CONFLITO
    assert conflito.revisao_necessaria is True
    assert not conflito.evidencias

    snapshot = SnapshotIndicadores(
        PeriodoIndicadores(date(2026, 1, 1), date(2026, 1, 31)),
        FiltrosIndicadores(),
        "gold-v1",
        estado=EstadoIndicadores.AUSENTE,
        revisao_necessaria=True,
        motivo="sem dados Gold",
    )
    apresentada = apresentar_minuta_gerencial(MinutaGerencial(snapshot, "Revisar", revisao_necessaria=True))
    assert apresentada.revisao_necessaria is True
    assert apresentada.motivo == "sem dados Gold"

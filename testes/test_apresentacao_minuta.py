from datetime import date

import pytest

from engenharia_dados.relatorios import (
    ApresentacaoMinuta,
    EstadoIndicadores,
    FiltrosIndicadores,
    MinutaGerencial,
    PeriodoIndicadores,
    SnapshotIndicadores,
    apresentar_minuta_gerencial,
)


def _periodo():
    return PeriodoIndicadores(date(2026, 1, 1), date(2026, 1, 31))


def _filtros():
    return FiltrosIndicadores(("A",), ("aberta",), ("web",))


def test_apresentacao_ordena_indicadores_e_preserva_denominadores():
    snapshot = SnapshotIndicadores(_periodo(), _filtros(), "gold-v1", {"z": 2, "a": True}, {"z": 10, "a": None})
    apresentada = apresentar_minuta_gerencial(MinutaGerencial(snapshot, "Resumo", ("limite conhecido",)))
    assert isinstance(apresentada, ApresentacaoMinuta)
    assert apresentada.indicadores == (("a", True), ("z", 2))
    assert apresentada.denominadores == (("a", None), ("z", 10))
    assert apresentada.periodo == _periodo()
    assert apresentada.filtros == _filtros()
    assert apresentada.versao_dados == "gold-v1"
    assert apresentada.limitacoes == ("limite conhecido",)


def test_apresentacao_sinaliza_snapshot_ausente_e_motivo():
    snapshot = SnapshotIndicadores(_periodo(), _filtros(), "gold-v1", estado=EstadoIndicadores.AUSENTE, revisao_necessaria=True, motivo="sem dados")
    apresentada = apresentar_minuta_gerencial(MinutaGerencial(snapshot, "Sem dados", revisao_necessaria=True))
    assert apresentada.revisao_necessaria is True
    assert apresentada.motivo == "sem dados"
    assert apresentada.indicadores == ()


def test_apresentacao_preserva_revisao_da_minuta():
    snapshot = SnapshotIndicadores(_periodo(), _filtros(), "gold-v1", {"total": 1})
    apresentada = apresentar_minuta_gerencial(MinutaGerencial(snapshot, "Revisar", revisao_necessaria=True))
    assert apresentada.revisao_necessaria is True
    assert apresentada.motivo is None


def test_apresentacao_isola_json_aninhado():
    origem = {"total": {"valor": 1}}
    snapshot = SnapshotIndicadores(_periodo(), _filtros(), "gold-v1", origem)
    apresentada = apresentar_minuta_gerencial(MinutaGerencial(snapshot, "Resumo"))
    origem["total"]["valor"] = 99
    assert apresentada.indicadores == (("total", {"valor": 1}),)
    with pytest.raises(TypeError):
        apresentada.indicadores[0][1]["valor"] = 3


def test_apresentacao_rejeita_tipo_invalido():
    with pytest.raises(TypeError):
        apresentar_minuta_gerencial(object())

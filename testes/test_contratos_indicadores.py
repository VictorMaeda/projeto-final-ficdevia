from datetime import date

import pytest

from engenharia_dados.relatorios.contratos_indicadores import (
    EstadoIndicadores,
    FiltrosIndicadores,
    MinutaGerencial,
    PeriodoIndicadores,
    SnapshotIndicadores,
)


def _periodo():
    return PeriodoIndicadores(date(2026, 1, 1), date(2026, 1, 31))


def _snapshot(**kwargs):
    valores = {
        "periodo": _periodo(),
        "filtros": FiltrosIndicadores(categorias=("matricula",), canais_origem=("portal",)),
        "versao_dados": "gold-2026-01",
        "indicadores": {"total_solicitacoes": 12, "tempo_medio_processamento_ms": 4.5},
        "denominadores": {"total_solicitacoes": 12},
    }
    valores.update(kwargs)
    return SnapshotIndicadores(**valores)


def test_snapshot_preserva_periodo_filtros_versao_e_indicadores():
    snapshot = _snapshot()
    assert snapshot.periodo.inicio == date(2026, 1, 1)
    assert snapshot.filtros.categorias == ("matricula",)
    assert snapshot.versao_dados == "gold-2026-01"
    assert snapshot.indicadores["total_solicitacoes"] == 12


def test_periodo_invalido_e_rejeitado():
    with pytest.raises(ValueError):
        PeriodoIndicadores(date(2026, 2, 1), date(2026, 1, 31))


def test_filtros_rejeitam_vazios_e_duplicidades():
    with pytest.raises((TypeError, ValueError)):
        FiltrosIndicadores(categorias=("",))
    with pytest.raises(ValueError):
        FiltrosIndicadores(categorias=("matricula", "matricula"))


def test_denominador_zero_pode_ser_preservado_com_ausencia_explicita():
    snapshot = _snapshot(
        indicadores={}, denominadores={"total_solicitacoes": 0},
        estado=EstadoIndicadores.AUSENTE, revisao_necessaria=True, motivo="sem dados",
    )
    assert snapshot.denominadores["total_solicitacoes"] == 0


def test_snapshot_completo_nao_aceita_indicadores_vazios():
    with pytest.raises(ValueError):
        _snapshot(indicadores={})


def test_ausencia_exige_revisao_e_minuta_referencia_snapshot():
    snapshot = _snapshot(estado=EstadoIndicadores.AUSENTE, revisao_necessaria=True, motivo="sem dados")
    with pytest.raises(ValueError):
        MinutaGerencial(snapshot, "Sem dados disponiveis")
    minuta = MinutaGerencial(snapshot, "Sem dados disponiveis", ("revisao manual",), True)
    assert minuta.snapshot is snapshot


def test_minuta_nao_aceita_texto_vazio_ou_limitacoes_duplicadas():
    snapshot = _snapshot()
    with pytest.raises(ValueError):
        MinutaGerencial(snapshot, " ")
    with pytest.raises(ValueError):
        MinutaGerencial(snapshot, "Resumo", ("limite", "limite"))


def test_json_e_unicode_sao_copiados_sem_session_ou_agente():
    dados = {"ativo": True, "texto": "Ação — Cuiabá", "valor": None}
    snapshot = _snapshot(indicadores=dados)
    dados["ativo"] = False
    assert snapshot.indicadores == {"ativo": True, "texto": "Ação — Cuiabá", "valor": None}
    assert not hasattr(snapshot, "sessao")
    with pytest.raises(TypeError):
        snapshot.indicadores["ativo"] = False
    with pytest.raises(TypeError):
        snapshot.indicadores["aninhado"] = {"x": 1}

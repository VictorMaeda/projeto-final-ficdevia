from datetime import date

import pytest

from engenharia_dados.relatorios import (
    EstadoIndicadores,
    FiltrosIndicadores,
    PeriodoIndicadores,
    adaptar_metricas_gold,
)


def _registro(**kwargs):
    valor = {
        "data_ref": date(2026, 1, 2), "categoria": "matricula", "situacao": "aberta",
        "canal_origem": "portal", "total_solicitacoes": 3, "total_duplicadas_evitadas": 1,
        "total_pendencias": 2, "total_dados_ausentes": 0,
        "tempo_medio_processamento_ms": 12.5, "denominador_total": 3,
    }
    valor.update(kwargs)
    return valor


def _args():
    return {
        "periodo": PeriodoIndicadores(date(2026, 1, 1), date(2026, 1, 31)),
        "filtros": FiltrosIndicadores(categorias=("matricula",)),
        "versao_dados": "gold-2026-01",
        "batch_id": "gold-batch-1",
    }


def test_adapta_registro_gold_preservando_campos_reais():
    snapshot = adaptar_metricas_gold((_registro(),), **_args())
    registro = snapshot.indicadores["registros"][0]
    assert registro["data_ref"] == "2026-01-02"
    assert registro["total_solicitacoes"] == 3
    assert registro["tempo_medio_processamento_ms"] == 12.5
    assert snapshot.denominadores["registros"][0]["denominador_total"] == 3
    assert snapshot.batch_id == "gold-batch-1"


def test_multiplos_registros_sao_ordenados_deterministicamente():
    primeiro = _registro(data_ref=date(2026, 1, 3), categoria="z")
    segundo = _registro(data_ref=date(2026, 1, 1), categoria="a")
    snapshot = adaptar_metricas_gold((primeiro, segundo), **_args())
    assert [linha["categoria"] for linha in snapshot.indicadores["registros"]] == ["a", "z"]


def test_lista_vazia_gera_ausencia_explicita():
    snapshot = adaptar_metricas_gold((), **_args())
    assert snapshot.estado is EstadoIndicadores.AUSENTE
    assert snapshot.revisao_necessaria
    assert snapshot.denominadores == {}


def test_denominador_zero_e_dado_incompleto_sao_preservados_sem_inferencia():
    registro = _registro(denominador_total=0, tempo_medio_processamento_ms=None)
    snapshot = adaptar_metricas_gold((registro,), **_args())
    linha = snapshot.indicadores["registros"][0]
    assert linha["denominador_total"] == 0
    assert linha["tempo_medio_processamento_ms"] is None


def test_campos_desconhecidos_ou_ausentes_sao_rejeitados():
    with pytest.raises(ValueError):
        adaptar_metricas_gold((_registro(indicador_inventado=1),), **_args())
    registro = _registro()
    del registro["total_pendencias"]
    with pytest.raises(ValueError):
        adaptar_metricas_gold((registro,), **_args())


@pytest.mark.parametrize("campo", ["categoria", "situacao", "canal_origem"])
def test_dimensao_categorica_ausente_e_rejeitada(campo):
    registro = _registro()
    del registro[campo]
    with pytest.raises(ValueError):
        adaptar_metricas_gold((registro,), **_args())


@pytest.mark.parametrize(
    "campo, valor",
    [
        ("categoria", None),
        ("categoria", 7),
        ("categoria", "   "),
        ("situacao", None),
        ("situacao", 7),
        ("situacao", "   "),
        ("canal_origem", None),
        ("canal_origem", 7),
        ("canal_origem", "   "),
    ],
)
def test_dimensao_categorica_invalida_e_rejeitada(campo, valor):
    with pytest.raises(TypeError):
        adaptar_metricas_gold((_registro(**{campo: valor}),), **_args())


@pytest.mark.parametrize(
    "alteracao",
    [
        {"total_solicitacoes": 1.5},
        {"denominador_total": True},
        {"tempo_medio_processamento_ms": float("nan")},
        {"tempo_medio_processamento_ms": float("inf")},
        {"denominador_total": -1},
        {"data_ref": date(2025, 12, 31)},
    ],
)
def test_rejeita_tipo_valor_nao_finito_ou_data_fora_do_periodo(alteracao):
    with pytest.raises((TypeError, ValueError)):
        adaptar_metricas_gold((_registro(**alteracao),), **_args())


def test_entradas_nao_sao_mutadas_e_nao_ha_session():
    registro = _registro()
    adaptar_metricas_gold((registro,), **_args())
    assert registro["data_ref"] == date(2026, 1, 2)
    assert not hasattr(adaptar_metricas_gold, "sessao")

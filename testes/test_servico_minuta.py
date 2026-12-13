from datetime import date

import pytest

from engenharia_dados.relatorios import (
    EstadoIndicadores,
    FiltrosIndicadores,
    PeriodoIndicadores,
    SnapshotIndicadores,
    gerar_minuta_gerencial,
)


class ProvedorFake:
    def __init__(self, resposta="Resumo fundamentado"):
        self.resposta = resposta
        self.instrucoes = []

    def gerar(self, instrucao):
        self.instrucoes.append(instrucao)
        return self.resposta


def _snapshot(indicadores=None, **kwargs):
    denominadores = kwargs.pop("denominadores", {"registros": 2})
    return SnapshotIndicadores(
        PeriodoIndicadores(date(2026, 1, 1), date(2026, 1, 31)),
        FiltrosIndicadores(("educacao",), ("aberta",), ("web",)),
        "gold-v1",
        indicadores if indicadores is not None else {"total": 2},
        denominadores,
        **kwargs,
    )


def test_servico_preserva_snapshot_e_chama_provedor_uma_vez():
    snapshot = _snapshot()
    provedor = ProvedorFake()
    minuta = gerar_minuta_gerencial(snapshot, provedor, limitacoes=("sem causalidade",))
    assert minuta.snapshot is snapshot
    assert minuta.texto == "Resumo fundamentado"
    assert minuta.limitacoes == ("sem causalidade",)
    assert minuta.revisao_necessaria is False
    assert len(provedor.instrucoes) == 1
    assert '"versao_dados":"gold-v1"' in provedor.instrucoes[0]
    assert "Nao invente numeros" in provedor.instrucoes[0]


def test_instrucao_e_deterministica():
    p1, p2 = ProvedorFake(), ProvedorFake()
    gerar_minuta_gerencial(_snapshot({"z": 1, "a": True}), p1, limitacoes=("L",))
    gerar_minuta_gerencial(_snapshot({"a": True, "z": 1}), p2, limitacoes=("L",))
    assert p1.instrucoes == p2.instrucoes


def test_snapshot_ausente_mantem_revisao_e_nao_inventa_indicadores():
    snapshot = _snapshot(
        {},
        denominadores={},
        estado=EstadoIndicadores.AUSENTE,
        revisao_necessaria=True,
        motivo="sem dados",
        batch_id="batch-2026-01",
    )
    provedor = ProvedorFake("Nao ha dados suficientes para uma minuta factual.")
    minuta = gerar_minuta_gerencial(snapshot, provedor)
    assert minuta.snapshot is snapshot
    assert minuta.revisao_necessaria is True
    assert snapshot.indicadores == {}
    assert "ausente" in provedor.instrucoes[0]
    assert '"motivo":"sem dados"' in provedor.instrucoes[0]
    assert '"batch_id":"batch-2026-01"' in provedor.instrucoes[0]


@pytest.mark.parametrize("resposta", ["", "   ", 123, None])
def test_resposta_invalida_e_rejeitada(resposta):
    with pytest.raises(ValueError):
        gerar_minuta_gerencial(_snapshot(), ProvedorFake(resposta))


def test_excecao_do_provedor_e_preservada():
    class Falha:
        def gerar(self, instrucao):
            raise RuntimeError("indisponivel")

    with pytest.raises(RuntimeError, match="indisponivel"):
        gerar_minuta_gerencial(_snapshot(), Falha())


def test_tipo_de_snapshot_e_limitacoes_sao_validados():
    with pytest.raises(TypeError):
        gerar_minuta_gerencial(object(), ProvedorFake())
    with pytest.raises(TypeError):
        gerar_minuta_gerencial(_snapshot(), ProvedorFake(), limitacoes=["x"])

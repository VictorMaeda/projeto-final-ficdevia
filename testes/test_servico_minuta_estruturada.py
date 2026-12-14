from datetime import date

import pytest

from engenharia_dados.relatorios import (
    EstadoIndicadores,
    FiltrosIndicadores,
    PeriodoIndicadores,
    RespostaMinutaEstruturada,
    SnapshotIndicadores,
    gerar_minuta_gerencial_estruturada,
)


def _snapshot(indicadores=None, **kwargs):
    denominadores = kwargs.pop("denominadores", {"registros": 2})
    return SnapshotIndicadores(
        PeriodoIndicadores(date(2026, 1, 1), date(2026, 1, 31)),
        FiltrosIndicadores(("educacao",), ("aberta",), ("web",)),
        "gold-v1",
        indicadores if indicadores is not None else {"total": 2, "taxa": 0.5},
        denominadores,
        **kwargs,
    )


class ProvedorFake:
    def __init__(self, resposta):
        self.resposta = resposta
        self.chamadas = 0

    def gerar_minuta(self, instrucao):
        self.chamadas += 1
        return self.resposta


def test_resposta_estruturada_valida_e_preserva_snapshot():
    snapshot = _snapshot()
    provedor = ProvedorFake(RespostaMinutaEstruturada("Total: 2; taxa: 0.5", {"taxa": 0.5, "total": 2}))
    minuta = gerar_minuta_gerencial_estruturada(snapshot, provedor)
    assert minuta.snapshot is snapshot
    assert minuta.texto == "Total: 2; taxa: 0.5"
    assert provedor.chamadas == 1


def test_chaves_em_ordem_diferente_sao_equivalentes():
    snapshot = _snapshot({"a": {"valor": 1}, "b": [True, None]})
    resposta = RespostaMinutaEstruturada("ok", {"b": [True, None], "a": {"valor": 1}})
    assert gerar_minuta_gerencial_estruturada(snapshot, ProvedorFake(resposta)).texto == "ok"


@pytest.mark.parametrize(
    "referenciados",
    [{"total": 3, "taxa": 0.5}, {"total": True, "taxa": 0.5}, {"total": 2}],
)
def test_rejeita_valor_ou_conjunto_de_indicadores_invalido(referenciados):
    resposta = RespostaMinutaEstruturada("ok", referenciados)
    with pytest.raises(ValueError):
        gerar_minuta_gerencial_estruturada(_snapshot(), ProvedorFake(resposta))


def test_rejeita_indicador_extra():
    resposta = RespostaMinutaEstruturada("ok", {"total": 2, "taxa": 0.5, "extra": 1})
    with pytest.raises(ValueError, match="corresponder"):
        gerar_minuta_gerencial_estruturada(_snapshot(), ProvedorFake(resposta))


def test_snapshot_ausente_nao_aceita_indicadores_e_preserva_revisao():
    snapshot = _snapshot(
        {}, denominadores={}, estado=EstadoIndicadores.AUSENTE, revisao_necessaria=True, motivo="sem dados"
    )
    resposta = RespostaMinutaEstruturada("Sem dados para análise.", {})
    minuta = gerar_minuta_gerencial_estruturada(snapshot, ProvedorFake(resposta), limitacoes=("sem dados",))
    assert minuta.revisao_necessaria is True
    assert minuta.limitacoes == ("sem dados",)

    invalida = RespostaMinutaEstruturada("Há 1 registro.", {"total": 1})
    with pytest.raises(ValueError):
        gerar_minuta_gerencial_estruturada(snapshot, ProvedorFake(invalida))


@pytest.mark.parametrize("texto", ["Total: 99", "Taxa: 99,9%", "Saldo: -4"])
def test_numeros_nao_presentes_no_snapshot_exigem_revisao(texto):
    snapshot = _snapshot({"total": 2, "taxa": 0.5}, denominadores={"total": 2})
    resposta = RespostaMinutaEstruturada(texto, {"total": 2, "taxa": 0.5})
    minuta = gerar_minuta_gerencial_estruturada(snapshot, ProvedorFake(resposta))
    assert minuta.revisao_necessaria is True


def test_numeros_presentes_percentual_data_e_negativo_nao_sao_rejeitados():
    snapshot = _snapshot(
        {"total": -4, "taxa": 0.5, "data": "2026-01-15"},
        denominadores={"total": 2},
    )
    resposta = RespostaMinutaEstruturada(
        "Total: -4; taxa: 50%; periodo 2026-01-15; denominador 2",
        {"total": -4, "taxa": 0.5, "data": "2026-01-15"},
    )
    minuta = gerar_minuta_gerencial_estruturada(snapshot, ProvedorFake(resposta))
    assert minuta.revisao_necessaria is False


def test_numero_relacionado_em_limitacao_e_preservado_sem_revisao():
    indicadores = {"total": 2, "taxa": 0.5}
    denominadores = {"total": 2}
    snapshot = _snapshot(indicadores, denominadores=denominadores)
    limitacoes = ("O limite operacional aplicado foi 2 registros.",)
    resposta = RespostaMinutaEstruturada(
        "Total: 2; limite operacional: 2 registros.",
        {"total": 2, "taxa": 0.5},
    )

    minuta = gerar_minuta_gerencial_estruturada(
        snapshot,
        ProvedorFake(resposta),
        limitacoes=limitacoes,
    )

    assert minuta.revisao_necessaria is False
    assert minuta.snapshot is snapshot
    assert minuta.limitacoes == limitacoes
    assert snapshot.indicadores == indicadores
    assert snapshot.denominadores == denominadores


def test_numero_nao_relacionado_em_limitacao_nao_e_liberado():
    snapshot = _snapshot({"total": 2}, denominadores={"total": 2})
    resposta = RespostaMinutaEstruturada("Código externo 999.", {"total": 2})

    minuta = gerar_minuta_gerencial_estruturada(
        snapshot,
        ProvedorFake(resposta),
        limitacoes=("Código externo 999 não faz parte do snapshot.",),
    )

    assert minuta.revisao_necessaria is True


@pytest.mark.parametrize("resposta", [None, "texto", {"texto": "ok"}])
def test_rejeita_resposta_fora_do_contrato(resposta):
    with pytest.raises(TypeError):
        gerar_minuta_gerencial_estruturada(_snapshot(), ProvedorFake(resposta))


def test_dto_rejeita_texto_vazio_e_preserva_json_imutavel():
    with pytest.raises(ValueError):
        RespostaMinutaEstruturada(" ", {})
    resposta = RespostaMinutaEstruturada("ok", {"total": 2})
    with pytest.raises(TypeError):
        resposta.indicadores_referenciados["total"] = 3

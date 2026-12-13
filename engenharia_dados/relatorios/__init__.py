"""Contratos puros para relatórios gerenciais e indicadores."""

from .adaptador_metricas import adaptar_metricas_gold
from .apresentacao_minuta import ApresentacaoMinuta, apresentar_minuta_gerencial
from .contratos_indicadores import (
    EstadoIndicadores,
    FiltrosIndicadores,
    MinutaGerencial,
    PeriodoIndicadores,
    SnapshotIndicadores,
)

__all__ = [
    "ApresentacaoMinuta",
    "EstadoIndicadores",
    "FiltrosIndicadores",
    "MinutaGerencial",
    "PeriodoIndicadores",
    "SnapshotIndicadores",
    "adaptar_metricas_gold",
    "apresentar_minuta_gerencial",
]

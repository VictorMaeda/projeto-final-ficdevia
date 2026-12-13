"""Contratos puros para relatórios gerenciais e indicadores."""

from .adaptador_metricas import adaptar_metricas_gold
from .contratos_indicadores import (
    EstadoIndicadores,
    FiltrosIndicadores,
    MinutaGerencial,
    PeriodoIndicadores,
    SnapshotIndicadores,
)

__all__ = [
    "EstadoIndicadores",
    "FiltrosIndicadores",
    "MinutaGerencial",
    "PeriodoIndicadores",
    "SnapshotIndicadores",
    "adaptar_metricas_gold",
]

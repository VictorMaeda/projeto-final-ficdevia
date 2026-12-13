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
from .servico_minuta import ProvedorTexto, gerar_minuta_gerencial

__all__ = [
    "ApresentacaoMinuta",
    "EstadoIndicadores",
    "FiltrosIndicadores",
    "MinutaGerencial",
    "PeriodoIndicadores",
    "ProvedorTexto",
    "SnapshotIndicadores",
    "adaptar_metricas_gold",
    "apresentar_minuta_gerencial",
    "gerar_minuta_gerencial",
]

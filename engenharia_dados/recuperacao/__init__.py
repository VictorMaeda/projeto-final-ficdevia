"""Contratos puros para a recuperação contextual do RF05."""

from .contratos_recuperacao import (
    CitacaoRecuperada,
    EntradaRecuperacao,
    EstadoRecuperacao,
    EvidenciaRecuperada,
    Recuperador,
    ResultadoRecuperacao,
)
from .politica_elegibilidade import (
    DecisaoElegibilidade,
    MotivoElegibilidade,
    SnapshotElegibilidade,
    avaliar_elegibilidade,
)

__all__ = [
    "CitacaoRecuperada",
    "DecisaoElegibilidade",
    "EntradaRecuperacao",
    "EstadoRecuperacao",
    "EvidenciaRecuperada",
    "MotivoElegibilidade",
    "Recuperador",
    "ResultadoRecuperacao",
    "SnapshotElegibilidade",
    "avaliar_elegibilidade",
]

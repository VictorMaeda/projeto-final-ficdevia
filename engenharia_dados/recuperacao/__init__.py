"""Contratos puros para a recuperação contextual do RF05."""

from .adaptador_evidencia import (
    CandidatoInelegivel,
    SnapshotEvidenciaRecuperacao,
    adaptar_snapshot_evidencia,
)
from .adaptador_ferramenta import adaptar_resultado_ferramenta_recuperacao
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
from .selecao import selecionar_evidencias

__all__ = [
    "CandidatoInelegivel",
    "CitacaoRecuperada",
    "DecisaoElegibilidade",
    "EntradaRecuperacao",
    "EstadoRecuperacao",
    "EvidenciaRecuperada",
    "MotivoElegibilidade",
    "Recuperador",
    "ResultadoRecuperacao",
    "SnapshotElegibilidade",
    "SnapshotEvidenciaRecuperacao",
    "adaptar_resultado_ferramenta_recuperacao",
    "adaptar_snapshot_evidencia",
    "avaliar_elegibilidade",
    "selecionar_evidencias",
]

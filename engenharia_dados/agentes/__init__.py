"""Contratos puros para coordenação por agente."""

from .composicao_recuperacao_textual import ComposicaoRecuperacaoTextual
from .contratos_coordenacao import (
    CoordenadorAgente,
    EntradaFerramenta,
    ErroFerramenta,
    EspecificacaoFerramenta,
    EstadoExecucaoAgente,
    LimitesExecucao,
    ResultadoFerramenta,
    SnapshotExecucaoAgente,
    StatusFerramenta,
)
from .ferramenta_recuperacao_vetorial import (
    FerramentaRecuperacaoVetorial,
    adaptar_resultado_recuperacao,
)

__all__ = [
    "ComposicaoRecuperacaoTextual",
    "CoordenadorAgente",
    "EntradaFerramenta",
    "ErroFerramenta",
    "EspecificacaoFerramenta",
    "EstadoExecucaoAgente",
    "FerramentaRecuperacaoVetorial",
    "LimitesExecucao",
    "ResultadoFerramenta",
    "SnapshotExecucaoAgente",
    "StatusFerramenta",
    "adaptar_resultado_recuperacao",
]

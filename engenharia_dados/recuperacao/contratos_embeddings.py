"""Contratos puros para a fronteira de embeddings do RF05.

Os DTOs não calculam vetores, não acessam SQL e não conhecem pgvector. A
dimensão é declarada pelo chamador e deve ser confirmada pelo provedor.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Protocol, runtime_checkable


class ErroContratoEmbedding(ValueError):
    """Dados de entrada ou resposta incompatíveis com o contrato."""


def _modelo(valor: str) -> None:
    if not isinstance(valor, str) or not valor.strip():
        raise ErroContratoEmbedding("modelo_codigo deve ser texto não vazio")


def _dimensao(valor: int) -> None:
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < 1:
        raise ErroContratoEmbedding("dimensoes deve ser inteiro positivo")


def _vetor(valor: tuple[float, ...], dimensoes: int) -> None:
    if not isinstance(valor, tuple) or len(valor) != dimensoes:
        raise ErroContratoEmbedding("vetor possui dimensão incompatível")
    if any(
        isinstance(item, bool)
        or not isinstance(item, (int, float))
        or not math.isfinite(item)
        for item in valor
    ):
        raise ErroContratoEmbedding("vetor contém valor não numérico ou não finito")


@dataclass(frozen=True)
class SolicitacaoEmbedding:
    """Textos e modelo esperados para uma chamada de embeddings."""

    textos: tuple[str, ...]
    modelo_codigo: str
    dimensoes: int

    def __post_init__(self) -> None:
        _modelo(self.modelo_codigo)
        _dimensao(self.dimensoes)
        if not isinstance(self.textos, tuple) or not self.textos:
            raise ErroContratoEmbedding("textos deve ser tupla não vazia")
        if any(not isinstance(texto, str) or not texto.strip() for texto in self.textos):
            raise ErroContratoEmbedding("textos deve conter somente textos não vazios")


@dataclass(frozen=True)
class RespostaEmbeddings:
    """Vetores associados posicionalmente aos textos da solicitação."""

    modelo_codigo: str
    dimensoes: int
    vetores: tuple[tuple[float, ...], ...]

    def __post_init__(self) -> None:
        _modelo(self.modelo_codigo)
        _dimensao(self.dimensoes)
        if not isinstance(self.vetores, tuple) or not self.vetores:
            raise ErroContratoEmbedding("vetores deve ser tupla não vazia")
        for vetor in self.vetores:
            _vetor(vetor, self.dimensoes)


@runtime_checkable
class ProvedorEmbeddings(Protocol):
    """Fronteira injetável para provedores de embeddings."""

    def gerar(self, solicitacao: SolicitacaoEmbedding) -> RespostaEmbeddings:
        """Gera vetores na mesma ordem dos textos solicitados."""
        ...

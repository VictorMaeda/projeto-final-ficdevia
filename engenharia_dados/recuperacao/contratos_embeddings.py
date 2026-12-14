"""Contratos puros para a fronteira de embeddings do RF05.

Os DTOs não calculam vetores, não acessam SQL e não conhecem pgvector. A
dimensão é declarada pelo chamador e deve ser confirmada pelo provedor.
"""

from __future__ import annotations

import math
import re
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


@dataclass(frozen=True)
class SolicitacaoEmbeddingTrecho:
    """Identidade e conteúdo efetivo de um trecho físico."""

    trecho_id: int
    conteudo: str
    versao_segmentacao: str
    sha256: str | None = None

    def __post_init__(self) -> None:
        if isinstance(self.trecho_id, bool) or not isinstance(self.trecho_id, int):
            raise ErroContratoEmbedding("trecho_id deve ser inteiro")
        if self.trecho_id < 1:
            raise ErroContratoEmbedding("trecho_id deve ser positivo")
        if not isinstance(self.conteudo, str) or not self.conteudo.strip():
            raise ErroContratoEmbedding("conteudo do trecho deve ser texto não vazio")
        if not isinstance(self.versao_segmentacao, str) or not self.versao_segmentacao.strip():
            raise ErroContratoEmbedding("versao_segmentacao deve ser texto não vazio")
        if self.sha256 is not None and (
            not isinstance(self.sha256, str)
            or re.fullmatch(r"[0-9a-fA-F]{64}", self.sha256) is None
        ):
            raise ErroContratoEmbedding("sha256 do trecho deve ser hexadecimal de 64 caracteres")


@dataclass(frozen=True)
class EmbeddingTrecho:
    """Vetor associado explicitamente a um trecho físico."""

    trecho_id: int
    sha256: str | None
    modelo_codigo: str
    dimensoes: int
    vetor: tuple[float, ...]

    def __post_init__(self) -> None:
        if isinstance(self.trecho_id, bool) or not isinstance(self.trecho_id, int):
            raise ErroContratoEmbedding("trecho_id deve ser inteiro")
        if self.trecho_id < 1:
            raise ErroContratoEmbedding("trecho_id deve ser positivo")
        if self.sha256 is not None and (
            not isinstance(self.sha256, str)
            or re.fullmatch(r"[0-9a-fA-F]{64}", self.sha256) is None
        ):
            raise ErroContratoEmbedding("sha256 do trecho deve ser hexadecimal de 64 caracteres")
        _modelo(self.modelo_codigo)
        _dimensao(self.dimensoes)
        _vetor(self.vetor, self.dimensoes)


@runtime_checkable
class ProvedorEmbeddings(Protocol):
    """Fronteira injetável para provedores de embeddings."""

    def gerar(self, solicitacao: SolicitacaoEmbedding) -> RespostaEmbeddings:
        """Gera vetores na mesma ordem dos textos solicitados."""
        ...

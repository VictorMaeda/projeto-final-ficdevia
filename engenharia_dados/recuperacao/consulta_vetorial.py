"""Contratos puros para a consulta da função vetorial do RF05."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from .contratos_embeddings import ErroContratoEmbedding


@dataclass(frozen=True)
class SolicitacaoConsultaVetorial:
    modelo_codigo: str
    dimensoes: int
    vetor: tuple[float, ...]
    limite: int = 5

    def __post_init__(self) -> None:
        if not isinstance(self.modelo_codigo, str) or not self.modelo_codigo.strip():
            raise ValueError("modelo_codigo deve ser texto não vazio")
        if isinstance(self.dimensoes, bool) or not isinstance(self.dimensoes, int) or self.dimensoes < 1:
            raise ValueError("dimensoes deve ser inteiro positivo")
        if not isinstance(self.vetor, tuple) or len(self.vetor) != self.dimensoes:
            raise ErroContratoEmbedding("vetor possui dimensão incompatível")
        if any(isinstance(item, bool) or not isinstance(item, (int, float)) or not math.isfinite(item) for item in self.vetor):
            raise ErroContratoEmbedding("vetor contém valor não numérico ou não finito")
        if isinstance(self.limite, bool) or not isinstance(self.limite, int) or not 1 <= self.limite <= 100:
            raise ValueError("limite deve estar entre 1 e 100")


@dataclass(frozen=True)
class TrechoVetorial:
    trecho_id: int
    conteudo: str
    identificador: str
    titulo: str | None
    url_origem: str | None
    distancia: float

    def __post_init__(self) -> None:
        if isinstance(self.trecho_id, bool) or not isinstance(self.trecho_id, int) or self.trecho_id < 1:
            raise ValueError("trecho_id deve ser inteiro positivo")
        if not isinstance(self.conteudo, str) or not self.conteudo:
            raise ValueError("conteudo deve ser texto não vazio")
        if not isinstance(self.identificador, str) or not self.identificador:
            raise ValueError("identificador deve ser texto não vazio")
        if self.titulo is not None and not isinstance(self.titulo, str):
            raise TypeError("titulo deve ser texto ou None")
        if self.url_origem is not None and not isinstance(self.url_origem, str):
            raise TypeError("url_origem deve ser texto ou None")
        if isinstance(self.distancia, bool) or not isinstance(self.distancia, (int, float)) or not math.isfinite(self.distancia):
            raise ValueError("distancia deve ser número finito")


class AdaptadorConsultaVetorial:
    """Valida linhas já retornadas pela função PostgreSQL, sem executar SQL."""

    @staticmethod
    def adaptar(linhas: Sequence[Any]) -> tuple[TrechoVetorial, ...]:
        if not isinstance(linhas, Sequence) or isinstance(linhas, (str, bytes)):
            raise TypeError("linhas deve ser uma sequência")
        resultado: list[TrechoVetorial] = []
        for linha in linhas:
            valores = linha if isinstance(linha, (tuple, list)) else (
                getattr(linha, "trecho_id", None),
                getattr(linha, "conteudo", None),
                getattr(linha, "identificador", None),
                getattr(linha, "titulo", None),
                getattr(linha, "url_origem", None),
                getattr(linha, "distancia", None),
            )
            if len(valores) != 6:
                raise ValueError("linha vetorial deve conter seis colunas")
            resultado.append(TrechoVetorial(*valores))
        return tuple(resultado)

"""Política pura de elegibilidade de candidatos do RF05."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

_HASH_RE = re.compile(r"^[0-9a-f]{64}$")


class MotivoElegibilidade(StrEnum):
    ELEGIVEL = "elegivel"
    NAO_AUTORIZADA = "fonte_nao_autorizada"
    VERSAO_NAO_VIGENTE = "versao_nao_vigente"
    FONTE_NAO_CONFIAVEL = "fonte_nao_confiavel"
    GERACAO_NAO_CONCLUIDA = "geracao_nao_concluida"
    CHUNK_NAO_INDEXAVEL = "chunk_nao_indexavel"
    PROVENIENCIA_INCONSISTENTE = "proveniencia_inconsistente"


@dataclass(frozen=True)
class SnapshotElegibilidade:
    """Dados escalares carregados por uma camada externa, sem objetos ORM."""

    autorizado: bool | None
    vigente: bool | None
    nao_confiavel: bool | None
    estado_geracao: str | None
    tecnicamente_indexavel: bool | None
    versao_documento_id: int | None
    geracao_id: int | None
    generation_id: str | None
    chunk_id: str | None
    chunk_fingerprint: str | None
    chunk_geracao_id: int | None = None
    chunk_versao_documento_id: int | None = None
    chunk_generation_id: str | None = None

    def __post_init__(self) -> None:
        for nome in ("autorizado", "vigente", "nao_confiavel", "tecnicamente_indexavel"):
            valor = getattr(self, nome)
            if valor is not None and not isinstance(valor, bool):
                raise TypeError(f"{nome} deve ser bool ou None")
        for nome in ("versao_documento_id", "geracao_id"):
            valor = getattr(self, nome)
            if valor is not None and (isinstance(valor, bool) or not isinstance(valor, int) or valor < 1):
                raise ValueError(f"{nome} deve ser inteiro positivo ou None")
        for nome in ("generation_id", "chunk_id", "chunk_fingerprint", "chunk_generation_id"):
            valor = getattr(self, nome)
            if valor is not None and (not isinstance(valor, str) or _HASH_RE.fullmatch(valor) is None):
                raise ValueError(f"{nome} deve ser SHA-256 hexadecimal minusculo ou None")


@dataclass(frozen=True)
class DecisaoElegibilidade:
    elegivel: bool
    motivo: MotivoElegibilidade

    def __post_init__(self) -> None:
        if not isinstance(self.elegivel, bool):
            raise TypeError("elegivel deve ser booleano")
        if not isinstance(self.motivo, MotivoElegibilidade):
            raise TypeError("motivo deve ser MotivoElegibilidade")
        if self.elegivel != (self.motivo is MotivoElegibilidade.ELEGIVEL):
            raise ValueError("elegivel e motivo sao inconsistentes")


def avaliar_elegibilidade(snapshot: SnapshotElegibilidade) -> DecisaoElegibilidade:
    """Avalia um candidato sem consultar ou alterar qualquer estado externo."""
    if not isinstance(snapshot, SnapshotElegibilidade):
        raise TypeError("snapshot deve ser SnapshotElegibilidade")
    if snapshot.autorizado is not True:
        return DecisaoElegibilidade(False, MotivoElegibilidade.NAO_AUTORIZADA)
    if snapshot.vigente is not True:
        return DecisaoElegibilidade(False, MotivoElegibilidade.VERSAO_NAO_VIGENTE)
    if snapshot.nao_confiavel is not False:
        return DecisaoElegibilidade(False, MotivoElegibilidade.FONTE_NAO_CONFIAVEL)
    if snapshot.estado_geracao != "concluida":
        return DecisaoElegibilidade(False, MotivoElegibilidade.GERACAO_NAO_CONCLUIDA)
    if snapshot.tecnicamente_indexavel is not True:
        return DecisaoElegibilidade(False, MotivoElegibilidade.CHUNK_NAO_INDEXAVEL)
    if any(
        valor is None
        for valor in (
            snapshot.versao_documento_id,
            snapshot.geracao_id,
            snapshot.generation_id,
            snapshot.chunk_id,
            snapshot.chunk_fingerprint,
            snapshot.chunk_geracao_id,
            snapshot.chunk_versao_documento_id,
            snapshot.chunk_generation_id,
        )
    ):
        return DecisaoElegibilidade(False, MotivoElegibilidade.PROVENIENCIA_INCONSISTENTE)
    if snapshot.chunk_geracao_id != snapshot.geracao_id:
        return DecisaoElegibilidade(False, MotivoElegibilidade.PROVENIENCIA_INCONSISTENTE)
    if snapshot.chunk_versao_documento_id != snapshot.versao_documento_id:
        return DecisaoElegibilidade(False, MotivoElegibilidade.PROVENIENCIA_INCONSISTENTE)
    if snapshot.chunk_generation_id != snapshot.generation_id:
        return DecisaoElegibilidade(False, MotivoElegibilidade.PROVENIENCIA_INCONSISTENTE)
    return DecisaoElegibilidade(True, MotivoElegibilidade.ELEGIVEL)

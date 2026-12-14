# esquema basico para eventos de auditoria
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class StatusEtapa(StrEnum):
    INICIADA = "iniciada"
    CONCLUIDA = "concluida"
    FALHA = "falha"


class NovoEventoAuditoria(BaseModel):
    protocolo: str = Field(..., min_length=3, max_length=64)
    etapa: str = Field(..., min_length=2, max_length=100)
    status: StatusEtapa
    ferramenta: str | None = Field(default=None, max_length=120)
    fontes: list[str] = Field(default_factory=list)
    modelo: str | None = Field(default=None, max_length=80)
    versao_prompt: str | None = Field(default=None, max_length=80)
    duracao_ms: int | None = Field(default=None, ge=0)
    tentativa: int = Field(default=1, ge=1)
    erro: str | None = Field(default=None)
    autor_id: str | None = Field(default=None, max_length=100)
    decisao_humana: str | None = Field(default=None, max_length=50)
    execucao_id: int | None = Field(default=None)
    detalhes: dict[str, Any] = Field(default_factory=dict)

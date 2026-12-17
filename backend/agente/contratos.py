from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field


class Evidencia(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    id: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=300)
    content: str = Field(min_length=1, max_length=8000)
    url: str = Field(default="", max_length=2000)


class ConsultaDocumental(BaseModel):
    model_config = ConfigDict(extra="forbid")
    estado: Literal["evidencia", "ausente", "revisao_necessaria", "indisponivel"]
    evidencias: list[Evidencia] = Field(default_factory=list, max_length=8)


class RecuperadorDocumental(Protocol):
    def buscar(self, pergunta: str, servico: str | None = None) -> ConsultaDocumental: ...


class RespostaEstruturada(BaseModel):
    model_config = ConfigDict(extra="forbid")
    texto: str = Field(min_length=1, max_length=6000)
    referencias: list[str] = Field(default_factory=list, max_length=12)
    necessita_revisao: bool = True
    fora_de_escopo: bool = False
    esclarecimento: Literal["servico", "documentos", "vagas", "eja", "protocolo"] | None = None


class ResultadoAgente(BaseModel):
    texto: str
    fontes: list[dict[str, str]] = Field(default_factory=list)
    revisao_necessaria: bool = True
    ferramentas: list[str] = Field(default_factory=list)
    modelo: str | None
    versao_prompt: str


@dataclass(frozen=True)
class EscolasMunicipio:
    municipio: str
    nomes: tuple[str, ...]


@dataclass
class FerramentasPortal:
    catalogo: Callable[[str], list[Evidencia]]
    protocolo: Callable[[str], dict[str, Any]]
    indicadores: Callable[[], dict[str, Any]]
    recuperador: RecuperadorDocumental | None = None
    dados_analiticos: Callable[[str], dict[str, Any]] | None = None
    localizar_escolas: Callable[[list[str], str], EscolasMunicipio | None] | None = None
    listar_solicitacoes: Callable[[int], list[dict[str, Any]]] | None = None

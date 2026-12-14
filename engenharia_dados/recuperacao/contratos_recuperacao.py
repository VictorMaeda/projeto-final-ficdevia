"""Contratos em memória para recuperação contextual do RF05.

Este módulo não conhece SQLAlchemy, pgvector, sessões ou provedores de modelo.
A camada de recuperação deverá preencher estes DTOs somente depois de aplicar
as políticas de autorização, vigência e confiabilidade das fontes.
"""

from __future__ import annotations

import math
import re
from copy import deepcopy
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Protocol, runtime_checkable

type JSONValue = None | bool | int | float | str | list["JSONValue"] | dict[str, "JSONValue"]
_HASH_RE = re.compile(r"^[0-9a-f]{64}$")
_LIMITE_MAXIMO = 100


class _ImmutableDict(dict):
    def _blocked(self, *args: Any, **kwargs: Any) -> None:
        raise TypeError("estrutura JSON imutavel")

    __setitem__ = __delitem__ = clear = pop = popitem = setdefault = update = __ior__ = _blocked


class _ImmutableList(list):
    def _blocked(self, *args: Any, **kwargs: Any) -> None:
        raise TypeError("estrutura JSON imutavel")

    __setitem__ = __delitem__ = append = clear = extend = insert = pop = remove = reverse = sort = __iadd__ = __imul__ = _blocked


class EstadoRecuperacao(StrEnum):
    EVIDENCIA = "evidencia"
    REVISAO_NECESSARIA = "revisao_necessaria"
    AUSENCIA = "ausencia"
    NAO_CONFIAVEL = "nao_confiavel"
    CONFLITO = "conflito"


def _validar_json(valor: Any, caminho: str = "$", ancestrais: set[int] | None = None) -> None:
    if ancestrais is None:
        ancestrais = set()
    if valor is None or isinstance(valor, (str, bool, int)):
        return
    if isinstance(valor, float):
        if not math.isfinite(valor):
            raise ValueError(f"valor float nao finito em {caminho}")
        return
    if isinstance(valor, (list, tuple)):
        identidade = id(valor)
        if identidade in ancestrais:
            raise ValueError(f"estrutura ciclica em {caminho}")
        ancestrais.add(identidade)
        try:
            for indice, item in enumerate(valor):
                _validar_json(item, f"{caminho}[{indice}]", ancestrais)
        finally:
            ancestrais.remove(identidade)
        return
    if isinstance(valor, dict):
        identidade = id(valor)
        if identidade in ancestrais:
            raise ValueError(f"estrutura ciclica em {caminho}")
        ancestrais.add(identidade)
        try:
            for chave, item in valor.items():
                if not isinstance(chave, str):
                    raise TypeError(f"chave nao string em {caminho}")
                _validar_json(item, f"{caminho}.{chave}", ancestrais)
        finally:
            ancestrais.remove(identidade)
        return
    raise TypeError(f"tipo JSON nao suportado em {caminho}: {type(valor).__name__}")


def _normalizar_json(valor: Any) -> JSONValue:
    if isinstance(valor, tuple):
        return _ImmutableList(_normalizar_json(item) for item in valor)
    if isinstance(valor, list):
        return _ImmutableList(_normalizar_json(item) for item in valor)
    if isinstance(valor, dict):
        return _ImmutableDict({chave: _normalizar_json(item) for chave, item in valor.items()})
    return valor


def _json_copiado(valor: dict[str, JSONValue], nome: str) -> dict[str, JSONValue]:
    if not isinstance(valor, dict):
        raise TypeError(f"{nome} deve ser um objeto JSON")
    _validar_json(valor, nome)
    return _normalizar_json(deepcopy(valor))


def _id_positivo(valor: int, nome: str) -> None:
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < 1:
        raise ValueError(f"{nome} deve ser inteiro positivo")


def _hash(valor: str, nome: str, *, opcional: bool = False) -> None:
    if valor is None and opcional:
        return
    if not isinstance(valor, str) or _HASH_RE.fullmatch(valor) is None:
        raise ValueError(f"{nome} deve ser SHA-256 hexadecimal minusculo")


@dataclass(frozen=True)
class EntradaRecuperacao:
    consulta: str
    limite: int = 10
    servico: str | None = None
    fontes: tuple[str, ...] = ()
    versoes_documento: tuple[int, ...] = ()
    exigir_vigente: bool = True
    excluir_nao_confiavel: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.consulta, str) or not self.consulta.strip():
            raise ValueError("consulta deve ser texto nao vazio")
        if isinstance(self.limite, bool) or not isinstance(self.limite, int):
            raise TypeError("limite deve ser inteiro")
        if not 1 <= self.limite <= _LIMITE_MAXIMO:
            raise ValueError(f"limite deve estar entre 1 e {_LIMITE_MAXIMO}")
        if self.servico is not None and (not isinstance(self.servico, str) or not self.servico.strip()):
            raise ValueError("servico deve ser texto nao vazio ou None")
        if not isinstance(self.fontes, tuple) or any(
            not isinstance(item, str) or not item.strip() for item in self.fontes
        ):
            raise TypeError("fontes deve ser tupla de textos nao vazios")
        if len(set(self.fontes)) != len(self.fontes):
            raise ValueError("fontes nao pode conter duplicidades")
        if not isinstance(self.versoes_documento, tuple):
            raise TypeError("versoes_documento deve ser tupla")
        for valor in self.versoes_documento:
            _id_positivo(valor, "versao_documento")
        if len(set(self.versoes_documento)) != len(self.versoes_documento):
            raise ValueError("versoes_documento nao pode conter duplicidades")
        if not isinstance(self.exigir_vigente, bool) or not isinstance(self.excluir_nao_confiavel, bool):
            raise TypeError("politicas de vigencia e confiabilidade devem ser booleanas")


@dataclass(frozen=True)
class CitacaoRecuperada:
    versao_documento_id: int
    chunk_id: str
    elemento_id: int
    element_anchor: str
    ordem_span: int
    localizacao: dict[str, JSONValue] | None = None
    offset_original_inicio: int | None = None
    offset_original_fim: int | None = None
    offset_normalizado_inicio: int | None = None
    offset_normalizado_fim: int | None = None

    def __post_init__(self) -> None:
        _id_positivo(self.versao_documento_id, "versao_documento_id")
        _id_positivo(self.elemento_id, "elemento_id")
        _hash(self.chunk_id, "chunk_id")
        _hash(self.element_anchor, "element_anchor")
        if isinstance(self.ordem_span, bool) or not isinstance(self.ordem_span, int) or self.ordem_span < 0:
            raise ValueError("ordem_span deve ser inteiro nao negativo")
        if self.localizacao is not None:
            object.__setattr__(self, "localizacao", _json_copiado(self.localizacao, "localizacao"))
        for nome in ("offset_original_inicio", "offset_original_fim", "offset_normalizado_inicio", "offset_normalizado_fim"):
            valor = getattr(self, nome)
            if valor is not None and (isinstance(valor, bool) or not isinstance(valor, int) or valor < 0):
                raise ValueError(f"{nome} deve ser inteiro nao negativo ou None")


@dataclass(frozen=True)
class EvidenciaRecuperada:
    versao_documento_id: int
    chunk_id: str
    chunk_fingerprint: str
    generation_id: str
    conteudo: str
    ordem: int
    citacoes: tuple[CitacaoRecuperada, ...] = ()
    codigo_documento: str | None = None
    titulo_fonte: str | None = None
    sha256_documento: str | None = None
    secao: str | None = None
    metadados: dict[str, JSONValue] = field(default_factory=dict)
    relevancia: float | None = None
    servicos_relacionados: tuple[str, ...] | None = ()
    fonte_autorizada: bool = False
    fonte_vigente: bool = False
    fonte_confiavel: bool = False

    def __post_init__(self) -> None:
        _id_positivo(self.versao_documento_id, "versao_documento_id")
        _hash(self.chunk_id, "chunk_id")
        _hash(self.chunk_fingerprint, "chunk_fingerprint")
        _hash(self.generation_id, "generation_id")
        _hash(self.sha256_documento, "sha256_documento", opcional=True)
        if not isinstance(self.conteudo, str):
            raise TypeError("conteudo deve ser texto")
        if isinstance(self.ordem, bool) or not isinstance(self.ordem, int) or self.ordem < 0:
            raise ValueError("ordem deve ser inteiro nao negativo")
        if not isinstance(self.citacoes, tuple) or any(not isinstance(item, CitacaoRecuperada) for item in self.citacoes):
            raise TypeError("citacoes deve ser tupla de CitacaoRecuperada")
        object.__setattr__(self, "metadados", _json_copiado(self.metadados, "metadados"))
        if self.relevancia is not None and (not isinstance(self.relevancia, (int, float)) or isinstance(self.relevancia, bool) or not math.isfinite(self.relevancia)):
            raise ValueError("relevancia deve ser numero finito ou None")
        if self.servicos_relacionados is not None and (not isinstance(self.servicos_relacionados, tuple) or any(
            not isinstance(item, str) or not item.strip() for item in self.servicos_relacionados
        )):
            raise TypeError("servicos_relacionados deve ser tupla de textos nao vazios")
        if self.servicos_relacionados is not None and len(set(self.servicos_relacionados)) != len(self.servicos_relacionados):
            raise ValueError("servicos_relacionados nao pode conter duplicidades")
        for nome in ("fonte_autorizada", "fonte_vigente", "fonte_confiavel"):
            if not isinstance(getattr(self, nome), bool):
                raise TypeError(f"{nome} deve ser booleano")
        if not self.fonte_autorizada or not self.fonte_vigente or not self.fonte_confiavel:
            raise ValueError("evidencia aceita exige fonte autorizada, vigente e confiavel")


class MotivoRevisao(StrEnum):
    VIGENCIA_INDETERMINADA = "vigencia_indeterminada"
    SERVICOS_INDISPONIVEIS = "servicos_indisponiveis"


@dataclass(frozen=True)
class CandidataRevisao:
    versao_documento_id: int
    chunk_id: str
    generation_id: str
    conteudo: str
    citacoes: tuple[CitacaoRecuperada, ...]
    motivo: MotivoRevisao

    def __post_init__(self) -> None:
        _id_positivo(self.versao_documento_id, "versao_documento_id")
        _hash(self.chunk_id, "chunk_id")
        _hash(self.generation_id, "generation_id")
        if not isinstance(self.conteudo, str) or not self.conteudo:
            raise ValueError("conteudo deve ser texto nao vazio")
        if not isinstance(self.motivo, MotivoRevisao):
            raise TypeError("motivo deve ser MotivoRevisao")
        if not isinstance(self.citacoes, tuple) or not self.citacoes or any(
            not isinstance(c, CitacaoRecuperada)
            or c.chunk_id != self.chunk_id
            or c.versao_documento_id != self.versao_documento_id
            for c in self.citacoes
        ):
            raise ValueError("candidata exige citacoes coerentes")


@dataclass(frozen=True)
class ResultadoRecuperacao:
    estado: EstadoRecuperacao
    evidencias: tuple[EvidenciaRecuperada, ...] = ()
    citacoes: tuple[CitacaoRecuperada, ...] = ()
    revisao_necessaria: bool = False
    motivo: str | None = None
    detalhes: dict[str, JSONValue] = field(default_factory=dict)
    candidatas_revisao: tuple[CandidataRevisao, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.estado, EstadoRecuperacao):
            raise TypeError("estado deve ser EstadoRecuperacao")
        if not isinstance(self.evidencias, tuple) or any(not isinstance(item, EvidenciaRecuperada) for item in self.evidencias):
            raise TypeError("evidencias deve ser tupla de EvidenciaRecuperada")
        if not isinstance(self.citacoes, tuple) or any(not isinstance(item, CitacaoRecuperada) for item in self.citacoes):
            raise TypeError("citacoes deve ser tupla de CitacaoRecuperada")
        if not isinstance(self.revisao_necessaria, bool):
            raise TypeError("revisao_necessaria deve ser booleano")
        if self.motivo is not None and (not isinstance(self.motivo, str) or not self.motivo.strip()):
            raise ValueError("motivo deve ser texto nao vazio ou None")
        object.__setattr__(self, "detalhes", _json_copiado(self.detalhes, "detalhes"))
        if not isinstance(self.candidatas_revisao, tuple) or any(
            not isinstance(item, CandidataRevisao) for item in self.candidatas_revisao
        ):
            raise TypeError("candidatas_revisao deve ser tupla de CandidataRevisao")
        if self.candidatas_revisao and self.estado is not EstadoRecuperacao.REVISAO_NECESSARIA:
            raise ValueError("candidatas exigem estado de revisao")
        if self.estado is EstadoRecuperacao.REVISAO_NECESSARIA:
            if not self.candidatas_revisao or not self.revisao_necessaria or not self.motivo:
                raise ValueError("revisao exige candidatas e motivo")
            esperadas = tuple(c for evidencia in self.evidencias for c in evidencia.citacoes)
            if self.citacoes != esperadas:
                raise ValueError("citacoes devem corresponder as evidencias aceitas")
        if self.estado is EstadoRecuperacao.EVIDENCIA:
            if not self.evidencias or self.revisao_necessaria:
                raise ValueError("estado evidencia exige evidencias e nao pode exigir revisao")
            esperadas = tuple(citacao for evidencia in self.evidencias for citacao in evidencia.citacoes)
            if self.citacoes != esperadas:
                raise ValueError("citacoes devem corresponder as citacoes das evidencias")
        elif self.estado is EstadoRecuperacao.AUSENCIA:
            if self.evidencias or self.citacoes or not self.revisao_necessaria:
                raise ValueError("ausencia exige revisao e nao pode expor evidencias")
        elif self.estado in (EstadoRecuperacao.NAO_CONFIAVEL, EstadoRecuperacao.CONFLITO) and not self.revisao_necessaria:
            raise ValueError("resultado nao confiavel ou conflito exige revisao")
        if self.estado in (EstadoRecuperacao.NAO_CONFIAVEL, EstadoRecuperacao.CONFLITO) and (
            self.evidencias or self.citacoes
        ):
            raise ValueError("resultado nao utilizavel nao pode expor evidencias aceitas")
        if self.estado in (
            EstadoRecuperacao.AUSENCIA,
            EstadoRecuperacao.NAO_CONFIAVEL,
            EstadoRecuperacao.CONFLITO,
        ) and (self.motivo is None or not self.motivo.strip()):
            raise ValueError("estado sem evidencia utilizavel exige motivo")


@runtime_checkable
class Recuperador(Protocol):
    """Interface futura de recuperação, sem dependência de banco ou agente."""

    def recuperar(self, entrada: EntradaRecuperacao) -> ResultadoRecuperacao:
        """Retorna evidências elegíveis ou um estado explícito de ausência/revisão."""
        ...

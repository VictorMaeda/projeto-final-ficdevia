"""Contratos imutáveis para snapshots de indicadores e minutas de RF08.

Este módulo preserva resultados já calculados e não consulta banco, pipeline,
LLM ou agente. A minuta referencia o snapshot que lhe deu origem.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum
from typing import Any, Protocol

from engenharia_dados.identidade.serializacao_canonica import canonical_json_bytes

JSONValue = None | bool | int | float | str | list["JSONValue"] | dict[str, "JSONValue"]


class _ImmutableDict(dict):
    def _blocked(self, *args: Any, **kwargs: Any) -> None:
        raise TypeError("estrutura JSON imutavel")

    __setitem__ = __delitem__ = clear = pop = popitem = setdefault = update = __ior__ = _blocked


class _ImmutableList(list):
    def _blocked(self, *args: Any, **kwargs: Any) -> None:
        raise TypeError("estrutura JSON imutavel")

    __setitem__ = __delitem__ = append = clear = extend = insert = pop = remove = reverse = sort = __iadd__ = __imul__ = _blocked


def _congelar_json(valor: Any) -> Any:
    if isinstance(valor, dict):
        return _ImmutableDict({chave: _congelar_json(item) for chave, item in valor.items()})
    if isinstance(valor, (list, tuple)):
        return _ImmutableList(_congelar_json(item) for item in valor)
    return valor


def _objeto_json(valor: Any, nome: str) -> dict[str, JSONValue]:
    if not isinstance(valor, dict):
        raise TypeError(f"{nome} deve ser objeto JSON")
    canonical_json_bytes(valor)
    return _congelar_json(deepcopy(valor))


def _tupla_textos(valor: tuple[str, ...], nome: str) -> tuple[str, ...]:
    if not isinstance(valor, tuple) or any(not isinstance(item, str) or not item.strip() for item in valor):
        raise TypeError(f"{nome} deve ser tupla de textos nao vazios")
    if len(set(valor)) != len(valor):
        raise ValueError(f"{nome} nao pode conter duplicidades")
    return valor


class EstadoIndicadores(StrEnum):
    COMPLETO = "completo"
    AUSENTE = "ausente"


@dataclass(frozen=True)
class PeriodoIndicadores:
    inicio: date
    fim: date

    def __post_init__(self) -> None:
        if not isinstance(self.inicio, date) or not isinstance(self.fim, date):
            raise TypeError("inicio e fim devem ser datas")
        if self.inicio > self.fim:
            raise ValueError("inicio nao pode ser posterior ao fim")


@dataclass(frozen=True)
class FiltrosIndicadores:
    categorias: tuple[str, ...] = ()
    situacoes: tuple[str, ...] = ()
    canais_origem: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for nome in ("categorias", "situacoes", "canais_origem"):
            _tupla_textos(getattr(self, nome), nome)


@dataclass(frozen=True)
class SnapshotIndicadores:
    periodo: PeriodoIndicadores
    filtros: FiltrosIndicadores
    versao_dados: str
    indicadores: dict[str, JSONValue] = field(default_factory=dict)
    denominadores: dict[str, JSONValue] = field(default_factory=dict)
    estado: EstadoIndicadores = EstadoIndicadores.COMPLETO
    revisao_necessaria: bool = False
    motivo: str | None = None
    batch_id: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.periodo, PeriodoIndicadores) or not isinstance(self.filtros, FiltrosIndicadores):
            raise TypeError("periodo e filtros devem usar os contratos correspondentes")
        if not isinstance(self.versao_dados, str) or not self.versao_dados.strip():
            raise ValueError("versao_dados deve ser texto nao vazio")
        object.__setattr__(self, "indicadores", _objeto_json(self.indicadores, "indicadores"))
        object.__setattr__(self, "denominadores", _objeto_json(self.denominadores, "denominadores"))
        if not isinstance(self.estado, EstadoIndicadores) or not isinstance(self.revisao_necessaria, bool):
            raise TypeError("estado e revisao_necessaria invalidos")
        if self.motivo is not None and (not isinstance(self.motivo, str) or not self.motivo.strip()):
            raise ValueError("motivo deve ser texto nao vazio ou None")
        if self.estado is EstadoIndicadores.AUSENTE and (not self.revisao_necessaria or self.motivo is None):
            raise ValueError("snapshot ausente exige revisao e motivo")
        if self.estado is EstadoIndicadores.COMPLETO and not self.indicadores:
            raise ValueError("snapshot completo exige indicadores calculados")
        if self.estado is EstadoIndicadores.COMPLETO and self.revisao_necessaria:
            raise ValueError("snapshot completo nao pode exigir revisao")
        if self.batch_id is not None and (not isinstance(self.batch_id, str) or not self.batch_id.strip()):
            raise ValueError("batch_id deve ser texto nao vazio ou None")


@dataclass(frozen=True)
class MinutaGerencial:
    snapshot: SnapshotIndicadores
    texto: str
    limitacoes: tuple[str, ...] = ()
    revisao_necessaria: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.snapshot, SnapshotIndicadores):
            raise TypeError("snapshot deve ser SnapshotIndicadores")
        if not isinstance(self.texto, str) or not self.texto.strip():
            raise ValueError("texto deve ser nao vazio")
        _tupla_textos(self.limitacoes, "limitacoes")
        if not isinstance(self.revisao_necessaria, bool):
            raise TypeError("revisao_necessaria deve ser booleana")
        if self.snapshot.estado is EstadoIndicadores.AUSENTE and not self.revisao_necessaria:
            raise ValueError("minuta de snapshot ausente exige revisao")


@dataclass(frozen=True)
class RespostaMinutaEstruturada:
    """Resposta do provedor com referências factuais aos indicadores."""

    texto: str
    indicadores_referenciados: dict[str, JSONValue]

    def __post_init__(self) -> None:
        if not isinstance(self.texto, str) or not self.texto.strip():
            raise ValueError("texto deve ser nao vazio")
        object.__setattr__(
            self,
            "indicadores_referenciados",
            _objeto_json(self.indicadores_referenciados, "indicadores_referenciados"),
        )


class ProvedorMinutaEstruturada(Protocol):
    def gerar_minuta(self, instrucao: str) -> RespostaMinutaEstruturada:
        """Gera texto e referências estruturadas sem conhecer o snapshot."""
        ...

"""Projeção pura e determinística de uma minuta gerencial RF08."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .contratos_indicadores import (
    FiltrosIndicadores,
    JSONValue,
    MinutaGerencial,
    PeriodoIndicadores,
)


class _ImmutableDict(dict):
    def _blocked(self, *_args: Any, **_kwargs: Any) -> None:
        raise TypeError("estrutura JSON imutavel")

    __setitem__ = __delitem__ = clear = pop = popitem = setdefault = update = __ior__ = _blocked


class _ImmutableList(list):
    def _blocked(self, *_args: Any, **_kwargs: Any) -> None:
        raise TypeError("estrutura JSON imutavel")

    __setitem__ = __delitem__ = append = clear = extend = insert = pop = remove = reverse = sort = __iadd__ = __imul__ = _blocked


def _congelar(valor: Any) -> Any:
    if isinstance(valor, dict):
        return _ImmutableDict({chave: _congelar(item) for chave, item in valor.items()})
    if isinstance(valor, list):
        return _ImmutableList(_congelar(item) for item in valor)
    return valor


def _copiar(valor: Any) -> Any:
    if isinstance(valor, dict):
        return _congelar({chave: _copiar(item) for chave, item in valor.items()})
    if isinstance(valor, (list, tuple)):
        return _ImmutableList(_copiar(item) for item in valor)
    return valor


@dataclass(frozen=True)
class ApresentacaoMinuta:
    periodo: PeriodoIndicadores
    filtros: FiltrosIndicadores
    versao_dados: str
    texto: str
    indicadores: tuple[tuple[str, JSONValue], ...]
    denominadores: tuple[tuple[str, JSONValue], ...]
    limitacoes: tuple[str, ...]
    revisao_necessaria: bool
    motivo: str | None


def apresentar_minuta_gerencial(minuta: MinutaGerencial) -> ApresentacaoMinuta:
    """Ordena somente as chaves, sem recalcular ou interpretar indicadores."""
    if not isinstance(minuta, MinutaGerencial):
        raise TypeError("minuta deve ser MinutaGerencial")
    snapshot = minuta.snapshot
    indicadores = tuple((chave, _copiar(snapshot.indicadores[chave])) for chave in sorted(snapshot.indicadores))
    denominadores = tuple((chave, _copiar(snapshot.denominadores[chave])) for chave in sorted(snapshot.denominadores))
    return ApresentacaoMinuta(
        periodo=snapshot.periodo,
        filtros=snapshot.filtros,
        versao_dados=snapshot.versao_dados,
        texto=minuta.texto,
        indicadores=indicadores,
        denominadores=denominadores,
        limitacoes=tuple(minuta.limitacoes),
        revisao_necessaria=minuta.revisao_necessaria or snapshot.revisao_necessaria,
        motivo=snapshot.motivo,
    )

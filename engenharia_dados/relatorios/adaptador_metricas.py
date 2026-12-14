"""Adaptação pura dos registros Gold para o contrato de RF08."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

from .contratos_indicadores import (
    EstadoIndicadores,
    FiltrosIndicadores,
    PeriodoIndicadores,
    SnapshotIndicadores,
)

_CAMPOS = frozenset(
    {
        "data_ref",
        "categoria",
        "situacao",
        "canal_origem",
        "total_solicitacoes",
        "total_duplicadas_evitadas",
        "total_pendencias",
        "total_dados_ausentes",
        "tempo_medio_processamento_ms",
        "denominador_total",
    }
)
_CAMPOS_CHAVE = ("data_ref", "categoria", "situacao", "canal_origem")
_CAMPOS_CATEGORICOS = ("categoria", "situacao", "canal_origem")
_CAMPOS_TOTAIS = (
    "total_solicitacoes",
    "total_duplicadas_evitadas",
    "total_pendencias",
    "total_dados_ausentes",
    "denominador_total",
)


def _validar_metrica(nome: str, valor: Any) -> None:
    if valor is None:
        return
    if nome in _CAMPOS_TOTAIS:
        if isinstance(valor, bool) or not isinstance(valor, int):
            raise TypeError(f"{nome} deve ser inteiro ou None")
        if valor < 0:
            raise ValueError(f"{nome} nao pode ser negativo")
        return
    if nome == "tempo_medio_processamento_ms":
        if isinstance(valor, bool) or not isinstance(valor, (int, float)):
            raise TypeError(f"{nome} deve ser numero ou None")
        if not math.isfinite(valor):
            raise ValueError(f"{nome} deve ser finito")


def adaptar_metricas_gold(
    registros: Sequence[Mapping[str, Any]],
    *,
    periodo: PeriodoIndicadores,
    filtros: FiltrosIndicadores,
    versao_dados: str,
    batch_id: str,
) -> SnapshotIndicadores:
    """Converte registros Gold já calculados sem consultar ou recalcular dados."""
    if not isinstance(registros, Sequence) or isinstance(registros, (str, bytes)):
        raise TypeError("registros deve ser uma sequencia de mapeamentos")
    if not isinstance(periodo, PeriodoIndicadores) or not isinstance(filtros, FiltrosIndicadores):
        raise TypeError("periodo e filtros devem usar os contratos correspondentes")
    if not isinstance(versao_dados, str) or not versao_dados.strip():
        raise ValueError("versao_dados deve ser texto nao vazio")
    if not isinstance(batch_id, str) or not batch_id.strip():
        raise ValueError("batch_id deve ser texto nao vazio")

    normalizados: list[dict[str, Any]] = []
    for registro in registros:
        if not isinstance(registro, Mapping):
            raise TypeError("cada registro deve ser um mapeamento")
        desconhecidos = set(registro) - _CAMPOS
        if desconhecidos:
            raise ValueError(f"campos Gold desconhecidos: {sorted(desconhecidos)}")
        ausentes = _CAMPOS - set(registro)
        if ausentes:
            raise ValueError(f"campos Gold ausentes: {sorted(ausentes)}")
        data_ref = registro["data_ref"]
        if not isinstance(data_ref, date):
            raise TypeError("data_ref deve ser date")
        if not periodo.inicio <= data_ref <= periodo.fim:
            raise ValueError("data_ref deve pertencer ao periodo declarado")
        for nome in _CAMPOS_CATEGORICOS:
            if not isinstance(registro[nome], str) or not registro[nome].strip():
                raise TypeError(f"{nome} deve ser texto nao vazio")
        for nome in _CAMPOS_TOTAIS + ("tempo_medio_processamento_ms",):
            _validar_metrica(nome, registro[nome])
        linha = dict(registro)
        linha["data_ref"] = data_ref.isoformat()
        normalizados.append(linha)

    if not normalizados:
        return SnapshotIndicadores(
            periodo=periodo,
            filtros=filtros,
            versao_dados=versao_dados,
            indicadores={},
            denominadores={},
            estado=EstadoIndicadores.AUSENTE,
            revisao_necessaria=True,
            motivo="nenhum registro Gold disponivel",
            batch_id=batch_id,
        )

    normalizados.sort(key=lambda linha: tuple(linha[campo] for campo in _CAMPOS_CHAVE))
    denominadores = {
        "registros": [
            {"chave": [linha[campo] for campo in _CAMPOS_CHAVE], "denominador_total": linha["denominador_total"]}
            for linha in normalizados
        ]
    }
    return SnapshotIndicadores(
        periodo=periodo,
        filtros=filtros,
        versao_dados=versao_dados,
        indicadores={"registros": normalizados},
        denominadores=denominadores,
        batch_id=batch_id,
    )

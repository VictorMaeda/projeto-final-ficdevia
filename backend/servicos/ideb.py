"""Consulta das notas do Ideb por escola, edição e etapa da rede estadual."""

from sqlalchemy import Column, Integer, MetaData, Numeric, String, Table, select
from sqlalchemy.orm import Session

from backend.banco.metadados import tabela_existe
from backend.domain import normalize

# A tabela é mantida pela carga analítica. O portal só lê estas colunas.
_IDEB = Table(
    "fato_ideb_escola_mt",
    MetaData(),
    Column("co_entidade", String),
    Column("ano", Integer),
    Column("rede", String),
    Column("etapa", String),
    Column("ideb_observado", Numeric),
    schema="analytics_gold",
)

_ETAPAS = {
    "ensino fundamental - anos iniciais": "anos_iniciais",
    "ensino fundamental - anos finais": "anos_finais",
    "ensino medio": "ensino_medio",
}


def consultar_ideb(
    sessao: Session, ano: int | None, etapas: set[str]
) -> tuple[list[int], dict[str, dict[str, float | None]]]:
    """Obtém uma edição inteira em lote, preservando escolas sem resultado e notas nulas."""
    if not tabela_existe(sessao, "analytics_gold", _IDEB.name):
        return [], {}

    col = _IDEB.c
    estadual = col.rede == "Estadual"
    anos = list(
        sessao.scalars(
            select(col.ano)
            .where(estadual, col.ano.is_not(None), col.ideb_observado.is_not(None))
            .distinct()
            .order_by(col.ano.desc())
        )
    )
    if not anos or (ano is not None and ano not in anos):
        return anos, {}

    normalizadas = {normalize(etapa) for etapa in etapas}
    selecionadas = {_ETAPAS[etapa] for etapa in normalizadas if etapa in _ETAPAS}
    if "ensino fundamental" in normalizadas:
        selecionadas.update(("anos_iniciais", "anos_finais"))
    consulta = select(col.co_entidade, col.etapa, col.ideb_observado).where(
        estadual, col.ano == (ano or anos[0])
    )
    notas: dict[str, dict[str, float | None]] = {}
    for codigo, etapa, nota in sessao.execute(consulta):
        if etapas and etapa not in selecionadas:
            continue
        notas.setdefault(str(codigo).strip(), {})[etapa] = float(nota) if nota is not None else None
    return anos, notas

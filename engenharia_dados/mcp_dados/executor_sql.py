from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

import psycopg
from sqlglot import exp, parse
from sqlglot.errors import ParseError
from sqlglot.optimizer.scope import traverse_scope

from engenharia_dados.mcp_dados.catalogo import (
    RELACIONAMENTOS,
    SCHEMAS_PERMITIDOS,
    TABELAS_MAPEADAS,
)

_FUNCOES_PERMITIDAS = frozenset({
    "COUNT", "SUM", "AVG", "MIN", "MAX", "ROUND", "ABS", "COALESCE", "NULLIF",
    "LOWER", "UPPER", "LENGTH", "CAST", "TRY_CAST", "EXTRACT", "DATE_TRUNC",
    "TIMESTAMP_TRUNC", "CONCAT", "CONCAT_WS", "SUBSTRING", "TRIM", "REPLACE",
    "JSON_EXTRACT", "JSON_EXTRACT_SCALAR", "ARRAY_CONTAINS", "CURRENT_DATE",
    "ILIKE", "LIKE", "ARRAY", "ANY",
})


def _serializar_valor(valor: Any) -> Any:
    if isinstance(valor, Decimal):
        return float(valor)
    if isinstance(valor, (datetime, date)):
        return valor.isoformat()
    if isinstance(valor, UUID):
        return str(valor)
    return valor


def validar_sql_leitura(sql: str) -> str:
    """Autoriza a árvore SQL inteira; somente tabelas públicas do catálogo analítico.

    CTEs e subconsultas são resolvidas por escopo. A consulta reemitida pelo parser
    é a que será executada. O papel restrito no PostgreSQL é uma segunda barreira.
    """
    if not sql or not sql.strip() or len(sql) > 12000:
        raise ValueError("Consulta SQL vazia.")
    try:
        instrucoes = [item for item in parse(sql, read="postgres") if item is not None]
    except ParseError as exc:
        raise ValueError("Consulta SQL inválida.") from exc
    if len(instrucoes) != 1:
        raise ValueError("Apenas uma instrucao SQL por chamada e permitida.")
    arvore = instrucoes[0]
    if not isinstance(arvore, (exp.Select, exp.Union, exp.Intersect, exp.Except)):
        raise ValueError("Somente consultas SELECT são permitidas.")
    for no in arvore.walk():
        if isinstance(no, (exp.DML, exp.DDL, exp.Command, exp.Into, exp.Lock)):
            raise ValueError("Operação SQL não autorizada.")
        if isinstance(no, exp.With) and no.args.get("recursive"):
            raise ValueError("CTE recursiva não autorizada.")
        if isinstance(no, exp.Func) and not isinstance(no, (exp.Binary, exp.Unary)):
            nome = no.name.upper() if isinstance(no, exp.Anonymous) else no.sql_name()
            if nome not in _FUNCOES_PERMITIDAS or isinstance(no.parent, exp.Dot):
                raise ValueError("Função SQL não autorizada.")
        if isinstance(no, exp.Cast):
            if no.args["to"].sql(dialect="postgres").upper() not in {
                "TEXT", "VARCHAR", "INT", "BIGINT", "SMALLINT", "DECIMAL", "REAL",
                "DOUBLE PRECISION", "BOOLEAN", "DATE", "TIMESTAMP", "TIMESTAMPTZ",
            }:
                raise ValueError("Conversão SQL não autorizada.")
    tabelas = 0
    for escopo in traverse_scope(arvore):
        for fonte in escopo.sources.values():
            if isinstance(fonte, exp.Table):
                if (fonte.catalog or not isinstance(fonte.this, exp.Identifier)
                        or f"{fonte.db}.{fonte.name}" not in TABELAS_MAPEADAS):
                    raise ValueError("Tabela não autorizada para consulta analítica.")
                tabelas += 1
    if not tabelas:
        raise ValueError("Informe uma tabela analítica autorizada.")
    return arvore.sql(dialect="postgres", comments=False)


def listar_tabelas_estruturadas() -> dict[str, Any]:
    """Retorna o catalogo semantico completo das tabelas mapeadas e relacionamentos."""
    return {
        "schemas_permitidos": sorted(SCHEMAS_PERMITIDOS),
        "relacionamentos": RELACIONAMENTOS,
        "tabelas": TABELAS_MAPEADAS,
    }


def executar_sql_leitura(
    sql: str,
    database_url: str,
    limite: int = 30,
) -> dict[str, Any]:
    """Executa uma consulta SELECT/WITH em transacao READ ONLY com timeout e limite de linhas."""
    consulta_validada = validar_sql_leitura(sql)
    limite_efetivo = max(1, min(int(limite), 100))

    with psycopg.connect(database_url, connect_timeout=5) as conn, conn.cursor() as cur:
        cur.execute("SET TRANSACTION READ ONLY;")
        cur.execute("SET LOCAL ROLE seduc_analytics_reader;")
        cur.execute("SET LOCAL search_path = pg_catalog, analytics_gold;")
        cur.execute("SET LOCAL statement_timeout = '5000ms';")
        cur.execute(f"SELECT * FROM ({consulta_validada}) AS _mcp_subq LIMIT {limite_efetivo};")
        colunas = [desc.name for desc in cur.description]
        linhas = [
            {col: _serializar_valor(val) for col, val in zip(colunas, row, strict=True)}
            for row in cur.fetchall()
        ]

    return {
        "colunas": colunas,
        "total_retornado": len(linhas),
        "limite_aplicado": limite_efetivo,
        "linhas": linhas,
    }

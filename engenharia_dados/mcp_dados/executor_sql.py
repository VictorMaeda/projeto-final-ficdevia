from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
import re
from typing import Any
from uuid import UUID

import psycopg

from engenharia_dados.mcp_dados.catalogo import (
    RELACIONAMENTOS,
    SCHEMAS_PERMITIDOS,
    TABELAS_MAPEADAS,
    TABELAS_SENSIVEIS_BLOQUEADAS,
)

_COMANDOS_PROIBIDOS_RE = re.compile(
    r"\b("
    r"insert|update|delete|drop|alter|truncate|create|grant|revoke|"
    r"copy|call|do|execute|vacuum|analyze|cluster|reindex|lock|set\s+role|"
    r"pg_read_file|pg_ls_dir|lo_import|lo_export|dblink"
    r")\b",
    re.IGNORECASE,
)


def _serializar_valor(valor: Any) -> Any:
    if isinstance(valor, Decimal):
        return float(valor)
    if isinstance(valor, (datetime, date)):
        return valor.isoformat()
    if isinstance(valor, UUID):
        return str(valor)
    return valor


def validar_sql_leitura(sql: str) -> str:
    """Valida que a consulta e apenas SELECT/WITH unica, sem DML/DDL nem tabelas sensiveis."""
    if not sql or not sql.strip():
        raise ValueError("Consulta SQL vazia.")

    limpa = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    limpa = re.sub(r"--[^\n]*", " ", limpa).strip()
    if not limpa:
        raise ValueError("Consulta SQL sem instrucoes validas.")

    sem_final = limpa[:-1].strip() if limpa.endswith(";") else limpa
    if ";" in sem_final:
        raise ValueError("Apenas uma instrucao SQL por chamada e permitida.")

    prefixo = sem_final.lstrip("(").strip().lower()
    if not (prefixo.startswith("select") or prefixo.startswith("with")):
        raise ValueError("Somente consultas SELECT ou WITH sao permitidas.")

    proibido = _COMANDOS_PROIBIDOS_RE.search(sem_final)
    if proibido:
        raise ValueError(f"Palavra-chave nao permitida em consulta somente leitura: {proibido.group(1)}")

    for bloqueada in TABELAS_SENSIVEIS_BLOQUEADAS:
        if re.search(rf"\b{re.escape(bloqueada)}\b", sem_final, re.IGNORECASE):
            raise ValueError(f"Acesso bloqueado a tabela operacional/sensivel: {bloqueada}")

    return sem_final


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

    with psycopg.connect(database_url) as conn, conn.cursor() as cur:
        cur.execute("SET TRANSACTION READ ONLY;")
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

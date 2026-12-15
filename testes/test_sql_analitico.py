"""A fronteira SQL não pode contornar permissões por CTEs, funções ou schemas."""

from unittest.mock import MagicMock, patch

import pytest

from engenharia_dados.mcp_dados.executor_sql import executar_sql_leitura, validar_sql_leitura


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM analytics_gold.dim_escola_mt WHERE no_municipio ILIKE '%Cuiabá%'",
        "SELECT no_municipio, COUNT(*) FROM analytics_gold.dim_escola_mt GROUP BY no_municipio",
        "WITH escolas AS (SELECT * FROM analytics_gold.dim_escola_mt) SELECT COUNT(*) FROM escolas",
        "SELECT e.no_entidade FROM analytics_gold.dim_escola_mt e JOIN analytics_gold.fato_censo_escolar_mt c ON e.co_entidade=c.co_entidade",
        "SELECT 'texto; -- drop' FROM analytics_gold.dim_escola_mt",
        'SELECT * FROM "analytics_gold"."dim_escola_mt"',
    ],
)
def test_consultas_publicas_autorizadas(sql):
    assert validar_sql_leitura(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT estudante, texto_solicitacao FROM public.solicitacoes",
        "SELECT * FROM public.solicitantes",
        "SELECT * FROM information_schema.tables",
        "SELECT * FROM pg_catalog.pg_authid",
        "SELECT * FROM dim_escola_mt",
        'SELECT * FROM "analytics_gold"."DIM_ESCOLA_MT"',
        "SELECT * FROM analytics_gold.fato_solicitacao_metrica",
        "SELECT * FROM analytics_gold.dim_escola_mt; SELECT * FROM public.solicitantes",
        "WITH x AS (SELECT * FROM public.solicitantes) SELECT * FROM x",
        "WITH x AS (DELETE FROM analytics_gold.dim_escola_mt RETURNING *) SELECT * FROM x",
        "SELECT * FROM analytics_gold.dim_escola_mt UNION SELECT * FROM public.solicitantes",
        "SELECT pg_read_file('/etc/passwd') FROM analytics_gold.dim_escola_mt",
        "SELECT pg_sleep(10) FROM analytics_gold.dim_escola_mt",
        "SELECT public.lower(no_entidade) FROM analytics_gold.dim_escola_mt",
        "SELECT * FROM analytics_gold.dim_escola_mt FOR UPDATE",
        "SELECT * INTO copia FROM analytics_gold.dim_escola_mt",
        "WITH RECURSIVE x AS (SELECT * FROM analytics_gold.dim_escola_mt) SELECT * FROM x",
        "SELECT no_entidade::regclass FROM analytics_gold.dim_escola_mt",
        "SELECT 1",
        "",
    ],
)
def test_consultas_fora_do_contrato_sao_bloqueadas(sql):
    with pytest.raises(ValueError):
        validar_sql_leitura(sql)


def test_executor_reduz_privilegios_e_limita_consulta():
    cursor = MagicMock()
    cursor.description = []
    cursor.fetchall.return_value = []
    with patch("engenharia_dados.mcp_dados.executor_sql.psycopg.connect") as connect:
        connect.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value = (
            cursor
        )
        executar_sql_leitura(
            "SELECT count(*) FROM analytics_gold.dim_escola_mt", "postgresql://teste", limite=999
        )
    comandos = [chamada.args[0] for chamada in cursor.execute.call_args_list]
    assert comandos[0] == "SET TRANSACTION READ ONLY;"
    assert comandos[1] == "SET LOCAL ROLE seduc_analytics_reader;"
    assert "LIMIT 100" in comandos[-1]


def test_consulta_proibida_nao_abre_conexao():
    with patch("engenharia_dados.mcp_dados.executor_sql.psycopg.connect") as connect:
        with pytest.raises(ValueError):
            executar_sql_leitura("SELECT * FROM public.solicitantes", "postgresql://teste")
    connect.assert_not_called()

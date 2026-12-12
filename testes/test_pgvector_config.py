# Testes da configuracao e habilitacao idempotente do pgvector no PostgreSQL
from contextlib import contextmanager
from pathlib import Path

from engenharia_dados.banco.conexao_dados import (
    SCHEMAS_DADOS,
    criar_engine_dados,
    garantir_schemas_postgres,
)

RAIZ_PROJETO = Path(__file__).resolve().parent.parent


class _ConexaoFalsa:
    def __init__(self, comandos: list[str]) -> None:
        self.comandos = comandos

    def execute(self, stmt) -> None:
        self.comandos.append(str(stmt))


class _DialectFalso:
    def __init__(self, name: str) -> None:
        self.name = name


class _EngineFalsaPostgres:
    def __init__(self) -> None:
        self.dialect = _DialectFalso("postgresql")
        self.comandos: list[str] = []

    @contextmanager
    def begin(self):
        yield _ConexaoFalsa(self.comandos)


def test_garantir_schemas_postgres_habilita_extensao_pgvector() -> None:
    engine_pg = _EngineFalsaPostgres()
    garantir_schemas_postgres(engine_pg)

    assert engine_pg.comandos[0] == "CREATE EXTENSION IF NOT EXISTS vector"
    for schema in SCHEMAS_DADOS:
        assert f"CREATE SCHEMA IF NOT EXISTS {schema}" in engine_pg.comandos

    engine_sqlite = criar_engine_dados("sqlite:///:memory:")
    try:
        garantir_schemas_postgres(engine_sqlite)
    finally:
        engine_sqlite.dispose()


def test_compose_e_dockerfile_configuram_postgres_com_pgvector() -> None:
    dockerfile = (RAIZ_PROJETO / "deploy" / "postgres" / "Dockerfile").read_text(encoding="utf-8")
    assert "FROM postgres:16-alpine" in dockerfile
    assert "pgvector" in dockerfile
    assert "with_llvm=no" in dockerfile

    sql_ext = (RAIZ_PROJETO / "deploy" / "postgres" / "02-pgvector.sql").read_text(
        encoding="utf-8"
    )
    assert "CREATE EXTENSION IF NOT EXISTS vector;" in sql_ext

    for nome_compose in (
        "docker-compose.core.yml",
        "docker-compose.dados.yml",
        "docker-compose.yml",
    ):
        conteudo = (RAIZ_PROJETO / "deploy" / nome_compose).read_text(encoding="utf-8")
        assert "image: seduc-postgres:16-pgvector" in conteudo
        assert "context: ./postgres" in conteudo
        assert "02-pgvector.sql:/docker-entrypoint-initdb.d/02-pgvector.sql:ro" in conteudo

    deploy_yml = (RAIZ_PROJETO / ".github" / "workflows" / "deploy-gcp.yml").read_text(
        encoding="utf-8"
    )
    assert "up -d --build --remove-orphans" in deploy_yml
    assert "deploy/postgres/02-pgvector.sql" in deploy_yml

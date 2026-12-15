# Conexao com PostgreSQL (schemas isolados) e suporte transparente a SQLite em testes
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from backend.banco.conexao import Base, criar_engine_banco, criar_fabrica_sessao
from engenharia_dados.configuracao_dados import carregar_configuracao_dados

SCHEMAS_DADOS = (
    "auditoria",
    "acervo_estruturado",
    "analytics_gold",
    "catalogo_local",
)

MAPA_SCHEMAS_SQLITE: dict[str, str | None] = {
    schema: None for schema in (*SCHEMAS_DADOS, "public")
}


def criar_engine_dados(url_banco: str | None = None, *, exibir_sql: bool | None = None) -> Engine:
    """Cria engine SQLAlchemy traduzindo schemas nomeados quando o alvo for SQLite."""
    config = carregar_configuracao_dados()
    url = url_banco or config.url_banco
    engine = criar_engine_banco(url, exibir_sql=config.exibir_sql if exibir_sql is None else exibir_sql)
    if url.startswith("sqlite"):
        return engine.execution_options(schema_translate_map=MAPA_SCHEMAS_SQLITE)
    return engine


def garantir_schemas_postgres(engine: Engine) -> None:
    """Cria schemas isolados e habilita a extensao pgvector no PostgreSQL de forma idempotente."""
    if engine.dialect.name != "postgresql":
        return
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        for schema in SCHEMAS_DADOS:
            conn.execute(text(f"CREATE SCHEMA IF NOT EXISTS {schema}"))


def criar_tabelas_dados(engine: Engine) -> None:
    """Garante schemas (em Postgres) e cria todas as tabelas registradas no Base."""
    import backend.banco.modelos  # noqa: F401
    import engenharia_dados.banco.modelos_chunking
    import engenharia_dados.banco.modelos_dados
    import engenharia_dados.banco.modelos_identidade_elementos  # noqa: F401

    garantir_schemas_postgres(engine)
    Base.metadata.create_all(engine)
    if engine.dialect.name == "postgresql":
        # A migration 007 pode ter sido aplicada antes da criação das dimensões.
        # Concede somente os objetos explicitamente mapeados, inclusive nesse caso.
        from engenharia_dados.mcp_dados.catalogo import TABELAS_MAPEADAS

        with engine.begin() as conn:
            if conn.scalar(text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'seduc_analytics_reader')")):
                for nome in TABELAS_MAPEADAS:
                    if conn.scalar(text("SELECT to_regclass(:nome)"), {"nome": nome}):
                        schema, tabela = nome.split(".")
                        preparador = engine.dialect.identifier_preparer
                        identificador = f"{preparador.quote_schema(schema)}.{preparador.quote(tabela)}"
                        conn.execute(text(f"GRANT SELECT ON TABLE {identificador} TO seduc_analytics_reader"))


def criar_fabrica_sessao_dados(engine: Engine) -> sessionmaker[Session]:
    return criar_fabrica_sessao(engine)


@contextmanager
def abrir_sessao_dados(fabrica_sessao: sessionmaker[Session]) -> Iterator[Session]:
    sessao = fabrica_sessao()
    try:
        yield sessao
        sessao.commit()
    except Exception:
        sessao.rollback()
        raise
    finally:
        sessao.close()

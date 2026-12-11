# conexao e sessao com o banco usando sqlalchemy
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from backend.configuracao import carregar_configuracao


class Base(DeclarativeBase):
    pass


def criar_engine_banco(url_banco: str | None = None, *, exibir_sql: bool | None = None) -> Engine:
    config = carregar_configuracao()
    url = url_banco or config.url_banco
    mostrar_sql = config.exibir_sql if exibir_sql is None else exibir_sql

    argumentos_conexao: dict[str, Any] = {}
    if url.startswith("sqlite"):
        argumentos_conexao["check_same_thread"] = False
    elif url.startswith("postgresql"):
        argumentos_conexao["connect_timeout"] = 5

    engine = create_engine(
        url,
        echo=mostrar_sql,
        pool_pre_ping=True,
        connect_args=argumentos_conexao,
    )

    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _ativar_chaves_estrangeiras(conexao_db: Any, _registro: Any) -> None:
            cursor = conexao_db.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


def criar_fabrica_sessao(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def criar_tabelas(engine: Engine) -> None:
    """Cria as tabelas do atendimento, mesmo com modelos analíticos importados.

    A engenharia de dados compartilha Base e inicializa seus próprios schemas
    em criar_tabelas_dados. Aqui entram apenas as tabelas do schema padrão.
    """
    tabelas_operacionais = [table for table in Base.metadata.sorted_tables if table.schema is None]
    Base.metadata.create_all(engine, tables=tabelas_operacionais)


@contextmanager
def abrir_sessao(fabrica_sessao: sessionmaker[Session]) -> Iterator[Session]:
    sessao = fabrica_sessao()
    try:
        yield sessao
        sessao.commit()
    except Exception:
        sessao.rollback()
        raise
    finally:
        sessao.close()

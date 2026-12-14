"""Memoriza só a existência de tabelas; o conteúdo é sempre consultado no SQL."""

from threading import Lock
from time import monotonic
from weakref import WeakKeyDictionary

from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

_TTL_SEGUNDOS = 60
_cache: WeakKeyDictionary[Engine, dict[tuple[str | None, str], tuple[float, bool]]] = WeakKeyDictionary()
_lock = Lock()
_snapshots: WeakKeyDictionary[Engine, tuple[float, frozenset[tuple[str, str]]]] = WeakKeyDictionary()
_SCHEMAS = {'analytics_gold', 'catalogo_local', 'acervo_estruturado'}


def tabela_existe(sessao: Session, schema: str, tabela: str) -> bool:
    bind = sessao.get_bind()
    engine = bind.engine
    schema_real = (bind.get_execution_options().get('schema_translate_map') or {}).get(schema, schema)
    if engine.dialect.name == 'sqlite' and schema_real is not None:
        return False
    chave = (schema_real, tabela)
    agora = monotonic()
    if engine.dialect.name == 'postgresql' and schema_real in _SCHEMAS:
        with _lock:
            snapshot = _snapshots.get(engine)
        if snapshot is None or agora - snapshot[0] >= _TTL_SEGUNDOS:
            # Uma consulta de estrutura cobre todos os schemas usados pelo portal.
            # Não memoriza registros, permissões, fontes ou conteúdo documental.
            rows = sessao.execute(text("""
                SELECT n.nspname, c.relname
                FROM pg_catalog.pg_class c
                JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname IN ('analytics_gold', 'catalogo_local', 'acervo_estruturado')
                  AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
            """)).all()
            snapshot = (monotonic(), frozenset((row[0], row[1]) for row in rows))
            with _lock:
                _snapshots[engine] = snapshot
        return chave in snapshot[1]
    with _lock:
        registro = _cache.get(engine, {}).get(chave)
    if registro is not None and agora - registro[0] < _TTL_SEGUNDOS:
        return registro[1]
    try:
        # Usa a conexão já aberta da requisição, sem retirar outra do pool.
        existe = inspect(sessao.connection()).has_table(tabela, schema=schema_real)
    except SQLAlchemyError:
        return False
    with _lock:
        _cache.setdefault(engine, {})[chave] = (monotonic(), existe)
    return existe

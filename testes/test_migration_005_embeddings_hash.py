from pathlib import Path

MIGRATION = (
    Path(__file__).parents[1]
    / "engenharia_dados"
    / "banco"
    / "migrations"
    / "005_rf05_embeddings_hash.sql"
)


def _sql() -> str:
    return MIGRATION.read_text(encoding="utf-8").lower()


def test_migration_005_adiciona_hash_nullable_sem_preenchimento():
    sql = _sql()
    assert "add column conteudo_sha256 varchar(64)" in sql
    assert "conteudo_sha256 is null" in sql
    assert "insert into public.schema_migrations" in sql
    assert "005_rf05_embeddings_hash" in sql
    assert "update public.acervo_embeddings" not in sql
    assert "insert into public.acervo_embeddings" not in sql


def test_migration_005_preserva_schema_existente_e_valida_formato():
    sql = _sql()
    assert "ck_acervo_embedding_conteudo_sha256" in sql
    assert "^[0-9a-f]{64}$" in sql
    assert "primary key" not in sql
    assert "drop table" not in sql
    assert "buscar_acervo_vetorial" not in sql


def test_migration_005_documenta_rollback_na_ordem_correta():
    sql = _sql()
    constraint = sql.index("drop constraint ck_acervo_embedding_conteudo_sha256")
    coluna = sql.index("drop column conteudo_sha256")
    registro = sql.index("delete from public.schema_migrations")
    assert constraint < coluna < registro

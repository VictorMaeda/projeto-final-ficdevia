-- RF05: associação explícita entre spans canônicos e trechos vetoriais.
-- Pré-requisitos: 001_base_sem_pgvector, 002_pgvector_opcional e 003_rf05_chunking.
-- Aplicar em uma única transação; o chamador controla commit e rollback.
BEGIN;
SET LOCAL lock_timeout = '10s';
SET LOCAL search_path = acervo_estruturado, public, pg_catalog;
SELECT pg_advisory_xact_lock(73121001);

DO $$ BEGIN
 IF NOT EXISTS (SELECT 1 FROM public.schema_migrations WHERE versao='003_rf05_chunking') THEN
   RAISE EXCEPTION 'Execute primeiro a migration 003_rf05_chunking';
 END IF;
 IF to_regclass('public.acervo_trechos') IS NULL THEN
   RAISE EXCEPTION 'public.acervo_trechos é requisito da associação RF05';
 END IF;
END $$;

CREATE TABLE acervo_estruturado.documentos_chunks_spans_trechos (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    documento_chunk_span_id bigint NOT NULL
        REFERENCES acervo_estruturado.documentos_chunks_spans(id) ON DELETE CASCADE,
    trecho_id bigint NOT NULL
        REFERENCES public.acervo_trechos(id) ON DELETE RESTRICT,
    ordem_projecao integer NOT NULL DEFAULT 0 CHECK (ordem_projecao >= 0),
    CONSTRAINT uq_span_trecho_unico UNIQUE (documento_chunk_span_id)
);

CREATE INDEX ix_span_trecho_trecho_id
    ON acervo_estruturado.documentos_chunks_spans_trechos(trecho_id);

INSERT INTO public.schema_migrations(versao)
VALUES ('004_rf05_proveniencia_trechos');
COMMIT;

-- Rollback manual, em transação única e na ordem inversa:
-- BEGIN;
-- DROP TABLE acervo_estruturado.documentos_chunks_spans_trechos;
-- DELETE FROM public.schema_migrations
-- WHERE versao = '004_rf05_proveniencia_trechos';
-- COMMIT;

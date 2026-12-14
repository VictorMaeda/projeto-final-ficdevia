-- RF05: registra o hash do conteudo usado na geracao do embedding.
-- Pre-requisitos: 001_base_sem_pgvector, 002_pgvector_opcional,
-- 003_rf05_chunking e 004_rf05_proveniencia_trechos.
-- NULL identifica embeddings legados que ainda nao foram verificados.
-- Esta migration nao preenche hashes existentes.
BEGIN;
SET LOCAL lock_timeout = '10s';
SET LOCAL search_path = public, pg_catalog;
SELECT pg_advisory_xact_lock(73121001);

DO $$ BEGIN
 IF NOT EXISTS (
   SELECT 1 FROM public.schema_migrations
   WHERE versao = '004_rf05_proveniencia_trechos'
 ) THEN
   RAISE EXCEPTION 'Execute primeiro a migration 004_rf05_proveniencia_trechos';
 END IF;
 IF to_regclass('public.acervo_embeddings') IS NULL THEN
   RAISE EXCEPTION 'public.acervo_embeddings e requisito da migration RF05';
 END IF;
END $$;

ALTER TABLE public.acervo_embeddings
    ADD COLUMN conteudo_sha256 varchar(64);

ALTER TABLE public.acervo_embeddings
    ADD CONSTRAINT ck_acervo_embedding_conteudo_sha256
    CHECK (
        conteudo_sha256 IS NULL
        OR conteudo_sha256 ~ '^[0-9a-f]{64}$'
    );

COMMENT ON COLUMN public.acervo_embeddings.conteudo_sha256 IS
    'SHA256 do conteudo fisico usado na geracao do vetor; NULL indica embedding legado nao verificado.';

INSERT INTO public.schema_migrations(versao)
VALUES ('005_rf05_embeddings_hash');
COMMIT;

-- Rollback manual, em transacao unica:
-- BEGIN;
-- ALTER TABLE public.acervo_embeddings
--     DROP CONSTRAINT ck_acervo_embedding_conteudo_sha256;
-- ALTER TABLE public.acervo_embeddings
--     DROP COLUMN conteudo_sha256;
-- DELETE FROM public.schema_migrations
-- WHERE versao = '005_rf05_embeddings_hash';
-- COMMIT;

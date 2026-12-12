-- PARTE 2 — executar somente depois da 001 e com pgvector instalado no servidor.
-- O nome da extensão PostgreSQL é vector. Este SQL não instala pacotes do sistema.
-- Referência: https://github.com/pgvector/pgvector#frequently-asked-questions
BEGIN;
SET LOCAL lock_timeout = '10s';
SET LOCAL search_path = public, pg_catalog;
SELECT pg_advisory_xact_lock(73121001);
DO $$ BEGIN
 IF NOT EXISTS(SELECT 1 FROM pg_available_extensions WHERE name='vector') THEN
   RAISE EXCEPTION 'pgvector não disponível: execute apenas 001_base_sem_pgvector.sql por enquanto';
 END IF;
 IF NOT EXISTS(SELECT 1 FROM public.schema_migrations WHERE versao='001_base_sem_pgvector') THEN
   RAISE EXCEPTION 'Execute primeiro a migração 001_base_sem_pgvector';
 END IF;
END $$;
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;
-- Uma instalação preexistente em outro schema exige adaptar nomes de tipos/operadores.
DO $$ BEGIN
 IF NOT EXISTS(SELECT 1 FROM pg_extension e JOIN pg_namespace n ON n.oid=e.extnamespace
               WHERE e.extname='vector' AND n.nspname='public') THEN
   RAISE EXCEPTION 'Extensão vector instalada fora de public; ajuste este SQL ao schema da extensão';
 END IF;
END $$;
INSERT INTO public.schema_migrations(versao) VALUES('002_pgvector_opcional');

CREATE TABLE public.modelos_embedding (
    codigo text PRIMARY KEY,
    dimensoes integer NOT NULL CHECK (dimensoes BETWEEN 1 AND 2000),
    descricao text,
    criado_em timestamptz NOT NULL DEFAULT now(),
    UNIQUE(codigo,dimensoes)
);
-- A dimensão real depende do modelo escolhido. Nenhum modelo é cadastrado automaticamente.
CREATE TABLE public.acervo_embeddings (
    trecho_id bigint NOT NULL REFERENCES public.acervo_trechos(id),
    modelo_codigo text NOT NULL,
    dimensoes integer NOT NULL,
    embedding public.vector NOT NULL,
    criado_em timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(trecho_id,modelo_codigo),
    FOREIGN KEY(modelo_codigo,dimensoes) REFERENCES public.modelos_embedding(codigo,dimensoes),
    CHECK (public.vector_dims(embedding)=dimensoes),
    CHECK (public.vector_norm(embedding)>0)
);
-- Índice parcial por modelo, com dimensão explícita: não mistura espaços vetoriais.
CREATE PROCEDURE public.criar_indice_embedding(p_modelo text)
LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
DECLARE n integer; nome text;
BEGIN
 SELECT dimensoes INTO STRICT n FROM public.modelos_embedding WHERE codigo=p_modelo;
 nome:='ix_embedding_' || md5(p_modelo);
 EXECUTE format('CREATE INDEX IF NOT EXISTS %I ON public.acervo_embeddings USING hnsw '
                || '((embedding::public.vector(%s)) public.vector_cosine_ops) WHERE modelo_codigo=%L',
                nome,n,p_modelo);
END $$;
REVOKE ALL ON PROCEDURE public.criar_indice_embedding(text) FROM PUBLIC;

-- A busca exige o mesmo modelo do vetor da pergunta e usa apenas fontes liberadas.
CREATE FUNCTION public.buscar_acervo_vetorial(p_modelo text,p_consulta public.vector,p_limite integer DEFAULT 5)
RETURNS TABLE(trecho_id bigint,conteudo text,identificador text,titulo text,url_origem text,distancia double precision)
LANGUAGE plpgsql STABLE SET search_path=pg_catalog,public AS $$
DECLARE n integer;
BEGIN
 SELECT dimensoes INTO STRICT n FROM public.modelos_embedding WHERE codigo=p_modelo;
 IF p_consulta IS NULL OR public.vector_dims(p_consulta)<>n OR public.vector_norm(p_consulta)=0 THEN
   RAISE EXCEPTION 'Vetor de consulta inválido ou com dimensão diferente do modelo';
 END IF;
 IF p_limite IS NULL OR p_limite NOT BETWEEN 1 AND 100 THEN
   RAISE EXCEPTION 'Limite deve estar entre 1 e 100';
 END IF;
 RETURN QUERY EXECUTE format(
   'SELECT t.id,t.conteudo,t.identificador::text,t.titulo::text,t.url_origem::text, '
   || '(e.embedding::public.vector(%1$s) OPERATOR(public.<=>) $1::public.vector(%1$s))::double precision '
   || 'FROM public.acervo_embeddings e JOIN public.vw_acervo_recuperavel t ON t.id=e.trecho_id '
   || 'WHERE e.modelo_codigo=%2$L ORDER BY e.embedding::public.vector(%1$s) '
   || 'OPERATOR(public.<=>) $1::public.vector(%1$s) LIMIT $2',n,p_modelo)
 USING p_consulta,p_limite;
END $$;
REVOKE ALL ON FUNCTION public.buscar_acervo_vetorial(text,public.vector,integer) FROM PUBLIC;
REVOKE ALL ON public.modelos_embedding,public.acervo_embeddings FROM PUBLIC;
-- Comentários breves das estruturas novas.
COMMENT ON TABLE public.modelos_embedding IS 'Modelos de embeddings e suas dimensões.';
COMMENT ON COLUMN public.modelos_embedding.codigo IS 'Identificador do modelo e de sua versão.';
COMMENT ON COLUMN public.modelos_embedding.dimensoes IS 'Quantidade de componentes do vetor.';
COMMENT ON COLUMN public.modelos_embedding.descricao IS 'Descrição.';
COMMENT ON COLUMN public.modelos_embedding.criado_em IS 'Data e hora de criação.';
COMMENT ON TABLE public.acervo_embeddings IS 'Vetores dos trechos, separados por modelo.';
COMMENT ON COLUMN public.acervo_embeddings.trecho_id IS 'Trecho institucional vinculado.';
COMMENT ON COLUMN public.acervo_embeddings.modelo_codigo IS 'Modelo que gerou o embedding.';
COMMENT ON COLUMN public.acervo_embeddings.dimensoes IS 'Quantidade de componentes do vetor.';
COMMENT ON COLUMN public.acervo_embeddings.embedding IS 'Vetor numérico gerado pelo modelo de embeddings.';
COMMENT ON COLUMN public.acervo_embeddings.criado_em IS 'Data e hora de criação.';
COMMIT;

-- Uso posterior (substituir modelo e dimensão pelos valores reais):
-- INSERT INTO public.modelos_embedding(codigo,dimensoes) VALUES('seu-modelo',1536);
-- CALL public.criar_indice_embedding('seu-modelo');
-- SELECT * FROM public.buscar_acervo_vetorial('seu-modelo','[vetor real da pergunta]'::public.vector,5);
-- A aplicação deve gerar e gravar os embeddings. O SQL não chama modelos de IA.

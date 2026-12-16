-- Somente para o PostgreSQL descartável do RF05. A migration 001 complementa
-- um banco já existente. Aqui criamos apenas os pré-requisitos das fixtures.
\set ON_ERROR_STOP on
DO $$
BEGIN
    IF current_database() <> 'rf05_test' THEN
        RAISE EXCEPTION 'A inicialização dos testes exige o banco rf05_test';
    END IF;
END $$;

CREATE TABLE analytics_gold.dim_servico_seduc (codigo varchar(16) PRIMARY KEY);
CREATE TABLE public.solicitantes (id serial PRIMARY KEY);
CREATE TABLE public.solicitacoes (
    id serial PRIMARY KEY, solicitante_id integer REFERENCES public.solicitantes,
    protocolo text, categoria text, situacao text, versao_atual integer, criado_em timestamptz
);
CREATE TABLE public.anexos (id serial PRIMARY KEY, tamanho_bytes bigint);
CREATE TABLE public.dicionarios_resposta (
    id serial PRIMARY KEY, solicitacao_id integer REFERENCES public.solicitacoes,
    versao integer, dados_json json, publicavel boolean
);
CREATE TABLE public.revisoes_humanas (
    id serial PRIMARY KEY, solicitacao_id integer REFERENCES public.solicitacoes,
    dicionario_id integer REFERENCES public.dicionarios_resposta, decisao text, criado_em timestamptz
);
CREATE TABLE public.auditoria_eventos (id serial PRIMARY KEY);
CREATE TABLE public.historico_estados (id serial PRIMARY KEY, solicitacao_id integer, criado_em timestamptz);

-- Os cenários sintéticos cobrem também documentos legados sem metadados,
-- fontes sem serviços associados e versões com vigência desconhecida.
CREATE TABLE catalogo_local.fontes_acervo (
    id serial PRIMARY KEY, codigo_documento text NOT NULL UNIQUE, titulo text NOT NULL,
    orgao text, tipo text, formato text, url_origem text, data_publicacao date,
    data_acesso date, versao_atual text, vigencia_inicio date, vigencia_fim date,
    status_vigencia text, autorizado boolean NOT NULL, servicos_relacionados json,
    finalidade text, observacoes text, atualizado_em timestamptz
);
CREATE TABLE acervo_estruturado.documentos_versoes (
    id serial PRIMARY KEY, fonte_id integer REFERENCES catalogo_local.fontes_acervo ON DELETE CASCADE,
    numero_versao integer, sha256 varchar(64) NOT NULL, caminho_silo text, tamanho_bytes integer,
    metodo_extracao text, vigente boolean, nao_confiavel boolean, pii_detectado boolean DEFAULT false,
    coletado_em timestamptz, processado_em timestamptz,
    UNIQUE (fonte_id, sha256), UNIQUE (fonte_id, numero_versao)
);
CREATE TABLE acervo_estruturado.documentos_elementos (
    id serial PRIMARY KEY,
    versao_documento_id integer NOT NULL REFERENCES acervo_estruturado.documentos_versoes ON DELETE CASCADE,
    ordem integer NOT NULL, tipo_elemento text, secao_hierarquia text, pagina integer,
    linha_inicio integer, linha_fim integer, conteudo_texto text, dados_tabela_json json,
    elemento_hash varchar(64), metadados_origem json, UNIQUE (versao_documento_id, ordem)
);

\i /migrations/001_base_sem_pgvector.sql
\i /migrations/002_pgvector_opcional.sql
\i /migrations/003_rf05_chunking.sql
\i /migrations/004_rf05_proveniencia_trechos.sql
\i /migrations/005_rf05_embeddings_hash.sql

-- Clonar o esquema antes de aceitar conexões de teste.
\connect postgres
CREATE DATABASE rf05_publicflow TEMPLATE rf05_test;
CREATE DATABASE rf05_embeddings_validation_005_20261213 TEMPLATE rf05_test;

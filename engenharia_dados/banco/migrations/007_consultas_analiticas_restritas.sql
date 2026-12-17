-- Conta efetiva do agente: leitura apenas das tabelas institucionais mapeadas.
BEGIN;
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'seduc_analytics_reader') THEN
        CREATE ROLE seduc_analytics_reader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
    END IF;
    EXECUTE format('GRANT seduc_analytics_reader TO %I', current_user);
END $$;
GRANT USAGE ON SCHEMA analytics_gold TO seduc_analytics_reader;
DO $$
DECLARE nome text;
BEGIN
    FOREACH nome IN ARRAY ARRAY[
        'dim_escola_mt', 'fato_censo_escolar_mt', 'fato_ideb_escola_mt', 'dim_dre',
        'dim_servico_seduc', 'dim_projeto_seduc', 'fato_agenda_secretario',
        'fato_contratacoes_pncp', 'fato_fnde_repasses_seduc', 'fato_orcamento_seduc'
    ] LOOP
        IF to_regclass('analytics_gold.' || nome) IS NOT NULL THEN
            EXECUTE format('GRANT SELECT ON TABLE analytics_gold.%I TO seduc_analytics_reader', nome);
        END IF;
    END LOOP;
END $$;
INSERT INTO public.schema_migrations (versao)
VALUES ('007_consultas_analiticas_restritas')
ON CONFLICT (versao) DO NOTHING;
COMMIT;

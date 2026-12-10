-- Inicializacao idempotente de schemas e database de governanca no PostgreSQL
-- Executado automaticamente na primeira subida do container postgres

CREATE SCHEMA IF NOT EXISTS operacional;
CREATE SCHEMA IF NOT EXISTS auditoria;
CREATE SCHEMA IF NOT EXISTS acervo_estruturado;
CREATE SCHEMA IF NOT EXISTS analytics_gold;
CREATE SCHEMA IF NOT EXISTS catalogo_local;

SELECT 'CREATE DATABASE openmetadata_db'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'openmetadata_db')\gexec

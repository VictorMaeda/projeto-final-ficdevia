-- Inicializacao idempotente de schemas no PostgreSQL
-- Executado automaticamente na primeira subida do container postgres

CREATE SCHEMA IF NOT EXISTS operacional;
CREATE SCHEMA IF NOT EXISTS auditoria;
CREATE SCHEMA IF NOT EXISTS acervo_estruturado;
CREATE SCHEMA IF NOT EXISTS analytics_gold;
CREATE SCHEMA IF NOT EXISTS catalogo_local;

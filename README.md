# Engenharia de Dados - SEDUC-MT

Projeto SEDUC-MT com backend, frontend e visualizacao de dados no Superset.

## Estrutura do projeto

```text
.
├── .github/workflows/
│   ├── backend-ci-cd.yml
│   ├── frontend-ci-cd.yml
│   └── superset-ci-cd.yml
├── backend/
│   ├── __init__.py
│   ├── configuracao.py
│   ├── banco/
│   ├── dominio/
│   ├── esquemas/
│   └── servicos/
├── frontend/
├── superset/
│   ├── Dockerfile
│   ├── superset_config.py
│   ├── requirements.txt
│   ├── assets/
│   │   ├── metadata.yaml
│   │   ├── dashboards/
│   │   ├── charts/
│   │   ├── datasets/
│   │   └── databases/
│   ├── scripts/
│   │   ├── export_assets.py
│   │   ├── import_assets.py
│   │   └── validate_assets.py
│   └── tests/
├── deploy/
│   └── docker-compose.prod.yml
├── .env.example
├── .gitignore
├── pyproject.toml
└── README.md
```

O `backend/` concentra a configuracao, a persistencia (`banco/`), os codigos
de dominio (`dominio/`), os contratos de validacao (`esquemas/`) e as regras
de negocio (`servicos/`). Os imports Python usam o pacote `backend`.

O `engenharia_dados/` implementa a camada de ingestao, extracao multiformato (`RF02`, `RF03`),
persistencia isolada (`RF04`), estruturacao do `DicionarioResposta` (`RF10`),
auditoria/DLQ (`RF12`), pipelines **Apache Hop** e **Apache Spark (Delta Lake)**,
armazenamento **Silo (`pgsty/silo`)** e governanca **OpenMetadata**.

## Como subir a stack de dados local (Docker)

```bash
cp .env.example .env
docker compose --env-file .env -f deploy/docker-compose.yml --profile pipelines --profile governanca up -d
```

## Como rodar os testes

```bash
cp .env.example .env
uv sync --extra extracao
uv run pytest
```

Ou via container `worker-extracao` (Python 3.12 + Tesseract PT-BR):

```bash
docker compose -f deploy/docker-compose.yml --profile pipelines run --rm worker-extracao pytest
```

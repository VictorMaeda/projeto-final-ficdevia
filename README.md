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
O `pyproject.toml` na raiz gerencia as dependencias e o empacotamento do backend.

As pastas vazias incluem `.gitkeep` para serem versionadas pelo Git.
Os novos arquivos sao uma estrutura inicial: Docker, scripts, assets e
servicos de producao ainda precisam ser configurados. Os workflows sao
manuais e apenas informam que o CI/CD esta pendente.

## Como rodar os testes

```bash
cp .env.example .env
uv sync
uv run pytest
```

# Engenharia de dados e estrutura compartilhada

Guia da camada trazida de leonardo-ramos, versão 7e50a35. Os comandos abaixo são executados na raiz do repositório. Os exemplos de ambiente são locais; a subida de containers e o uso de chaves de API dependem da configuração correspondente.

## Conexão com o portal

Os modelos operacionais, códigos de serviço, contratos e estados ficam em backend/. A camada engenharia_dados/ usa esses mesmos contratos e acrescenta seus próprios modelos de ingestão, catálogo e processamento. A interface HTML, CSS e JS fica em frontend/.

O adaptador web está em backend/integracao_dados.py. A API preserva o formato HTTP publicado em docs/api-preliminar.md. O portal usa as tabelas operacionais SQL e complementos em backend/banco/modelos_portal.py. O JSON anterior em .local/demo.json é importado uma única vez para o banco, preservando o original e os anexos. Os extratores e os demais serviços da stack continuam sem acionamento automático pelo atendimento demonstrativo. Veja [Conexão SQL](conexao-sql.md).

Para executar o portal, use uv sync --locked e uv run python run.py. Para testar os contratos e os fluxos web, use uv run pytest. A configuração de descoberta contempla testes/ e tests/.

## Atualização integrada

A versão 7e50a35 acrescenta coleta e processamento FNDE, três tabelas Gold (repasses, SIOPE e matrículas FUNDEB), cache por manifesto, rotas do worker e workflows Apache Hop. A infraestrutura também pode ser dividida pelos arquivos deploy/docker-compose.core.yml e deploy/docker-compose.pipelines.yml.

As tabelas de atendimento do backend são inicializadas separadamente dos schemas analíticos. O portal mantém os perfis cidadão e servidor, as tabelas sem prefixo web_ e sua própria API. Importar os novos modelos não ativa pipelines nem modifica o banco em execução.

## Guia da camada de dados

O extra governanca instala o cliente HTTP utilizado pela integração REST do projeto. O SDK openmetadata-ingestion 1.6 exige SQLAlchemy anterior à versão 2, enquanto o backend usa SQLAlchemy 2. Por isso, a ingestão oficial permanece isolada no serviço openmetadata-ingestion dos arquivos Docker Compose, com a imagem fornecida pelo Leonardo. O SDK não deve ser instalado no mesmo ambiente do portal.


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

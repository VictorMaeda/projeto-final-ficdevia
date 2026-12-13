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
auditoria/DLQ (`RF12`), pipelines **Apache Hop** e **Apache Spark (Delta Lake)** e
armazenamento **Silo (`pgsty/silo`)**.

## Como subir a stack de dados local (Docker)

```bash
cp .env.example .env
docker compose --env-file .env -f deploy/docker-compose.yml --profile pipelines up -d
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
## RF05 — normalização, adaptação e identidade estrutural

As etapas 3C a 3F do RF05 implementam a preparação determinística dos elementos
documentais para o chunking. O fluxo ainda não persiste a identidade estrutural em
uma tabela complementar e não executa chunking, embeddings ou persistência de chunks.

### Normalização versionada

O normalizador está em
`engenharia_dados/identidade/normalizacao.py` e utiliza a versão `normalization-v1`.
Ele remove caracteres NUL e converte `CRLF` e `CR` para `LF`. Unicode, espaços, tabs,
pontuação e conteúdo tabular são preservados. A política não aplica `strip`, não remove
acentos e não colapsa espaços. Versões desconhecidas são rejeitadas.

A versão usada pelo adaptador vem de `ChunkingConfig.versao_normalizacao`; portanto,
ela é refletida na configuração canônica e no respectivo `config_hash`. Uma alteração
futura do normalizador exige uma nova versão explícita para preservar identidades
anteriores.

### Adaptador de elementos

`engenharia_dados/banco/adaptador_elementos.py` transforma
`DocumentoElemento` em `ElementoChunkInput`. A operação consulta a versão documental,
filtra os elementos por essa versão e os ordena por `ordem`. Para cada registro,
constrói um `DescritorElemento`, seleciona apenas a lista fechada de metadados
estruturais autorizados, aplica o normalizador configurado e gera uma
`IdentidadeElemento` com as funções canônicas existentes.

O adaptador é somente leitura. O campo legado `elemento_hash` não é usado como
identidade RF05. Os metadados `ocr`, `metodo_ocr` e `qualidade_ocr` permanecem
disponíveis para confiança e proveniência, mas não participam de
`element-anchor-v2`. Offsets ou hashes de segmentos de origem não são inventados.

### Versionamento das identidades

`element-anchor-v1` é o contrato histórico, reproduzido por
`calcular_element_anchor_v1()` quando todos os dados históricos necessários ainda
estão disponíveis. A representação canônica original inclui a versão, tipo, seção,
página, linhas, metadados estruturais e ocorrência local, serializados com
`canonical-json-v1` e hash SHA-256. Se a ingestão tiver descartado algum dado, a
âncora histórica não pode ser reconstruída com segurança.

`element-anchor-v2`, calculado por `calcular_element_anchor()`, é a versão atual.
Ela separa metadados estruturais de metadados operacionais e mantém OCR fora da
âncora. `element-fingerprint-v1` combina a âncora estrutural com
`element_content_hash`; a versão da fórmula do fingerprint é independente da versão
da âncora recebida.

Na futura persistência complementar, as versões da âncora, do fingerprint e da
normalização deverão ser registradas separadamente, junto do descritor estrutural
utilizado. Essa tabela ainda não foi implementada.

### Limitações atuais

- A identidade estrutural ainda não é persistida em tabela complementar.
- Elementos com âncoras duplicadas são rejeitados explicitamente.
- Nenhuma `ocorrencia_local` artificial baseada em ordem global ou `elemento_id` é criada.
- Offsets e hashes de segmentos originais não são inventados.
- Alterações no vocabulário de metadados exigem evolução versionada do contrato.
- A reconstrução histórica depende dos dados originais preservados na ingestão.
- O adaptador não executa chunking, embeddings nem persistência.

### Validação específica

Os comandos abaixo definem a validação dos contratos de identidade e do adaptador.
Eles são comandos de referência; esta atualização documental não afirma que foram
executados nesta etapa:

```powershell
.\.venv\Scripts\pytest.exe -q testes/test_identidade_elementos.py testes/test_adaptador_elementos.py testes/test_contratos_chunking.py testes/test_chunking.py
.\.venv\Scripts\ruff.exe check engenharia_dados/identidade/normalizacao.py engenharia_dados/identidade/elementos.py engenharia_dados/banco/adaptador_elementos.py testes/test_identidade_elementos.py testes/test_adaptador_elementos.py
.\.venv\Scripts\python.exe -m compileall -q engenharia_dados/identidade/normalizacao.py engenharia_dados/identidade/elementos.py engenharia_dados/banco/adaptador_elementos.py testes/test_identidade_elementos.py testes/test_adaptador_elementos.py
```

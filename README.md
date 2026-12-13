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

## RF05 — preparação de chunks e spans para persistência

`mapear_resultado_chunking()` prepara estruturas em memória para chunks e spans a
partir de um `ChunkingResult` concluído e de identificadores técnicos informados.
O mapeamento preserva hashes, configuração canônica, IDs, fingerprints, metadados,
spans e suas ordens. O hash do conteúdo usa a função canônica existente.

`chunk_documento()` registra em `ChunkingResult.contrato_chunk_id` a versão da
fórmula de ID usada, tanto para resultados com drafts quanto para resultados vazios.
O mapeador rejeita versões ausentes ou não suportadas. Essa declaração não autentica
o produtor: a futura persistência deverá compará-la ao contrato da geração registrada.
Um vetor histórico de regressão fixa `input_hash`, `config_hash`, `generation_id`,
`chunk_fingerprint` e `chunk_id` a partir do comportamento do commit `8d4b067`.

Localizações de spans são convertidas de pares ordenados para objetos JSON;
`reconstruir_localizacao()` recompõe os pares em ordem canônica. O mapeador valida
defensivamente os valores JSON, incluindo Unicode, números finitos, limites
conservadores de inteiros e estruturas aninhadas. Essa validação ainda não comprova
compatibilidade integral com PostgreSQL.

O mapeador não acessa banco, não persiste chunks ou spans, não conclui gerações e
não valida leases. A futura persistência deverá validar FKs, vínculos documentais,
IDs técnicos e contagens. Lease, atomicidade transacional e concorrência PostgreSQL
permanecem pendentes. A suíte atual não comprova concorrência real nem compatibilidade
integral com PostgreSQL.

## RF05 — validação de posse da geração

`RepositorioPersistenciaChunkingSQLAlchemy.validar_posse()` delega a validação a
`LeaseRepository.validar_posse()` usando a mesma instância de `Session`. Toda a
chamada, inclusive a consulta temporal, ocorre sob `no_autoflush`; o retorno e as
exceções originais são preservados. A delegação não executa flush, commit ou rollback.

No caminho de posse válida, a ordem é bloqueio da geração, bloqueio da tentativa e
leitura do relógio. A proteção dos locks depende de manter aberta a transação do
chamador. Os objetos ORM de geração e tentativa não devem ter alterações locais
pendentes: `populate_existing=True` pode substituir esses valores.

Os testes atuais usam SQLite e não comprovam concorrência PostgreSQL. Os locks e a
espera entre transações ainda exigem validação real nesse banco. A delegação ainda
não está integrada à gravação de chunks e spans, e a comparação completa do resultado
mapeado com a geração permanece pendente. A política para expiração da lease durante
uma futura persistência longa também precisa ser definida.

## RF05 — persistência complementar de identidades dos elementos

O modelo SQLAlchemy `DocumentoElementoIdentidade`, em
`engenharia_dados/banco/modelos_identidade_elementos.py`, acrescenta um registro
histórico à fonte documental `DocumentoElemento`. A descrição anterior das etapas
3C a 3F, que aponta a tabela complementar como futura, registra o estado daquela etapa;
o modelo complementar e seu repositório estão agora implementados. A migração de
produção ainda não foi criada nem aplicada.

Uma FK composta associa `(elemento_id, versao_documento_id)` ao elemento da mesma
versão documental. A chave natural única é `(elemento_id, versao_documento_id,
versao_ancora, versao_fingerprint, versao_normalizacao)`. O registro mantém essas
versões, a âncora, `element_content_hash`, fingerprint, conteúdo normalizado,
descritor canônico e SHA-256 documental como snapshots, além da avaliação de
confiança, metadados operacionais e proveniência observados na criação.

As versões de identidade são independentes: `element-anchor-v1` permite reproduzir
a âncora histórica quando seus dados originais estão disponíveis;
`element-anchor-v2` exclui os metadados operacionais de OCR da âncora.
`element_content_hash` é o SHA-256 dos bytes UTF-8 do conteúdo normalizado, e
`element-fingerprint-v1` combina a âncora e esse hash por `canonical-json-v1`.
O suporte operacional atual utiliza somente `normalization-v1`; a chave permite
coexistência estrutural de versões, sem implementar normalizadores futuros.

`RepositorioIdentidadeElementosSQLAlchemy.criar_ou_obter()` valida o elemento e a
versão documental, compara os snapshots de identidade e rejeita divergências sem
sobrescrever o histórico. Chamadas idênticas reutilizam tanto uma identidade
pendente na mesma sessão quanto uma identidade persistida em sessão anterior.
Diferenças apenas em metadados operacionais não substituem a observação histórica.

`construir_elementos_chunking()` continua sendo uma operação de leitura.
`construir_e_persistir_identidades_chunking()` solicita explicitamente a criação ou
recuperação das identidades; uma identidade nova é adicionada à sessão e permanece
pendente, sem ID técnico até o flush. O chamador controla `flush()`, `commit()` e
`rollback()`; a função e o repositório não confirmam a transação automaticamente.

O modelo possui unicidade da chave natural e eventos ORM que impedem atualização
ou exclusão das identidades já persistidas. Antes de atualizar objetos carregados,
o repositório compara seus JSONs com os valores do banco e rejeita divergências
para evitar perda de alterações locais, inclusive quando elas não são rastreadas
pelo ORM. Uma diferença confirmada por outra sessão também pode causar rejeição:
o chamador deve resolver a divergência antes de tentar novamente. Essa proteção ORM
não impede DML direto e não constitui validação de concorrência PostgreSQL. A
comparação e o refresh são consultas separadas, sem locks de concorrência. Não há
migração PostgreSQL para a entidade nesta etapa, e a localização física definitiva
do schema permanece para a consolidação das migrações compartilhadas.

Na validação direcionada anterior, **166 testes passaram** usando SQLite local,
incluindo sessões independentes para idempotência. Esse resultado não valida
concorrência nem comportamento de produção no PostgreSQL. O comando executado foi:

```powershell
.\.venv\Scripts\pytest.exe -q -p no:cacheprovider --tb=short testes/test_repositorio_identidade_elementos.py testes/test_adaptador_elementos.py testes/test_identidade_elementos.py testes/test_contratos_chunking.py testes/test_chunking.py testes/test_modelos_chunking.py
```

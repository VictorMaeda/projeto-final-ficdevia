# SEDUC Atende — Plataforma de Atendimento Educacional (SEDUC-MT)

Aplicação web de atendimento ao cidadão, processamento documental multiformato, revisão humana e painel de indicadores da SEDUC-MT.

## Requisitos

- Python 3.12 (`uv` gerencia o ambiente a partir de `.python-version` e `pyproject.toml`)
- PostgreSQL 16 (com extensão `pgvector` para o acervo vetorial)
- Silo (`pgsty/silo`, compatível com S3) para armazenamento de anexos e acervo

## Configuração

1. Copie `.env.example` para `.env` e preencha `DATABASE_URL`, credenciais do Silo e credenciais do administrador inicial (`ADMIN_NOME`, `ADMIN_EMAIL`, `ADMIN_SENHA`).
2. Aplique as migrations SQL em `engenharia_dados/banco/migrations/` na ordem numérica (`001`, `002`, `003`) no banco PostgreSQL.
3. Instale as dependências:

```bash
uv sync --extra extracao
```

## Execução

### Portal Web e API (FastAPI)

```bash
uv run python run.py
```

Acesse `http://127.0.0.1:8000` para o portal e `http://127.0.0.1:8000/docs` para a documentação OpenAPI.

### Infraestrutura de Dados (Docker)

```bash
docker compose --env-file .env -f deploy/docker-compose.yml --profile pipelines up -d
```

## Perfis de acesso

- `cidadao`: auto-cadastro pelo portal, abertura/acompanhamento/complementação dos próprios pedidos, visualização de respostas aprovadas e chat.
- `servidor`: criado por um `admin`; acessa fila de revisão individual, painel de indicadores (5 tabelas e 5 gráficos) e relatórios gerenciais.
- `admin`: acesso total ao sistema, incluindo criação e gestão de contas `servidor` e `admin`.

Em desenvolvimento (`ATIVAR_CONTAS_DEMO=true` no `.env`), o portal disponibiliza acesso rápido para uma conta de exemplo de cada perfil.

## Testes

```bash
uv run pytest
```

## Agente central com Agno e integração RF05 / RF08

O chat utiliza Agno com ferramentas de consulta de serviços, protocolos autorizados, indicadores e recuperação documental (integrada ao RF05). Configure `OPENAI_API_KEY` no `.env` para ativar a recuperação vetorial e as orientações por IA. Consulte [configuração do agente](docs/agente-agno.md), [otimizações web](docs/desempenho-web.md) e os guias em `docs/arquitetura/`.

---

## RF05 — normalização, adaptação e identidade estrutural

As etapas 3C a 3F do RF05 implementam a preparação determinística dos elementos
documentais para o chunking. Esta seção preserva o histórico dessa etapa; o estado
atual do RF05 está resumido na seção de pipeline abaixo.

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

Na persistência complementar, as versões da âncora, do fingerprint e da
normalização são registradas separadamente, junto do descritor estrutural utilizado.
O modelo e o repositório dessa identidade já estão implementados; a migração física
correspondente ainda depende da consolidação do schema compartilhado.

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

O mapeador continua sendo uma operação em memória e não acessa banco. A persistência
SQLAlchemy, o controle de posse, a atomicidade transacional e a projeção span--trecho
estão implementados em repositórios e migrations próprios; sua validação PostgreSQL
depende do ambiente de integração configurado.

## RF05 — validação de posse da geração

`RepositorioPersistenciaChunkingSQLAlchemy.validar_posse()` delega a validação a
`LeaseRepository.validar_posse()` usando a mesma instância de `Session`. Toda a
chamada, inclusive a consulta temporal, ocorre sob `no_autoflush`; o retorno e as
exceções originais são preservados. A delegação não executa flush, commit ou rollback.

No caminho de posse válida, a ordem é bloqueio da geração, bloqueio da tentativa e
leitura do relógio. A proteção dos locks depende de manter aberta a transação do
chamador. Os objetos ORM de geração e tentativa não devem ter alterações locais
pendentes: `populate_existing=True` pode substituir esses valores.

Os testes unitários usam SQLite, enquanto os testes PostgreSQL são condicionados às
variáveis de ambiente próprias de cada suíte. A delegação mantém a mesma sessão e
deixa `flush`, `commit` e `rollback` sob responsabilidade do chamador; concorrência
real e expiração de lease continuam dependentes do ambiente PostgreSQL isolado.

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

## RF05 — pipeline atual de chunks, embeddings e recuperação

O fluxo atual do RF05 percorre:

`elementos → chunks canônicos → spans → trechos físicos → embeddings → persistência → recuperação PostgreSQL → evidências/candidatas`

As gerações, chunks e spans possuem identidade, hashes e controle de posse. A
projeção materializa spans em trechos físicos e mantém a associação persistente
entre trecho, span, chunk, geração, versão documental, elemento e fonte.

As implementações de embeddings geram vetores a partir do conteúdo do chunk ou do
trecho físico, preservando modelo, dimensão, ordem e hash SHA-256 do conteúdo
enviado ao provider. A migration `005_rf05_embeddings_hash.sql` adiciona o hash
verificável à persistência de embeddings legada; registros sem hash permanecem não
verificados até regeneração ou política operacional específica.

O repositório de embeddings valida trecho, modelo, dimensão e hash, delega a
transação à sessão fornecida e reconhece reexecuções idênticas sem duplicação. O
executor PostgreSQL usa `public.buscar_acervo_vetorial()`, valida a proveniência
completa e preserva ordem, citações, evidências aceitas e candidatas para revisão.
`PonteConsultaTextual` gera exatamente um embedding da consulta e reutiliza o
executor vetorial, sem duplicar a recuperação.

As migrations `003_rf05_chunking.sql`, `004_rf05_proveniencia_trechos.sql` e
`005_rf05_embeddings_hash.sql` correspondem, respectivamente, ao chunking, à
proveniência span–trecho e ao hash de integridade dos embeddings. A execução das
migrations e os testes PostgreSQL exigem um banco isolado e não devem usar produção.

Os testes unitários e contratuais não exigem PostgreSQL. Os testes de projeção e do
executor usam `RF05_PG_PROJECTION_URL` e verificam um PostgreSQL 16 preparado para
projeção; quando a variável não está definida, esses testes são ignorados. A suíte
de persistência de embeddings usa `RF05_PG_EMBEDDINGS_URL` e exige que a conexão
aponte para o banco descartável `rf05_embeddings_validation_005_20261213`; sem a
variável, os testes são ignorados, e uma conexão para outro banco falha de propósito.
Exemplos de configuração devem ser feitos somente no processo de teste, com uma
conexão local isolada:

```powershell
$env:RF05_PG_PROJECTION_URL = "<conexao-local-para-rf05_test>"
$env:RF05_PG_EMBEDDINGS_URL = "<conexao-local-para-rf05_embeddings_validation_005_20261213>"
```

Os comandos direcionados, sem chamadas reais à OpenAI, são:

```powershell
.\.venv\Scripts\pytest.exe -q -p no:cacheprovider testes/test_executor_recuperacao_postgres.py testes/test_projecao_trechos_postgres.py
.\.venv\Scripts\pytest.exe -q -p no:cacheprovider testes/test_repositorio_embeddings_postgres.py
```

### Execução ponta a ponta em ambiente local

O pipeline local pode ser executado por outro integrante sem alterar o código:

`ingestão do arquivo -> elementos -> chunks -> trechos físicos -> embeddings -> PostgreSQL/pgvector -> consulta textual`

Antes de executar, confirme:

- `.venv` criado e dependências sincronizadas; para PDFs digitalizados, instale o extra de extração (`uv sync --locked --group dev --extra extracao`);
- PostgreSQL 16 com pgvector contendo as migrations necessárias e a função `public.buscar_acervo_vetorial()`;
- Silo compatível com S3 em execução, com os buckets configurados;
- uma chave válida em `OPENAI_API_KEY`, mantida somente no `.env` local ou no ambiente do processo;
- `DATABASE_URL` apontando para o banco de teste isolado. O nome do banco é obtido dessa URL.

Exemplo mínimo de `.env` local (substitua os valores; não use este bloco em produção):

```dotenv
AMBIENTE=desenvolvimento
DATABASE_URL=postgresql+psycopg://usuario:senha@localhost:55434/rf05_embeddings_validation_005_20261213
SILO_ENDPOINT=http://localhost:59000
SILO_ACCESS_KEY=chave-local
SILO_SECRET_KEY=segredo-local
SILO_REGION=us-east-1
SILO_BUCKET_LANDING=rf05-landing
SILO_BUCKET_BRONZE=rf05-bronze
SILO_BUCKET_SILVER=rf05-silver
SILO_BUCKET_ANEXOS=rf05-anexos
SILO_BUCKET_QUARENTENA=rf05-quarentena
OPENAI_API_KEY=chave-openai-local
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
OPENAI_EMBEDDING_DIMENSIONS=1536
```

Prepare um diretório temporário com um `MANIFEST.json` e os arquivos que serão ingeridos:

```powershell
$acervo = Join-Path $env:TEMP "rf05-acervo-local"
New-Item -ItemType Directory -Force $acervo | Out-Null
Copy-Item "C:\caminho\para\documento.pdf" (Join-Path $acervo "documento.pdf")
$manifesto = '[{"arquivo":"documento.pdf","coletado":"2026-12-14","obs":"teste local RF05"}]'
[System.IO.File]::WriteAllText(
  (Join-Path $acervo "MANIFEST.json"),
  $manifesto,
  (New-Object System.Text.UTF8Encoding($false))
)
```

Esse formato evita o BOM que pode ser rejeitado pelo leitor JSON. Execute a ingestão somente local:

```powershell
& ".\.venv\Scripts\python.exe" -m engenharia_dados.cli sincronizar-acervo `
  --acervo $acervo `
  --apenas-local
```

Recupere o ID da versão no mesmo banco e indexe-a (ajuste usuário, container e banco ao seu ambiente):

```powershell
$versaoId = docker exec rf05-pgvector16-test psql `
  -U rf05_test `
  -d rf05_embeddings_validation_005_20261213 `
  -Atc "SELECT id FROM acervo_estruturado.documentos_versoes ORDER BY id DESC LIMIT 1;"

& ".\.venv\Scripts\python.exe" -m engenharia_dados.cli indexar-versao `
  --versao-documento-id $versaoId `
  --modelo text-embedding-3-small `
  --dimensoes 1536
```

Faça uma pergunta relacionada ao documento:

```powershell
& ".\.venv\Scripts\python.exe" -m engenharia_dados.cli consultar-acervo `
  --pergunta "Escreva aqui uma pergunta respondida pelo documento" `
  --limite 5
```

A saída JSON contém `estado`, `evidencias`, `citacoes`, `candidatas_revisao` e `revisao_necessaria`. `evidencia` confirma recuperação aceita; `ausencia`, `conflito` e `nao_confiavel` não devem ser tratados como resposta confirmada. Versões novas entram com `nao_confiavel=true` até revisão humana. A CLI retorna evidências e citações, não uma síntese narrativa; a composição da resposta final pertence à camada de coordenação/RF11.

Se retornar `nao_confiavel`, verifique proveniência, vigência e PII antes de qualquer promoção. Não altere essa flag manualmente em produção. PDFs digitalizados também podem exigir `Pillow`, `pytesseract` e o executável Tesseract.

O teste ponta a ponta usa a API de embeddings da OpenAI e pode gerar custo. Testes unitários não fazem chamadas externas; o banco e o Silo devem ser isolados e nunca apontar para produção.

## RF08 — indicadores e minuta gerencial

O RF08 define contratos para snapshots determinísticos de indicadores Gold,
período, filtros, versão, denominadores e limitações. O adaptador valida tipos
escalares, dimensões categóricas, datas, finitude e valores permitidos sem
recalcular indicadores.

A apresentação é determinística e a geração estruturada valida os indicadores
referenciados pelo provider. A validação narrativa numérica compara números com o
snapshot e com limitações respaldadas; números não respaldados exigem revisão
humana. Essa verificação é determinística e numérica: não comprova tendências,
causalidade ou a correção semântica integral da narrativa.

## RF11 — componentes independentes de coordenação

Os componentes independentes de RF11 incluem contratos imutáveis de coordenação,
limites de execução, a ferramenta de recuperação vetorial e a composição de
consulta textual. A ponte preserva estados de recuperação, evidências aceitas,
citações, candidatas e motivos, mantendo candidatas separadas e encaminhando
`REVISAO_NECESSARIA` para revisão humana. Falhas operacionais são sanitizadas e os
componentes possuem testes independentes.

O agente central Agno e sua implantação permanecem sob responsabilidade de Gabriel
e não estão concluídos nesta branch. A especificação PEAS e a integração com o
workflow central dependem da validação global do agente; Fabricio não implementa
essa camada nesta entrega.

## Ambiente de desenvolvimento validado (Windows/PowerShell)

O projeto requer Python 3.12 ou superior. O ambiente local validado utiliza Python 3.12.10,
`uv` 0.13.15 e um ambiente virtual `.venv` na raiz do repositorio. A instalacao do Python
e do Docker nao e realizada por este projeto; confirme essas ferramentas antes de usar os
recursos que dependem delas.

Instale o `uv` pelo instalador oficial para PowerShell, se ainda nao estiver disponivel:

```powershell
irm https://astral.sh/uv/install.ps1 | iex
```

Crie o ambiente virtual usando Python 3.12:

```powershell
uv venv --python 3.12
```

Ative o ambiente e sincronize somente as dependencias do projeto e o grupo de desenvolvimento:

```powershell
.\.venv\Scripts\Activate.ps1
uv sync --locked --group dev --python .\.venv\Scripts\python.exe
```

O comando acima nao instala os extras opcionais `extracao` e `dados`.

Para conferir o formatador/linter:

```powershell
.\.venv\Scripts\ruff.exe check .
```

Para coletar e executar a suite local:

```powershell
.\.venv\Scripts\pytest.exe --collect-only -q
.\.venv\Scripts\pytest.exe -q
```

O ambiente de testes padrão não deve ser interpretado como configuração de produção
nem como habilitação de chamadas reais a provedores pagos. Arquivos locais de
configuração ou fixtures não rastreados podem existir em uma cópia de trabalho, mas
não são dependências garantidas para quem clonar a branch.

Os extras sao instalados somente quando a funcionalidade correspondente for necessaria:

```powershell
uv sync --locked --group dev --extra extracao --python .\.venv\Scripts\python.exe
uv sync --locked --group dev --extra dados --python .\.venv\Scripts\python.exe
```

`extracao` inclui OCR, leitura de documentos, HTTP, S3, OpenAI e transcricao. `dados` inclui
PySpark, Delta Lake, HTTP e S3. Esses extras podem exigir ferramentas ou servicos adicionais.

## Infraestrutura e servicos externos

Os testes unitarios atuais usam SQLite, arquivos temporarios e mocks. PostgreSQL/pgvector,
Silo/S3, Spark, Apache Hop e outros servicos definidos no Compose sao necessarios apenas para
funcionalidades especificas de integracao e operacao. A disponibilidade desses servicos nao e
assumida pelo ambiente local.

## Como subir a stack de dados local (Docker)

A execucao da stack depende de uma validacao especifica da infraestrutura. O perfil
`pipelines` inicia servicos de PostgreSQL/pgvector, Silo, Spark, worker e Apache Hop; ele
tambem inicia o `silo-init`, que executa a inicializacao dos buckets. O comportamento do
workflow padrao do Apache Hop nao foi validado neste ambiente, portanto os comandos Docker
nao sao apresentados como instrucoes executaveis aqui.

O Dockerfile do `worker-extracao` instala Python 3.12, Tesseract PT-BR e `pytest`, mas a
execucao do container ainda requer a validacao da infraestrutura e das dependencias externas.

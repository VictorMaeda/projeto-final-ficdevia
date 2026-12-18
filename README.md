# SEDUC Atende — Plataforma Inteligente de Atendimento (SEDUC-MT)

Aplicação web de atendimento ao cidadão da **Secretaria de Estado de Educação de Mato Grosso (SEDUC-MT)** com recepção de solicitações (`SED01`–`SED10`), processamento documental multiformato, RAG sobre acervo institucional oficial, agente inteligente (Agno), painel gerencial em **Apache Superset**, geração de minutas e revisão humana obrigatória.

> **Aviso de Uso Restrito:** Este repositório é disponibilizado exclusivamente para **avaliação técnica/institucional e portfólio**. Todos os direitos reservados aos autores. É proibido o uso em produção, comercialização, modificação ou redistribuição sem autorização prévia por escrito. Consulte o arquivo [`LICENSE`](LICENSE).

---

## 1. Pré-requisitos

- **Python 3.12+**
- **Docker Desktop** (ou Docker Engine + Docker Compose)
- **Git**
- *(Opcional)* **uv** — o projeto suporta tanto **`venv` + `pip`** (padrão do Python, sem instalar nada extra) quanto **`uv`**.

---

## 2. Configuração do ambiente (`.env`)

1. Copie o modelo de variáveis de ambiente:

```powershell
# Windows (PowerShell)
Copy-Item .env.example .env
```
```bash
# Linux / macOS
cp .env.example .env
```

2. Abra o `.env` e ajuste o necessário para rodar **100% local**:
   - `DATABASE_URL=postgresql+psycopg://seduc_admin:seduc_dev_password@localhost:5432/seduc_dados`
   - `SILO_ENDPOINT=http://localhost:9000`
   - `ADMIN_NOME`, `ADMIN_EMAIL` e `ADMIN_SENHA` (conta administrativa inicial)
   - `OPENAI_API_KEY` *(opcional: necessária para embeddings RF05, agente Agno, transcrição de áudio e minutas via LLM; sem ela o portal funciona em modo determinístico/fallback)*

> Nunca versione o arquivo `.env` com senhas ou chaves reais.

---

## 3. Subir infraestrutura local (PostgreSQL + pgvector e Silo S3)

Suba o banco de dados e o Object Storage S3-compatível (`pgsty/silo`):

```bash
docker compose --env-file .env -f deploy/docker-compose.yml up -d postgres silo
```

Verifique se ambos estão `healthy`:

```bash
docker ps --filter name=seduc-
```

- **PostgreSQL 16 + pgvector:** `localhost:5432`
- **Silo (API S3):** `http://localhost:9000`
- **Silo (Console Web):** `http://localhost:9001` (credenciais em `SILO_ACCESS_KEY` / `SILO_SECRET_KEY` no `.env`)

### Inicializar os buckets do Silo

```bash
docker exec seduc-silo sh -c 'mc alias set local http://localhost:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" >/dev/null && mc mb --ignore-existing local/landing local/bronze local/silver local/anexos local/quarentena'
```

---

## 4. Aplicar as migrations do banco (`001` a `008`)

A migration 001 pressupõe tabelas operacionais e do acervo já existentes. Em um banco totalmente vazio, ela falha em `public.solicitantes`. Os scripts deste repositório ainda não fornecem o esquema inicial completo. Para reproduzir o ambiente, é necessário obter o esquema-base compatível da equipe antes de aplicar as migrations. As fixtures de `deploy/postgres/init-testes.sql` são sintéticas e não substituem esse esquema.

Com o esquema-base compatível instalado, execute as migrations em ordem numérica usando o container `seduc-postgres`:

**Windows (PowerShell):**
```powershell
$migrations = @(
  "001_base_sem_pgvector.sql",
  "002_pgvector_opcional.sql",
  "003_rf05_chunking.sql",
  "004_rf05_proveniencia_trechos.sql",
  "005_rf05_embeddings_hash.sql",
  "006_perfis_autenticacao_portal.sql",
  "007_consultas_analiticas_restritas.sql",
  "008_notificacoes_usuario.sql"
)
foreach ($m in $migrations) {
  Get-Content "engenharia_dados/banco/migrations/$m" -Raw | docker exec -i seduc-postgres psql -U seduc_admin -d seduc_dados -v ON_ERROR_STOP=1
}
```

**Linux / macOS:**
```bash
for m in \
  001_base_sem_pgvector.sql \
  002_pgvector_opcional.sql \
  003_rf05_chunking.sql \
  004_rf05_proveniencia_trechos.sql \
  005_rf05_embeddings_hash.sql \
  006_perfis_autenticacao_portal.sql \
  007_consultas_analiticas_restritas.sql \
  008_notificacoes_usuario.sql; do
  docker exec -i seduc-postgres psql -U seduc_admin -d seduc_dados -v ON_ERROR_STOP=1 < "engenharia_dados/banco/migrations/$m"
done
```

---

## 5. Instalar o `uv` e as dependências Python

O projeto usa `uv.lock` para garantir versões idênticas das dependências (Opção A — recomendada). Caso prefira não instalar o `uv`, use a Opção B (`venv` + `pip`).

### Opção A (Recomendada) — Instalar o `uv` e sincronizar o projeto

#### 1) Instalar o `uv`

**Windows (PowerShell):**
```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```
*(Alternativa via Winget: `winget install --id=astral-sh.uv -e`)*

> Após instalar no Windows, **feche e abra novamente o terminal** (ou o VS Code) para o `uv` entrar no `PATH`.

**Linux:**
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```
*(Se não tiver `curl`, use `wget -qO- https://astral.sh/uv/install.sh | sh`.)*

Adicione ao `PATH` na sessão atual (ou reabra o terminal):
```bash
export PATH="$HOME/.local/bin:$PATH"
```

**macOS:**
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```
*(Alternativa via Homebrew: `brew install uv`)*

#### 2) Confirmar a instalação do `uv`
```bash
uv --version
```

#### 3) Instalar o Python 3.12 (se necessário) e as dependências do projeto
```bash
uv sync --extra extracao
```
*(O `uv` baixa automaticamente o Python 3.12 definido em `.python-version`, cria a `.venv` e instala todas as dependências do `uv.lock`.)*

---

### Opção B (Alternativa sem `uv`) — `venv` + `pip` com `requirements.txt`

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

**Linux / macOS:**
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

---

## 6. Executar a aplicação

### Portal Web e API (FastAPI)

Com `uv` (Opção A):
```bash
uv run python run.py
```
Ou com o ambiente virtual ativo (Opção B):
```bash
python run.py
```

- **Portal Web:** `http://127.0.0.1:8000`
- **Documentação OpenAPI (Swagger):** `http://127.0.0.1:8000/docs`

### Dashboard Gerencial (Apache Superset — RF07)

O dashboard gerencial utiliza **Apache Superset**, mantido pela equipe responsável em `superset/`.

- **Ambiente local do gestor:** consulte [`superset/gestor-local/compose.yml`](superset/gestor-local/compose.yml)
- **Deploy, assets versionados e atualização do dashboard:** consulte [`superset/README.md`](superset/README.md)

### Pipelines de dados e acervo (CLI)

```bash
# Garantir buckets, schemas e seed inicial SED01-SED10
python -m engenharia_dados.cli preparar-ambiente

# Ingerir os documentos locais e seus metadados, sem baixar fontes web
python -m engenharia_dados.cli sincronizar-acervo --apenas-local

# Listar IDs e elegibilidade das versões ingeridas
python -m engenharia_dados.cli listar-versoes-acervo

# Indexar uma versão vigente, autorizada e confiável (RF05, exige OPENAI_API_KEY)
python -m engenharia_dados.cli indexar-versao --versao-documento-id <ID>

# Indexar em lote todas as versões vigentes e autorizadas no RAG (RF05)
python -m engenharia_dados.cli indexar-acervo

# Consultar acervo vetorialmente
python -m engenharia_dados.cli consultar-acervo --pergunta "Quais documentos preciso para matrícula?"
```

*(Se usar `uv`, prefixe os comandos acima com `uv run`.)*

O manifesto em `acervo docs seduc/MANIFEST.json` referencia os originais por SHA-256 e agrupa cópias idênticas. A Carta de Serviços com prazos de 2021, o manual de 2026 e a planilha de escolas de 2024 permanecem como referências históricas. A consulta utiliza somente fontes autorizadas, vigentes e elegíveis.

A migration `007` cria o papel `seduc_analytics_reader`, utilizado em toda consulta SQL do agente. Execute-a com a conta que aplica as migrations; se o portal utilizar outra conta, conceda a ela associação a esse papel. A preparação das tabelas concede leitura somente aos objetos institucionais explicitamente mapeados.

---

## 7. Perfis de acesso

- **`cidadao`**: auto-cadastro pelo portal, abertura/acompanhamento/complementação dos próprios pedidos, visualização de respostas aprovadas e chat.
- **`servidor`**: criado por um `admin`; acessa fila de revisão individual, painel gerencial (Superset) e geração/revisão de minutas de relatórios.
- **`admin`**: acesso total, incluindo gestão de contas `servidor` e `admin`.

Com `ATIVAR_CONTAS_DEMO=true` no `.env`, o portal exibe acesso rápido de demonstração para cada perfil (com dados fictícios).

---

## 8. Testes

Para executar a suíte completa, inicie o Docker e rode na raiz do repositório:

```bash
uv run --frozen python testes/preparar_postgres.py
uv run --frozen pytest -q
```

O primeiro comando cria uma senha aleatória em `.env.testes` (ignorado pelo Git) e sobe o
PostgreSQL 16 com pgvector em `127.0.0.1:55434`. Se a porta estiver ocupada, altere
`RF05_PG_PORT` nesse arquivo e repita o comando. Com o contêiner ativo, basta repetir o segundo comando.

O ambiente usa tabelas de apoio sintéticas e as migrations 001 a 005 do RF05. Os dados
são descartados ao parar o contêiner. A preparação não usa a `DATABASE_URL` do portal.

| Banco de teste | Variáveis usadas pelo pytest |
| --- | --- |
| `rf05_test` | `RF05_PG_TEST_URL`, `RF05_PG_PROJECTION_URL` |
| `rf05_publicflow` | `RF05_PG_PUBLIC_FLOW_URL` |
| `rf05_embeddings_validation_005_20261213` | `RF05_PG_EMBEDDINGS_URL` |

O pytest configura as quatro URLs a partir de `.env.testes`. URLs já exportadas no terminal
têm prioridade e devem apontar apenas para bancos descartáveis. Sem o arquivo e sem essas
variáveis, os testes de integração PostgreSQL são ignorados.

Para encerrar somente o ambiente de testes:

```bash
docker compose --env-file .env.testes -f deploy/docker-compose.testes.yml down
```

---

## 9. Documentação e Entregáveis

Veja o índice completo em [`docs/README.md`](docs/README.md):

- **Projeto e Entregáveis:** [`docs/projeto/ficha-contexto-regras-negocio.md`](docs/projeto/ficha-contexto-regras-negocio.md) · [`docs/projeto/relatorio-tecnico-entregaveis.md`](docs/projeto/relatorio-tecnico-entregaveis.md)
- **Agente e Guardrails (RF11):** [`docs/agente/agente-agno.md`](docs/agente/agente-agno.md) · [`docs/agente/guia-integracao-rf11.md`](docs/agente/guia-integracao-rf11.md)
- **Arquitetura, RAG (RF05), Minutas (RF08) e Web:** [`docs/arquitetura/`](docs/arquitetura/)
- **Banco de Dados:** [`docs/banco/catalogo-schemas-tabelas-seduc.md`](docs/banco/catalogo-schemas-tabelas-seduc.md)
- **Superset (Painel Gerencial — RF07):** [`superset/README.md`](superset/README.md)

---

## 10. Autoria e Licença

**Desenvolvido por:**
- Fabricio Mauro de Oliveira Figueiredo
- Gabriel Moreira Branco
- Leonardo de Oliveira Ramos
- Victor Maeda Chinen

**Licença:** Todos os direitos reservados (`All Rights Reserved`). Disponibilizado exclusivamente para fins de **avaliação** e **portfólio**. Para mais detalhes sobre as restrições de uso, consulte [`LICENSE`](LICENSE).

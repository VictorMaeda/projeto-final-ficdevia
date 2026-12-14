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

## Agente central com Agno

O chat utiliza Agno com ferramentas de consulta de serviços, protocolos autorizados e indicadores. Configure `OPENAI_API_KEY` no `.env` para ativar as orientações por IA; sem chave, a indisponibilidade é informada explicitamente. Consultas diretas de protocolo continuam disponíveis sem IA. As decisões de atendimento permanecem no fluxo de revisão humana.

O catálogo vem do PostgreSQL. A recuperação documental consulta os trechos existentes por busca textual no SQL e confere a existência, tamanho e hash registrado do original no Silo. Somente documentos elegíveis podem fundamentar respostas; ausência ou falha não ativa fichas locais, JSON de demonstração ou conhecimento próprio como fonte. A busca vetorial RF05/RF11 será integrada após a entrega do Fabrício na `dev`. Consulte [configuração, limites e preparação da integração](docs/agente-agno.md).

Consulte o [diagnóstico e as otimizações de carregamento](docs/desempenho-web.md) para medições, limites e instruções de reinício do servidor.

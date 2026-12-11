# SQL no portal web

O portal usa `SQLRepository` em `backend/sql_repository.py`. A API mantém os mesmos endpoints e permissões; o navegador não recebe credenciais do banco. O arquivo JSON deixou de ser o armazenamento ativo.

## PostgreSQL configurado no .env

Na raiz do projeto, configure o arquivo local `.env` usando `.env.example` como referência:

```dotenv
DATABASE_URL=postgresql+psycopg://USUARIO:SENHA@HOST:5432/NOME_DO_BANCO
EXIBIR_SQL=false
```

Usuário e senha precisam estar codificados como componentes de URL quando contêm caracteres especiais. Por exemplo, a senha fictícia `minha@senha` fica `minha%40senha` na URL; `#` vira `%23` e `%` vira `%25`. Use `urllib.parse.quote(senha, safe="")` sobre a senha original, uma única vez. A senha no PostgreSQL continua igual. Não codifique a URL inteira nem aplique a codificação novamente em uma senha já codificada.

Com o serviço acessível, execute:

```bash
uv sync --locked
uv run python run.py
```

`backend/configuracao.py` carrega as variáveis e `backend/banco/conexao.py` cria o engine e as sessões SQLAlchemy. Dentro dos containers da stack, o hostname do PostgreSQL é `postgres`; com o Python rodando na máquina, use o endereço publicado pelo serviço. O banco precisa existir e o usuário precisa poder criar as tabelas na primeira inicialização.

Se o banco configurado estiver indisponível, a inicialização informa a falha. O portal não muda silenciosamente de banco e não imprime a URL com senha.

## SQLite para desenvolvimento local

Para trabalhar sem um servidor PostgreSQL, use explicitamente:

```bash
uv run python run.py --banco-local
```

O SQL fica em `.local/portal.sqlite3`. A opção substitui `DATABASE_URL` somente nessa execução, sem editar o `.env`. Sem `DATABASE_URL` configurada, esse SQLite também é o padrão. As tabelas e os fluxos do portal são os mesmos.

Para uma demonstração separada:

```bash
uv run python run.py --banco-local --port 8001 --data-dir /tmp/seduc-teste
```

PostgreSQL e SQLite são bancos independentes. Ao trocar o destino, os registros não são sincronizados automaticamente. Mantenha o mesmo destino durante os testes que precisarem preservar continuidade.

## Tabelas utilizadas

Os pedidos são gravados nas tabelas compartilhadas do Leonardo:

- `solicitantes` e `solicitacoes`: proprietário, protocolo, categoria, situação, versão e descrição.
- `anexos`: metadados, hash SHA-256 e caminho do arquivo.
- `dicionarios_resposta`: análises e versões de resposta.
- `revisoes_humanas`: decisão, responsável, justificativa e versão revisada.
- `historico_estados`: eventos e transições do pedido.
- `auditoria_eventos`: ações registradas pelo portal.

As tabelas complementares estão em `backend/banco/modelos_portal.py`. `dados_solicitacoes` guarda estudante, vínculo, finalidade, dados originais do formulário, pendências, avaliação e resposta publicada. `dados_anexos`, `dados_historico` e `dados_revisoes` preservam os identificadores e os detalhes do contrato HTTP. `relatorios` guarda texto, situação, revisão e fotografia dos indicadores. `registros_auditoria` identifica os eventos emitidos pelo portal. `controle_protocolos` controla o contador de protocolos e serializa gravações concorrentes.

Os complementos evitam alterar as colunas existentes nas tabelas do grupo. A inicialização cria as tabelas ausentes; não altera nem apaga as tabelas existentes. Mudanças futuras de colunas precisarão de migrações próprias.

## Importação do JSON anterior

Na primeira inicialização do portal em cada banco:

1. Se houver `demo.json` dentro de `--data-dir`, o portal cria uma cópia em `backups/demo-antes-sql-*.json` e importa pedidos, versões disponíveis, revisões, históricos, avaliações, relatórios e auditoria em uma transação.
2. O JSON original e os arquivos em `uploads/` são preservados. Os anexos continuam no disco; o SQL guarda seus metadados e o caminho. Use a mesma pasta de dados após reiniciar.
3. Um marcador no SQL impede repetir a importação ou recriar os pedidos fictícios em reinícios. As novas gravações vão apenas para o SQL.
4. Se um anexo estiver ausente ou um protocolo já existir sem vínculo ao portal, a importação é cancelada e revertida. Os registros existentes no destino são preservados.

Sem JSON e com as tabelas operacionais vazias, são criados 36 pedidos fictícios. Use `--sem-dados-demo` para iniciar vazio. Use `--nao-importar-json` para iniciar um destino sem importar o arquivo legado; essa opção não remove dados existentes.

O JSON antigo pode não conter as análises completas de versões históricas. Nesses casos, a decisão é preservada, e a versão histórica recebe uma observação de que a análise original não estava disponível; nenhum texto é inventado como resposta aprovada.

## Transações e verificação

Cada operação abre sua sessão SQL. As alterações do pedido, revisão, histórico e auditoria são confirmadas juntas, ou revertidas em caso de erro. PostgreSQL usa bloqueio de linha e SQLite usa transação de escrita explícita para evitar perda de atualizações entre instâncias. O contador é persistido na mesma transação. Para acessar anexos em mais de uma instância, elas precisam compartilhar a pasta de dados.

`GET /api/health` consulta a conexão e informa `storage: "sql"` e `database: "postgresql"` ou `"sqlite"`, sem expor credenciais.

```bash
uv run --locked pytest -q
```

Os testes usam SQLite em pastas temporárias com URL explícita, sem gravar no PostgreSQL da equipe nem nos dados locais. A suíte verifica importação, reinício, rollback, concorrência entre duas instâncias e o contrato da API. A verificação opcional `tests/browser_smoke.py` também usa SQL temporário.

A autenticação continua demonstrativa. A conexão ao SQL não ativa OCR, transcrição, IA, busca vetorial ou serviços externos da stack.

## Renomeação das tabelas antigas

A inicialização renomeia as antigas tabelas com prefixo `web_` para os nomes acima, dentro de uma transação. Os registros e relacionamentos são preservados. A migração pode ser executada novamente sem duplicar dados. Se o nome novo já estiver ocupado junto com o antigo, a operação é cancelada antes de qualquer renomeação, preservando ambos. Reinicie o servidor do portal após atualizar o código.

## Perfis e vínculo com a pessoa

Os perfis humanos ativos são `cidadao` e `servidor`; o servidor reúne atendimento, revisão, indicadores e relatórios. A inicialização converte os valores antigos `revisor` e `gestor` em `servidor` na tabela `solicitantes`, preservando IDs, pedidos e autoria histórica. O valor interno `sistema` continua reservado aos processos da engenharia de dados. A autenticação do portal ainda usa contas fictícias fixas; permissões não são fornecidas pelo navegador.

Cada solicitação aponta para uma pessoa por `solicitacoes.solicitante_id`, com chave estrangeira para `solicitantes.id`. Na API, `owner_id` corresponde ao identificador externo dessa pessoa. Estudante beneficiário e vínculo são dados separados do pedido, em `dados_solicitacoes`; ainda não existe um cadastro independente de beneficiários.

# Desempenho de carregamento do portal

Diagnóstico de 14/12/2026. Os dados continuam vindo do PostgreSQL e do Silo; não foi adicionada base de demonstração ao serviço.

## Causas encontradas

- A abertura aguardava o catálogo completo mesmo nas telas de chat e de usuários, que não precisam dele.
- A sessão era consultada depois do catálogo. Os dados da página eram buscados em outra etapa, somando esperas.
- A existência das tabelas era inspecionada repetidamente, usando conexões adicionais. O catálogo também criava e liberava savepoints sem necessidade no caminho normal.
- As listas buscavam anexos, extrações, dicionários, revisões e histórico de cada pedido antes de renderizar uma tabela.
- Os indicadores carregavam entidades e coleções completas e aplicavam os filtros em Python.
- A distância entre o backend local e o PostgreSQL remoto torna cada viagem ao banco relevante. Poucos registros não significam resposta rápida quando há muitas consultas sequenciais.

## Alterações

- Autenticação busca sessão válida e usuário ativo no mesmo SELECT. Sessões expiradas ou revogadas e usuários desativados continuam bloqueados.
- `GET /api/solicitacoes?resumo=true` e `GET /api/revisoes?resumo=true` retornam só os campos das tabelas em um SELECT com o solicitante. O cidadão continua restrito aos próprios pedidos. Os endpoints individuais e o modo completo das listas preservam os dados de detalhe.
- Indicadores aplicam período, categoria e situação no SQL e selecionam só as colunas usadas. Uma subconsulta encontra a primeira entrega por pedido, preservando a definição da métrica e o fuso de Cuiabá.
- A existência das tabelas dos três schemas do portal é consultada em conjunto. Somente essa estrutura fica em memória por até 60 segundos, por engine. Pedidos, permissões, indicadores e documentos são consultados novamente no SQL. Após uma migration, a estrutura nova aparece depois desse prazo ou do reinício do processo.
- O catálogo é solicitado quando uma tela precisa dele e compartilhado pelas telas durante a mesma abertura do portal, como os serviços já eram mantidos no estado da interface. Uma tentativa que falha pode ser refeita. Não há armazenamento em localStorage ou arquivos JSON.
- A abertura busca metadados e sessão em paralelo. As telas que usam catálogo e dados iniciam essas consultas em paralelo. Chat, usuários, escolas, acervo e lista de relatórios não dependem do catálogo.
- O loading continua sendo mostrado durante consultas pendentes. Não foi adicionado atraso, resposta fictícia ou ocultação do indicador.
- As respostas da API incluem `Server-Timing: app;dur=...`, visível nas ferramentas de desenvolvimento do navegador. As respostas permanecem com `Cache-Control: no-store`.

## Medições no PostgreSQL configurado

Diagnóstico em transações somente de leitura, duas amostras por rotina. Tempos abaixo são da execução direta dos handlers: excluem autenticação HTTP, abertura/fechamento da conexão e renderização no navegador. A rede pode variar. O antes usa o carregamento completo que o portal solicitava; o depois usa os resumos que o portal passou a solicitar.

| Consulta | Antes | Depois | Consultas SQL antes → depois |
| --- | ---: | ---: | ---: |
| Serviços, primeira consulta de estrutura | 4,10 s | 0,72 s | 7 → 3 |
| Serviços, estrutura já conhecida | 3,28 s | 0,41 s | 7 → 2 |
| Indicadores | 1,74–1,84 s | 0,61–0,62 s | 9 → 3 |
| Lista de solicitações | 1,95–2,15 s | 0,16–0,20 s | 8 → 1 |
| Fila de revisão | 2,06–2,46 s | 0,20 s | 7 → 1 |

Em uma conferência adicional, `EXPLAIN (ANALYZE, FORMAT JSON) SELECT 1` levou 211,3 ms de ida e volta, enquanto o PostgreSQL informou 0,124 ms de execução. Isso confirma o peso da comunicação com o banco remoto, mesmo para uma consulta trivial.

A serialização da lista caiu de 106.989 para 10.122 bytes no diagnóstico com os mesmos registros. Essa redução vem de buscar o resumo apropriado para a tabela; a tela individual continua buscando o detalhe.

## Validação

```bash
uv run --locked pytest -q
node --check frontend/assets/js/app.js
```

`testes/test_desempenho_consultas.py` cobre o limite de consultas das listas, isolamento do cidadão, atualização imediata após mudança no SQL, autenticação em uma consulta, invalidação de sessões e os limites de data/primeira entrega dos indicadores. A suíte completa tem 38 testes.

No navegador foram conferidos catálogo sob demanda, consultas paralelas, listas/paginação, detalhe completo, fila de revisão, formulário, preenchimento de exemplo e troca de conta. Com latência controlada apenas no navegador de teste, catálogo e indicadores iniciaram com cerca de 0,5 ms de diferença. O teste usou respostas reais da API com SQL isolado; esse ensaio de navegação não é a medição de latência do PostgreSQL remoto.

## Aplicar e acompanhar

O servidor encontrado durante o diagnóstico estava sem `--reload`. Para carregar o backend alterado, encerre-o no terminal em que foi iniciado e execute:

```bash
uv run python run.py --reload
```

Use `--reload` no desenvolvimento local. Atualize a página com Ctrl + F5 para recarregar o JavaScript.

O próximo ganho de infraestrutura é executar backend e PostgreSQL próximos, na mesma região/rede. O custo da rede continua presente mesmo após reduzir as consultas; isso exige planejar a implantação, não apenas alterar a tela de loading.

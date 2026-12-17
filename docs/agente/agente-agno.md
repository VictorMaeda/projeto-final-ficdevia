# Agente central Agno e integração RF05/RF08

O portal mantém os três perfis (`cidadao`, `servidor` e `admin`), usa `CoordenadorAgno` na camada conversacional e integra diretamente a recuperação vetorial RF05 (`engenharia_dados/recuperacao`) e a geração estruturada de minutas gerenciais RF08 (`engenharia_dados/relatorios`).

## Configurar e executar

As dependências Agno e OpenAI estão no `pyproject.toml` e no `uv.lock`.

```bash
uv sync --locked
uv run python run.py
```

No arquivo local `.env`, configure uma chave válida em `OPENAI_API_KEY`. Nunca inclua a chave no Git. As opções de agente são:

```dotenv
AGENTE_ATIVO=true
AGENTE_MODELO=gpt-4o-mini
AGENTE_LIMITE_FERRAMENTAS=6
AGENTE_TIMEOUT=25
```

O timeout vale para cada chamada ao modelo, sem repetição automática. O limite de ferramentas restringe o ciclo de consultas. Agno gerencia o ciclo modelo → ferramenta → modelo e usa saída estruturada; não recebe uma conexão SQL genérica nem ferramentas de escrita. Referências: [Agent](https://docs.agno.com/reference/agents/agent) e [ferramentas](https://docs.agno.com/tools/agent).

Sem chave, com o agente desativado ou com falha do provedor, orientações por IA retornam indisponibilidade explícita. Com o agente ativo e configurado, o portal trata saudações, esclarecimentos iniciais sobre EJA e busca de vagas sem uma chamada ao modelo. A auditoria identifica essas respostas como `orientacao_chat`. A busca usa município e etapa para listar até três exemplos do Censo Escolar e abre o catálogo filtrado. A disponibilidade por turno deve ser conferida na [Matrícula Web](https://matricula.seduc.mt.gov.br/matweb/hwmconsultavagas.aspx).

O modelo também pode solicitar um esclarecimento predefinido. O portal usa uma pergunta própria e descarta o texto livre sem fonte. Consultas explícitas de protocolo continuam determinísticas e disponíveis sem IA, com a mesma autorização do portal.

## Quadro PEAS (RF11)

| Dimensão | Especificação |
|---|---|
| **Performance** | Respostas fundamentadas em fontes autorizadas e vigentes; zero exposição de decisões não aprovadas ou dados de outros titulares; bloqueio de referências inventadas; encaminhamento humano diante de ausência de evidência ou erro; respeito a limites de ferramentas e timeout com auditoria completa. |
| **Environment** | Portal SEDUC Atende (serviços SED01–SED10), PostgreSQL (`public`, `catalogo_local`, `acervo_estruturado`, `analytics_gold`), Silo (S3) e usuários autenticados (`cidadao`, `servidor`, `admin`). |
| **Actuators** | Ferramentas autorizadas somente de consulta (`consultar_servicos`, `consultar_protocolo`, `listar_minhas_solicitacoes`, `consultar_indicadores`, `recuperar_documentos`, `listar_tabelas_analiticas`, `consultar_dados_analiticos`), resposta estruturada com fontes verificáveis, encaminhamento à revisão humana e registro em `public.auditoria_eventos`. |
| **Sensors** | Mensagens do usuário e histórico recente da sessão autenticada, identidade/perfil da sessão, retornos das consultas SQL/Silo e estados da recuperação documental (`evidencia`, `ausente`, `revisao_necessaria`, `indisponivel`). |

## Componentes e comportamento

- `backend/agente/coordenador.py`: instancia Agno/OpenAIChat, limita ferramentas e valida a saída.
- `backend/agente/ferramentas.py`: vincula consultas ao usuário autenticado, sem aceitar identidade ou perfil vindos do modelo.
- `backend/agente/adaptador_rf05.py`: adaptador concorrente do portal para a recuperação vetorial RF05 (`PonteConsultaTextual` + `ExecutorRecuperacaoPostgreSQL` + `ProvedorOpenAIEmbeddings`), com delegação ao recuperador textual PostgreSQL+Silo apenas quando as tabelas RF05 ou a chave de embeddings não estão disponíveis no PostgreSQL.
- `backend/agente/fontes_banco.py`: catálogo SQL (`analytics_gold.dim_servico_seduc`) e recuperação textual PostgreSQL+Silo (`RecuperadorPostgresSilo`).
- `backend/agente/contratos.py`: contratos da fronteira com o portal e a recuperação documental.
- `backend/servicos/relatorios_rf08.py`: adaptador do portal para `gerar_minuta_gerencial_estruturada` e `ProvedorOpenAIMinuta` (RF08), consumido por `POST /api/relatorios`.
- `POST /api/chat/mensagens`: persiste a conversa, utiliza o coordenador e registra modelo, versão do prompt, fontes e ferramentas na auditoria.

As ferramentas são:

1. `consultar_servicos`: consulta `analytics_gold.dim_servico_seduc` no PostgreSQL. Retorna nome, descrição e público cadastrados, sem tratar o catálogo como comprovação normativa. As telas também usam esse catálogo; não exibem serviços fictícios quando ele está vazio.
2. `consultar_protocolo` e `listar_minhas_solicitacoes`: retornam apenas protocolo, situação, pendências abertas e link do atendimento autorizado; omitem descrição privada, anexos, minutas não aprovadas e dados pessoais. Cidadão acessa somente seus pedidos; servidor/admin acessam atendimentos da equipe.
3. `consultar_indicadores`: somente servidor/admin recebem indicadores calculados. Cidadão recebe negativa antes de qualquer consulta de métricas.
4. `recuperar_documentos`: usa `AdaptadorRecuperacaoRF05` por padrão. No PostgreSQL com tabelas de proveniência RF05 (`acervo_estruturado.documentos_chunks_spans_trechos`) e chave OpenAI configurada, abre sessão somente leitura própria por chamada, executa `PonteConsultaTextual` + `ExecutorRecuperacaoPostgreSQL` e mapeia `EstadoRecuperacao` estritamente: apenas `EVIDENCIA` sem pendência vira `evidencia`; `AUSENCIA` vira `ausente`; `REVISAO_NECESSARIA`, `CONFLITO` e `NAO_CONFIAVEL` viram `revisao_necessaria` sem expor `candidatas_revisao`. Quando o PostgreSQL ainda não possui as tabelas RF05 ou não há chave de embeddings, delega a `RecuperadorPostgresSilo` (`public.vw_acervo_recuperavel` + conferência `HEAD` de tamanho/SHA-256 no Silo). Em bancos não PostgreSQL retorna `indisponivel`.
5. `listar_tabelas_analiticas` e `consultar_dados_analiticos`: executam somente `SELECT`/`WITH` validados por AST (`sqlglot`) sobre tabelas públicas autorizadas em `analytics_gold` (escolas, Censo, IDEB, DREs), com transação somente leitura e papel `seduc_analytics_reader`.

O agente pode orientar e consultar. Ele não aprova, publica, altera pedidos, cria usuários ou emite documentos oficiais. Fontes da resposta vêm das ferramentas, nunca de URLs inventadas pelo modelo. Referências desconhecidas são bloqueadas. Sem evidências válidas, ou quando a recuperação exige revisão, a saída é conservadora e encaminha à equipe.

## Política consolidada de Guardrails (`seduc-agno-v5`)

Todas as travas de segurança e escopo do agente ficam centralizadas nesta camada (`backend/agente/`):

1. **Escopo estrito SEDUC-MT (`coordenador.py` + `contratos.py`):** o agente atende apenas serviços educacionais `SED01`–`SED10`, acervo institucional vigente, protocolos e indicadores autorizados. Perguntas fora do domínio retornam `fora_de_escopo=true` e o backend substitui o texto por `ORIENTACAO_FORA_DE_ESCOPO` (determinístico, sem fontes).
2. **Filtro de relevância no catálogo (`fontes_banco.py`):** `catalogo_do_banco` remove stopwords e tokens curtos (< 3 caracteres) antes do match, evitando falsos positivos em perguntas fora do contexto (ex.: palavras como `como`, `de`, `para`).
3. **Validação obrigatória de evidências (`coordenador.py`):** toda resposta factual do modelo exige `RespostaEstruturada` válida com `referencias` não vazias e 100% presentes nas evidências coletadas naquela rodada; URLs são sempre reconstruídas da ferramenta, nunca do texto do LLM.
4. **RBAC e isolamento em código (`ferramentas.py`):** o agente não tem ferramentas de escrita; `consultar_protocolo` e `consultar_indicadores` verificam perfil (`cidadao`, `servidor`, `admin`) e titularidade em Python antes de consultar o banco.
5. **Anti-prompt-injection e minimização de dados:** conteúdo de documentos, histórico (máx. 8 mensagens da própria sessão) e retornos de ferramentas são tratados como dados não autoritativos; dados pessoais são mascarados na extração (`engenharia_dados/extracao/pii.py`).
6. **Limites operacionais e auditoria (RF12):** limite de 6 chamadas de ferramenta, timeout de 25s sem retries automáticos, registro de modelo, versão do prompt (`seduc-agno-v5`), ferramentas acionadas e fontes em `public.auditoria_eventos`.

As últimas oito mensagens da conversa autenticada são fornecidas como contexto não autoritativo. Elas não são misturadas entre contas. Uma chamada de IA pode enviar a mensagem e essas mensagens anteriores ao provedor configurado; as ferramentas de protocolo não enviam anexos ou descrições privadas. A auditoria registra nomes das ferramentas, não seus argumentos completos.

## Fontes de execução e arquivos locais

O portal usa PostgreSQL para os registros e Silo para os arquivos. Não carrega um JSON local como base de atendimento nem substitui uma consulta vazia por fichas fixas. JSON continua sendo formato de transporte da API e de campos estruturados no SQL; não é uma base alternativa.

HTML, CSS, JavaScript, logo, campos e opções dos formulários são configuração da interface. As contas demo e exemplos de preenchimento, solicitados para testes manuais, continuam explícitos e não alimentam a recuperação documental. As exigências documentais e orientações fixas do antigo catálogo não são usadas como fonte pelo agente nem como lista de requisitos nas telas. A minuta inicial apenas encaminha o pedido para conferência humana, sem inventar orientação específica.

`ClienteStorageLocal` e o provedor OpenAI simulado existem nos testes isolados. A composição padrão da aplicação usa `ClienteSilo` e `RecuperadorPostgresSilo`, sem troca automática para arquivos locais. Sem documentos elegíveis ou com indisponibilidade, a resposta informa falta de evidência.

## Relatórios gerenciais (RF08)

`POST /api/relatorios` calcula o snapshot operacional no banco (`_calcular_indicadores`), converte-o em `SnapshotIndicadores` (`backend/servicos/relatorios_rf08.py`) e executa `gerar_minuta_gerencial_estruturada` (RF08). Com `OPENAI_API_KEY` configurada e `AGENTE_ATIVO=true`, utiliza `ProvedorOpenAIMinuta` e valida cada indicador referenciado contra o snapshot antes de aceitar a redação; sem chave ou diante de falha/divergência numérica, gera a minuta validada via `ProvedorMinutaDeterministico` e registra a origem, modelo, versão do prompt e sinalização de revisão na auditoria.

## Validação sem chamadas pagas

```bash
uv run --locked pytest -q
```

`testes/test_agente_agno.py` e `testes/test_integracao_rf05_rf08_portal.py` cobrem o loop Agno com transporte OpenAI simulado, mapeamento de todos os estados RF05, isolamento por sessão/perfil, geração estruturada de minutas RF08 (sucesso, rejeição de divergência e recorte ausente) e persistência em auditoria sem chamadas pagas.

## Processamento individual e privacidade

O coordenador persistido de atendimento usa extração, recuperação e redação como ferramentas, salvando checkpoints por versão. A rota autenticada `POST /api/solicitacoes/{id}/retomar` retoma somente execuções interrompidas e autorizadas. Falhas e referências ficam correlacionadas em auditoria.

Mensagens e histórico do chat, consultas para embeddings e dados enviados à redação são minimizados. A redação recebe os trechos reais de `trechos_origem`, valida os IDs citados e não chama o modelo quando faltam evidências elegíveis. Sem IA, uma minuta determinística preserva trechos literais e referências para conferência humana.

As consultas analíticas são analisadas por árvore SQL, incluindo CTEs e subconsultas, e limitadas às tabelas de `TABELAS_MAPEADAS`. A execução aplica `SET LOCAL ROLE seduc_analytics_reader`, transação somente leitura e timeout. Não há fallback para privilégios administrativos se a migration `007` estiver ausente.

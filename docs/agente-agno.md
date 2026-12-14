# Agente central Agno e integração futura com a dev

Base deste trabalho: `gabriel-branco` em `0e9a50b`. Os três perfis permanecem `cidadao`, `servidor` e `admin`. Este trabalho não incorpora antecipadamente a branch do Fabrício nem altera as migrations existentes.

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

Sem chave, com o agente desativado ou com falha do provedor, orientações por IA retornam indisponibilidade explícita. O chat não substitui a IA por respostas por palavras-chave. Consultas explícitas de protocolo continuam determinísticas e disponíveis sem IA, com a mesma autorização do portal.

## Quadro PEAS (RF11)

| Dimensão | Especificação |
|---|---|
| **Performance** | Respostas fundamentadas em fontes autorizadas e vigentes; zero exposição de decisões não aprovadas ou dados de outros titulares; bloqueio de referências inventadas; encaminhamento humano diante de ausência de evidência ou erro; respeito a limites de ferramentas e timeout com auditoria completa. |
| **Environment** | Portal SEDUC Atende (serviços SED01–SED10), PostgreSQL (`public`, `catalogo_local`, `acervo_estruturado`, `analytics_gold`), Silo (S3) e usuários autenticados (`cidadao`, `servidor`, `admin`). |
| **Actuators** | Ferramentas autorizadas somente de consulta (`consultar_servicos`, `consultar_protocolo`, `consultar_indicadores`, `recuperar_documentos`), resposta estruturada com fontes verificáveis, encaminhamento à revisão humana e registro em `public.auditoria_eventos`. |
| **Sensors** | Mensagens do usuário e histórico recente da sessão autenticada, identidade/perfil da sessão, retornos das consultas SQL/Silo e estados da recuperação documental (`evidencia`, `ausente`, `revisao_necessaria`, `indisponivel`). |

## Componentes e comportamento

- `backend/agente/coordenador.py`: instancia Agno/OpenAIChat, limita ferramentas e valida a saída.
- `backend/agente/ferramentas.py`: vincula consultas ao usuário autenticado, sem aceitar identidade ou perfil vindos do modelo.
- `backend/agente/fontes_banco.py`: catálogo SQL e recuperação de trechos com original no Silo.
- `backend/agente/contratos.py`: contratos da fronteira com o portal e a recuperação documental.
- `POST /api/chat/mensagens`: persiste a conversa, utiliza o coordenador e registra modelo, versão do prompt, fontes e ferramentas na auditoria.

As ferramentas são:

1. `consultar_servicos`: consulta `analytics_gold.dim_servico_seduc` no PostgreSQL. Retorna nome, descrição e público cadastrados, sem tratar o catálogo como comprovação normativa. As telas também usam esse catálogo; não exibem serviços fictícios quando ele está vazio.
2. `consultar_protocolo`: retorna apenas protocolo, situação e link do atendimento autorizado; omite descrição, anexos e dados pessoais. Cidadão acessa somente seus pedidos; servidor/admin acessam atendimentos da equipe.
3. `consultar_indicadores`: somente servidor/admin recebem indicadores calculados. Cidadão recebe negativa antes de qualquer consulta de métricas.
4. `recuperar_documentos`: usa `RecuperadorPostgresSilo` por padrão. Faz busca textual em `public.vw_acervo_recuperavel`, vinculada a `acervo_estruturado.documentos_versoes` e `catalogo_local.fontes_acervo`. Filtra autorização, vigência e sinalização de dados pessoais. A marca `nao_confiavel`, aplicada por padrão pela ingestão, significa que o conteúdo não fornece instruções ao agente; não é tratada como uma decisão de revisão humana. Confere o original no Silo com `HEAD` (tamanho e metadado SHA-256). Objeto ausente, metadados divergentes ou falha não produzem evidência. Não cria chunks ou embeddings e ainda não executa busca vetorial.

O agente pode orientar e consultar. Ele não aprova, publica, altera pedidos, cria usuários ou emite documentos oficiais. Fontes da resposta vêm das ferramentas, nunca de URLs inventadas pelo modelo. Referências desconhecidas são bloqueadas. Sem evidências válidas, ou quando a recuperação exige revisão, a saída é conservadora e encaminha à equipe.

As últimas oito mensagens da conversa autenticada são fornecidas como contexto não autoritativo. Elas não são misturadas entre contas. Uma chamada de IA pode enviar a mensagem e essas mensagens anteriores ao provedor configurado; as ferramentas de protocolo não enviam anexos ou descrições privadas. A auditoria registra nomes das ferramentas, não seus argumentos completos.

## Fontes de execução e arquivos locais

O portal usa PostgreSQL para os registros e Silo para os arquivos. Não carrega um JSON local como base de atendimento nem substitui uma consulta vazia por fichas fixas. JSON continua sendo formato de transporte da API e de campos estruturados no SQL; não é uma base alternativa.

HTML, CSS, JavaScript, logo, campos e opções dos formulários são configuração da interface. As contas demo e exemplos de preenchimento, solicitados para testes manuais, continuam explícitos e não alimentam a recuperação documental. As exigências documentais e orientações fixas do antigo catálogo não são usadas como fonte pelo agente nem como lista de requisitos nas telas. A minuta inicial apenas encaminha o pedido para conferência humana, sem inventar orientação específica.

`ClienteStorageLocal` e o provedor OpenAI simulado existem nos testes isolados. A composição padrão da aplicação usa `ClienteSilo` e `RecuperadorPostgresSilo`, sem troca automática para arquivos locais. Sem documentos elegíveis ou com indisponibilidade, a resposta informa falta de evidência.

## Preparação para a entrega do Fabrício

Após os conflitos serem resolvidos e publicados na `dev`:

1. Integrar essa versão preservando a autenticação e os três perfis do portal. Não reaplicar migrations somente pela numeração: a 003 de autenticação e a 003 de RF05 têm identificadores e responsabilidades diferentes.
2. Implementar um adaptador que satisfaça `RecuperadorDocumental.buscar(pergunta, servico)` e retorne `ConsultaDocumental`. A implementação deve ser segura para uso concorrente, abrir/fechar sua própria sessão quando necessário e não conservar uma `Session` compartilhada entre requisições.
3. Mapear a consulta textual/vetorial e os estados reais de RF05. Somente evidências autorizadas, vigentes e elegíveis devem resultar em `estado="evidencia"`. Ausência, erro e candidatas pendentes de revisão não viram evidências factuais públicas.
4. Adaptar IDs, texto, título, citações e URLs para `Evidencia`, respeitando o limite de oito evidências e o limite de conteúdo. Preservar o vínculo ao chunk/trecho original; não criar uma segunda segmentação nem outra implementação de embeddings.
5. Injetar o adaptador em `criar_app(recuperador_documental=adaptador)` ou na composição de `app.state.recuperador_documental` antes de servir requisições. A fábrica opcional `agente_factory` existe para composição e testes no servidor, não como parâmetro da API pública.
6. Se o coordenador precisar ser exposto pelo `CoordenadorAgente` do Fabrício, adicionar um adaptador entre o contrato RF11 e `CoordenadorAgno`; não alterar os DTOs da branch dele antecipadamente. Validar o envelope completo, correlação, limites e estados após o merge.
7. Validar a recuperação vetorial RF05 em ambiente PostgreSQL isolado antes de substituir o adaptador textual atual. A busca textual existente não comprova a integração vetorial.

Relatórios seguem o fluxo existente de cálculo, minuta e revisão. O agente consulta os indicadores, mas ainda não chama a geração de minuta RF08 do Fabrício nem substitui sua implementação; essa integração é uma etapa posterior ao alinhamento dos contratos na dev.

## Validação sem chamadas pagas

```bash
uv run --locked pytest -q
```

`testes/test_agente_agno.py` executa o loop real do Agno com um transporte HTTP OpenAI simulado: solicita uma ferramenta, executa-a e recebe a resposta estruturada. Os testes também cobrem chat via FastAPI, persistência/auditoria, ausência de chave, referências inventadas, candidatas pendentes, permissões dos três perfis e isolamento de conversas/protocolos. Também verificam que catálogo ausente não ativa fichas locais, que alterações no SQL aparecem nas consultas e que SQLite não é usado como substituto da recuperação PostgreSQL/Silo.

Esses testes não comprovam disponibilidade ou qualidade de uma resposta de um modelo real. A chamada real depende da chave configurada. A implementação da recuperação não executa embeddings nem aplica migrations no banco remoto. O diagnóstico das fontes é de leitura; não libera documentos pendentes automaticamente.

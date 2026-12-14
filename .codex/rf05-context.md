# Contexto persistente — Projeto Final SEDUC-MT

Este arquivo é o registro operacional compartilhado entre o Codex principal e
`rf05_orchestrator`. Ele cobre RF05 e as demais frentes atribuídas a Fabricio
Mauro, incluindo RF08 e RF11.

## Protocolo operacional

- Um incremento por vez.
- `rf05_orchestrator` planeja, orienta, audita e aprova.
- O Codex principal implementa, testa, corrige e faz staging seletivo.
- Após cada commit aprovado, atualizar este arquivo e iniciar o próximo
  incremento automaticamente enquanto a tarefa permanecer autorizada.
- Não fazer push, migrations, escrita em banco externo, checkout, merge, rebase,
  cherry-pick ou operações destrutivas.
- Preservar alterações locais preexistentes e separar hunks antes do staging.

## Estado atual

- Branch: `fabricio-mauro`
- HEAD: `861eda120680f389725db41a1a9f1c6d42474207`
- Índice: vazio no último levantamento
- Contexto criado em: 2026-12-13
- Percentual RF05 completo: não estimado; a trilha de persistência está em
  desenvolvimento e não representa conclusão do RF05 completo.
- Percentual da trilha de persistência: consulta bloqueante, comparação
  somente leitura e integração preparatória implementadas, validadas e
  commitadas; isso não representa conclusão do RF05 completo.

## Incremento atual

### RF05 — Etapa 5B.4.4.3

- Escopo: consulta segura de geração concluída para reconhecimento idempotente.
- Arquivos relacionados:
  - `engenharia_dados/banco/repositorio_persistencia_chunking.py`
  - `testes/test_repositorio_persistencia_chunking.py`
- Evidências registradas: 252 testes direcionados aprovados, Ruff, compileall e
  `git diff --check` aprovados.
- Comportamentos cobertos: consulta por `generation_id`, `no_autoflush`,
  `session.new`, `session.deleted`, `NO_VALUE`, identity map, estados de geração,
  ausência de DML e preservação da transação externa.
- Limitações: SQLite não comprova `FOR UPDATE`; não há concorrência PostgreSQL;
  a leitura Core precede o bloqueio ORM; comparação integral de chunks e spans
  ainda não foi implementada.
- Situação: aprovada e commitada em `0f54929c6d2313be2b8cfde9b3d4e798501d5652`.

### Commits operacionais recentes

- `5342b8739ff4a34baad56cfa3d779fdd29cf5baa` — configuração de orquestração
  contínua em `AGENTS.md` e neste contexto.
- `0f54929c6d2313be2b8cfde9b3d4e798501d5652` — consulta segura de geração
  concluída para reconhecimento idempotente.
- `5a9a155a3891c05fd57b1683d976845ae3ba202c` — comparação somente leitura da
  raiz, chunks e spans persistidos com o resultado mapeado.
- `caa9b2851e528802ffae8d7249b8ee6b95409303` — integração preparatória da
  consulta, mapeamento e comparação no caminho interno de reconhecimento.

## Próximo incremento recomendado

Após o commit da etapa atual:

1. Consultar novamente as branches remotas no marco de integração.
2. Invocar o `rf05_orchestrator` para definir o contrato de retorno do
   reconhecimento idempotente.
3. Implementar o retorno somente após auditoria, sem reabrir gerações nem
   contornar posse ativa.

## Branches remotas — linha de base

Última consulta registrada pelo orquestrador:

| Branch | SHA | Relevância observada |
|---|---|---|
| `origin/leonardo-ramos` | `92b9540f9ad0d420a23e50316d6117dfc3707011` | Integrações amplas de banco, chunking, contratos, testes e documentação; não integrar automaticamente. |
| `origin/victor-maeda` | `8494bf2b2268f39a534e81ee3ca15212d80f466e` | Migrations base e documentação de schemas/tabelas. |
| `origin/gabriel-branco` | `0e9a50bb7927da23dfa6c8d36ce2f6e8ce3a4191` | Migration e componentes do portal. |

Nenhuma mudança remota relevante foi incorporada ao working tree. Atualizar
esta tabela em cada auditoria de marco.

## Matriz consolidada de rastreabilidade

| Requisito | Escopo Fabricio | Implementação/evidência | Situação | Pendências |
|---|---|---|---|---|
| RF05 | Ingestão, processamento, chunking, identidade, persistência, rastreabilidade, recuperação e integrações atribuídas | Componentes RF05 existentes; etapa atual registrada acima | Em desenvolvimento | Auditoria geral e requisitos oficiais restantes |
| RF08 | Indicadores e contratos/pontos de integração atribuídos | Ainda não auditado neste contexto | Pendente de levantamento | Consultar enunciado e divisão de responsabilidades |
| RF11 | Interfaces, contratos, estruturas e integrações atribuídas | Ainda não auditado neste contexto | Pendente de levantamento | Não implementar lógica interna dos agentes |

Esta matriz distingue requisitos oficiais de recomendações técnicas e deve ser
atualizada após cada incremento aprovado.

## Registro adicional - reconhecimento idempotente concluido

- Commit: `c14225c2d88e228a832b2ca1968c1b9708b86e65`.
- O metodo interno `_reconhecer_idempotente()` retorna o DTO com
  `resultado_idempotente=True` somente apos comparar a geracao concluida,
  chunks, spans e a tentativa historica unica.
- A tentativa historica e conferida contra `geracao_id`, `tentativa_atual`,
  `worker_id` e `fencing_token`; alteracoes pendentes relacionadas em
  `session.new`, `session.dirty` ou `session.deleted` sao rejeitadas.
- Evidencia: 267 testes direcionados aprovados; Ruff, compileall e
  `git diff --check` aprovados.
- Limitacoes: o caminho ainda e interno e a concorrencia/`FOR UPDATE` real
  continuam pendentes de PostgreSQL 16.
## Registro adicional — interface pública de reconhecimento

- Commit: `27fb6b90419014a715f2f4a6fc17fe5c644f2752`.
- O protocolo e a implementação concreta agora expõem
  `reconhecer_idempotente(entrada)` como operação somente leitura, delegando
  para a lógica interna auditada.
- A interface não adquire lease, não reabre geração ou tentativa, não executa
  DML nem controla commit/rollback; o chamador permanece responsável pela
  transação.
- Evidência: 268 testes direcionados aprovados; Ruff e compileall aprovados.
- Próxima frente: investigar e planejar a persistência pública atômica de uma
  nova geração, em incremento separado.
## Registro adicional — persistência pública de chunks

- Commit: `861eda120680f389725db41a1a9f1c6d42474207`.
- O protocolo e a implementação concreta agora expõem
  `persistir_chunks(entrada) -> None` para validar posse e proveniência e
  adicionar chunks/spans à unidade de trabalho da mesma sessão.
- A operação exige geração em processamento, rejeita filhos já persistidos,
  materializa antes de `add_all()` e preserva estado, tentativa e contagens.
  Não executa flush, commit, rollback, conclusão ou DML.
- Evidência: 274 testes direcionados aprovados; Ruff, compileall e
  `git diff --check` aprovados.
- Limitações: idempotência de nova persistência, conclusão atômica e
  concorrência PostgreSQL permanecem pendentes.

## Registro adicional — conclusão transacional de chunks e spans

- Commit: `fbbc850db52eb51d5928300815d57c7cf487e3e0`.
- `LeaseRepository.validar_posse_final()` exige a tentativa registrada pela validação de posse atual na mesma `Session.info`, valida o relógio após a posse inicial e não repete bloqueios ORM.
- A conclusão interna compara a materialização pendente em memória antes de qualquer DML, preserva `quantidade_elementos`, atualiza somente contagens de chunks/spans e conclui geração/tentativa com flush direcionado aos objetos relacionados.
- O commit/rollback permanece sob responsabilidade do chamador; objetos não relacionados permanecem pendentes e rollback externo desfaz a operação.
- Evidência: 282 testes direcionados aprovados; Ruff, compileall e `git diff --cached --check` aprovados. Houve 5 `SADeprecationWarning` do SQLAlchemy para `Session.flush(objects)`, sem falha.
- Limitações: o fluxo público `persistir_e_concluir()` ainda requer integração contratual final; concorrência e `FOR UPDATE` real permanecem pendentes de PostgreSQL 16; `quantidade_elementos` continua sendo preservada da geração, sem inferência pelos chunks.

### Próximo incremento
Auditar o requisito oficial completo de RF05 e o contrato de idempotência após conclusão, consultando novamente as branches remotas antes de qualquer nova alteração compartilhada.
## Registro adicional — integração pública da conclusão RF05

- Commit: `3c7efbf060791e7a1b45a1a1a83788c565f12011`.
- `persistir_e_concluir()` agora executa a sequência pública completa: valida posse uma vez, mapeia o resultado, valida consistência e fidelidade, reutiliza a geração bloqueada, materializa e adiciona chunks/spans e conclui geração/tentativa com flush direcionado, sem commit ou rollback internos.
- O finalizador usa a tentativa registrada pela posse na mesma `Session.info`, valida o lease final sem repetir locks e preserva `quantidade_elementos` da geração.
- Evidência: 283 testes direcionados aprovados; Ruff e compileall aprovados. Permanecem apenas warnings de depreciação do SQLAlchemy para `Session.flush(objetos)`.
- Limitações: SQLite não comprova concorrência PostgreSQL/FOR UPDATE; reconhecimento idempotente permanece separado; indexação/recuperação do RF05 e os requisitos RF08/RF11 ainda precisam de auditoria formal.

### Próximo incremento
Auditar a integração concluída contra o requisito oficial completo de RF05, incluindo indexação/recuperação e as interfaces atribuídas em RF08/RF11, após nova consulta das branches remotas.
## Auditoria consolidada — RF05, RF08 e RF11

- Data: 2026-12-13. Auditoria orientada pelo `rf05_orchestrator`; referências remotas confirmadas sem novos commits:
  - `origin/leonardo-ramos` = `92b9540f9ad0d420a23e50316d6117dfc3707011`;
  - `origin/victor-maeda` = `8494bf2b2268f39a534e81ee3ca15212d80f466e`;
  - `origin/gabriel-branco` = `0e9a50bb7927da23dfa6c8d36ce2f6e8ce3a4191`.
- Fonte oficial consultada: `documentos desafio/1 - projeto_final.pdf`, seções RF05, RF08 e RF11.

### Matriz de rastreabilidade atual

| Requisito | Escopo de Fabricio | Código/evidência | Testes | Situação | Lacunas/dependências |
|---|---|---|---|---|---|
| RF05 ingestão/autorização | Contratos de origem e vigência para uso no RAG | `FonteAcervo`, `DocumentoVersao`, catálogos; ingestão implementada nas branches remotas | testes de catálogo/extração | parcial | política de elegibilidade de fonte ainda não integrada ao contrato de recuperação |
| RF05 extração/chunking | identidade, proveniência e ciclo transacional | módulos `identidade/*`, `modelos_chunking.py`, `repositorio_persistencia_chunking.py` | suíte RF05 com 283 testes na última validação | comprovado para a trilha de chunks | extração é componente separado; integração ponta a ponta ainda não demonstrada |
| RF05 embeddings/indexação | interfaces e integração, sem duplicar implementação de terceiros | pgvector/configuração Docker presentes; nenhum produtor de embeddings ou índice RF05 localizado | `test_pgvector_config.py` cobre configuração | pendente | definir camada canônica, contrato do vetor e metadados |
| RF05 recuperação/citações | contrato de consulta contextual e evidências | `consultar_projetos_seduc()` faz busca textual em elementos/projetos, mas não é contrato RAG vetorial | testes de projetos/integração existentes | parcial | falta interface explícita de recuperação, filtros autorizados e citações por chunk/span |
| RF05 atualização/conflitos | idempotência e rejeição de divergência | reconhecimento idempotente e comparação integral de chunks/spans no repositório | testes de idempotência e persistência | parcial | ainda falta conectar atualização do índice vetorial e política de revisão |
| RF08 indicadores | consumir indicadores calculados e preservar período/filtros/versão | `consolidar_metricas_solicitacoes()` calcula métricas Gold com denominadores e ausências | `test_hop_orquestracao.py` e testes de métricas | parcial | não há contrato comprovado de minuta gerencial a partir do snapshot de indicadores |
| RF08 minuta | interfaces/contratos de geração e revisão | `DicionarioResposta` cobre minuta por solicitação individual; não é minuta do dashboard | testes de esquema/repositório de resposta | pendente | definir DTO de indicadores, metadados da execução e saída de minuta sem causalidade inventada |
| RF11 contratos | interfaces de ferramentas e pontos de integração | não há implementação própria de agente; contratos de dados/serviços existem | testes de componentes, sem agente | fora do escopo de implementação interna; interface pendente | alinhar contratos de ferramenta, estados, erros e revisão com responsável pelo agente |

### Decisões e limites

- O RF05 oficial inclui ingestão autorizada, extração, chunks, embeddings, indexação vetorial, recuperação contextual, metadados/citações, atualização sem duplicação e encaminhamento de conflitos. A trilha atual comprova principalmente identidade, chunking, persistência, conclusão e reconhecimento idempotente.
- `FonteAcervo.autorizado`, `status_vigencia`, `DocumentoVersao.vigente` e `nao_confiavel` são fontes de política documental, mas a interface `listar_chunks_concluidos()` explicitamente não decide elegibilidade de recuperação.
- Não foi localizada uma implementação pronta de embeddings/RAG vetorial nas branches remotas auditadas. Leonardo possui ingestão/sanitização e preparação de PostgreSQL/pgvector; Victor possui migrations/documentação; Gabriel possui portal/migration. Nenhuma dessas referências deve ser incorporada automaticamente.
- RF08 possui cálculo operacional de indicadores, mas falta contrato independente para snapshot, filtros, período, versão dos dados, limitações e minuta gerencial.
- RF11 deve receber apenas interfaces, contratos e pontos de integração atribuídos a Fabricio; prompts, ferramentas e arquitetura interna do agente permanecem com o outro estudante.

### Próximo incremento recomendado
Investigar e especificar, sem alterar produção, o contrato de recuperação RF05: entrada de consulta, filtros de fonte/serviço/vigência, seleção de chunks, metadados de origem, citações, ausência de evidência e encaminhamento para revisão. Depois da auditoria do contrato, consultar novamente o `rf05_orchestrator` antes de qualquer implementação de recuperação ou embeddings.
## Auditoria investigativa — contrato de recuperação RF05

- Data: 2026-12-13. O estado permaneceu em `fabricio-mauro`, HEAD `44c1ecf0ad2579566ba444e86d10505f08393198`, índice vazio; alterações preexistentes continuam fora dos commits.
- Nova consulta remota confirmou os mesmos SHAs de Leonardo (`92b9540f9ad0d420a23e50316d6117dfc3707011`), Victor (`8494bf2b2268f39a534e81ee3ca15212d80f466e`) e Gabriel (`0e9a50bb7927da23dfa6c8d36ce2f6e8ce3a4191`).

### Contratos e fontes comprovadas

- `FonteAcervo` é o catálogo documental e possui `autorizado`, `status_vigencia`, `vigencia_inicio`, `vigencia_fim`, `servicos_relacionados` e `codigo_documento`.
- `DocumentoVersao` referencia a fonte, possui `sha256`, `vigente`, `nao_confiavel`, caminho do silo e elementos extraídos.
- `DocumentoChunk` é a fonte canônica do texto indexável e da proveniência técnica: `chunk_id`, fingerprint, `conteudo_indexavel`, hash, `config_hash`, ordem, tipo, seção e metadados; relaciona-se à geração e à versão documental.
- `DocumentoChunkSpan` preserva elemento, âncora, ordem, localização, offsets, hashes de origem e indicadores de mapeamento. É a base para citações precisas, mas não substitui a política de autorização da fonte.
- `RepositorioPersistenciaChunking.listar_chunks_concluidos()` declara explicitamente que conclusão técnica não equivale a vigência, autorização ou elegibilidade de recuperação. Portanto, a camada de recuperação precisa aplicar esses filtros antes da seleção final.
- Não há modelo ou contrato atual para vetor/embedding, consulta semântica, citação agregada ou conflito entre fontes. `deploy/postgres/02-pgvector.sql` apenas habilita a extensão; isso não comprova indexação.

### Interface conceitual mínima (ainda não implementada)

Entrada: texto de consulta, código de serviço opcional, conjunto de fontes/versões opcional, limite positivo e parâmetros de ordenação/relevância. A entrada deve ser imutável e não conter SQL ou Session.

Saída: coleção ordenada de evidências, cada uma com `chunk_id`, fingerprint, `geracao_id`/`generation_id`, `versao_documento_id`, código/título da fonte, seção, spans/citações disponíveis e metadados de autorização/vigência. O resultado também deve carregar estado explícito (`evidencia`, `vazio`, `conflito` ou `revisao_necessaria`) e razões estruturadas; a camada de geração deve consumir essa saída, nunca repetir a busca.

Elegibilidade obrigatória: fonte autorizada e vigente, versão documental vigente e confiável conforme política acordada, geração `concluida`, chunks tecnicamente concluídos e contrato de serviço compatível. A ordem exata entre `vigente` e `nao_confiavel` ainda exige decisão de produto; não deve ser inferida silenciosamente.

Citação mínima: código da fonte, título, versão/SHA documental, `chunk_id`, seção e spans com elemento/âncora/localização/offsets quando disponíveis. Ausência de spans não autoriza inventar página ou offset.

Ausência e conflito: resultado vazio deve ser explícito e impedir resposta factual automática; conflito entre fontes ou versões deve retornar `revisao_necessaria` com evidências concorrentes e não escolher uma fonte silenciosamente.

Atualização: a geração e o chunk permanecem históricos e imutáveis após conclusão; uma nova versão/configuração cria geração distinta. A futura camada vetorial deve referenciar `DocumentoChunk` e versão, com chave natural que impeça duplicação do mesmo conteúdo/proveniência, sem substituir o registro canônico.

### Matriz de decisão

| Dimensão | Evidência atual | Situação |
|---|---|---|
| Consulta textual e limite | Nenhum DTO RF05 | pendente |
| Filtros por serviço/fonte | Campos de catálogo existem; nenhum contrato de recuperação | parcial |
| Autorização/vigência | Campos em `FonteAcervo`/`DocumentoVersao`; lista de chunks não aplica política | parcial |
| Geração concluída | Estado e relação com chunks existem | comprovável |
| Seleção vetorial | Apenas extensão pgvector, sem índice/modelo | pendente |
| Proveniência | `DocumentoChunk` + `DocumentoChunkSpan` | comprovado |
| Citações | Spans disponíveis, DTO inexistente | parcial |
| Ausência/conflito | Exceções de persistência não são contrato de recuperação | pendente |
| Ordenação determinística | Ordem do chunk existe; relevância não definida | parcial |
| Atualização sem duplicação | idempotência da geração, sem camada vetorial | parcial |
| Integração RF11 | Nenhuma interface de ferramenta de recuperação | pendente |

### Testes a exigir no próximo incremento funcional

- rejeição/filtro de fontes não autorizadas e versões não vigentes;
- somente gerações concluídas e chunks elegíveis;
- preservação de `chunk_id`, fingerprint, versão, origem e spans na evidência;
- citações determinísticas e ausência explícita;
- conflito entre fontes/versões sem escolha silenciosa;
- filtros de serviço e ordenação com desempate estável;
- reprocessamento sem duplicação;
- contrato independente do agente e comportamento sem pgvector.
SQLite pode validar DTOs e filtragem sequencial; PostgreSQL 16/pgvector será necessário para similaridade, índice, concorrência e planos reais.

### Próximo incremento
Definir e testar somente os DTOs/Protocolos de entrada, evidência, citação e resultado da recuperação, sem implementar embeddings, SQL, índice vetorial ou agente. A decisão de política para `nao_confiavel` e o contrato de conflito deve ser registrada antes da implementação.
## Registro adicional — contratos puros de recuperação RF05

- Commit: `3569826b5e57e39329defe8c19b2ada476113901`.
- Criados `engenharia_dados/recuperacao/contratos_recuperacao.py` e exports do pacote, com `EntradaRecuperacao`, `EvidenciaRecuperada`, `CitacaoRecuperada`, `ResultadoRecuperacao`, estados explícitos e `Recuperador` protocol.
- Os DTOs são congelados, independentes de banco/pgvector/agente, validam limites, IDs, hashes, filtros, proveniência, estados de ausência/conflito e fazem cópia/normalização determinística de JSON.
- Ausência, não confiabilidade e conflito exigem revisão e motivo; estados não utilizáveis não expõem evidências aceitas; citações agregadas devem corresponder às evidências.
- Evidência aceita exige autorização, vigência e confiabilidade declaradas pela futura camada de recuperação. O DTO não autentica a fonte.
- Evidência: 15 testes dedicados aprovados; Ruff, compileall e `git diff --cached --check` aprovados.
- Limitações: nenhuma consulta ou implementação de embeddings/índice foi criada; a política de elegibilidade ainda precisa ser aplicada por adaptador consultando as entidades documentais.

### Próximo incremento
Auditoria independente dos contratos de recuperação e, se aprovado, definição da camada pura de elegibilidade/proveniência antes de qualquer integração SQL ou pgvector.
## Registro adicional — política pura de elegibilidade RF05

- Commit: `81f7340253e74d462e7440b1db0674b7c9e74a88`.
- Criado `SnapshotElegibilidade` sem ORM e `avaliar_elegibilidade()`, separando autorização, vigência, `nao_confiavel`, estado concluído, indexabilidade e proveniência.
- A política rejeita ausência de informação, compara vínculos de geração/chunk/versão/generation_id e retorna motivos estáveis; `DecisaoElegibilidade` impede combinações impossíveis.
- Evidência: 34 testes de contratos/política aprovados; Ruff, compileall e `git diff --cached --check` aprovados.
- Limitação: a política avalia apenas snapshots fornecidos por uma camada externa; não autentica conteúdo nem carrega dados do banco.

### Próximo incremento
Auditar os contratos e planejar o adaptador puro que converterá snapshots documentais em `EvidenciaRecuperada`, mantendo SQL/pgvector e seleção de candidatos fora deste incremento.
## Registro adicional — adaptador puro de evidências RF05

- Commit: `f3f6b1f7035f8b0ffd0cd825aadb28e58c3ccf7d`.
- Criado `SnapshotEvidenciaRecuperacao` e `adaptar_snapshot_evidencia()`, reutilizando a política de elegibilidade e produzindo `EvidenciaRecuperada` apenas para candidatos elegíveis.
- O adaptador preserva conteúdo, IDs, hashes, fingerprint, geração, ordem, citações, Unicode, `None` e metadados copiados; rejeita citações de outra versão ou chunk com motivo de proveniência inconsistente.
- Evidência: 45 testes dedicados/combinados aprovados; Ruff, compileall e `git diff --cached --check` aprovados.
- Limitação: ainda não há seleção de candidatos, consulta, embeddings, índice vetorial ou montagem de `ResultadoRecuperacao`.

### Próximo incremento
Auditar os contratos de recuperação, elegibilidade e adaptação; depois definir a camada de seleção/resultado somente em memória, antes de qualquer integração SQL ou pgvector.
## Registro adicional — seleção pura de evidências RF05

- Commit: `5d597d0c9591db1e916353c9ba4a34d242cf241a`.
- Criada `selecionar_evidencias()` em `engenharia_dados/recuperacao/selecao.py`, com exportação no pacote e testes independentes em `testes/test_selecao_recuperacao.py`.
- O seletor aplica filtros de fontes/versões, exige explicitamente as políticas de vigência/confiabilidade do contrato, rejeita filtro por serviço ainda sem campo semântico comprovado, preserva ordem e limite, deduplica por equivalência documental e retorna conflito/ausência com revisão quando necessário.
- A equivalência de metadados usa `canonical_json_bytes`; relevância não é tratada como divergência documental. A função é pura, determinística e não acessa SQL, ORM, Session, pgvector ou agente.
- Evidência: 55 testes direcionados aprovados; Ruff, compileall e `git diff --check` aprovados.
- Limitação: seleção ainda opera sobre candidatos já adaptados; consulta textual, embeddings, similaridade, pgvector e integração com agente permanecem pendentes. Filtro por serviço aguarda campo semântico comprovado.

### Próximo incremento
Auditar o estado atual e consultar o `rf05_orchestrator` para planejar a próxima camada de recuperação em memória ou a frente RF08/RF11, mantendo SQL/pgvector e implementação interna de agentes fora do escopo sem contratos comprovados.

## Registro adicional — filtro semântico por serviço RF05

- Commit: `5a17a69f8951c7672cd9fdc0654efd5e1d5ae77f`.
- `SnapshotEvidenciaRecuperacao` e `EvidenciaRecuperada` agora carregam `servicos_relacionados` como tupla validada, sem duplicidades; o adaptador transporta o campo sem inferência.
- `selecionar_evidencias()` aceita `EntradaRecuperacao.servico` e filtra exclusivamente pela declaração documental de serviços, combinando-a com fonte e versão. Candidatos sem o serviço são excluídos e ausência exige revisão.
- Evidência: 61 testes direcionados aprovados; Ruff, compileall e diff-check aprovados.
- Limitação: não há consulta, embeddings, pgvector ou integração com agente; o filtro depende de snapshots que forneçam serviços documentais explícitos.

### Próximo incremento
Solicitar auditoria do orquestrador e planejar a próxima frente segura de RF05/RF08/RF11, sem iniciar implementação de agente ou banco sem contrato compartilhado comprovado.

## Registro adicional — contratos puros RF08

- Commit: `e0dc9ff7a26616c40edafd5092dd756e4721149c`.
- Criado o pacote `engenharia_dados/relatorios` com `PeriodoIndicadores`, `FiltrosIndicadores`, `SnapshotIndicadores`, `EstadoIndicadores` e `MinutaGerencial`.
- O snapshot preserva período, filtros, versão dos dados, indicadores e denominadores; valida JSON canônico, cópia profunda imutável, Unicode, tipos, ausência explícita e denominador zero sem inventar valores.
- Snapshot completo sem indicadores é rejeitado; snapshot ausente exige revisão e motivo. A minuta referencia exatamente um snapshot, exige texto/limitações válidos e revisão quando não há dados; não contém campos para criar indicadores ou causalidade.
- Evidência: 8 testes dedicados aprovados; Ruff, compileall e diff-check aprovados.
- Limitação: análise semântica de alegações causais no texto livre da minuta continua dependente de revisão/camada posterior; nenhum pipeline, SQL, LLM ou agente foi integrado.

### Próximo incremento
Solicitar auditoria do orquestrador e planejar o próximo contrato ou integração atribuída ao estudante, mantendo RF08 calculado separado dos pipelines e RF11 sem implementação interna de agentes.

## Registro adicional — adaptador puro de métricas Gold RF08

- Commit: `00d08467c6a6f1fe1e4db8a4f64346f404d1960d`.
- Criado `adaptar_metricas_gold()` em `engenharia_dados/relatorios/adaptador_metricas.py`, exportado pelo pacote.
- O adaptador aceita somente campos reais de `FatoSolicitacaoMetrica`, rejeita desconhecidos/ausentes, preserva agregados e denominadores (inclusive zero), converte `data_ref` para ISO e ordena registros por chave documental determinística.
- Sequência vazia produz `SnapshotIndicadores.AUSENTE` com revisão e motivo; nenhum indicador ou causalidade é inventado. A entrada não é mutada e não há Session, ORM, SQL ou pipeline.
- Evidência: 14 testes combinados aprovados; Ruff, compileall e diff-check aprovados.
- Ressalvas: a origem deve fornecer registros Gold já tipados; o adaptador não valida tipos escalares além de `data_ref`, aceita subclasses de `date` e não verifica se a data está dentro do período. Essas pré-condições devem ser formalizadas antes de aceitar entradas externas.

### Próximo incremento
Auditar RF08 pós-commit e planejar o contrato de ordenação/apresentação ou iniciar auditoria formal de RF11, conforme dependências oficiais, sem implementar agente interno.

## Auditoria investigativa — RF11 e integrações remotas

- Data: 2026-12-13. `git fetch origin` confirmou os SHAs: Leonardo `92b9540f9ad0d420a23e50316d6117dfc3707011`, Victor `8494bf2b2268f39a534e81ee3ca15212d80f466e`, Gabriel `0e9a50bb7927da23dfa6c8d36ce2f6e8ce3a4191`.
- O requisito oficial RF11 exige coordenação por ferramentas/fluxos, seleção de ferramentas permitidas, interpretação de resultados, acompanhamento de estado e encaminhamento para revisão humana; contratos de entrada/saída devem ser independentes e cálculos/permissões/transições/liberação pertencem à aplicação.
- Não há agente, protocolo de ferramenta ou workflow interno pronto na branch atual ou nas referências remotas. Leonardo e Gabriel não apresentam implementação de agente; Victor possui somente infraestrutura SQL remota em `public.execucoes_agente` e `public.relatorios_gerenciais`, sem modelos/serviços integrados à branch atual.
- `public.execucoes_agente` registra chave de idempotência, tarefa, estado, tentativas/chamadas, limites, checkpoint, erro e tempos; não será duplicado nem incorporado sem alinhamento de schema/responsabilidades.
- Interfaces atribuíveis a Fabricio devem limitar-se a contratos puros de ferramenta, resultado, estado, erro e revisão humana, compatíveis com RF05/RF08. Prompts, seleção interna, planejamento, chamadas de modelo e arquitetura do agente permanecem com o outro estudante.

### Próximo incremento
Definir, após auditoria do orquestrador, um contrato puro mínimo de ferramenta/execução RF11 ou registrar a dependência externa de `execucoes_agente`; não alterar migrations, modelos remotos ou agente.

## Registro adicional — contratos puros de coordenação RF11

- Commit: `f7838ab7fc3c1b5b1baf2cd0d69003410d5a67bf`.
- Criado o pacote `engenharia_dados/agentes` com contratos puros para especificação de ferramentas, entrada correlacionada, limites de execução, resultado, erro estruturado, estados, checkpoint e `CoordenadorAgente` como `Protocol`.
- Os DTOs validam JSON canônico e preservam cópia profundamente imutável; não importam Session, SQLAlchemy, LLM, pgvector ou ferramentas concretas.
- Evidência: 9 testes dedicados aprovados; Ruff, compileall e `git diff --check` aprovados.
- Ressalvas: a aplicação/coordenador deve autorizar operações segundo `EspecificacaoFerramenta` e controlar transições; compatibilidade concreta com evidências/citações RF05 ainda requer integração posterior. A infraestrutura remota `public.execucoes_agente` não foi incorporada.

### Próximo incremento
Auditar a compatibilidade dos contratos RF11 com os contratos de evidência/citação RF05 e, se aprovado pelo orquestrador, adicionar apenas adaptações de tipo ou testes de integração em memória, sem implementar o agente interno ou persistência.

## Registro adicional — ponte RF11/RF05 para resultados de recuperação

- Commit: `c2ad203eae5d64a6e8eff5a24c7b99e40be24e1e`.
- Criada `adaptar_resultado_ferramenta_recuperacao()`, ponte pura que aceita apenas `EvidenciaRecuperada` e `CitacaoRecuperada`, preserva ordem/proveniência/metadados, valida o vínculo de citações e mapeia sucesso, ausência, falha e revisão humana para os estados de recuperação existentes.
- Falhas são convertidas em `NAO_CONFIAVEL` e revisões humanas em `CONFLITO`, ambas exigindo revisão; essa é uma adaptação conservadora porque RF05 ainda não possui estado específico de revisão humana.
- Colisões entre metadados e chaves reservadas de erro são rejeitadas; nenhum dado é sobrescrito silenciosamente.
- Evidência: 18 testes dedicados/combinados aprovados; Ruff, compileall e `git diff --check` aprovados.
- Limitações: a ponte não consulta banco, não acessa agente concreto e não integra `public.execucoes_agente`; autorização de operações e transições de estado permanecem na aplicação/coordenador.

### Próximo incremento
Auditar os contratos RF11/RF05 após a ponte e planejar o próximo contrato de integração em memória ou a frente RF08, sem implementar agente interno, SQL, pgvector ou migrations.

## Registro adicional — cobertura endurecida dos contratos RF11

- Commit: `c21f02d6a3e96005a60d2be73bb815d3ffb8f3da`.
- Ampliados os testes de `test_contratos_coordenacao.py` para imutabilidade profunda dos JSONs de especificação, erro, resultado e checkpoint, além de limites booleanos, textuais, fracionários e fora do intervalo.
- Evidência: 23 testes combinados de RF11/RF05 aprovados; Ruff, compileall e `git diff --check` aprovados.
- Nenhum arquivo de produção foi alterado; agente interno, SQL, ORM, migration e `public.execucoes_agente` permanecem fora do escopo.

### Próximo incremento
Iniciar a frente RF08 de contrato puro de ordenação/apresentação da minuta, após auditoria do orquestrador, recebendo `SnapshotIndicadores` e `MinutaGerencial` sem LLM, SQL ou agente.

## Registro adicional — apresentação determinística da minuta RF08

- Commit: `65314057e76fde937525e6c8f72afdee7c405cb9`.
- Criada `ApresentacaoMinuta` e `apresentar_minuta_gerencial()`, projeção pura que preserva período, filtros, versão dos dados, texto, denominadores e limitações, ordenando somente chaves de indicadores/denominadores.
- Estados de ausência e revisão permanecem explícitos; nenhum indicador, valor, causalidade ou limitação é inventado. JSON aninhado é copiado e imutável.
- Evidência: 19 testes RF08 combinados aprovados; Ruff, compileall e `git diff --check` aprovados.
- Limitações: a camada não valida causalidade textual, tipos Gold ou período de origem; não usa LLM, agente, SQL, ORM ou pgvector.

### Próximo incremento
Auditar a frente RF08 completa e consultar novamente as branches remotas no marco de integração; depois definir, se necessário, contratos de revisão/apresentação adicionais sem implementar pipeline, LLM ou banco.

## Auditoria remota periódica — 2026-12-13

- `git fetch origin` realizado sem alterar o working tree.
- SHAs permaneceram inalterados: `origin/leonardo-ramos` = `92b9540f9ad0d420a23e50316d6117dfc3707011`; `origin/victor-maeda` = `8494bf2b2268f39a534e81ee3ca15212d80f466e`; `origin/gabriel-branco` = `0e9a50bb7927da23dfa6c8d36ce2f6e8ce3a4191`.
- Nenhum commit remoto novo ou dependência compartilhada nova foi identificado neste marco; migrations, agente interno, SQL e pgvector continuam fora dos incrementos atuais.

## Registro adicional — composição em memória RF05/RF08/RF11

- Commit: `fa3439463947059ebbd4b39d9260a5990694a76a`.
- Adicionado teste de composição usando interfaces reais: resultado de ferramenta com evidência/citação RF05, ponte para recuperação, adaptação de métricas Gold, minuta gerencial e apresentação RF08.
- O teste também comprova ausência explícita, conflito/revisão sem evidência factual e preservação de proveniência, versão documental, citações, período, filtros, versão de dados e limitações.
- Evidência: 16 testes combinados aprovados; Ruff, compileall e `git diff --check` aprovados.
- Nenhum contrato de produção foi alterado; não há Session, SQL, ORM, LLM, pgvector ou agente concreto.

### Próximo incremento
Executar auditoria consolidada de rastreabilidade dos requisitos atribuídos (RF05, RF08 e RF11), confrontando requisito oficial, implementação, testes, commits, dependências remotas e limitações antes de decidir se há novo incremento seguro.

## Auditoria consolidada de rastreabilidade — RF05/RF08/RF11

- Data: 2026-12-13; HEAD de trabalho após composição: `88213efdd0d1cc4e737101f3ae79f53a6a4b5aa0`.
- Branches remotas permanecem sem mudanças: Leonardo `92b9540f9ad0d420a23e50316d6117dfc3707011`, Victor `8494bf2b2268f39a534e81ee3ca15212d80f466e`, Gabriel `0e9a50bb7927da23dfa6c8d36ce2f6e8ce3a4191`.

### Matriz atualizada

| Requisito | Escopo Fabricio | Evidência | Situação | Dependências/limitações |
|---|---|---|---|---|
| RF05 chunking/persistência | identidade, proveniência, materialização, posse, consistência, fidelidade, transação e idempotência | série 5B.1–5B.4 e testes direcionados | parcial | indexação/embeddings, recuperação física e PostgreSQL real ainda pendentes |
| RF05 recuperação | contratos, elegibilidade, adaptação, seleção, citações e ponte RF11 | série `3569826`–`fa34394` | contratos concluídos; física pendente | consulta, pgvector e integração externa não acordadas |
| RF08 indicadores/minuta | DTOs, adaptação Gold e apresentação determinística | `e0dc9ff`, `00d0846`, `6531405` | contratos/projeção concluídos | dashboard, revisão semântica e persistência externas |
| RF11 coordenação | interfaces de ferramenta, resultado, erro, estados, limites e checkpoint | `f7838ab`, `c21f02d`, `c2ad203` | interfaces concluídas | agente interno e persistência `execucoes_agente` pertencem a outro componente |

### Bloqueio técnico atual

Não iniciar novo código de banco, LLM, pgvector ou agente interno sem alinhamento com os responsáveis pelas branches remotas e definição dos contratos compartilhados. A migration Victor `public.execucoes_agente` e `relatorios_gerenciais` permanece dependência externa, não contrato local integrado.

### Critérios para retomada

- acordo sobre camada canônica de embeddings/índice e schema físico;
- contrato de consulta e concorrência PostgreSQL validado;
- definição do responsável pela persistência de execuções e integração RF11;
- integração do dashboard/revisão RF08 com os DTOs aprovados.

Até essas decisões, os requisitos atribuídos possuem contratos puros e evidências testadas, mas não devem ser declarados integralmente concluídos.

## Atualização documental compartilhada — 2026-12-13

- O enunciado oficial `documentos desafio/1 - projeto_final.pdf` foi consultado; RF05 trata RAG completo (extração, chunks, embeddings, recuperação e respostas fundamentadas), RF08 trata minuta baseada em indicadores calculados e RF11 trata coordenação por agente e ferramentas.
- A atribuição acadêmica original do Estudante 3 permanece RF05, RF08 e RF11. A redistribuição prática comunicada pela equipe atribui a Gabriel a implementação/implantação do agente central; Fabricio mantém contratos e integrações; Victor mantém banco/embeddings; Leonardo mantém ingestão/extração. Isso é divisão operacional comunicada, não alteração do PDF.
- `git fetch origin` confirmou: Leonardo `92b9540f9ad0d420a23e50316d6117dfc3707011`, Victor `8494bf2b2268f39a534e81ee3ca15212d80f466e`, Gabriel `0e9a50bb7927da23dfa6c8d36ce2f6e8ce3a4191`, `origin/dev` = `8494bf2b2268f39a534e81ee3ca15212d80f466e`.
- Foram criados os guias compartilhados `docs/arquitetura/guia-integracao-rf05.md`, `guia-integracao-rf08.md`, `guia-integracao-rf11.md` e `decisoes-rf05-rf08-rf11.md`.
- A documentação separa fatos verificados, decisões comunicadas e pendências. Registra `public.acervo_trechos`, `public.acervo_embeddings` e `public.modelos_embedding` nas migrations remotas de Victor, sem incorporá-las.
- O próximo passo depende de alinhamento sobre a referência física entre DocumentoChunk e acervo_trechos, embeddings/modelos/dimensões, consulta PostgreSQL, dashboard e agente central. Não iniciar novas implementações funcionais antes dessas decisões.

## Commit da documentação compartilhada

- Commit: `fb929faa34d708db159df3144eebeb3d9a54b7d4` (`docs: consolida arquitetura e integracao do projeto`).
- Arquivos: quatro guias em `docs/arquitetura/` e esta atualização de contexto.
- Auditoria do `rf05_orchestrator`: aprovada para staging; nenhum erro factual impeditivo.
- As alterações preexistentes permanecem fora do commit. O próximo passo depende de alinhamento externo sobre embeddings, schema, dashboard, PostgreSQL e agente central.

## Incremento funcional RF08 — serviço de geração de minuta

- Commit: `27a838547e59d9ac84a89960433a6bbc7b57ca8c` (`feat(rf08): gera minuta com provedor abstrato`).
- Criados `engenharia_dados/relatorios/servico_minuta.py` e `testes/test_servico_minuta.py`; `engenharia_dados/relatorios/__init__.py` exporta `ProvedorTexto` e `gerar_minuta_gerencial()`.
- O serviço recebe um `SnapshotIndicadores`, constrói instrução JSON canônica com período, filtros, versão, estado, motivo, batch, indicadores, denominadores e limitações, chama um provedor abstrato uma vez e rejeita respostas não textuais ou vazias.
- A minuta preserva a mesma instância do snapshot e marca revisão para ausência; não calcula indicadores, não acessa SQL/Session/ORM/SDK e não valida semanticamente causalidade em texto livre.
- Evidência: 28 testes RF08 direcionados aprovados; Ruff, compileall e `git diff --check` aprovados; auditoria do `rf05_orchestrator` aprovada após correção de `motivo` e `batch_id`.
- Limitação: a proibição de números/tendências/causalidade inventados é instrução ao provedor, não validação semântica automática; revisão humana/dashboard e provedor concreto permanecem pendentes.
- Alterações preexistentes no README, identidade, dependências, testes antigos, `conftest.py` e arquivo removido permaneceram fora do commit.

### Próximo incremento

Consultar novamente o `rf05_orchestrator` e as branches remotas antes de escolher nova implementação. RF05 físico (embeddings/consulta PostgreSQL), dashboard/revisão RF08 e agente central RF11 continuam dependências externas ou fora do escopo de Fabricio até alinhamento dos contratos compartilhados.

## Auditoria remota e bloqueio de integração — 2026-12-13

- `git fetch origin` confirmou novamente `origin/leonardo-ramos` = `92b9540f9ad0d420a23e50316d6117dfc3707011`, `origin/victor-maeda` = `8494bf2b2268f39a534e81ee3ca15212d80f466e` e `origin/gabriel-branco` = `0e9a50bb7927da23dfa6c8d36ce2f6e8ce3a4191`; não há commits novos desde a auditoria anterior.
- O incremento funcional mais recente é RF08 serviço de minuta, commit `27a838547e59d9ac84a89960433a6bbc7b57ca8c`, com contexto em `1e355d16f4193b891bae94698d812d57b34b987a`.
- Inventário: RF05 possui contratos de identidade, chunking, recuperação e ponte de evidências, mas a camada física de embeddings/consulta depende de Victor e de alinhamento `DocumentoChunk`/`public.acervo_trechos`; RF08 possui indicadores, adaptação Gold, apresentação e serviço abstrato, enquanto dashboard/provedor concreto/revisão semântica são externos; RF11 possui contratos e ponte de recuperação, enquanto agente central e persistência de execução pertencem a outro componente.
- Bloqueio técnico: não iniciar SQL, pgvector, migrations, dashboard ou agente central sem decisões compartilhadas sobre referência física de chunks, modelo/dimensão de embeddings, contrato de consulta, persistência de execuções e integração do agente.
- Critérios de desbloqueio: contrato físico de chunks, modelo e dimensão de embeddings, consulta vetorial/textual, responsável por `execucoes_agente`, contrato do agente com RF05/RF08, dashboard/revisão e testes PostgreSQL/pgvector.
- As alterações preexistentes do working tree permanecem fora de commits.

## Incremento funcional RF08 — validação estruturada da minuta

- Commit: `b6c4e52cdcd2117f03db6d0a409cbe8798983997` (`feat(rf08): valida resposta estruturada da minuta`).
- Adicionados `RespostaMinutaEstruturada` e `ProvedorMinutaEstruturada` em `engenharia_dados/relatorios/contratos_indicadores.py`, sem alterar `MinutaGerencial` nem quebrar `ProvedorTexto`.
- `gerar_minuta_gerencial_estruturada()` exige resposta estruturada, texto não vazio e referências completas dos indicadores; compara valores com `canonical-json-v1`, rejeitando chaves extras/ausentes, divergências e distinções de tipo como `True` versus `1`.
- Snapshots ausentes não aceitam indicadores referenciados e continuam exigindo revisão; o snapshot original, limitações e revisão são preservados.
- Evidência: 39 testes RF08 relacionados aprovados; Ruff, compileall e `git diff --check` aprovados; auditoria do `rf05_orchestrator` aprovada.
- Limitação: números adicionais escritos no texto livre não são extraídos nem validados; somente referências estruturadas são verificadas. Revisão semântica humana continua necessária.
- Alterações preexistentes permaneceram fora do commit.

### Próximo incremento

Consultar o `rf05_orchestrator` para selecionar o próximo componente funcional independente, priorizando a apresentação/revisão de minutas ou uma frente RF05 de processamento que não dependa de schema externo, sem implementar dashboard, agente central, migrations ou banco externo.

## Incremento funcional RF05 — resposta fundamentada

- Commit: `0b37ba3c856d919b4e504d797286f8a8f255a9a7` (`feat(rf05): cria resposta fundamentada`).
- Criados `RespostaFundamentada` e `construir_resposta_fundamentada()` em `engenharia_dados/recuperacao/resposta_fundamentada.py`, exportados pelo pacote de recuperação.
- O contrato aceita texto somente com `ResultadoRecuperacao` válido; estados `AUSENCIA`, `CONFLITO` e `NAO_CONFIAVEL` exigem revisão, enquanto resposta factual depende do estado `EVIDENCIA`, preservando evidências, citações, proveniência e limitações.
- Nenhum valor é calculado ou extraído do texto; não há Session, SQL, ORM, pgvector, LLM ou agente.
- Evidência: 46 testes de recuperação relacionados aprovados; Ruff, compileall e `git diff --check` aprovados; auditoria do `rf05_orchestrator` aprovada.
- Limitação herdada: alguns metadados JSON internos de `ResultadoRecuperacao` podem continuar mutáveis por referência; a resposta fundamentada não agrava nem corrige essa questão.
- Alterações preexistentes permaneceram fora do commit.

### Próximo incremento

Consultar o `rf05_orchestrator` para a próxima melhoria funcional independente, possivelmente endurecimento de imutabilidade dos contratos de recuperação ou adaptação de revisão/apresentação, sem implementar agente, dashboard, migrations ou banco externo.

## Incremento funcional RF05 — imutabilidade profunda da recuperação

- Commit: `2f8a5e2ea4831d560a1bf7542cba798980049bb7` (`fix(rf05): congela metadados da recuperacao`).
- `CitacaoRecuperada.localizacao`, `EvidenciaRecuperada.metadados` e `ResultadoRecuperacao.detalhes` agora usam cópias profundas com dicionários/listas imutáveis, preservando serialização, igualdade, tuplas como arrays e distinções de tipos JSON.
- Adaptadores de evidência, ponte de ferramenta, seleção e resposta fundamentada permaneceram compatíveis; não houve alteração de identidade, elegibilidade ou estados.
- Evidência: 60 testes de recuperação relacionados aprovados; Ruff, compileall e `git diff --check` aprovados; auditoria do `rf05_orchestrator` aprovada.
- Alterações preexistentes permaneceram fora do commit.

### Próximo incremento

Consultar o `rf05_orchestrator` para o próximo componente funcional independente de RF05/RF08/RF11.

## Incremento funcional — composição contratual RF05/RF08/RF11

- Commit: `43dcaea990581bc883a469035d3c08e87393f4a9` (`test: cobre integracao dos contratos rf05 rf08 rf11`).
- Adicionado teste de composição em memória usando somente APIs públicas: ferramenta → recuperação → resposta fundamentada e snapshot Gold → minuta estruturada → apresentação.
- O teste verifica preservação de `chunk_id`, versão documental, citações, período, versão de dados, indicadores, limitações, ausência e revisão; não usa Session, SQL, ORM, LLM, pgvector ou agente concreto.
- Evidência: 24 testes de composição relacionados aprovados; Ruff, compileall e `git diff --check` aprovados; auditoria do `rf05_orchestrator` aprovada.
- Nenhuma produção foi alterada; alterações preexistentes permaneceram fora do commit.

### Estado da trilha

Os contratos e integrações em memória sob responsabilidade de Fabricio possuem cobertura funcional. Implementações físicas de consulta/embeddings, dashboard/revisão semântica e agente central continuam dependentes de componentes externos e não foram simuladas como concluídas.

## Auditoria física e primeiro incremento funcional de embeddings — 2026-12-13

- Estado: branch `fabricio-mauro`, HEAD após o incremento `46cdf0341f8e6b15ec9fe1c910fd9b2eff7b0b4e`; índice limpo após o commit. Alterações preexistentes do working tree permanecem fora do histórico novo.
- Referências remotas auditadas após `git fetch origin`: Victor e `origin/dev` em `8494bf2b2268f39a534e81ee3ca15212d80f466e`, Leonardo em `92b9540f9ad0d420a23e50316d6117dfc3707011` e Gabriel em `0e9a50bb7927da23dfa6c8d36ce2f6e8ce3a4191`, sem mudanças relevantes desde a auditoria anterior.
- A migration remota de Victor cria `public.acervo_trechos`, `public.modelos_embedding` e `public.acervo_embeddings`, além da função de busca vetorial. `acervo_trechos` exige `elemento_id`, ordem, segmentação, referência de origem e SHA-256; não há chave formal para projetar automaticamente um `DocumentoChunk`, que pode abranger vários spans/elementos. Por isso não foi criada migration especulativa.
- Incremento aprovado e commitado: `46cdf0341f8e6b15ec9fe1c910fd9b2eff7b0b4e` (`feat(rf05): adiciona contrato de embeddings`). Arquivos: `engenharia_dados/recuperacao/contratos_embeddings.py`, `engenharia_dados/recuperacao/adaptador_embeddings.py`, export em `engenharia_dados/recuperacao/__init__.py` e `testes/test_contratos_embeddings.py`.
- Os DTOs exigem modelo e dimensão explícitos, preservam a ordem por tuplas, rejeitam quantidade/dimensão/modelo incompatíveis, valores não numéricos, `NaN` e infinitos. O adaptador valida vetores já produzidos sem SDK, SQL, Session, ORM, pgvector ou persistência.
- Evidências: 11 testes do incremento e 71 testes de recuperação relacionados aprovados; Ruff, `compileall` e `git diff --check` aprovados. Não houve acesso a banco externo nem migration.
- Limitação: ainda falta decidir a referência `DocumentoChunk` → `acervo_trechos`, o modelo/dimensão oficial e a integração física com `acervo_embeddings`. O próximo incremento deve definir a projeção mínima ou implementar a camada de consulta somente depois de confirmar esses campos e o ambiente PostgreSQL/pgvector.

## Incremento funcional — fronteira de consulta vetorial — 2026-12-13

- Commit: `0bc3415f1658acde6eba7102a9b3630b621ccf38` (`feat(rf05): adiciona contrato de consulta vetorial`).
- A assinatura da função remota `public.buscar_acervo_vetorial` foi confirmada na migration de Victor: recebe modelo, vetor e limite; retorna `trecho_id`, `conteudo`, `identificador`, `titulo`, `url_origem` e `distancia`.
- Criados `SolicitacaoConsultaVetorial`, `TrechoVetorial` e `AdaptadorConsultaVetorial`. O adaptador valida linhas já materializadas, preserva a ordem e aceita resposta vazia, sem SQL, Session, ORM, SDK ou pgvector.
- Nenhum `generation_id`, `chunk_id` ou versão documental é inventado: o retorno físico não fornece esses campos. A conversão em `EvidenciaRecuperada` permanece pendente de vínculo formal de proveniência.
- Evidência: 18 testes combinados de consulta vetorial e embeddings aprovados, além de Ruff, `compileall` e `git diff --check`. Não houve migration nem acesso a banco externo.
- Próximo passo condicionado: definir e implementar a integração real com PostgreSQL/pgvector somente após confirmar modelo/dimensão, filtros da função e a relação formal entre `DocumentoChunk` e `public.acervo_trechos`.

## Incremento funcional RF08 — provedor estruturado OpenAI — 2026-12-13

- Commit: `3b7b43fe38f13c884500dbc7ee807a5c8d628ebb` (`feat(rf08): adiciona provedor estruturado OpenAI`).
- Criado `ProvedorOpenAIMinuta`, com cliente injetável e modelo explícito. A chamada usa `chat.completions`, temperatura zero e `response_format={"type": "json_object"}`; não cria configuração paralela nem exige API em testes.
- A resposta é convertida estritamente para `RespostaMinutaEstruturada`; JSON inválido/vazio, campos ausentes ou extras e tipos incompatíveis são rejeitados. A igualdade semântica dos indicadores continua no serviço `gerar_minuta_gerencial_estruturada`, sem duplicação.
- Evidência: 16 testes RF08 relacionados aprovados; Ruff, `compileall` e `git diff --check` aprovados. Nenhuma chamada real à API foi executada.
- Limitações: envio do snapshot a serviço externo, política de privacidade/custo/retry/fallback e revisão semântica humana ainda precisam de decisão própria; validação estrutural não prova veracidade textual.

## Incremento funcional RF11 — ferramenta de consulta vetorial — 2026-12-13

- Commit: `7df54562173cf10b0cfb41905bc590c19613b49d` (`feat(rf11): adiciona ferramenta de consulta vetorial`).
- Criada `FerramentaRecuperacaoVetorial`, que aceita apenas `recuperacao_vetorial`/`buscar_acervo_vetorial`, valida argumentos com `SolicitacaoConsultaVetorial`, usa executor injetado e adapta linhas com `AdaptadorConsultaVetorial`.
- O resultado expõe somente os campos reais de `TrechoVetorial` (`trecho_id`, conteúdo, identificador, título, URL e distância). Não cria `EvidenciaRecuperada`, `chunk_id`, `generation_id` ou versão documental sem proveniência.
- Evidência: 5 testes dedicados aprovados; Ruff, `compileall` e `git diff --check` aprovados. Não houve Session, SQL, pgvector, SDK ou agente central.
- Ressalva: `TypeError`/`ValueError` levantados por um executor real ainda podem ser classificados como erro de argumentos; a separação deverá ser refinada quando o executor PostgreSQL for integrado.
- Estado atual: contratos puros RF05/RF08/RF11 funcionais e commitados; integração física PostgreSQL/pgvector, vínculo DocumentoChunk–acervo_trechos e agente central continuam pendentes.

## Auditoria remota periódica — 2026-12-13

- `git fetch origin` confirmou novamente Victor/dev `8494bf2b2268f39a534e81ee3ca15212d80f466e`, Leonardo `92b9540f9ad0d420a23e50316d6117dfc3707011` e Gabriel `0e9a50bb7927da23dfa6c8d36ce2f6e8ce3a4191`, sem commits novos nessas três frentes.
- `origin/main` avançou para `812288173e2a4d5eceec85679b73b06a8446ccb3`, com modelos/repositorios base operacionais. A inspeção não identificou contrato específico que resolva a relação RF05 entre `DocumentoChunk` e `public.acervo_trechos`; não houve integração.
- As alterações locais preexistentes continuam fora dos commits RF05/RF08/RF11.

## Incremento RF11 — especificação executável da ferramenta vetorial — 2026-12-13

- Commit funcional: `fd402e25925b0eaf88d1fef284f13e441d908933` (`feat(rf11): descreve ferramenta vetorial`).
- Arquivos: `engenharia_dados/agentes/ferramenta_recuperacao_vetorial.py` e `testes/test_ferramenta_recuperacao_vetorial.py`.
- A ferramenta agora expõe `especificacao()` imutável, declarando a operação somente leitura, os campos reais de entrada e a saída baseada em `TrechoVetorial`, sem prometer proveniência que a função SQL não retorna.
- Evidências: 7 testes direcionados aprovados; Ruff, `compileall` e `git diff --check` aprovados.
- Limitação: a ferramenta continua dependente de um executor injetado; a execução real contra PostgreSQL/pgvector e a integração com Agno permanecem pendentes.
- Próximo incremento recomendado: selecionar, com auditoria do orquestrador, o próximo componente funcional independente de RF05/RF08/RF11.

## Incremento RF05 — ponte conservadora de trechos vetoriais — 2026-12-13

- Commit funcional: `1aa48aab59515d7d70557feb2c90025f418b15bf` (`feat(rf05): adapta trechos vetoriais ao contrato de recuperacao`).
- Arquivos: `engenharia_dados/recuperacao/adaptador_trechos_vetoriais.py`, export em `recuperacao/__init__.py` e `testes/test_adaptador_trechos_vetoriais.py`.
- `adaptar_trechos_vetoriais()` converte consulta vazia em `AUSENCIA` com revisão e retornos não vazios em `NAO_CONFIAVEL` com revisão; preserva os seis campos físicos em `detalhes`, mantendo evidências e citações vazias.
- Nenhum `chunk_id`, `generation_id`, fingerprint, versão documental ou autorização é inferido de `trecho_id`/`identificador`.
- Evidências: 32 testes combinados aprovados; Ruff, `compileall` e `git diff --check` restrito aprovados.
- Limitação: a promoção a `EvidenciaRecuperada` continua dependente de vínculo formal entre `acervo_trechos`, geração RF05, chunk e versão documental.

## Incremento RF05 — promoção com proveniência explícita — 2026-12-13

- Commit funcional: `473355b0de7fe4e9acd106e459b7ede2e2513466` (`feat(rf05): valida proveniencia de trechos vetoriais`).
- Arquivos: `engenharia_dados/recuperacao/adaptador_proveniencia_trechos.py`, export em `recuperacao/__init__.py` e `testes/test_adaptador_proveniencia_trechos.py`.
- `promover_trechos_com_proveniencia()` exige mapa externo `trecho_id -> EvidenciaRecuperada`, valida conteúdo literal, duplicidades e agrega citações na ordem dos trechos. Ausência ou divergência retorna `CONFLITO`; vazio retorna `AUSENCIA`.
- Nenhuma identidade RF05 é inferida do trecho físico; evidências extras no mapa são ignoradas.
- Evidências: 33 testes combinados aprovados; Ruff, `compileall` e `git diff --check` restrito aprovados.
- Limitação: o resolvedor real do vínculo entre `acervo_trechos` e chunks/gerações ainda depende do contrato físico do banco e não foi implementado.

## Incremento RF05 — recuperador vetorial em memória — 2026-12-13

- Commit funcional: `7625d07c194fdc3106f5d8dd3cb7bcff0d76dbe3` (`feat(rf05): compoe recuperador vetorial`).
- Arquivos: `engenharia_dados/recuperacao/recuperador_vetorial.py`, export em `recuperacao/__init__.py` e `testes/test_recuperador_vetorial.py`.
- `RecuperadorVetorialMemoria` implementa o protocolo `Recuperador`, encaminha a mesma `EntradaRecuperacao` ao executor injetado, promove apenas com proveniência explícita e reutiliza `selecionar_evidencias` para políticas, filtros, serviço e limite.
- Evidências: 49 testes combinados aprovados; Ruff, `compileall` e `git diff --check` restrito aprovados.
- Limitação: executor físico PostgreSQL/pgvector e resolvedor de vínculo entre `acervo_trechos` e chunks ainda são dependências externas; nenhum SQL é executado por este componente.

## Incremento RF05/RF11 — integração em memória — 2026-12-13

- Commit: `8eff406ca9bf9e8b56be92e49d70241a78a12cc2` (`test(rf05): comprova composicao vetorial em memoria`).
- Arquivo: `testes/test_integracao_rag_memoria.py`.
- O teste compõe `FerramentaRecuperacaoVetorial`, adaptação para `TrechoVetorial` e `RecuperadorVetorialMemoria`, comprovando os estados `EVIDENCIA`, `AUSENCIA` e `CONFLITO` sem banco, pgvector, SDK ou agente central.
- Evidências: 19 testes combinados aprovados; Ruff, `compileall` e `git diff --check` aprovados.
- Limitação: a composição física continua pendente de executor PostgreSQL e vínculo oficial entre `acervo_trechos` e evidências RF05.

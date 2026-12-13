# Contexto persistente â€” Projeto Final SEDUC-MT

Este arquivo Ã© o registro operacional compartilhado entre o Codex principal e
`rf05_orchestrator`. Ele cobre RF05 e as demais frentes atribuÃ­das a Fabricio
Mauro, incluindo RF08 e RF11.

## Protocolo operacional

- Um incremento por vez.
- `rf05_orchestrator` planeja, orienta, audita e aprova.
- O Codex principal implementa, testa, corrige e faz staging seletivo.
- ApÃ³s cada commit aprovado, atualizar este arquivo e iniciar o prÃ³ximo
  incremento automaticamente enquanto a tarefa permanecer autorizada.
- NÃ£o fazer push, migrations, escrita em banco externo, checkout, merge, rebase,
  cherry-pick ou operaÃ§Ãµes destrutivas.
- Preservar alteraÃ§Ãµes locais preexistentes e separar hunks antes do staging.

## Estado atual

- Branch: `fabricio-mauro`
- HEAD: `27fb6b90419014a715f2f4a6fc17fe5c644f2752`
- Ãndice: vazio no Ãºltimo levantamento
- Contexto criado em: 2026-12-13
- Percentual RF05 completo: nÃ£o estimado; a trilha de persistÃªncia estÃ¡ em
  desenvolvimento e nÃ£o representa conclusÃ£o do RF05 completo.
- Percentual da trilha de persistÃªncia: consulta bloqueante, comparaÃ§Ã£o
  somente leitura e integraÃ§Ã£o preparatÃ³ria implementadas, validadas e
  commitadas; isso nÃ£o representa conclusÃ£o do RF05 completo.

## Incremento atual

### RF05 â€” Etapa 5B.4.4.3

- Escopo: consulta segura de geraÃ§Ã£o concluÃ­da para reconhecimento idempotente.
- Arquivos relacionados:
  - `engenharia_dados/banco/repositorio_persistencia_chunking.py`
  - `testes/test_repositorio_persistencia_chunking.py`
- EvidÃªncias registradas: 252 testes direcionados aprovados, Ruff, compileall e
  `git diff --check` aprovados.
- Comportamentos cobertos: consulta por `generation_id`, `no_autoflush`,
  `session.new`, `session.deleted`, `NO_VALUE`, identity map, estados de geraÃ§Ã£o,
  ausÃªncia de DML e preservaÃ§Ã£o da transaÃ§Ã£o externa.
- LimitaÃ§Ãµes: SQLite nÃ£o comprova `FOR UPDATE`; nÃ£o hÃ¡ concorrÃªncia PostgreSQL;
  a leitura Core precede o bloqueio ORM; comparaÃ§Ã£o integral de chunks e spans
  ainda nÃ£o foi implementada.
- SituaÃ§Ã£o: aprovada e commitada em `0f54929c6d2313be2b8cfde9b3d4e798501d5652`.

### Commits operacionais recentes

- `5342b8739ff4a34baad56cfa3d779fdd29cf5baa` â€” configuraÃ§Ã£o de orquestraÃ§Ã£o
  contÃ­nua em `AGENTS.md` e neste contexto.
- `0f54929c6d2313be2b8cfde9b3d4e798501d5652` â€” consulta segura de geraÃ§Ã£o
  concluÃ­da para reconhecimento idempotente.
- `5a9a155a3891c05fd57b1683d976845ae3ba202c` â€” comparaÃ§Ã£o somente leitura da
  raiz, chunks e spans persistidos com o resultado mapeado.
- `caa9b2851e528802ffae8d7249b8ee6b95409303` â€” integraÃ§Ã£o preparatÃ³ria da
  consulta, mapeamento e comparaÃ§Ã£o no caminho interno de reconhecimento.

## PrÃ³ximo incremento recomendado

ApÃ³s o commit da etapa atual:

1. Consultar novamente as branches remotas no marco de integraÃ§Ã£o.
2. Invocar o `rf05_orchestrator` para definir o contrato de retorno do
   reconhecimento idempotente.
3. Implementar o retorno somente apÃ³s auditoria, sem reabrir geraÃ§Ãµes nem
   contornar posse ativa.

## Branches remotas â€” linha de base

Ãšltima consulta registrada pelo orquestrador:

| Branch | SHA | RelevÃ¢ncia observada |
|---|---|---|
| `origin/leonardo-ramos` | `92b9540f9ad0d420a23e50316d6117dfc3707011` | IntegraÃ§Ãµes amplas de banco, chunking, contratos, testes e documentaÃ§Ã£o; nÃ£o integrar automaticamente. |
| `origin/victor-maeda` | `8494bf2b2268f39a534e81ee3ca15212d80f466e` | Migrations base e documentaÃ§Ã£o de schemas/tabelas. |
| `origin/gabriel-branco` | `0e9a50bb7927da23dfa6c8d36ce2f6e8ce3a4191` | Migration e componentes do portal. |

Nenhuma mudanÃ§a remota relevante foi incorporada ao working tree. Atualizar
esta tabela em cada auditoria de marco.

## Matriz consolidada de rastreabilidade

| Requisito | Escopo Fabricio | ImplementaÃ§Ã£o/evidÃªncia | SituaÃ§Ã£o | PendÃªncias |
|---|---|---|---|---|
| RF05 | IngestÃ£o, processamento, chunking, identidade, persistÃªncia, rastreabilidade, recuperaÃ§Ã£o e integraÃ§Ãµes atribuÃ­das | Componentes RF05 existentes; etapa atual registrada acima | Em desenvolvimento | Auditoria geral e requisitos oficiais restantes |
| RF08 | Indicadores e contratos/pontos de integraÃ§Ã£o atribuÃ­dos | Ainda nÃ£o auditado neste contexto | Pendente de levantamento | Consultar enunciado e divisÃ£o de responsabilidades |
| RF11 | Interfaces, contratos, estruturas e integraÃ§Ãµes atribuÃ­das | Ainda nÃ£o auditado neste contexto | Pendente de levantamento | NÃ£o implementar lÃ³gica interna dos agentes |

Esta matriz distingue requisitos oficiais de recomendaÃ§Ãµes tÃ©cnicas e deve ser
atualizada apÃ³s cada incremento aprovado.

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


## Registro adicional - interface publica de reconhecimento

- Commit: `27fb6b90419014a715f2f4a6fc17fe5c644f2752`.
- O protocolo e a implementacao concreta agora expoem
  `reconhecer_idempotente(entrada)` como operacao somente leitura, delegando
  para a logica interna auditada.
- A interface nao adquire lease, nao reabre geracao ou tentativa, nao executa
  DML nem controla commit/rollback; o chamador permanece responsavel pela
  transacao.
- Evidencia: 268 testes direcionados aprovados; Ruff e compileall aprovados.
- Proxima frente: investigar e planejar a persistencia publica atomica de uma
  nova geracao, em incremento separado.

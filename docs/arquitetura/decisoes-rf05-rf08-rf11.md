# Registro histórico de decisões RF05, RF08 e RF11

Este documento registra decisões de uma etapa anterior e não é um retrato atual do sistema. Consulte o relatório técnico e os guias de integração para o estado atual. As decisões sobre os fluxos de embeddings e os métodos de persistência e chunking aguardam alinhamento entre Fabrício e Leonardo.

Cada item distingue fato verificado, decisão comunicada e pendência. Uma comunicação da equipe não constitui migration, contrato ou integração aprovada automaticamente.

## D-001 — Contratos puros antes de integrações físicas

- **Situação:** confirmada na branch.
- **Decisão:** manter contratos de recuperação, indicadores, coordenação e apresentação independentes de SQL, ORM, LLM e pgvector.
- **Justificativa:** permite testes determinísticos e evita duplicação enquanto schemas e agentes são alinhados.
- **Evidência:** módulos em `engenharia_dados/recuperacao`, `relatorios` e `agentes`, com testes dedicados.

## D-002 — Chunk canônico e rastreabilidade

- **Situação:** confirmada na implementação RF05.
- **Decisão:** `DocumentoChunk` e `DocumentoChunkSpan` preservam identidade, proveniência, conteúdo e localização; camadas de recuperação devem referenciá-los, sem criar uma segunda fonte canônica de chunks.
- **Limite:** a FK ou chave natural entre esses modelos e `public.acervo_trechos` ainda precisa ser acordada.

## D-003 — Embeddings no schema público

- **Situação:** comunicada pela equipe; integração pendente.
- **Contexto:** Victor informou armazenamento no schema `public`, separado das tabelas operacionais. A referência remota possui `public.acervo_trechos`, `public.acervo_embeddings` e `public.modelos_embedding`, com migrations 001 e 002.
- **Pendências:** modelo/dimensão, registro de modelos, referência ao chunk canônico, atualização sem duplicação, permissões e contrato de consulta.

## D-004 — Separação entre RAG e MCP

- **Situação:** decisão arquitetural comunicada, implementação pendente.
- **Decisão:** RAG processa/indexa/recupera evidências documentais; MCP é uma possível camada complementar de recursos/ferramentas para o agente. MCP não substitui RAG e não está implementado.
- **Pendências:** fontes expostas, permissões, autenticação, contratos, responsável e integração com o agente central.

## D-005 — Redistribuição prática de RF11

- **Situação:** comunicada pela equipe; não altera a atribuição acadêmica do PDF.
- **Divisão:** Fabricio mantém contratos e integrações; Gabriel implementa e implanta o agente central; Victor mantém suas implementações de banco/embeddings; Leonardo mantém ingestão e extração de sua branch. Titularidade de integrações ambíguas requer alinhamento.

## D-006 — Indicadores e minuta

- **Situação:** contratos confirmados; integração de produto pendente.
- **Decisão:** indicadores devem ser calculados pela aplicação/Gold e transportados com período, filtros, versão, denominadores e limitações. A apresentação não inventa valores nem causalidade; revisão humana permanece explícita.
- **Pendências:** dashboard Superset/HTML, revisão semântica, campos para distribuição de tempos e integração final ao usuário.

## D-007 — PostgreSQL e concorrência

- **Situação:** limitação registrada.
- **Decisão:** testes SQLite não são prova de `FOR UPDATE`, isolamento, concorrência ou pgvector PostgreSQL 16. Essas garantias exigem ambiente real configurado e alinhamento de schema.

# Registro de decisões arquiteturais — RF05, RF08 e RF11

Este documento consolida as decisões arquiteturais adotadas nos módulos de recuperação (RF05), relatórios gerenciais (RF08) e coordenação por agente (RF11).

## D-001 — Contratos puros desacoplados da infraestrutura

- **Situação:** consolidada.
- **Decisão:** manter contratos de recuperação, indicadores, coordenação e apresentação independentes de SQL, ORM, LLM e `pgvector`.
- **Justificativa:** garante testabilidade determinística e evita acoplamento direto entre regras de negócio e provedores externos.
- **Evidência:** módulos em `engenharia_dados/recuperacao`, `engenharia_dados/relatorios` e `backend/agente`, com suíte dedicada em `testes/`.

## D-002 — Chunk canônico e rastreabilidade

- **Situação:** consolidada no pipeline RF05.
- **Decisão:** `DocumentoChunk` e `DocumentoChunkSpan` preservam identidade, proveniência, conteúdo e localização, servindo como referência única para o índice recuperável em `public.acervo_trechos` e `public.vw_acervo_recuperavel`.

## D-003 — Embeddings e recuperação no schema público

- **Situação:** integrada.
- **Decisão:** o armazenamento vetorial opera em `public.acervo_trechos`, `public.acervo_embeddings` e `public.modelos_embedding`, separado das tabelas operacionais de atendimento, com consulta híbrida em `RecuperadorPostgresSilo` e `adaptador_rf05`.

## D-004 — Separação entre RAG e ferramentas do agente

- **Situação:** consolidada.
- **Decisão:** o pipeline RAG (RF05) indexa e recupera evidências documentais; o coordenador do agente (RF11) aciona ferramentas com contratos tipados para consulta, recuperação, cálculos e encaminhamento à revisão humana.

## D-005 — Indicadores e minuta gerencial

- **Situação:** integrada ao portal e à revisão humana (RF08/RF09).
- **Decisão:** indicadores são calculados em SQL/código (`public.vw_indicadores_base` e agregações `vw_indicadores_*`) com período, filtros, versão, denominadores e limitações explícitas; a publicação permanece sujeita à revisão humana em `revisoes_relatorios`.

## D-006 — PostgreSQL e concorrência real

- **Situação:** limitação registrada.
- **Decisão:** testes rápidos em SQLite validam fluxo funcional; garantias de `FOR UPDATE`, isolamento, concorrência e busca vetorial com `pgvector` requerem PostgreSQL 16 configurado no ambiente.

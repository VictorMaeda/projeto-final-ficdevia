# Guia de integração RF05

Este guia descreve o que está implementado na branch `fabricio-mauro` para o RF05 e o que ainda depende de integração com banco, embeddings e recuperação física.

## Fluxo canônico

O fluxo de processamento é:

```mermaid
flowchart LR
  A[DocumentoVersao] --> B[DocumentoElemento]
  B --> C[Identidade do elemento]
  C --> D[chunk_documento]
  D --> E[ChunkingResult]
  E --> F[mapear_resultado_chunking]
  F --> G[Materialização DocumentoChunk/Span]
  G --> H[Persistência transacional]
  H --> I[Recuperação e citações]
```

Os contratos de chunking e as fórmulas de identidade estão em `engenharia_dados/identidade`. `ChunkingResult` preserva `generation_id`, hashes, configuração canônica, drafts, spans e a proveniência `contrato_chunk_id`; `chunk_documento()` preenche essa proveniência nos caminhos com e sem drafts.

`mapear_resultado_chunking()` é puro. Ele transforma drafts e spans em estruturas preparadas para persistência, preservando conteúdo literal, hashes, fingerprints, ordem, metadados, localização, offsets e indicadores disponíveis. A conversão de localizações segue o contrato JSON canônico; valores ausentes continuam ausentes ou `None` conforme o contrato.

## Posse, validação e persistência

`LeaseRepository.validar_posse()` bloqueia geração e tentativa na ordem geração → tentativa → relógio, valida worker, fencing token, tentativa, estados e prazo, e retorna a entidade ORM bloqueada. O repositório de persistência reutiliza a mesma `Session`, sem commit ou rollback interno.

Antes da inclusão, o fluxo público valida consistência da geração e fidelidade do mapeamento. A consistência compara a geração bloqueada com entrada e resultado; a fidelidade reconstrói a saída a partir do `ChunkingResult` original e detecta adulterações de conteúdo, localização, offsets, metadados ou ordem. `materializar_resultado_mapeado()` cria objetos transitórios de `DocumentoChunk` e `DocumentoChunkSpan` sem SQL. A operação pública `persistir_e_concluir()` mantém commit e rollback sob responsabilidade do chamador.

O reconhecimento idempotente é separado: consulta geração concluída por `generation_id`, rejeita entidades pendentes relacionadas no identity map e compara geração, chunks, spans e tentativa histórica antes de retornar reconhecimento. SQLite valida comportamento sequencial; não comprova `FOR UPDATE`, isolamento ou concorrência PostgreSQL.

## Recuperação em memória

Os contratos em `engenharia_dados/recuperacao/contratos_recuperacao.py` definem `EntradaRecuperacao`, `EvidenciaRecuperada`, `CitacaoRecuperada`, `ResultadoRecuperacao` e `Recuperador`. `politica_elegibilidade.py` separa autorização, vigência, confiabilidade, versão, geração concluída e indexabilidade. `adaptador_evidencia.py` converte snapshots elegíveis; `selecao.py` aplica filtros de fonte, versão e serviço, deduplicação determinística e conflito explícito. `adaptador_ferramenta.py` conecta resultados RF11 sem acoplar o agente ao banco.

Esses componentes são contratos e seleção em memória. Ainda não existe nesta branch consulta textual física, produtor de embeddings, índice pgvector ou integração PostgreSQL da recuperação.

## Integração com embeddings

Na referência remota de Victor, `public.acervo_trechos` é uma camada de trechos derivados de elementos, enquanto `public.acervo_embeddings` armazena vetores por trecho e modelo, e `public.modelos_embedding` registra código e dimensão. A migration 001 cria trechos; a 002 cria vetores, índices HNSW e a função de busca. Essa estrutura não foi integrada automaticamente à branch atual.

A decisão comunicada pela equipe é manter embeddings no schema `public` e dados operacionais separados. Antes da integração, é necessário definir a referência formal entre `DocumentoChunk`/versão documental e `acervo_trechos`, a chave de atualização sem duplicação, o modelo/dimensão aceitos e os filtros de autorização. Não criar uma segunda fonte canônica de chunks.

## Limitações e testes

Os testes unitários e SQLite cobrem determinismo, proveniência, transações sequenciais, rollback externo, idempotência lógica e contratos de recuperação. Permanecem pendentes validação PostgreSQL 16, concorrência entre sessões, planos vetoriais, consulta física, atualização do índice e integração ponta a ponta com ingestão e geração.

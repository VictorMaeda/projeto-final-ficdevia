# Guia de integração RF05

Este guia descreve o RF05 integrado ao portal: ingestão, chunking, projeção de trechos, embeddings e recuperação com proveniência.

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

A recuperação física está implementada em `executor_postgres.py`, `ponte_consulta_textual.py` e `pipeline_local.py`. O portal utiliza `backend/agente/adaptador_rf05.py` tanto no chat quanto na análise individual. As consultas enviadas para embeddings são mascaradas.

## Integração com embeddings

As migrations `001` e `002` definem `public.acervo_trechos`, `public.acervo_embeddings`, modelos e busca vetorial. As migrations `003` a `005` acrescentam gerações de chunking, associações de proveniência e hashes dos embeddings. A projeção preserva a referência entre os spans canônicos e os trechos físicos, sem criar outra fonte canônica.

A sequência reproduzível está no README: preparar o ambiente, sincronizar o manifesto local, listar versões, indexar uma versão e consultar o acervo. `MANIFEST.json` contém hashes e metadados explícitos. Fontes desconhecidas sem metadados são rejeitadas; arquivos fora do diretório do acervo também são rejeitados. A ingestão repetida preserva a identidade da versão e atualiza a vigência sem duplicação.

A minuta individual usa somente resultados com estado `evidencia`. Ausência, indisponibilidade ou conflito produzem encaminhamento à conferência humana, sem chamada de redação ao modelo. O revisor continua responsável por aprovar a versão individual.

## Limitações e testes

Os testes unitários e SQLite cobrem determinismo, proveniência, transações sequenciais, rollback externo, idempotência lógica e contratos de recuperação. Testes PostgreSQL 16 verificam concorrência, projeção e embeddings quando suas variáveis de conexão estão configuradas. O funcionamento com serviços reais deve ser validado no ambiente de implantação; SQLite e provedores simulados não comprovam planos vetoriais ou concorrência PostgreSQL.

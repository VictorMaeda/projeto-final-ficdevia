# Guia de integração RF11

## Escopo desta branch

Fabricio implementou contratos e pontos de integração; a implementação interna e implantação do agente central permanecem sob responsabilidade de Gabriel conforme a redistribuição prática comunicada pela equipe. Não há agente funcional nesta branch.

`engenharia_dados/agentes/contratos_coordenacao.py` define:

- `CoordenadorAgente`, um `Protocol` com execução tipada;
- `EspecificacaoFerramenta`, operações permitidas, schemas e modo somente leitura;
- `EntradaFerramenta`, argumentos JSON, correlação e limites;
- `LimitesExecucao`, com tentativas, chamadas e tempo máximos;
- `ResultadoFerramenta`, evidências, citações, saída e metadados;
- `ErroFerramenta`, código, mensagem, recuperabilidade e detalhes;
- `EstadoExecucaoAgente`, `StatusFerramenta` e `SnapshotExecucaoAgente`, incluindo checkpoint.

Os DTOs são imutáveis, validam JSON canônico e não importam Session, SQLAlchemy, LLM, pgvector ou ferramentas concretas. A aplicação/coordenador deve verificar se a operação está autorizada pela especificação e controlar transições de estado; os DTOs não são máquina de estados nem autenticação.

## Ponte com RF05

`adaptar_resultado_ferramenta_recuperacao()` aceita somente `EvidenciaRecuperada` e `CitacaoRecuperada`. Sucesso com evidências produz `ResultadoRecuperacao.EVIDENCIA`; sucesso sem evidências produz ausência explícita com revisão. Falha é mapeada conservadoramente para `NAO_CONFIAVEL`; revisão humana é mapeada para `CONFLITO`, pois RF05 ainda não possui estado específico de revisão humana. Nenhuma dessas situações expõe evidência factual indevida.

O vínculo entre citações e evidências é validado pelo contrato de `ResultadoRecuperacao`. Metadados são copiados; colisões com chaves reservadas de erro são rejeitadas em vez de sobrescritas.

## Integração esperada com Gabriel

O agente central pode implementar `CoordenadorAgente`, selecionar ferramentas permitidas e encaminhar `EntradaFerramenta`. Ao receber `ResultadoFerramenta`, deve respeitar estados, erros, limites e revisão humana e pode usar a ponte RF05 quando o resultado transportar evidências/citações de recuperação.

Não há contrato local aprovado para prompts, workflow interno, MCP, persistência de execuções ou `public.execucoes_agente`. A migration remota de Victor com essa tabela é dependência externa e requer alinhamento antes de integração.

## Limitações

Permissões, transições, idempotência operacional, fila de revisão, autenticação e implantação do agente não são implementadas pelos contratos. MCP foi discutido como possibilidade de expor dados complementares, mas não é tratado aqui como requisito independente nem está implementado.

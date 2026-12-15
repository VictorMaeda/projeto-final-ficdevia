# Guia de integração RF11

## Escopo desta branch

Os contratos da engenharia de dados estão integrados ao portal. O chat utiliza `CoordenadorAgno`; o processamento individual utiliza `CoordenadorProcessamento`, com ferramentas delimitadas, checkpoint persistido e revisão humana.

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

`adaptar_resultado_ferramenta_recuperacao()` aceita somente `EvidenciaRecuperada` e `CitacaoRecuperada`. Sucesso com evidências produz `ResultadoRecuperacao.EVIDENCIA`; sucesso sem evidências produz ausência explícita com revisão. Falha é mapeada conservadoramente para `NAO_CONFIAVEL`; revisão humana preserva o estado `REVISAO_NECESSARIA` de RF05. Nenhuma dessas situações expõe evidência factual indevida.

O vínculo entre citações e evidências é validado pelo contrato de `ResultadoRecuperacao`. Metadados são copiados; colisões com chaves reservadas de erro são rejeitadas em vez de sobrescritas.

## Coordenação operacional

O agente central pode implementar `CoordenadorAgente`, selecionar ferramentas permitidas e encaminhar `EntradaFerramenta`. Ao receber `ResultadoFerramenta`, deve respeitar estados, erros, limites e revisão humana e pode usar a ponte RF05 quando o resultado transportar evidências/citações de recuperação.

`backend/agente/processamento.py` registra a execução em `public.execucoes_agente`, correlaciona eventos e executa extração/validação, recuperação, redação e encaminhamento. A chave por solicitação e versão evita duplicação; um bloqueio da solicitação serializa chamadas concorrentes no PostgreSQL. Cada ferramenta recebe os resultados JSON das etapas anteriores e devolve um objeto JSON persistível.

Falhas revertem apenas a ferramenta por savepoint e preservam as etapas concluídas. A retomada reutiliza a extração e refaz a recuperação para impedir o uso de fontes revogadas durante a interrupção. `POST /api/solicitacoes/{id}/retomar` exige autenticação e acesso ao pedido; o botão de nova tentativa usa essa rota. O coordenador impõe limites acumulados de chamadas, tentativas e tempo entre etapas. Ao esgotar o orçamento, encaminha à revisão humana. Uma interrupção antes do commit reverte a transação, e a próxima chamada pode repetir o fluxo com segurança.

Nenhuma ferramenta publica respostas. A aprovação, a versão e a disponibilização continuam protegidas pelo backend e pelos triggers PostgreSQL. As ferramentas SQL utilizam apenas as tabelas públicas mapeadas e o papel de leitura da migration `007`; não recebem permissões de consultas a registros pessoais.

## Limitações

Os contratos puros não substituem a autorização nem os controles de estado do backend. O timeout por chamada ao modelo é configurado separadamente do orçamento acumulado do fluxo; uma ferramenta em andamento só é interrompida pelos próprios limites do seu provedor.

# Mapeamento de requisitos para tabelas da SEDUC

Os requisitos gerais vêm de *1 - projeto_final.pdf*. O catálogo preliminar de serviços educacionais vem de *SEDUC_situacao_problema.pdf*. As associações abaixo propõem o uso das estruturas do banco `seduc_dados`. Elas registram a cobertura de dados e as responsabilidades da aplicação, cujo funcionamento depende de implementação e testes.

Consulte o [catálogo de schemas e tabelas](catalogo-schemas-tabelas-seduc.md) para ver a finalidade de cada objeto.

## Requisitos funcionais

### RF01 — Recepção de solicitações

**Tabelas e consultas.** Pedido e protocolo → `public.solicitacoes`. Identidade e titularidade → `public.solicitantes` e `public.usuarios`. Classificação → `analytics_gold.dim_servico_seduc`. Anexos, andamento e complementação → `public.anexos`, `public.historico_estados`, `public.pendencias` e `public.complementacoes`.

**Aplicação.** O backend oferece formulário em linguagem natural, valida campos, gera protocolo, controla duplicidades e autoriza a consulta pelo titular.

*Fonte do requisito: 1 - projeto_final.pdf, p. 4.*

### RF02 — Entrada em múltiplos formatos

**Tabelas e consultas.** Texto digitado → `public.solicitacoes` ou `public.mensagens_chat` no chat. Áudio, PDF textual ou digitalizado, JSON, DOCX, XLSX e CSV → `public.anexos`. Resultado da leitura → `public.extracoes_documentos`. Falhas de ingestão → `auditoria.dlq_registros` quando o fluxo usar a fila.

**Aplicação.** O backend valida formato, tamanho e integridade, preserva o arquivo original no armazenamento e registra o caminho e o hash. Erros de leitura têm tratamento por arquivo.

*Fonte do requisito: 1 - projeto_final.pdf, p. 4.*

### RF03 — Extração, transformação e validação

**Tabelas e consultas.** Origem → `public.anexos`. Texto, dados normalizados, inconsistências, versão do contrato e referência à página, linha ou aba → `public.extracoes_documentos`. Classificação final → `public.solicitacoes`. Lacunas → `public.pendencias`. Falhas de lote → `auditoria.dlq_registros`.

**Aplicação.** Aplicar transcrição, OCR, extração de tabelas e parsing conforme o formato. Validar por esquema, detectar duplicidades e preservar campos ausentes como ausentes.

*Fonte do requisito: 1 - projeto_final.pdf, p. 4.*

### RF04 — Persistência dos dados

**Tabelas e consultas.** Operação → `public.solicitacoes`, `public.anexos`, `public.extracoes_documentos`, `public.historico_estados`, `public.revisoes_humanas` e `public.entregas_respostas`. Conhecimento → `catalogo_local.fontes_acervo`, `acervo_estruturado.documentos_versoes` e `acervo_estruturado.documentos_elementos`, com trechos em `public.acervo_trechos`.

**Aplicação.** Aplicar autorização por titularidade no backend e usar credenciais com privilégios mínimos. Testar persistência após reinício e recuperação tanto do PostgreSQL como dos originais em armazenamento de arquivos.

*Fonte do requisito: 1 - projeto_final.pdf, p. 4.*

### RF05 — Construção e utilização do RAG

**Tabelas e consultas.** Origem e autorização → `catalogo_local.fontes_acervo`. Versões e elementos → `acervo_estruturado.documentos_versoes` e `acervo_estruturado.documentos_elementos`. Trechos, modelos e vetores → `public.acervo_trechos`, `public.modelos_embedding` e `public.acervo_embeddings`. Evidência da resposta → `public.dicionario_fontes`.

**Aplicação.** A aplicação gera os vetores, atualiza o índice por modelo e usa `public.buscar_acervo_vetorial`, que consulta `public.vw_acervo_recuperavel`. Gera texto com evidências, evita duplicação na atualização e encaminha ausência de evidência ou conflito à revisão. A instalação do pgvector e da migration 002 confirma a estrutura disponível. A carga e o desempenho do acervo precisam ser verificados no fluxo.

*Fonte do requisito: 1 - projeto_final.pdf, p. 4.*

### RF06 — Chatbot de atendimento

**Tabelas e consultas.** Sessão e mensagens → `public.conversas` e `public.mensagens_chat`. Andamento → `public.solicitacoes` e `public.historico_estados`. Complementação → `public.pendencias` e `public.complementacoes`. Resposta individual liberada → `public.vw_respostas_publicadas`, sobre `public.entregas_respostas`, `public.revisoes_humanas`, `public.dicionarios_resposta` e `public.solicitacoes`.

**Aplicação.** O atendimento se identifica como assistente virtual, recupera orientações pelo RAG e consulta andamento mediante ferramentas autorizadas e titularidade. Decisões administrativas são divulgadas após aprovação e entrega.

*Fonte do requisito: 1 - projeto_final.pdf, p. 5.*

### RF07 — Dashboard de indicadores

**Tabelas e consultas.** Tabelas de origem → `public.solicitacoes`, `public.pendencias`, `public.dicionarios_resposta`, `public.revisoes_humanas` e `public.entregas_respostas`. Usar `public.vw_indicadores_base` com filtros por período, categoria e situação antes de agregar. Referências de agregação → `public.vw_indicadores_periodo`, `public.vw_indicadores_categorias`, `public.vw_indicadores_situacoes`, `public.vw_indicadores_pendencias` e `public.vw_indicadores_decisoes`.

**Aplicação.** Renderizar cinco tabelas e cinco gráficos para período e tempo, categorias, situações, pendências e decisões. Contar uma vez por protocolo. Aprovação e reprovação usam a decisão da versão atual. Tempo médio usa primeira entrega menos criação, em segundos, com denominador restrito às entregas válidas. Indicadores SEDUC podem usar o código do serviço. A tabela `analytics_gold.fato_solicitacoes_metricas` é uma fonte consolidada que exige validação da carga e das definições antes da adoção.

*Fonte do requisito: 1 - projeto_final.pdf, p. 5.*

### RF08 — Minuta do relatório

**Tabelas e consultas.** Base calculada → `public.vw_indicadores_base` e agregações do RF07. Registro da minuta → `public.relatorios_gerenciais`, com período, filtros, versão dos dados, indicadores calculados, fontes, modelo e versão do prompt.

**Aplicação.** Gerar sob demanda. Entregar ao modelo a síntese de números calculados, com denominadores e limitações. A redação deve se limitar às tendências sustentadas pelos indicadores e às evidências disponíveis.

*Fonte do requisito: 1 - projeto_final.pdf, p. 5.*

### RF09 — Encaminhamento e revisão humana

**Tabelas e consultas.** Versão submetida → `public.relatorios_gerenciais`. Identidade → `public.usuarios`. Decisão, justificativa e texto revisado → `public.revisoes_relatorios`. Consulta de versões aprovadas → `public.vw_relatorios_aprovados`.

**Aplicação.** A aplicação implementa fila, visualização de gráficos e fontes, edição, aprovação, reprovação ou pedido de correção. Uma correção gera nova versão. O banco exige gestor ou administrador ativo para a revisão. A aplicação controla qual versão será publicada e a separação entre decisões gerenciais e individuais.

*Fonte do requisito: 1 - projeto_final.pdf, p. 5.*

### RF10 — Dicionário de resposta e entrega

**Tabelas e consultas.** Versão e JSON → `public.dicionarios_resposta`. Evidências e pendências → `public.dicionario_fontes` e `public.pendencias`. Revisão individual → `public.revisoes_humanas`. Publicação → `public.entregas_respostas` e `public.vw_respostas_publicadas`.

**Aplicação.** O backend valida o contrato versionado, mostra o dicionário ao revisor e expõe ao titular apenas o texto público da versão atual aprovada e entregue. Alterar o conteúdo exige nova versão e aprovação. O banco verifica condições da aprovação e da entrega, incluindo pendências, fontes e idempotência.

*Fonte do requisito: 1 - projeto_final.pdf, p. 5.*

### RF11 — Coordenação de atividades por agente

**Tabelas e consultas.** Controle de tarefa, chamadas e retomada → `public.execucoes_agente`. Estado de atendimento → `public.solicitacoes` e `public.historico_estados`. Eventos e decisões → `public.auditoria_eventos`. Artefatos produzidos → tabelas de extração, fontes, dicionários, relatórios e revisões dos RF03–RF10.

**Aplicação.** Documentar PEAS e implementar ferramentas permitidas com contratos e testes independentes. O backend coordena limites, cálculos, permissões e transições e envia exceções para uma pessoa autorizada.

*Fonte do requisito: 1 - projeto_final.pdf, p. 6.*

### RF12 — Auditoria e tratamento de falhas

**Tabelas e consultas.** Auditoria por execução e protocolo → `public.auditoria_eventos`. Limites, contador, estado e ponto de retomada → `public.execucoes_agente`. Falhas e lotes → `auditoria.dlq_registros` e `auditoria.pipeline_execucoes`. Decisões e histórico → `public.revisoes_humanas`, `public.revisoes_relatorios` e `public.historico_estados`. Idempotência → `public.solicitacoes` e `public.entregas_respostas`.

**Aplicação.** O backend impõe limites e tempo, persiste pontos de retomada e registra ferramentas, fontes, modelos, prompts, duração, erros e decisões. Testar retomada segura e proteção contra protocolos ou entregas duplicados.

*Fonte do requisito: 1 - projeto_final.pdf, p. 6.*

## Organização do acervo, contrato e estados

- **Acervo institucional.** `catalogo_local.fontes_acervo` mantém a ficha da fonte, serviços relacionados, autorização e vigência. `acervo_estruturado.documentos_versoes` vincula o arquivo e seu hash à fonte. `acervo_estruturado.documentos_elementos` e `public.acervo_trechos` preservam a localização das evidências. O acervo deve privilegiar fontes institucionais oficiais e atualizadas. Referências revogadas exigem contexto histórico.
- **Contrato de resposta.** `public.dicionarios_resposta` registra o JSON e a versão do esquema. `public.dicionario_fontes`, `public.pendencias` e `public.revisoes_humanas` completam a trilha. O backend valida os campos obrigatórios e disponibiliza somente o subconjunto autorizado via `public.vw_respostas_publicadas`.
- **Estados.** `public.solicitacoes` guarda o estado atual. `public.historico_estados` registra as transições. O fluxo principal passa por recebida, em processamento, aguardando revisão, aprovada e respondida. Complementação, erro, reprovação e correção seguem os caminhos de tratamento e retorno ao processamento definidos para o protótipo.

*Fonte: 1 - projeto_final.pdf, pp. 6–8.*

## Requisitos não funcionais

| Requisito | Estrutura de apoio e responsabilidade |
| --- | --- |
| Acessibilidade e interface compreensível | Aplicação, sem tabela dedicada. Testar navegação, leitura e formulários com as interfaces de atendimento e revisão. |
| Modularidade, configuração reproduzível e credenciais | Código, dependências e configuração externa. `public.schema_migrations` registra versões instaladas no banco. Credenciais ficam em configuração protegida. |
| Autenticação, autorização por perfil e isolamento de sessão | `public.usuarios` associa identidade e perfil. `public.solicitantes`, `public.solicitacoes` e `public.conversas` suportam titularidade. O backend valida credenciais, sessões e permissões por operação. O DDL fornecido não define políticas de RLS. |
| Validação de entradas | `public.anexos` registra metadados e leitura. `public.extracoes_documentos` guarda validação e inconsistências. `public.dicionarios_resposta` persiste a versão do contrato. A aplicação valida campos e conteúdo. |
| Dados fictícios e minimização para modelos externos | `public.solicitantes` e `public.anexos` exigem dados de teste fictícios e acesso restrito. A aplicação filtra e minimiza os dados enviados e evita registrar conteúdo sensível desnecessário em `public.auditoria_eventos`. |
| Conteúdo documental não confiável | `acervo_estruturado.documentos_versoes` sinaliza conteúdo não confiável e presença de dados pessoais. `catalogo_local.fontes_acervo` guarda autorização. A aplicação trata instruções inseridas em arquivos como dados, controla o uso de fontes e limita ferramentas do agente. |
| Aprovação obrigatória e rastreável | `public.revisoes_humanas` e `public.revisoes_relatorios` registram as decisões. `public.entregas_respostas` e as views de publicação dão suporte à liberação controlada. A aplicação aplica perfis, escopo, titularidade e autorização do canal. |

*Fonte: 1 - projeto_final.pdf, p. 8.*

## Serviços da situação-problema

Para todos os códigos, consultar `analytics_gold.dim_servico_seduc` e vincular o atendimento por `public.solicitacoes.servico_codigo`. Para orientação institucional, usar `catalogo_local.fontes_acervo`, `acervo_estruturado.documentos_versoes`, `public.acervo_trechos` e `public.vw_acervo_recuperavel`. O alcance de cada serviço depende das fontes disponíveis. O vínculo com os códigos é uma proposta de uso do catálogo. A presença dos registros SED01 a SED10 no banco não foi verificada.

| Código | Serviço | Dados e operação |
| --- | --- | --- |
| SED01 | Matrícula escolar | Consultar fontes oficiais sobre etapas, prazos e documentos da matrícula. Registrar pendências quando necessário. |
| SED02 | Transferência escolar | Consultar procedimento, documentos e encaminhamento da transferência. O acervo deve fundamentar as condições do serviço. |
| SED03 | Renovação de matrícula | Consultar calendário e procedimento vigentes no acervo por serviço. |
| SED04 | Histórico escolar | Orientar como requerer o histórico, com fonte institucional. Anexos e pendências podem apoiar a triagem do pedido. |
| SED05 | Certificado de conclusão | Consultar as regras e canais definidos pelas fontes autorizadas. Registrar a solicitação se houver atendimento individual. |
| SED06 | Declaração escolar | Orientar como pedir a declaração. Registrar e revisar a resposta quando houver pedido individual. |
| SED07 | Localização de escolas | Consultar `analytics_gold.dim_escola_mt` por município, rede estadual, situação, atualidade e etapa ofertada. Usar `analytics_gold.dim_dre` quando fizer sentido para contatos regionais. |
| SED08 | Educação de Jovens e Adultos | Consultar o acervo para requisitos de ingresso. Usar `analytics_gold.dim_escola_mt` para oferta ou unidades certificadoras quando os campos estiverem preenchidos. |
| SED09 | Educação Especial | Consultar as fontes vigentes sobre atendimento especializado. Usar dados escolares ou regionais somente quando o atributo necessário estiver disponível e validado. |
| SED10 | Documentação para matrícula | Cruzar as regras vigentes do acervo com `public.anexos` e `public.extracoes_documentos`. Registrar faltas em `public.pendencias` e a conclusão versionada em `public.dicionarios_resposta` para revisão. |

*Fonte: SEDUC_situacao_problema.pdf, p. 1. O cenário hipotético menciona serviços previdenciários na abertura. O recorte deste mapeamento segue os dez serviços educacionais enumerados no catálogo.*

## Entregáveis e evidências

O enunciado também pede código e configuração reproduzíveis, ficha de contexto e regras de negócio, dados fictícios e gabaritos, esquemas, instruções de indexação, arquitetura e especificação do agente, testes, logs e relatório técnico. O banco fornece os exemplos de registros do fluxo, as fontes, os indicadores, as minutas, as decisões e as entregas. Os demais entregáveis são artefatos do projeto. O mapeamento não comprova que eles já existem.

*Fonte: 1 - projeto_final.pdf, p. 8.*

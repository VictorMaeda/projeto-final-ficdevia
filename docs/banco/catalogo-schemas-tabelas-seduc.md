# Catálogo de schemas e tabelas da SEDUC

Banco `seduc_dados`, conexão `banco-ficdevia-final`. O inventário reúne os seis schemas do projeto e 42 tabelas identificadas na documentação da estrutura exportada, nas migrations `001` e `002` e no navegador do DBeaver. O recorte considera os schemas da aplicação. Os catálogos internos do PostgreSQL ficam fora do inventário.

O [mapeamento de requisitos](requisitos-e-tabelas-seduc.md) relaciona essas estruturas aos fluxos de atendimento e gestão.

## Visão geral

| Schema | Tabelas identificadas | Responsabilidade |
| --- | --- | --- |
| `public` | 29 | Atendimento, revisão, entrega e busca |
| `acervo_estruturado` | 2 | Documentos institucionais processados |
| `analytics_gold` | 8 | Catálogo de serviços e dados analíticos |
| `auditoria` | 2 | Processamento de dados e falhas |
| `catalogo_local` | 1 | Cadastro e governança de fontes |
| `operacional` | 0 | Schema operacional |

O inventário combina as fontes disponíveis. A contagem representa os objetos identificados nesse recorte. O banco pode conter outros objetos ausentes do export e da inspeção visual.

## `public`

Atendimento, revisão, entrega e busca.

| Tabela | Finalidade |
| --- | --- |
| `acervo_embeddings` | Vetor de cada trecho institucional por modelo. Vincula acervo_trechos a modelos_embedding e exige dimensão compatível. |
| `acervo_trechos` | Trechos de texto segmentados a partir dos elementos do acervo, com ordem, localização e versão da segmentação. Base da busca textual e vetorial. |
| `anexos` | Arquivos enviados com uma solicitação. Guarda tipo, formato, tamanho, SHA-256, caminho do original e resultado da leitura. |
| `auditoria_eventos` | Trilha por protocolo e execução de agente. Registra ferramenta, fonte, modelo, prompt, duração, tentativa, erro e decisão humana. |
| `complementacoes` | Informações adicionais enviadas ao longo do atendimento, com vínculo à solicitação, autor e momento do envio. |
| `conversas` | Sessões de chat vinculadas ao solicitante, com abertura e encerramento. |
| `dicionario_fontes` | Liga a versão da resposta aos trechos de evidência. Guarda citação e pontuação de recuperação. |
| `dicionarios_resposta` | Versões da análise e da minuta individual. Guarda JSON, versão do esquema e indicação de liberação por revisão. |
| `entregas_respostas` | Registro da disponibilização da versão individual aprovada. Guarda revisão autorizadora, canal, texto público, horário e chave de idempotência. |
| `execucoes_agente` | Acompanha tarefa, estado, limites, chamadas, tentativas, falhas e ponto de retomada de cada execução. |
| `extracoes_documentos` | Resultado versionado da leitura de um anexo. Registra texto, dados estruturados, inconsistências e localização por página, linha, aba ou referência. |
| `historico_estados` | Trilha das transições de uma solicitação. Registra estado anterior, novo estado, autor, motivo e horário. |
| `mensagens_chat` | Mensagens da conversa, com papel do autor, conteúdo, fontes, modelo e versão de prompt quando registrados. |
| `modelos_embedding` | Cadastro do identificador e da dimensão de cada modelo que produz os vetores do acervo. |
| `pendencias` | Informações ou documentos que faltam em uma solicitação, com campo afetado, abertura e resolução. |
| `relatorios_gerenciais` | Versões das minutas agregadas, com período, filtros, versão dos dados, indicadores, fontes e identificação do modelo. |
| `revisoes_humanas` | Decisão humana sobre uma versão individual, vinculada à solicitação e ao dicionário, com revisor e justificativa. |
| `revisoes_relatorios` | Decisão do responsável sobre uma versão gerencial. Guarda revisor, justificativa e texto revisado. |
| `schema_migrations` | Histórico das alterações de estrutura aplicadas ao banco, identificado por versão, horário e usuário. |
| `solicitacoes` | Registro de entrada e acompanhamento do pedido. Contém protocolo, solicitante, texto, categoria, serviço, situação, versão e chave de idempotência. |
| `solicitantes` | Cadastro da pessoa atendida, com identificação externa e dados de contato quando informados. |
| `usuarios` | Identidades e perfis do provedor de autenticação ou backend, com vínculo opcional ao solicitante e indicação de usuário ativo. |

### Tabelas adicionais observadas no DBeaver

O navegador confirmou os nomes abaixo. As descrições são hipóteses pelo nome. Colunas, vínculos e uso efetivo ainda precisam de confirmação antes de vincular essas tabelas a requisitos.

| Tabela | Finalidade inferida |
| --- | --- |
| `controle_protocolos` | O nome sugere controle ou registro de protocolos. |
| `dados_anexos` | O nome sugere armazenamento de dados relacionados a anexos. |
| `dados_historico` | O nome sugere armazenamento de histórico do atendimento. |
| `dados_revisoes` | O nome sugere armazenamento de registros de revisão. |
| `dados_solicitacoes` | O nome sugere armazenamento de dados de solicitações. |
| `registros_auditoria` | O nome sugere armazenamento de registros de auditoria. |
| `relatorios` | O nome sugere armazenamento de relatórios. |

## `acervo_estruturado`

Documentos institucionais processados.

| Tabela | Finalidade |
| --- | --- |
| `documentos_elementos` | Partes extraídas de uma versão documental, como textos ou tabelas. Preserva ordem, seção, página, linhas e metadados de procedência. |
| `documentos_versoes` | Versões de cada fonte institucional, com SHA-256, localização do original no Silo, método de extração, vigência e sinalizações sobre o conteúdo. |

## `analytics_gold`

Catálogo de serviços e dados analíticos.

| Tabela | Finalidade |
| --- | --- |
| `dim_dre` | Cadastro das Diretorias Regionais de Educação, com sede, contatos, referência da fonte e vigência. |
| `dim_escola_mt` | Cadastro analítico de escolas de Mato Grosso. Permite localizar por município, rede, situação e etapas ofertadas, observando ano de referência e atualidade. |
| `dim_servico_seduc` | Catálogo de serviços usados na classificação e vinculação das solicitações. Guarda código, nome, descrição e público-alvo. |
| `fato_agenda_secretario` | Compromissos do secretário, com título, local, início, fim e carimbos da fonte. |
| `fato_censo_escolar_mt` | Quantitativos por escola e ano do Censo Escolar, incluindo matrículas por etapa e modalidade e número de docentes. |
| `fato_contratacoes_pncp` | Contratações publicadas no PNCP, com número de controle, modalidade, objeto, valor estimado e situação. |
| `fato_orcamento_seduc` | Movimentos do orçamento da SEDUC por exercício, unidade, programa e ação, com valores planejados, empenhados e pagos. |
| `fato_solicitacoes_metricas` | Consolidação diária por categoria, situação e canal. Guarda totais, duplicidades evitadas, pendências, ausências, tempo médio em milissegundos e denominador. |

## `auditoria`

Processamento de dados e falhas.

| Tabela | Finalidade |
| --- | --- |
| `dlq_registros` | Fila de registros com falha em ingestão ou processamento, com caminho do original, etapa, motivo, tentativas e marca de resolução. |
| `pipeline_execucoes` | Acompanhamento de lotes de processamento, com ferramenta, etapa, status, volumes, duplicidades, duração, tentativas e erros. |

## `catalogo_local`

Cadastro e governança de fontes.

| Tabela | Finalidade |
| --- | --- |
| `fontes_acervo` | Cadastro das fontes institucionais. Registra origem, órgão, tipo, formato, datas, versão, vigência, autorização, serviços relacionados e finalidade. |

## `operacional`

Schema operacional.

O schema aparece no navegador do DBeaver. Nenhuma tabela foi identificada nele no export consultado.

## Views e rotinas de apoio

As views abaixo estão definidas pela migration `001` no schema `public`. A migration `002` também define `public.criar_indice_embedding`, que cria o índice HNSW para um modelo cadastrado, e `public.buscar_acervo_vetorial`, que recupera trechos elegíveis para um vetor de consulta.

| View | Finalidade |
| --- | --- |
| `vw_acervo_recuperavel` | Expõe trechos de fontes autorizadas e vigentes, com metadados de origem. É usada pela busca vetorial. |
| `vw_respostas_publicadas` | Mostra texto público entregue para a versão atual do atendimento, aprovada e marcada como respondida. Exige filtro por titularidade no backend. |
| `vw_relatorios_aprovados` | Mostra relatórios com revisão gerencial aprovada, texto revisado e dados de aprovação. |
| `vw_indicadores_base` | Produz uma linha por solicitação, com serviço, situação, pendência aberta, decisão da versão atual e primeira entrega. |
| `vw_indicadores_periodo` | Agrega volume, pendências, decisões e tempo médio em segundos por dia de Cuiabá, categoria e situação. |
| `vw_indicadores_categorias` | Distribui o volume de solicitações por categoria. |
| `vw_indicadores_situacoes` | Distribui o volume de solicitações por situação. |
| `vw_indicadores_pendencias` | Compara solicitações com pendência aberta com o total por categoria. |
| `vw_indicadores_decisoes` | Distribui decisões atuais por categoria, incluindo solicitações sem revisão atual. |

## Como as tabelas se conectam

- **Atendimento.** `public.solicitantes` → `public.solicitacoes` → `public.anexos` → `public.extracoes_documentos`.
- **Acervo e recuperação.** `catalogo_local.fontes_acervo` → `acervo_estruturado.documentos_versoes` → `acervo_estruturado.documentos_elementos` → `public.acervo_trechos` → `public.acervo_embeddings`.
- **Resposta individual.** `public.solicitacoes` → `public.dicionarios_resposta` → `public.revisoes_humanas` → `public.entregas_respostas`.
- **Relatório gerencial.** `public.vw_indicadores_base` → `public.relatorios_gerenciais` → `public.revisoes_relatorios` → `public.vw_relatorios_aprovados`.

## Fontes

- `dicionario_dados.md`, documentação do DDL exportado em 11/12/2026.
- `001_base_sem_pgvector.sql` e `002_pgvector_opcional.sql`, definições e comentários dos objetos acrescentados. As duas migrations foram confirmadas em `public.schema_migrations`.
- Navegador do DBeaver, inventário visível dos seis schemas e das tabelas adicionais de `public`.
- *1 - projeto_final.pdf*, pp. 4–8, e *SEDUC_situacao_problema.pdf*, p. 1, contexto funcional e de domínio.

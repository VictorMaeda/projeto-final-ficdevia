# Contrato da API preliminar

O frontend e a API são servidos pela mesma origem. A base é /api. As respostas são JSON, exceto downloads de arquivos. Os endpoints abaixo estão implementados na versão local; o roadmap contém a proposta mais ampla de integração.

## Contratos compartilhados

A implementação usa os códigos e estados de backend.dominio, backend.esquemas e backend.servicos. As análises são validadas por DicionarioResposta e a resposta individual por RespostaPublica, mantendo o envelope HTTP em inglês que a interface já utiliza. verificacoes segue o esquema compartilhado como lista de objetos. O campo mode identifica a demonstração.

As transições passam por validar_transicao e exige_nova_versao. A reabertura de um pedido respondido percorre em_correcao, em_processamento e aguardando_revisao; uma complementação solicitada durante revisão também respeita o fluxo de correção e processamento antes de aguardar informações. Essas operações são persistidas pelo SQLRepository em transações SQL, junto com o histórico e a auditoria.

Registros locais da versão anterior continuam legíveis. Na disponibilização, texto, versão e registro humano precisam coincidir; uma resposta inconsistente fica indisponível, inclusive se os registros tiverem sido alterados fora da aplicação. O JSON legado é importado uma única vez; as novas gravações vão ao SQL. Veja [Conexão SQL](conexao-sql.md).

## Sessão e acesso

POST /api/auth/login recebe email e password. A sessão usa cookie HttpOnly e SameSite=Lax, com duração de oito horas. GET /api/auth/me devolve o usuário atual. POST /api/auth/logout invalida a sessão. Existem dois perfis humanos: cidadao e servidor. O servidor revisa pedidos, consulta indicadores e gera/revisa relatórios; o cidadão acessa somente seus próprios pedidos. Credenciais fixas são exclusivas do protótipo. A troca de perfil faz um novo login, não altera o papel por parâmetro de uma ação.

O servidor recusa requisições de mutação identificadas como origem externa. O servidor local usa HTTP, com bind em 127.0.0.1 por padrão. HTTPS, distribuição de sessões e autenticação de produção fazem parte da integração futura.

## Recursos

| Método | Caminho | Perfil | Resultado |
|---|---|---|---|
| GET | /api/health | Público | Estado do servidor |
| GET | /api/meta | Público | Modo, data de referência, perfis fictícios, estados e limites de upload |
| GET | /api/servicos | Público | Configuração dos dez serviços, campos, orientações e fontes |
| GET | /api/acervo | Público | Metadados e caminhos das referências locais |
| GET | /api/escolas | Público | Escolas fictícias; filtros q, municipio e etapa |
| GET | /api/solicitacoes | Cidadão ou servidor | Pedidos autorizados; cidadão recebe somente os próprios |
| POST | /api/solicitacoes | Cidadão | Registro com protocolo; aceita client_token para repetição segura da criação |
| GET | /api/solicitacoes/{id} | Proprietário ou servidor | Visão do pedido adequada ao perfil |
| POST | /api/solicitacoes/{id}/anexos | Proprietário | Recebimento multipart dos arquivos, durante estados permitidos |
| GET | /api/solicitacoes/{id}/anexos/{anexo} | Proprietário ou servidor | Download autorizado do original |
| POST | /api/solicitacoes/{id}/envio | Proprietário | Concluir o lote e executar análise demonstrativa |
| POST | /api/solicitacoes/{id}/complementacoes | Proprietário | Receber texto complementar e voltar à análise demonstrativa |
| POST | /api/solicitacoes/{id}/avaliacao | Proprietário | Nota inteira de 1 a 5 em pedido respondido |
| GET | /api/revisoes | Servidor | Pedidos aguardando revisão, em correção ou erro |
| POST | /api/solicitacoes/{id}/revisoes | Servidor | Decisão individual com versão e justificativa |
| POST | /api/solicitacoes/{id}/correcoes | Servidor | Abrir nova revisão de pedido respondido, em correção ou erro |
| POST | /api/chat/mensagens | Autenticado | Orientação demonstrativa ou situação de protocolo autorizado |
| GET | /api/indicadores | Servidor | Cinco conjuntos de dados e agregações do recorte |
| GET | /api/relatorios | Servidor | Relatórios gerenciais |
| POST | /api/relatorios | Servidor | Minuta por código com snapshot de indicadores |
| GET | /api/relatorios/{id} | Servidor | Texto, snapshot, versão e decisões |
| POST | /api/relatorios/{id}/revisoes | Servidor | Revisão gerencial independente |

## Dados principais

Criar pedido: service_id, purpose, description, student, relationship, fields e client_token opcional. O objeto fields contém as chaves publicadas em GET /api/servicos. purpose aceita Orientação, Registro de pedido ou Conferência de documentos.

O retorno contém id, protocol, service_id, campos do atendimento, attachments, status, created_at, updated_at, version, history, pending e response. Somente o servidor recebe analysis e reviews. O cidadão recebe response somente quando o pedido está respondido. A visão pública não inclui o caminho interno de armazenamento dos anexos.

O processamento demonstrativo gera análise a partir dos dados digitados e das orientações cadastradas. Não extrai campos dos arquivos. Se for uma conferência documental sem anexos, gera uma pendência solicitando o envio.

Revisão individual: version, text, reason e decision, com decisão aprovar, corrigir ou complementar. A aprovação registra a decisão e disponibiliza a resposta no mesmo fluxo, mantendo os dois eventos no histórico. Uma nova revisão suspende a resposta anterior e incrementa a versão.

Revisão gerencial: version, text, reason e decision, com decisão aprovar, corrigir ou reprovar. O snapshot permanece fixo; aprovar relatório não modifica pedidos individuais.

## Indicadores

GET /api/indicadores aceita inicio e fim no formato YYYY-MM-DD, categoria com código SED e situacao com código do estado. O período seleciona pedidos pela data de abertura. A resposta fornece volume, categories, statuses, times, escalations, filtros, data de geração e versão dos dados.

As métricas contam protocolos únicos, usam o estado atual e informam a base do tempo médio e da satisfação. Ausência de base é null, não zero. A quantidade aprovada inclui respostas já disponibilizadas. Encaminhamento especializado usa uma marca demonstrativa dos pedidos; não representa a revisão obrigatória. Na integração real, essa marca precisa vir do fluxo de encaminhamento.

POST /api/relatorios recebe filters com os mesmos filtros. Os cinco conjuntos de indicadores são preservados em snapshot e exibidos para conferência na revisão.

## Erros

O corpo de erro contém error com mensagem legível e fields com mensagens por campo quando aplicável. Os códigos usados incluem 400 para leitura inválida, 401 para ausência de sessão, 403 para permissão negada, 404 para recurso ausente, 409 para conflito de estado/versão, 413 para limite total, 415 para tipo de envio e 422 para validação.

Para repetir a criação após uma resposta de rede incerta, reutilizar o mesmo client_token. A interface também consulta os anexos já recebidos por nome e tamanho antes de tentar reenviar um lote; deduplicação por hash e retomada de processamento distribuído ficam para o backend definitivo.

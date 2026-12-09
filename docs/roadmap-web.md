# Roadmap de entrega da parte web

A entrega web compreende telas em HTML, CSS e JavaScript, navegação por perfil e integração com o backend em Python. O banco SQL, o banco vetorial, a extração de documentos, o RAG e o agente são dependências a serem entregues pelos responsáveis correspondentes do grupo. Este roteiro não atribui a implementação dos bancos ao responsável pelas telas.

O resultado esperado é demonstrar um atendimento completo: cidadão registra pedido, acompanha processamento, complementa informações quando necessário e recebe a resposta individual aprovada por uma pessoa. A equipe revisa minutas e a gestão consulta cinco tabelas, cinco gráficos e relatórios revisados.

As fichas de domínio estão em [Fichas dos serviços](fichas-servicos.md). Os endpoints, nomes de arquivos, limites técnicos e perfis descritos aqui são propostas para combinar com o grupo, não componentes já implementados.

## Escopo e decisões

| Item | Situação |
|---|---|
| HTML, CSS e JavaScript nas telas | Definido pelo usuário |
| Python no backend | Definido pelo usuário |
| Um banco SQL e um vetorial | Definido pelo usuário |
| Produtos específicos dos bancos | Em aberto; não bloqueiam o layout se a API for estável |
| Framework do Python | Em aberto; FastAPI foi sugerido anteriormente |
| Canal de resposta do protótipo | Proposta: área autenticada do próprio portal |
| Efetivação de serviços em sistemas governamentais | Dependente de integração e autorização próprias; não presumida no protótipo |
| Hospedagem pública | Não exigida explicitamente no enunciado examinado; execução reproduzível é exigida |

## Perfis propostos

| Perfil | Acesso às telas e ações |
|---|---|
| Visitante | Catálogo, orientações públicas e busca de escolas |
| Cidadão | Seus pedidos, anexos, complementações, respostas aprovadas e chat com consulta autorizada |
| Revisor | Fila da equipe, evidências, dados extraídos, minutas individuais, edição e decisões |
| Gestor | Indicadores agregados e geração, revisão e aprovação de relatórios gerenciais |
| Administrador técnico | Gestão técnica de usuários e acervo, se houver interface para isso; sem aprovação de atendimento por padrão |

Uma pessoa pode acumular perfis explicitamente. A API deve autorizar cada operação e cada registro; o menu apenas representa essas permissões. O administrador pode configurar o acervo por procedimento reproduzível, sem exigir uma tela administrativa adicional para a primeira entrega.

## Etapas de desenvolvimento

Estimativa inicial: **32 a 46 horas de trabalho da parte web**, considerando familiaridade básica com HTML, CSS e JS, reutilização de componentes e suporte do grupo na entrega das APIs. É uma estimativa de esforço, não uma data de compromisso. Inclui integração e verificação; não inclui construir backend, bancos ou IA. Reestimar após a etapa 1.

| Etapa | Esforço estimado | Entrega verificável |
|---|---|---|
| 1 Definir contrato com o Python | 2 a 3 h | Dados, endpoints, permissões, erros e exemplos combinados |
| 2 Construir a base visual | 4 a 6 h | Navegação, layout responsivo e componentes reutilizáveis |
| 3 Construir o atendimento do cidadão | 6 a 8 h | Formulários, anexos, protocolo, lista, detalhe e complementação |
| 4 Construir a revisão individual | 4 a 6 h | Fila, evidências, editor, decisão e versão revisada |
| 5 Construir o dashboard | 5 a 7 h | Cinco tabelas e cinco gráficos com filtros |
| 6 Construir chat e relatórios | 4 a 6 h | Chat com fontes e relatório gerencial com revisão própria |
| 7 Concluir integração e verificar os fluxos | 5 a 7 h | Cenários reais de ponta a ponta, permissões e falhas |
| 8 Preparar a entrega | 2 a 3 h | Instruções, evidências e roteiro de demonstração |

A integração ocorre conforme cada API estiver disponível. A etapa 7 concentra a verificação do conjunto, e não o primeiro contato entre frontend e backend.

## Etapa 1 Definir contrato com o Python

**Combinar com o responsável pelo backend:**

- URL da API e forma de executar o servidor localmente.
- Como o navegador autentica, verifica a sessão e encerra o acesso.
- Quais perfis podem executar cada ação e quais registros cada perfil pode acessar.
- Códigos dos serviços SED01 a SED10 e nomes dos campos.
- Esquemas de solicitação, anexos, fontes, análise individual, revisão, indicadores e relatório.
- Estados do atendimento, decisões de revisão e formato dos erros por campo.
- Tipos de áudio suportados, tamanho e quantidade de arquivos e limites totais de envio.
- Como consultar processamento e retomar uma tentativa sem criar pedidos duplicados.
- Critério de confirmação de envio de solicitação e conclusão do lote de anexos.

**Endereços propostos para revisão pelo grupo:**

| Operação | Endpoint proposto | Resposta ou comportamento esperado |
|---|---|---|
| Entrar | POST /api/auth/login | Identificação da sessão conforme mecanismo escolhido |
| Consultar sessão | GET /api/auth/me | Usuário, perfis e permissões |
| Sair | POST /api/auth/logout | Encerramento/invalidação da sessão |
| Listar serviços | GET /api/servicos | Campos, condições, orientações e fontes por serviço |
| Buscar escolas | GET /api/escolas | Resultados e data de referência da base |
| Criar pedido | POST /api/solicitacoes | ID, protocolo, situação e confirmação de recebimento |
| Enviar anexos | POST /api/solicitacoes/{id}/anexos | Envio multipart, IDs dos arquivos e resultado da validação técnica |
| Concluir envio | POST /api/solicitacoes/{id}/envio | Enfileirar processamento após o lote; não disparar análise definitiva a cada arquivo isolado |
| Listar pedidos | GET /api/solicitacoes | Somente registros autorizados, com paginação e filtros |
| Consultar pedido | GET /api/solicitacoes/{id} | Visão conforme perfil, situação, histórico e fontes autorizadas |
| Complementar | POST /api/solicitacoes/{id}/complementacoes | Texto/anexos associados e retorno ao processamento após confirmação do envio |
| Listar fila de revisão | GET /api/revisoes | Itens autorizados para a equipe |
| Registrar revisão | POST /api/solicitacoes/{id}/revisoes | Decisão, justificativa, versão e identidade obtida da sessão |
| Conversar | POST /api/chat/mensagens | Resposta, fontes e eventual encaminhamento; sem decisão individual não aprovada |
| Consultar indicadores | GET /api/indicadores | Dados calculados, filtros, bases de cálculo e versão |
| Gerar relatório | POST /api/relatorios | ID e estado de geração, associados aos indicadores utilizados |
| Consultar relatório | GET /api/relatorios/{id} | Minuta, fontes, filtros, versão e situação da revisão |
| Revisar relatório | POST /api/relatorios/{id}/revisoes | Decisão gerencial independente da individual |

Os endpoints podem ser agrupados de outra forma. O importante é manter o formato acordado e o controle de acesso. O backend não deve retornar ao cidadão minutas ou dados internos e esperar que o JavaScript os esconda.

**Critério para concluir:** exemplos de sucesso, validação, acesso negado, conflito de versão e falha de processamento disponíveis ao responsável web. Se houver mudanças, registrar o novo contrato antes de ajustar várias telas.

## Etapa 2 Construir a base visual

**Páginas propostas:**

| Arquivo sugerido | Finalidade |
|---|---|
| index.html | Catálogo e orientações públicas |
| login.html | Acesso por contas do protótipo |
| escolas.html | Busca de escolas |
| nova-solicitacao.html | Formulário reutilizável dos serviços |
| minhas-solicitacoes.html | Lista do cidadão |
| solicitacao.html | Detalhe, histórico, anexos e complementação |
| chat.html | Atendimento conversacional |
| revisoes.html | Fila do revisor |
| revisar-solicitacao.html | Análise e decisão individual |
| dashboard.html | Cinco tabelas e cinco gráficos |
| relatorios.html | Geração e lista de relatórios |
| revisar-relatorio.html | Visualização, edição e decisão gerencial |

Páginas podem ser reunidas em abas ou componentes. A contagem de arquivos não é um requisito do projeto. Não é necessário construir cadastro público de contas; para a demonstração, contas fictícias preparadas pelo grupo podem atender ao acesso por perfil.

**Organização proposta:** pasta frontend com páginas; assets/css para estilos; assets/js para módulos; mocks para exemplos fictícios de respostas. Um módulo api.js centraliza a comunicação, auth.js trata a sessão e módulos de página cuidam dos comportamentos específicos. Os exemplos locais não devem ser confundidos com persistência ou integração concluída.

**Componentes compartilhados:** cabeçalho, navegação, campos, lista de anexos, mensagens por campo, indicador de situação, tabela paginada, diálogo de decisão, lista de fontes e mensagens de carregamento, erro e vazio.

**Critério para concluir:** navegação por teclado, layout utilizável em celular e computador, rótulos associados aos campos, foco visível e situações apresentadas por texto além da cor. Nenhuma chave de API ou credencial de banco entra no navegador.

## Etapa 3 Construir o atendimento do cidadão

1. Carregar catálogo e configuração dos serviços.
2. Reutilizar o formulário com campos condicionais das fichas.
3. Distinguir dúvida, registro de pedido e conferência documental.
4. Mostrar anexos com nome, tipo, tamanho e situação do envio.
5. Aceitar os formatos do projeto: texto, áudio, PDF textual/digitalizado, DOCX, JSON, XLSX e CSV; alinhar as extensões de áudio e os limites com o Python.
6. Exibir erros de formato, tamanho e leitura; permitir substituição sem perder todo o formulário.
7. Mostrar confirmação do servidor e protocolo; impedir envio duplo na interface e combinar proteção contra repetição no backend.
8. Listar pedidos com filtros e abrir detalhes.
9. Mostrar pendências e permitir complementação vinculada ao mesmo protocolo.
10. Consultar o estado do processamento sem travar a tela; parar consultas automáticas ao sair da página ou ao terminar o processamento.
11. Exibir a resposta individual somente quando a API indicar a versão liberada.

**Estados mínimos da solicitação:** recebida, em processamento, aguardando revisão, aprovada e respondida; alternativas: aguardando complementação, erro de processamento, reprovada ou em correção. O backend determina as transições e mantém o histórico. Aprovação da minuta não significa efetivação do serviço escolar.

**Critério para concluir:** abrir um pedido, anexar documentos, receber protocolo, acompanhar mudanças e complementar. Recarregar a página deve recuperar o registro no servidor, sem depender apenas da memória do navegador.

## Etapa 4 Construir a revisão individual

**Mostrar ao revisor:** pedido, documentos autorizados, dados extraídos, verificações, pendências, fontes, resultado proposto, minuta, versão e histórico. O dicionário interno deve ser representado de forma legível; não é necessário expor JSON bruto como interface principal.

**Ações:** editar minuta, aprovar, reprovar/devolver para correção e solicitar complementação. Registrar justificativa conforme a ação. Informar sucesso apenas após confirmação do backend.

**Versões:** enviar a versão analisada na decisão. Se outra pessoa alterar o pedido, o servidor deve recusar a decisão desatualizada; a tela informa o conflito e oferece atualização. Alterar texto já aprovado exige nova aprovação.

**Critério para concluir:** cidadão não acessa esta tela nem os endpoints de revisão; minuta reprovada não é publicada; somente a versão aprovada é entregue. As tentativas por URL direta também devem ser bloqueadas pelo servidor.

## Etapa 5 Construir o dashboard

RF07 exige cinco tabelas e cinco gráficos, filtros de período, categoria e situação, além de quantidades, pendências, aprovações, reprovações e tempos.

| Conjunto | Tabela proposta | Gráfico proposto |
|---|---|---|
| 1 Volume | Solicitações por dia ou semana | Linha da evolução de volume |
| 2 Serviço | Quantidade e percentual por SED01 a SED10 | Barras por serviço |
| 3 Situação | Quantidade por estado, incluindo pendências, aprovação e reprovação | Barras por situação |
| 4 Tempo | Tempo médio até resposta e quantidade de pedidos usados por serviço | Barras de tempo médio por serviço |
| 5 Encaminhamento | Pedidos encaminhados excepcionalmente e taxa por serviço | Barras de taxa de encaminhamento por serviço |

**Indicadores adicionais em cartões:** total recebido; aguardando complementação; aprovado; reprovado/em correção; taxa de atendimento concluído; nota média de satisfação e quantidade de avaliações. Se satisfação for adotada, combinar coleta e endpoint com o backend.

**Definições propostas para alinhar com quem calcula:**

- Período seleciona pedidos pela data de abertura; a API informa a data da fotografia dos dados. Tabelas e gráficos usam o mesmo conjunto filtrado.
- Total recebido conta protocolos únicos, sem contar reprocessamento como novo pedido.
- Distribuição por situação usa o estado atual de cada protocolo na fotografia. Devoluções anteriores permanecem no histórico, sem duplicar a contagem atual.
- Atendimento concluído é pedido com resposta aprovada disponibilizada; sua taxa divide esses pedidos pelo total de protocolos do conjunto selecionado. Não equivale a matrícula ou transferência efetivada.
- Tempo médio considera abertura até disponibilização da resposta, entre pedidos respondidos do conjunto; informar quantidade utilizada e excluir os ainda abertos do denominador, sem tratá-los como zero.
- Encaminhamento excepcional conta pedidos enviados por falta de evidência, conflito ou necessidade especializada. A revisão humana obrigatória de toda minuta é uma etapa diferente.
- Satisfação considera somente avaliações recebidas, com escala e número de respondentes. Sem avaliações, mostrar sem dados, não zero.

**Dependência:** cálculos vêm do Python/SQL; o modelo de linguagem não inventa valores. A API precisa informar denominadores, ausências, unidade e versão dos dados. O frontend pode usar canvas ou SVG com JS, acompanhado das tabelas e de texto acessível.

**Critério para concluir:** cinco tabelas e cinco gráficos funcionam com os três filtros; carregamento, ausência de dados e falha são distintos; os números coincidem com o conjunto de dados de teste do grupo.

## Etapa 6 Construir chat e relatórios

**Chat:** identificar o assistente virtual; enviar texto e anexos conforme o contrato; apresentar fontes e solicitações de complementação; mostrar andamento apenas de registros autorizados; informar limitação e encaminhamento. Renderizar texto e fontes sem executar HTML, scripts ou instruções contidas nos documentos. Decisões individuais ainda não aprovadas permanecem restritas.

**Relatório:** permitir geração sob demanda a partir dos filtros; mostrar estado de geração, período, indicadores, versão dos dados, minuta e fontes. Disponibilizar os gráficos e tabelas correspondentes à versão dos indicadores usada na minuta, para que a revisão possa conferir os números mesmo se o dashboard atual mudar. O gestor pode editar, aprovar, reprovar e solicitar correção. Decisão e versão são registradas no backend.

**Critério para concluir:** chat responde com fontes ou encaminha quando não há evidência. Relatório pode ser gerado e revisado sem aprovar automaticamente nenhum pedido individual. Relatório reprovado não é publicado; alteração de versão exige nova revisão.

## Etapa 7 Concluir integração e verificar os fluxos

Executar os cenários com API real e contas fictícias. Preparar evidências com o responsável pelo backend; a interface sozinha não comprova autorização, persistência ou aprovação obrigatória.

| Cenário | Resultado esperado |
|---|---|
| Pedido completo | Protocolo, processamento, revisão e resposta aprovada |
| Pedido incompleto | Pendências específicas, complementação no mesmo pedido e novo processamento |
| Arquivo inválido ou ilegível | Erro no arquivo, possibilidade de substituir e preservação do restante |
| Cada formato exigido | Envio e retorno de processamento do formato correspondente, incluindo áudio e PDF digitalizado |
| Duplo clique ou reenvio após falha | Pedido não duplicado; confirmação do protocolo existente quando aplicável |
| IA sem fonte ou fontes conflitantes | Limitação explícita e encaminhamento humano |
| Reprovação da minuta | Sem entrega ao cidadão; fluxo de correção disponível |
| Edição após aprovação | Nova versão exige nova revisão |
| Dois cidadãos | Cada conta acessa apenas seus pedidos e anexos, inclusive por URL direta |
| Cidadão tentando revisar | API recusa a operação e a tela trata o acesso negado |
| Dois revisores alterando a versão | Decisão desatualizada é recusada e dados podem ser atualizados |
| Falha de processamento | Pedido preservado, estado de erro e retomada controlada |
| Dashboard filtrado | Cinco tabelas e gráficos consistentes, com bases de cálculo |
| Aprovação do relatório | Não aprova pedidos individuais |
| Reinício do servidor e recarga | Pedidos, revisões e respostas permanecem disponíveis |
| Navegação por teclado e celular | Formulários, diálogos, tabelas e mensagens utilizáveis |

Os cenários compõem a matriz de testes e as evidências exigidas pelo enunciado. Registrar execução, resultado esperado, resultado observado e evidência; não marcar como aprovado apenas porque existe um botão.

## Etapa 8 Preparar a entrega

- Código das telas e módulos JS organizados, sem segredos.
- Instruções no README para executar o frontend com o servidor HTTP e a API escolhidos; não depender de abrir os HTML por file://.
- Configuração de endereço da API e instruções de sessão, sem credenciais reais.
- Contas e dados fictícios preparados pelo grupo para cidadão, revisor e gestor.
- Documentação do contrato de integração e dos pontos ainda não implementados.
- Matriz de cenários executados e capturas/evidências dos resultados.
- Roteiro de demonstração: abrir pedido, acompanhar, complementar quando necessário, revisar, entregar resposta, consultar dashboard e revisar relatório.
- Fichas atualizadas com as regras efetivamente adotadas.

**Critério de entrega da parte web:** fluxos principais executam com o backend real; cinco tabelas e cinco gráficos usam registros processados; cidadão recebe apenas resposta individual aprovada; permissões funcionam no servidor; instruções permitem reproduzir a demonstração.

## Dependências que o grupo precisa entregar

| Responsável a combinar | Entrega necessária | O que o responsável web pode fazer enquanto aguarda |
|---|---|---|
| Backend Python | API, autenticação, autorização, estados, versões e tratamento de erros | Componentes e páginas usando exemplos do contrato |
| SQL e armazenamento | Persistência de registros, revisões, histórico e arquivos originais | Listas e detalhes com registros fictícios |
| IA e processamento | Extração, OCR, transcrição, validação, RAG e agente | Estados de processamento e apresentação de resultados |
| Acervo e domínio | Fontes autorizadas, regras por ano e serviço, contatos e dados de escolas | Catálogo e formulários configuráveis com pendências identificadas |
| Indicadores | Agregações, denominadores, versão e dados de conferência | Estrutura das cinco tabelas e gráficos |

Definir os nomes das pessoas para esses papéis antes de integrar. O mesmo integrante pode acumular entregas; nenhuma pessoa precisa implementar todos os componentes para que a divisão funcione.

## Fonte dos requisitos gerais

[Projeto final fornecido pelo usuário](</home/ficdevia-02-tarde/Downloads/1 - projeto_final.pdf>): RF01 a RF12, controle de estados, requisitos não funcionais e entregáveis. As fichas ligam os detalhes educacionais às fontes locais.

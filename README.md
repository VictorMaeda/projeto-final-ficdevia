# SEDUC Atende

Versão preliminar local do portal de atendimento educacional do projeto final, integrada à base de engenharia de dados do grupo. As telas usam HTML, CSS e JavaScript puro e são atendidas por uma API em Python. O fluxo permite abrir uma solicitação, anexar documentos fictícios, acompanhar pendências, revisar uma minuta e disponibilizar a resposta aprovada. A gestão consulta cinco tabelas, cinco gráficos e relatórios com revisão independente.

## Executar

Use **Python 3.12.16**, a versão validada para o grupo e fixada em .python-version. O pyproject.toml declara o mínimo de Python 3.12; para reproduzir o ambiente do projeto, utilize a versão fixada. Esta versão não exige Node, chave de IA nem configuração de banco para executar a demonstração.

Prepare o ambiente uma vez:

```bash
uv sync --locked
```

O uv utiliza a versão fixada e cria ou sincroniza a pasta .venv. O arquivo uv.lock registra as versões das dependências para toda a equipe. O SQLAlchemy validado neste ambiente é **2.1.10**. O pip também faz parte do ambiente de desenvolvimento.

Se preferir trabalhar com o ambiente ativado, no Linux ou macOS:

```bash
source .venv/bin/activate
python --version
python -m pip show sqlalchemy
python run.py
```

No PowerShell do Windows, a ativação é .venv\\Scripts\\Activate.ps1. Para sair do ambiente ativado, execute deactivate.

Na pasta do projeto, execute:

```bash
uv run python run.py
```

Abra [http://127.0.0.1:8000](http://127.0.0.1:8000). O servidor deve permanecer em execução enquanto o portal é usado. Use Ctrl+C no terminal para encerrar. Não abra o HTML diretamente por file://, pois as telas precisam da API.

Para outra porta:

```bash
uv run python run.py --port 8001
```

O acesso fica restrito ao computador local por padrão. Não use as contas de demonstração como autenticação de produção.

## Ambiente Python e dependências

| Arquivo ou pasta | Responsabilidade |
|---|---|
| .python-version | Seleciona Python 3.12.16 para os comandos do uv |
| pyproject.toml | Declara as dependências da aplicação e do desenvolvimento |
| uv.lock | Registra as versões resolvidas e deve acompanhar o código no Git |
| requirements.txt | Permite instalar a aplicação com pip em ambiente virtual |
| .venv/ | Guarda o interpretador e os pacotes instalados; fica fora do Git |
| .vscode/settings.json | Aponta o editor para .venv e configura a descoberta de testes |

Para adicionar dependências ao projeto e atualizar o lockfile, use uv add nome-do-pacote. Para ferramentas de desenvolvimento, use uv add --dev nome-do-pacote. O SQLAlchemy já está declarado nas dependências e instalado no ambiente.

Como alternativa ao uv, com Python 3.12.16 instalado, crie o ambiente e instale a aplicação:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python run.py
```

O caminho via pip usa os intervalos de versão do pyproject.toml; a reprodução das versões exatas é feita com uv sync --locked. A instalação alternativa acima cobre a aplicação; o grupo de ferramentas de desenvolvimento é instalado pelo uv sync padrão.

No VS Code, abra a pasta do projeto. A configuração compartilhada aponta para .venv. Se o editor já tiver outro interpretador selecionado, use Ctrl+Shift+P, execute Python: Select Interpreter e escolha .venv/bin/python no Linux/macOS ou .venv\\Scripts\\python.exe no Windows. Abra um terminal novo após a seleção.

Se aparecer ModuleNotFoundError para sqlalchemy, confira o interpretador ativo:

```bash
python -c "import sys; print(sys.executable)"
python -c "import sqlalchemy; print(sqlalchemy.__version__)"
```

O primeiro comando deve apontar para .venv. Para conferir o ambiente sem depender da ativação do terminal, use uv run python no lugar de python.

Referências: [seleção de Python no uv](https://docs.astral.sh/uv/concepts/python-versions/), [sincronização de dependências](https://docs.astral.sh/uv/concepts/projects/sync/) e [interpretador do VS Code](https://code.visualstudio.com/docs/python/settings-reference).

## Contas fictícias

Todas as contas usam a senha **demo123**. O botão de entrada permite escolher cidadão, revisor e gestor sem digitar as credenciais. Para os outros perfis, preencha o formulário de acesso.

| Perfil | E-mail | Permissões na prévia |
|---|---|---|
| Ana Oliveira, cidadão | ana@demo.local | Seus pedidos, anexos, complementações, chat e avaliações |
| Bruno Santos, outro cidadão | bruno@demo.local | Seus próprios pedidos; útil para conferir isolamento entre contas |
| Clara Mendes, revisor | revisor@demo.local | Pedidos, fila, minutas e decisões individuais da equipe de demonstração |
| Rafael Costa, gestor | gestor@demo.local | Indicadores agregados e revisão de relatórios; sem acesso a pedidos individuais |
| Administrador técnico | admin@demo.local | Referências e navegação pública; sem decisão administrativa |

Os usuários e papéis são fixos nesta versão. Não existe cadastro público nem gestão de usuários implementada.

## O que está funcional

- Catálogo dos dez serviços e formulários condicionais baseados nas fichas.
- Na abertura de uma solicitação, dez exemplos fictícios (um por serviço) preenchem finalidade, estudante, vínculo, campos e descrição, com anexos de teste nos casos de certificado e conferência de documentos. Selecionar um exemplo não envia o pedido; é possível editar, preencher novamente ou limpar o formulário antes do envio.
- Envio de arquivos PDF, DOCX, JSON, XLSX, CSV, texto e áudio nos formatos configurados.
- Validação de campos, extensão, tamanho, cabeçalho PDF, estrutura ZIP de DOCX/XLSX e sintaxe JSON. Isso não equivale a extração ou validação de autenticidade.
- Limites da prévia: até dez anexos por pedido, dez MB por arquivo e 25 MB no corpo da requisição. A interface limita a soma a 24 MB para reservar espaço ao multipart.
- Protocolo, acompanhamento, histórico e complementação.
- Revisão humana com edição, justificativa, aprovação, devolução e solicitação de complementação.
- Versões: uma decisão desatualizada é recusada; reabrir uma resposta exige nova revisão e suspende a disponibilização anterior.
- Aprovação individual libera a versão correspondente para a conta proprietária do pedido.
- Cinco tabelas e cinco gráficos de indicadores calculados pelo Python, com filtros de período, serviço e situação. As tabelas podem ser expandidas abaixo dos gráficos.
- Exportação CSV da distribuição por serviço do recorte selecionado.
- Geração de relatório demonstrativo por código e revisão gerencial com fotografia dos cinco conjuntos de indicadores. A versão aprovada pode ser baixada em texto.
- Avaliação de atendimento respondido, com nota de um a cinco.
- Chat demonstrativo com orientações preparadas e links das fontes; consulta de situação de protocolos autorizados.
- Busca com seis escolas explicitamente fictícias, para demonstrar filtros.
- Acesso aos documentos locais de referência; anexos pessoais são acessíveis apenas pela API com autorização.
- Layout responsivo, rótulos de campos, foco visível, estados por texto, navegação por teclado e mensagens de carregamento/erro.

## Integração com a estrutura do grupo

A branch integra a versão 14aa57c de leonardo-ramos, que já incorpora a reorganização de pastas proposta por Victor. O código operacional compartilhado fica em backend/banco, backend/dominio, backend/esquemas e backend/servicos. O portal usa esses contratos diretamente, inclusive validação da resposta pública e controle de estados.

A pasta engenharia_dados concentra ingestão, extração multiformato, armazenamento Silo, catálogo e pipelines Hop/Spark. As configurações e repositórios dessa camada são separados dos modelos operacionais. A pasta superset contém a estrutura inicial de visualização; deploy reúne as configurações de containers e GCP.

O portal preserva as telas, os endpoints, os perfis e a paleta institucional. Seu armazenamento demonstrativo continua em JSON, enquanto a camada de dados disponibiliza os componentes SQL e os serviços de processamento. A ligação do portal a esses serviços será uma etapa própria; o merge não ativa containers, chamadas de IA nem recursos de nuvem.

A documentação de dados está em [Engenharia de dados](docs/engenharia-dados.md). O pacote completo mantém os extras extracao, dados e governanca no pyproject.toml. O ambiente básico do portal é preparado com uv sync --locked; os serviços e requisitos adicionais estão descritos no guia de dados.

## Armazenamento provisório e integração futura

A stack de dados traz PostgreSQL nas configurações Docker. O portal ainda não está conectado a essa stack, e a recuperação vetorial permanece uma integração futura. Para reproduzir a prévia, o repositório de demonstração salva os registros em **.local/demo.json**, com gravação atômica e exclusão mútua dentro do processo. Os arquivos originais enviados ficam em **.local/uploads**. Esses caminhos são ignorados pelo Git. Sessões ficam na memória e exigem novo login após reiniciar o servidor.

O JSON é uma solução provisória local de processo único, não o banco escolhido para o projeto. Não execute dois servidores apontando para a mesma pasta de dados. A substituição pelo repositório SQL deve preservar as regras de acesso, versões, transações e contrato HTTP. O banco vetorial entrará no fluxo de indexação e recuperação do acervo.

Para testar com outra pasta sem alterar a demonstração atual:

```bash
uv run python run.py --port 8001 --data-dir /tmp/seduc-teste
```

Uma pasta de dados nova recebe 36 pedidos fictícios. Para obter outra demonstração inicial, use uma pasta diferente. Encerrar e abrir usando a mesma pasta preserva pedidos, revisões, relatórios e anexos.

## O que ainda depende da integração do grupo

- Conexão do portal aos extratores, OCR e transcrição disponibilizados na camada de engenharia de dados.
- Embeddings, índice vetorial, recuperação RAG, modelo de linguagem e agente coordenador.
- Conexão do portal aos repositórios SQL, configuração de migrações e armazenamento definitivo de arquivos.
- Autenticação de produção, gestão real de usuários/equipes e configuração de implantação.
- Cadastro real de escolas e ofertas; consulta de vagas e integrações com sistemas da SEDUC.
- Validação do acervo, atualidade das normas, contatos e procedimentos ainda incompletos, especialmente declarações escolares.

O chat usa seleção de orientações por palavras-chave. A minuta individual utiliza as fichas; o relatório utiliza cálculos determinísticos. A interface identifica esse caráter demonstrativo. Nenhuma etapa desta versão afirma que executou IA, OCR ou emissão oficial. Documentos recebidos não são automaticamente autenticados. Os registros de auditoria da prévia cobrem ações da aplicação; os logs do agente e dos modelos dependem da integração futura.

## Organização

```text
run.py                       Entrada do servidor
backend/domain.py            Serviços, campos, fontes e dados fictícios
backend/repository.py        Repositório JSON provisório
backend/integracao_dados.py  Adaptador dos contratos compartilhados
backend/banco/               Modelos e repositórios operacionais SQL
backend/dominio/             Códigos de serviços
backend/esquemas/            Contratos de dados e resposta pública
backend/servicos/            Controle de estados
engenharia_dados/            Ingestão, extração, catálogo, Silo e pipelines
deploy/                      Containers e infraestrutura
superset/                    Estrutura inicial de visualização
backend/server.py            API, autenticação demonstrativa e regras de acesso
frontend/index.html          Estrutura da interface
frontend/assets/css/         Estilos e adaptação a telas menores
frontend/assets/js/api.js    Comunicação centralizada com o Python
frontend/assets/js/app.js    Telas e comportamentos
documentos/                  Acervo fornecido pelo grupo
docs/                        Fichas, roadmap e contrato implementado
tests/                       Testes de API, permissões e estados
testes/                      Testes de integração com a engenharia de dados
```

## Verificar

```bash
uv run pytest
```

A suíte executa os testes web e os testes de integração com os contratos e repositórios do grupo. Os testes usam um servidor e uma pasta temporários; não modificam os dados da demonstração usada no navegador. Eles verificam isolamento entre usuários, autorização, bloqueio de minutas, decisões por versão, arquivos, relatórios e persistência.

## Demonstração sugerida

1. Entre como cidadão e abra um pedido com dados fictícios.
2. Confira o protocolo, a situação e o histórico.
3. Troque para revisor, localize o protocolo e solicite complementação ou revise a minuta.
4. Se houver pendência, volte à conta proprietária do pedido e complemente.
5. Como revisor, edite a minuta e selecione Aprovar e disponibilizar.
6. Como cidadão, consulte a resposta liberada e registre uma avaliação.
7. Entre como gestor, aplique filtros, consulte as cinco tabelas/gráficos e gere um relatório.
8. Revise o relatório e baixe a versão aprovada. Isso não aprova solicitações individuais.
9. Encerre e reinicie o servidor para conferir a preservação dos registros; faça login novamente.

Documentação: [fichas dos serviços](docs/fichas-servicos.md), [roadmap web](docs/roadmap-web.md) e [contrato da API preliminar](docs/api-preliminar.md).

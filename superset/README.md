# Superset do gestor na GCP

O pipeline publica o dashboard de atendimento a partir dos YAMLs em `superset/assets/`. Os metadados do Superset ficam em um volume PostgreSQL próprio. A conexão de análise usa `seduc_dados` com uma conta de leitura. Os gráficos consultam `public.vw_indicadores_base` e, para o tempo de resolução, `public.historico_estados`.

## Atualizar o dashboard versionado

1. Exporte o dashboard no Superset, incluindo gráficos e dataset, como ZIP.
2. Na raiz do repositório, execute `python -m pip install PyYAML==6.0.2`, `python superset/scripts/export_assets.py caminho-do-export.zip` e `python superset/scripts/validate_assets.py`.
3. Revise os YAMLs no diff e preserve seus UUIDs. O exportador remove os dados da conexão e o deploy injeta a URI de cada ambiente. Guarde o ZIP bruto fora do Git.

## Preparar a VM e o GitHub

- Na VM Core, instale `deploy/gcp/superset.env.example` como `/etc/seduc/superset.env` com permissões restritas, preenchendo as chaves, o e-mail administrativo, as senhas e a origem pública HTTPS. A rede externa do Compose deve ser a do PostgreSQL e do Caddy Core. A conta analítica precisa de `SELECT` nas duas estruturas usadas pelo painel. Para produção, mantenha backups do volume de metadados.
- No Caddy Core, aplique o bloco de `deploy/caddy/Caddyfile.superset` no arquivo de configuração mantido pelo deploy Core, com DNS e domínio iguais a `SUPERSET_PUBLIC_ORIGIN`. Valide e recarregue o Caddy. O Compose existente continua responsável pelas portas 80 e 443. O Superset publica sua porta de diagnóstico só no loopback e o Caddy acessa `superset:8088` pela rede Docker.
- No Google Cloud, configure Workload Identity Federation para o repositório e a branch `dev`, com uma conta de serviço que possa abrir o túnel IAP e autenticar na VM Core por SSH. O usuário remoto precisa executar Docker por `sudo -n` para esse deploy. No GitHub, crie o ambiente `superset-production`, restrito à `dev`, com `GCP_WORKLOAD_IDENTITY_PROVIDER`, `GCP_SUPERSET_SERVICE_ACCOUNT`, `GCP_PROJECT_ID`, `GCP_ZONE` e, se o nome padrão for diferente, `GCP_CORE_VM_NAME`.
- Para a primeira publicação, proteja o ambiente com aprovação manual. Se o workflow já estiver na branch padrão, execute **Superset CI/CD** selecionando `dev`. Enquanto a branch padrão não contiver o workflow, habilite a variável de repositório `SUPERSET_AUTO_DEPLOY=true` e faça merge de uma alteração coberta pelo filtro de caminhos em `dev`. Abra `https://<domínio-do-superset>/seduc/painel`, faça login e confira os três gráficos com uma conta de gestor. Use permissões de dashboard ou dataset do Superset para atribuir acesso aos gestores.

## O que o deploy faz

O GitHub valida os assets, o Compose e a imagem. A VM recebe somente arquivos daquele commit, inicializa metadados, importa por UUID, habilita a incorporação para o próprio domínio e testa as três consultas. O script conserva a última versão executada para restaurar a imagem e seus assets se uma publicação falhar. Atualizações da versão do Superset exigem backup dos metadados antes de migrar seu esquema.

O HTML de produção está em `superset/web`. O Superset protege a emissão de tokens com login e acesso ao dashboard. Para incorporar em outro domínio no futuro, use a autenticação do frontend e obtenha o token no backend, com a origem explicitamente autorizada no Superset. A página em `superset/gestor-local/web` permanece disponível para demonstração via Go Live.

## Painéis locais da SEDUC

1. Em `superset/gestor-local`, copie `.env.local.example` para `.env.local` se o arquivo ainda não existir. Preencha as chaves do Superset e os dados da conexão PostgreSQL usada no DBeaver. Use uma conta com `USAGE` em `analytics_gold` e acesso de leitura às tabelas abaixo e às duas fontes de atendimento descritas acima. A conexão do Superset solicita transações somente leitura.
2. Execute `docker compose up -d --wait` em `superset/gestor-local`. O contêiner inicializa os metadados e a conta administrativa em seu próprio volume. Execute `python bootstrap.py` para cadastrar ou atualizar os três painéis.
3. Sirva a pasta `superset/gestor-local/web` pelo Live Server do VS Code, na origem `http://127.0.0.1:5500`. A [página do gestor](http://127.0.0.1:5500/index.html) abre o Censo Escolar e dá acesso ao Ideb e ao painel de atendimento.
4. Execute `python verificar.py` para testar a incorporação e consultar os gráficos dos três painéis com tokens de convidado e sem cookies de sessão. A autenticação administrativa do script serve para localizar os painéis e seus gráficos.

O acesso anônimo é oferecido na página do gestor local. O Superset emite tokens curtos vinculados a cada painel publicado, com incorporação permitida na origem do Live Server.

Para incorporar o painel hospedado nessa mesma página, o domínio do Superset precisa responder em HTTPS, aceitar a origem do Live Server nas configurações do painel e permiti-la em `frame-ancestors`. A emissão dos tokens de convidado deve ocorrer no servidor, vinculada ao UUID de incorporação do painel hospedado. O deploy da GCP configura a página de atendimento no próprio domínio do Superset. [Documentação de incorporação do Apache Superset](https://superset.apache.org/user-docs/using-superset/embedding/).

| Painel | Fonte | Recorte |
| --- | --- | --- |
| Censo Escolar | `analytics_gold.fato_censo_escolar_mt` e `analytics_gold.dim_escola_mt` | Rede estadual por ano e município. A tabela fato tem uma linha por escola e ano. A soma de docentes representa vínculos com escolas. |
| Ideb | `analytics_gold.fato_ideb_escola_mt` | Resultados das escolas estaduais por edição, etapa e município. Notas e metas ausentes ficam nulas. As contagens dos gráficos são de registros por escola, edição e etapa. |
| Atendimento | `public.vw_indicadores_base` e `public.historico_estados` | Volume mensal e anual pela data de recebimento em Cuiabá, situação, serviço e tempo de resolução. |

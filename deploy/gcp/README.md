# Deploy do Ecossistema de Dados no GCP (Compute Engine + GitHub Actions + Apache Hop UI)

Este guia descreve como provisionar a VM no **Google Cloud Platform (GCP)**, ativar o deploy contínuo a cada `git push` na branch `main` e acessar o **Apache Hop UI** para orquestrar os pipelines.

---

## 1. Criar a VM no GCP (baixo custo)

Execute no seu terminal local com o `gcloud` autenticado:

```bash
export GCP_PROJECT_ID="PROJECT_ID"
export GCP_ZONE="us-central1-a"        # ou southamerica-east1-a (menor latencia, ~35% mais caro)
export GCP_VM_NAME="seduc-dados-vm"

gcloud config set project "$GCP_PROJECT_ID"
gcloud services enable compute.googleapis.com iap.googleapis.com

# VM padrao (8-16 GB RAM recomendada para rodar Core + Spark + Hop Web juntos)
# Para economizar ~65%, adicione: --provisioning-model=SPOT --instance-termination-action=STOP
gcloud compute instances create "$GCP_VM_NAME" \
  --zone="$GCP_ZONE" \
  --machine-type=e2-standard-4 \
  --image-family=ubuntu-2404-lts-amd64 \
  --image-project=ubuntu-os-cloud \
  --boot-disk-size=50GB \
  --boot-disk-type=pd-balanced \
  --tags=iap-ssh
```

> **Dica de segurança:** O `deploy/docker-compose.dados.yml` vincula todas as portas em `127.0.0.1` (`BIND_HOST=127.0.0.1`). Não é necessário abrir portas `5432`, `8084` ou `8082` no firewall público do GCP.

---

## 2. Bootstrap inicial da VM

Acesse a VM via túnel IAP e execute o script de bootstrap:

```bash
gcloud compute ssh "$GCP_VM_NAME" --zone="$GCP_ZONE" --tunnel-through-iap
```

Dentro da VM:

```bash
curl -fsSL https://raw.githubusercontent.com/SEU_USUARIO/SEU_REPO/main/deploy/gcp/setup-vm.sh -o setup-vm.sh
sudo bash setup-vm.sh https://github.com/SEU_USUARIO/SEU_REPO.git main
```

Edite `/opt/seduc-dados/.env` com senhas fortes (`POSTGRES_PASSWORD` e `SILO_SECRET_KEY`) e faça a primeira subida:

```bash
cd /opt/seduc-dados
docker compose --env-file .env -f deploy/docker-compose.dados.yml up -d --build
```

---

## 3. Configurar Deploy Automático (GitHub Actions -> GCP)

O workflow [.github/workflows/deploy-gcp.yml](../../.github/workflows/deploy-gcp.yml) atualiza a VM automaticamente a cada `push` na branch `main`.

### Criar Service Account no GCP

```bash
export SA_NAME="github-deploy-dados"
export SA_EMAIL="${SA_NAME}@${GCP_PROJECT_ID}.iam.gserviceaccount.com"

gcloud iam service-accounts create "$SA_NAME" \
  --display-name="GitHub Actions Deploy SEDUC Dados"

gcloud projects add-iam-policy-binding "$GCP_PROJECT_ID" \
  --member="serviceAccount:${SA_EMAIL}" \
  --role="roles/compute.instanceAdmin.v1"

gcloud projects add-iam-policy-binding "$GCP_PROJECT_ID" \
  --member="serviceAccount:${SA_EMAIL}" \
  --role="roles/iap.tunnelResourceAccessor"

gcloud projects add-iam-policy-binding "$GCP_PROJECT_ID" \
  --member="serviceAccount:${SA_EMAIL}" \
  --role="roles/iam.serviceAccountUser"

gcloud iam service-accounts keys create gcp-deploy-key.json \
  --iam-account="$SA_EMAIL"
```

### Cadastrar Secrets no GitHub

No repositório GitHub (**Settings → Secrets and variables → Actions → Repository secrets**), adicione:

| Secret | Valor |
| :--- | :--- |
| `GCP_SA_KEY` | Conteúdo completo do arquivo `gcp-deploy-key.json` (depois apague o arquivo local) |
| `GCP_PROJECT_ID` | ID do projeto GCP |
| `GCP_ZONE` | Zona da VM (ex.: `us-central1-a`) |
| `GCP_VM_NAME` | Nome da VM (ex.: `seduc-dados-vm`) |

> Se o repositório for **privado**, gere uma Deploy Key SSH na VM (`ssh-keygen -t ed25519`) e cadastre a chave pública em **GitHub → Settings → Deploy keys** para o `git pull` dentro da VM funcionar sem senha.

---

## 4. Acessar e Orquestrar pelo Apache Hop UI

Abra um túnel seguro do seu computador para a VM (mantendo esse terminal aberto):

```bash
gcloud compute ssh "$GCP_VM_NAME" --zone="$GCP_ZONE" --tunnel-through-iap \
  -- -N \
    -L 9000:127.0.0.1:9000 \
    -L 9001:127.0.0.1:9001
```

Depois acesse no navegador:

* **Apache Hop Web UI** em `https://hop.<domínio-dos-pipelines>` — abra o projeto `seduc-mt-dados` e execute o workflow `workflows/wf_ingestao_mestre.hwf` (ele orquestra preparação do ambiente, coletores, Spark Silver/Gold e validação Postgres).
* **Spark Master UI** em `https://spark.<domínio-dos-pipelines>`
* **Silo S3 Console**: `http://localhost:9001`

Com o túnel aberto, use `SILO_ENDPOINT=http://127.0.0.1:9000` para rodar o portal localmente com o Silo remoto.

### Configuração de segurança do deploy

- Configure `CADDY_BIND_HOST` na interface que atende o tráfego HTTPS. Mantenha `BIND_HOST` em loopback para o Core local. Quando os pipelines estiverem em outra VM, use o IP privado da VM Core e limite o acesso no firewall à VM de pipelines. Hop e Spark são publicados pelos domínios HTTPS do Caddy.
- Em produção, defina `AMBIENTE=producao`, `ATIVAR_CONTAS_DEMO=false`, `COOKIE_SEGURO=true`, credenciais próprias e `SILO_ENDPOINT` com a URL HTTPS da API S3, na porta ou domínio da API. O console web do Silo tem outra finalidade.
- Configure `PORTAL_ORIGIN` e a integração privada conforme o guia do Superset. Se precisar identificar os IPs de origem atrás do Caddy, restrinja `FORWARDED_ALLOW_IPS` aos proxies confiáveis. O contador de requisições é local a cada processo do portal. Use limite compartilhado no proxy ou gateway se houver réplicas.
- O portal transcreve áudio e executa OCR dos anexos do cidadão localmente. Provisione o modelo base do faster-whisper para o usuário do contêiner e mantenha Tesseract com o idioma português. `PERMITIR_TEXTO_CIDADAO_IA_EXTERNA` habilita texto livre em chat, extração de campos, busca individual e minuta. Mantenha o valor padrão `false` até haver autorização para o uso externo. O mascaramento por padrões cobre formatos reconhecíveis e não garante anonimização de texto livre.
- Para atualizar um volume de cache já criado pelo worker como root, conceda escrita no cache `/tmp/inep_2025` ao UID/GID 10001 antes de recriar o worker.

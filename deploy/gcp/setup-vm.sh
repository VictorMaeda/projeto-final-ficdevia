#!/usr/bin/env bash
# Script de bootstrap inicial da VM Ubuntu 24.04 no GCP Compute Engine
# Uso: sudo bash setup-vm.sh <URL_REPOSITORIO_GIT> [BRANCH]

set -euo pipefail

REPO_URL="${1:-}"
BRANCH="${2:-main}"
APP_DIR="/opt/seduc-dados"

if [[ -z "$REPO_URL" ]]; then
  echo "Uso: sudo bash $0 <URL_REPOSITORIO_GIT> [BRANCH]"
  exit 1
fi

echo "[1/5] Atualizando pacotes e instalando dependencias..."
apt-get update
apt-get install -y ca-certificates curl gnupg git

echo "[2/5] Instalando Docker Engine e Docker Compose plugin..."
if ! command -v docker >/dev/null 2>&1; then
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  chmod a+r /etc/apt/keyrings/docker.asc
  echo \
    "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu \
    $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | tee /etc/apt/sources.list.d/docker.list >/dev/null
  apt-get update
  apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi

echo "[3/5] Configurando swap de 4 GB (protecao para Spark/OpenMetadata/Hop)..."
if [[ ! -f /swapfile ]]; then
  fallocate -l 4G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

echo "[4/5] Clonando repositorio em $APP_DIR..."
if [[ ! -d "$APP_DIR/.git" ]]; then
  git clone --branch "$BRANCH" "$REPO_URL" "$APP_DIR"
fi

if [[ ! -f "$APP_DIR/.env" ]]; then
  cp "$APP_DIR/.env.example" "$APP_DIR/.env"
  echo "ATENCAO: Edite $APP_DIR/.env com senhas reais antes de subir a stack!"
fi

echo "[5/5] Ajustando permissoes para usuarios do grupo docker..."
for u in $(ls /home); do
  usermod -aG docker "$u" || true
done
chown -R root:docker "$APP_DIR"
chmod -R g+rwX "$APP_DIR"

echo "Bootstrap concluido. Proximo passo:"
echo "  1. Edite $APP_DIR/.env (troque POSTGRES_PASSWORD, SILO_SECRET_KEY, OPENMETADATA_ADMIN_PASSWORD)"
echo "  2. Rode: cd $APP_DIR && docker compose --env-file .env -f deploy/docker-compose.dados.yml up -d --build"

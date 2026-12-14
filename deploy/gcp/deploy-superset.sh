#!/usr/bin/env bash
set -Eeuo pipefail

revision=${1:?Informe o SHA da revisão}
bundle=${2:?Informe o caminho do pacote}
[[ $revision =~ ^[a-f0-9]{40}$ ]]
[[ $bundle =~ ^/tmp/seduc-superset-[0-9]+-[0-9]+\.tar\.gz$ && -f $bundle ]]

base=/opt/seduc-superset
export SUPERSET_ENV_FILE=/etc/seduc/superset.env
[[ -r $SUPERSET_ENV_FILE ]] || { echo "Falta $SUPERSET_ENV_FILE" >&2; exit 1; }
install -d -m 0755 "$base/releases"
exec 9>"$base/.deploy.lock"
flock 9

previous=$(readlink -f "$base/current" || true)
[[ -d $previous ]] || previous=''
staging=$(mktemp -d "$base/releases/$revision.XXXXXX")
tar --extract --gzip --file "$bundle" --directory "$staging" --no-same-owner --no-same-permissions
rm -- "$bundle"

stack() {
    local release=$1 tag=$2
    shift 2
    SUPERSET_IMAGE_TAG="$tag" docker compose --env-file "$SUPERSET_ENV_FILE" \
        -f "$release/deploy/docker-compose.superset.yml" "$@"
}

deploy_release() {
    local release=$1 tag=$2
    stack "$release" "$tag" up -d --wait metadata || return
    stack "$release" "$tag" run --rm --no-deps superset superset db upgrade || return
    stack "$release" "$tag" run --rm --no-deps superset superset init || return
    stack "$release" "$tag" run --rm --no-deps superset python /opt/seduc/scripts/init_metadata.py || return
    stack "$release" "$tag" run --rm --no-deps superset python /opt/seduc/scripts/import_assets.py || return
    stack "$release" "$tag" up -d --wait superset
}

# A tag inclui o diretório temporário para manter uma imagem anterior disponível
# mesmo quando a mesma revisão é publicada novamente.
tag=$(basename "$staging")
stack "$staging" "$tag" config --quiet
stack "$staging" "$tag" build --pull superset
if ! deploy_release "$staging" "$tag"; then
    echo 'Falha no deploy do Superset.' >&2
    if [[ -n $previous ]]; then
        echo 'Restaurando a imagem e os assets da última publicação bem-sucedida.' >&2
        deploy_release "$previous" "$(basename "$previous")" || echo 'Falha na restauração do Superset.' >&2
    fi
    exit 1
fi

ln -sfn "$staging" "$base/current"
echo "Superset publicado na revisão $revision"

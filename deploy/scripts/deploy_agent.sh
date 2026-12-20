#!/usr/bin/env bash
# Executed from the fetched revision by the deploy workflow, before checkout.
set -euo pipefail
revision=${1:?target commit required}
environment=${2:?target environment required}
export IMAGE_TAG=${3:?image tag required}
[[ $revision =~ ^[0-9a-f]{40}$ && $IMAGE_TAG =~ ^[[:alnum:]_][[:alnum:]_.-]{0,127}$ ]] || exit 2
[[ $environment == production || $environment == staging ]] || exit 2
deploy="deploy/backend/$environment"
vault="deploy/backend/config/vault/$environment.yaml"
for file in app/main.py database/alembic.ini "$deploy/docker-compose.yml" \
    "deploy/backend/config/environments/$environment.yaml" deploy/scripts/check_agent_image.sh; do
    git cat-file -e "$revision:$file" || { echo "Missing Agent layout file: $file" >&2; exit 1; }
done
if ! git diff --quiet -- || ! git diff --cached --quiet --; then
    echo "Refusing to switch a modified checkout." >&2
    exit 1
fi

# Discover sources without moving anything. A repeated migration keeps the new files.
settings="$deploy/.env"
origin_vault="$vault"
legacy=(deploy/compose/backend-host deploy/production)
if [[ $environment == production ]]; then
    for old in "${legacy[@]}"; do
        if [[ ! -f $settings && -f $old/.env ]]; then settings="$old/.env"; fi
    done
    for old in "${legacy[@]}" deploy; do
        if [[ ! -f $origin_vault && -f $old/config/vault/production.yaml ]]; then
            origin_vault="$old/config/vault/production.yaml"
        fi
    done
fi
[[ -f $settings && -f $origin_vault ]] || { echo "Missing host environment or vault." >&2; exit 1; }

image=$(git show "$revision:$deploy/docker-compose.yml" |
    docker compose --env-file "$settings" -f - config --images backend)
[[ $image == *":$IMAGE_TAG" && $image != *$'\n'* ]] || { echo "Unexpected image tag." >&2; exit 1; }
docker pull "$image"
# Verify and start the same immutable image even if the tag moves later.
digest=$(docker image inspect --format '{{index .RepoDigests 0}}' "$image")
[[ $digest =~ ^[[:alnum:]_./:-]+@sha256:[a-f0-9]{64}$ ]] || { echo "Missing image digest." >&2; exit 1; }
check=$(git show "$revision:deploy/scripts/check_agent_image.sh")
bash -c "$check" check_agent_image.sh "$digest" "$revision"

git checkout --detach "$revision"
if [[ $environment == production ]]; then
    mkdir -p "$(dirname "$vault")"
    if [[ $settings != "$deploy/.env" && ! -e $deploy/.env ]]; then mv -- "$settings" "$deploy/.env"; fi
    if [[ $origin_vault != "$vault" && ! -e $vault ]]; then mv -- "$origin_vault" "$vault"; fi
    for old in "${legacy[@]}"; do
        for folder in data logs downloads output; do
            if [[ -d $old/$folder && ! -e $deploy/$folder ]]; then
                mv -- "$old/$folder" "$deploy/$folder"
            fi
        done
    done
fi
cd "$deploy"
compose=(docker compose --env-file .env -f docker-compose.yml)
configured_image=$("${compose[@]}" config --images backend)
[[ "$configured_image" == "$image" ]] || exit 1
printf 'services:\n  backend:\n    image: %s\n' "$digest" |
    "${compose[@]}" -f - up -d --pull never --wait --remove-orphans
"${compose[@]}" exec -T backend python -m alembic -c database/alembic.ini upgrade head

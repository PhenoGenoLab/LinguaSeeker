#!/usr/bin/env bash
# ==============================================================================
# offline_deploy.sh — offline production deploy helpers (no Docker Hub).
#
# Subcommands:
#   config            upload compose + production YAML (never .env/vault by default)
#   image             build delta image from BASE_IMAGE, save, upload, load, retag latest
#   hotfix <paths...> upload changed files, docker cp + commit into server image, restart
#   up                compose up and wait for /health
#   graph             rebuild graph data (terminology seed + literature backfill)
#   verify            health + graph endpoint smoke check
#
# Environment:
#   SSH_HOST   ssh alias/host of the backend server          (default: npd)
#   DEPLOY_ROOT remote repo/deploy root                     (default: /nas/npd/lingua_seeker)
#   IMAGE      backend image repository                     (default: lanshi47/lingua-seeker-backend)
#   TAG        image tag for this build                     (default: UTC date +%Y%m%d-%H%M)
#   BASE_IMAGE local base image for delta builds            (default: $IMAGE:latest)
#   FORCE_ENV  1 = also upload deploy/backend/production/.env (default: 0)
#   DRY_RUN    1 = print commands only
#
# Examples:
#   ./deploy/scripts/offline_deploy.sh config
#   TAG=20261202 ./deploy/scripts/offline_deploy.sh image
#   ./deploy/scripts/offline_deploy.sh hotfix backend/src/dao/postgresql/graph_repository.py
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

SSH_HOST="${SSH_HOST:-npd}"
DEPLOY_ROOT="${DEPLOY_ROOT:-/nas/npd/lingua_seeker}"
IMAGE="${IMAGE:-lanshi47/lingua-seeker-backend}"
TAG="${TAG:-$(date -u +%Y%m%d-%H%M)}"
BASE_IMAGE="${BASE_IMAGE:-$IMAGE:latest}"
FORCE_ENV="${FORCE_ENV:-0}"
DRY_RUN="${DRY_RUN:-0}"

PROD_DIR="$DEPLOY_ROOT/deploy/backend/production"
STAGE_DIR="$DEPLOY_ROOT/images/hotfix"
REMOTE_ARCHIVE="$DEPLOY_ROOT/images/lingua-backend-$TAG.tar.gz"

say() { printf '\033[1;36m==>\033[0m %s\n' "$*"; }

run() {
    if [[ "$DRY_RUN" == "1" ]]; then printf '[dry-run] %s\n' "$*"; else "$@"; fi
}

# Run a single-line command on the server as the ssh user.
remote() {
    if [[ "$DRY_RUN" == "1" ]]; then printf '[dry-run] ssh %s: %s\n' "$SSH_HOST" "$1"
    else ssh "$SSH_HOST" "$1"; fi
}

# Run a script on the server as the ssh user (no sudo, no TTY needed).
remote_script() {
    if [[ "$DRY_RUN" == "1" ]]; then printf '[dry-run] ssh %s bash -s <<\n%s\n' "$SSH_HOST" "$1"
    else printf '%s\n' "$1" | ssh "$SSH_HOST" bash -s; fi
}

# Run a script with sudo. The script travels base64-encoded so the TTY stays
# free for sudo's password prompt (ssh -t allocates it; stdin is not the script).
remote_root_script() {
    if [[ "$DRY_RUN" == "1" ]]; then printf '[dry-run] sudo bash -s on %s <<\n%s\n' "$SSH_HOST" "$1"
    else
        local encoded
        encoded="$(printf '%s\n' "$1" | base64 | tr -d '\n')"
        ssh -t "$SSH_HOST" "echo $encoded | base64 -d | sudo bash -s"
    fi
}

require_file() {
    [[ -f "$REPO_ROOT/$1" ]] || { echo "ERROR: missing $1" >&2; exit 1; }
}

# ── config ────────────────────────────────────────────────────────────────
cmd_config() {
    local files=(
        deploy/backend/production/docker-compose.yml
        deploy/backend/config/environments/production.yaml
        deploy/backend/config/defaults/main.yaml
    )
    if [[ "$FORCE_ENV" == "1" ]]; then
        files+=(deploy/backend/production/.env)
        say "FORCE_ENV=1: uploading production/.env (overwrites server credentials)"
    else
        say "skipping production/.env and vault (server-authoritative secrets)"
    fi
    local f
    for f in "${files[@]}"; do require_file "$f"; done
    say "uploading config to $SSH_HOST:$DEPLOY_ROOT"
    run rsync -az --checksum --relative "${files[@]}" "$SSH_HOST:$DEPLOY_ROOT/"
}

# ── image (full offline delta build) ──────────────────────────────────────
cmd_image() {
    require_file backend/Dockerfile
    local dockerfile; dockerfile="$(mktemp)"
    cat > "$dockerfile" <<EOF
FROM $BASE_IMAGE
COPY --chown=deploy:deploy backend/ /app/backend/
COPY --chown=deploy:deploy database/ /app/database/
COPY --chown=deploy:deploy deploy/backend/config /app/deploy/backend/config
COPY --chown=deploy:deploy scripts/ /app/scripts/
RUN rm -rf /app/backend/src/dao/neo4j /app/backend/tests/dao/neo4j \\
 && chmod +x /app/backend/docker-entrypoint.sh
WORKDIR /app/backend
EOF
    say "building $IMAGE:$TAG from $BASE_IMAGE"
    run env DOCKER_BUILDKIT=1 docker build -f "$dockerfile" -t "$IMAGE:$TAG" -t "$IMAGE:latest" "$REPO_ROOT"
    rm -f "$dockerfile"
    say "smoke-testing image"
    run docker run --rm \
        -e ENVIRONMENT=production -e POSTGRES_PASSWORD=dummy -e REDIS_PASSWORD=dummy -e API_KEY=dummy \
        --entrypoint /bin/sh "$IMAGE:$TAG" -c \
        'test -x /app/backend/docker-entrypoint.sh && cd /app/database && /opt/venv/bin/alembic -c alembic.ini heads | grep -q head && echo IMAGE_OK'
    local archive="/tmp/lingua-backend-$TAG.tar.gz"
    say "saving image to $archive"
    run bash -c "docker save '$IMAGE:$TAG' '$IMAGE:latest' | gzip -1 > '$archive'"
    say "uploading archive (resumable)"
    run rsync -a --partial --inplace "$archive" "$SSH_HOST:$REMOTE_ARCHIVE"
    say "loading on server"
    remote_root_script "
set -euo pipefail
gunzip -c '$REMOTE_ARCHIVE' | docker load
docker tag '$IMAGE:$TAG' '$IMAGE:latest'
docker image inspect '$IMAGE:latest' --format 'loaded {{.Id}}'
"
    say "image deployed; run 'make deploy-restart' to restart the backend"
}

# ── hotfix (single-file incremental) ──────────────────────────────────────
cmd_hotfix() {
    [[ $# -gt 0 ]] || { echo "ERROR: pass changed files, e.g. hotfix backend/src/x.py" >&2; exit 2; }
    local paths=()
    local f
    for f in "$@"; do
        require_file "$f"
        case "$f" in
            backend/*|database/*|scripts/*|deploy/backend/config/*) paths+=("$f") ;;
            *) echo "ERROR: unsupported path (must be backend/, database/, scripts/, deploy/backend/config/): $f" >&2; exit 2 ;;
        esac
    done
    say "staging ${#paths[@]} file(s) on server"
    run rsync -az --relative "${paths[@]}" "$SSH_HOST:$STAGE_DIR/"

    local copies=""
    for f in "${paths[@]}"; do
        copies+="docker cp '$STAGE_DIR/$f' 'ls-inc:/app/$f' >/dev/null"$'\n'
    done

    remote_root_script "
set -euo pipefail
docker rm -f ls-inc >/dev/null 2>&1 || true
docker create --name ls-inc '$IMAGE:latest' >/dev/null
$copies
docker commit ls-inc '$IMAGE:$TAG' >/dev/null
docker rm ls-inc >/dev/null
docker tag '$IMAGE:$TAG' '$IMAGE:latest'
docker run --rm --entrypoint /bin/sh '$IMAGE:latest' -c 'test -x /app/backend/docker-entrypoint.sh'
echo hotfix-committed:$TAG
"
    say "restarting backend"
    cmd_up
}

# ── up ────────────────────────────────────────────────────────────────────
cmd_up() {
    remote_root_script "
set -euo pipefail
DC='docker compose'
docker compose version >/dev/null 2>&1 || DC='docker-compose'
cd '$PROD_DIR'
\$DC up -d --remove-orphans
sleep 8
\$DC ps
curl -fsS http://127.0.0.1:56978/health
echo
"
}

# ── graph ─────────────────────────────────────────────────────────────────
cmd_graph() {
    say "seeding terminology graph (foreground)"
    remote_root_script "
set -euo pipefail
DC='docker compose'
docker compose version >/dev/null 2>&1 || DC='docker-compose'
cd '$PROD_DIR'
\$DC exec -T backend /opt/venv/bin/python ../database/migration/seed_graph_terminology.py
"
    say "backfilling literature graph (background, log: deploy/backend/production/logs/graph_backfill.log)"
    remote_root_script "
set -euo pipefail
DC='docker compose'
docker compose version >/dev/null 2>&1 || DC='docker-compose'
cd '$PROD_DIR'
\$DC exec -T backend sh -c 'nohup /opt/venv/bin/python ../database/migration/backfill_graph_literature.py > /app/logs/graph_backfill.log 2>&1 &'
"
}

# ── verify ────────────────────────────────────────────────────────────────
cmd_verify() {
    say "local health"
    remote "curl -fsS http://127.0.0.1:56978/health && echo"
    say "public health"
    run curl -fsSk --max-time 20 https://genemed.tech/linguaseeker/health
    say "graph endpoint (MECP2)"
    remote_script "
set -euo pipefail
KEY=\$(grep -m1 '^api_key:' '$DEPLOY_ROOT/deploy/backend/config/vault/production.yaml' | sed 's/.*: *//; s/\"//g')
curl -fsS -m 30 -H \"X-API-Key: \$KEY\" 'http://127.0.0.1:56978/api/v1/graphrag/graph?gene_symbol=MECP2&hops=2&limit=120' \
  | python3 -c 'import json,sys; d=json.load(sys.stdin); print(\"graph nodes\", len(d.get(\"nodes\", [])), \"edges\", len(d.get(\"edges\", [])))'
"
}

usage() {
    sed -n '2,32p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
}

case "${1:-}" in
    config) shift; cmd_config "$@" ;;
    image)  shift; cmd_image "$@" ;;
    hotfix) shift; cmd_hotfix "$@" ;;
    up)     shift; cmd_up "$@" ;;
    graph)  shift; cmd_graph "$@" ;;
    verify) shift; cmd_verify "$@" ;;
    -h|--help|"") usage ;;
    *) echo "ERROR: unknown subcommand: $1" >&2; usage; exit 2 ;;
esac

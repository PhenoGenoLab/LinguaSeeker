#!/usr/bin/env bash
# ==============================================================================
# offline_deploy.sh — offline production deploy helpers (no Docker Hub).
#
# Subcommands:
#   config            upload compose + production YAML (never .env/vault by default)
#   image [paths...]  build, save and upload an offline image (no remote Docker)
#   hotfix <paths...> upload changed files to the server staging directory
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
#   ./deploy/scripts/offline_deploy.sh hotfix src/dao/postgresql/graph_repository.py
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
    require_file Dockerfile
    local f
    for f in "$@"; do
        if [[ ! "$f" =~ ^src/([a-zA-Z0-9_-]+/)*[a-zA-Z0-9_.-]+$ || "$f" == */.* ]]; then
            echo "ERROR: scoped image paths must be source files under src/: $f" >&2
            return 2
        fi
        require_file "$f"
    done
    # A delta keeps its base layers. An old checkout may include local config.
    run bash "$SCRIPT_DIR/check_agent_image.sh" "$BASE_IMAGE"
    local dockerfile; dockerfile="$(mktemp)"
    {
        printf 'FROM %s\n' "$BASE_IMAGE"
        # A delta contains files from multiple revisions.
        printf '%s\n' 'ENV AGENT_REVISION=""' 'LABEL org.opencontainers.image.revision=""'
        if [[ $# -gt 0 ]]; then
            for f in "$@"; do
                printf 'COPY --chown=deploy:deploy ["%s", "/app/%s"]\n' "$f" "$f"
            done
        else
            cat <<EOF
COPY --chown=deploy:deploy app/ /app/app/
COPY --chown=deploy:deploy src/ /app/src/
COPY --chown=deploy:deploy docker-entrypoint.sh /app/docker-entrypoint.sh
COPY --chown=deploy:deploy libs/config-loader/src/acmg_config_loader /opt/venv/lib/python3.12/site-packages/acmg_config_loader
COPY --chown=deploy:deploy database/ /app/database/
COPY --chown=deploy:deploy deploy/backend/config /app/deploy/backend/config
COPY --chown=deploy:deploy scripts/ /app/scripts/
RUN chmod +x /app/docker-entrypoint.sh
WORKDIR /app
ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4", "--proxy-headers", "--forwarded-allow-ips", "127.0.0.1,172.16.0.0/12"]
EOF
        fi
    } > "$dockerfile"
    say "building $IMAGE:$TAG from $BASE_IMAGE"
    run env DOCKER_BUILDKIT=1 docker build -f "$dockerfile" -t "$IMAGE:$TAG" "$REPO_ROOT"
    rm -f "$dockerfile"
    say "smoke-testing image"
    run bash "$SCRIPT_DIR/check_agent_image.sh" "$IMAGE:$TAG"
    run docker run --rm --network none \
        -e ENVIRONMENT=production -e POSTGRES_PASSWORD=dummy -e REDIS_PASSWORD=dummy -e API_KEY=dummy \
        --entrypoint /bin/sh "$IMAGE:$TAG" -c \
        '/opt/venv/bin/alembic -c database/alembic.ini heads | grep -q head && echo IMAGE_OK'
    local archive="/tmp/lingua-backend-$TAG.tar.gz"
    say "saving image to $archive"
    run bash -o pipefail -c 'docker save "$1" | gzip -1 > "$2"' _ "$IMAGE:$TAG" "$archive"
    say "uploading archive (resumable)"
    run rsync -a --partial --inplace "$archive" "$SSH_HOST:$REMOTE_ARCHIVE"
    say "image uploaded: $REMOTE_ARCHIVE ($IMAGE:$TAG); not activated"
}

# ── hotfix (single-file incremental) ──────────────────────────────────────
cmd_hotfix() {
    [[ $# -gt 0 ]] || { echo "ERROR: pass changed files, e.g. hotfix src/x.py" >&2; exit 2; }
    local paths=()
    local f
    for f in "$@"; do
        require_file "$f"
        case "$f" in
            app/*|src/*|libs/*|database/*|scripts/*|deploy/backend/config/*) paths+=("$f") ;;
            *) echo "ERROR: unsupported path (must be app/, src/, libs/, database/, scripts/, deploy/backend/config/): $f" >&2; exit 2 ;;
        esac
    done
    say "staging ${#paths[@]} file(s) on server"
    run rsync -az --relative "${paths[@]}" "$SSH_HOST:$STAGE_DIR/"
    say "files uploaded: $STAGE_DIR; not activated"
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
    sed -n '2,24p' "$SCRIPT_DIR/offline_deploy.sh" | sed 's/^# \{0,1\}//'
}

cd "$REPO_ROOT"
case "${1:-}" in
    config) shift; cmd_config "$@" ;;
    image)  shift; cmd_image "$@" ;;
    hotfix) shift; cmd_hotfix "$@" ;;
    verify) shift; cmd_verify "$@" ;;
    -h|--help|"") usage ;;
    *) echo "ERROR: unknown subcommand: $1" >&2; usage; exit 2 ;;
esac

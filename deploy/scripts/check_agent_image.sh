#!/usr/bin/env bash
# Check the image without its entrypoint or any deployment mounts.
set -euo pipefail

image="${1:?pass a local Agent image}"
revision="${2:-}"
if [[ -n "$revision" ]]; then
    label=$(docker image inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$image")
    if [[ "$label" != "$revision" ]]; then
        echo "ERROR: image revision does not match the selected Agent commit." >&2
        exit 1
    fi
fi
if ! docker run --rm --pull=never --network none --read-only --entrypoint /bin/sh "$image" -ec '
    test "$PWD" = /app
    test -f /app/app/main.py
    test -f /app/database/alembic.ini
    if [ -n "$1" ]; then test "${AGENT_REVISION:-}" = "$1"; fi
    test -d /app/src
    test -x /app/docker-entrypoint.sh
    test ! -e /app/backend
    test ! -e /app/database/config/.env
    for file in /app/deploy/backend/config/vault/*; do
        case "$file" in
            *.yaml.example) continue ;;
        esac
        test ! -e "$file"
    done
' sh "$revision"; then
    echo "ERROR: $image failed the Agent layout or configuration check." >&2
    echo "Rebuild from the Agent root Dockerfile with deploy/scripts/build_push_backend_image.sh --no-push and use that BASE_IMAGE." >&2
    exit 1
fi

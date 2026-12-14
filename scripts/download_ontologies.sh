#!/usr/bin/env bash
# Fetch the local ontology seeds used by the deterministic fact chain.
#
# Seeds are large reference downloads and are deliberately not committed:
#   database/seeds/hgnc_complete_set.tsv  (HGNC complete set, TSV)
#   database/seeds/hp.obo                 (Human Phenotype Ontology, OBO)
#   database/seeds/mondo.json             (Mondo disease ontology, obographs JSON)
#
# Missing files are not fatal: every consumer degrades (gene rule falls back to
# its bootstrap symbol list, the local matcher loses one layer) and logs why.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SEED_DIR="${REPO_ROOT}/database/seeds"
mkdir -p "${SEED_DIR}"

fetch() {
    local url="$1"
    local target="$2"
    if [[ -s "${target}" ]]; then
        echo "skip (exists): ${target}"
        return
    fi
    echo "fetch: ${url}"
    curl --fail --location --retry 3 --silent --show-error "${url}" --output "${target}.part"
    mv "${target}.part" "${target}"
    echo "wrote: ${target} ($(wc -c < "${target}") bytes)"
}

fetch "https://storage.googleapis.com/public-download-files/hgnc/tsv/tsv/hgnc_complete_set.txt" \
    "${SEED_DIR}/hgnc_complete_set.tsv"
fetch "https://purl.obolibrary.org/obo/hp.obo" \
    "${SEED_DIR}/hp.obo"
fetch "https://purl.obolibrary.org/obo/mondo.json" \
    "${SEED_DIR}/mondo.json"

echo "done. Load indexes with load_available_indexes('${SEED_DIR}')."

# variant-case MCP service

Containerized inference for [`lanshi/variant-case-dora`](https://huggingface.co/lanshi/variant-case-dora):
one frozen PubMedBERT encoder with a DoRA adapter and two independent heads.

| head | positive decision | meaning |
| --- | --- | --- |
| `case` | `case` | case report / case series |
| `variant` | `variant` | reports a concrete genetic variant |

The backend keeps a document only when both heads are positive
(`screening.require_case=true`, `screening.require_variant=true`).

## Run

```bash
cd deploy/variant-case-mcp
HF_CACHE=/home/<user>/.cache/huggingface docker compose up -d --build
```

The first call downloads the published weights into `HF_HOME`. For an offline
deployment mount a directory containing the Hugging Face bundle and set
`VARIANT_CASE_MODEL_DIR` to it:

```bash
VARIANT_CASE_MODEL_DIR=/models/variant-case-dora \
HF_CACHE=/models/hf docker compose up -d
```

GPU build:

```bash
TORCH_INDEX=https://download.pytorch.org/whl/cu124 VARIANT_CASE_DEVICE=cuda \
docker compose up -d --build
```

Environment:

| variable | default | purpose |
| --- | --- | --- |
| `MCP_HOST` / `MCP_PORT` | `0.0.0.0` / `8010` | streamable HTTP bind |
| `VARIANT_CASE_MODEL_DIR` | empty | local bundle; empty downloads from HF |
| `VARIANT_CASE_MODEL_ID` | `lanshi/variant-case-dora` | HF repo id |
| `VARIANT_CASE_MODEL_REVISION` | `main` | HF revision |
| `VARIANT_CASE_DEVICE` | `auto` | `cpu`, `cuda`, or `auto` |
| `VARIANT_CASE_BATCH_DOCS` | `4` | documents per forward pass |
| `VARIANT_CASE_MAX_DOCUMENTS` | `64` | per-call bound |

## Tool contract

`classify_documents` accepts:

```json
{"documents": [
  {"doc_id": "0", "title": "...", "abstract": "...", "text": "...", "language": "en"}
]}
```

and returns calibrated scores after per-head temperature scaling:

```json
{"model": "lanshi/variant-case-dora",
 "thresholds": {"default": {"case": 0.877, "variant": 0.687},
                "zh": {"case": 0.823, "variant": 0.935}},
 "documents": [
   {"doc_id": "0",
    "case": {"score": 0.94, "decision": "case", "threshold": 0.877},
    "variant": {"score": 0.81, "decision": "variant", "threshold": 0.687},
    "final": "case_variant"}
 ]}
```

`language=zh` selects `config.deploy_zh.json`; every other language uses
`config.deploy.json`. A score inside the review margin returns the configured
review label (`insufficient` / `variant_review`) and is not accepted.

## Backend wiring

Enable both the MCP server and screening in `deploy/backend/config/environments/<env>.yaml`
or through environment variables:

```yaml
mcp_variant_case:
  enabled: true
  transport: "streamable_http"
  url: "http://127.0.0.1:8010/mcp"
  tool: "classify_documents"
  timeout: 120.0

screening:
  enabled: true
  require_case: true
  require_variant: true
```

When enabled, the backend disables the lit-acquisition LLM relevance gate for
topic screening and classifies each acquired PDF through this tool. Exact
identifier requests are screened whenever the request's `relevance_gate` flag
is on (default `true`); explicit `literature_types` constraints keep their
existing type gate.

## Limits

- Chinese uses the published Chinese thresholds; do not reuse `0.687` on `zh`.
- The `case` head is weaker on abstract-only input.
- The `variant` head responds to genotype-level statements, not gene names,
  panels or negative testing alone.

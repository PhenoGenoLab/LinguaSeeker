"""One-process registry rollback drill using real Settings loading.

Run each phase in a fresh process so YAML-to-environment loading and the
``get_config`` singleton cannot mask an override or a restore.
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
import os

_ENV_AT_START = os.environ.get("FACT_CHAIN_FIELD_REGISTRY")

# noqa: E402 - these imports must follow the pre-YAML env capture above.
from src.core.config import get_config  # noqa: E402
from src.core.shared.tools.fact_chain.contracts import SourceDocument, sha256_text  # noqa: E402
from src.core.tools.extraction.contracts import EvidenceStatus  # noqa: E402
from src.core.tools.extraction.projection import project_dual_result  # noqa: E402
from src.pipeline.skills.extraction.service import SourceFactChainService  # noqa: E402

TEXT = (
    "患儿男，8岁，诊断为血友病乙，携带ABCC8基因c.4306C>T杂合错义变异，"
    "ACMG分类为可能致病，证据包括PVS1和PM2。"
)


class FakeProvider:
    def invoke(self, *, stage: str, model_id: str, prompt: str, payload: str) -> str:
        data = json.loads(payload)
        if stage == "extract":
            return json.dumps({"facts": []})
        if stage == "verify":
            return json.dumps(
                {
                    "verdicts": [
                        {"fact_id": item["fact_id"], "label": "supported", "reason": "rollback drill"}
                        for item in data["items"]
                    ]
                }
            )
        return json.dumps(
            {
                "translations": [
                    {"fact_id": item["fact_id"], "english_text": "translated clinical fact"}
                    for item in data["items"]
                ]
            }
        )


class _Receipt:
    accepted = True
    detail = "rollback drill no-op"


class _Memory:
    def auto_memory(self, *, session_id: str, text: str) -> _Receipt:
        return _Receipt()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected", choices=("v1", "v2"), required=True)
    args = parser.parse_args()

    cfg = get_config()
    registry = cfg.fact_chain_field_registry
    if registry != args.expected:
        raise SystemExit(f"registry mismatch: expected={args.expected} actual={registry}")

    service = SourceFactChainService(cfg, provider=FakeProvider(), memory=_Memory())  # type: ignore[arg-type]
    source = SourceDocument(
        document_id="rollback-drill",
        text=TEXT,
        language="zh",
        source_hash=sha256_text(TEXT),
    )
    run = service.run(source)
    projection = project_dual_result(run).original_result
    field_counts = Counter(fact.field_id for fact in run.facts)
    projected = [
        {
            "field_id": item.field_id,
            "status": item.status.value,
            "category": item.category,
        }
        for item in projection.evidence_items
    ]
    unresolved = [item.field_id for item in projection.evidence_items if item.status == EvidenceStatus.UNRESOLVED]
    result = {
        "env_at_process_start": _ENV_AT_START,
        "effective_registry": registry,
        "allowed_field_count": len(service.config.allowed_field_ids),
        "extract_prompt_version": run.prompt_versions.extract if run.prompt_versions else None,
        "presentation_version": run.prompt_versions.presentation if run.prompt_versions else None,
        "fact_field_counts": dict(sorted(field_counts.items())),
        "projected_fields": sorted({item["field_id"] for item in projected}),
        "projected_items": projected,
        "projected_status_counts": dict(sorted(Counter(item["status"] for item in projected).items())),
        "rejections": [{"reason": item.reason, "detail": item.detail} for item in run.rejections],
        "unresolved": unresolved,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))

    if registry == "v1" and any(field not in service.config.allowed_field_ids for field in field_counts):
        raise SystemExit("v1 run emitted a field outside the v1 whitelist")
    if registry == "v2" and not {"B.age_at_presentation", "B.diagnosis", "A.zygosity"} <= set(field_counts):
        raise SystemExit("v2 run did not emit the expected extended fields")
    if unresolved:
        raise SystemExit(f"unresolved projected fields: {unresolved}")


if __name__ == "__main__":
    main()

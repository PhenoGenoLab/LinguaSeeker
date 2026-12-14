"""Hash full v1 chain runs and Phase 4 projections for regression comparison.

The script intentionally uses only APIs available before the v2 alignment so
the same file can be run from a pre-change worktree. It writes deterministic
JSON containing the complete run and dual-track projection, plus one SHA-256
per document printed to stdout.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pymupdf

from src.core.shared.tools.fact_chain.contracts import SourceDocument, sha256_text
from src.core.tools.extraction.projection import project_dual_result
from src.pipeline.skills.extraction.service import SourceFactChainService

_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_SAMPLES = _REPO_ROOT / "samples"


class EmptyExtractProvider:
    def invoke(self, *, stage: str, model_id: str, prompt: str, payload: str) -> str:
        data = json.loads(payload)
        if stage == "extract":
            return json.dumps({"facts": []})
        if stage == "verify":
            return json.dumps(
                {
                    "verdicts": [
                        {"fact_id": item["fact_id"], "label": "supported", "reason": "offline fake verification"}
                        for item in data["items"]
                    ]
                }
            )
        return json.dumps(
            {
                "translations": [
                    {"fact_id": item["fact_id"], "english_text": item["raw_value"]}
                    for item in data["items"]
                ]
            }
        )


class _Receipt:
    accepted = True
    detail = "noop"


class _Memory:
    def auto_memory(self, *, session_id: str, text: str) -> _Receipt:
        return _Receipt()


def _language(text: str) -> str:
    sample = text[:20_000].lower()
    if any(char in text[:20_000] for char in "的患者患儿"):
        return "zh"
    if "paciente" in sample and any(token in sample for token in ("não", "foi", "diagnosticado", "evoluiu")):
        return "pt"
    return "en"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=Path, default=_DEFAULT_SAMPLES)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    documents = {}
    for path in sorted(args.samples.iterdir()):
        if path.suffix.lower() != ".pdf":
            continue
        with pymupdf.open(path) as pdf:
            text = "\n\n".join(page.get_text("text") for page in pdf)
        source = SourceDocument(
            document_id=path.stem,
            text=text,
            language=_language(text),
            source_hash=sha256_text(text),
        )
        cfg = SimpleNamespace(
            llm=SimpleNamespace(model="offline-fast"),
            reasoning=SimpleNamespace(model="offline-reason"),
            fact_chain_field_registry="v1",
            fact_chain_rule_short_circuit=False,
        )
        service = SourceFactChainService(cfg, provider=EmptyExtractProvider(), memory=_Memory())  # type: ignore[arg-type]
        run = service.run(source)
        projection = project_dual_result(run)
        payload = {
            "run": run.model_dump(mode="json"),
            "projection": projection.model_dump(mode="json"),
        }
        canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        documents[path.stem] = {"sha256": digest, "payload": payload}
        print(f"{path.stem}: facts={len(run.facts)} sha256={digest}")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(documents, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()

"""Load and run lanshi/variant-case-dora.

One frozen PubMedBERT encoder with a DoRA adapter on ``query``/``value`` and
two linear heads. Document text becomes 480-token chunks (at most 12; first
two kept, the rest evenly spaced); chunk means are pooled as
``L2(mean_all) || L2(mean_first_2)`` into a 1536-d feature.

Mirrors the published ``load_model.py`` so the service produces the same
calibrated scores as the Hugging Face bundle.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from peft import LoraConfig, TaskType, get_peft_model
from safetensors.torch import load_file
from transformers import AutoModel, AutoTokenizer

DEFAULT_MODEL_ID = "lanshi/variant-case-dora"
DEFAULT_REVISION = "main"


class ChunkPoolEncoder(nn.Module):
    """Mean-pool each chunk, then build the document feature."""

    def __init__(self, encoder: nn.Module, hidden_size: int, keep_first: int = 2) -> None:
        super().__init__()
        self.encoder = encoder
        self.hidden_size = hidden_size
        self.keep_first = keep_first

    def forward(self, input_ids, attention_mask, owners, batch_size):
        hidden = self.encoder(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state
        mask = attention_mask.unsqueeze(-1).to(hidden.dtype)
        vectors = (hidden * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1e-6)
        features = []
        for index in range(batch_size):
            selected = vectors[owners == index]
            if selected.numel() == 0:
                selected = vectors.new_zeros((1, vectors.size(-1)))
            mean_all = F.normalize(selected.mean(dim=0), dim=0, eps=1e-9)
            keep = max(1, min(self.keep_first, selected.size(0)))
            mean_head = F.normalize(selected[:keep].mean(dim=0), dim=0, eps=1e-9)
            features.append(torch.cat([mean_all, mean_head], dim=0))
        return torch.stack(features, dim=0)


class MultiTaskClassifier(nn.Module):
    """Shared document feature with one binary head per task."""

    def __init__(self, encoder: ChunkPoolEncoder, task_names: Iterable[str]) -> None:
        super().__init__()
        self.encoder = encoder
        self.task_names = tuple(task_names)
        self.heads = nn.ModuleDict(
            {task: nn.Linear(2 * encoder.hidden_size, 2) for task in self.task_names}
        )

    def forward(self, input_ids, attention_mask, owners, batch_size):
        features = self.encoder(input_ids, attention_mask, owners, batch_size)
        return {task: head(features) for task, head in self.heads.items()}


def chunk_text(text: str, tokenizer, *, chunk_tokens: int, max_chunks: int, keep_first: int) -> list[str]:
    """Token windows; keep the first ``keep_first`` and sample the rest."""
    if not text or not str(text).strip():
        return [" "]
    ids = tokenizer(str(text), add_special_tokens=False, truncation=False)["input_ids"]
    if not ids:
        return [" "]
    chunks = [ids[i : i + chunk_tokens] for i in range(0, len(ids), chunk_tokens)]
    if max_chunks and len(chunks) > max_chunks:
        keep = max(0, min(int(keep_first), max_chunks))
        if max_chunks <= keep:
            chunks = chunks[:max_chunks]
        else:
            rest = np.linspace(keep, len(chunks) - 1, max_chunks - keep).round().astype(int)
            selected = list(range(keep)) + sorted({int(i) for i in rest if int(i) >= keep})
            chunks = [chunks[i] for i in selected[:max_chunks]]
    return [tokenizer.decode(chunk) if chunk else " " for chunk in chunks]


def compose_document_text(title: str, abstract: str, text: str) -> str:
    head = ". ".join(part for part in [str(title or "").strip(), str(abstract or "").strip()] if part)
    body = str(text or "").strip()
    if head and body:
        return f"{head}\n\n{body}"
    return head or body or " "


def resolve_model_dir() -> Path:
    """Return the local model directory, downloading from Hugging Face if needed."""
    configured = os.environ.get("VARIANT_CASE_MODEL_DIR", "").strip()
    if configured:
        return Path(configured).expanduser().resolve()
    from huggingface_hub import snapshot_download

    return Path(
        snapshot_download(
            repo_id=os.environ.get("VARIANT_CASE_MODEL_ID", DEFAULT_MODEL_ID),
            revision=os.environ.get("VARIANT_CASE_MODEL_REVISION", DEFAULT_REVISION),
            allow_patterns=[
                "config.json",
                "config.deploy.json",
                "config.deploy_zh.json",
                "model.safetensors",
                "tokenizer.json",
                "tokenizer_config.json",
            ],
        )
    )


class VariantCaseModel:
    """Loaded classifier with per-language deployment thresholds."""

    def __init__(self, model_dir: Path | None = None, device: str | None = None) -> None:
        self.model_dir = model_dir or resolve_model_dir()
        base = _read_json(self.model_dir / "config.json")
        deploy = _read_json(self.model_dir / "config.deploy.json") if (
            self.model_dir / "config.deploy.json"
        ).exists() else base
        self.zh = _read_json(self.model_dir / "config.deploy_zh.json") if (
            self.model_dir / "config.deploy_zh.json"
        ).exists() else deploy

        model_cfg = deploy.get("model") or base["model"]
        encoder_cfg = model_cfg["encoder"]
        adapter_cfg = model_cfg["adapter"]
        self.task_names = tuple(model_cfg["task_names"])
        self.chunk_tokens = int(encoder_cfg.get("chunk_tokens", 480))
        self.max_chunks = int(encoder_cfg.get("max_chunks", 12))
        self.keep_first = int(model_cfg.get("keep_first", encoder_cfg.get("keep_first", 2)))
        self.max_length = int(encoder_cfg.get("max_length", self.chunk_tokens))

        preferred = device or os.environ.get("VARIANT_CASE_DEVICE", "auto")
        if preferred == "auto":
            preferred = "cuda" if torch.cuda.is_available() else "cpu"
        self.device = torch.device(preferred)

        self.tokenizer = AutoTokenizer.from_pretrained(self.model_dir)
        encoder = AutoModel.from_pretrained(
            encoder_cfg["model_id"],
            trust_remote_code=bool(encoder_cfg.get("trust_remote_code", False)),
        )
        chunk_encoder = ChunkPoolEncoder(encoder, int(encoder.config.hidden_size), self.keep_first)
        chunk_encoder.encoder = get_peft_model(
            chunk_encoder.encoder,
            LoraConfig(
                task_type=TaskType.FEATURE_EXTRACTION,
                r=adapter_cfg["r"],
                lora_alpha=adapter_cfg["alpha"],
                lora_dropout=adapter_cfg["dropout"],
                target_modules=list(adapter_cfg["target_modules"]),
                use_dora=adapter_cfg["type"] == "dora",
                bias="none",
            ),
        )
        self.model = MultiTaskClassifier(chunk_encoder, self.task_names)
        state = load_file(str(self.model_dir / "model.safetensors"))
        self.model.load_state_dict(state, strict=True)
        self.model.to(self.device).eval()

        self.base_thresholds = _thresholds(deploy)
        self.zh_thresholds = _thresholds(self.zh)
        self.margins = _review_margins(base, deploy)
        self.temperatures = {
            task: float(base.get("calibration", {}).get(task, {}).get("temperature", 1.0))
            for task in self.task_names
        }
        self.labels = _decision_labels(base)
        self.batch_docs = max(1, int(os.environ.get("VARIANT_CASE_BATCH_DOCS", "4")))

    def predict(self, documents: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Classify documents, returning calibrated scores and decisions."""
        results: list[dict[str, Any]] = []
        for start in range(0, len(documents), self.batch_docs):
            results.extend(self._predict_batch(documents[start : start + self.batch_docs]))
        return results

    def _predict_batch(self, documents: list[dict[str, Any]]) -> list[dict[str, Any]]:
        pieces: list[str] = []
        owners: list[int] = []
        for owner, document in enumerate(documents):
            text = compose_document_text(
                document.get("title", ""),
                document.get("abstract", ""),
                document.get("text", ""),
            )
            chunks = chunk_text(
                text,
                self.tokenizer,
                chunk_tokens=self.chunk_tokens,
                max_chunks=self.max_chunks,
                keep_first=self.keep_first,
            )
            pieces.extend(chunks)
            owners.extend([owner] * len(chunks))

        encoded = self.tokenizer(
            pieces,
            truncation=True,
            max_length=self.max_length,
            padding=True,
            return_tensors="pt",
        )
        owner_tensor = torch.tensor(owners, dtype=torch.long)
        with torch.inference_mode():
            logits = self.model(
                encoded["input_ids"].to(self.device),
                encoded["attention_mask"].to(self.device),
                owner_tensor.to(self.device),
                len(documents),
            )

        rows: list[dict[str, Any]] = []
        for owner, document in enumerate(documents):
            language = str(document.get("language") or "").lower()
            thresholds = self.zh_thresholds if language.startswith("zh") else self.base_thresholds
            response: dict[str, Any] = {"doc_id": str(document.get("doc_id") or owner)}
            decisions: list[str] = []
            for task in self.task_names:
                probability = torch.softmax(logits[task], dim=-1)[owner, 1].item()
                score = _calibrate(probability, self.temperatures[task])
                decision = _decide(
                    task,
                    score,
                    thresholds[task],
                    self.margins[task],
                    self.labels[task],
                )
                response[task] = {
                    "score": round(score, 6),
                    "decision": decision,
                    "threshold": thresholds[task],
                }
                decisions.append(decision)
            response["final"] = "_".join(decisions)
            rows.append(response)
        return rows


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _thresholds(config: dict[str, Any]) -> dict[str, float]:
    return {task: float(spec["value"]) for task, spec in config["thresholds"].items()}


def _review_margins(base: dict[str, Any], deploy: dict[str, Any]) -> dict[str, float]:
    margins = {}
    tasks = base.get("tasks") or {}
    for task, spec in deploy.get("thresholds", {}).items():
        margins[task] = float(
            (tasks.get(task) or {}).get("review_margin", spec.get("review_margin", 0.0))
        )
    return margins


def _decision_labels(config: dict[str, Any]) -> dict[str, dict[str, str]]:
    labels: dict[str, dict[str, str]] = {}
    for task, spec in (config.get("tasks") or {}).items():
        decision = spec.get("decision") or {}
        labels[task] = {
            "positive": str(decision.get("positive", task)),
            "review": str(decision.get("review", f"{task}_review")),
            "negative": str(decision.get("negative", f"no_{task}")),
        }
    return labels


def _calibrate(probability: float, temperature: float) -> float:
    probability = min(max(probability, 1e-6), 1 - 1e-6)
    logit = float(np.log(probability / (1 - probability))) / max(temperature, 1e-6)
    return float(1 / (1 + np.exp(-logit)))


def _decide(
    task: str,
    score: float,
    threshold: float,
    margin: float,
    labels: dict[str, str],
) -> str:
    if score >= threshold:
        return labels["positive"]
    if margin > 0 and score >= threshold - margin:
        return labels["review"]
    return labels["negative"]


_loaded: VariantCaseModel | None = None
_lock = threading.Lock()


def get_model() -> VariantCaseModel:
    """Load the model once per process."""
    global _loaded
    if _loaded is None:
        with _lock:
            if _loaded is None:
                _loaded = VariantCaseModel()
    return _loaded

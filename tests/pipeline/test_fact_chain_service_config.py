"""Service-level configuration: field registry, short circuit and run reuse."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from src.core.shared.tools.fact_chain.contracts import (
    ALLOWED_FIELD_IDS,
    ALLOWED_FIELD_IDS_V2,
    ChainConfig,
    ChainRun,
    PromptVersions,
    SourceDocument,
    sha256_text,
)
from src.pipeline.skills.extraction.runner import ChainRunner
from src.pipeline.skills.extraction.service import SourceFactChainService

TEXT = "Paciente de 48 anos com dispneia há 5 meses e variante NM_000352.6:c.4306C>T no gene ABCC8."


def make_cfg(**overrides: object) -> SimpleNamespace:
    values: dict[str, object] = {
        "llm": SimpleNamespace(model="fast-model"),
        "reasoning": SimpleNamespace(model="reasoning-model"),
    }
    values.update(overrides)
    return SimpleNamespace(**values)


class _Provider:
    """Minimal provider: the model finds nothing, rules must carry the facts."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def invoke(self, *, stage: str, model_id: str, prompt: str, payload: str) -> str:
        self.calls.append(stage)
        data = json.loads(payload)
        if stage == "extract":
            return json.dumps({"facts": []})
        if stage == "verify":
            return json.dumps(
                {
                    "verdicts": [
                        {"fact_id": item["fact_id"], "label": "supported", "reason": "in window"}
                        for item in data["items"]
                    ]
                }
            )
        return json.dumps(
            {"translations": [{"fact_id": item["fact_id"], "english_text": "EN"} for item in data["items"]]}
        )


def make_service(cfg: SimpleNamespace | None = None, provider: _Provider | None = None) -> SourceFactChainService:
    return SourceFactChainService(cfg or make_cfg(), provider=provider or _Provider(), memory=None)


def make_document() -> SourceDocument:
    return SourceDocument(document_id="doc-1", text=TEXT, language="pt", source_hash=sha256_text(TEXT))


def test_registry_defaults_to_v2_with_the_extended_fields() -> None:
    service = make_service()

    assert service.field_registry_version == "v2"
    assert service.config.field_registry_version == "v2"
    assert service.config.allowed_field_ids == ALLOWED_FIELD_IDS_V2
    assert service.config.rule_short_circuit is False


def test_v1_explicit_rollback_keeps_the_original_fields() -> None:
    service = make_service(make_cfg(fact_chain_field_registry="v1"))

    assert service.config.field_registry_version == "v1"
    assert service.config.allowed_field_ids == ALLOWED_FIELD_IDS


def test_v2_registry_admits_the_extended_fields() -> None:
    service = make_service(make_cfg(fact_chain_field_registry="v2"))

    assert service.config.field_registry_version == "v2"
    assert service.config.allowed_field_ids == ALLOWED_FIELD_IDS_V2


def test_v2_run_emits_extended_fields_end_to_end() -> None:
    service = make_service(make_cfg(fact_chain_field_registry="v2"))

    run = service.run(make_document())

    fields = {fact.field_id for fact in run.facts}
    assert {"A.gene_symbol", "A.variant_hgvs_c", "B.age_at_presentation", "B.symptom_duration"} <= fields
    assert "B.age_of_onset" not in fields  # the v1 name is not used under v2


def test_v1_run_keeps_the_legacy_field_names() -> None:
    service = make_service(make_cfg(fact_chain_field_registry="v1"))
    run = service.run(make_document())

    fields = {fact.field_id for fact in run.facts}
    assert "B.age_of_onset" in fields
    assert "B.age_at_presentation" not in fields


def test_short_circuit_setting_reaches_the_rule_extractor() -> None:
    service = make_service(make_cfg(fact_chain_rule_short_circuit=True))

    assert service.config.rule_short_circuit is True
    assert service.rule_extractor._short_circuit is True  # noqa: SLF001 - wiring assertion


def test_registry_change_invalidates_a_persisted_run() -> None:
    service_v1 = make_service(make_cfg(fact_chain_field_registry="v1"))
    run = service_v1.run(make_document())

    service_v2 = make_service(make_cfg(fact_chain_field_registry="v2"))

    assert service_v2.reuse_blocker(run, source_hash=run.source_hash) == "config_changed"


def test_persisted_runs_without_the_new_config_fields_are_still_reusable() -> None:
    """A run written before the registry settings existed keeps its defaults."""
    legacy_config = ChainConfig(
        extract_model="fast-model",
        verify_model="reasoning-model",
        translate_model="fast-model",
        window_chars=4000,
        window_overlap=200,
        max_attempts=2,
    )
    run = ChainRun(
        document_id="doc-1",
        source_hash=sha256_text(TEXT),
        language="pt",
        config=legacy_config,
        prompt_versions=None,
    )
    service = make_service(make_cfg(fact_chain_field_registry="v1"))

    blocker = service.reuse_blocker(run, source_hash=sha256_text(TEXT))

    assert blocker == "prompt_version_changed"  # config matches; only versions are missing
    assert run.config == service.config
    assert run.config.model_dump()["field_registry_version"] == "v1"


def test_runner_honours_the_configured_registry() -> None:
    from src.core.tools.fact_chain.extraction.rule_extractor import RuleExtractor

    provider = _Provider()
    config = make_service(make_cfg(fact_chain_field_registry="v2")).config

    run = ChainRunner(
        provider,
        config,
        rule_extractor=RuleExtractor(allowed_field_ids=config.allowed_field_ids),
    ).run(make_document())

    assert "B.age_at_presentation" in {fact.field_id for fact in run.facts}


@pytest.mark.parametrize("registry", ["v1", "v2"])
def test_prompt_versions_are_available_for_each_registry(registry: str) -> None:
    service = make_service(make_cfg(fact_chain_field_registry=registry))

    assert isinstance(service.prompt_versions, PromptVersions)


def test_prompt_versions_change_with_the_registry() -> None:
    v1 = make_service(make_cfg(fact_chain_field_registry="v1")).prompt_versions
    v2 = make_service(make_cfg(fact_chain_field_registry="v2")).prompt_versions

    assert v1.extract != v2.extract
    assert v1.presentation != v2.presentation


def test_chain_records_producing_revision_without_relabelling_legacy_runs(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_REVISION", "a" * 40)
    service = make_service()
    run = service.run(make_document())
    monkeypatch.setenv("AGENT_REVISION", "b" * 40)
    service.write_outputs(run, tmp_path)
    saved = json.loads((tmp_path / "chain_run.json").read_bytes())
    assert saved.pop("agent_revision") == "a" * 40
    legacy = ChainRun.model_validate(saved)
    service.write_outputs(legacy, tmp_path)
    assert json.loads((tmp_path / "chain_run.json").read_bytes())["agent_revision"] is None


@pytest.mark.parametrize("layout", ["checkout", "worktree"])
@pytest.mark.parametrize("change", ["clean", "unstaged", "staged", "untracked", "ignored"])
def test_chain_records_checkout_revision_for_local_runs(tmp_path, monkeypatch, layout, change):
    import subprocess

    def git(root, *args):
        return subprocess.check_output(
            ["git", "-C", str(root), "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", *args],
            text=True,
        ).strip()

    monkeypatch.delenv("AGENT_REVISION", raising=False)
    repository = tmp_path / "source"
    repository.mkdir()
    git(repository, "init", "-q", "-b", "fixture")
    (repository / "producer.py").write_text("initial = True\n")
    (repository / ".gitignore").write_text("runtime/\n")
    git(repository, "add", ".")
    git(repository, "commit", "-qm", "synthetic producer")
    if layout == "worktree":
        root = tmp_path / "worktree"
        git(repository, "worktree", "add", "--detach", str(root), "HEAD")
    else:
        root = repository
    expected = git(root, "rev-parse", "HEAD")
    if change in {"unstaged", "staged"}:
        (root / "producer.py").write_text("initial = False\n")
        if change == "staged":
            git(root, "add", "producer.py")
    if change == "untracked":
        (root / "new_provider.py").write_text("provider = 'synthetic'\n")
    if change == "ignored":
        (root / "runtime").mkdir()
        (root / "runtime/output").write_text("synthetic\n")
    monkeypatch.setattr("src.pipeline.skills.extraction.runner.REPO_ROOT", root)
    assert make_service().run(make_document()).agent_revision == (expected if change in {"clean", "ignored"} else None)


def test_no_revision_claim_when_git_lookup_fails(monkeypatch):
    def missing_git(*args, **kwargs):
        raise OSError("Git unavailable")

    monkeypatch.delenv("AGENT_REVISION", raising=False)
    monkeypatch.setattr("src.pipeline.skills.extraction.runner.subprocess.check_output", missing_git)
    assert make_service().run(make_document()).agent_revision is None

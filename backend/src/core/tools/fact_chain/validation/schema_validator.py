"""Shape validation for extraction candidates before contract conversion."""

from __future__ import annotations

from src.core.shared.tools.fact_chain.contracts import POLARITIES, SubjectScope, SubjectStatus

REQUIRED_KEYS: tuple[str, ...] = ("field_id", "raw_value", "polarity", "subject_status", "subject_id", "quote")


def validate_candidate_shape(candidate: object) -> tuple[str, ...]:
    """Return every structural violation of one candidate dict.

    An empty tuple means the candidate is well formed; field-membership and
    evidence checks happen later against the run's registry and frozen source.
    """
    if not isinstance(candidate, dict):
        return ("candidate_not_object",)
    problems: list[str] = []
    missing = [key for key in REQUIRED_KEYS if key not in candidate]
    if missing:
        problems.append(f"missing_key:{','.join(missing)}")
        return tuple(problems)
    for key in ("field_id", "raw_value", "quote"):
        value = candidate[key]
        if not isinstance(value, str) or not value.strip():
            problems.append(f"empty_{key}")
    polarity = candidate["polarity"]
    if not isinstance(polarity, str) or polarity not in POLARITIES:
        problems.append("invalid_polarity")
    status = candidate["subject_status"]
    if status not in {item.value for item in SubjectStatus}:
        problems.append("invalid_subject_status")
    subject_id = candidate["subject_id"]
    if subject_id is not None and not isinstance(subject_id, str):
        problems.append("invalid_subject_id")
    if status == SubjectStatus.KNOWN.value and not subject_id:
        problems.append("subject_known_without_id")
    if status == SubjectStatus.UNKNOWN.value and subject_id is not None:
        problems.append("subject_unknown_with_id")
    scope = candidate.get("subject_scope")
    if scope is not None and scope not in {item.value for item in SubjectScope}:
        problems.append("invalid_subject_scope")
    return tuple(problems)


__all__ = ["REQUIRED_KEYS", "validate_candidate_shape"]

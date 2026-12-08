"""Source-grounded cross-track reconcile: contracts and pure logic.

Callers use ``reconcile_results`` (deterministic) or ``reconcile_with_context``
(context-verifier enhanced) directly; there is no service facade.
"""

from src.core.tools.extraction.reconcile.contracts import CandidateScore, FieldDecision, ReconcileOutput, ReconcileParams
from src.core.tools.extraction.reconcile.core import reconcile_results

__all__ = ["CandidateScore", "FieldDecision", "ReconcileOutput", "ReconcileParams", "reconcile_results"]

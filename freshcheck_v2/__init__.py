"""FreshCheck v2 — fail-closed one-claim triage guard.

All model output is an unverified suggestion. Validation requires an exact,
verifiable quote and downgrades a "supported" label to "insufficient" when the
model's own rationale contradicts it. Human review is always required.
"""
from .validator import VALID_STATUSES, validate_assessment

__all__ = ["VALID_STATUSES", "validate_assessment"]

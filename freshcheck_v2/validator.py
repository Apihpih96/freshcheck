"""Quote-required, fail-closed validation for FreshCheck v2.

This module is adapted from the guarded notebook
``FreshCheck_one_claim_phone_test.ipynb`` (Nov 2026), which passed 9 offline
checks. v2 hardens one rule: a ``supported_as_of_retrieval`` label whose own
rationale says the contrary is downgraded to ``insufficient`` (fail-closed),
not kept as a candidate.

Tradeoff, stated honestly: fail-closed means a *true* historical claim
(e.g. “Pluto was long considered …”) whose rationale mentions
“reclassified” is downgraded only when the claim is not clearly
past-tense/historical (or the claim is unknown). When the claim itself is
clearly historical (“was …”, “long considered”, “in 2006”, etc.) and the
rationale only mentions past reclassification in temporal words, the
label is no longer auto-downgraded on those words alone — but the exact-
quote rule still applies, so a quote-less output is still sent for human
review. A present-tense claim (“Pluto is the ninth planet”) plus a
reclassification rationale is still downgraded.

Nothing here verifies truth. Format/citation checks pass != the claim follows
from the evidence. Every result is ``status_is_unverified_candidate: True``
and ``manual_review_required: True``; the 0–100 score is uncalibrated and is
hidden whenever validation fails or the rationale contradicts the label.
"""
from __future__ import annotations

import json
import re
from typing import Any

VALID_STATUSES = {
    "supported_as_of_retrieval",
    "contradictory",
    "mixed",
    "insufficient",
}

# A "supported" rationale containing any of these patterns is treated as an
# explicit self-contradiction and must not pass as supported.
CONTRADICTION_PATTERN = re.compile(
    r"\b(?:not supported|does not support|doesn't support|doesnt support|"
    r"does not directly support|insufficient to determine|"
    r"insufficient evidence|cannot determine|cannot establish|"
    r"does not establish|not the latest|not latest|"
    r"contradict(?:s|ory|ed|ion)?)\b",
    re.IGNORECASE,
)

# Temporal / historical-change words. Alone they do NOT establish a
# self-contradiction for a past-tense/historical claim (e.g. "Pluto was long
# considered the ninth planet" whose rationale mentions reclassification).
# They DO downgrade a present-tense claim, because reclassification/no-longer
# then contradicts the present classification. When the claim is unknown
# (claim=None), the validator fails closed: temporal words still downgrade.
TEMPORAL_CONTRADICTION_PATTERN = re.compile(
    r"\b(?:reclassified|no longer|was once)\b",
    re.IGNORECASE,
)

# Clear past-tense / historical framing in the claim itself.
HISTORICAL_CLAIM_PATTERN = re.compile(
    r"\b(?:was|were|had|has been|have been|formerly|previously|historically|"
    r"long considered|once)\b|\b(?:in|before)\s+\d{4}\b",
    re.IGNORECASE,
)


def _is_historical_claim(claim: str | None) -> bool:
    return bool(claim and HISTORICAL_CLAIM_PATTERN.search(claim))


def _strip_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE)
    return text


def _normalized(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().casefold()


def _fallback(rationale: str, warnings: list[str]) -> dict[str, Any]:
    return {
        "status": "insufficient",
        "candidate_status": None,
        "model_status": None,
        "status_source": "validator_fallback",
        "validation_state": "failed",
        "review_state": "human_review_required",
        "status_is_unverified_candidate": True,
        "evidence_match_score": None,
        "model_evidence_match_score": None,
        "rationale": rationale,
        "sources": [],
        "evidence_quotes": [],
        "manual_review_required": True,
        "validation_warnings": warnings,
    }


def validate_assessment(
    raw_text: str,
    allowed_source_urls: set[str] | list[str],
    evidence: list[dict[str, Any]] | None = None,
    claim: str | None = None,
) -> dict[str, Any]:
    """Validate one raw model assessment against supplied evidence.

    ``evidence`` items use the notebook shape: keys ``url``, ``title``,
    ``search_snippet``, ``extracted_page_excerpt``. Quotes must appear
    verbatim (whitespace-normalized) in the cited excerpt.
    """
    allowed = set(allowed_source_urls)
    errors: list[str] = []
    consistency_warnings: list[str] = []

    try:
        parsed = json.loads(_strip_fences(raw_text))
        if not isinstance(parsed, dict):
            raise ValueError("Assessment is not a JSON object.")
    except (json.JSONDecodeError, ValueError, AttributeError):
        return _fallback(
            "The model response was not valid JSON; no assessment can be used.",
            [
                "Output-format failure; this is not a finding that the "
                "evidence itself is insufficient."
            ],
        )

    model_status = parsed.get("status")
    if model_status not in VALID_STATUSES:
        errors.append("Invalid status value; model label cannot be used.")

    rationale = parsed.get("rationale")
    if not isinstance(rationale, str) or not rationale.strip():
        errors.append("Missing or invalid rationale.")
        rationale = "The model did not provide a usable rationale."

    score = parsed.get("evidence_match_score")
    if isinstance(score, bool) or not isinstance(score, int) or not 0 <= score <= 100:
        errors.append("Invalid score; score removed.")
        score = None

    sources = parsed.get("sources")
    if not isinstance(sources, list):
        errors.append("Invalid sources field; citations removed.")
        sources = []
    else:
        valid_sources = [
            url for url in sources if isinstance(url, str) and url in allowed
        ]
        if len(valid_sources) != len(sources):
            errors.append("One or more citations were not in the supplied evidence.")
        sources = valid_sources

    if model_status in {"supported_as_of_retrieval", "contradictory", "mixed"} and not sources:
        errors.append("No valid cited source was supplied.")

    evidence_quotes = parsed.get("evidence_quotes")
    if not isinstance(evidence_quotes, list):
        evidence_quotes = []
        errors.append("Invalid evidence_quotes field.")

    evidence = evidence or []
    excerpt_by_url = {
        item.get("url"): " ".join(
            str(item.get(k, "")) for k in ("title", "search_snippet", "extracted_page_excerpt")
        )
        for item in evidence
    }

    valid_quotes: list[dict[str, str]] = []
    for item in evidence_quotes:
        if not isinstance(item, dict):
            errors.append("Malformed evidence quote.")
            continue
        quote_url, quote_text = item.get("url"), item.get("quote")
        excerpt = excerpt_by_url.get(quote_url)
        if (
            not isinstance(quote_text, str)
            or not quote_text.strip()
            or excerpt is None
            or _normalized(quote_text) not in _normalized(excerpt)
        ):
            errors.append(
                "Evidence quote is empty, inexact, or not from its cited excerpt."
            )
            continue
        valid_quotes.append({"url": quote_url, "quote": quote_text})

    if model_status in {"supported_as_of_retrieval", "contradictory", "mixed"} and not valid_quotes:
        errors.append(
            "No exact, verifiable quote was supplied; the model label cannot be used."
        )

    # v2 fail-closed self-contradiction downgrade. Strong contradiction words
    # always downgrade "supported". Temporal/change words ("reclassified",
    # "no longer", "was once") downgrade only when the claim is not itself
    # past-tense/historical (or when the claim is unknown -> fail closed).
    historical_claim = _is_historical_claim(claim)
    self_contradiction = bool(
        model_status == "supported_as_of_retrieval"
        and (
            CONTRADICTION_PATTERN.search(rationale)
            or (TEMPORAL_CONTRADICTION_PATTERN.search(rationale) and not historical_claim)
        )
    )
    if self_contradiction:
        consistency_warnings.append(
            "Self-contradiction: the rationale conflicts with a 'supported' "
            "label (not supported / contradict / reclassified / no longer / "
            "was once). Downgraded to 'insufficient' for human review; the "
            "model score is hidden."
        )

    failed = bool(errors) or self_contradiction
    candidate_status = model_status if model_status in VALID_STATUSES else None

    return {
        # Fail-closed: any error or self-contradiction cannot pass as the model label.
        "status": "insufficient" if failed else model_status,
        "candidate_status": candidate_status,
        "model_status": model_status,
        "status_source": "validator_fallback" if failed else "model",
        "validation_state": "failed" if failed else "format_and_citation_checks_passed",
        "review_state": "human_review_required",
        "status_is_unverified_candidate": True,
        # Score hidden on failure and on contradiction; never a calibrated estimate.
        "evidence_match_score": None if failed else score,
        "model_evidence_match_score": score,
        "rationale": rationale,
        "sources": sources,
        "evidence_quotes": valid_quotes,
        "manual_review_required": True,
        "validation_warnings": errors + consistency_warnings
        or [
            "Format and citation checks do not determine whether the claim "
            "follows from the evidence; human review is required."
        ],
    }

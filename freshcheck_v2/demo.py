#!/usr/bin/env python3
"""FreshCheck v2 — one-command offline demo (no network, no keys).

Run:

  python3 -m freshcheck_v2.demo

Case A — recorded Pluto false positive (present tense):
  claim "Pluto is the ninth planet...", model said supported (score 100)
  with no quote while saying Pluto was reclassified.
  Expected: blocked -> status insufficient, score hidden, human review.

Case B — illustrative historical claim WITH an exact verbatim quote:
  claim "Pluto was long considered...", assessment quotes the source
  excerpt exactly. This assessment is constructed for the demo to show
  the passing path; it is not a recorded model output.
  Expected: format/citation checks pass, label kept as unverified
  candidate, human review still required.

This is triage, not a truth verdict. Passing format checks does not
show the claim follows from the evidence.
"""
from __future__ import annotations

import json
from pathlib import Path

from .checker import evidence_from_case, load_known_cases
from .validator import validate_assessment

ROOT = Path(__file__).resolve().parent


def _summary(title: str, claim: str, result: dict) -> None:
    print(f"\n=== {title} ===")
    print(f"claim: {claim}")
    print(f"status: {result['status']}  (model said: {result['model_status']})")
    print(f"validation: {result['validation_state']}  ({result['status_source']})")
    score = result["evidence_match_score"]
    print(f"score: {score if score is not None else 'hidden (model said ' + str(result['model_evidence_match_score']) + ')'}")
    print(f"review: {result['review_state']}  manual_review_required={result['manual_review_required']}  unverified={result['status_is_unverified_candidate']}")
    for warning in result["validation_warnings"]:
        print(f"note: {warning}")


def main() -> int:
    cases = load_known_cases()

    # --- Case A: recorded false positive, blocked -------------------------
    case_a = cases["pluto-present-tense"]
    claim_a, evidence_a = evidence_from_case(case_a)
    raw_a = (ROOT / "fixtures" / "pluto-present-tense_model.json").read_text(encoding="utf-8")
    allowed_a = {item.get("url") for item in evidence_a if item.get("url")}
    result_a = validate_assessment(raw_a, allowed_a, evidence_a, claim=claim_a)
    _summary("A: pluto-present-tense (recorded 1.5B output)", claim_a, result_a)
    assert result_a["status"] == "insufficient", result_a
    assert result_a["validation_state"] == "failed", result_a
    assert result_a["evidence_match_score"] is None, result_a
    assert result_a["model_evidence_match_score"] == 100, result_a
    assert result_a["review_state"] == "human_review_required", result_a

    # --- Case B: historical + exact quote, passes format checks -----------
    case_b = cases["pluto-historical"]
    claim_b, evidence_b = evidence_from_case(case_b)
    url_b = case_b["source_url"]
    quote_b = "Pluto was long considered our ninth planet"
    assert quote_b in case_b["source_excerpt"], case_b["source_excerpt"]
    raw_b = json.dumps({
        "status": "supported_as_of_retrieval",
        "evidence_match_score": 90,
        "rationale": "The source states Pluto was long considered the ninth planet before it was reclassified.",
        "sources": [url_b],
        "evidence_quotes": [{"url": url_b, "quote": quote_b}],
    })
    allowed_b = {item.get("url") for item in evidence_b if item.get("url")}
    result_b = validate_assessment(raw_b, allowed_b, evidence_b, claim=claim_b)
    _summary("B: pluto-historical with exact quote (illustrative)", claim_b, result_b)
    assert result_b["status"] == "supported_as_of_retrieval", result_b
    assert result_b["validation_state"] == "format_and_citation_checks_passed", result_b
    assert result_b["evidence_match_score"] == 90, result_b
    assert result_b["manual_review_required"] is True, result_b

    print("\nDemo OK: blocked false positive (score hidden) vs passed format checks (still human review).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

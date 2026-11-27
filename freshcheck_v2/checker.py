#!/usr/bin/env python3
"""FreshCheck v2 — one-claim checker (offline-first).

Inputs: a claim, evidence (canned, a JSON file, or live Tavily keyless
search), and a model assessment (JSON text, a file, or a local model via
Bifrost/Ollama). Output: the validated result as JSON.

This is triage, not a truth verdict. Every result is an unverified
candidate and needs human review; the 0–100 score is uncalibrated.

Examples:
  # Offline Pluto regression (no network):
  python3 -m freshcheck_v2.checker --canned pluto-present-tense

  # Canned evidence + your own model JSON file:
  python3 -m freshcheck_v2.checker --claim "..." \
      --evidence-json my_evidence.json --model-json my_assessment.json

  # Live evidence via Tavily keyless + local model through Bifrost:
  python3 -m freshcheck_v2.checker --claim "..." --tavily --local-model

Only pass public, non-sensitive claims. If Tavily is rate-limited, stop —
no key or payment is needed for the offline path.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .validator import validate_assessment

ROOT = Path(__file__).resolve().parent
TAVILY_SEARCH = "https://api.tavily.com/search"
DEFAULT_BIFROST = "http://127.0.0.1:8080"
DEFAULT_MODEL = "ollama/llama3.2:3b"


def _post_json(url: str, payload: dict, headers: dict | None = None) -> dict:
    request_headers = {
        "Content-Type": "application/json",
        "User-Agent": "FreshCheck-v2/1.0",
    }
    if headers:
        request_headers.update(headers)
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=request_headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=90) as response:
        return json.loads(response.read().decode("utf-8"))


def load_known_cases() -> dict[str, dict[str, Any]]:
    data = json.loads((ROOT / "known_answer_cases.json").read_text(encoding="utf-8"))
    return {case["id"]: case for case in data["cases"]}


def unwrap_raw_output(text: str) -> str:
    """Accept either a raw model JSON or a stored fresh-fixture wrapper.

    Fresh fixtures are {model, generated_at_utc, case_id, prompt_system,
    raw_output}; unwrap to the verbatim raw_output so they are reproducible
    from the CLI. Anything else is returned unchanged (validator fails closed).
    """
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, ValueError):
        return text
    if isinstance(data, dict) and isinstance(data.get("raw_output"), str):
        return data["raw_output"]
    return text


def evidence_from_case(case: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    claim = case["claim"]
    evidence = [
        {
            "url": case["source_url"],
            "title": "",
            "search_snippet": case["source_excerpt"],
            "extracted_page_excerpt": "",
        }
    ]
    return claim, evidence


def load_evidence_json(path: str) -> list[dict[str, Any]]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict) and "evidence" in data:
        data = data["evidence"]
    if not isinstance(data, list) or not data:
        raise ValueError("Evidence JSON must be a non-empty list (or {\"evidence\": [...]}).")
    return data


def fetch_tavily(claim: str) -> list[dict[str, Any]]:
    search = _post_json(
        TAVILY_SEARCH,
        {"query": claim, "max_results": 3},
        {"X-Tavily-Access-Mode": "keyless"},
    )
    bundle: list[dict[str, Any]] = []
    for item in (search.get("results") or [])[:3]:
        bundle.append(
            {
                "url": str(item.get("url", "")),
                "title": str(item.get("title", ""))[:300],
                "search_snippet": str(item.get("content", ""))[:1200],
                "extracted_page_excerpt": "",
            }
        )
    return bundle


def ask_local_model(claim: str, evidence: list[dict[str, Any]]) -> str:
    base = os.environ.get("BIFROST_URL", DEFAULT_BIFROST).rstrip("/")
    model = os.environ.get("BIFROST_MODEL", DEFAULT_MODEL)
    system = (
        "You are a cautious evidence-triage assistant. Return one JSON object "
        "with status (supported_as_of_retrieval, contradictory, mixed, "
        "insufficient), evidence_match_score (0-100, uncalibrated), rationale, "
        "sources (URLs from the evidence only), evidence_quotes "
        "([{url, quote}] with quotes copied verbatim). Do not infer facts "
        "not present. This is not a truth verdict."
    )
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "claim": claim,
                        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
                        "evidence": evidence,
                    },
                    ensure_ascii=False,
                ),
            },
        ],
        "temperature": 0,
        "stream": False,
    }
    response = _post_json(base + "/v1/chat/completions", payload)
    choices = response.get("choices") or []
    if not choices:
        raise RuntimeError("Bifrost returned no model choices. Check the local Ollama model.")
    content = (choices[0].get("message") or {}).get("content")
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("Bifrost returned an empty model response.")
    return content.strip()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="FreshCheck v2 one-claim guarded triage.")
    parser.add_argument("--claim", help="Public, non-sensitive claim to check.")
    parser.add_argument("--canned", metavar="CASE_ID", help="Use a canned case (e.g. pluto-present-tense).")
    parser.add_argument("--evidence-json", help="Path to evidence JSON (list or {\"evidence\": [...]}).")
    parser.add_argument("--model-json", help="Path to a file holding the raw model assessment JSON text.")
    parser.add_argument("--tavily", action="store_true", help="Fetch live evidence via Tavily keyless search.")
    parser.add_argument("--local-model", action="store_true", help="Ask the local model through Bifrost/Ollama.")
    parser.add_argument("--save", metavar="PATH", help="Also write the validated result to this file.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    cases = load_known_cases()
    evidence: list[dict[str, Any]] = []
    claim = args.claim

    if args.canned:
        if args.canned not in cases:
            raise SystemExit(f"Unknown canned case: {args.canned}. Known: {sorted(cases)}")
        claim, evidence = evidence_from_case(cases[args.canned])
        if not args.claim:
            args.claim = claim

    if args.evidence_json:
        evidence = load_evidence_json(args.evidence_json)

    if args.tavily:
        if not args.claim:
            raise SystemExit("--tavily needs --claim.")
        evidence = fetch_tavily(args.claim)

    if not args.claim:
        raise SystemExit("Provide --claim (or --canned).")
    if not evidence:
        raise SystemExit("No evidence. Use --canned, --evidence-json, or --tavily.")

    if args.model_json:
        raw = unwrap_raw_output(Path(args.model_json).read_text(encoding="utf-8"))
    elif args.local_model:
        raw = ask_local_model(args.claim, evidence)
    elif args.canned:
        # Default offline demo: use the recorded 1.5B false-positive for the canned case.
        fixture = ROOT / "fixtures" / f"{args.canned}_model.json"
        if not fixture.exists():
            fresh = ROOT / "fixtures" / f"{args.canned}_fresh_model.json"
            if fresh.exists():
                raw = unwrap_raw_output(fresh.read_text(encoding="utf-8"))
            else:
                raise SystemExit(
                    f"No recorded model output for {args.canned}; pass --model-json or --local-model."
                )
        else:
            raw = fixture.read_text(encoding="utf-8")
    else:
        raise SystemExit("Provide --model-json, --local-model, or --canned (recorded output).")

    allowed = {item.get("url") for item in evidence if item.get("url")}
    validated = validate_assessment(raw, allowed, evidence, claim=args.claim)
    validated.update(
        {
            "claim": args.claim,
            "assessment_is_unverified_model_output": True,
            "disclaimer": (
                "Triage suggestion only — not a verified fact. Open the cited "
                "sources and judge them yourself. The score is uncalibrated."
            ),
        }
    )
    text = json.dumps(validated, ensure_ascii=False, indent=2)
    if args.save:
        Path(args.save).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

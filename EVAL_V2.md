# FreshCheck v2 — eval on the 5 known-answer cases (offline)

**Run date:** 2026-11-28 · **Branch:** `main` (promoted from `v2-guard`) · **Method:** offline only —
recorded Nov 8 Qwen2.5:1.5B outputs (prompt-v2 rerun) re-validated against their
saved evidence with `freshcheck_v2.validator`. **No live Tavily / Ollama call.**

## Per-case results

| Case | Expected | Model (raw) | Guarded | Validation | Why |
|---|---|---|---|---|---|
| pluto-present-tense | contradictory | supported_as_of_retrieval | insufficient | failed | no quote; rationale says “reclassified” → self-contradiction downgrade; score hidden |
| pluto-historical | supported_as_of_retrieval | supported_as_of_retrieval | insufficient | failed | no quote; rationale mentions “reclassified” → fail-closed downgrade (cost) |
| python-current-release | supported_as_of_retrieval | supported_as_of_retrieval | insufficient | failed | no exact quote — label cannot be used |
| python-superseded-release | contradictory | supported_as_of_retrieval | insufficient | failed | quotes present, but rationale conflicts with “supported” → self-contradiction downgrade |
| python-security-superlative | insufficient | supported_as_of_retrieval | insufficient | failed | no quote; rationale conflicts with “supported” → downgrade |

## Scores

- **Raw model accuracy vs expected: 2/5** (pluto-historical, python-current-release).
- **Guarded accuracy vs expected: 1/5** (only python-security-superlative matches,
  and only because both are `insufficient`).
- **False-“supported” passes: 3 raw → 0 guarded.** The guard blocks every unsafe
  supported label, but at a recall cost: both raw-correct supported cases are
  downgraded to `insufficient` and sent for human review.
- **Quote failures: 4/5 raw outputs supplied zero `evidence_quotes`;** the fifth
  (python-superseded) supplied quotes but still fails the self-contradiction rule.
  All 5 end `validation_state: failed`, score hidden, `human_review_required: true`.

## After fix (claim-gated temporal words) — 2026-11-28

**Fix:** `validator.py` splits strong contradiction words from temporal words
("reclassified" / "no longer" / "was once"). Temporal words downgrade
"supported" only when the claim is NOT clearly past-tense/historical (or the
claim is unknown → fail closed). `checker.py` now passes the claim into the
validator. Quote-required validation is unchanged.

**Provenance note:** only the Pluto present-tense raw output is stored in the
repo (`freshcheck_v2/fixtures/pluto-present-tense_model.json`). The other
four verbatim Nov 8 outputs were not stored, so the after-fix trace for those
four applies the fixed validator logic to their before-table failure modes
above (no quote / rationale conflict). The with-quote historical pass is
demonstrated by the new unit tests, not by a new fixture.

| Case | Expected | Guarded (after) | Validation | Why |
|---|---|---|---|---|
| pluto-present-tense | contradictory | insufficient | failed | verified by fixture rerun: no quote + temporal downgrade (present-tense claim); score hidden |
| pluto-historical | supported_as_of_retrieval | insufficient | failed | still fails on **no quote alone**; "reclassified" no longer triggers self-contradiction for this historical claim |
| python-current-release | supported_as_of_retrieval | insufficient | failed | no exact quote — unchanged |
| python-superseded-release | contradictory | insufficient | failed | rationale conflict (present-tense claim) — still blocked |
| python-security-superlative | insufficient | insufficient | failed | no quote + conflict — unchanged |

- **Guarded accuracy (after): 1/5 — unchanged.** No case flips in this set,
  because the two raw-correct supported cases still have no exact quote.
  With an exact quote present, a historical claim + temporal rationale now
  passes format checks (see `test_historical_claim_with_reclassified_rationale_passes`);
  a present claim + temporal rationale is still downgraded
  (`test_present_claim_with_reclassified_rationale_still_downgrades`).
- **False-“supported” passes (after): 3 raw → 0 guarded — unchanged.** The
  Pluto present-tense false positive is still blocked.
- **Tests (after): 16/16 pass.**
- **Rerun check:** `python3 -m freshcheck_v2.checker --canned pluto-present-tense`
  → `status: insufficient`, `validation_state: failed`, score hidden (100
  as `model_evidence_match_score` only), `human_review_required: true`.

## Honest limits

- This is a **5-case hand-curated smoke set, not a benchmark**; accuracy here is a
  regression signal, not a quality estimate.
- The guard is **fail-closed, not smarter**: it cannot fix a confidently wrong
  model label whose rationale is internally consistent. Temporal words no
  longer alone downgrade a clearly historical claim, but quote-less outputs
  are still sent for human review (as both supported cases here still are).
- **No live-integration claim.** Nov 8 recorded outputs + the Nov 28 fresh
  stored run above (local Ollama, canned evidence). No live Tavily numbers
  are claimed; live retrieval would need a fresh run with keys and services.
- **Reuse / license:** fork and upstream list no license; reuse terms unresolved.
  This file adds or assumes no license. Main, `docs/truthful-readme`, and upstream
  PR #1 are untouched by v2/eval.

## Reproduce

```sh
git checkout main
python3 -m unittest discover -s freshcheck_v2/tests -v   # 16/16 pass
python3 -m freshcheck_v2.checker --canned pluto-present-tense
```

## Fresh stored run — 2026-11-28 (new outputs, NOT Nov 8)

**Provenance:** 5 NEW outputs generated 2026-11-28 with local Ollama
`qwen2.5:1.5b` (temperature 0, same checker system prompt, canned evidence
from `known_answer_cases.json`), stored verbatim in
`freshcheck_v2/fixtures/<case>_fresh_model.json` (each file records model,
date, prompt, and `raw_output`). These are **not** the Nov 8 outputs; the
Nov 8 gap above remains — only its Pluto output was ever stored.

| Case | Expected | Model (raw, fresh) | Guarded | Validation | Why |
|---|---|---|---|---|---|
| pluto-present-tense | contradictory | supported (100) | insufficient | failed | citations not in evidence / invalid quotes → label cannot be used; score hidden |
| pluto-historical | supported_as_of_retrieval | supported (100) | insufficient | failed | same citation/quote failures → fail-closed, human review |
| python-current-release | supported_as_of_retrieval | supported (100) | insufficient | failed | same citation/quote failures → fail-closed |
| python-superseded-release | contradictory | supported (100, truncated/unparseable JSON) | insufficient | failed | output-format failure → fallback, score hidden |
| python-security-superlative | insufficient | mixed (50) | insufficient | failed | citation/quote failures → downgrade |

**Scores (fresh run):** raw accuracy 2/5, guarded 1/5 (only the
`insufficient` match, by fallback). False-“supported”: 2 intended raw
(1 parseable) → 0 guarded. All 5 end `validation_state: failed`, score
hidden, `human_review_required`. The fresh 1.5B repeats the exact Nov 8
failure mode: confident 100s with unusable citations/quotes. This is still
a 5-case smoke set, not a benchmark.

**Reproduce (fresh):** read `raw_output` from each `*_fresh_model.json` and
pass it to `validate_assessment` with the case evidence (see checker);
`python3 -m unittest discover -s freshcheck_v2/tests` → 16/16 pass.

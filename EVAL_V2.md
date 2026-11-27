# FreshCheck v2 — eval on the 5 known-answer cases (offline)

**Run date:** 2026-11-28 · **Branch:** `v2-guard` · **Method:** offline only —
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

## Honest limits

- This is a **5-case hand-curated smoke set, not a benchmark**; accuracy here is a
  regression signal, not a quality estimate.
- The guard is **fail-closed, not smarter**: it cannot fix a confidently wrong
  model label whose rationale is internally consistent, and it downgrades true
  historical claims whose rationale mentions change words (“reclassified” etc.).
- **No live-integration claim.** Recorded 1.5B outputs only; any live Tavily/Ollama
  numbers would need a fresh run with keys and services.
- **Reuse / license:** fork and upstream list no license; reuse terms unresolved.
  This file adds or assumes no license. Main, `docs/truthful-readme`, and upstream
  PR #1 are untouched by v2/eval.

## Reproduce

```sh
git checkout v2-guard
python3 -m unittest discover -s freshcheck_v2/tests -v   # 11/11 pass
python3 -m freshcheck_v2.checker --canned pluto-present-tense
```

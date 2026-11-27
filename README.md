# FreshCheck: Experimental Stale-Answer Review

FreshCheck is an experimental stale-answer review for time-sensitive AI claims. v2 (current `main`) is a small offline guard: it takes one claim, its evidence, and a model assessment, then validates format, citations and exact quotes before anyone sees a result.

**Results need human source review — they are not verified facts.** Passing checks means quotes and citations line up, not that the claim follows from the evidence. Scores are uncalibrated and hidden on any downgrade.

## Demo

No network, no keys (offline, Python standard library only):

```sh
python3 -m freshcheck_v2.demo
```

Two cases:

- **A: `pluto-present-tense`** (recorded model output) — the model said "supported" (score 100) for "Pluto is the ninth planet" with no quote while its own rationale said Pluto was reclassified. v2 downgrades it to `insufficient`, hides the score, and flags `human_review_required`.
- **B: `pluto-historical` with exact quote** (illustrative assessment) — a clearly historical claim whose quote appears verbatim in the excerpt. It passes format/citation checks (`supported_as_of_retrieval`) but stays `manual_review_required` and unverified.

Single-case checker:

```sh
python3 -m freshcheck_v2.checker --canned pluto-present-tense
```

Full v2 notes: [README_V2.md](README_V2.md) · Eval: [EVAL_V2.md](EVAL_V2.md) · Code: [`freshcheck_v2/`](freshcheck_v2/)

## How the guard works

1. Quote-required: a `supported` label needs an exact, verifiable quote — the quote must appear verbatim (whitespace-normalized) in the cited evidence excerpt, and the cited URL must be one of the supplied sources.
2. Self-contradiction guard: `supported` is downgraded to `insufficient` (fail-closed, score hidden) when the model rationale says `not supported`, `does not support`, `contradict*`, etc. Temporal words ("reclassified" / "no longer" / "was once") only downgrade when the claim is not clearly past-tense/historical; unknown claims fail closed.
3. Every result is marked unverified and `manual_review_required`. A person still opens the sources and judges them.

## Tests

```sh
python3 -m unittest discover -s freshcheck_v2/tests -v
```

Currently 16/16 pass (stdlib, offline). Eval summary: Nov 8 run — raw 2/5, guarded 1/5, false-"supported" 3 -> 0; fresh Nov 28 run (5 stored fixtures in `freshcheck_v2/fixtures/*_fresh_model.json`) — raw 2/5, guarded 1/5, false-"supported" 2 -> 0 (1 parseable). This is a tiny hand-curated smoke set, not a benchmark. See [EVAL_V2.md](EVAL_V2.md) for the per-case tables and provenance (Nov 8 gap remains: only its Pluto output was ever stored; the Nov 28 fresh outputs are stored verbatim).

## Limits

- **Triage, not truth.** The guard is fail-closed, not smarter: it cannot fix a confidently wrong label whose rationale is internally consistent. Quote-less outputs go to human review.
- **Offline only.** No live Tavily or LLM verification is claimed by v2. Retrieval, if used, is snippets only — original pages are not fetched or authenticated.
- **Reuse / license:** this fork and upstream `yogeshx21/freshcheck` list no license; reuse terms are unresolved and this README adds or assumes none. Upstream PR #1 remains open.

## History: v1 prototype

The original FreshCheck prototype (LLM + Tavily web app with an optional Bifrost sidecar/MCP integration) is preserved on branch `main-v1-backup` (commit `59b0ae8`). It was a hackathon prototype whose model-generated verdicts and scores were suggestions, not verified facts. v2 is the current, guarded iteration on `main`; v1 stays available as history, not the entry point.

# FreshCheck v2 — fail-closed one-claim guard (experimental)

`freshcheck_v2/` is a small, offline-first one-claim checker on `main`
(promoted from branch `v2-guard`). It takes a claim, evidence, and a model assessment, then validates
the assessment format, citations, and exact quotes before anyone sees it.

## What it does

1. Reads evidence from canned cases, a JSON file, or live Tavily keyless
   search (`--tavily`).
2. Takes a model assessment from a JSON file, a recorded fixture, or a local
   model through Bifrost/Ollama (`--local-model`).
3. Requires an exact, verifiable quote: the quote must appear verbatim
   (whitespace-normalized) in the cited evidence excerpt, and the cited URL
   must be one of the supplied sources.
4. Downgrades `supported_as_of_retrieval` → `insufficient` (fail-closed,
   `status_source: validator_fallback`) when the model's own rationale says
   `not supported`, `does not support`, `contradict*`, etc., or says
   `reclassified` / `no longer` / `was once` for a claim that is not clearly
   historical. The model's score is hidden on any downgrade.
5. Marks every result `status_is_unverified_candidate: true` and
   `manual_review_required: true`. A person still opens the sources and judges
   them.

## Honest limits

- **Triage, not truth.** Passing format/citation checks does not show the
  claim follows from the evidence. Scores are uncalibrated; they are not
  probabilities or confidence.
- **Known result:** a Nov 8, 2026 run with Qwen2.5:1.5B matched only 2/5
  hand-curated cases, and 4 of 5 outputs omitted the required exact quotes.
  A fresh Nov 28 run (qwen2.5:1.5b, temp 0) repeats the same failure mode
  (raw 2/5, guarded 1/5, all 5 stored in `fixtures/*_fresh_model.json`).
  That failure is why quote-required validation exists. The 5 cases in
  `freshcheck_v2/known_answer_cases.json` are a tiny hand-curated smoke set,
  not a benchmark or accuracy estimate.
- **Fail-closed tradeoff:** temporal words ("reclassified" / "no longer" /
  "was once") downgrade `supported` only when the claim is not clearly
  past-tense/historical (or the claim is unknown). A clearly historical claim
  with an exact quote passes format checks; a quote-less output is still sent
  for human review. A present-tense claim contradicted by reclassification
  is still downgraded.
- **Retrieval note:** Tavily search returns snippets; this checker does not
  open or authenticate the original pages. `--local-model` needs a running
  Bifrost + local Ollama model. The offline path needs neither.
- **No live-integration claim.** v2 is a local CLI; it does not claim any
  production deployment, real-time freshness guarantee, or upstream
  (yogeshx21/freshcheck) integration.

## Demo (no network, no keys)

```sh
python3 -m freshcheck_v2.demo
```

Expected output, two cases:

- **A: `pluto-present-tense`** (recorded 1.5B output): model said
  `supported_as_of_retrieval` (score 100) with no quote while saying
  Pluto was reclassified. Demo shows `status: insufficient`,
  `validation: failed`, score hidden, `human_review_required`.
- **B: `pluto-historical` with exact quote** (illustrative assessment):
  historical past-tense claim whose quote appears verbatim in the
  excerpt. Demo shows `status: supported_as_of_retrieval`,
  `validation: format_and_citation_checks_passed`, score kept —
  still `manual_review_required` and unverified. Passing format
  checks does not show the claim follows from the evidence.

Single-case checker, same blocked result for case A:

```sh
python3 -m freshcheck_v2.checker --canned pluto-present-tense
```

The recorded 1.5B output called "Pluto is the ninth planet" `supported`
(score 100) while its own rationale said Pluto was reclassified, with no
quote. v2 downgrades it to `insufficient`, hides the score, and flags
`human_review_required`.

Tests (stdlib only, offline):

```sh
python3 -m unittest discover -s freshcheck_v2/tests -v
```

## Reuse and licensing

This code lives in Apihpih96's fork. GitHub lists no license for the fork
or upstream yogeshx21/freshcheck; reuse terms are unresolved and this
documentation adds or assumes no license. Upstream PR #1 remains open;
v2 now lives on `main` (v1 preserved on `main-v1-backup`).


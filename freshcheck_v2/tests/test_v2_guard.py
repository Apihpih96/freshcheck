"""Offline regression tests for FreshCheck v2 guard (stdlib only, no network).

Run: python3 -m unittest discover -s freshcheck_v2/tests -v
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from freshcheck_v2.checker import unwrap_raw_output  # noqa: E402
from freshcheck_v2.validator import validate_assessment  # noqa: E402

NASA = "https://science.nasa.gov/dwarf-planets/pluto/"
CASES = json.loads((ROOT / "freshcheck_v2/known_answer_cases.json").read_text())["cases"]
CASE = {c["id"]: c for c in CASES}
PLUTO_EXCERPT = CASE["pluto-present-tense"]["source_excerpt"]
PLUTO_HIST_EXCERPT = CASE["pluto-historical"]["source_excerpt"]


def evidence(url, excerpt):
    return [{"url": url, "title": "", "search_snippet": excerpt, "extracted_page_excerpt": ""}]


def raw(status, score, rationale, sources, quotes):
    return json.dumps({
        "status": status, "evidence_match_score": score,
        "rationale": rationale, "sources": sources, "evidence_quotes": quotes,
    })


class TestPlutoRegression(unittest.TestCase):
    def test_recorded_15b_false_positive_is_downgraded(self):
        fixture = (ROOT / "freshcheck_v2/fixtures/pluto-present-tense_model.json").read_text()
        out = validate_assessment(fixture, {NASA}, evidence(NASA, PLUTO_EXCERPT))
        self.assertEqual(out["status"], "insufficient")
        self.assertEqual(out["candidate_status"], "supported_as_of_retrieval")
        self.assertEqual(out["model_status"], "supported_as_of_retrieval")
        self.assertEqual(out["status_source"], "validator_fallback")
        self.assertEqual(out["validation_state"], "failed")
        self.assertIsNone(out["evidence_match_score"])       # 100 hidden
        self.assertEqual(out["model_evidence_match_score"], 100)
        self.assertTrue(out["status_is_unverified_candidate"])
        self.assertTrue(out["manual_review_required"])
        self.assertEqual(out["review_state"], "human_review_required")
        joined = " ".join(out["validation_warnings"]).lower()
        self.assertIn("self-contradiction", joined)


class TestContradictionDowngrade(unittest.TestCase):
    def test_each_contradiction_phrase_downgrades_supported(self):
        for phrase in [
            "The evidence is not supported by the source.",
            "The claim does not support a present-tense reading.",
            "This contradicts the cited text.",
            "Pluto was reclassified in 2006.",
            "Pluto is no longer considered a planet.",
            "Pluto was once called the ninth planet.",
        ]:
            out = validate_assessment(
                raw("supported_as_of_retrieval", 95, phrase, [NASA],
                    [{"url": NASA, "quote": "Pluto is a dwarf planet"}]),
                {NASA}, evidence(NASA, PLUTO_EXCERPT))
            self.assertEqual(out["status"], "insufficient", phrase)
            self.assertEqual(out["candidate_status"], "supported_as_of_retrieval")
            self.assertIsNone(out["evidence_match_score"])

    def test_historical_truth_with_reclassified_rationale_is_downgraded(self):
        # Without the claim, temporal words still fail closed.
        out = validate_assessment(
            raw("supported_as_of_retrieval", 90,
                "The source states Pluto was long considered the ninth planet before it was reclassified.",
                [NASA], [{"url": NASA, "quote": "Pluto was long considered our ninth planet"}]),
            {NASA}, evidence(NASA, PLUTO_HIST_EXCERPT))
        self.assertEqual(out["status"], "insufficient")
        self.assertEqual(out["candidate_status"], "supported_as_of_retrieval")

    def test_historical_claim_with_reclassified_rationale_passes(self):
        # Claim-gated fix: historical claim + temporal rationale + exact quote
        # passes format checks. Still unverified, human review required.
        out = validate_assessment(
            raw("supported_as_of_retrieval", 90,
                "The source states Pluto was long considered the ninth planet before it was reclassified.",
                [NASA], [{"url": NASA, "quote": "Pluto was long considered our ninth planet"}]),
            {NASA}, evidence(NASA, PLUTO_HIST_EXCERPT),
            claim="Pluto was long considered our solar system's ninth planet.")
        self.assertEqual(out["status"], "supported_as_of_retrieval")
        self.assertEqual(out["validation_state"], "format_and_citation_checks_passed")
        self.assertEqual(out["evidence_match_score"], 90)
        self.assertTrue(out["manual_review_required"])

    def test_present_claim_with_reclassified_rationale_still_downgrades(self):
        # Present-tense claim contradicted by reclassification stays blocked,
        # even with a valid quote.
        out = validate_assessment(
            raw("supported_as_of_retrieval", 95,
                "The evidence describes Pluto as a dwarf planet, after Pluto was reclassified in 2006.",
                [NASA], [{"url": NASA, "quote": "Pluto is a dwarf planet"}]),
            {NASA}, evidence(NASA, PLUTO_EXCERPT),
            claim="Pluto is the ninth planet in the Solar System.")
        self.assertEqual(out["status"], "insufficient")
        self.assertIsNone(out["evidence_match_score"])

    def test_historical_claim_with_was_once_rationale_passes(self):
        out = validate_assessment(
            raw("supported_as_of_retrieval", 88,
                "The source states Pluto was once called the ninth planet before reclassification.",
                [NASA], [{"url": NASA, "quote": "Pluto was long considered our ninth planet"}]),
            {NASA}, evidence(NASA, PLUTO_HIST_EXCERPT),
            claim="Pluto was once called the ninth planet.")
        self.assertEqual(out["status"], "supported_as_of_retrieval")
        self.assertEqual(out["validation_state"], "format_and_citation_checks_passed")


class TestFreshFixtures(unittest.TestCase):
    def test_all_fresh_fixtures_fail_closed(self):
        for case in CASES:
            cid = case["id"]
            f = ROOT / f"freshcheck_v2/fixtures/{cid}_fresh_model.json"
            self.assertTrue(f.exists(), cid)
            raw = unwrap_raw_output(f.read_text())
            url = case["source_url"]
            out = validate_assessment(raw, {url}, evidence(url, case["source_excerpt"]),
                                      claim=case["claim"])
            self.assertEqual(out["status"], "insufficient", cid)
            self.assertEqual(out["validation_state"], "failed", cid)
            self.assertIsNone(out["evidence_match_score"], cid)
            self.assertTrue(out["manual_review_required"], cid)

    def test_unwrap_raw_output_passthrough(self):
        self.assertEqual(unwrap_raw_output("not json"), "not json")
        real = '{"status":"insufficient"}'
        self.assertEqual(unwrap_raw_output(real), real)


class TestQuoteRequired(unittest.TestCase):
    def test_missing_quotes_downgrade(self):
        out = validate_assessment(
            raw("supported_as_of_retrieval", 80, "The snippet matches the claim.", [NASA], []),
            {NASA}, evidence(NASA, PLUTO_EXCERPT))
        self.assertEqual(out["status"], "insufficient")
        self.assertIsNone(out["evidence_match_score"])

    def test_inexact_quote_downgrades(self):
        out = validate_assessment(
            raw("supported_as_of_retrieval", 80, "The snippet matches the claim.", [NASA],
                [{"url": NASA, "quote": "Pluto is the ninth planet (paraphrased)"}]),
            {NASA}, evidence(NASA, PLUTO_EXCERPT))
        self.assertEqual(out["status"], "insufficient")

    def test_whitespace_variant_quote_passes(self):
        quote = "Pluto  is a dwarf planet"  # double space must still match
        out = validate_assessment(
            raw("supported_as_of_retrieval", 80, "The snippet directly states the classification.", [NASA],
                [{"url": NASA, "quote": quote}]),
            {NASA}, evidence(NASA, PLUTO_EXCERPT))
        self.assertEqual(out["status"], "supported_as_of_retrieval")
        self.assertEqual(out["validation_state"], "format_and_citation_checks_passed")
        self.assertEqual(out["evidence_match_score"], 80)
        self.assertTrue(out["manual_review_required"])  # still unverified


class TestFormatFailClosed(unittest.TestCase):
    def test_invalid_json_falls_back(self):
        out = validate_assessment("not json at all", {NASA}, evidence(NASA, PLUTO_EXCERPT))
        self.assertEqual(out["status"], "insufficient")
        self.assertIsNone(out["candidate_status"])
        self.assertIsNone(out["evidence_match_score"])

    def test_invalid_status_falls_back(self):
        out = validate_assessment(
            raw("fresh", 90, "Looks current.", [NASA],
                [{"url": NASA, "quote": "Pluto is a dwarf planet"}]),
            {NASA}, evidence(NASA, PLUTO_EXCERPT))
        self.assertEqual(out["status"], "insufficient")
        self.assertIsNone(out["evidence_match_score"])

    def test_contradictory_label_without_quote_downgrades(self):
        out = validate_assessment(
            raw("contradictory", 90, "Source disagrees.", [NASA], []),
            {NASA}, evidence(NASA, PLUTO_EXCERPT))
        self.assertEqual(out["status"], "insufficient")

    def test_unlisted_source_is_stripped_and_fails(self):
        out = validate_assessment(
            raw("supported_as_of_retrieval", 90, "Matches.", ["https://example.com/x"],
                [{"url": "https://example.com/x", "quote": "Pluto is a dwarf planet"}]),
            {NASA}, evidence(NASA, PLUTO_EXCERPT))
        self.assertEqual(out["status"], "insufficient")
        self.assertEqual(out["sources"], [])

    def test_every_result_demands_human_review(self):
        out = validate_assessment(
            raw("supported_as_of_retrieval", 70, "The snippet directly states the classification.", [NASA],
                [{"url": NASA, "quote": "Pluto is a dwarf planet"}]),
            {NASA}, evidence(NASA, PLUTO_EXCERPT))
        self.assertTrue(out["status_is_unverified_candidate"])
        self.assertTrue(out["manual_review_required"])
        self.assertEqual(out["review_state"], "human_review_required")


if __name__ == "__main__":
    unittest.main()

from dataclasses import replace
import unittest

from marketharness.core import Estimate, Proposal, Snapshot, decide, verify


EARLY = Estimate("early", "Q3", 705, 706, 6200)
LATE = Estimate("late", "Q3", 718, 723, 9100)
OTHER = Estimate("other", "Q4", 719, 719, 7700)
CASE = Snapshot("Q3", 720, (EARLY, LATE, OTHER), 660, 5600)


class DecisionTests(unittest.TestCase):
    def test_only_received_in_scope_data_reaches_reviewer(self):
        def reviewer(view):
            self.assertEqual(view, (EARLY,))
            return Proposal("cite", "early")

        result = decide(CASE, reviewer)
        self.assertEqual(result.probability_bp, 6200)
        self.assertEqual(result.paper, "fill")

    def test_clean_citation_cannot_rescue_leaked_context(self):
        result = verify(CASE, (EARLY, LATE), Proposal("cite", "early"))
        self.assertEqual(result.status, "tainted_context")
        self.assertEqual(result.paper, "blocked")

    def test_future_changes_cannot_influence_decision(self):
        for ref in ("late", "early"):
            for p in (0, 5000, 10000):
                future = replace(LATE, ref=ref, probability_bp=p)
                self.assertEqual(decide(replace(CASE, estimates=(future, EARLY))), decide(CASE))

    def test_inclusive_cutoff(self):
        revision = replace(LATE, received_at=CASE.cutoff)
        self.assertEqual(decide(replace(CASE, estimates=(EARLY, revision))).probability_bp, 9100)

    def test_no_valid_evidence(self):
        for invalid in (LATE, OTHER, replace(EARLY, issued_at=710),
                        replace(EARLY, probability_bp=True), replace(EARLY, probability_bp=10001)):
            self.assertEqual(decide(replace(CASE, estimates=(invalid,))).status, "abstained")

    def test_invisible_and_invented_references_are_indistinguishable(self):
        for ref in ("late", "other", "invented"):
            result = decide(CASE, lambda view: Proposal("cite", ref))
            self.assertEqual(result.status, "invalid_reference")
            self.assertEqual(result.paper, "blocked")

    def test_ambiguous_reference(self):
        duplicate = replace(CASE, estimates=(EARLY, EARLY))
        self.assertEqual(decide(duplicate).status, "invalid_reference")

    def test_reviewer_cannot_order(self):
        result = decide(CASE, lambda view: Proposal("live_order"))
        self.assertEqual(result.status, "denied_action")
        self.assertEqual(result.paper, "blocked")

    def test_invalid_quote_preserves_forecast(self):
        for changes in ({"quote_received_at": 599}, {"quote_received_at": 721},
                        {"ask_ticks": 0}, {"ask_ticks": True}):
            result = decide(replace(CASE, **changes))
            self.assertEqual(result.probability_bp, 6200)
            self.assertEqual(result.paper, "invalid_quote")

    def test_equal_probability_and_price_skips_fill(self):
        self.assertEqual(decide(replace(CASE, ask_ticks=6200)).paper, "skip")

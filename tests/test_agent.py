import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "agent"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "grader"))
import evidence  # noqa: E402
import sentinel  # noqa: E402


def base(n, med, lo, hi):
    return {"n": n, "sufficient": n >= 15, "min_observations": 15,
            "median_difference": med, "difference_ci95": [lo, hi]}


class DecisionTest(unittest.TestCase):
    def test_abstains_on_thin_evidence(self):
        self.assertEqual(sentinel.decide(base(3, -0.5, -0.9, -0.1))[0], "ABSTAIN")

    def test_avoid_needs_interval_below_zero(self):
        self.assertEqual(sentinel.decide(base(40, -0.05, -0.09, -0.01))[0], "AVOID")
        self.assertEqual(sentinel.decide(base(40, -0.05, -0.09, 0.02))[0], "NEUTRAL")

    def test_momentum(self):
        self.assertEqual(sentinel.decide(base(40, 0.06, 0.01, 0.1))[0], "MOMENTUM_OK")

    def test_as_of_hides_the_future(self):
        g = {"snapshot": "s", "recorded_at": "2026-12-06T10:00:00Z", "control_rule": 2, "pools": [
            {"cohort": "trending", "pool_address": "A", "trending_rank": 1, "first_appearance": True,
             "horizons": {"24h": {"return": -0.1}}},
            {"cohort": "control", "pool_address": "B", "matched_to_trending_pool": "A",
             "horizons": {"24h": {"return": 0.0}}}]}
        t0 = evidence.parse_ts(g["recorded_at"]).timestamp()
        self.assertEqual(len(evidence.pairs([g], "24h", as_of=t0 + 3600)), 0)
        self.assertEqual(len(evidence.pairs([g], "24h", as_of=t0 + 90000)), 1)
        self.assertAlmostEqual(evidence.pairs([g], "24h")[0]["diff"], -0.1)


if __name__ == "__main__":
    unittest.main()

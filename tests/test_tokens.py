import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "dejavu"))
import tokens  # noqa: E402

CFG = {"min_volume_usd": 100, "horizon_hours": 24, "warn_low_volume_usd": 100,
       "warn_up_24h_pct": 100, "warn_down_24h_pct": -30, "warn_turnover": 1.0}


def coin(i, vol, change, cap=1000):
    return {"id": i, "total_volume": vol, "market_cap": cap, "price_change_percentage_24h": change}


class TokensTest(unittest.TestCase):
    def test_warnings(self):
        self.assertEqual(tokens.kpis(coin("a", 50, -40), CFG)["warnings"], ["LOW_VOLUME", "FALLING_HARD"])
        self.assertEqual(tokens.kpis(coin("a", 2000, 150), CFG)["warnings"], ["ALREADY_UP_A_LOT", "EXTREME_TURNOVER"])

    def test_score_skips_listed_and_thin(self):
        s = tokens.scores([coin("a", 200, 1), coin("b", 900, -50), coin("c", 10, 99), coin("d", 900, 80)], {"d"}, CFG)
        self.assertEqual(sorted(s), ["a", "b"])
        self.assertGreater(s["b"], s["a"])

    def test_only_matured_predictions_are_scored_against_the_base_rate(self):
        rec = {"at": "2026-12-08T00:00:00Z", "eligible": 4, "eligible_ids": list("abcd"),
               "picks": [{"id": "a", "price": 10}]}
        t = tokens.ts(rec["at"])
        history = [(t + 3600, {"a"})]
        self.assertEqual(tokens.score_log([rec], history, [], t + 3600, CFG)["picks"], 0)
        r = tokens.score_log([rec], history, [(t + 86400, {"a": 12})], t + 90000, CFG)
        self.assertEqual((r["hit_rate"], r["base_rate"]), (1.0, 0.25))
        self.assertAlmostEqual(r["median_move"], 0.2)


if __name__ == "__main__":
    unittest.main()

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "grader"))
import grade  # noqa: E402

T0, TARGET = 1000020, 1000020 + 3600


def candle(ts, close):
    return [ts, close, close, close, close, 1.0]


class GradeTest(unittest.TestCase):
    def test_return_uses_last_complete_candle(self):
        r = grade.evaluate([candle(TARGET - 60, 1.5), candle(TARGET, 9.0)], 1.0, T0, TARGET)
        self.assertEqual(r["status"], "ok")
        self.assertAlmostEqual(r["return"], 0.5)

    def test_no_trades_after_entry_has_no_return(self):
        r = grade.evaluate([candle(T0 - 600, 2.0)], 1.0, T0, TARGET)
        self.assertEqual((r["status"], r["return"]), ("no_trades_after_entry", None))

    def test_no_data(self):
        self.assertEqual(grade.evaluate([], 1.0, T0, TARGET)["status"], "no_data")

    def test_summary_pairs(self):
        def row(cohort, addr, match, ret):
            return {"cohort": cohort, "pool_address": addr, "matched_to_trending_pool": match,
                    "first_appearance": True, "trending_rank": 3,
                    "horizons": {"1h": {"status": "ok", "return": ret}}}
        s = grade.summarise([{"pools": [row("trending", "A", None, -0.2),
                                        row("control", "B", "A", 0.1)]}])
        scope = s["1h"]["first_appearances"]
        self.assertAlmostEqual(scope["pair_difference"]["median"], -0.3)
        self.assertEqual(scope["trending"]["share_negative"], 1.0)
        self.assertEqual(s["6h"]["all_appearances"]["trending"]["n"], 0)


if __name__ == "__main__":
    unittest.main()

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "agent"))
sys.path.insert(0, str(ROOT / "grader"))
import exit_checks  # noqa: E402
import paper_ledger  # noqa: E402

POLICY = {"cost_round_trip": 0.01, "position_usd": 100, "exit_horizon_hours": 24, "policy_version": 1}


def decision(pool):
    return {"snapshot": "s", "pool_address": pool, "action": "SKIP", "reason": "r",
            "decided_for": "2026-12-08T16:00:00Z", "pool_name": pool}


def grades(results):
    return [{"snapshot": "s", "pools": [
        {"cohort": "trending", "pool_address": pool, "horizons": {"24h": h}} for pool, h in results.items()]}]


def result(ret, ts=60, volume=None):
    h = {"status": "ok", "return": ret, "last_candle_ts": ts}
    if volume is not None:
        h["exit_minute_volume_usd"] = volume
    return h


class OutlierTest(unittest.TestCase):
    decisions = [decision(p) for p in ("dust", "real", "new", "unknown")]
    results = grades({"dust": result(1000.01), "real": result(0.11),
                      "new": result(9.5, volume=500), "unknown": result(20.0)})
    checks = {("dust", 60): 0.08}

    def table(self):
        return paper_ledger.ledger(self.decisions, self.results, POLICY, checks=self.checks)

    def test_extreme_exits_stay_in_the_original_figures(self):
        x = self.table()["table"]["ALL"]["24h"]
        self.assertEqual(x["graded"], 4)
        self.assertAlmostEqual(x["mean_net"], (1000 + 0.1 + 9.49 + 19.99) / 4)

    def test_every_extreme_exit_is_listed_with_its_volume(self):
        rows = self.table()["extreme"]
        self.assertEqual([(r["pool_name"], r["exit_minute_volume_usd"]) for r in rows],
                         [("dust", 0.08), ("new", 500), ("unknown", None)])

    def test_trimmed_mean_drops_the_extremes(self):
        xs = [-1.0] + [0.0] * 18 + [1000.0]
        self.assertAlmostEqual(paper_ledger.trimmed_mean(xs), 0.0)
        self.assertEqual(paper_ledger.trim_count(len(xs)), 1)

    def test_only_unchecked_extreme_minutes_are_looked_up(self):
        self.assertEqual(exit_checks.wanted(self.decisions, self.results, self.checks), [("unknown", 60)])


if __name__ == "__main__":
    unittest.main()

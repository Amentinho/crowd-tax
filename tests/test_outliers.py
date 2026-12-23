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
                      "new": result(-0.09, volume=500), "unknown": result(0.31)})
    checks = {("dust", 60): 0.08, ("real", 60): 4000.0}

    def table(self):
        return paper_ledger.ledger(self.decisions, self.results, POLICY, checks=self.checks)

    def test_original_figures_are_unchanged(self):
        x = self.table()["table"]["ALL"]["24h"]
        self.assertEqual(x["graded"], 4)
        self.assertAlmostEqual(x["mean_net"], (1000 + 0.1 - 0.1 + 0.3) / 4)

    def test_unsellable_exit_is_left_out_or_written_off_and_listed(self):
        out = self.table()
        x = out["table"]["ALL"]["24h"]
        self.assertEqual((x["unsellable"], x["unchecked"]), (1, 1))
        self.assertAlmostEqual(x["without_unsellable"]["mean_net"], 0.1)
        self.assertAlmostEqual(x["unsellable_as_loss"]["mean_net"], (0.1 - 0.1 + 0.3 - 1) / 4)
        self.assertEqual([r["pool_name"] for r in out["excluded"]], ["dust"])

    def test_trimmed_mean_drops_the_extremes(self):
        self.assertAlmostEqual(paper_ledger.trimmed_mean([-1.0] + [0.0] * 18 + [1000.0]), 0.0)

    def test_only_unchecked_minutes_are_looked_up(self):
        self.assertEqual(exit_checks.wanted(self.decisions, self.results, self.checks), [("unknown", 60)])


if __name__ == "__main__":
    unittest.main()

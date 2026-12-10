import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "dejavu"))
import guard_test  # noqa: E402

CFG = {"horizon": "1h", "no_trade_return": -1.0, "min_per_group": 20, "resamples": 500, "seed": 7,
       "start_utc": "2026-12-10T18:05:00Z", "end_utc": "2026-12-14T00:00:00Z",
       "read_at_utc": "2026-12-14T03:00:00Z"}


def data(n, kind, ret, at="2026-12-11T00:00:00Z"):
    events = [{"event": kind, "at": at, "snapshot": "s", "pool_address": "%s%d" % (kind, i)} for i in range(n)]
    outcomes = {("s", e["pool_address"]): {"1h": {"return": ret}} for e in events}
    return events, outcomes


class GuardTest(unittest.TestCase):
    def run_report(self, allowed, refused, now="2026-12-14T04:00:00Z"):
        return guard_test.report(allowed[0] + refused[0], {**allowed[1], **refused[1]}, CFG, now)

    def test_no_result_before_the_reading_time(self):
        r = self.run_report(data(25, "enter", 0.1), data(25, "refused", -0.1), "2026-12-13T00:00:00Z")
        self.assertEqual(r["status"], "collecting")
        self.assertNotIn("difference", r)
        self.assertNotIn("median", r["allowed"])

    def test_holds_only_when_the_interval_is_above_zero(self):
        self.assertEqual(self.run_report(data(25, "enter", 0.1), data(25, "refused", -0.1))["answer"], "holds")
        self.assertEqual(self.run_report(data(25, "enter", 0.0), data(25, "refused", 0.0))["answer"], "does not hold")

    def test_small_groups_and_checks_outside_the_window(self):
        early = data(25, "enter", 0.1, at="2026-12-09T00:00:00Z")
        r = self.run_report(early, data(25, "refused", -0.1))
        self.assertEqual((r["answer"], r["allowed"]["n"]), ("not enough", 0))

    def test_no_trades_counts_as_total_loss(self):
        events, _ = data(1, "refused", 0)
        got, _ = guard_test.sample(events, {("s", "refused0"): {"1h": {"return": None, "status": "no_trades_after_entry"}}},
                                   CFG, CFG["start_utc"], CFG["end_utc"])
        self.assertEqual(got["refused"], [-1.0])


if __name__ == "__main__":
    unittest.main()

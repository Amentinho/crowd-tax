import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "dejavu"))
import gem_study  # noqa: E402

CFG = {"min_volume_usd": 100, "running_pct": 50, "early_pct": 10, "turnover_min": 1, "small_cap_usd": 1000,
       "surge_multiple": 3, "surge_hours": 6, "jump_up": 0.5, "crash_down": 0.5, "window_hours": 24}


def row(hour, price, volume=500, cap=400, change=60):
    return (hour * 3600, {"current_price": price, "total_volume": volume, "market_cap": cap,
                          "price_change_percentage_24h": change})


class GemTest(unittest.TestCase):
    def test_signals_use_only_what_was_known(self):
        rows = [row(0, 1, volume=100), row(6, 1, volume=400)]
        self.assertEqual(gem_study.signals(rows, 1, CFG),
                         {"all", "running", "turnover", "small", "small_busy", "surge"})
        self.assertNotIn("surge", gem_study.signals(rows, 0, CFG))

    def test_outcome_stays_inside_the_window(self):
        rows = [row(0, 1), row(1, 0.4), row(23, 1.2), row(40, 9)]
        self.assertEqual(gem_study.outcome(rows, 0, CFG),
                         {"jumped": False, "crashed": True, "end": 1.2 - 1})
        self.assertIsNone(gem_study.outcome(rows, 3, CFG))


if __name__ == "__main__":
    unittest.main()

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "dejavu"))
import features  # noqa: E402

H = 3600
CFG = {"alive_window_hours": 24, "alive_min_volume_usd": 1000,
       "alive_min_share_of_early_daily_volume": 0.2, "early_window_hours": 72}
T0 = 1_000_000 * H  # an hour boundary


def candle(hour, close, volume, open_=None):
    return [T0 + hour * H, open_ if open_ is not None else close, close, close, close, volume]


class FeatureTest(unittest.TestCase):
    def test_return_drawdown_volume_trend(self):
        rows = [candle(0, 1.0, 100, open_=1.0), candle(1, 2.0, 100), candle(2, 1.0, 100),
                candle(3, 1.5, 300)]
        f = features.window_features(rows, T0, 4, now_ts=T0 + 10 * H)
        self.assertAlmostEqual(f["price_return"], 0.5)
        self.assertAlmostEqual(f["max_drawdown"], -0.5)  # 2.0 down to 1.0
        self.assertEqual(f["volume_usd"], 600)
        self.assertAlmostEqual(f["volume_trend"], (400 - 200) / 600)
        self.assertIsNone(f["liquidity_usd"])

    def test_no_candles_stays_missing(self):
        f = features.window_features([], T0, 24, now_ts=T0 + 100 * H)
        self.assertIsNone(f["price_return"])
        self.assertIsNone(f["volume_usd"])
        self.assertEqual(f["n_candles"], 0)

    def test_alive_needs_floor_and_share(self):
        early = [candle(h, 1.0, 600) for h in range(72)]  # 600/h -> 14,400/day early
        busy = early + [candle(7 * 24 - 1, 1.0, 5000)]  # 5,000 in last day: >= 20% of 14,400? no
        quiet_ok = early + [candle(7 * 24 - 1, 1.0, 3000)]  # 3,000 >= 2,880 yes
        self.assertFalse(features.outcome(busy[:-1] + [candle(7 * 24 - 1, 1.0, 900)], T0, 7, CFG, T0 + 9 * 24 * H)["alive"])
        self.assertFalse(features.outcome(early + [candle(7 * 24 - 1, 1.0, 2000)], T0, 7, CFG, T0 + 9 * 24 * H)["alive"])
        self.assertTrue(features.outcome(quiet_ok, T0, 7, CFG, T0 + 9 * 24 * H)["alive"])

    def test_outcome_not_matured_is_none(self):
        res = features.outcome([candle(0, 1.0, 10)], T0, 7, CFG, T0 + 3 * 24 * H)
        self.assertFalse(res["matured"])
        self.assertIsNone(res["alive"])

    def test_short_target_uses_the_window_after_the_features(self):
        cfg = dict(CFG)
        early = [candle(h, 1.0, 100) for h in range(24)]  # 2,400 in the first 24h
        later = [candle(24 + h, 1.0, 100) for h in range(24)]  # 2,400 in hours 24-48
        res = features.short_outcome(early + later, T0, 48, cfg, T0 + 60 * H)
        self.assertTrue(res["alive"])
        self.assertAlmostEqual(res["volume_usd_window"], 2400)
        quiet = features.short_outcome(early + [candle(30, 1.0, 400)], T0, 48, cfg, T0 + 60 * H)
        self.assertFalse(quiet["alive"])  # 400 < $1,000
        self.assertFalse(features.short_outcome(early, T0, 48, cfg, T0 + 30 * H)["matured"])

    def test_price_change_from_24h_and_72h(self):
        rows = [candle(0, 1.0, 10), candle(23, 2.0, 10), candle(71, 4.0, 10), candle(167, 8.0, 5000)]
        res = features.outcome(rows, T0, 7, CFG, T0 + 8 * 24 * H)
        self.assertAlmostEqual(res["price_usd"], 8.0)
        self.assertAlmostEqual(res["change_from_24h"], 3.0)
        self.assertAlmostEqual(res["change_from_72h"], 1.0)


if __name__ == "__main__":
    unittest.main()


class MatchTest(unittest.TestCase):
    def test_too_young_is_not_enough_evidence(self):
        import match
        cfg = {"neighbours": 30, "min_good_neighbours": 15, "min_age_hours": 24}
        res = match.dejavu("P", cfg=cfg, rows=[], now=T0 + 5 * H, created_ts=T0, candles=[candle(0, 1, 10)])
        self.assertEqual(res["verdict"], "not enough evidence")
        self.assertIn("old", res["reason"])

    def test_few_neighbours_is_not_enough_evidence(self):
        import match
        cfg = {"neighbours": 30, "min_good_neighbours": 15, "min_age_hours": 24,
               "alive_min_volume_usd": 1000, "alive_min_share_of_early_daily_volume": 0.2}
        rows = [{"rec": {"pool_address": "x%d" % i}, "vec": [0, 0, 1, 0], "out": {}} for i in range(5)]
        candles = [candle(h, 1.0 + h * 0.01, 50) for h in range(30)]
        res = match.dejavu("P", cfg=cfg, rows=rows, now=T0 + 30 * H, created_ts=T0, candles=candles)
        self.assertEqual(res["verdict"], "not enough evidence")

    def test_enough_neighbours_reports_share_alive(self):
        import match
        cfg = {"neighbours": 30, "min_good_neighbours": 15, "min_age_hours": 24,
               "alive_min_volume_usd": 1000, "alive_min_share_of_early_daily_volume": 0.2}
        rows = [{"rec": {"pool_address": "x%d" % i, "pool_name": "n"}, "vec": [0.1 * (i % 3), -0.1, 2, 0],
                 "out": {"alive": i % 2 == 0, "change_from_24h": 0.1 * i}} for i in range(400)]
        candles = [candle(h, 1.0 + h * 0.01, 50) for h in range(30)]
        res = match.dejavu("P", cfg=cfg, rows=rows, now=T0 + 30 * H, created_ts=T0, candles=candles)
        self.assertEqual(res["verdict"], "ok")
        self.assertEqual(res["targets"]["48h"]["n"], 30)
        self.assertEqual(len(res["targets"]["48h"]["neighbours"]), 30)
        self.assertNotIn("7d", res["targets"])  # only 30h old: no 72h of features yet

    def test_pool_past_day_two_gets_no_exit_risk(self):
        import match
        cfg = {"neighbours": 30, "min_good_neighbours": 15, "min_age_hours": 24,
               "alive_min_volume_usd": 1000, "alive_min_share_of_early_daily_volume": 0.2}
        rows = [{"rec": {"pool_address": "x%d" % i, "pool_name": "n"}, "vec": [0.1 * (i % 3), -0.1, 2, 0],
                 "out": {"alive": i % 2 == 0, "change_from_24h": 0.0, "volume_usd_window": 0}} for i in range(400)]
        candles = [candle(h, 1.0 + h * 0.01, 50) for h in range(30)]
        res = match.dejavu("P", cfg=cfg, rows=rows, now=T0 + 500 * H, created_ts=T0, candles=candles)
        self.assertIsNone(res["exit_risk"])
        self.assertEqual(res["targets"], {})
        self.assertEqual(res["verdict"], "not enough evidence")
        self.assertIn("past day 2", res["reason"])
        self.assertIsNotNone(res["exploratory_day2_volume"])  # the frozen paper policy reads this

    def test_rare_target_is_not_enough_evidence(self):
        import match
        cfg = {"neighbours": 30, "min_good_neighbours": 15, "min_age_hours": 24,
               "alive_min_volume_usd": 1000, "alive_min_share_of_early_daily_volume": 0.2}
        rows = [{"rec": {"pool_address": "x%d" % i, "pool_name": "n"}, "vec": [0.1 * (i % 3), -0.1, 2, 0],
                 "out": {"alive": i == 0, "change_from_24h": 0.0}} for i in range(400)]
        candles = [candle(h, 1.0 + h * 0.01, 50) for h in range(30)]
        res = match.dejavu("P", cfg=cfg, rows=rows, now=T0 + 30 * H, created_ts=T0, candles=candles)
        self.assertEqual(res["verdict"], "not enough evidence")
        self.assertIn("too rare", res["reason"])


class ExitRiskTest(unittest.TestCase):
    def rows(self, n, dead_every=1):
        return [{"rec": {"pool_address": "x%d" % i}, "vec": [0.01 * (i % 7), -0.1, 2.0, 0.0],
                 "out": {"volume_usd_window": 0 if i % dead_every == 0 else 100.0}} for i in range(n)]

    def test_counts_dead_lookalikes_next_to_base_rate(self):
        import match
        res = match.exit_risk([0.0, -0.1, 2.0, 0.0], self.rows(400, dead_every=2), 30)
        self.assertEqual(res["n"], 30)
        self.assertEqual(res["base_rate"], 0.5)
        self.assertEqual(res["share"], res["dead"] / 30)

    def test_thin_dataset_gives_nothing(self):
        import match
        self.assertIsNone(match.exit_risk([0, 0, 1, 0], self.rows(50), 30))

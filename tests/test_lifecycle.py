import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "dejavu"))
import lifecycle  # noqa: E402

H = 3600
CFG = {"max_gap_hours": 2, "exit_after_hours": 6}


def snaps(rows):
    full = [{"pool_address": "old%d" % i} for i in range(40)]
    return [(t * H, full + [{"pool_address": a} for a in names]) for t, names in rows]


class LifecycleTest(unittest.TestCase):
    def test_arrival_and_exit(self):
        s = snaps([(0, []), (1, ["a"]), (2, ["a"])] + [(t, []) for t in range(3, 10)])
        (e,) = lifecycle.episodes(s, CFG)
        self.assertEqual((e["pool"], e["t_in"], e["t_out"]), ("a", H, 3 * H))

    def test_short_absence_is_not_an_exit_and_gaps_are_left_out(self):
        s = snaps([(0, []), (1, ["a"]), (2, []), (3, ["a"]), (9, ["a", "b"])])
        (e,) = lifecycle.episodes(s, CFG)  # b arrived after a 6h recording gap
        self.assertEqual(e["pool"], "a")

    def test_price_uses_only_finished_recent_candles(self):
        c = [[0, 1, 1, 1, 10, 1], [H, 1, 1, 1, 20, 1]]
        self.assertEqual(lifecycle.price_at(c, H), 10)
        self.assertEqual(lifecycle.price_at(c, 2 * H), 20)
        self.assertIsNone(lifecycle.price_at(c, 100 * H))
        self.assertIsNone(lifecycle.move(c, H, 2 * H, H))


if __name__ == "__main__":
    unittest.main()

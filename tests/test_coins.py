import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "dejavu"))
import coin_study  # noqa: E402

H = 3600
CFG = {"max_gap_hours": 2, "exit_after_hours": 6}


def snap(t, names, solana=()):
    return (t * H, [{"coin_id": n} for n in names], set(solana))


class CoinStudyTest(unittest.TestCase):
    def test_arrival_exit_and_censoring(self):
        s = [snap(0, ["old"]), snap(1, ["old", "a"], ["a"]), snap(2, ["a"])] + [snap(t, []) for t in range(3, 10)]
        (e,) = coin_study.arrivals(s, CFG)
        self.assertEqual((e["coin"], e["t_in"], e["t_out"], e["solana"]), ("a", H, 3 * H, True))

    def test_move_needs_a_recent_price_and_a_passed_window(self):
        chart = {"prices": [[0, 10], [H * 1000, 11], [2 * H * 1000, 12]]}
        e = {"t_in": H, "t_out": None}
        self.assertAlmostEqual(coin_study.move(chart, e, "in", -1, 1, 3 * H), 0.2)
        self.assertIsNone(coin_study.move(chart, e, "in", 0, 24, 3 * H))
        self.assertIsNone(coin_study.move(chart, e, "out", 0, 1, 3 * H))
        self.assertIsNone(coin_study.value_at(chart["prices"], 10 * H))


if __name__ == "__main__":
    unittest.main()

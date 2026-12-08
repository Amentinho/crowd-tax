import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "agent"))
import buyer  # noqa: E402
from webapp import pay  # noqa: E402

CFG = {"pay_to": "P", "price_lamports": 100}


def tx(lamports=100, to="P", memo="ct-pay|A", err=None, age=5):
    return {"meta": {"err": err}, "blockTime": time.time() - age, "transaction": {"message": {"instructions": [
        {"program": "system", "parsed": {"type": "transfer", "info": {"destination": to, "lamports": lamports}}},
        {"program": "spl-memo", "parsed": memo},
        {"programId": "ComputeBudget111111111111111111111111111111"}]}}}


class PaymentTest(unittest.TestCase):
    def check(self, t):
        return pay.problem(t, "A", time.time(), CFG)

    def test_accepts_a_correct_payment(self):
        self.assertIsNone(self.check(tx()))

    def test_rejects_everything_else(self):
        for bad in (None, tx(lamports=99), tx(to="Q"), tx(memo="ct-pay|B"), tx(err={"x": 1}), tx(age=601)):
            self.assertIsNotNone(self.check(bad))


class BuyerTest(unittest.TestCase):
    def test_candidates_are_latest_unhandled_and_recent(self):
        now = 1_800_000_000
        stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 600))
        d = [{"live": True, "pool_address": p, "snapshot": "s", "decided_for": stamp} for p in "abcd"]
        got = buyer.candidates(d, [{"snapshot": "s", "pool_address": "a"}], now, 2)
        self.assertEqual([x["pool_address"] for x in got], ["b", "c"])
        self.assertEqual(buyer.candidates(d, [], now + 4 * 3600, 2), [])

    def test_only_guard_errors_count_as_refusals(self):
        self.assertEqual(buyer.refusal_code({"InstructionError": [0, {"Custom": 1}]}), 1)
        self.assertIsNone(buyer.refusal_code({"InstructionError": [1, {"Custom": 1}]}))
        self.assertIsNone(buyer.refusal_code("BlockhashNotFound"))


if __name__ == "__main__":
    unittest.main()

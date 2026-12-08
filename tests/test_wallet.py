import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from webapp import wallet  # noqa: E402

MINT = "Token111"
JUNK = "Junk111"


def pool(other, reserve, volume):
    return {"attributes": {"reserve_in_usd": str(reserve), "volume_usd": {"h24": str(volume)}},
            "relationships": {"base_token": {"data": {"id": "solana_" + MINT}},
                              "quote_token": {"data": {"id": "solana_" + other}}}}


def codes(flags):
    return {f["flag"] for f in flags}


class WalletTest(unittest.TestCase):
    def test_only_active_trusted_pools_count_as_a_way_out(self):
        pools = [pool(wallet.SOL, 10000, 5000), pool(JUNK, 1e9, 1e9), pool(wallet.SOL, 7000, 10)]
        self.assertEqual(wallet.exit_liquidity(MINT, pools), 10000)

    def test_sell_impact(self):
        self.assertEqual(wallet.sell_impact(5000, 10000), 0.5)
        self.assertIsNone(wallet.sell_impact(5000, 0))

    def test_warnings(self):
        info = {"freezeAuthority": "x", "mintAuthority": None, "extensions": [
            {"extension": "permanentDelegate", "state": {"delegate": "x"}},
            {"extension": "transferFeeConfig", "state": {"newerTransferFee": {"transferFeeBasisPoints": 500}}}]}
        detail = {"info": {"holders": {"distribution_percentage": {"top_10": "80"}}},
                  "pools": [pool(wallet.SOL, 10000, 5000)]}
        flags, unknown, liquidity, impact = wallet.findings(
            MINT, {"frozen": True}, 5000, {"volume_usd": {"h24": "5000"}}, info, detail)
        self.assertEqual(codes(flags), {"FROZEN", "CAN_FREEZE", "CAN_TAKE", "TRANSFER_FEE",
                                        "CONCENTRATED", "HARD_TO_SELL"})
        self.assertEqual((unknown, liquidity, impact), ([], 10000, 0.5))

    def test_missing_data_is_reported_not_treated_as_clean(self):
        flags, unknown, _, impact = wallet.findings(
            MINT, {}, 10, {}, None, {"info": None, "pools": None})
        self.assertEqual(flags, [])
        self.assertEqual(unknown, ["token powers on Solana", "holders", "selling cost"])
        self.assertIsNone(impact)


if __name__ == "__main__":
    unittest.main()

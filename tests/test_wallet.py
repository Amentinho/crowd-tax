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

    def check(self, mint, quote, info, mint_info, held=None, volume="5000"):
        wallet.token_info = lambda m: info
        wallet.jupiter_quote = lambda m, raw: quote
        wallet.token_pools = lambda m: [pool(wallet.SOL, 10000, 5000)]
        return wallet.check_token(mint, held or {"amount": 1, "raw": 1, "frozen": False}, 5000,
                                  {"volume_usd": {"h24": volume}}, mint_info)

    def setUp(self):
        self.saved = wallet.token_info, wallet.jupiter_quote, wallet.token_pools

    def tearDown(self):
        wallet.token_info, wallet.jupiter_quote, wallet.token_pools = self.saved

    def test_warnings(self):
        mint_info = {"freezeAuthority": "x", "extensions": [
            {"extension": "permanentDelegate", "state": {"delegate": "x"}},
            {"extension": "transferFeeConfig", "state": {"newerTransferFee": {"transferFeeBasisPoints": 500}}}]}
        info = {"holders": {"distribution_percentage": {"top_10": "80"}}}
        t = self.check(MINT, ("ok", 2500.0), info, mint_info, {"amount": 1, "raw": 1, "frozen": True})
        self.assertEqual(codes(t["flags"]), {"FROZEN", "CAN_FREEZE", "CAN_TAKE", "TRANSFER_FEE",
                                             "CONCENTRATED", "HARD_TO_SELL"})
        self.assertEqual((t["sell_pays_usd"], t["sell_source"], t["not_checked"]), (2500.0, "jupiter", []))

    def test_no_route_and_fallback_estimate(self):
        self.assertIn("NO_EXIT", codes(self.check(MINT, ("no_route", None), {}, {})["flags"]))
        t = self.check(MINT, ("unavailable", None), {}, {})
        self.assertEqual((t["sell_pays_usd"], t["sell_source"]), (2500.0, "estimate"))

    def test_regulated_stablecoin_powers_are_notes(self):
        flags, _ = wallet.power_flags(wallet.USDC, {}, {"freezeAuthority": "x", "mintAuthority": "x"})
        self.assertEqual({f["level"] for f in flags}, {"note"})

    def test_listed_tokenized_stock_powers_are_notes_but_a_copy_is_not(self):
        mint_info = {"freezeAuthority": "x", "extensions": [
            {"extension": "permanentDelegate", "state": {"delegate": "x"}}]}
        listed = next(iter(wallet.tokenized_stocks()))
        flags, _ = wallet.power_flags(listed, {}, mint_info)
        self.assertEqual({f["level"] for f in flags}, {"note"})
        self.assertIn("tokenized stock", flags[0]["text"])
        flags, _ = wallet.power_flags(MINT, {}, mint_info)
        self.assertEqual({f["level"] for f in flags}, {"high"})

    def test_missing_data_is_reported_not_treated_as_clean(self):
        t = wallet.unpriced_token(MINT, {"amount": 1}, None)
        self.assertEqual(codes(t["flags"]), {"NO_MARKET"})
        self.assertEqual(t["not_checked"], ["token powers on Solana", "holders", "selling cost"])


if __name__ == "__main__":
    unittest.main()

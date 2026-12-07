import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for sub in ("agent", "grader", "dejavu"):
    sys.path.insert(0, str(ROOT / sub))
import paper  # noqa: E402
import paper_ledger  # noqa: E402

POLICY = {"min_reserve_usd": 50000, "min_age_hours": 24, "max_h24_change_pct": 100,
          "skip_if_sentinel": "AVOID", "dejavu_max_zero_volume_share": 0.5,
          "position_usd": 100, "cost_round_trip": 0.01, "exit_horizon_hours": 24, "policy_version": 1}
TAKEN = 1_800_000_000
GOOD = {"pool_address": "P", "reserve_in_usd": "80000", "pool_created_at": "2027-01-01T00:00:00Z",
        "price_change_percentage": {"h24": "10"}}


def created_hours_ago(h):
    from datetime import datetime, timezone
    return datetime.fromtimestamp(TAKEN - h * 3600, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class DecideTest(unittest.TestCase):
    def pool(self, **kw):
        p = dict(GOOD, pool_created_at=created_hours_ago(48))
        p.update(kw)
        return p

    def test_rules_in_order(self):
        self.assertEqual(paper.decide(self.pool(reserve_in_usd="1000"), TAKEN, None, POLICY)[1], "thin_liquidity")
        self.assertEqual(paper.decide(self.pool(pool_created_at=created_hours_ago(3)), TAKEN, None, POLICY)[1], "very_new")
        self.assertEqual(paper.decide(self.pool(price_change_percentage={"h24": "250"}), TAKEN, None, POLICY)[1], "already_pumped")
        self.assertEqual(paper.decide(self.pool(), TAKEN, "AVOID", POLICY)[1], "sentinel_avoid")

    def test_missing_liquidity_is_skipped_not_guessed(self):
        self.assertEqual(paper.decide(self.pool(reserve_in_usd=None), TAKEN, None, POLICY)[0], "SKIP")

    def test_dejavu_filter(self):
        dies = lambda a: {"share_with_zero_volume": 0.9, "n": 30}
        lives = lambda a: {"share_with_zero_volume": 0.1, "n": 30}
        self.assertEqual(paper.decide(self.pool(), TAKEN, None, POLICY, dies)[1], "dejavu_dies_early")
        self.assertEqual(paper.decide(self.pool(), TAKEN, None, POLICY, lives), ("ENTER", "passed_all_rules", {
            "share_with_zero_volume": 0.1, "n_lookalikes": 30}))

    def test_dejavu_failure_is_logged_not_fatal(self):
        def boom(a):
            raise RuntimeError("api down")
        action, code, _ = paper.decide(self.pool(), TAKEN, None, POLICY, boom)
        self.assertEqual((action, code), ("ENTER", "no_dejavu_evidence"))


class LedgerTest(unittest.TestCase):
    def test_net_of_cost_and_stuck_counted(self):
        decisions = [
            {"snapshot": "s", "pool_address": "a", "action": "ENTER", "reason": "r", "decided_for": "2027-01-01T00:00:00Z"},
            {"snapshot": "s", "pool_address": "b", "action": "ENTER", "reason": "r", "decided_for": "2027-01-01T00:00:00Z"},
            {"snapshot": "s", "pool_address": "c", "action": "SKIP", "reason": "x", "decided_for": "2027-01-01T00:00:00Z"},
        ]
        grades = [{"snapshot": "s", "pools": [
            {"cohort": "trending", "pool_address": "a", "horizons": {"24h": {"status": "ok", "return": 0.11}}},
            {"cohort": "trending", "pool_address": "b", "horizons": {"24h": {"status": "no_trades_after_entry", "return": None}}},
            {"cohort": "trending", "pool_address": "c", "horizons": {"24h": {"status": "ok", "return": -0.5}}}]}]
        L = paper_ledger.ledger(decisions, grades, POLICY)
        enter = L["table"]["ENTER"]["24h"]
        self.assertEqual((enter["graded"], enter["stuck"]), (1, 1))
        self.assertAlmostEqual(enter["mean_net"], 0.10)
        self.assertAlmostEqual(enter["pnl_usd"], 10.0)
        self.assertAlmostEqual(L["table"]["SKIP"]["24h"]["mean_net"], -0.51)
        self.assertEqual(L["table"]["ALL"]["24h"]["decided"], 3)

    def test_ungraded_is_awaiting(self):
        decisions = [{"snapshot": "s", "pool_address": "a", "action": "ENTER", "reason": "r", "decided_for": "t"}]
        L = paper_ledger.ledger(decisions, [], POLICY)
        self.assertEqual(L["table"]["ENTER"]["24h"]["awaiting"], 1)


class AnchorHashTest(unittest.TestCase):
    def test_hash_is_order_independent_and_changes_with_content(self):
        import types
        sys.modules.setdefault("requests", types.SimpleNamespace())
        import onchain
        a = {"pool_address": "a", "action": "ENTER", "snapshot": "s"}
        b = {"pool_address": "b", "action": "SKIP", "snapshot": "s"}
        self.assertEqual(onchain.batch_hash([a, b]), onchain.batch_hash([b, a]))
        self.assertNotEqual(onchain.batch_hash([a, b]), onchain.batch_hash([a, dict(b, action="ENTER")]))
        self.assertIn("sha256=" + onchain.batch_hash([a]), onchain.memo_text("paper", "t", 1, onchain.batch_hash([a])))
        self.assertLess(len(onchain.memo_text("paper", "2027-01-01T00:00:00Z", 99, "0" * 64)), 200)


if __name__ == "__main__":
    unittest.main()


class SentinelIsolationTest(unittest.TestCase):
    def test_sentinel_ignores_paper_decision_files(self):
        import sentinel
        names = [p.name for p in (ROOT / "decisions").glob("2*.jsonl")]
        self.assertTrue(all(not n.startswith("paper-") for n in names))
        import inspect
        src = inspect.getsource(sentinel)
        self.assertNotIn('glob("*.jsonl")', src)


class SettlementTest(unittest.TestCase):
    def setUp(self):
        import types
        sys.modules.setdefault("requests", types.SimpleNamespace())
        import settle
        self.settle = settle

    def test_payout_math(self):
        s = self.settle
        size = 50_000_000
        self.assertEqual(s.payout_lamports(size, 0.10, 0.01), 54_500_000)   # +10% gross, 1% cost
        self.assertEqual(s.payout_lamports(size, -0.30, 0.01), 34_500_000)
        self.assertEqual(s.payout_lamports(size, -1.0, 0.01), 0)            # never below zero
        self.assertEqual(s.payout_lamports(size, 0.0, 0.0), size)

    def test_positions_from_events(self):
        s = self.settle
        events = [
            {"event": "enter", "pid": "a", "pool_name": "A"}, {"event": "enter", "pid": "b", "pool_name": "B"},
            {"event": "enter", "pid": "c", "pool_name": "C"},
            {"event": "exit", "pid": "a", "written_off": False, "gross_return": 0.1, "payout_lamports": 5, "signature": "x", "at": "t"},
            {"event": "exit", "pid": "b", "written_off": True, "payout_lamports": 0, "signature": "y", "at": "t"}]
        pos = s.positions(events)
        self.assertEqual([pos[k]["status"] for k in "abc"], ["closed", "stuck", "open"])

    def test_memos_are_short_and_carry_the_decision_id(self):
        s = self.settle
        d = {"sha256": "ab" * 32, "pool_address": "P" * 44, "entry_price_usd": "0.000123456789012345"}
        self.assertLess(len(s.enter_memo(d)), 200)
        self.assertIn(s.pid_of(d), s.enter_memo(d))
        self.assertLess(len(s.exit_memo(s.pid_of(d), 0.1234, 54_500_000)), 200)

    def test_refuses_non_devnet(self):
        import onchain
        old = onchain.RPC_URL
        try:
            onchain.RPC_URL = "https://api.mainnet-beta.solana.com"
            with self.assertRaises(RuntimeError):
                onchain.assert_devnet()
            onchain.RPC_URL = "https://api.devnet.solana.com"
            onchain.assert_devnet()
        finally:
            onchain.RPC_URL = old

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "recorder"))
import record  # noqa: E402
from webapp import core  # noqa: E402


class Response:
    def __init__(self, status, body=None):
        self.status_code, self.text, self._body = status, "", body

    def json(self):
        return self._body


PAGE = {"data": [{"attributes": {"address": "pool", "name": "A / SOL"}}]}
ENV = {"LOW_BUDGET": "true", "COINGECKO_API_KEY": "test-key", "COINGECKO_PLAN": "pro"}


class LowBudgetTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        cap = record.MAX_CALLS_PER_RUN
        self.addCleanup(setattr, record, "MAX_CALLS_PER_RUN", cap)

    def run_main(self, response):
        with mock.patch.dict(os.environ, ENV), mock.patch.object(record, "DATA_DIR", self.data), \
                mock.patch.object(record.time, "sleep"), \
                mock.patch.object(record.requests.Session, "get", return_value=response) as get:
            code = record.main()
        return code, get.call_args_list

    def files(self):
        return list(self.data.rglob("*.json"))

    def test_three_demo_calls_to_the_trending_list_only(self):
        code, calls = self.run_main(Response(200, PAGE))
        self.assertEqual(code, 0)
        self.assertEqual(len(calls), 3)
        for c in calls:
            self.assertEqual(c.args[0], "https://api.coingecko.com/api/v3"
                                        "/onchain/networks/solana/trending_pools")
        [path] = self.files()
        self.assertEqual(path.parent.parent.name, "low")
        self.assertNotIn("test-key", path.read_text())
        self.assertEqual(len(json.loads(path.read_text())["trending_pools"]), 3)

    def test_second_trigger_in_the_same_hour_makes_no_calls(self):
        self.run_main(Response(200, PAGE))
        code, calls = self.run_main(Response(200, PAGE))
        self.assertEqual((code, len(calls)), (0, 0))

    def test_failure_is_capped_and_reported(self):
        code, calls = self.run_main(Response(429))
        self.assertEqual(code, 1)
        self.assertLessEqual(len(calls), record.LOW_BUDGET_MAX_CALLS)
        self.assertLess(record.LOW_BUDGET_MAX_CALLS * 24 * 31, 10_000)

    def test_public_checker_is_paused_without_calls(self):
        with mock.patch.dict(os.environ, ENV), mock.patch.object(core, "monthly_usage") as usage:
            with self.assertRaises(core.Refused) as c:
                core.guard([])
        self.assertEqual(c.exception.status, 503)
        usage.assert_not_called()


if __name__ == "__main__":
    unittest.main()

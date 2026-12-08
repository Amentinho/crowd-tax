import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from webapp import core  # noqa: E402

ADDR = "2SsqUyn6b56CVFYPuntD7Yjz9XMZVVjEq6CFySjof46c"


class GuardTest(unittest.TestCase):
    def setUp(self):
        core._cache.clear()
        core._recent.clear()

    def refused(self, used):
        with mock.patch.object(core, "monthly_usage", return_value=used), \
                mock.patch.object(core, "run_check") as run:
            with self.assertRaises(core.Refused) as c:
                core.checked(ADDR)
            run.assert_not_called()
        return c.exception.status

    def test_stops_at_budget_and_when_usage_is_unreadable(self):
        self.assertEqual(self.refused(core.PUBLIC_STOP), 503)
        self.assertEqual(self.refused(None), 503)

    def test_rate_limit(self):
        core._recent.extend([core.time.time()] * core.MAX_CHECKS_PER_MINUTE)
        self.assertEqual(self.refused(0), 429)

    def test_rejects_non_addresses_without_calling_anything(self):
        for bad in ("", "abc", "../etc/passwd", "0" * 44):
            with self.assertRaises(core.Refused):
                core.checked(bad)


if __name__ == "__main__":
    unittest.main()

"""GET /api/wallet?address=<Solana wallet address>. Read only."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from webapp import core, wallet  # noqa: E402


class handler(core.JsonHandler):
    def do_GET(self):
        try:
            self.reply(200, wallet.checked(self.query("address")), cache=core.CACHE_SECONDS)
        except core.Refused as e:
            self.reply(e.status, {"error": e.message})

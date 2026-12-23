"""GET /api/paid?address=<address> for agents: pay in devnet SOL, get the full check."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from webapp import core, pay  # noqa: E402


class handler(core.JsonHandler):
    def do_GET(self):
        try:
            address = core.valid_address(self.query("address"))
            core.check_not_paused()  # before asking anyone to pay
            signature = self.headers.get("x-payment")
            if not signature:
                return self.reply(402, pay.requirements(address))
            pay.verify(signature, address)
            core.guard()
            try:
                full = core.run_check(address)
            except (Exception, SystemExit) as e:
                print("paid check failed: %s" % type(e).__name__)
                raise core.Refused(502, "The check failed. Your payment stays valid; try again.")
            full["paid_with"] = signature
            self.reply(200, full)
        except core.Refused as e:
            self.reply(e.status, {"error": e.message})

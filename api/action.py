"""Solana Action (Blink): check a pool, then sign a devnet memo saying you did.

GET returns the card, POST returns an unsigned devnet transaction holding one
memo with the pool and the stance. It moves no funds; the only cost is the
devnet fee, paid by the visitor's wallet.
"""
import json
import sys
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from webapp import core  # noqa: E402


class handler(core.JsonHandler):
    extra_headers = {
        "Access-Control-Allow-Methods": "GET,POST,PUT,OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type, Authorization, Content-Encoding, Accept-Encoding, "
                                        "X-Accept-Action-Version, X-Accept-Blockchain-Ids",
        "Access-Control-Expose-Headers": "X-Action-Version, X-Blockchain-Ids",
        "X-Action-Version": "2.4",
        "X-Blockchain-Ids": core.DEVNET_CHAIN,
    }

    def origin(self):
        host = self.headers.get("x-forwarded-host") or self.headers.get("host")
        return "%s://%s" % (self.headers.get("x-forwarded-proto", "https"), host)

    def do_OPTIONS(self):
        self.reply(200, {})

    def do_GET(self):
        card = {"type": "action", "icon": self.origin() + "/icon.svg", "title": "Check before you chase",
                "description": "What happened to Solana pools like this one? Paste a pool or token address. "
                               "You sign a devnet memo recording the answer; no funds move. Evidence, not advice.",
                "label": "Check and record"}
        link = {"type": "transaction", "label": "Check and record", "href": "/api/action?address={address}",
                "parameters": [{"name": "address", "label": "Pool or token address", "required": True}]}
        preset = self.query("address")
        if preset:
            try:
                preset = core.valid_address(preset)
            except core.Refused as e:
                return self.reply(e.status, {"message": e.message})
            link = {"type": "transaction", "label": "Check and record",
                    "href": "/api/action?address=" + quote(preset)}
        card["links"] = {"actions": [link]}
        self.reply(200, card)

    def do_POST(self):
        try:
            try:
                length = min(int(self.headers.get("content-length") or 0), 2000)
                account = core.valid_address(json.loads(self.rfile.read(length))["account"])
            except (ValueError, KeyError, TypeError):
                raise core.Refused(400, "Send {\"account\": \"<your wallet address>\"}.")
            result = core.checked(self.query("address"))
            try:
                tx = core.unsigned_memo_tx(account, core.memo_text(result), core.latest_blockhash())
            except Exception as e:
                print("transaction failed: %s" % type(e).__name__)
                raise core.Refused(502, "Could not build the devnet transaction.")
            message = "%s for %s. %s" % (result["stance"].replace("_", " "), result["pool"]["pool_name"],
                                         " | ".join(result["reasons"]))
            self.reply(200, {"type": "transaction", "transaction": tx, "message": message[:480]})
        except core.Refused as e:
            self.reply(e.status, {"message": e.message})

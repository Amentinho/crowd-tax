"""Shared code of the public checker (api/check.py) and the Solana Blink (api/action.py).

The CoinGecko key stays on the server (env var COINGECKO_API_KEY). Because the
endpoints are public they protect the monthly quota: the account's usage is
read before checking and the public checker stops at PUBLIC_STOP, below the
level where the recorder stops, so visitors can never starve the data
collection. Answers are cached and each instance is rate limited.
"""
import base64
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for sub in ("agent", "dejavu", "recorder"):
    sys.path.insert(0, str(ROOT / sub))
os.environ.setdefault("COINGECKO_PLAN", "pro")

PUBLIC_STOP = 300_000       # monthly calls; the recorder itself stops at 400,000
MAX_CHECKS_PER_MINUTE = 20  # per server instance
CACHE_SECONDS = 300
ADDRESS = re.compile(r"[1-9A-HJ-NP-Za-km-z]{32,44}")
DEVNET_RPC = "https://api.devnet.solana.com"
DEVNET_CHAIN = "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1"
MEMO_PROGRAM = "MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr"

_cache, _recent, _usage = {}, [], {"at": 0.0, "used": None}


class Refused(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


def valid_address(text):
    text = (text or "").strip()
    if not ADDRESS.fullmatch(text):
        raise Refused(400, "That is not a Solana address.")
    return text


def monthly_usage():
    """Calls used this month, or None if it cannot be read."""
    if time.time() - _usage["at"] < 120 and _usage["used"] is not None:
        return _usage["used"]
    import requests
    try:
        r = requests.get("https://pro-api.coingecko.com/api/v3/key", timeout=10,
                         headers={"x-cg-pro-api-key": os.environ.get("COINGECKO_API_KEY", "").strip()})
        used = r.json().get("current_total_monthly_calls") if r.status_code == 200 else None
    except (requests.RequestException, ValueError):
        used = None
    _usage.update(at=time.time(), used=used)
    return used


def check_not_paused():
    """Low-budget mode (env LOW_BUDGET=true) switches the public endpoints off."""
    if os.environ.get("LOW_BUDGET", "").strip().lower() == "true":
        raise Refused(503, "Checks are paused.")


def guard(recent=None, limit=MAX_CHECKS_PER_MINUTE):
    check_not_paused()
    recent = _recent if recent is None else recent
    now = time.time()
    recent[:] = [t for t in recent if now - t < 60]
    if len(recent) >= limit:
        raise Refused(429, "Too many checks right now. Try again in a minute.")
    used = monthly_usage()
    if used is None:  # fail closed
        raise Refused(503, "The data budget cannot be read, so checks are paused.")
    if used >= PUBLIC_STOP:
        raise Refused(503, "The public checker has used its data budget for this month.")
    recent.append(now)


def run_check(address):
    import cg
    import check
    cg.CACHE_DIR = Path("/tmp/dejavu-cache")  # the deployment's own files are read only
    return check.check_before_chase(address, dv_client=cg.Client())


def exit_risk_test():
    """"held", "failed" or "pending": the declared test of exit risk on fresh pools."""
    try:
        doc = json.loads((ROOT / "docs" / "dejavu.json").read_text())
    except (OSError, ValueError):
        return "pending"
    result = (doc.get("out_of_time") or {}).get("exit_risk")
    return "pending" if not result else "held" if result.get("holds") else "failed"


def checked(address):
    """Compact public answer for one address."""
    address = valid_address(address)
    hit = _cache.get(address)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1]
    guard()
    try:
        full = run_check(address)
    except (Exception, SystemExit) as e:
        print("check failed: %s" % type(e).__name__)
        raise Refused(502, "The check failed. Try again shortly.")
    crowd = full.get("crowd_tax") or {}
    if crowd.get("verdict") == "NOT_FOUND":
        raise Refused(404, "CoinGecko has no Solana pool for this address.")
    pool = crowd.get("pool") or {}
    out = {"address": address, "stance": full["stance"], "reasons": full["reasons"],
           "flags": crowd.get("flags") or [],
           "trending_rank": (crowd.get("trending") or {}).get("rank"),
           "exit_risk": (full.get("deja_vu") or {}).get("exit_risk"),
           "exit_risk_test": exit_risk_test(),
           "pool": {k: pool.get(k) for k in ("pool_address", "pool_name", "reserve_in_usd",
                                             "volume_usd_h24", "pool_created_at")},
           "checked_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "note": "Evidence, not advice. It never says buy.",
           "attribution": "Data provided by CoinGecko / GeckoTerminal"}
    if len(_cache) > 200:
        _cache.clear()
    _cache[address] = (time.time(), out)
    return out


def memo_text(result):
    return "ct-check|%s|pool=%s|stance=%s" % (
        result["checked_at"], result["pool"]["pool_address"], result["stance"])


def latest_blockhash():
    import requests
    r = requests.post(DEVNET_RPC, timeout=15, json={
        "jsonrpc": "2.0", "id": 1, "method": "getLatestBlockhash", "params": [{"commitment": "finalized"}]})
    return r.json()["result"]["value"]["blockhash"]


def unsigned_memo_tx(account, text, blockhash):
    """Base64 transaction for the visitor's own wallet to sign: one memo, no transfer."""
    from solders.hash import Hash
    from solders.instruction import AccountMeta, Instruction
    from solders.message import Message
    from solders.pubkey import Pubkey
    from solders.transaction import Transaction
    payer = Pubkey.from_string(account)
    ix = Instruction(Pubkey.from_string(MEMO_PROGRAM), text.encode(), [AccountMeta(payer, True, False)])
    tx = Transaction.new_unsigned(Message.new_with_blockhash([ix], payer, Hash.from_string(blockhash)))
    return base64.b64encode(bytes(tx)).decode()


class JsonHandler(BaseHTTPRequestHandler):
    extra_headers = {}

    def reply(self, status, body, cache=0):
        data = json.dumps(body).encode()
        self.send_response(status)
        headers = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*",
                   "Cache-Control": "public, s-maxage=%d" % cache if cache else "no-store",
                   "Content-Length": str(len(data))}
        headers.update(self.extra_headers)
        for k, v in headers.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def query(self, name):
        from urllib.parse import parse_qs, urlparse
        return (parse_qs(urlparse(self.path).query).get(name) or [""])[0]

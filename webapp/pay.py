"""Payment for the agents' endpoint (api/paid.py): a devnet SOL transfer.

Flow, in the style of HTTP 402 (not the full x402 specification):
  1. GET /api/paid?address=A            -> 402 with price, recipient and memo
  2. the agent sends one transaction: a transfer of the price plus that memo
  3. GET again with header X-Payment: <signature> -> the full check

The server holds no key; it only reads the chain. A payment is valid for one
address, for MAX_AGE seconds.
"""
import json
import re
import time

from webapp import core

MAX_AGE = 600
SIGNATURE = re.compile(r"[1-9A-HJ-NP-Za-km-z]{64,90}")


def config():
    return json.loads((core.ROOT / "config" / "service.json").read_text())


def memo_for(address):
    return "ct-pay|%s" % address


def requirements(address):
    c = config()
    return {"error": "payment required", "network": "solana-devnet", "pay_to": c["pay_to"],
            "price_lamports": c["price_lamports"], "memo": memo_for(address),
            "how": "Send the transfer and the memo in one transaction, then repeat this request "
                   "with the header X-Payment: <transaction signature>."}


def problem(tx, address, now, cfg):
    """Why a parsed transaction does not pay for this address, or None if it does."""
    if not tx:
        return "payment not found on devnet yet"
    if (tx.get("meta") or {}).get("err") is not None:
        return "that transaction failed"
    if now - (tx.get("blockTime") or 0) > MAX_AGE:
        return "that payment is too old"
    paid, memos = 0, []
    for ix in tx["transaction"]["message"]["instructions"]:
        parsed = ix.get("parsed")
        if ix.get("program") == "system" and parsed.get("type") == "transfer" \
                and parsed["info"]["destination"] == cfg["pay_to"]:
            paid += parsed["info"]["lamports"]
        if ix.get("program") == "spl-memo":
            memos.append(parsed)
    if memo_for(address) not in memos:
        return "that payment is for something else"
    if paid < cfg["price_lamports"]:
        return "not enough was paid"
    return None


def verify(signature, address):
    import requests
    if not SIGNATURE.fullmatch(signature or ""):
        raise core.Refused(402, "X-Payment must be a transaction signature.")
    try:
        r = requests.post(core.DEVNET_RPC, timeout=15, json={
            "jsonrpc": "2.0", "id": 1, "method": "getTransaction",
            "params": [signature, {"encoding": "jsonParsed", "commitment": "confirmed",
                                   "maxSupportedTransactionVersion": 0}]})
        tx = r.json()["result"]
    except (requests.RequestException, ValueError, KeyError):
        raise core.Refused(502, "Devnet could not be read. Try again.")
    why = problem(tx, address, time.time(), config())
    if why:
        raise core.Refused(402, why)

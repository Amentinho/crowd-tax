#!/usr/bin/env python3
"""The agent that pays for its checks (rules: config/buyer.yaml). Devnet only.

For each candidate: 1) the buyer wallet pays the check service and gets the
answer; 2) the publisher writes the verdict to the guard program; 3) the buyer
sends [guard, transfer, memo] in one transaction. The program refuses it on
CAUTION, and the refusal is itself on chain. Passed entries are settled after
the hold at the graded return. Every step is logged in buyer/events.jsonl.

Keys come only from env vars SOLANA_BUYER_KEY and SOLANA_PUBLISHER_KEY. Without
them, or before the program is deployed, it does nothing.
"""
import base64
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "dejavu"))
import evidence  # noqa: E402
import onchain  # noqa: E402
import paper  # noqa: E402
import paper_ledger  # noqa: E402
import settle  # noqa: E402

ROOT = paper.ROOT
EVENTS = ROOT / "buyer" / "events.jsonl"
SERVICE_URL = os.environ.get("CHECK_SERVICE_URL", "https://crowd-tax.vercel.app")
STANCES = {"NO_RED_FLAGS": 0, "CAUTION": 1, "NO_EVIDENCE": 2}
REFUSALS = {1: "CAUTION", 2: "STALE", 3: "NO_VERDICT", 4: "NO_EVIDENCE"}
SYSTEM_PROGRAM = "11111111111111111111111111111111"


def load_config():
    import config
    return config.load(ROOT / "config" / "buyer.yaml")


def program_id():
    f = ROOT / "config" / "program.json"
    return json.loads(f.read_text())["program_id"] if f.exists() else None


def load_key(name):
    from solders.keypair import Keypair
    raw = os.environ.get(name, "").strip()
    return Keypair.from_bytes(bytes(json.loads(raw))) if raw else None


def load_events():
    if not EVENTS.exists():
        return []
    return [json.loads(l) for l in EVENTS.read_text().splitlines() if l]


def log(event, **fields):
    EVENTS.parent.mkdir(exist_ok=True)
    rec = dict(fields, event=event, at=settle.now_iso())
    with open(EVENTS, "a") as f:
        f.write(json.dumps(rec, sort_keys=True) + "\n")


def candidates(decisions, events, now, limit):
    """Newly trending pools from the latest live batch that have not been handled."""
    live = [d for d in decisions if d.get("live") and d.get("pool_address")]
    if not live:
        return []
    latest = max(d["decided_for"] for d in live)
    taken = datetime.strptime(latest, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
    if now - taken > 3 * 3600:
        return []  # too old to use as an entry price
    seen = {(e.get("snapshot"), e.get("pool_address")) for e in events}
    return [d for d in live if d["decided_for"] == latest
            and (d["snapshot"], d["pool_address"]) not in seen][:limit]


def verdict_address(program, publisher, pool):
    from solders.pubkey import Pubkey
    return Pubkey.find_program_address([b"verdict", bytes(publisher), bytes(pool)], program)[0]


def publish_ix(program, publisher, pool, stance):
    from solders.instruction import AccountMeta, Instruction
    from solders.pubkey import Pubkey
    return Instruction(program, bytes([0, STANCES[stance]]), [
        AccountMeta(publisher, True, True), AccountMeta(pool, False, False),
        AccountMeta(verdict_address(program, publisher, pool), False, True),
        AccountMeta(Pubkey.from_string(SYSTEM_PROGRAM), False, False)])


def guard_ix(program, publisher, pool, max_age):
    from solders.instruction import AccountMeta, Instruction
    data = bytes([1]) + int(max_age).to_bytes(4, "little") + bytes([0])
    return Instruction(program, data, [
        AccountMeta(publisher, False, False), AccountMeta(pool, False, False),
        AccountMeta(verdict_address(program, publisher, pool), False, False)])


def refusal_code(err):
    """Guard error code from a transaction error, if the first instruction raised it."""
    try:
        index, detail = err["InstructionError"]
        return detail["Custom"] if index == 0 else None
    except (KeyError, TypeError, ValueError):
        return None


def send_landing(signer, ixs):
    """Send without preflight, so that a refusal is recorded on chain. Returns (signature, err)."""
    from solders.hash import Hash
    from solders.message import Message
    from solders.transaction import Transaction
    onchain.assert_devnet()
    bh = Hash.from_string(onchain.rpc("getLatestBlockhash", [{"commitment": "finalized"}])["value"]["blockhash"])
    tx = Transaction([signer], Message.new_with_blockhash(ixs, signer.pubkey(), bh), bh)
    sig = onchain.rpc("sendTransaction", [base64.b64encode(bytes(tx)).decode(),
                                          {"encoding": "base64", "skipPreflight": True}])
    for _ in range(40):
        st = onchain.rpc("getSignatureStatuses", [[sig]])["value"][0]
        if st and st.get("confirmationStatus") in ("confirmed", "finalized"):
            return sig, st.get("err")
        time.sleep(1.5)
    raise RuntimeError("transaction not confirmed in time: %s" % sig)


def paid_check(buyer, pool_address):
    """Pay the service for one check. Returns (payment signature, price, answer)."""
    from solders.pubkey import Pubkey
    url = SERVICE_URL + "/api/paid"
    r = requests.get(url, params={"address": pool_address}, timeout=30)
    if r.status_code != 402:
        raise RuntimeError("expected 402, got %d" % r.status_code)
    need = r.json()
    declared = json.loads((ROOT / "config" / "service.json").read_text())
    # never pay anyone or anything other than what the repository declares
    if need["pay_to"] != declared["pay_to"] or need["price_lamports"] > declared["price_lamports"] \
            or need["network"] != "solana-devnet":
        raise RuntimeError("service asked for a payment that does not match config/service.json")
    sig, _ = onchain.send_ixs(buyer, [
        settle.transfer_ix(buyer.pubkey(), Pubkey.from_string(need["pay_to"]), need["price_lamports"]),
        onchain.memo_instruction(buyer, "ct-pay|%s" % pool_address)])
    for attempt in range(4):
        r = requests.get(url, params={"address": pool_address}, headers={"X-Payment": sig}, timeout=90)
        if r.status_code == 200:
            return sig, need["price_lamports"], r.json()
        time.sleep(4 * (attempt + 1))
    raise RuntimeError("paid but no answer (%d)" % r.status_code)


def settle_open(cfg, publisher, buyer):
    events = load_events()
    done = {e["pid"] for e in events if e["event"] == "exit"}
    idx = paper_ledger.outcome_index(evidence.load_grades())
    size = settle.lamports(cfg["position_sol"])
    sent = settle.chain_memos(str(publisher.pubkey()))
    for e in events:
        if e["event"] != "enter" or e["pid"] in done:
            continue
        h = (idx.get((e["snapshot"], e["pool_address"])) or {}).get("%dh" % int(cfg["hold_hours"]))
        if not h or (h.get("return") is None and h.get("status") != "no_trades_after_entry"):
            continue
        ret = h.get("return")
        pay = 0 if ret is None else settle.payout_lamports(size, ret, cfg["cost_round_trip"])
        memo = settle.exit_memo(e["pid"], ret, pay, ret is None)
        if sent is not None and memo in sent:
            continue
        ixs = [onchain.memo_instruction(publisher, memo)]
        if pay:
            ixs.insert(0, settle.transfer_ix(publisher.pubkey(), buyer.pubkey(), pay))
        sig, _ = onchain.send_ixs(publisher, ixs)
        log("exit", pid=e["pid"], pool_name=e["pool_name"], gross_return=ret, payout_lamports=pay,
            written_off=ret is None, signature=sig)


def run():
    from solders.pubkey import Pubkey
    onchain.assert_devnet()
    cfg = load_config()
    buyer, publisher, program = load_key("SOLANA_BUYER_KEY"), load_key("SOLANA_PUBLISHER_KEY"), program_id()
    if buyer is None or publisher is None or program is None:
        print("keys or deployed program missing: buyer agent skipped")
        return
    if str(buyer.pubkey()) != cfg["buyer_address"] or str(publisher.pubkey()) != cfg["publisher_address"]:
        raise RuntimeError("key does not match the address declared in config/buyer.yaml")
    program = Pubkey.from_string(program)
    settle_open(cfg, publisher, buyer)
    size = settle.lamports(cfg["position_sol"])
    for d in candidates(paper.load_paper_decisions(), load_events(), time.time(), cfg["max_new_per_run"]):
        base = {"snapshot": d["snapshot"], "pool_address": d["pool_address"], "pool_name": d.get("pool_name"),
                "entry_price_usd": d.get("entry_price_usd"), "pid": d["sha256"][:16]}
        try:
            pool = Pubkey.from_string(d["pool_address"])
            pay_sig, price, answer = paid_check(buyer, d["pool_address"])
            stance = answer["stance"]
            log("check", stance=stance, price_lamports=price, signature=pay_sig, **base)
            sig, _ = onchain.send_ixs(publisher, [publish_ix(program, publisher.pubkey(), pool, stance)])
            log("publish", stance=stance, signature=sig, **base)
            sig, err = send_landing(buyer, [
                guard_ix(program, publisher.pubkey(), pool, cfg["max_verdict_age_seconds"]),
                settle.transfer_ix(buyer.pubkey(), publisher.pubkey(), size),
                onchain.memo_instruction(buyer, "ct2|enter|%s|%s" % (base["pid"], d["pool_address"]))])
            if err is None:
                log("enter", size_lamports=size, signature=sig, stance=stance, **base)
            elif refusal_code(err) in REFUSALS:
                log("refused", reason=REFUSALS[refusal_code(err)], signature=sig, stance=stance, **base)
            else:
                log("error", detail=str(err)[:200], signature=sig, **base)
            print(d.get("pool_name"), stance, "refused" if err else "entered")
        except Exception as e:  # reported; the next pool still gets its turn
            print("buyer failed on %s: %s" % (d.get("pool_name"), e))
            log("error", detail=str(e)[:200], **base)


if __name__ == "__main__":
    try:
        run()
    except Exception as e:  # the recorder must never fail because of this
        print("buyer failed: %s" % e)

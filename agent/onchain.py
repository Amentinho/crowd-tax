#!/usr/bin/env python3
"""Anchor the paper agent's decisions on Solana devnet with the Memo program.

For every hourly batch of paper decisions the agent writes one Memo
transaction: "ct1|paper|<time>|n=<count>|sha256=<hash of the decisions>".
The transaction's block time proves the decisions existed before their
outcomes did, and anyone can recompute the hash from decisions/ in this
repository and compare it with the memo on chain (`verify`). The policy file
(config/paper.yaml) is anchored the same way, once, before any decision.

No funds are moved except the network fee (5,000 lamports per transaction).
The signing key is read only from the env var SOLANA_DEVNET_KEY (a JSON array
of 64 bytes, as solana-keygen writes it); it is never printed or stored.

  python agent/onchain.py            anchor what is pending
  python agent/onchain.py verify     recompute hashes and compare with the chain
  python agent/onchain.py address    public address of the signing key
"""
import base64
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import paper  # noqa: E402

ROOT = paper.ROOT
ANCHORS = ROOT / "anchors" / "anchors.jsonl"
RPC_URL = os.environ.get("SOLANA_RPC_URL", "https://api.devnet.solana.com")
CLUSTER = "devnet"
MEMO_PROGRAM = "MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr"
MAX_PER_RUN = 24
LATE_AFTER_SECONDS = 3 * 3600  # older batches are skipped, never backdated
EXPLORER = "https://explorer.solana.com/tx/%s?cluster=" + CLUSTER


def rpc(method, params, retries=4):
    last = None
    for attempt in range(retries):
        try:
            r = requests.post(RPC_URL, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                              timeout=30)
            body = r.json()
            if "error" in body:
                last = body["error"]
                if r.status_code == 429:
                    time.sleep(3 * (attempt + 1))
                    continue
                raise RuntimeError("rpc %s: %s" % (method, body["error"].get("message", body["error"])))
            return body["result"]
        except requests.RequestException as e:
            last = str(e)
            time.sleep(2 * (attempt + 1))
    raise RuntimeError("rpc %s failed: %s" % (method, last))


def load_keypair():
    from solders.keypair import Keypair
    raw = os.environ.get("SOLANA_DEVNET_KEY", "").strip()
    if not raw:
        return None
    return Keypair.from_bytes(bytes(json.loads(raw)))


def memo_text(kind, decided_for, n, digest):
    return "ct1|%s|%s|n=%d|sha256=%s" % (kind, decided_for, n, digest)


def batch_hash(decisions):
    """sha256 over the canonical lines of one snapshot's decisions, sorted by pool."""
    lines = [paper.canonical(d) for d in sorted(decisions, key=lambda d: d["pool_address"])]
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def assert_devnet():
    """Every signing path calls this: devnet only, never any other cluster."""
    if "devnet" not in RPC_URL or "mainnet" in RPC_URL:
        raise RuntimeError("refusing to sign: SOLANA_RPC_URL must be a devnet endpoint")


def memo_instruction(kp, text):
    from solders.instruction import AccountMeta, Instruction
    from solders.pubkey import Pubkey
    return Instruction(Pubkey.from_string(MEMO_PROGRAM), text.encode(),
                       [AccountMeta(kp.pubkey(), True, False)])


def send_ixs(kp, ixs):
    """Sign with kp (also the fee payer), send, wait for confirmation. Returns (signature, slot)."""
    from solders.hash import Hash
    from solders.message import Message
    from solders.transaction import Transaction
    assert_devnet()
    bh = rpc("getLatestBlockhash", [{"commitment": "finalized"}])["value"]["blockhash"]
    msg = Message.new_with_blockhash(ixs, kp.pubkey(), Hash.from_string(bh))
    tx = Transaction([kp], msg, Hash.from_string(bh))
    sig = rpc("sendTransaction", [base64.b64encode(bytes(tx)).decode(),
                                  {"encoding": "base64", "preflightCommitment": "confirmed"}])
    for _ in range(40):
        st = rpc("getSignatureStatuses", [[sig]])["value"][0]
        if st and st.get("confirmationStatus") in ("confirmed", "finalized"):
            if st.get("err"):
                raise RuntimeError("transaction failed: %s" % st["err"])
            return sig, st.get("slot")
        time.sleep(1.5)
    raise RuntimeError("transaction not confirmed in time: %s" % sig)


def send_memo(kp, text):
    return send_ixs(kp, [memo_instruction(kp, text)])


def load_anchors():
    if not ANCHORS.exists():
        return []
    return [json.loads(l) for l in ANCHORS.read_text().splitlines() if l]


def append_anchor(rec):
    ANCHORS.parent.mkdir(exist_ok=True)
    with open(ANCHORS, "a") as f:
        f.write(json.dumps(rec, sort_keys=True) + "\n")


def anchor_pending():
    kp = load_keypair()
    if kp is None:
        print("SOLANA_DEVNET_KEY not set: nothing anchored")
        return 0
    anchors = load_anchors()
    done_snap = {a["snapshot"] for a in anchors if a["kind"] == "paper"}
    policy_sha = paper.policy_hash()
    sent = 0
    now = lambda: datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    if not any(a["kind"] == "policy" and a["sha256"] == policy_sha for a in anchors):
        text = memo_text("policy", "config/paper.yaml", 1, policy_sha)
        sig, slot = send_memo(kp, text)
        append_anchor({"kind": "policy", "snapshot": "config/paper.yaml", "decided_for": None, "n": 1,
                       "sha256": policy_sha, "memo": text, "signature": sig, "slot": slot,
                       "cluster": CLUSTER, "anchored_at": now(), "signer": str(kp.pubkey())})
        print("anchored policy", sig)
        sent += 1

    by_snap = {}
    for d in paper.load_paper_decisions():
        if d.get("live"):
            by_snap.setdefault(d["snapshot"], []).append(d)
    for snap, decs in sorted(by_snap.items(), key=lambda kv: kv[1][0]["decided_for"]):
        if snap in done_snap:
            continue
        taken = datetime.strptime(decs[0]["decided_for"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        if (datetime.now(timezone.utc) - taken).total_seconds() > LATE_AFTER_SECONDS:
            continue  # a late anchor would not prove the decision came before its outcome
        if sent >= MAX_PER_RUN:
            print("per-run cap reached; the rest is anchored next run")
            break
        digest = batch_hash(decs)
        text = memo_text("paper", decs[0]["decided_for"], len(decs), digest)
        sig, slot = send_memo(kp, text)
        append_anchor({"kind": "paper", "snapshot": snap, "decided_for": decs[0]["decided_for"],
                       "n": len(decs), "sha256": digest, "memo": text, "signature": sig, "slot": slot,
                       "cluster": CLUSTER, "anchored_at": now(), "signer": str(kp.pubkey())})
        print("anchored %s (%d decisions) %s" % (snap, len(decs), sig))
        sent += 1
    return sent


def chain_memo(sig):
    """The memo string stored in a transaction, or None if it cannot be fetched."""
    tx = rpc("getTransaction", [sig, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 0}])
    if not tx:
        return None
    for ix in tx["transaction"]["message"]["instructions"]:
        if ix.get("program") == "spl-memo":
            return ix.get("parsed")
    return None


def verify():
    anchors = load_anchors()
    decisions = {}
    for d in paper.load_paper_decisions():
        decisions.setdefault(d["snapshot"], []).append(d)
    bad = 0
    for a in anchors:
        if a["kind"] == "policy":
            local = paper.policy_hash() == a["sha256"]
        else:
            decs = decisions.get(a["snapshot"], [])
            local = bool(decs) and batch_hash(decs) == a["sha256"] and len(decs) == a["n"]
        try:
            onchain = chain_memo(a["signature"])
            chain_ok = None if onchain is None else onchain == a["memo"]
        except RuntimeError:
            chain_ok = None
        status = "OK" if local and chain_ok else ("LOCAL_OK_CHAIN_UNAVAILABLE" if local and chain_ok is None else "MISMATCH")
        bad += status == "MISMATCH"
        print("%-6s %-34s %s %s" % (a["kind"], a["snapshot"], status, a["signature"][:16]))
    print("%d anchors, %d mismatches" % (len(anchors), bad))
    return bad


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "anchor"
    if cmd == "verify":
        sys.exit(1 if verify() else 0)
    if cmd == "address":
        kp = load_keypair()
        print(str(kp.pubkey()) if kp else "no key")
        sys.exit(0)
    try:
        print("anchored: %d" % anchor_pending())
    except Exception as e:  # reported; the recorder must never fail because of this
        print("anchoring failed: %s" % e)

#!/usr/bin/env python3
"""Devnet settlement of the paper agent's trades (rules: config/settlement.yaml).

Every live ENTER decision becomes a real Solana devnet transaction: the agent
wallet sends position_sol to the vault with a Memo. After hold_hours, once the
pool's return has been graded, the vault sends back position_sol * (1 + return
- cost), or nothing if the position could not be exited (written off, counted
as stuck). Test SOL only; the code refuses any cluster that is not devnet.
This is not a market: prices are real mainnet pool prices, the counterparty is
our own vault. The wallet balance is an on-chain view of the paper ledger.

Keys come only from env vars: SOLANA_DEVNET_KEY (agent), SOLANA_VAULT_KEY
(vault). Never printed or stored.

  python agent/settle.py                run: enter new positions, settle matured ones
  python agent/settle.py fund <sol>     one-off: agent wallet sends <sol> to the vault
  python agent/settle.py status         positions and live balances
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "dejavu"))
import onchain  # noqa: E402
import paper  # noqa: E402
import paper_ledger  # noqa: E402

ROOT = paper.ROOT
CONFIG = ROOT / "config" / "settlement.yaml"
EVENTS = ROOT / "settlement" / "events.jsonl"
START = ROOT / "settlement" / "start.json"
LAMPORTS = 1_000_000_000


def load_config():
    import config
    return config.load(CONFIG)


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def lamports(sol):
    return int(round(sol * LAMPORTS))


def payout_lamports(size_lamports, gross_return, cost):
    """What the vault returns: size * (1 + return - cost), never below zero."""
    return max(0, int(round(size_lamports * (1.0 + gross_return - cost))))


def pid_of(decision):
    return decision["sha256"][:16]


def enter_memo(decision):
    price = str(decision.get("entry_price_usd"))[:14]
    return "ct1|enter|%s|%s|%s" % (pid_of(decision), decision["pool_address"], price)


def exit_memo(pid, gross_return, payout, written_off=False):
    if written_off:
        return "ct1|exit|%s|writeoff|payout=0" % pid
    return "ct1|exit|%s|ret=%+.4f|payout=%d" % (pid, gross_return, payout)


def load_events():
    if not EVENTS.exists():
        return []
    return [json.loads(l) for l in EVENTS.read_text().splitlines() if l]


def append_event(ev):
    EVENTS.parent.mkdir(exist_ok=True)
    with open(EVENTS, "a") as f:
        f.write(json.dumps(ev, sort_keys=True) + "\n")


def positions(events):
    """{pid: position dict} derived from the append-only event log."""
    pos = {}
    for ev in events:
        if ev["event"] == "enter":
            pos[ev["pid"]] = dict(ev, status="open")
        elif ev["event"] == "exit" and ev["pid"] in pos:
            pos[ev["pid"]].update(status="stuck" if ev["written_off"] else "closed",
                                  exit_sig=ev["signature"], gross_return=ev.get("gross_return"),
                                  payout_lamports=ev["payout_lamports"], exited_at=ev["at"])
    return pos


def chain_memos(address, limit=200):
    """Memo strings of the most recent transactions of an address (for reconciliation)."""
    try:
        res = onchain.rpc("getSignaturesForAddress", [address, {"limit": limit}])
    except RuntimeError:
        return None
    out = set()
    for r in res:
        m = r.get("memo")
        if m and "] " in m:
            out.add(m.split("] ", 1)[1])
    return out


def keys():
    from solders.keypair import Keypair
    out = []
    for name in ("SOLANA_DEVNET_KEY", "SOLANA_VAULT_KEY"):
        raw = os.environ.get(name, "").strip()
        out.append(Keypair.from_bytes(bytes(json.loads(raw))) if raw else None)
    return out


def transfer_ix(src, dst, amount):
    from solders.system_program import TransferParams, transfer
    return transfer(TransferParams(from_pubkey=src, to_pubkey=dst, lamports=amount))


def balance(address):
    return onchain.rpc("getBalance", [address])["value"]


def run():
    onchain.assert_devnet()
    cfg = load_config()
    agent, vault = keys()
    if agent is None or vault is None:
        print("SOLANA_DEVNET_KEY or SOLANA_VAULT_KEY not set: settlement skipped")
        return 0
    if str(agent.pubkey()) != cfg["agent_address"] or str(vault.pubkey()) != cfg["vault_address"]:
        raise RuntimeError("key does not match the address declared in config/settlement.yaml")
    if not START.exists():
        START.parent.mkdir(exist_ok=True)
        START.write_text(json.dumps({
            "started_at": now_iso(), "agent_address": cfg["agent_address"],
            "vault_address": cfg["vault_address"],
            "agent_balance_lamports": balance(cfg["agent_address"]),
            "vault_balance_lamports": balance(cfg["vault_address"])}, indent=1) + "\n")
        print("settlement started")
    start_ts = datetime.strptime(json.loads(START.read_text())["started_at"], "%Y-%m-%dT%H:%M:%SZ") \
        .replace(tzinfo=timezone.utc).timestamp()
    events = load_events()
    pos = positions(events)
    agent_memos = chain_memos(cfg["agent_address"])
    vault_memos = chain_memos(cfg["vault_address"])
    size = lamports(cfg["position_sol"])
    done = 0

    # 1. exits first (they free capital)
    import evidence
    idx = paper_ledger.outcome_index(evidence.load_grades())
    hold = "%dh" % int(cfg["hold_hours"])
    for pid, p in sorted(pos.items()):
        if p["status"] != "open":
            continue
        h = (idx.get((p["snapshot"], p["pool_address"])) or {}).get(hold)
        if not h:
            continue
        if h.get("return") is not None:
            ret, off = h["return"], False
        elif h.get("status") == "no_trades_after_entry":
            ret, off = None, True
        else:
            continue
        pay = 0 if off else payout_lamports(size, ret, cfg["cost_round_trip"])
        memo = exit_memo(pid, ret, pay, off)
        if vault_memos is not None and memo in vault_memos:
            print("exit already on chain, not paying twice:", pid)
            continue
        ixs = [onchain.memo_instruction(vault, memo)]
        if pay > 0:
            ixs.insert(0, transfer_ix(vault.pubkey(), agent.pubkey(), pay))
        sig, slot = onchain.send_ixs(vault, ixs)
        append_event({"event": "exit", "pid": pid, "at": now_iso(), "gross_return": ret,
                      "written_off": off, "payout_lamports": pay, "signature": sig, "slot": slot,
                      "memo": memo})
        print("exit %s %s payout=%d lamports" % (p["pool_name"], "WRITE-OFF" if off else "%+.2f%%" % (100 * ret), pay))
        done += 1

    # 2. entries
    open_n = sum(1 for p in positions(load_events()).values() if p["status"] == "open")
    entered = 0
    for d in paper.load_paper_decisions():
        if d["action"] != "ENTER" or not d.get("live") or pid_of(d) in pos:
            continue
        taken = datetime.strptime(d["decided_for"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
        if taken < start_ts or (datetime.now(timezone.utc).timestamp() - taken) > 3 * 3600:
            continue  # before the start, or too stale to be a live entry price
        if entered >= cfg["max_new_positions_per_run"] or open_n >= cfg["max_open_positions"]:
            print("entry caps reached; remaining decisions are not settled")
            break
        memo = enter_memo(d)
        if agent_memos is not None and memo in agent_memos:
            print("entry already on chain, not entering twice:", pid_of(d))
            continue
        sig, slot = onchain.send_ixs(agent, [transfer_ix(agent.pubkey(), vault.pubkey(), size),
                                             onchain.memo_instruction(agent, memo)])
        append_event({"event": "enter", "pid": pid_of(d), "at": now_iso(), "decided_for": d["decided_for"],
                      "snapshot": d["snapshot"], "pool_address": d["pool_address"],
                      "pool_name": d.get("pool_name"), "entry_price_usd": d.get("entry_price_usd"),
                      "size_lamports": size, "signature": sig, "slot": slot, "memo": memo})
        print("enter %s %d lamports %s" % (d.get("pool_name"), size, sig[:16]))
        entered += 1
        open_n += 1
        done += 1
    return done


def fund(sol):
    onchain.assert_devnet()
    agent, vault = keys()
    cfg = load_config()
    if agent is None:
        raise RuntimeError("SOLANA_DEVNET_KEY not set")
    if str(agent.pubkey()) != cfg["agent_address"]:
        raise RuntimeError("agent key does not match config/settlement.yaml")
    from solders.pubkey import Pubkey
    sig, _ = onchain.send_ixs(agent, [
        transfer_ix(agent.pubkey(), Pubkey.from_string(cfg["vault_address"]), lamports(sol)),
        onchain.memo_instruction(agent, "ct1|fund|vault|%s" % lamports(sol))])
    print("funded vault with %s SOL: %s" % (sol, sig))


def status():
    cfg = load_config()
    pos = positions(load_events())
    print("agent %.4f SOL, vault %.4f SOL" % (balance(cfg["agent_address"]) / LAMPORTS,
                                              balance(cfg["vault_address"]) / LAMPORTS))
    for p in pos.values():
        print(p["status"], p["pool_name"], p.get("gross_return"))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    try:
        if cmd == "fund":
            fund(float(sys.argv[2]))
        elif cmd == "status":
            status()
        else:
            print("settlement actions: %d" % run())
    except Exception as e:  # reported; the recorder must never fail because of this
        print("settlement failed: %s" % e)
        sys.exit(0 if cmd == "run" else 1)

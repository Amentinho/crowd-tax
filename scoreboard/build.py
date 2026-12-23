#!/usr/bin/env python3
"""Build docs/data.json for the scoreboard page from grades/, data/ and
decisions/. Pure function of the repository contents (no API calls)."""

import glob
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "agent"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "dejavu"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "grader"))
import evidence  # noqa: E402
import paper  # noqa: E402
import paper_ledger  # noqa: E402
import sentinel  # noqa: E402

ROOT = evidence.ROOT
BINS = [-100, -50, -25, -10, -5, -2, 0, 2, 5, 10, 25, 50, 100]  # percentage points


def histogram(diffs):
    counts = [0] * (len(BINS) + 1)
    for d in diffs:
        pts = d * 100
        i = sum(pts >= b for b in BINS)
        counts[i] += 1
    labels = ["< %d" % BINS[0]] + ["%d to %d" % (BINS[i], BINS[i + 1]) for i in range(len(BINS) - 1)] \
        + ["≥ %d" % BINS[-1]]
    return [{"bin": l, "n": c} for l, c in zip(labels, counts)]


def collection_stats():
    runs, failed, calls = 0, 0, 0
    first = last = None
    hours = set()
    for f in sorted(glob.glob(str(ROOT / "data" / "20*" / "*.json"))):
        d = json.loads(Path(f).read_text())
        started = d["run"]["started_at"]
        runs += 1
        calls += len(d["run"].get("calls", []))
        failed += bool(d["run"].get("failed_endpoints"))
        first = first or started
        last = started
        hours.add(started[:13])
    span = None
    if first:
        trunc = lambda t: evidence.parse_ts(t[:13] + ":00:00Z")
        span = int((trunc(last) - trunc(first)).total_seconds() // 3600) + 1
    return {"snapshots": runs, "runs_with_a_failed_endpoint": failed, "api_calls_recorded": calls,
            "first": first, "last": last, "hours_covered": len(hours), "hours_in_span": span}


def paper_section(grades):
    """Paper agent ledger and Solana anchors, or None if there are no decisions yet."""
    try:
        policy = paper.load_policy()
        decisions = paper.load_paper_decisions()
    except Exception:
        return None
    if not decisions:
        return None
    out = paper_ledger.ledger(decisions, grades, policy, exit_hours=1,  # headline: hourly feedback
                              checks=paper_ledger.load_checks())
    write_excluded(out)
    recent = sorted(decisions, key=lambda d: d["decided_for"], reverse=True)[:15]
    out["recent"] = [{k: d.get(k) for k in ("decided_for", "pool_name", "pool_address", "rank", "action",
                                              "reason", "live")} for d in recent]
    anchors_file = ROOT / "anchors" / "anchors.jsonl"
    anchors = [json.loads(l) for l in anchors_file.read_text().splitlines() if l] if anchors_file.exists() else []
    out["anchors"] = {"count": len(anchors), "cluster": "devnet",
                      "signer": anchors[-1]["signer"] if anchors else None,
                      "policy_sha256": paper.policy_hash(),
                      "latest": [{k: a[k] for k in ("kind", "decided_for", "n", "sha256", "signature", "anchored_at")}
                                 for a in anchors[-8:]][::-1]}
    return out


def settlement_section():
    """Devnet settlement summary (live balances from the RPC), or None before it starts."""
    start_f = ROOT / "settlement" / "start.json"
    if not start_f.exists():
        return None
    import settle
    cfg = settle.load_config()
    start = json.loads(start_f.read_text())
    pos = settle.positions(settle.load_events())
    size = settle.lamports(cfg["position_sol"])
    closed = [p for p in pos.values() if p["status"] == "closed"]
    stuck = [p for p in pos.values() if p["status"] == "stuck"]
    open_ = [p for p in pos.values() if p["status"] == "open"]
    settled_pnl = sum(p["payout_lamports"] - size for p in closed + stuck)
    live = {}
    try:
        import requests
        for name, addr in (("agent", cfg["agent_address"]), ("vault", cfg["vault_address"])):
            r = requests.post("https://api.devnet.solana.com", timeout=10, json={
                "jsonrpc": "2.0", "id": 1, "method": "getBalance", "params": [addr]})
            live[name] = r.json()["result"]["value"] / 1e9
    except Exception:
        live = {}
    events = settle.load_events()
    recent = []
    for ev in sorted(events, key=lambda e: e["at"], reverse=True):
        p = pos.get(ev["pid"], {})
        recent.append({"event": ev["event"], "at": ev["at"], "pool_name": p.get("pool_name"),
                       "signature": ev["signature"], "gross_return": ev.get("gross_return"),
                       "written_off": ev.get("written_off"),
                       "sol": (ev.get("size_lamports") if ev["event"] == "enter" else ev.get("payout_lamports")) / 1e9})
        if len(recent) >= 14:
            break
    return {"started_at": start["started_at"], "agent_address": cfg["agent_address"],
            "vault_address": cfg["vault_address"], "hold_hours": cfg["hold_hours"],
            "position_sol": cfg["position_sol"], "cost_round_trip": cfg["cost_round_trip"],
            "start_agent_sol": start["agent_balance_lamports"] / 1e9,
            "balance_now_sol": live.get("agent"), "vault_now_sol": live.get("vault"),
            "settled_pnl_sol": settled_pnl / 1e9,
            "settled_pnl_pct": (settled_pnl / (size * (len(closed) + len(stuck)))) if (closed or stuck) else None,
            "open": len(open_), "closed": len(closed), "stuck": len(stuck),
            "transactions": len(events), "recent": recent,
            "note": "Devnet test SOL. Real mainnet pool prices, our own vault as counterparty: not a market."}


def write_excluded(paper_out):
    """docs/paper_excluded.json: every exit left out of the "without unsellable" figures."""
    rows = paper_out.pop("excluded")
    paper_out["excluded_count"] = len(rows)
    (ROOT / "docs" / "paper_excluded.json").write_text(json.dumps(
        {"rule": paper_out["unsellable_rule"], "position_usd": paper_out["position_usd"], "rows": rows},
        indent=1) + "\n")


def write_verify_bundle():
    """docs/verify.json: the exact decision lines behind the latest anchors, so
    the page can recompute each hash in the browser and compare it with Solana."""
    anchors_file = ROOT / "anchors" / "anchors.jsonl"
    if not anchors_file.exists():
        return
    by_snap = {}
    for d in paper.load_paper_decisions():
        by_snap.setdefault(d["snapshot"], []).append(d)
    batches = []
    for a in [json.loads(l) for l in anchors_file.read_text().splitlines() if l]:
        if a["kind"] != "paper" or a["snapshot"] not in by_snap:
            continue
        lines = [paper.canonical(d) for d in sorted(by_snap[a["snapshot"]], key=lambda d: d["pool_address"])]
        batches.append({"decided_for": a["decided_for"], "signature": a["signature"], "lines": lines,
                        "pools": ["%s %s" % (d["action"], d.get("pool_name")) for d in by_snap[a["snapshot"]]]})
    (ROOT / "docs" / "verify.json").write_text(json.dumps({"batches": batches[-12:][::-1]}) + "\n")


def buyer_section(grades):
    """The pay-per-check agent: what it paid for, what the guard refused, and what
    refused and entered pools did afterwards. None before its first event."""
    f = ROOT / "buyer" / "events.jsonl"
    if not f.exists():
        return None
    import paper_ledger
    events = [json.loads(l) for l in f.read_text().splitlines() if l]
    program = json.loads((ROOT / "config" / "program.json").read_text())["program_id"]
    idx = paper_ledger.outcome_index(grades)

    def later(kind):
        got = [((idx.get((e["snapshot"], e["pool_address"])) or {}).get("1h") or {}).get("return")
               for e in events if e["event"] == kind]
        got = sorted(r for r in got if r is not None)
        n = len(got)
        return {"count": sum(e["event"] == kind for e in events), "graded": n,
                "median_1h": None if not n else (got[(n - 1) // 2] + got[n // 2]) / 2}
    checks = [e for e in events if e["event"] == "check"]
    return {"program_id": program, "checks": len(checks),
            "paid_sol": sum(e["price_lamports"] for e in checks) / 1e9,
            "entered": later("enter"), "refused": later("refused"),
            "recent": [{k: e.get(k) for k in ("event", "at", "pool_name", "stance", "reason", "gross_return", "signature")}
                       for e in reversed(events) if e["event"] in ("check", "enter", "refused", "exit")][:15]}


def main():
    write_verify_bundle()
    grades = evidence.load_grades()
    horizons = {}
    for h in evidence.HORIZON_SECONDS:
        rows = evidence.pairs(grades, h)
        first = [r for r in rows if r["first_appearance"]]
        horizons[h] = {
            "all": evidence.describe(rows),
            "first_appearances": evidence.describe(first),
            "by_rank": {b: evidence.describe([r for r in first if evidence.rank_bucket(r["rank"]) == b])
                        for b in evidence.RANK_BUCKETS},
            "histogram_all": histogram([r["diff"] for r in rows]),
        }
    old = [g for g in grades if g.get("control_rule", 1) < evidence.CONTROL_RULE]
    legacy = {}
    for h in evidence.HORIZON_SECONDS:
        rows = evidence.pairs(old, h, control_rule=1)
        legacy[h] = {"all": evidence.describe(rows),
                     "first_appearances": evidence.describe([r for r in rows if r["first_appearance"]])}
    decisions = sentinel.load_decisions()
    real = [d for d in decisions if not d.get("none")]
    real.sort(key=lambda d: d["decided_for"], reverse=True)
    actions = {}
    for d in real:
        actions[d["action"]] = actions.get(d["action"], 0) + 1
    out = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "control_rule": evidence.CONTROL_RULE,
        "collection": collection_stats(),
        "horizons": horizons,
        # earlier snapshots: control pools only had to trade once in 24h, so
        # many were quiet; shown for transparency, not as the headline
        "legacy_control_rule_1": legacy,
        "paper": paper_section(grades),
        "settlement": settlement_section(),
        "buyer": buyer_section(grades),
        "sentinel": {"scorecard": sentinel.score(decisions, grades), "actions": actions,
                     "recent": real[:25], "threshold_pts": sentinel.THRESHOLD * 100,
                     "min_observations": evidence.MIN_OBSERVATIONS},
        "attribution": {"coingecko": "https://www.coingecko.com",
                        "geckoterminal": "https://www.geckoterminal.com"},
    }
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "data.json").write_text(json.dumps(out, indent=1) + "\n")
    print("scoreboard data: %d pairs at 24h" % horizons["24h"]["all"].get("n", 0))


if __name__ == "__main__":
    main()

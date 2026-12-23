"""Paper ledger: scores the paper agent's decisions against graded outcomes.

For every decision (ENTER or SKIP) the return of that pool is read from
grades/ at each horizon. Net return = gross return - flat round-trip cost
(config/paper.yaml). A pool with no trade after entry cannot be exited: it is
counted as stuck and shown separately, never dropped.

Groups: ALL (the naive "buy every newly trending pool"), ENTER (what the
agent bought), SKIP (what it avoided). The point of the agent is the
difference between ENTER and ALL.

Some pools print a price hundreds of times higher on a trade worth cents, after
normal trading has stopped. An exit is "unsellable" if its one-minute candle
traded less than the position (position_usd): the whole position could not
have been sold at that price. This rule was chosen on 23 December 2026, AFTER
seeing the results. It does not replace the original figures: mean_net,
median_net and the rest are unchanged, and the figures without unsellable exits,
with them written off, and trimmed are reported next to them.
"""
import json
import math
import random
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import evidence  # noqa: E402

HORIZONS = ["1h", "6h", "24h"]
CHECKS = HERE.parent / "reports" / "exit_checks.jsonl"
TRIM = 0.05  # share of rows cut from each end for the trimmed mean


def outcome_index(grades):
    idx = {}
    for g in grades:
        for r in g["pools"]:
            if r["cohort"] == "trending":
                idx[(g["snapshot"], r["pool_address"])] = r["horizons"]
    return idx


def load_checks(path=CHECKS):
    """{(pool, candle_ts): volume_usd or None}, written by agent/exit_checks.py."""
    if not path.exists():
        return {}
    rows = [json.loads(l) for l in path.read_text().splitlines() if l]
    return {(r["pool_address"], r["candle_ts"]): r["volume_usd"] for r in rows}


def exit_volume(pool_address, h, checks):
    v = h.get("exit_minute_volume_usd")
    return v if v is not None else (checks or {}).get((pool_address, h.get("last_candle_ts")))


def trimmed_mean(xs, share=TRIM):
    if not xs:
        return None
    k = math.ceil(len(xs) * share) if len(xs) > 2 else 0
    s = sorted(xs)
    return statistics.fmean(s[k:len(s) - k] or s)


def describe(xs):
    return {"graded": len(xs), "mean_net": statistics.fmean(xs) if xs else None,
            "median_net": statistics.median(xs) if xs else None,
            "trimmed_mean_net": trimmed_mean(xs),
            "win_rate": sum(x > 0 for x in xs) / len(xs) if xs else None}


def excluded_rows(rows, policy, checks):
    """Every unsellable exit among the decisions, one row per horizon."""
    out = []
    for r in rows:
        d = r["d"]
        for horizon in HORIZONS:
            h = (r["horizons"] or {}).get(horizon)
            if not h or h.get("return") is None:
                continue
            v = exit_volume(d["pool_address"], h, checks)
            if v is not None and v < policy["position_usd"]:
                out.append({"decided_for": d["decided_for"], "pool_name": d.get("pool_name"),
                            "pool_address": d["pool_address"], "action": d["action"], "horizon": horizon,
                            "net_return": h["return"] - policy["cost_round_trip"],
                            "exit_minute_volume_usd": v})
    return out


def bootstrap_ci(xs, seed=7, n=2000):
    if len(xs) < 2:
        return None
    rng = random.Random(seed)
    means = sorted(statistics.fmean(rng.choices(xs, k=len(xs))) for _ in range(n))
    return [means[int(0.025 * n)], means[int(0.975 * n)]]


def summarise(rows, horizon, policy, checks=None):
    cost, size = policy["cost_round_trip"], policy["position_usd"]
    nets, stuck, awaiting = [], 0, 0
    sellable, unsellable, unchecked = [], 0, 0
    for r in rows:
        h = (r["horizons"] or {}).get(horizon)
        if h is None:
            awaiting += 1
        elif h.get("return") is not None:
            nets.append(h["return"] - cost)
            v = exit_volume(r["d"]["pool_address"], h, checks) if "d" in r else h.get("exit_minute_volume_usd")
            if v is not None and v < size:
                unsellable += 1
            else:  # an exit with no volume on record is kept, and counted
                unchecked += v is None
                sellable.append(h["return"] - cost)
        elif h.get("status") == "no_trades_after_entry":
            stuck += 1
        else:
            awaiting += 1
    out = {"decided": len(rows), "graded": len(nets), "stuck": stuck, "awaiting": awaiting,
           "mean_net": None, "median_net": None, "win_rate": None, "pnl_usd": None, "mean_ci95": None,
           "trimmed_mean_net": trimmed_mean(nets), "unsellable": unsellable, "unchecked": unchecked,
           "without_unsellable": describe(sellable),
           # nothing comes back, as agent/settle.py treats a position it cannot exit
           "unsellable_as_loss": describe(sellable + [-1.0] * unsellable)}
    if nets:
        out.update(mean_net=statistics.fmean(nets), median_net=statistics.median(nets),
                   win_rate=sum(1 for x in nets if x > 0) / len(nets),
                   pnl_usd=sum(size * x for x in nets), mean_ci95=bootstrap_ci(nets))
    return out


def ledger(decisions, grades, policy, exit_hours=None, checks=None):
    idx = outcome_index(grades)
    rows = []
    for d in decisions:
        if d.get("none") or d["action"] not in ("ENTER", "SKIP"):
            continue
        rows.append({"d": d, "horizons": idx.get((d["snapshot"], d["pool_address"]))})
    groups = {"ALL": rows, "ENTER": [r for r in rows if r["d"]["action"] == "ENTER"],
              "SKIP": [r for r in rows if r["d"]["action"] == "SKIP"]}
    table = {name: {h: summarise(g, h, policy, checks) for h in HORIZONS} for name, g in groups.items()}
    reasons = {}
    for r in rows:
        reasons[r["d"]["reason"]] = reasons.get(r["d"]["reason"], 0) + 1
    exit_h = "%dh" % int(exit_hours or policy["exit_horizon_hours"])
    curve = {"ENTER": [], "ALL": []}
    for name in curve:
        total = 0.0
        for r in sorted(groups[name], key=lambda r: r["d"]["decided_for"]):
            h = (r["horizons"] or {}).get(exit_h)
            if h and h.get("return") is not None:
                total += policy["position_usd"] * (h["return"] - policy["cost_round_trip"])
                curve[name].append({"t": r["d"]["decided_for"], "pnl_usd": round(total, 2)})
    return {"policy_version": policy["policy_version"], "exit_horizon": exit_h,
            "position_usd": policy["position_usd"], "cost_round_trip": policy["cost_round_trip"],
            "decisions": len(rows), "by_reason": reasons, "table": table, "curve_exit_horizon": curve,
            "excluded": excluded_rows(rows, policy, checks),
            "unsellable_rule": "exit minute traded less than position_usd; chosen after seeing the results",
            "note": "Paper money. Net of a flat round-trip cost assumption. Stuck = no trade after entry, "
                    "so the position could not be exited. Small samples: read the intervals."}

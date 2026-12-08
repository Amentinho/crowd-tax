#!/usr/bin/env python3
"""What coins do around CoinGecko's trending list (rules: config/coins.yaml, declared first).

Writes docs/coins.json and reports/coins.md.
"""
import glob
import json
import random
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import coin_watch  # noqa: E402
import config  # noqa: E402
import lifecycle  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
HOUR = 3600
# name: (anchor, start offset, end offset) in hours; anchor "in" = arrival, "out" = exit
WINDOWS = [("before_24h", "in", -24, 0), ("before_6h", "in", -6, 0), ("before_1h", "in", -1, 0),
           ("after_1h", "in", 0, 1), ("after_6h", "in", 0, 6), ("after_24h", "in", 0, 24), ("after_48h", "in", 0, 48),
           ("exit_1h", "out", 0, 1), ("exit_6h", "out", 0, 6), ("exit_24h", "out", 0, 24),
           ("knew_24h_sold_1h_after", "in", -24, 1), ("knew_6h_sold_6h_after", "in", -6, 6)]


def load_snapshots():
    out = []
    for f in sorted(glob.glob(str(ROOT / "data" / "20*" / "*.json"))):
        s = json.loads(Path(f).read_text())
        if s.get("trending_search_coins"):
            on_solana = {c["coin_id"] for c in s.get("trending_coins_on_solana") or []}
            out.append((lifecycle.ts(s["run"]["started_at"]), s["trending_search_coins"], on_solana))
    return sorted(out, key=lambda x: x[0])


def arrivals(snaps, cfg):
    gap, away = cfg["max_gap_hours"] * HOUR, cfg["exit_after_hours"] * HOUR
    skip = {c["coin_id"] for c in snaps[0][1]} if snaps else set()
    seen = {}
    for i, (t, coins, on_solana) in enumerate(snaps):
        for c in coins:
            k = c["coin_id"]
            if k in skip:
                continue
            if k not in seen:
                if t - snaps[i - 1][0] > gap:
                    skip.add(k)
                    continue
                seen[k] = {"coin": k, "t_in": t, "rank": c.get("market_cap_rank"), "solana": False, "listed": []}
            seen[k]["listed"].append(i)
            seen[k]["solana"] |= k in on_solana
    for e in seen.values():
        idx = e.pop("listed")
        e["t_out"] = None
        for j, i in enumerate(idx):
            nxt = snaps[idx[j + 1]][0] if j + 1 < len(idx) else snaps[-1][0]
            if i + 1 < len(snaps) and nxt - snaps[i][0] >= away:
                e["t_out"] = snaps[i + 1][0]
                break
    return list(seen.values())


def value_at(series, t, max_age=3 * HOUR):
    """Last point at or before t from [[ms, value], ...], if recent enough."""
    best = None
    for ms, v in series:
        if ms / 1000 > t:
            break
        if t - ms / 1000 <= max_age:
            best = v
    return best


def move(chart, e, anchor, start, end, now):
    t = e["t_in"] if anchor == "in" else e["t_out"]
    if t is None or t + end * HOUR > now:
        return None
    a = value_at(chart["prices"], t + start * HOUR)
    b = value_at(chart["prices"], t + end * HOUR)
    return None if not a or b is None else b / a - 1


def pick_control(e, mcap, candidates, chart_of, cfg):
    """A never-trending Solana coin of similar market cap at arrival, or None."""
    rng = random.Random("%d-%s" % (cfg["seed"], e["coin"]))
    near = sorted(c["id"] for c in candidates if c.get("market_cap")
                  and mcap * cfg["match_low"] / 2 <= c["market_cap"] <= mcap * cfg["match_high"] * 2)
    for coin in rng.sample(near, min(6, len(near))):
        chart = chart_of(coin)
        m = chart and value_at(chart["market_caps"], e["t_in"])
        if m and cfg["match_low"] * mcap <= m <= cfg["match_high"] * mcap:
            return coin, chart
    return None, None


def analyse(rows, cfg):
    groups = {}
    tests = {"all": lambda r: True, "solana": lambda r: r["solana"],
             "large": lambda r: r["rank"] is not None and r["rank"] <= cfg["large_max_rank"],
             "smaller": lambda r: r["rank"] is None or r["rank"] > cfg["large_max_rank"]}
    for name, test in tests.items():
        sel = [r for r in rows if test(r)]
        windows = {}
        for key, *_ in WINDOWS:
            pairs = [r["moves"][key] for r in sel if r["moves"][key][0] is not None]
            diffs = [a - b for a, b in pairs if b is not None]
            windows[key] = {"trending": lifecycle.describe([a for a, _ in pairs], cfg["min_group"]),
                            "minus_control": lifecycle.describe(diffs, cfg["min_group"])}
        groups[name] = {"coins": len(sel), "with_control": sum(r["has_control"] for r in sel), "windows": windows}
    return groups


def report(doc):
    def cell(m):
        if "median" not in m:
            return "too few (n=%d)" % m["n"]
        return "%+.1f%% (%+.1f%% to %+.1f%%, n=%d)" % (100 * m["median"], 100 * m["ci95"][0], 100 * m["ci95"][1], m["n"])
    lines = ["# Coins and the trending list (exploratory)", "",
             "Rules declared before computing: `config/coins.yaml`. Updated %s. Medians with 95%% intervals, before fees." % doc["generated_at"], ""]
    for name, g in doc["groups"].items():
        lines += ["## %s: %d coins, %d with a control" % (name, g["coins"], g["with_control"]), "",
                  "| Window | Trending coin | Minus similar coin |", "|---|---|---|"]
        lines += ["| %s | %s | %s |" % (k.replace("_", " "), cell(w["trending"]), cell(w["minus_control"]))
                  for k, w in g["windows"].items()]
        lines.append("")
    return "\n".join(lines)


def main():
    import cg
    cfg = config.load(ROOT / "config" / "coins.yaml")
    snaps = load_snapshots()
    eps = arrivals(snaps, cfg)
    ever = {c["coin_id"] for _, coins, _ in snaps for c in coins}
    client = cg.Client()
    client.check_budget()
    candidates = [c for c in coin_watch.markets(client) if c["id"] not in ever]
    charts = {}

    def chart_of(coin):
        if coin not in charts:
            charts[coin] = client.get("/coins/%s/market_chart" % coin, {"vs_currency": "usd", "days": 14}, cache=False)
        return charts[coin]

    now = int(time.time())
    rows = []
    for e in eps:
        chart = chart_of(e["coin"])
        if not chart:
            continue
        mcap = value_at(chart["market_caps"], e["t_in"])
        control = pick_control(e, mcap, candidates, chart_of, cfg)[1] if mcap else None
        rows.append({"solana": e["solana"], "rank": e["rank"], "has_control": control is not None,
                     "moves": {k: (move(chart, e, a, s, t, now), move(control, e, a, s, t, now) if control else None)
                               for k, a, s, t in WINDOWS}})
    doc = {"groups": analyse(rows, cfg), "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "attribution": "Data provided by CoinGecko"}
    (ROOT / "docs" / "coins.json").write_text(json.dumps(doc, indent=1) + "\n")
    (ROOT / "reports" / "coins.md").write_text(report(doc))
    print("coin study: %d arrivals, %d analysed, %d live calls" % (len(eps), len(rows), client.live_calls))


if __name__ == "__main__":
    main()

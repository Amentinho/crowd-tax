#!/usr/bin/env python3
"""Trending lifecycle and gem study (rules: config/lifecycle.yaml, declared first).

Writes docs/lifecycle.json and reports/lifecycle.md.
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
import config  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
HOUR = 3600
BEFORE, AFTER, EXIT = (24, 6, 1), (1, 6, 24, 48), (1, 6, 24)


def ts(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def load_snapshots():
    out = []
    for f in sorted(glob.glob(str(ROOT / "data" / "20*" / "*.json"))):
        s = json.loads(Path(f).read_text())
        if s.get("trending_pools"):
            out.append((ts(s["run"]["started_at"]), s["trending_pools"]))
    return sorted(out, key=lambda x: x[0])


def episodes(snaps, cfg):
    """First appearance (and exit, if any) of every pool whose arrival we saw."""
    gap, away = cfg["max_gap_hours"] * HOUR, cfg["exit_after_hours"] * HOUR
    full = next((i for i, (_, p) in enumerate(snaps) if len(p) >= 40), len(snaps))
    already = {p["pool_address"] for _, pools in snaps[:full + 1] for p in pools}
    seen = {}
    for i, (t, pools) in enumerate(snaps):
        for p in pools:
            a = p["pool_address"]
            if a in already:
                continue
            if a not in seen:
                if t - snaps[i - 1][0] > gap:
                    already.add(a)
                    continue
                seen[a] = {"pool": a, "t_in": t, "at_entry": p, "listed": []}
            seen[a]["listed"].append(i)
    for e in seen.values():
        e["t_out"] = None
        idx = e.pop("listed")
        for j, i in enumerate(idx):
            nxt = snaps[idx[j + 1]][0] if j + 1 < len(idx) else snaps[-1][0]
            if i + 1 < len(snaps) and nxt - snaps[i][0] >= away:
                e["t_out"] = snaps[i + 1][0]
                break
    return list(seen.values())


def price_at(candles, t):
    """Close of the last hourly candle finished by t, if within the previous 24h."""
    done = [c for c in candles if c[0] + HOUR <= t and c[0] + HOUR > t - 24 * HOUR]
    return max(done)[4] if done else None


def move(candles, start, end, now):
    if end > now:
        return None
    a, b = price_at(candles, start), price_at(candles, end)
    return None if not a or b is None else b / a - 1


def median_ci(values, seed=7, resamples=2000):
    rng = random.Random(seed)
    meds = sorted(statistics.median(rng.choices(values, k=len(values))) for _ in range(resamples))
    return [meds[int(0.025 * resamples)], meds[int(0.975 * resamples) - 1]]


def describe(values, min_group):
    values = [v for v in values if v is not None]
    out = {"n": len(values)}
    if len(values) >= min_group:
        out.update(median=statistics.median(values), ci95=median_ci(values),
                   share_up=sum(v > 0 for v in values) / len(values))
    return out


def group(age_days, cfg):
    if age_days is None:
        return None
    if age_days < cfg["new_max_age_days"]:
        return "new"
    return "established" if age_days >= cfg["established_min_age_days"] else "between"


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def traits(e, candles):
    p, tx = e["at_entry"], e["at_entry"].get("transactions_h1") or {}
    liq, vol = num(p.get("reserve_in_usd")), num(p.get("volume_usd_h24"))
    return {"age_days": e["age_days"], "liquidity_usd": liq, "volume_24h_usd": vol,
            "volume_per_liquidity": vol / liq if liq and vol is not None else None,
            "unique_traders_1h": num(tx.get("unique_traders")),
            "buys_per_sell": tx["buys"] / tx["sells"] if tx.get("sells") else None,
            "rank": p.get("rank"), "change_prev_24h": move(candles, e["t_in"] - 24 * HOUR, e["t_in"], e["t_in"])}


def analyse(eps, candles_by_pool, cfg, now):
    rows = []
    for e in eps:
        c = candles_by_pool.get(e["pool"])
        if c is None:
            continue
        t, out = e["t_in"], e["t_out"]
        created = e["at_entry"].get("pool_created_at")
        e["age_days"] = (t - ts(created)) / 86400 if created else None
        row = {"group": group(e["age_days"], cfg), "left": out is not None, "traits": traits(e, c)}
        for h in BEFORE:
            row["before_%dh" % h] = move(c, t - h * HOUR, t, now)
        for h in AFTER:
            row["after_%dh" % h] = move(c, t, t + h * HOUR, now)
        for h in EXIT:
            row["exit_%dh" % h] = None if out is None else move(c, out, out + h * HOUR, now)
        end = t + cfg["gem_window_hours"] * HOUR
        entry = price_at(c, t)
        if entry and end <= now:  # only pools whose whole window has passed
            highs = [x[2] for x in c if t <= x[0] + HOUR and x[0] < end]
            row["gem"] = bool(highs) and max(highs) >= cfg["gem_multiple"] * entry
        rows.append(row)
    keys = ["before_%dh" % h for h in BEFORE] + ["after_%dh" % h for h in AFTER] + ["exit_%dh" % h for h in EXIT]
    groups = {}
    for name in ("all", "new", "between", "established"):
        sel = [r for r in rows if name == "all" or r["group"] == name]
        groups[name] = {"pools": len(sel), "left_the_list": sum(r["left"] for r in sel),
                        "moves": {k: describe([r[k] for r in sel], cfg["min_group"]) for k in keys}}
    judged = [r for r in rows if "gem" in r]
    gems = [r for r in judged if r["gem"]]
    gem = {"pools_judged": len(judged), "gems": len(gems), "needed": cfg["min_gems"]}
    if len(gems) >= cfg["min_gems"]:
        def med(sel, k):
            v = [r["traits"][k] for r in sel if r["traits"][k] is not None]
            return statistics.median(v) if v else None
        gem["traits"] = {k: {"gems": med(gems, k), "others": med([r for r in judged if not r["gem"]], k)}
                         for k in gems[0]["traits"]}
    return {"groups": groups, "gems": gem}


def report(doc):
    lines = ["# Trending lifecycle and gems (exploratory)", "",
             "Rules declared before computing: `config/lifecycle.yaml`. Updated %s." % doc["generated_at"],
             "%d pools whose arrival on the trending list we saw. A few days of one market; medians of price moves, before fees." % doc["groups"]["all"]["pools"], ""]
    for name, g in doc["groups"].items():
        lines += ["## %s (%d pools, %d have left the list)" % (name, g["pools"], g["left_the_list"]), "",
                  "| Window | n | Median | 95% interval | Share up |", "|---|---|---|---|---|"]
        for k, m in g["moves"].items():
            lines.append("| %s | %d | %s |" % (k.replace("_", " "), m["n"], "too few | | " if "median" not in m else
                         "%+.1f%% | %+.1f%% to %+.1f%% | %.0f%%" % (100 * m["median"], 100 * m["ci95"][0], 100 * m["ci95"][1], 100 * m["share_up"])))
        lines.append("")
    g = doc["gems"]
    lines += ["## Gems", "", "%d of %d pools with a full window reached the declared multiple; %d gems are needed before comparing traits." % (g["gems"], g["pools_judged"], g["needed"])]
    if "traits" in g:
        lines += ["", "| Known at appearance (median) | Gems | Others |", "|---|---|---|"]
        lines += ["| %s | %s | %s |" % (k, v["gems"], v["others"]) for k, v in g["traits"].items()]
    return "\n".join(lines) + "\n"


def main():
    import cg
    import collect
    cfg = config.load(ROOT / "config" / "lifecycle.yaml")
    eps = episodes(load_snapshots(), cfg)
    client = cg.Client()
    client.check_budget()
    now = int(time.time())
    before = now - now % HOUR
    candles = {}
    for e in eps:
        body = client.get("/onchain/networks/solana/pools/%s/ohlcv/hour" % e["pool"],
                          {"aggregate": 1, "before_timestamp": before, "limit": 1000, "currency": "usd"})
        if body is not None:
            candles[e["pool"]] = ((body.get("data") or {}).get("attributes") or {}).get("ohlcv_list") or []
    doc = analyse(eps, candles, cfg, before)
    doc.update(generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
               attribution="Data provided by CoinGecko / GeckoTerminal")
    (ROOT / "docs" / "lifecycle.json").write_text(json.dumps(doc, indent=1) + "\n")
    (ROOT / "reports" / "lifecycle.md").write_text(report(doc))
    print("lifecycle: %d episodes, %d with candles, %d live calls" % (len(eps), len(candles), client.live_calls))


if __name__ == "__main__":
    main()

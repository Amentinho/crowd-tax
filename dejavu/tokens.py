#!/usr/bin/env python3
"""Hourly: token KPIs and the trending predictor (rules: config/predictor.yaml).

Reads the latest coin watch and snapshots (no API calls). Writes docs/tokens.json
for the monitor page and agents, and appends to predictions/predictions.jsonl.
"""
import bisect
import glob
import gzip
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LOG = ROOT / "predictions" / "predictions.jsonl"
HOUR = 3600


def ts(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def trending_history():
    """[(time, set of coin ids)] from every snapshot, oldest first."""
    out = []
    for f in sorted(glob.glob(str(ROOT / "data" / "20*" / "*.json"))):
        s = json.loads(Path(f).read_text())
        if s.get("trending_search_coins"):
            out.append((ts(s["run"]["started_at"]), {c["coin_id"] for c in s["trending_search_coins"]}))
    return sorted(out, key=lambda x: x[0])


def watches():
    out = []
    for f in sorted(glob.glob(str(ROOT / "data" / "coins" / "*" / "*.json.gz"))):
        with gzip.open(f, "rt") as fh:
            out.append(json.load(fh))
    return out


def kpis(c, cfg):
    vol, cap = c.get("total_volume") or 0, c.get("market_cap") or 0
    change = c.get("price_change_percentage_24h")
    turnover = vol / cap if cap else None
    warnings = []
    if vol < cfg["warn_low_volume_usd"]:
        warnings.append("LOW_VOLUME")
    if change is not None and change > cfg["warn_up_24h_pct"]:
        warnings.append("ALREADY_UP_A_LOT")
    if change is not None and change < cfg["warn_down_24h_pct"]:
        warnings.append("FALLING_HARD")
    if turnover is not None and turnover > cfg["warn_turnover"]:
        warnings.append("EXTREME_TURNOVER")
    if not cap:
        warnings.append("NO_MARKET_CAP")
    return {"turnover": turnover, "warnings": warnings}


def percentile(sorted_values, v):
    return bisect.bisect_right(sorted_values, v) / len(sorted_values)


def scores(coins, listed, cfg):
    """{coin id: score} for eligible coins (enough volume, not on the list now)."""
    ok = [c for c in coins if (c.get("total_volume") or 0) >= cfg["min_volume_usd"] and c.get("market_cap")
          and c.get("price_change_percentage_24h") is not None and c["id"] not in listed]
    if not ok:
        return {}
    turn = sorted(c["total_volume"] / c["market_cap"] for c in ok)
    moved = sorted(abs(c["price_change_percentage_24h"]) for c in ok)
    return {c["id"]: (percentile(turn, c["total_volume"] / c["market_cap"])
                      + percentile(moved, abs(c["price_change_percentage_24h"]))) / 2 for c in ok}


def score_log(records, history, prices, now, cfg):
    """Forward results of past predictions whose horizon has passed."""
    h = cfg["horizon_hours"] * HOUR
    picks = hits = eligible = base_hits = 0
    moves = []
    for r in records:
        t = ts(r["at"])
        if t + h > now:
            continue
        later = set().union(*([ids for when, ids in history if t < when <= t + h] or [set()]))
        picks += len(r["picks"])
        hits += sum(p["id"] in later for p in r["picks"])
        eligible += r["eligible"]
        base_hits += sum(i in later for i in r["eligible_ids"])
        after = next((px for when, px in prices if when >= t + h), None)
        if after:
            moves += [after[p["id"]] / p["price"] - 1 for p in r["picks"] if p["price"] and p["id"] in after]
    moves.sort()
    n = len(moves)
    return {"matured_hours": sum(ts(r["at"]) + h <= now for r in records), "picks": picks, "hits": hits,
            "hit_rate": hits / picks if picks else None,
            "base_rate": base_hits / eligible if eligible else None,
            "median_move": (moves[(n - 1) // 2] + moves[n // 2]) / 2 if n else None}


def main():
    cfg = config.load(ROOT / "config" / "predictor.yaml")
    all_watches, history = watches(), trending_history()
    latest = all_watches[-1]
    at, coins = latest["at"], latest["coins"]
    listed = history[-1][1]
    s = scores(coins, listed, cfg)
    by_id = {c["id"]: c for c in coins}
    picks = sorted(s, key=lambda i: (-s[i], i))[:cfg["picks_per_hour"]]
    LOG.parent.mkdir(exist_ok=True)
    records = [json.loads(l) for l in LOG.read_text().splitlines() if l] if LOG.exists() else []
    if not records or records[-1]["at"][:13] != at[:13]:
        records.append({"at": at, "eligible": len(s), "eligible_ids": sorted(s),
                        "picks": [{"id": i, "symbol": by_id[i]["symbol"], "score": round(s[i], 3),
                                   "price": by_id[i]["current_price"]} for i in picks]})
        with open(LOG, "a") as f:
            f.write(json.dumps(records[-1], separators=(",", ":")) + "\n")
    prices = [(ts(w["at"]), {c["id"]: c["current_price"] for c in w["coins"] if c["current_price"]}) for w in all_watches]
    times = {}
    for _, ids in history:
        for i in ids:
            times[i] = times.get(i, 0) + 1
    shown = sorted(coins, key=lambda c: -(c.get("total_volume") or 0))[:300]
    shown += [by_id[i] for i in picks if by_id[i] not in shown]
    tokens = [dict(kpis(c, cfg), id=c["id"], ticker=(c.get("symbol") or "").upper(), name=c.get("name"),
                   price_usd=c.get("current_price"), change_24h_pct=c.get("price_change_percentage_24h"),
                   volume_24h_usd=c.get("total_volume"), market_cap_usd=c.get("market_cap"),
                   market_cap_rank=c.get("market_cap_rank"), trending_now=c["id"] in listed,
                   hours_trending=times.get(c["id"], 0), predictor_score=round(s[c["id"]], 3) if c["id"] in s else None,
                   predictor_pick=c["id"] in picks) for c in shown]
    doc = {"as_of": at, "tokens": tokens, "predictor": score_log(records, history, prices,
                                                                datetime.now(timezone.utc).timestamp(), cfg),
           "note": "Measurements and warnings, not advice. No value here means buy. The predictor score is an "
                   "untested guess at which coins may appear on CoinGecko's trending list, not at their price.",
           "attribution": "Data provided by CoinGecko"}
    (ROOT / "docs" / "tokens.json").write_text(json.dumps(doc, separators=(",", ":")) + "\n")
    print("tokens: %d shown, %d eligible, %d picks" % (len(tokens), len(s), len(picks)))


if __name__ == "__main__":
    main()

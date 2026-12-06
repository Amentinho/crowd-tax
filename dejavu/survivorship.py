#!/usr/bin/env python3
"""Déjà Vu step 1: does CoinGecko still return Solana pools that died?

If dead pools were dropped, look-alikes built from old pools would look
healthier than reality. Three checks, all from live megafilter / OHLCV data:

1. Per creation week (last 12 weeks): sample short creation-time windows at
   random (fixed seed), page through every pool in them, and estimate the
   weekly count of returned pools.
2. Share of near-zero-liquidity pools (reserve < $100, or null) per week. In
   a complete record this share should rise with age as pools die; a drop
   for older weeks would mean dead pools are missing.
3. For pools created 30-90 days ago, whether hourly OHLCV for their first 72h
   can still be fetched, split by low versus normal liquidity.

Writes reports/dejavu_survivorship.json (raw numbers). No outcome data is
looked at; this only measures what the API returns.
"""

import json
import random
import statistics
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cg  # noqa: E402

SEED = 20261206
WEEKS = 12
SLICES_PER_WEEK = 4
WIDTH_HOURS = [0.25, 0.0625, 0.015625]  # narrowed if a window has too many pools
PAGE_CAP = 30  # 600 pools per window
LOW_LIQ_USD = 100
OHLCV_SAMPLE = 40  # pools per group for the history check
OUT = cg.ROOT / "reports" / "dejavu_survivorship.json"


def parse(t):
    return datetime.fromisoformat(t.replace("Z", "+00:00"))


def window_pools(client, lo_h, hi_h):
    """All pools created between lo_h and hi_h hours ago. Returns (pools, capped)."""
    pools, page = [], 1
    while page <= PAGE_CAP:
        body = client.get("/onchain/pools/megafilter", {
            "networks": "solana", "sort": "pool_created_at_desc", "page": page,
            "pool_created_hour_min": lo_h, "pool_created_hour_max": hi_h})
        if body is None:
            return pools, None  # call failed: unknown
        data = body.get("data") or []
        if not data:
            return pools, False
        pools += data
        page += 1
    return pools, True


def slice_for_week(client, week, rng, now):
    """One sampled window in week `week` (1 = most recent), narrowed until
    it is not capped. Returns a record, or None if it never resolves."""
    start = (week - 1) * 168 + rng.random() * (168 - WIDTH_HOURS[0])
    for width in WIDTH_HOURS:
        lo = round(start, 4)
        hi = round(start + width, 4)
        pools, capped = window_pools(client, lo, hi)
        if capped is None:
            return {"week": week, "lo_h": lo, "hi_h": hi, "error": True}
        if not capped:
            return {"week": week, "lo_h": lo, "hi_h": hi, "width_h": width, "pools": pools}
    return {"week": week, "lo_h": lo, "hi_h": hi, "width_h": WIDTH_HOURS[-1], "capped": True,
            "pools": pools}


def liq(p):
    v = (p.get("attributes") or {}).get("reserve_in_usd")
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def main():
    client = cg.Client()
    client.check_budget()
    rng = random.Random(SEED)
    now = datetime.now(timezone.utc)
    weeks, samples_for_ohlcv = {}, []
    for week in range(1, WEEKS + 1):
        for _ in range(SLICES_PER_WEEK):
            rec = slice_for_week(client, week, rng, now)
            if rec.get("error"):
                weeks.setdefault(week, {"slices": []})["slices"].append(rec)
                continue
            pools = rec.pop("pools")
            rec["n_pools"] = len(pools)
            lows = [p for p in pools if (liq(p) is None or liq(p) < LOW_LIQ_USD)]
            rec["n_low_liquidity"] = len(lows)
            rec["n_null_liquidity"] = sum(liq(p) is None for p in pools)
            weeks.setdefault(week, {"slices": []})["slices"].append(rec)
            if week >= 5:  # 30-90 days old (week 5 starts at day 28)
                for p in pools:
                    a = p["attributes"]
                    samples_for_ohlcv.append({
                        "pool": a["address"], "created": a["pool_created_at"],
                        "age_days": (now - parse(a["pool_created_at"])).days if a.get("pool_created_at") else None,
                        "reserve_in_usd": liq(p), "low": liq(p) is None or liq(p) < LOW_LIQ_USD})
        print("week %d done, live calls so far %d" % (week, client.live_calls), flush=True)

    summary = []
    for week, w in sorted(weeks.items()):
        ok = [s for s in w["slices"] if not s.get("error")]
        rates = [s["n_pools"] / s["width_h"] for s in ok if not s.get("capped")]
        lowshare = [s["n_low_liquidity"] / s["n_pools"] for s in ok if s["n_pools"]]
        total = sum(s["n_pools"] for s in ok)
        summary.append({
            "week": week, "age_days": "%d-%d" % ((week - 1) * 7, week * 7),
            "slices_ok": len(ok), "slices_capped": sum(bool(s.get("capped")) for s in ok),
            "pools_seen": total,
            "mean_pools_per_hour": statistics.mean(rates) if rates else None,
            "estimated_pools_per_week": statistics.mean(rates) * 168 if rates else None,
            "low_liquidity_pools_seen": sum(s["n_low_liquidity"] for s in ok),
            "low_liquidity_share": (sum(s["n_low_liquidity"] for s in ok) / total) if total else None,
            "null_liquidity_share": (sum(s["n_null_liquidity"] for s in ok) / total) if total else None,
            "slice_low_liquidity_shares": lowshare})

    # OHLCV availability for 30-90 day old pools, low versus normal liquidity
    ohlcv = {}
    for group in ("low", "normal"):
        pool = [s for s in samples_for_ohlcv if s["low"] == (group == "low")
                and s["age_days"] is not None and 30 <= s["age_days"] <= 90]
        rng.shuffle(pool)
        checked = []
        for s in pool[:OHLCV_SAMPLE]:
            created = parse(s["created"])
            end = int((created + timedelta(hours=72)).timestamp())
            body = client.get("/onchain/networks/solana/pools/%s/ohlcv/hour" % s["pool"],
                              {"aggregate": 1, "limit": 72, "before_timestamp": end, "currency": "usd"})
            rows = (((body or {}).get("data") or {}).get("attributes") or {}).get("ohlcv_list") or []
            first_ts = min((r[0] for r in rows), default=None)
            checked.append({"pool": s["pool"], "age_days": s["age_days"],
                            "reserve_in_usd": s["reserve_in_usd"], "call_ok": body is not None,
                            "candles_in_first_72h": len(rows),
                            "first_candle_within_2h_of_creation":
                                first_ts is not None and first_ts - created.timestamp() <= 7200})
        ohlcv[group] = {"candidates_available": len(pool), "checked": len(checked),
                        "with_any_candle": sum(c["candles_in_first_72h"] > 0 for c in checked),
                        "call_failures": sum(not c["call_ok"] for c in checked),
                        "median_candles": statistics.median([c["candles_in_first_72h"] for c in checked]) if checked else None,
                        "pools": checked}

    report = {"generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "seed": SEED,
              "method": {"weeks": WEEKS, "slices_per_week": SLICES_PER_WEEK,
                         "window_widths_hours": WIDTH_HOURS, "page_cap": PAGE_CAP,
                         "low_liquidity_usd": LOW_LIQ_USD,
                         "endpoint": "GET /onchain/pools/megafilter?networks=solana&sort=pool_created_at_desc&pool_created_hour_min/max"},
              "weeks": summary, "slices": weeks, "ohlcv_history_check": ohlcv,
              "api": {"live_calls": client.live_calls, "cache_hits": client.cached_hits,
                      "errors": client.errors}}
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps({"weeks": summary, "ohlcv": {k: {x: v[x] for x in v if x != "pools"}
                                                  for k, v in ohlcv.items()},
                      "api": report["api"]}, indent=1))


if __name__ == "__main__":
    main()

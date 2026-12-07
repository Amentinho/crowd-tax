"""Step 2b: for every cohort pool old enough, fetch hourly candles and write
features + outcomes to data/dejavu/pools.jsonl.gz (+ pools_manifest.json).

Resumable and idempotent: a pool already holding every outcome that has
matured is not fetched again. Missing data stays None.
Run:  python dejavu/collect.py     (needs COINGECKO_PRO_API_KEY)
"""
import gzip
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cg  # noqa: E402
import config  # noqa: E402
import features  # noqa: E402

ROOT = cg.ROOT
DATA = ROOT / "data" / "dejavu"
HOUR = 3600


def parse(t):
    return int(datetime.fromisoformat(t.replace("Z", "+00:00")).timestamp())


def read_jsonl(path):
    if not path.exists():
        return []
    with gzip.open(path, "rt") as f:
        return [json.loads(line) for line in f if line.strip()]


def fetch_candles(client, pool, created_ts, now_ts, max_day):
    before = min(created_ts - created_ts % HOUR + max_day * 24 * HOUR + HOUR, now_ts)
    before -= before % HOUR  # hour-aligned, so repeat calls share the cache
    body = client.get("/onchain/networks/solana/pools/%s/ohlcv/hour" % pool,
                      {"aggregate": 1, "before_timestamp": before, "limit": 1000,
                       "currency": "usd"})
    if body is None:
        return None
    return (((body.get("data") or {}).get("attributes") or {}).get("ohlcv_list")) or []


def main(cohort_file="cohort.jsonl.gz", out_file="pools.jsonl.gz", manifest_file="pools_manifest.json"):
    cfg = config.load()
    days = [int(d) for d in cfg["outcome_days"]]
    short_h = [int(h) for h in cfg["short_target_hours"]]
    now = int(time.time())
    cohort = read_jsonl(DATA / cohort_file)
    old = {r["pool_address"]: r for r in read_jsonl(DATA / out_file)}
    client = cg.Client()
    client.check_budget()
    out, todo, failed = {}, 0, 0
    for p in cohort:
        addr = p["pool_address"]
        created = parse(p["created_at"])
        mature = [d for d in days if now >= created - created % HOUR + d * 24 * HOUR + 2 * HOUR]
        mature_s = [h for h in short_h if now >= created - created % HOUR + h * HOUR + 2 * HOUR]
        if not mature and not mature_s:
            continue
        prev = old.get(addr)
        have = {o["day"] for o in (prev or {}).get("outcomes", []) if o.get("matured")}
        have_s = {o["hours"] for o in (prev or {}).get("short_outcomes", []) if o.get("matured")}
        if prev and set(mature) <= have and set(mature_s) <= have_s:
            out[addr] = prev
            continue
        todo += 1
        max_day = max(mature + [math.ceil(h / 24) for h in mature_s])
        candles = fetch_candles(client, addr, created, now, max_day)
        if candles is None:
            failed += 1
            if prev:
                out[addr] = prev
            continue
        rec = {k: p[k] for k in ("pool_address", "pool_name", "created_at", "dex", "base_token",
                                 "quote_token", "stratum_hour", "sampling_probability")}
        rec["at_enumeration"] = p.get("at_enumeration")
        rec["n_candles_total"] = len(candles)
        rec["features_24h"] = features.window_features(candles, created, 24, now)
        rec["features_72h"] = features.window_features(candles, created, 72, now)
        rec["outcomes"] = [features.outcome(candles, created, d, cfg, now) for d in days]
        rec["short_outcomes"] = [features.short_outcome(candles, created, h, cfg, now) for h in short_h]
        out[addr] = rec
        if todo % 200 == 0:
            print("fetched %d pools, %d live calls" % (todo, client.live_calls), flush=True)
    DATA.mkdir(parents=True, exist_ok=True)
    with gzip.open(DATA / out_file, "wt") as f:
        for rec in out.values():
            f.write(json.dumps(rec, separators=(",", ":")) + "\n")
    manifest = {
        "build_date": datetime.fromtimestamp(now, timezone.utc).isoformat(timespec="seconds"),
        "cohort_pools": len(cohort), "pools_written": len(out), "fetch_failed": failed,
        "pools_with_7d_outcome": sum(1 for r in out.values() for o in r["outcomes"]
                                     if o["day"] == 7 and o["matured"]),
        "pools_with_48h_outcome": sum(1 for r in out.values() for o in r.get("short_outcomes", [])
                                      if o["hours"] == 48 and o["matured"]),
        "pools_with_72h_outcome": sum(1 for r in out.values() for o in r.get("short_outcomes", [])
                                      if o["hours"] == 72 and o["matured"]),
        "pools_with_30d_outcome": sum(1 for r in out.values() for o in r["outcomes"]
                                      if o["day"] == 30 and o["matured"]),
        "live_calls": client.live_calls, "cached_hits": client.cached_hits, "errors": client.errors,
        "endpoints": ["/onchain/pools/megafilter (cohort)",
                      "/onchain/networks/solana/pools/{pool}/ohlcv/hour"],
        "sample_seed": cfg["sample_seed"], "config": "config/dejavu.yaml",
        "attribution": "Data provided by CoinGecko / GeckoTerminal",
    }
    (DATA / manifest_file).write_text(json.dumps(manifest, indent=1))
    print(json.dumps(manifest))


if __name__ == "__main__":
    main()

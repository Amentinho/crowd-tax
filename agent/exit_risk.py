#!/usr/bin/env python3
"""Exit risk for young pools: of the 30 look-alike pools from the 6 December
cohort, how many traded nothing in hours 24-48?

The question only makes sense while a pool is 24-48h old, so the pools scored
are the trending ones of that age plus the highest-volume Solana pools created
in that window. Writes docs/exit_risk.json for the scoreboard. Whether the score "holds" on fresh pools is decided
by the declared out-of-time test (docs/dejavu.json), not here.
"""
import glob
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "dejavu"))
import cg  # noqa: E402
import collect  # noqa: E402
import config  # noqa: E402
import features  # noqa: E402
import match  # noqa: E402

ROOT = cg.ROOT
TOP = 20


def recent_pools(client):
    """Highest-volume Solana pools created 24-48h ago."""
    body = client.get("/onchain/pools/megafilter", {
        "networks": "solana", "sort": "h24_volume_usd_desc", "page": 1,
        "pool_created_hour_min": 24, "pool_created_hour_max": match.EXIT_RISK_MAX_AGE_HOURS},
        cache=False)
    return [dict(p["attributes"], pool_address=p["attributes"]["address"], pool_name=p["attributes"]["name"])
            for p in ((body or {}).get("data") or [])[:TOP]]


def main():
    cfg = config.load()
    latest = sorted(glob.glob(str(ROOT / "data" / "20*" / "*.json")))[-1]
    snap = json.loads(Path(latest).read_text())
    train = match.load_history("features_24h", "48h")
    client = cg.Client()
    client.check_budget()
    now = int(time.time())
    trending = (snap.get("trending_pools") or [])[:TOP]
    seen, rows, past, young = set(), [], 0, 0
    for p in trending + recent_pools(client):
        if p["pool_address"] in seen or not p.get("pool_created_at"):
            continue
        seen.add(p["pool_address"])
        created = collect.parse(p["pool_created_at"])
        age = (now - created) / 3600
        if age < cfg["min_age_hours"]:
            young += 1
            continue
        if age >= match.EXIT_RISK_MAX_AGE_HOURS:
            past += 1
            continue
        row = {"rank": p.get("rank"), "pool_name": p.get("pool_name"),
               "pool_address": p["pool_address"], "age_hours": round(age, 1)}
        candles = collect.fetch_candles(client, p["pool_address"], created, now, 1)
        vec = None if candles is None else match.vector(
            features.window_features(candles, created, 24, now))
        if vec is None:
            row["status"] = "no first-day trades to compare"
        else:
            res = match.exit_risk(vec, train, int(cfg["neighbours"]), p["pool_address"])
            if res is None:
                row["status"] = "dataset too small"
            else:
                row.update(status="ok", **res)
        rows.append(row)
    rows.sort(key=lambda r: (r.get("share", 2), r["pool_name"] or ""))
    out = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "snapshot": str(Path(latest).relative_to(ROOT)), "training_pools": len(train), "rows": rows,
           "trending_past_day_2": past, "trending_under_24h": young,
           "attribution": "Data provided by CoinGecko / GeckoTerminal"}
    (ROOT / "docs" / "exit_risk.json").write_text(json.dumps(out, indent=1) + "\n")
    print("exit risk: %d pools, %d scored" % (len(rows), sum(r["status"] == "ok" for r in rows)))


if __name__ == "__main__":
    main()

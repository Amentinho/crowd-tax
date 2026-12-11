#!/usr/bin/env python3
"""Every 5 minutes: price, market cap and volume of the busier Solana coins.

Research data for the gem question; nothing on the site depends on it. Kept
apart from the hourly recorder, and written to its own git branch (fast-data).
4 CoinGecko calls a run. It stops by itself at STOP_AT monthly calls, below the
level where the public checker pauses, so it can never starve it.

  python dejavu/fast_watch.py <output directory>
"""
import gzip
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import coin_watch  # noqa: E402

STOP_AT = 250_000
MIN_VOLUME_USD = 50_000
COLUMNS = ("id", "symbol", "current_price", "market_cap", "total_volume", "price_change_percentage_24h")


def monthly_calls():
    import requests
    r = requests.get("https://pro-api.coingecko.com/api/v3/key", timeout=15,
                     headers={"x-cg-pro-api-key": os.environ.get("COINGECKO_API_KEY", "").strip()})
    return r.json()["current_total_monthly_calls"]


def keep(rows):
    return [[c.get(k) for k in COLUMNS] for c in rows
            if c.get("current_price") and (c.get("total_volume") or 0) >= MIN_VOLUME_USD]


def main(out_dir):
    used = monthly_calls()  # if it cannot be read, this raises and nothing is spent
    if used >= STOP_AT:
        print("fast watch paused: %d calls this month, limit %d" % (used, STOP_AT))
        return
    import cg
    client = cg.Client()
    rows = keep(coin_watch.markets(client))
    if not rows:
        raise SystemExit("fast watch: no data")
    now = datetime.now(timezone.utc)
    out = Path(out_dir) / now.strftime("%Y-%m-%d") / (now.strftime("%H%M") + ".json.gz")
    out.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(out, "wt") as f:
        json.dump({"at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "columns": COLUMNS, "coins": rows,
                   "attribution": "Data provided by CoinGecko"}, f, separators=(",", ":"))
    print("fast watch: %d coins, %d calls, %d used this month" % (len(rows), client.live_calls, used))


if __name__ == "__main__":
    main(sys.argv[1])

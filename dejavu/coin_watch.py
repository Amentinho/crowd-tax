#!/usr/bin/env python3
"""Hourly: the most active Solana-ecosystem coins, and which coins are trending.

Writes data/coins/<day>/<hour>.json.gz (top 1,000 Solana-ecosystem coins by
volume, 4 calls) and docs/coins_now.json (Solana coins on the trending list in
the latest snapshot, no calls). Separate from the pool recorder.
"""
import gzip
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lifecycle  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PAGES = 4
FIELDS = ("id", "symbol", "name", "current_price", "market_cap", "market_cap_rank", "total_volume",
          "price_change_percentage_24h")


def markets(client, cache=False):
    rows = []
    for page in range(1, PAGES + 1):
        body = client.get("/coins/markets", {"vs_currency": "usd", "category": "solana-ecosystem",
                                             "order": "volume_desc", "per_page": 250, "page": page}, cache=cache)
        if body is None:
            break
        rows += [{k: c.get(k) for k in FIELDS} for c in body]
    return rows


def trending_now():
    import glob
    latest = json.loads(Path(sorted(glob.glob(str(ROOT / "data" / "20*" / "*.json")))[-1]).read_text())
    return {"as_of": latest["run"]["started_at"],
            "solana": [{"address": c["solana_address"], "name": c["name"], "symbol": c["symbol"],
                        "position": c["trending_score"] + 1}
                       for c in latest.get("trending_coins_on_solana") or [] if c.get("solana_address")]}


def main():
    (ROOT / "docs" / "coins_now.json").write_text(json.dumps(trending_now(), indent=1) + "\n")
    import cg
    client = cg.Client()
    client.check_budget()
    rows = markets(client)
    now = datetime.now(timezone.utc)
    if rows:
        out = ROOT / "data" / "coins" / now.strftime("%Y-%m-%d") / (now.strftime("%H") + ".json.gz")
        out.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(out, "wt") as f:
            json.dump({"at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "coins": rows,
                       "attribution": "Data provided by CoinGecko"}, f, separators=(",", ":"))
    print("coin watch: %d coins, %d calls" % (len(rows), client.live_calls))


if __name__ == "__main__":
    main()

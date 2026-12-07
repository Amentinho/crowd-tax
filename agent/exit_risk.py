#!/usr/bin/env python3
"""Exit risk for the pools trending right now: of the 30 look-alike pools from
the 6 December cohort, how many traded nothing in hours 24-48?

Writes docs/exit_risk.json for the scoreboard. Pools under 24h old have no
look-alikes yet and say so. Whether the score "holds" on fresh pools is decided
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


def main():
    cfg = config.load()
    latest = sorted(glob.glob(str(ROOT / "data" / "20*" / "*.json")))[-1]
    snap = json.loads(Path(latest).read_text())
    train = match.load_history("features_24h", "48h")
    client = cg.Client()
    now = int(time.time())
    rows = []
    for p in (snap.get("trending_pools") or [])[:TOP]:
        row = {"rank": p.get("rank"), "pool_name": p.get("pool_name"), "pool_address": p["pool_address"]}
        created = collect.parse(p["pool_created_at"]) if p.get("pool_created_at") else None
        if created is None or (now - created) < cfg["min_age_hours"] * 3600:
            row["status"] = "under 24h old"
        else:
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
    out = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "snapshot": str(Path(latest).relative_to(ROOT)), "training_pools": len(train), "rows": rows,
           "attribution": "Data provided by CoinGecko / GeckoTerminal"}
    (ROOT / "docs" / "exit_risk.json").write_text(json.dumps(out, indent=1) + "\n")
    print("exit risk: %d pools, %d scored" % (len(rows), sum(r["status"] == "ok" for r in rows)))


if __name__ == "__main__":
    main()

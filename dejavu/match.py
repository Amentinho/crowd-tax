"""Step 3: find past pools whose first days looked most similar.

dejavu(pool_address) fetches the pool's own hourly candles, computes the same
features as the historical dataset and returns the share of its nearest
neighbours that were still alive, the median/spread of their price changes,
the neighbour list with links and the sample size. It says "not enough
evidence" instead of guessing.
"""
import gzip
import json
import math
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
import features  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
POOLS = ROOT / "data" / "dejavu" / "pools.jsonl.gz"
FEATURES = ["price_return", "max_drawdown", "log_volume", "volume_trend"]
HOUR = 3600
LINK = "https://www.geckoterminal.com/solana/pools/%s"
MIN_DATASET_POOLS = 300  # below this the dataset is too thin (and, early on, covers only the oldest creation hours)


def vector(f):
    """Feature vector from a window_features dict; None if any part is missing."""
    v = [f.get("price_return"), f.get("max_drawdown"), features.log_volume(f.get("volume_usd")),
         f.get("volume_trend")]
    return None if any(x is None for x in v) else v


def load_history(window="features_72h", day=7, path=POOLS):
    rows = []
    with gzip.open(path, "rt") as fh:
        for line in fh:
            r = json.loads(line)
            vec = vector(r[window])
            out = {o["day"]: o for o in r["outcomes"]}.get(day)
            if vec is None or not out or not out["matured"] or out["alive"] is None \
                    or not r[window]["complete"]:
                continue
            rows.append({"rec": r, "vec": vec, "out": out})
    return rows


def standardiser(rows):
    cols = list(zip(*[r["vec"] for r in rows]))
    mu = [statistics.fmean(c) for c in cols]
    sd = [statistics.pstdev(c) or 1.0 for c in cols]
    return mu, sd


def neighbours(vec, rows, k, mu, sd):
    z = lambda v: [(a - m) / s for a, m, s in zip(v, mu, sd)]
    zq = z(vec)
    d = [(math.dist(zq, z(r["vec"])), r) for r in rows]
    d.sort(key=lambda x: x[0])
    return d[:k]


def summarise(near, day, key):
    alive = [r["out"]["alive"] for _, r in near]
    ch = [r["out"].get(key) for _, r in near if r["out"].get(key) is not None]
    q = statistics.quantiles(ch, n=4) if len(ch) >= 4 else None
    return {"n": len(alive), "share_alive": sum(alive) / len(alive),
            "n_with_price_change": len(ch),
            "median_change": statistics.median(ch) if ch else None,
            "p25_change": q[0] if q else None, "p75_change": q[2] if q else None}


def dejavu(pool_address, client=None, cfg=None, rows=None, now=None, created_ts=None, candles=None):
    """Evidence for one pool. candles/created_ts can be passed in (tests)."""
    cfg = cfg or config.load()
    now = now or int(time.time())
    k, min_good = int(cfg["neighbours"]), int(cfg["min_good_neighbours"])
    if candles is None:
        import cg, collect  # lazy: only live use needs the client
        client = client or cg.Client()
        meta = client.get("/onchain/networks/solana/pools/%s" % pool_address, cache=False)
        attrs = ((meta or {}).get("data") or {}).get("attributes") or {}
        if not attrs.get("pool_created_at"):
            return {"pool": pool_address, "verdict": "not enough evidence",
                    "reason": "pool not found or creation time unknown"}
        created_ts = collect.parse(attrs["pool_created_at"])
        candles = collect.fetch_candles(client, pool_address, created_ts, now, 3) or []
    age_h = (now - created_ts) / HOUR
    if age_h < cfg["min_age_hours"]:
        return {"pool": pool_address, "verdict": "not enough evidence",
                "reason": "pool is %.1fh old; needs at least %dh" % (age_h, cfg["min_age_hours"])}
    window = "features_72h" if age_h >= 72 else "features_24h"
    f = features.window_features(candles, created_ts, 72 if age_h >= 72 else 24, now)
    vec = vector(f)
    if vec is None:
        return {"pool": pool_address, "verdict": "not enough evidence",
                "reason": "no trades in the first %dh, features unavailable" % f["hours"]}
    rows = rows if rows is not None else load_history(window)
    good = [r for r in rows if r["rec"]["pool_address"] != pool_address]
    if len(good) < max(min_good, MIN_DATASET_POOLS):
        return {"pool": pool_address, "verdict": "not enough evidence",
                "reason": "dataset still too small: %d comparable historical pools, need %d" % (len(good), max(min_good, MIN_DATASET_POOLS))}
    mu, sd = standardiser(good)
    near = neighbours(vec, good, k, mu, sd)
    if len(near) < min_good:
        return {"pool": pool_address, "verdict": "not enough evidence",
                "reason": "only %d good neighbours" % len(near)}
    anchor = "change_from_72h" if window == "features_72h" else "change_from_24h"
    return {
        "pool": pool_address, "verdict": "ok", "window": window, "features": f,
        "alive_threshold": {"min_volume_usd_24h": cfg["alive_min_volume_usd"],
                            "min_share_of_early_daily_volume": cfg["alive_min_share_of_early_daily_volume"]},
        "day_7": summarise(near, 7, anchor),
        "neighbours": [{"pool": r["rec"]["pool_address"], "name": r["rec"]["pool_name"],
                        "distance": round(d, 3), "alive_7d": r["out"]["alive"],
                        "change_7d": r["out"].get(anchor), "link": LINK % r["rec"]["pool_address"]}
                       for d, r in near],
        "source": "dataset: %d historical pools; live: candles for this pool" % len(good),
        "attribution": "Data provided by CoinGecko / GeckoTerminal",
    }


if __name__ == "__main__":
    print(json.dumps(dejavu(sys.argv[1]), indent=1))

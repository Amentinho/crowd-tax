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
EXIT_RISK_MAX_AGE_HOURS = 48  # exit risk is about hours 24-48; after that it predicts the past
MIN_DATASET_POOLS = 300  # below this the dataset is too thin (and, early on, covers only the oldest creation hours)


def vector(f):
    """Feature vector from a window_features dict; None if any part is missing."""
    v = [f.get("price_return"), f.get("max_drawdown"), features.log_volume(f.get("volume_usd")),
         f.get("volume_trend")]
    return None if any(x is None for x in v) else v


def get_outcome(rec, target):
    """Outcome dict of a record. target: 7 / 30 (days) or "48h" / "72h"."""
    if isinstance(target, str):
        return {o["hours"]: o for o in rec.get("short_outcomes", [])}.get(int(target[:-1]))
    return {o["day"]: o for o in rec["outcomes"]}.get(target)


def load_history(window="features_72h", day=7, path=POOLS):
    rows = []
    with gzip.open(path, "rt") as fh:
        for line in fh:
            r = json.loads(line)
            vec = vector(r[window])
            out = get_outcome(r, day)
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


def summarise(near, key):
    alive = [r["out"]["alive"] for _, r in near]
    ch = [r["out"].get(key) for _, r in near if r["out"].get(key) is not None]
    q = statistics.quantiles(ch, n=4) if len(ch) >= 4 else None
    return {"n": len(alive), "share_alive": sum(alive) / len(alive),
            "n_with_price_change": len(ch),
            "median_change": statistics.median(ch) if ch else None,
            "p25_change": q[0] if q else None, "p75_change": q[2] if q else None}


TARGETS = [("48h", "features_24h", 24), ("72h", "features_24h", 24), (7, "features_72h", 72)]


def _answer(target, window, hours, f, pool_address, rows_by, cfg, k, min_good):
    """Neighbour summary for one target, or a 'not enough evidence' dict."""
    vec = vector(f)
    if vec is None:
        return {"verdict": "not enough evidence",
                "reason": "no trades in the first %dh, features unavailable" % f["hours"]}
    rows = rows_by(window, target)
    good = [r for r in rows if r["rec"]["pool_address"] != pool_address]
    need = max(min_good, MIN_DATASET_POOLS)
    if len(good) < need:
        return {"verdict": "not enough evidence",
                "reason": "dataset still too small: %d comparable historical pools, need %d" % (len(good), need)}
    n_alive = sum(1 for r in good if r["out"]["alive"])
    if n_alive < 10:
        return {"verdict": "not enough evidence",
                "reason": "target too rare in the dataset: only %d of %d pools were alive, so look-alikes cannot be told apart" % (n_alive, len(good))}
    mu, sd = standardiser(good)
    near = neighbours(vec, good, k, mu, sd)
    if len(near) < min_good:
        return {"verdict": "not enough evidence", "reason": "only %d good neighbours" % len(near)}
    anchor = "change_from_24h" if (window == "features_24h" or isinstance(target, str)) else "change_from_72h"
    s = summarise(near, anchor)
    s.update(verdict="ok", dataset_pools=len(good), dataset_alive_rate=n_alive / len(good),
             neighbours=[{"pool": r["rec"]["pool_address"], "name": r["rec"]["pool_name"],
                          "distance": round(d, 3), "alive": r["out"]["alive"],
                          "price_change": r["out"].get(anchor), "link": LINK % r["rec"]["pool_address"]}
                         for d, r in near])
    return s


def exit_risk(vec, train, k, pool_address=None):
    """Of the k nearest training pools, how many traded nothing in hours 24-48,
    next to the same share over all training pools. None if the data is too thin."""
    good = [r for r in train
            if r["rec"]["pool_address"] != pool_address and r["out"].get("volume_usd_window") is not None]
    if len(good) < MIN_DATASET_POOLS:
        return None
    mu, sd = standardiser(good)
    near = neighbours(vec, good, k, mu, sd)
    dead = sum(1 for _, r in near if r["out"]["volume_usd_window"] == 0)
    return {"dead": dead, "n": len(near), "share": dead / len(near),
            "base_rate": sum(1 for r in good if r["out"]["volume_usd_window"] == 0) / len(good)}


def dejavu(pool_address, client=None, cfg=None, rows=None, now=None, created_ts=None, candles=None):
    """Evidence for one pool, per target (alive in hours 24-48, 48-72, and at
    day 7). candles/created_ts/rows can be passed in (tests)."""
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
    cache = {}

    def rows_by(window, target):
        key = (window, target)
        if key not in cache:
            cache[key] = rows if rows is not None else load_history(window, target)
        return cache[key]

    targets = {}
    for target, window, hours in TARGETS:
        if hours > age_h:  # needs the full feature window (7d target: 72h of history)
            continue
        if age_h >= (int(target[:-1]) if isinstance(target, str) else target * 24):
            continue  # the period this target is about is already over
        f = features.window_features(candles, created_ts, hours, now)
        label = target if isinstance(target, str) else "%dd" % target
        try:
            targets[label] = _answer(target, window, hours, f, pool_address, rows_by, cfg, k, min_good)
        except FileNotFoundError:
            targets[label] = {"verdict": "not enough evidence", "reason": "historical dataset not built yet"}
    exploratory = None
    try:
        f24 = features.window_features(candles, created_ts, 24, now)
        vec24 = vector(f24)
        good = [r for r in rows_by("features_24h", "48h")
                if r["rec"]["pool_address"] != pool_address and r["out"].get("volume_usd_window") is not None]
        if vec24 is not None and len(good) >= max(min_good, MIN_DATASET_POOLS):
            mu, sd = standardiser(good)
            vols = sorted(r["out"]["volume_usd_window"] for _, r in neighbours(vec24, good, k, mu, sd))
            exploratory = {"n": len(vols), "median_volume_usd": statistics.median(vols),
                           "share_with_zero_volume": sum(1 for v in vols if v == 0) / len(vols),
                           "p75_volume_usd": vols[int(0.75 * (len(vols) - 1))],
                           "note": "exploratory: forecast of USD volume in hours 24-48 from look-alikes"}
    except FileNotFoundError:
        pass
    risk = None
    try:
        v24 = vector(features.window_features(candles, created_ts, 24, now))
        if v24 is not None and age_h < EXIT_RISK_MAX_AGE_HOURS:
            risk = exit_risk(v24, rows_by("features_24h", "48h"), k, pool_address)
    except FileNotFoundError:
        pass
    past = age_h >= EXIT_RISK_MAX_AGE_HOURS
    ok = any(t["verdict"] == "ok" for t in targets.values()) or (exploratory is not None and not past)
    reason = "; ".join("%s: %s" % (l, t["reason"]) for l, t in targets.items() if t["verdict"] != "ok")
    if past:
        reason = "pool is already past day 2, so look-alikes of its first day say nothing new" + ("; " + reason if reason else "")
    return {"pool": pool_address, "verdict": "ok" if ok else "not enough evidence",
            "reason": None if ok else reason,
            "age_hours": round(age_h, 1), "targets": targets, "exploratory_day2_volume": exploratory, "exit_risk": risk,
            "alive_rule": {"min_volume_usd_24h": cfg["alive_min_volume_usd"],
                           "min_share_of_early_daily_volume": cfg["alive_min_share_of_early_daily_volume"]},
            "source": "dataset: historical cohort pools; live: candles for this pool",
            "attribution": "Data provided by CoinGecko / GeckoTerminal"}


if __name__ == "__main__":
    print(json.dumps(dejavu(sys.argv[1]), indent=1))

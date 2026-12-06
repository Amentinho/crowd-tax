#!/usr/bin/env python3
"""Déjà Vu step 2a: sample the forward cohort.

The megafilter listing is complete for pools up to 7 days old and then drops
the ones that went quiet (reports/dejavu_survivorship.md, dejavu_probe_decay).
So pools are enumerated and sampled NOW, while every pool of the last 7 days
is still listed, and their outcomes are collected later by address.

Sampling rule (config/dejavu.yaml): for each of the 168 creation hours before
the start time T0, one 15-minute window of that hour is drawn at random, every
pool created in it is listed, and 25 of them are drawn at random. Each
record keeps the number listed in its window so results can be reweighted to
the population. Seeds are fixed. Resumable: finished hours are skipped.
"""

import gzip
import json
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cg  # noqa: E402
import config  # noqa: E402

OUT_DIR = cg.ROOT / "data" / "dejavu"
COHORT = OUT_DIR / "cohort.jsonl.gz"
STATE = OUT_DIR / "cohort_state.json"
PAGE_CAP = 80  # a 15-minute window holds about 20-30 pages


def parse(t):
    return datetime.fromisoformat(t.replace("Z", "+00:00"))


def strip(pool_id):
    return pool_id.split("_", 1)[1] if pool_id and "_" in pool_id else pool_id


def record(p, hour, window, listed, prob):
    a = p.get("attributes") or {}
    rel = p.get("relationships") or {}
    return {
        "pool_address": a.get("address"), "pool_name": a.get("name"),
        "created_at": a.get("pool_created_at"),
        "dex": (((rel.get("dex") or {}).get("data")) or {}).get("id"),
        "base_token": strip((((rel.get("base_token") or {}).get("data")) or {}).get("id")),
        "quote_token": strip((((rel.get("quote_token") or {}).get("data")) or {}).get("id")),
        "at_enumeration": {
            "reserve_in_usd": a.get("reserve_in_usd"), "fdv_usd": a.get("fdv_usd"),
            "market_cap_usd": a.get("market_cap_usd"),
            "base_token_price_usd": a.get("base_token_price_usd"),
            "volume_usd_h24": (a.get("volume_usd") or {}).get("h24")},
        "stratum_hour": hour, "window": window, "listed_in_window": listed,
        "sampling_probability": prob}


def list_window(client, c0, c1):
    """Every pool created in [c0, c1) (datetimes). Returns (pools, complete)."""
    now = datetime.now(timezone.utc)
    lo = round((now - c1).total_seconds() / 3600, 5)
    hi = round((now - c0).total_seconds() / 3600, 5)
    pools = []
    for page in range(1, PAGE_CAP + 1):
        body = client.get("/onchain/pools/megafilter", {
            "networks": "solana", "sort": "pool_created_at_desc", "page": page,
            "pool_created_hour_min": lo, "pool_created_hour_max": hi,
            "include": "dex,base_token,quote_token"})
        if body is None:
            return pools, False
        data = body.get("data") or []
        if not data:
            return pools, True
        pools += data
    return pools, False


def main():
    cfg = config.load()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    if "t0" not in state:
        state = {"t0": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                 "done_hours": {}, "incomplete_hours": {}}
    t0 = parse(state["t0"])
    client = cg.Client()
    client.check_budget()
    hours = int(cfg["cohort_window_hours"])
    per_hour = int(cfg["sample_per_creation_hour"])
    minutes = int(cfg["sample_window_minutes"])
    slots = 60 // minutes
    for h in range(hours):
        if str(h) in state["done_hours"]:
            continue
        rng = random.Random("%d-%d" % (cfg["sample_seed"], h))
        q = rng.randrange(slots)
        c1 = t0 - timedelta(hours=h, minutes=q * minutes)
        c0 = c1 - timedelta(minutes=minutes)
        pools, complete = list_window(client, c0, c1)
        if not complete:
            state["incomplete_hours"][str(h)] = len(pools)
            print("hour %d incomplete (%d pools), not sampled" % (h, len(pools)), flush=True)
            STATE.write_text(json.dumps(state, indent=1))
            continue
        by_addr = {p["attributes"]["address"]: p for p in pools}
        addrs = sorted(by_addr)
        picked = rng.sample(addrs, min(per_hour, len(addrs)))
        window = [c0.strftime("%Y-%m-%dT%H:%M:%SZ"), c1.strftime("%Y-%m-%dT%H:%M:%SZ")]
        lines = [json.dumps(record(by_addr[a], h, window, len(addrs),
                                   min(1.0, per_hour / len(addrs))), sort_keys=True)
                 for a in picked]
        with gzip.open(COHORT, "at") as f:
            f.write("\n".join(lines) + ("\n" if lines else ""))
        state["done_hours"][str(h)] = {"listed": len(addrs), "sampled": len(picked)}
        STATE.write_text(json.dumps(state, indent=1))
        if h % 12 == 0:
            print("hour %d: listed %d, sampled %d, live calls %d" % (
                h, len(addrs), len(picked), client.live_calls), flush=True)
    done = state["done_hours"]
    manifest = {
        "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "t0": state["t0"], "seed": cfg["sample_seed"],
        "rule": "for each creation hour in the %d hours before t0, one random %d-minute window; "
                "all pools in it listed; %d sampled uniformly" % (hours, minutes, per_hour),
        "hours_done": len(done), "hours_incomplete": len(state["incomplete_hours"]),
        "pools_sampled": sum(v["sampled"] for v in done.values()),
        "pools_listed_in_windows": sum(v["listed"] for v in done.values()),
        "endpoint": "GET /onchain/pools/megafilter?networks=solana&sort=pool_created_at_desc&pool_created_hour_min/max",
        "api": {"live_calls_this_run": client.live_calls, "errors": client.errors}}
    (OUT_DIR / "cohort_manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print(json.dumps(manifest, indent=1))


if __name__ == "__main__":
    main()

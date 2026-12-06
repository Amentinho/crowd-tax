#!/usr/bin/env python3
"""Déjà Vu probe: how fast do pools stop being returned, and how deep can the
megafilter page? Per age in days (0-15): pools returned per hour from 4 random
15-minute windows. Also a deep-paging test. No outcomes are looked at."""

import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cg  # noqa: E402

SEED = 20261207
OUT = cg.ROOT / "reports" / "dejavu_probe_decay.json"
PAGE_CAP = 40


def count_window(client, lo, hi):
    n, page = 0, 1
    while page <= PAGE_CAP:
        body = client.get("/onchain/pools/megafilter", {
            "networks": "solana", "sort": "pool_created_at_desc", "page": page,
            "pool_created_hour_min": lo, "pool_created_hour_max": hi})
        data = (body or {}).get("data") or []
        if not data:
            return n, False, body is None
        n += len(data)
        page += 1
    return n, True, False


def main():
    client = cg.Client()
    client.check_budget()
    rng = random.Random(SEED)
    days = []
    for d in range(0, 16):
        counts, capped = [], 0
        for _ in range(4):
            lo = round(d * 24 + rng.random() * 23.5, 4)
            n, cap, failed = count_window(client, lo, round(lo + 0.25, 4))
            counts.append(n)
            capped += cap
        days.append({"age_day": d, "counts_per_15min": counts, "pools_per_hour": sum(counts),
                     "capped_windows": capped})
        print(d, counts, flush=True)
    # deep paging: does page 100 / 300 / 600 of a one-day-old window still answer?
    deep = {}
    for page in (10, 11, 30, 41, 100, 300, 600):
        body = client.get("/onchain/pools/megafilter", {
            "networks": "solana", "sort": "pool_created_at_desc", "page": page,
            "pool_created_hour_min": 24, "pool_created_hour_max": 25})
        deep[page] = None if body is None else len(body.get("data") or [])
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps({"seed": SEED, "days": days, "deep_page_results_1h_window": deep,
                               "api": {"live_calls": client.live_calls, "errors": client.errors}},
                              indent=1) + "\n")
    print("deep", deep, client.live_calls, client.errors)


if __name__ == "__main__":
    main()

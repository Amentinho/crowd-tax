#!/usr/bin/env python3
"""Daily fresh-pool sample for the out-of-time test (config/dejavu.yaml).

Samples pools created AFTER the 6 December cohort, with the same rule: for each
creation hour since T0, one random 15-minute window, 25 pools. They are never
used as neighbours; they only test whether the 6 December look-alikes still
predict. Then collects their outcomes. Resumable.
"""
import gzip
import json
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cg  # noqa: E402
import cohort  # noqa: E402
import collect  # noqa: E402
import config  # noqa: E402

DIR = cg.ROOT / "data" / "dejavu"
COHORT = DIR / "fresh_cohort.jsonl.gz"
STATE = DIR / "fresh_state.json"
MAX_HOURS_PER_RUN = 48


def sample():
    cfg = config.load()
    t0 = cohort.parse(json.loads((DIR / "cohort_state.json").read_text())["t0"])
    state = json.loads(STATE.read_text()) if STATE.exists() else {"done_hours": {}}
    client = cg.Client()
    client.check_budget()
    minutes = int(cfg["sample_window_minutes"])
    per_hour = int(cfg["fresh_sample_per_creation_hour"])
    now = datetime.now(timezone.utc)
    full_hours = int((now - t0).total_seconds() // 3600)
    # newest first, and never older than the 7 days the listing is complete for
    todo = [k for k in range(full_hours - 1, -1, -1)
            if str(k) not in state["done_hours"] and (now - (t0 + timedelta(hours=k))).total_seconds() < 167 * 3600]
    for k in todo[:MAX_HOURS_PER_RUN]:
        rng = random.Random("%d-fresh-%d" % (cfg["sample_seed"], k))
        q = rng.randrange(60 // minutes)
        c0 = t0 + timedelta(hours=k, minutes=q * minutes)
        c1 = c0 + timedelta(minutes=minutes)
        pools, complete = cohort.list_window(client, c0, c1)
        if not complete:
            print("fresh hour %d incomplete, will retry" % k)
            continue
        by_addr = {p["attributes"]["address"]: p for p in pools}
        addrs = sorted(by_addr)
        picked = rng.sample(addrs, min(per_hour, len(addrs)))
        window = [c0.strftime("%Y-%m-%dT%H:%M:%SZ"), c1.strftime("%Y-%m-%dT%H:%M:%SZ")]
        lines = [json.dumps(cohort.record(by_addr[a], k, window, len(addrs),
                                          min(1.0, per_hour / max(len(addrs), 1))), sort_keys=True)
                 for a in picked]
        if lines:
            with gzip.open(COHORT, "at") as f:
                f.write("\n".join(lines) + "\n")
        state["done_hours"][str(k)] = {"listed": len(addrs), "sampled": len(picked)}
        STATE.write_text(json.dumps(state, indent=1))
    print("fresh pools sampled so far: %d over %d creation hours (live calls %d)" % (
        sum(v["sampled"] for v in state["done_hours"].values()), len(state["done_hours"]), client.live_calls))


if __name__ == "__main__":
    sample()
    if COHORT.exists():
        collect.main("fresh_cohort.jsonl.gz", "fresh_pools.jsonl.gz", "fresh_manifest.json")

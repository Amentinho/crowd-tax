"""Evidence layer shared by the sentinel, the MCP server and the scoreboard.

Everything here is computed from the graded dataset in grades/. Nothing is
estimated or filled in: a statistic is returned together with the number of
observations behind it and the snapshots it came from, and with too few
observations the answer is "insufficient evidence", not a number.
"""

import json
import random
import statistics
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HORIZON_SECONDS = {"1h": 3600, "6h": 6 * 3600, "24h": 24 * 3600}
MATURITY_MARGIN = 300
CONTROL_RULE = 2  # only pairs whose control pool had traded in the last hour
MIN_OBSERVATIONS = 15
RANK_BUCKETS = {"1-20": (1, 20), "21-60": (21, 60)}


def parse_ts(text):
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def load_grades(root=ROOT):
    out = []
    for path in sorted((Path(root) / "grades").glob("*/*.json")):
        if path.name != "summary.json":
            out.append(json.loads(path.read_text()))
    return out


def rank_bucket(rank):
    for name, (lo, hi) in RANK_BUCKETS.items():
        if rank is not None and lo <= rank <= hi:
            return name
    return None


def pairs(grades, horizon, as_of=None, control_rule=CONTROL_RULE):
    """Matched trending/control observations with both returns known.

    With `as_of` (epoch seconds) only pairs whose horizon had already passed
    at that moment are returned, so a decision never sees its own future."""
    out = []
    for g in grades:
        if g.get("control_rule", 1) < control_rule:
            continue
        t0 = parse_ts(g["recorded_at"]).timestamp()
        if as_of is not None and t0 + HORIZON_SECONDS[horizon] + MATURITY_MARGIN > as_of:
            continue
        controls = {r["matched_to_trending_pool"]: r for r in g["pools"]
                    if r["cohort"] == "control"}
        for row in g["pools"]:
            if row["cohort"] != "trending":
                continue
            ctl = controls.get(row["pool_address"])
            a = (row["horizons"].get(horizon) or {}).get("return")
            b = ctl and (ctl["horizons"].get(horizon) or {}).get("return")
            if a is None or b is None:
                continue
            out.append({"snapshot": g["snapshot"], "recorded_at": g["recorded_at"],
                        "pool": row["pool_address"], "name": row.get("pool_name"),
                        "rank": row["trending_rank"],
                        "first_appearance": bool(row["first_appearance"]),
                        "trending_return": a, "control_return": b, "diff": a - b})
    return out


def bootstrap_median_ci(values, seed=7, resamples=2000):
    """95% bootstrap interval for the median (fixed seed, reproducible)."""
    if len(values) < 2:
        return None
    rng = random.Random(seed)
    meds = sorted(statistics.median(rng.choices(values, k=len(values)))
                  for _ in range(resamples))
    return [meds[int(0.025 * resamples)], meds[int(0.975 * resamples) - 1]]


def describe(rows):
    diffs = [r["diff"] for r in rows]
    if not diffs:
        return {"n": 0}
    return {
        "n": len(diffs),
        "median_trending_return": statistics.median(r["trending_return"] for r in rows),
        "median_control_return": statistics.median(r["control_return"] for r in rows),
        "median_difference": statistics.median(diffs),
        "difference_ci95": bootstrap_median_ci(diffs),
        "share_trending_below_control": sum(d < 0 for d in diffs) / len(diffs),
    }


def base_rate(grades, horizon="24h", bucket=None, first_only=True, as_of=None):
    """Crowd-tax estimate for a group of pools, or an insufficient-evidence
    answer. This is the only statistic the agent bases a decision on."""
    rows = pairs(grades, horizon, as_of)
    if first_only:
        rows = [r for r in rows if r["first_appearance"]]
    if bucket:
        rows = [r for r in rows if rank_bucket(r["rank"]) == bucket]
    result = describe(rows)
    result.update(horizon=horizon, rank_bucket=bucket, first_appearances_only=first_only,
                  sufficient=result["n"] >= MIN_OBSERVATIONS,
                  min_observations=MIN_OBSERVATIONS,
                  snapshots=sorted({r["snapshot"] for r in rows})[:3] if rows else [])
    return result

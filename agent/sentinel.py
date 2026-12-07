#!/usr/bin/env python3
"""crowd-tax sentinel: an autonomous, auditable decision loop.

For every pool that newly appears on the Solana trending list, the sentinel
decides whether buying it is expected to pay a crowd tax:

  AVOID        past matched pairs in the same rank bucket show the trending
               pool underperforming its control by more than THRESHOLD
               (median 24h difference, 95% interval entirely below zero)
  MOMENTUM_OK  the opposite: outperforming, interval entirely above zero
  NEUTRAL      enough evidence, but no clear difference
  ABSTAIN      fewer than MIN_OBSERVATIONS matured pairs: no claim is made

Each decision uses only pairs that had matured when the snapshot was taken
(`as_of`), is written once to decisions/YYYY-MM-DD.jsonl, and is later scored
against what actually happened. Decisions made on snapshots that already
existed when the sentinel was first run are marked "backfilled": they follow
the same as-of rule but were not made live.
"""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "grader"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import evidence  # noqa: E402
import grade  # noqa: E402

ROOT = evidence.ROOT
THRESHOLD = 0.02  # 2 percentage points of 24h return
HORIZON = "24h"


def decide(base):
    if not base["sufficient"]:
        return "ABSTAIN", "only %d matured pairs, need %d" % (base["n"], base["min_observations"])
    lo, hi = base["difference_ci95"]
    med = base["median_difference"]
    if med <= -THRESHOLD and hi < 0:
        return "AVOID", "median 24h difference %+.1f pts, interval [%+.1f, %+.1f]" % (
            med * 100, lo * 100, hi * 100)
    if med >= THRESHOLD and lo > 0:
        return "MOMENTUM_OK", "median 24h difference %+.1f pts, interval [%+.1f, %+.1f]" % (
            med * 100, lo * 100, hi * 100)
    return "NEUTRAL", "median 24h difference %+.1f pts, interval [%+.1f, %+.1f]" % (
        med * 100, lo * 100, hi * 100)


def decisions_path(day):
    return ROOT / "decisions" / ("%s.jsonl" % day)


def existing_snapshots():
    seen = set()
    for p in (ROOT / "decisions").glob("2*.jsonl"):
        for line in p.read_text().splitlines():
            seen.add(json.loads(line)["snapshot"])
    return seen


def run(live_after=None):
    grades = evidence.load_grades()
    snapshots = [(p, s) for p, s in grade.load_snapshots() if s.get("schema_version", 0) >= 2]
    first = grade.first_appearances(grade.load_snapshots())
    done = existing_snapshots()
    now = datetime.now(timezone.utc).timestamp()
    wrote = 0
    for path, snap in snapshots:
        rel = str(path.relative_to(ROOT))
        if rel in done:
            continue
        taken = evidence.parse_ts(snap["run"]["started_at"]).timestamp()
        # A snapshot is "live" if it is processed within 2h of being taken.
        backfilled = (now - taken) > 2 * 3600
        lines = []
        for pool in snap.get("trending_pools") or []:
            if (path, pool["pool_address"]) not in first:
                continue
            bucket = evidence.rank_bucket(pool["rank"])
            base = evidence.base_rate(grades, HORIZON, bucket, True, as_of=taken)
            action, reason = decide(base)
            lines.append(json.dumps({
                "snapshot": rel, "decided_for": snap["run"]["started_at"],
                "pool_address": pool["pool_address"], "pool_name": pool.get("pool_name"),
                "rank": pool["rank"], "rank_bucket": bucket,
                "entry_price_usd": pool.get("base_token_price_usd"),
                "action": action, "reason": reason, "backfilled": backfilled,
                "evidence": {k: base.get(k) for k in (
                    "n", "median_difference", "difference_ci95",
                    "share_trending_below_control", "min_observations", "snapshots")},
            }, sort_keys=True))
        # A line-less marker keeps the snapshot from being processed twice.
        if not lines:
            lines.append(json.dumps({"snapshot": rel, "none": True,
                                     "decided_for": snap["run"]["started_at"]}))
        day = decisions_path(rel.split("/")[1])
        day.parent.mkdir(exist_ok=True)
        with open(day, "a") as f:
            f.write("\n".join(lines) + "\n")
        wrote += len(lines)
    return wrote


def score(decisions, grades):
    """Score decided pools against what happened. AVOID is right if the
    trending pool did worse than its control over 24h; MOMENTUM_OK if better."""
    outcome = {}
    for g in grades:
        controls = {r["matched_to_trending_pool"]: r for r in g["pools"]
                    if r["cohort"] == "control"}
        for r in g["pools"]:
            if r["cohort"] == "trending":
                c = controls.get(r["pool_address"])
                a = (r["horizons"].get(HORIZON) or {}).get("return")
                b = c and (c["horizons"].get(HORIZON) or {}).get("return")
                if a is not None and b is not None:
                    outcome[(g["snapshot"], r["pool_address"])] = a - b
    table = {}
    for d in decisions:
        if d.get("none"):
            continue
        for scope in ("live", "backfilled"):
            if (scope == "backfilled") != d["backfilled"]:
                continue
            row = table.setdefault(scope, {"decisions": 0, "abstained": 0, "scored": 0,
                                           "correct": 0, "awaiting_outcome": 0})
            row["decisions"] += 1
            if d["action"] == "ABSTAIN":
                row["abstained"] += 1
                continue
            if d["action"] == "NEUTRAL":
                continue
            diff = outcome.get((d["snapshot"], d["pool_address"]))
            if diff is None:
                row["awaiting_outcome"] += 1
                continue
            row["scored"] += 1
            row["correct"] += int((diff < 0) == (d["action"] == "AVOID"))
    for row in table.values():
        row["accuracy"] = row["correct"] / row["scored"] if row["scored"] else None
    return table


def load_decisions():
    out = []
    for p in sorted((ROOT / "decisions").glob("2*.jsonl")):
        out += [json.loads(l) for l in p.read_text().splitlines() if l]
    return out


if __name__ == "__main__":
    print("decision lines written: %d" % run())
    print(json.dumps(score(load_decisions(), evidence.load_grades()), indent=1))

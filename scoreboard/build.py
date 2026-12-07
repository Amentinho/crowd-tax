#!/usr/bin/env python3
"""Build docs/data.json for the scoreboard page from grades/, data/ and
decisions/. Pure function of the repository contents (no API calls)."""

import glob
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "agent"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "grader"))
import evidence  # noqa: E402
import paper  # noqa: E402
import paper_ledger  # noqa: E402
import sentinel  # noqa: E402

ROOT = evidence.ROOT
BINS = [-100, -50, -25, -10, -5, -2, 0, 2, 5, 10, 25, 50, 100]  # percentage points


def histogram(diffs):
    counts = [0] * (len(BINS) + 1)
    for d in diffs:
        pts = d * 100
        i = sum(pts >= b for b in BINS)
        counts[i] += 1
    labels = ["< %d" % BINS[0]] + ["%d to %d" % (BINS[i], BINS[i + 1]) for i in range(len(BINS) - 1)] \
        + ["≥ %d" % BINS[-1]]
    return [{"bin": l, "n": c} for l, c in zip(labels, counts)]


def collection_stats():
    runs, failed, calls = 0, 0, 0
    first = last = None
    hours = set()
    for f in sorted(glob.glob(str(ROOT / "data" / "20*" / "*.json"))):
        d = json.loads(Path(f).read_text())
        started = d["run"]["started_at"]
        runs += 1
        calls += len(d["run"].get("calls", []))
        failed += bool(d["run"].get("failed_endpoints"))
        first = first or started
        last = started
        hours.add(started[:13])
    span = None
    if first:
        trunc = lambda t: evidence.parse_ts(t[:13] + ":00:00Z")
        span = int((trunc(last) - trunc(first)).total_seconds() // 3600) + 1
    return {"snapshots": runs, "runs_with_a_failed_endpoint": failed, "api_calls_recorded": calls,
            "first": first, "last": last, "hours_covered": len(hours), "hours_in_span": span}


def paper_section(grades):
    """Paper agent ledger and Solana anchors, or None if there are no decisions yet."""
    try:
        policy = paper.load_policy()
        decisions = paper.load_paper_decisions()
    except Exception:
        return None
    if not decisions:
        return None
    out = paper_ledger.ledger(decisions, grades, policy, exit_hours=1)  # headline: hourly feedback
    recent = sorted(decisions, key=lambda d: d["decided_for"], reverse=True)[:15]
    out["recent"] = [{k: d.get(k) for k in ("decided_for", "pool_name", "pool_address", "rank", "action",
                                              "reason", "live")} for d in recent]
    anchors_file = ROOT / "anchors" / "anchors.jsonl"
    anchors = [json.loads(l) for l in anchors_file.read_text().splitlines() if l] if anchors_file.exists() else []
    out["anchors"] = {"count": len(anchors), "cluster": "devnet",
                      "signer": anchors[-1]["signer"] if anchors else None,
                      "policy_sha256": paper.policy_hash(),
                      "latest": [{k: a[k] for k in ("kind", "decided_for", "n", "sha256", "signature", "anchored_at")}
                                 for a in anchors[-8:]][::-1]}
    return out


def main():
    grades = evidence.load_grades()
    horizons = {}
    for h in evidence.HORIZON_SECONDS:
        rows = evidence.pairs(grades, h)
        first = [r for r in rows if r["first_appearance"]]
        horizons[h] = {
            "all": evidence.describe(rows),
            "first_appearances": evidence.describe(first),
            "by_rank": {b: evidence.describe([r for r in first if evidence.rank_bucket(r["rank"]) == b])
                        for b in evidence.RANK_BUCKETS},
            "histogram_all": histogram([r["diff"] for r in rows]),
        }
    old = [g for g in grades if g.get("control_rule", 1) < evidence.CONTROL_RULE]
    legacy = {}
    for h in evidence.HORIZON_SECONDS:
        rows = evidence.pairs(old, h, control_rule=1)
        legacy[h] = {"all": evidence.describe(rows),
                     "first_appearances": evidence.describe([r for r in rows if r["first_appearance"]])}
    decisions = sentinel.load_decisions()
    real = [d for d in decisions if not d.get("none")]
    real.sort(key=lambda d: d["decided_for"], reverse=True)
    actions = {}
    for d in real:
        actions[d["action"]] = actions.get(d["action"], 0) + 1
    out = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "control_rule": evidence.CONTROL_RULE,
        "collection": collection_stats(),
        "horizons": horizons,
        # earlier snapshots: control pools only had to trade once in 24h, so
        # many were quiet; shown for transparency, not as the headline
        "legacy_control_rule_1": legacy,
        "paper": paper_section(grades),
        "sentinel": {"scorecard": sentinel.score(decisions, grades), "actions": actions,
                     "recent": real[:25], "threshold_pts": sentinel.THRESHOLD * 100,
                     "min_observations": evidence.MIN_OBSERVATIONS},
        "attribution": {"coingecko": "https://www.coingecko.com",
                        "geckoterminal": "https://www.geckoterminal.com"},
    }
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "data.json").write_text(json.dumps(out, indent=1) + "\n")
    print("scoreboard data: %d pairs at 24h" % horizons["24h"]["all"].get("n", 0))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Forward test of the guard (rules: config/guard_test.yaml, declared first).

Hourly, no API calls. Until read_at_utc it only counts the pools collected, so
nothing is peeked at; then it writes the answer to docs/guard_test.json once and
never recomputes it.

  python dejavu/guard_test.py                 the declared test
  python dejavu/guard_test.py --exploratory   the earlier checks, which do not count
"""
import json
import random
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "dejavu"))
sys.path.insert(0, str(ROOT / "agent"))
import config  # noqa: E402

OUT = ROOT / "docs" / "guard_test.json"
GROUPS = {"enter": "allowed", "refused": "refused"}


def load_config():
    cfg = config.load(ROOT / "config" / "guard_test.yaml")
    return {k: v.strip('"') if isinstance(v, str) else v for k, v in cfg.items()}


def sample(events, outcomes, cfg, start, end):
    """{"allowed": [returns], "refused": [returns]} and how many still wait."""
    got, waiting = {"allowed": [], "refused": []}, 0
    for e in events:
        if e["event"] not in GROUPS or not start <= e["at"] < end:
            continue
        h = (outcomes.get((e["snapshot"], e["pool_address"])) or {}).get(cfg["horizon"]) or {}
        if h.get("return") is not None:
            got[GROUPS[e["event"]]].append(h["return"])
        elif h.get("status") == "no_trades_after_entry":
            got[GROUPS[e["event"]]].append(cfg["no_trade_return"])
        else:
            waiting += 1
    return got, waiting


def compare(got, cfg):
    a, r = got["allowed"], got["refused"]
    out = {"allowed": {"n": len(a)}, "refused": {"n": len(r)}}
    if min(len(a), len(r)) < cfg["min_per_group"]:
        out["answer"] = "not enough"
        return out
    rng = random.Random(cfg["seed"])
    diffs = sorted(statistics.median(rng.choices(a, k=len(a))) - statistics.median(rng.choices(r, k=len(r)))
                   for _ in range(cfg["resamples"]))
    low, high = diffs[int(0.025 * len(diffs))], diffs[int(0.975 * len(diffs))]
    out["allowed"]["median"] = statistics.median(a)
    out["refused"]["median"] = statistics.median(r)
    out["difference"] = out["allowed"]["median"] - out["refused"]["median"]
    out["ci95"] = [low, high]
    out["answer"] = "holds" if low > 0 else "does not hold"
    return out


def report(events, outcomes, cfg, now):
    got, waiting = sample(events, outcomes, cfg, cfg["start_utc"], cfg["end_utc"])
    base = {"declared": "config/guard_test.yaml", "start_utc": cfg["start_utc"],
            "end_utc": cfg["end_utc"], "read_at_utc": cfg["read_at_utc"], "updated_at": now,
            "waiting_for_outcome": waiting}
    if now < cfg["read_at_utc"]:
        return dict(base, status="collecting",
                    allowed={"n": len(got["allowed"])}, refused={"n": len(got["refused"])})
    return dict(base, status="read", **compare(got, cfg))


def main():
    import evidence
    import paper_ledger
    cfg = load_config()
    f = ROOT / "buyer" / "events.jsonl"
    events = [json.loads(l) for l in f.read_text().splitlines() if l] if f.exists() else []
    outcomes = paper_ledger.outcome_index(evidence.load_grades())
    if "--exploratory" in sys.argv:
        got, _ = sample(events, outcomes, cfg, "", cfg["start_utc"])
        print(json.dumps(compare(got, cfg), indent=1))
        return
    if OUT.exists() and json.loads(OUT.read_text()).get("status") == "read":
        print("guard test already read; left as it is")
        return
    result = report(events, outcomes, cfg, datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    OUT.write_text(json.dumps(result, indent=1) + "\n")
    print("guard test: %s, allowed %d, refused %d" % (
        result["status"], result["allowed"]["n"], result["refused"]["n"]))


if __name__ == "__main__":
    main()

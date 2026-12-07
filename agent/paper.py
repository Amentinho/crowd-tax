#!/usr/bin/env python3
"""Paper-trading agent: decides ENTER or SKIP for every newly trending pool.

Policy: config/paper.yaml (committed before the first decision, never tuned).
Paper money only. The agent never holds a wallet, never signs a swap and
never places an order; it writes a decision and, later, the ledger
(agent/paper_ledger.py) scores it against what the pool actually did.

Rules in order, first match wins, using only what was known at the snapshot:
  thin_liquidity, very_new, already_pumped, sentinel_avoid, dejavu_dies_early;
  otherwise ENTER. Each decision logs its reason and the numbers behind it.
"""
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "grader"))
sys.path.insert(0, str(HERE.parent / "dejavu"))
import evidence  # noqa: E402
import grade  # noqa: E402
import sentinel  # noqa: E402

ROOT = evidence.ROOT
POLICY = ROOT / "config" / "paper.yaml"
START = ROOT / "decisions" / "paper-start.json"
LIVE_WITHIN_SECONDS = 2 * 3600


def load_policy():
    import config  # dejavu/config.py (flat YAML reader)
    return config.load(POLICY)


def policy_hash():
    return hashlib.sha256(POLICY.read_bytes()).hexdigest()


def to_float(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def age_hours(created, at_ts):
    if not created:
        return None
    try:
        dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
    except ValueError:
        return None
    return (at_ts - dt.timestamp()) / 3600.0


def decide(pool, taken_ts, sentinel_action, policy, dejavu_check=None):
    """(action, reason_code, detail) for one candidate. Pure given its inputs;
    dejavu_check(pool_address) -> dict or None is only called if earlier rules pass."""
    liq = to_float(pool.get("reserve_in_usd"))
    if liq is None or liq < policy["min_reserve_usd"]:
        return "SKIP", "thin_liquidity", {"reserve_in_usd": liq}
    age = age_hours(pool.get("pool_created_at"), taken_ts)
    if age is None or age < policy["min_age_hours"]:
        return "SKIP", "very_new", {"age_hours": None if age is None else round(age, 1)}
    chg = to_float((pool.get("price_change_percentage") or {}).get("h24"))
    if chg is not None and chg > policy["max_h24_change_pct"]:
        return "SKIP", "already_pumped", {"h24_change_pct": chg}
    if sentinel_action == policy["skip_if_sentinel"]:
        return "SKIP", "sentinel_avoid", {"sentinel": sentinel_action}
    if dejavu_check is not None:
        try:
            ex = dejavu_check(pool["pool_address"])
        except Exception as e:  # logged, never hidden; no filter then
            return "ENTER", "no_dejavu_evidence", {"error": str(e)[:120]}
        if ex is None:
            return "ENTER", "no_dejavu_evidence", {}
        if ex["share_with_zero_volume"] >= policy["dejavu_max_zero_volume_share"]:
            return "SKIP", "dejavu_dies_early", {
                "share_with_zero_volume": ex["share_with_zero_volume"], "n_lookalikes": ex["n"]}
        return "ENTER", "passed_all_rules", {
            "share_with_zero_volume": ex["share_with_zero_volume"], "n_lookalikes": ex["n"]}
    return "ENTER", "passed_rules_no_dejavu_check", {}


def canonical(record):
    return json.dumps(record, sort_keys=True, separators=(",", ":"))


def make_dejavu_check():
    """Live Déjà Vu day-2 volume forecast for one pool, or None if unavailable."""
    import cg
    import match
    client = cg.Client()

    def check(addr):
        res = match.dejavu(addr, client=client)
        return res.get("exploratory_day2_volume")
    return check


def sentinel_actions():
    out = {}
    for d in sentinel.load_decisions():
        if not d.get("none"):
            out[(d["snapshot"], d["pool_address"])] = d["action"]
    return out


def paper_path(day):
    return ROOT / "decisions" / ("paper-%s.jsonl" % day)


def processed_snapshots():
    seen = set()
    for p in (ROOT / "decisions").glob("paper-2*.jsonl"):
        for line in p.read_text().splitlines():
            if line:
                seen.add(json.loads(line)["snapshot"])
    return seen


def run(use_dejavu=True):
    policy = load_policy()
    now = datetime.now(timezone.utc).timestamp()
    (ROOT / "decisions").mkdir(exist_ok=True)
    if not START.exists():
        START.write_text(json.dumps({
            "started_at": datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "policy_version": policy["policy_version"], "policy_sha256": policy_hash()}, indent=1) + "\n")
    start_ts = evidence.parse_ts(json.loads(START.read_text())["started_at"]).timestamp()
    snapshots = [(p, s) for p, s in grade.load_snapshots() if s.get("schema_version", 0) >= 2]
    first = grade.first_appearances(grade.load_snapshots())
    sent = sentinel_actions()
    done = processed_snapshots()
    check = None
    wrote = 0
    for path, snap in snapshots:
        rel = str(path.relative_to(ROOT))
        taken = evidence.parse_ts(snap["run"]["started_at"]).timestamp()
        if rel in done or taken < start_ts:
            continue
        live = (now - taken) <= LIVE_WITHIN_SECONDS
        lines = []
        for pool in snap.get("trending_pools") or []:
            if (path, pool["pool_address"]) not in first:
                continue
            if live and use_dejavu and check is None:
                try:
                    check = make_dejavu_check()
                except Exception:
                    check = False  # unavailable this run
            action, code, detail = decide(
                pool, taken, sent.get((rel, pool["pool_address"])), policy,
                dejavu_check=check if (live and check) else None)
            rec = {"snapshot": rel, "decided_for": snap["run"]["started_at"],
                   "pool_address": pool["pool_address"], "pool_name": pool.get("pool_name"),
                   "rank": pool.get("rank"), "entry_price_usd": pool.get("base_token_price_usd"),
                   "action": action, "reason": code, "detail": detail,
                   "policy_version": policy["policy_version"], "live": live}
            rec["sha256"] = hashlib.sha256(canonical(rec).encode()).hexdigest()
            lines.append(canonical(rec))
        if not lines:
            lines.append(json.dumps({"snapshot": rel, "none": True,
                                     "decided_for": snap["run"]["started_at"]}))
        with open(paper_path(rel.split("/")[1]), "a") as f:
            f.write("\n".join(lines) + "\n")
        wrote += len(lines)
    return wrote


def load_paper_decisions():
    out = []
    for p in sorted((ROOT / "decisions").glob("paper-2*.jsonl")):
        out += [json.loads(l) for l in p.read_text().splitlines() if l]
    return [d for d in out if not d.get("none")]


if __name__ == "__main__":
    print("paper decision lines written: %d" % run())

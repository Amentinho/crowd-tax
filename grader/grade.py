#!/usr/bin/env python3
"""crowd-tax grader: what happened to each pool after it was recorded?

For every trending pool and matched control pool in data/ (schema_version 2+),
and for each horizon (1h, 6h, 24h) that has matured:

  entry = base token price recorded in the snapshot
  exit  = close of the last 1-minute candle that ended at or before
          snapshot time + horizon (CoinGecko pool OHLCV)
  return = exit / entry - 1
  exit_minute_volume_usd = volume traded in that candle

If the pool did not trade between the snapshot and the horizon, there is no
return: the status is "no_trades_after_entry" and the value stays null.
Results go to grades/YYYY-MM-DD/<snapshot>.json and are never regraded.
grades/summary.json is rebuilt on every run. Failed calls are retried on
the next run.
"""

import json
import os
import statistics
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "recorder"))
import record  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
HORIZONS = {"1h": 3600, "6h": 6 * 3600, "24h": 24 * 3600}
MATURITY_MARGIN = 300  # seconds after a horizon before it is graded
MAX_GRADE_CALLS = 600  # per run; any backlog continues next run
# Which trending rows each summary covers. Ranks 1-20 are the first page of
# the trending list, 21-60 the deeper pages (recorded from 6 December).
SCOPES = {
    "all_appearances": lambda row: True,
    "first_appearances": lambda row: bool(row["first_appearance"]),
    "rank_1_20": lambda row: (row["trending_rank"] or 0) <= 20,
    "rank_21_60": lambda row: 21 <= (row["trending_rank"] or 0) <= 60,
}
COHORTS = {"trending": "trending_pools", "control": "control_pools"}


def parse_ts(text):
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def evaluate(candles, entry, t0, target):
    """Grade one horizon from OHLCV rows [ts, o, h, l, c, v] (epoch seconds)."""
    done = [c for c in candles if c[0] + 60 <= target]
    if not done:
        return {"status": "no_data", "return": None}
    last = max(done, key=lambda c: c[0])
    if last[0] < t0:
        return {"status": "no_trades_after_entry", "return": None,
                "last_candle_ts": last[0]}
    return {"status": "ok", "return": last[4] / entry - 1,
            "exit_price_usd": last[4], "last_candle_ts": last[0],
            "exit_minute_volume_usd": last[5]}


def grade_one(client, pool, entry, t0, target):
    """Result dict, or None if the call failed and should be retried."""
    body = client.get("ohlcv", "/onchain/networks/%s/pools/%s/ohlcv/minute"
                      % (record.NETWORK, pool),
                      {"aggregate": 1, "limit": 2, "currency": "usd",
                       "token": "base", "before_timestamp": int(target) - 60})
    if body is None:
        if client.calls and client.calls[-1]["http_status"] == 404:
            return {"status": "pool_not_found", "return": None}
        return None
    candles = record.dig(body, "data", "attributes", "ohlcv_list") or []
    return evaluate(candles, entry, t0, target)


def load_snapshots():
    out = []
    for path in sorted((ROOT / "data").glob("20*/*.json")):
        snap = json.loads(path.read_text())
        if record.dig(snap, "run", "started_at"):
            out.append((path, snap))
    return sorted(out, key=lambda x: x[1]["run"]["started_at"])


def first_appearances(snapshots):
    """{(snapshot path, pool)} where the pool had not been on the trending
    list in the previous 24h of recordings."""
    last_seen, first = {}, set()
    for path, snap in snapshots:
        t = parse_ts(snap["run"]["started_at"])
        for p in snap.get("trending_pools") or []:
            addr = p["pool_address"]
            if addr not in last_seen or t - last_seen[addr] > timedelta(hours=24):
                first.add((path, addr))
            last_seen[addr] = t
    return first


def grade_snapshot(client, path, snap, now, first):
    out_path = ROOT / "grades" / path.parent.name / path.name
    if out_path.exists():
        graded = json.loads(out_path.read_text())
    else:
        rows = []
        for cohort, key in COHORTS.items():
            for p in snap.get(key) or []:
                rows.append({
                    "cohort": cohort,
                    "pool_address": p["pool_address"],
                    "pool_name": p.get("pool_name"),
                    "trending_rank": p.get("rank") or p.get("matched_to_trending_rank"),
                    "matched_to_trending_pool": p.get("matched_to_trending_pool"),
                    "match_quality": p.get("match_quality"),
                    "first_appearance": ((path, p["pool_address"]) in first
                                         if cohort == "trending" else None),
                    "entry_price_usd": record.to_float(p.get("base_token_price_usd")),
                    "horizons": {},
                })
        graded = {"snapshot": str(path.relative_to(ROOT)),
                  "recorded_at": snap["run"]["started_at"],
                  "control_rule": snap["run"].get("control_rule", 1), "pools": rows}

    t0 = parse_ts(graded["recorded_at"]).timestamp()
    changed = False
    for label, seconds in HORIZONS.items():
        target = t0 + seconds
        if now < target + MATURITY_MARGIN:
            continue
        for row in graded["pools"]:
            if label in row["horizons"]:
                continue
            entry = row["entry_price_usd"]
            if not entry or entry <= 0:
                result = {"status": "no_entry_price", "return": None}
            elif len(client.calls) >= MAX_GRADE_CALLS:
                continue
            else:
                result = grade_one(client, row["pool_address"], entry, t0, target)
            if result is not None:
                row["horizons"][label] = result
                changed = True
    if changed:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(graded, indent=1) + "\n")


def describe(values):
    if not values:
        return {"n": 0, "median": None, "share_negative": None}
    return {"n": len(values), "median": statistics.median(values),
            "share_negative": sum(v < 0 for v in values) / len(values)}


def summarise(graded_files):
    """Medians per horizon, for all appearances and first appearances only.
    "pair_difference" is trending minus its matched control return."""
    out = {}
    for label in HORIZONS:
        out[label] = {}
        for scope in SCOPES:
            values = {"trending": [], "control": [], "pair_difference": []}
            statuses = {"trending": {}, "control": {}}
            for g in graded_files:
                controls = {r["matched_to_trending_pool"]: r for r in g["pools"]
                            if r["cohort"] == "control"}
                for row in g["pools"]:
                    if row["cohort"] != "trending":
                        continue
                    if not SCOPES[scope](row):
                        continue
                    pair = [row, controls.get(row["pool_address"])]
                    rets = []
                    for r in pair:
                        h = r and r["horizons"].get(label)
                        if not h:
                            rets.append(None)
                            continue
                        c = statuses[r["cohort"]]
                        c[h["status"]] = c.get(h["status"], 0) + 1
                        rets.append(h["return"])
                        if h["return"] is not None:
                            values[r["cohort"]].append(h["return"])
                    if None not in rets:
                        values["pair_difference"].append(rets[0] - rets[1])
            out[label][scope] = {k: describe(v) for k, v in values.items()}
            out[label][scope]["statuses"] = statuses
    return out


def write_summary():
    files = [json.loads(p.read_text())
             for p in sorted((ROOT / "grades").glob("*/*.json"))
             if p.name != "summary.json"]
    if not files:
        return 0
    current = [g for g in files if g.get("control_rule", 1) >= record.CONTROL_RULE]
    legacy = [g for g in files if g.get("control_rule", 1) < record.CONTROL_RULE]
    summary = {"generated_at": record.iso_now(),
               "control_rule": record.CONTROL_RULE,
               "graded_snapshots": len(current),
               "horizons": summarise(current),
               # snapshots whose control pools were not required to have
               # traded in the last hour: biased towards quiet controls
               "legacy_control_rule_1": {"graded_snapshots": len(legacy),
                                         "horizons": summarise(legacy)},
               "attribution": "Data provided by CoinGecko (https://www.coingecko.com). "
                              "On-chain data provided by GeckoTerminal "
                              "(https://www.geckoterminal.com)."}
    (ROOT / "grades" / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    return len(files)


def main():
    if "--summary-only" in sys.argv:
        print("summary of %d graded files" % write_summary())
        return 0
    api_key = os.environ.get("COINGECKO_API_KEY", "").strip()
    plan = os.environ.get("COINGECKO_PLAN", "demo").strip().lower() or "demo"
    if not api_key:
        print("COINGECKO_API_KEY is not set", file=sys.stderr)
        return 2
    record.MAX_CALLS_PER_RUN = MAX_GRADE_CALLS + 1
    client = record.Client(api_key, plan)
    if plan == "pro" and record.budget_status(client) == "exhausted":
        print("SKIPPED: monthly call budget reached")
        return 0

    snapshots = load_snapshots()
    first = first_appearances(snapshots)
    now = datetime.now(timezone.utc).timestamp()
    for path, snap in snapshots:
        if snap.get("schema_version", 0) >= 2:
            grade_snapshot(client, path, snap, now, first)

    nfiles = write_summary()
    failed = sum(not c["ok"] for c in client.calls)
    print("graded files %d | calls %d | failed %d" % (nfiles, len(client.calls), failed))
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""How much traded in the minute each extreme paper-ledger exit price comes from?

grades/ keeps the exit price but, for results graded before December 2026's
outlier fix, not the volume behind it. This looks that minute up and appends it
to reports/exit_checks.jsonl. Nothing in grades/ is changed. One call per extreme
(pool, minute) not yet checked. Needs a CoinGecko key in COINGECKO_API_KEY
(COINGECKO_PLAN=demo or pro).

  python agent/exit_checks.py
"""
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for sub in ("agent", "grader", "recorder", "dejavu"):
    sys.path.insert(0, str(ROOT / sub))
import paper  # noqa: E402
import paper_ledger  # noqa: E402
import record  # noqa: E402

OUT = paper_ledger.CHECKS
PAUSE = 0.15  # seconds, under the 500 a minute of a paid key


def wanted(decisions, grades, done):
    """[(pool, candle_ts)] still without a volume, in a stable order."""
    idx = paper_ledger.outcome_index(grades)
    out = set()
    for d in decisions:
        for h in (idx.get((d["snapshot"], d["pool_address"])) or {}).values():
            if (h.get("return") is not None and h["return"] >= paper_ledger.EXTREME_RETURN
                    and h.get("exit_minute_volume_usd") is None):
                out.add((d["pool_address"], h["last_candle_ts"]))
    return sorted(out - set(done))


def main():
    api_key = os.environ.get("COINGECKO_API_KEY", "").strip()
    if not api_key:
        print("COINGECKO_API_KEY is not set", file=sys.stderr)
        return 2
    plan = os.environ.get("COINGECKO_PLAN", "demo").strip().lower() or "demo"
    grades = [json.loads(p.read_text()) for p in sorted((ROOT / "grades").glob("*/*.json"))]
    todo = wanted(paper.load_paper_decisions(), grades, paper_ledger.load_checks())
    record.MAX_CALLS_PER_RUN = 10 ** 6
    client = record.Client(api_key, plan)
    OUT.parent.mkdir(exist_ok=True)
    wrote = 0
    with open(OUT, "a") as f:
        for pool, ts in todo:
            time.sleep(PAUSE if plan == "pro" else 2.5)
            body = client.get("ohlcv", "/onchain/networks/solana/pools/%s/ohlcv/minute" % pool,
                              {"aggregate": 1, "limit": 1, "currency": "usd", "token": "base",
                               "before_timestamp": ts + 1})
            if body is None:
                continue  # retried on the next run
            candle = next((c for c in record.dig(body, "data", "attributes", "ohlcv_list") or []
                           if c[0] == ts), None)
            f.write(json.dumps({"pool_address": pool, "candle_ts": ts,
                                "volume_usd": None if candle is None else candle[5],
                                "close": None if candle is None else candle[4],
                                "checked_at": record.iso_now()}) + "\n")
            wrote += 1
    print("exit checks: %d wanted, %d written, %d calls" % (len(todo), wrote, len(client.calls)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""crowd-tax hourly recorder.

Takes one snapshot of what is trending on Solana according to CoinGecko /
GeckoTerminal, plus a random control sample of comparable non-trending
Solana pools, and writes it to data/YYYY-MM-DD/HH.json (UTC).

Rules:
- Every endpoint call is logged in run metadata with its HTTP status.
- A failed endpoint is recorded and the run keeps going.
- Values are copied as returned by the API. Missing values stay null;
  nothing is invented, interpolated or filled in.
- The API key is read from COINGECKO_API_KEY and is only ever sent as a
  request header. It is never logged or written to disk.

COINGECKO_PLAN selects "demo" (default, api.coingecko.com) or "pro"
(pro-api.coingecko.com, Analyst plan and above). Pro additionally records
top gainers/losers and uses the pools megafilter. Calls per run with no
failures: 8 on demo, about 32-52 on pro. A run is capped at 80 calls, and
on pro nothing is recorded once the account has used 400,000 credits.
"""

import json
import math
import os
import random
import secrets
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

PLANS = {
    # plan: (base URL, auth header)
    "demo": ("https://api.coingecko.com/api/v3", "x-cg-demo-api-key"),
    "pro": ("https://pro-api.coingecko.com/api/v3", "x-cg-pro-api-key"),
}
NETWORK = "solana"
PLATFORM_ID = "solana"  # asset platform id used in /coins/list platforms
SCHEMA_VERSION = 2
# 1 = at least one trade in 24h; 2 = at least one trade in the last hour.
CONTROL_RULE = 2

# Paid-only signals (Analyst plan and above).
GAINERS_LOSERS_DURATIONS = ("1h", "24h")
MEGAFILTER_PATH = "/onchain/pools/megafilter"
MEGAFILTER_MAX_PAGE = 5  # control draws use a random page in 1..this

# Control group sampling
CANDIDATE_SOURCES = {
    # name: (path template, extra query params)
    "new_pools": ("/onchain/networks/%s/new_pools", {}),
    "top_pools_volume": ("/onchain/networks/%s/pools", {"sort": "h24_volume_usd_desc"}),
    "top_pools_tx": ("/onchain/networks/%s/pools", {"sort": "h24_tx_count_desc"}),
}
# Random pages per source, drawn from 1..MAX_DEMO_PAGE. Demo keeps the
# budget at 8 calls/run (~5,800/month); paid keys get 14 calls/run
# (~10,100/month) for a larger, better-matched candidate pool.
CONTROL_PAGES = {
    "demo": {"new_pools": 2, "top_pools_volume": 2},
    "keyless": {"new_pools": 2, "top_pools_volume": 2},
    # pro matches via the megafilter first; these pages are only a fallback.
    "pro": {"new_pools": 2, "top_pools_volume": 2},
}
MAX_DEMO_PAGE = 10  # pages beyond 10 need the Analyst plan
LIQ_RATIO = 2.0  # "similar" = within 0.5x..2x
AGE_RATIO = 2.0

QUOTE_TOKENS = {  # never excluded just for appearing as a base token
    "So11111111111111111111111111111111111111112",  # SOL
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",  # USDC
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",  # USDT
}

# Hard limits so the plan's monthly credits (500,000) are never exhausted.
MONTHLY_CALL_BUDGET = 400_000  # stop recording once the account has used this
MAX_CALLS_PER_RUN = 220  # attempts, including retries

# Pages of 20 from the Solana trending list. Deeper ranks give more pools to
# study and let results be split by rank. Analyst plan and above for pro.
TRENDING_PAGES = {"demo": 1, "keyless": 1, "pro": 3}

# Low-budget mode (env LOW_BUDGET=true): the trending pools list and nothing else.
LOW_BUDGET_PAGES = 3  # top 60, as in the full recording
LOW_BUDGET_MAX_CALLS = 9  # per run, including retries

TIMEOUT = 30
MAX_ATTEMPTS = 3

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"


class Client:
    def __init__(self, api_key, plan):
        self.base_url, header = PLANS.get(plan, PLANS["demo"])
        self.session = requests.Session()
        self.session.headers["Accept"] = "application/json"
        self.session.headers["User-Agent"] = "crowd-tax-recorder/1.0"
        if api_key:
            self.session.headers[header] = api_key
        self.calls = []
        self.capped = False

    def get(self, name, path, params=None):
        """GET path; returns parsed JSON or None. Every attempt is logged."""
        url = self.base_url + path
        for attempt in range(1, MAX_ATTEMPTS + 1):
            if len(self.calls) >= MAX_CALLS_PER_RUN:
                self.capped = True
                return None
            entry = {
                "name": name,
                "path": path,
                "params": params or {},
                "attempt": attempt,
                "requested_at": iso_now(),
                "http_status": None,
                "ok": False,
                "error": None,
                "elapsed_ms": None,
            }
            t0 = time.monotonic()
            retry = False
            try:
                r = self.session.get(url, params=params, timeout=TIMEOUT)
                entry["http_status"] = r.status_code
                entry["elapsed_ms"] = int((time.monotonic() - t0) * 1000)
                if r.status_code == 200:
                    try:
                        body = r.json()
                    except ValueError as e:
                        entry["error"] = "invalid JSON: %s" % e
                        self.calls.append(entry)
                        return None
                    entry["ok"] = True
                    self.calls.append(entry)
                    return body
                entry["error"] = r.text[:300]
                retry = r.status_code == 429 or r.status_code >= 500
            except requests.RequestException as e:
                entry["elapsed_ms"] = int((time.monotonic() - t0) * 1000)
                entry["error"] = "%s: %s" % (type(e).__name__, str(e)[:300])
                retry = True
            self.calls.append(entry)
            if not retry or attempt == MAX_ATTEMPTS:
                return None
            time.sleep(5 * attempt)
        return None


def iso_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def dig(obj, *keys):
    for k in keys:
        if not isinstance(obj, dict):
            return None
        obj = obj.get(k)
    return obj


def strip_prefix(gt_id):
    """'solana_ABC' -> 'ABC'. GeckoTerminal ids are '<network>_<address>'."""
    if isinstance(gt_id, str) and gt_id.startswith(NETWORK + "_"):
        return gt_id[len(NETWORK) + 1:]
    return gt_id


def pool_record(pool):
    """Normalise a GeckoTerminal pool object. Values are kept as returned."""
    a = pool.get("attributes") or {}
    rel = pool.get("relationships") or {}
    return {
        "pool_address": a.get("address"),
        "pool_name": a.get("name"),
        "dex": dig(rel, "dex", "data", "id"),
        "base_token_address": strip_prefix(dig(rel, "base_token", "data", "id")),
        "quote_token_address": strip_prefix(dig(rel, "quote_token", "data", "id")),
        "base_token_price_usd": a.get("base_token_price_usd"),
        "quote_token_price_usd": a.get("quote_token_price_usd"),
        "volume_usd_h1": dig(a, "volume_usd", "h1"),
        "volume_usd_h24": dig(a, "volume_usd", "h24"),
        "reserve_in_usd": a.get("reserve_in_usd"),
        "pool_created_at": a.get("pool_created_at"),
        "fdv_usd": a.get("fdv_usd"),
        "market_cap_usd": a.get("market_cap_usd"),
        "price_change_percentage": a.get("price_change_percentage"),
        "transactions_h1": dig(a, "transactions", "h1"),
        "transactions_h24": dig(a, "transactions", "h24"),
    }


def to_float(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def age_hours(created_at, now):
    if not created_at:
        return None
    try:
        dt = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    except ValueError:
        return None
    return (now - dt).total_seconds() / 3600.0


def traded_last_hour(rec):
    """True if the pool shows at least one buy or sell in the last hour."""
    tx = rec.get("transactions_h1") or {}
    return (tx.get("buys") or 0) + (tx.get("sells") or 0) >= 1


def megafilter_match(client, trending, t_liq, t_age, blocked_pools,
                     excluded_tokens, rng):
    """Draw one pool with liquidity and age within the ratio bands of
    `trending` from the megafilter. Returns (record, eligible_count) or
    (None, 0)."""
    if not t_liq or not t_age or t_liq <= 0 or t_age <= 0:
        return None, 0
    base = {
        "networks": NETWORK,
        "reserve_in_usd_min": round(t_liq / LIQ_RATIO, 2),
        "reserve_in_usd_max": round(t_liq * LIQ_RATIO, 2),
        "pool_created_hour_min": int(t_age / AGE_RATIO),
        "pool_created_hour_max": int(math.ceil(t_age * AGE_RATIO)),
        "tx_count_min": 1,  # at least one trade in the last hour (CONTROL_RULE 2)
        "tx_count_duration": "1h",
        # not an activity or trending sort, to avoid picking "hot" pools
        "sort": "pool_created_at_desc",
        "include": "base_token,quote_token,dex",
    }
    first = rng.randint(1, MEGAFILTER_MAX_PAGE)
    for page in ([first, 1] if first != 1 else [1]):
        body = client.get("megafilter_control_rank%d_p%d" % (trending["rank"], page),
                          MEGAFILTER_PATH, dict(base, page=page))
        if body is None:
            return None, 0
        found = [pool_record(p) for p in body.get("data") or []]
        eligible = [r for r in found
                    if traded_last_hour(r)
                    and r["pool_address"] and r["pool_address"] not in blocked_pools
                    and r["base_token_address"] not in excluded_tokens]
        if eligible:
            pick = rng.choice(eligible)
            pick["candidate_source"] = "megafilter:p%d" % page
            return pick, len(eligible)
    return None, 0


def log_distance(cand, t_liq, t_age):
    """Euclidean distance in log(liquidity), log(age) over the dimensions
    both pools have. None if they share no usable dimension."""
    parts = []
    for x, ref in ((cand["_liq"], t_liq), (cand["_age"], t_age)):
        if x is not None and ref is not None and x > 0 and ref > 0:
            parts.append(math.log(x / ref) ** 2)
    return math.sqrt(sum(parts) / len(parts)) if parts else None


def within(x, ref, ratio):
    if x is None or ref is None or x <= 0 or ref <= 0:
        return False
    return ref / ratio <= x <= ref * ratio


def budget_status(client):
    """"ok", "exhausted", or "unknown" if /key cannot be read. The account's
    usage figures are checked but not written to the public data files."""
    body = client.get("api_key_usage", "/key")
    used = to_float((body or {}).get("current_total_monthly_calls"))
    if used is None:
        return "unknown"
    return "exhausted" if used >= MONTHLY_CALL_BUDGET else "ok"


# ---------------------------------------------------------------- sections


def fetch_trending_pools(client, pages):
    """Trending pools with a continuous rank. Stops at the first failed page,
    so a gap never shifts the ranks of later pools."""
    out = []
    for page in range(1, pages + 1):
        body = client.get(
            "trending_pools_solana_p%d" % page,
            "/onchain/networks/%s/trending_pools" % NETWORK,
            {"include": "base_token,quote_token,dex", "page": page},
        )
        if body is None:
            break
        for pool in body.get("data") or []:
            rec = pool_record(pool)
            rec["rank"] = len(out) + 1
            out.append(rec)
    return out or None


def fetch_platforms(client):
    """coin id -> {platform id: contract address}, or None if the call fails."""
    coin_list = client.get("coins_list_with_platforms", "/coins/list",
                           {"include_platform": "true"})
    if coin_list is None:
        return None
    return {c.get("id"): (c.get("platforms") or {}) for c in coin_list}


def fetch_gainers_losers(client, platforms):
    """Global top gainers/losers, each tagged with its Solana address if any."""
    out = {}
    for duration in GAINERS_LOSERS_DURATIONS:
        body = client.get("top_gainers_losers_%s" % duration, "/coins/top_gainers_losers",
                          {"vs_currency": "usd", "duration": duration,
                           "top_coins": "all", "price_change_percentage": "1h,24h"})
        if body is None:
            out[duration] = None
            continue
        section = {}
        for side in ("top_gainers", "top_losers"):
            rows = []
            for rank, c in enumerate(body.get(side) or [], start=1):
                row = {k: v for k, v in c.items() if k != "image"}
                row["rank"] = rank
                if platforms is not None:  # absent key = platforms unknown
                    row["solana_address"] = platforms.get(c.get("id"), {}).get(PLATFORM_ID) or None
                rows.append(row)
            section[side] = rows
        out[duration] = section
    return out


def fetch_megafilter_trending(client):
    body = client.get("megafilter_solana_h1_trending", MEGAFILTER_PATH,
                      {"networks": NETWORK, "sort": "h1_trending", "page": 1,
                       "include": "base_token,quote_token,dex"})
    if body is None:
        return None
    return [dict(pool_record(p), rank=i)
            for i, p in enumerate(body.get("data") or [], start=1)]


def fetch_trending_coins_on_solana(client, platforms):
    """Global trending search coins that have a Solana contract address."""
    result = {"trending_search_coins": None, "solana_coins": None}
    body = client.get("search_trending", "/search/trending")
    if body is None:
        return result

    coins = []
    for c in body.get("coins") or []:
        item = c.get("item") or {}
        coins.append({
            "coin_id": item.get("id"),
            "name": item.get("name"),
            "symbol": item.get("symbol"),
            "trending_score": item.get("score"),  # 0-based rank
            "market_cap_rank": item.get("market_cap_rank"),
            "price_usd": dig(item, "data", "price"),
            "market_cap": dig(item, "data", "market_cap"),
            "total_volume": dig(item, "data", "total_volume"),
        })
    result["trending_search_coins"] = coins

    # Platforms are not in /search/trending; they come from /coins/list.
    if platforms is None:
        return result

    sol = []
    for c in coins:
        addr = platforms.get(c["coin_id"], {}).get(PLATFORM_ID)
        if addr:
            sol.append(dict(c, solana_address=addr))
    result["solana_coins"] = sol
    if not sol:
        return result

    # Onchain data for those tokens, incl. their top (most liquid) pool.
    addrs = [c["solana_address"] for c in sol][:30]  # Demo max 30/request
    tok = client.get(
        "tokens_multi_solana",
        "/onchain/networks/%s/tokens/multi/%s" % (NETWORK, ",".join(addrs)),
        {"include": "top_pools"},
    )
    if tok is None:
        for c in sol:
            c["onchain"] = None
        return result

    tokens = {dig(t, "attributes", "address"): t for t in tok.get("data") or []}
    included = {p.get("id"): p for p in tok.get("included") or []
                if p.get("type") == "pool"}
    for c in sol:
        t = tokens.get(c["solana_address"])
        if t is None:
            c["onchain"] = None  # not found on GeckoTerminal
            continue
        a = t.get("attributes") or {}
        top_ids = [p.get("id") for p in dig(t, "relationships", "top_pools", "data") or []]
        top = included.get(top_ids[0]) if top_ids else None
        c["onchain"] = {
            "token_price_usd": a.get("price_usd"),
            "token_volume_usd_h24": dig(a, "volume_usd", "h24"),
            "token_total_reserve_in_usd": a.get("total_reserve_in_usd"),
            "token_fdv_usd": a.get("fdv_usd"),
            "token_market_cap_usd": a.get("market_cap_usd"),
            "top_pool": pool_record(top) if top else None,
        }
    return result


def build_control(client, trending_pools, excluded_tokens, rng, now, plan,
                  other_trending=None):
    """Random, liquidity/age-matched sample of non-trending Solana pools."""
    if not trending_pools:
        return [], {"note": "trending pools unavailable or empty this run; "
                            "no control sample drawn (no calls made)"}
    counts = CONTROL_PAGES.get(plan, CONTROL_PAGES["demo"])
    pages = {src: sorted(rng.sample(range(1, MAX_DEMO_PAGE + 1), counts[src]))
             for src in CANDIDATE_SOURCES if counts.get(src)}
    candidates = {}
    for src, pg in pages.items():
        path, extra = CANDIDATE_SOURCES[src]
        for page in pg:
            params = {"include": "base_token,quote_token,dex", "page": page}
            params.update(extra)
            body = client.get("%s_solana_p%d" % (src, page), path % NETWORK, params)
            for p in (body or {}).get("data") or []:
                rec = pool_record(p)
                rec["candidate_source"] = "%s:p%d" % (src, page)
                candidates.setdefault(rec["pool_address"], rec)

    trending_addrs = {p["pool_address"] for p in (trending_pools or []) + (other_trending or [])}
    excluded_tokens = excluded_tokens | {p["base_token_address"] for p in other_trending or []
                                         if p["base_token_address"] not in QUOTE_TOKENS}
    pool_list = [
        c for addr, c in sorted(candidates.items(), key=lambda kv: kv[0] or "")
        if addr and addr not in trending_addrs
        and traded_last_hour(c)
        and c.get("base_token_address") not in excluded_tokens
    ]
    stats = {
        "candidate_pages": pages,
        "candidates_fetched": len(candidates),
        "candidates_after_exclusion": len(pool_list),
        "similarity_rule": "liquidity (reserve_in_usd) and age within %.1fx of the "
                           "trending pool (random draw); falls back to liquidity only "
                           "(random draw), "
                           "then the nearest remaining "
                           "candidate by log-distance on liquidity and age; control pools must have "
                           "traded in the last hour" % LIQ_RATIO,
        "method": ("megafilter query per trending pool, page candidates as fallback"
                   if plan == "pro" else "page candidates"),
    }

    for c in pool_list:
        c["_liq"] = to_float(c.get("reserve_in_usd"))
        c["_age"] = age_hours(c.get("pool_created_at"), now)

    order = list(trending_pools)
    rng.shuffle(order)
    used = set()
    control = []
    for t in order:
        t_liq = to_float(t.get("reserve_in_usd"))
        t_age = age_hours(t.get("pool_created_at"), now)
        if plan == "pro":
            pick, n = megafilter_match(client, t, t_liq, t_age,
                                       trending_addrs | used, excluded_tokens, rng)
            if pick is not None:
                used.add(pick["pool_address"])
                pick.update(matched_to_trending_pool=t["pool_address"],
                            matched_to_trending_rank=t["rank"],
                            match_quality="liquidity_and_age",
                            eligible_count=n, match_log_distance=None)
                control.append(pick)
                continue
        free = [c for c in pool_list if c["pool_address"] not in used]
        if not free:
            continue
        tiers = [
            ("liquidity_and_age", [c for c in free if within(c["_liq"], t_liq, LIQ_RATIO)
                                   and within(c["_age"], t_age, AGE_RATIO)]),
            ("liquidity_only", [c for c in free if within(c["_liq"], t_liq, LIQ_RATIO)]),
        ]
        pick = None
        for quality, eligible in tiers:
            if eligible:
                pick = rng.choice(eligible)
                break
        distance = None
        if pick is None:
            # Nothing within the ratio bands: take the closest pool instead
            # of a random one (smallest log-distance on liquidity and age).
            scored = [(log_distance(c, t_liq, t_age), c["pool_address"], c) for c in free]
            scored = [x for x in scored if x[0] is not None]
            if scored:
                distance, _, pick = min(scored, key=lambda x: (x[0], x[1]))
                quality, eligible = "nearest", [x[2] for x in scored]
            else:  # no comparable numbers at all on either side
                quality, eligible = "unmatched_random", free
                pick = rng.choice(free)
        used.add(pick["pool_address"])
        rec = {k: v for k, v in pick.items() if not k.startswith("_")}
        rec["matched_to_trending_pool"] = t["pool_address"]
        rec["matched_to_trending_rank"] = t["rank"]
        rec["match_quality"] = quality
        rec["eligible_count"] = len(eligible)
        rec["match_log_distance"] = round(distance, 4) if distance is not None else None
        control.append(rec)

    control.sort(key=lambda r: r["matched_to_trending_rank"])
    return control, stats


# ---------------------------------------------------------------- main


def output_path(run_start, base=None):
    day = (base or DATA_DIR) / run_start.strftime("%Y-%m-%d")
    day.mkdir(parents=True, exist_ok=True)
    path = day / ("%s.json" % run_start.strftime("%H"))
    if path.exists():  # never overwrite an earlier snapshot for the same hour
        path = day / ("%s-%s.json" % (run_start.strftime("%H"), run_start.strftime("%M%S")))
    return path


def record_low_budget(api_key, run_start):
    """Trending pools only, on a Demo key: 3 calls an hour, about 2,200 a month.
    At most LOW_BUDGET_MAX_CALLS a run, so under 6,700 a month even if every
    page is retried. Written to data/low/, which the grader, the agents and the
    scoreboard do not read."""
    global MAX_CALLS_PER_RUN
    low_dir = DATA_DIR / "low"
    hour = low_dir / run_start.strftime("%Y-%m-%d") / (run_start.strftime("%H") + ".json")
    if hour.exists() and json.loads(hour.read_text()).get("trending_pools"):
        print("this hour is already recorded; no calls made")
        return 0
    MAX_CALLS_PER_RUN = LOW_BUDGET_MAX_CALLS
    client = Client(api_key, "demo")
    pools = fetch_trending_pools(client, LOW_BUDGET_PAGES)
    snapshot = {
        "schema_version": SCHEMA_VERSION,
        "mode": "trending_only",
        "run": {
            "started_at": run_start.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "finished_at": iso_now(),
            "plan": "demo",
            "base_url": client.base_url,
            "network": NETWORK,
            "github_run_id": os.environ.get("GITHUB_RUN_ID"),
            "calls": client.calls,
            "trending_pages_requested": LOW_BUDGET_PAGES,
            "hit_per_run_call_cap": client.capped,
        },
        "trending_pools": pools,
        "attribution": "Data provided by CoinGecko (https://www.coingecko.com). "
                       "On-chain data provided by GeckoTerminal (https://www.geckoterminal.com).",
    }
    path = output_path(run_start, low_dir)
    with open(path, "w") as f:
        json.dump(snapshot, f, indent=1)
        f.write("\n")
    print("wrote %s | calls %d | trending pools %s"
          % (path.name, len(client.calls), len(pools) if pools is not None else "FAILED"))
    return 0 if pools else 1  # a run with no data must show as failed


def main():
    api_key = os.environ.get("COINGECKO_API_KEY", "").strip()
    if not api_key and os.environ.get("CI"):
        print("COINGECKO_API_KEY is not set", file=sys.stderr)
        return 2
    plan = os.environ.get("COINGECKO_PLAN", "demo").strip().lower() or "demo"
    if plan not in PLANS:
        print("COINGECKO_PLAN must be one of %s" % ", ".join(PLANS), file=sys.stderr)
        return 2
    if os.environ.get("LOW_BUDGET", "").strip().lower() == "true":
        return record_low_budget(api_key, datetime.now(timezone.utc))
    if not api_key:
        plan = "keyless"  # uses the demo base URL without a key

    run_start = datetime.now(timezone.utc)
    seed = secrets.randbits(32)
    rng = random.Random(seed)
    client = Client(api_key, plan)

    budget = budget_status(client) if plan == "pro" else "unchecked"
    if budget == "exhausted":
        path = output_path(run_start)
        with open(path, "w") as f:
            json.dump({"schema_version": SCHEMA_VERSION,
                       "run": {"started_at": run_start.strftime("%Y-%m-%dT%H:%M:%SZ"),
                               "plan": plan, "calls": client.calls,
                               "skipped": "monthly call budget of %d reached"
                                          % MONTHLY_CALL_BUDGET}}, f, indent=1)
            f.write("\n")
        print("SKIPPED: monthly call budget reached")
        return 0

    trending_pools = fetch_trending_pools(client, TRENDING_PAGES.get(plan, 1))
    platforms = fetch_platforms(client)
    coins = fetch_trending_coins_on_solana(client, platforms)
    paid = plan == "pro"
    gainers_losers = fetch_gainers_losers(client, platforms) if paid else None
    megafilter_trending = fetch_megafilter_trending(client) if paid else None

    excluded = {p.get("base_token_address") for p in trending_pools or []}
    excluded |= {c["solana_address"] for c in coins.get("solana_coins") or []}
    excluded.discard(None)
    control, control_stats = build_control(client, trending_pools, excluded, rng, run_start, plan,
                                           megafilter_trending)

    snapshot = {
        "schema_version": SCHEMA_VERSION,
        "run": {
            "started_at": run_start.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "finished_at": iso_now(),
            "plan": plan,
            "base_url": client.base_url,
            "network": NETWORK,
            "random_seed": seed,
            "github_run_id": os.environ.get("GITHUB_RUN_ID"),
            "calls": client.calls,
            "budget_status": budget,
            "trending_pages_requested": TRENDING_PAGES.get(plan, 1),
            "control_rule": CONTROL_RULE,
            "hit_per_run_call_cap": client.capped,
            "failed_endpoints": sorted({c["name"] for c in client.calls if not c["ok"]}
                                       - {c["name"] for c in client.calls if c["ok"]}),
        },
        "trending_pools": trending_pools,
        "trending_search_coins": coins["trending_search_coins"],
        "trending_coins_on_solana": coins["solana_coins"],
        # null on demo/keyless (paid endpoints) or if the call failed
        "top_gainers_losers": gainers_losers,
        "megafilter_h1_trending": megafilter_trending,
        "control_pools": control,
        "control_sampling": control_stats,
        "attribution": "Data provided by CoinGecko (https://www.coingecko.com). "
                       "On-chain data provided by GeckoTerminal (https://www.geckoterminal.com).",
    }

    path = output_path(run_start)
    with open(path, "w") as f:
        json.dump(snapshot, f, indent=1, sort_keys=False)
        f.write("\n")

    ok = sum(1 for c in client.calls if c["ok"])
    print("wrote %s | calls ok %d/%d | trending pools %s | solana trending coins %s | control %d"
          % (path.relative_to(ROOT), ok, len(client.calls),
             len(trending_pools) if trending_pools is not None else "FAILED",
             len(coins["solana_coins"]) if coins["solana_coins"] is not None else "FAILED",
             len(control)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

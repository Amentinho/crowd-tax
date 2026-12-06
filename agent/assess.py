"""Grounded token assessment: live CoinGecko data plus the crowd-tax dataset.

Every figure in the result carries a source tag. "live:N" points to a
CoinGecko call made just now (listed under `sources`), "dataset" to the graded
crowd-tax data with its observation count. If a figure is unavailable the
result says so; nothing is estimated.
"""

import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "recorder"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import evidence  # noqa: E402
import record  # noqa: E402
import sentinel  # noqa: E402

TRENDING_PAGES_SEARCHED = 3
THIN_LIQUIDITY_USD = 50_000
VERY_NEW_HOURS = 24
ALREADY_PUMPED_PCT = 100.0


def make_client():
    key = os.environ.get("COINGECKO_API_KEY", "").strip()
    plan = os.environ.get("COINGECKO_PLAN", "demo").strip().lower() or "demo"
    if not key:
        raise RuntimeError("COINGECKO_API_KEY is not set")
    return record.Client(key, plan if plan in record.PLANS else "demo")


def _live(client, name, path, params=None):
    body = client.get(name, path, params)
    entry = client.calls[-1] if client.calls else {}
    return body, {"id": "live:%d" % len(client.calls), "endpoint": "GET " + path,
                  "at": entry.get("requested_at"), "http_status": entry.get("http_status")}


def find_pool(client, address, sources):
    """Resolve a token (or pool) address to its most liquid Solana pool."""
    body, src = _live(client, "token_pools", "/onchain/networks/%s/tokens/%s/pools"
                      % (record.NETWORK, address),
                      {"include": "base_token,quote_token,dex", "sort": "h24_volume_usd_liquidity_desc"})
    sources.append(src)
    pools = [p for p in (body or {}).get("data") or []]
    if not pools:
        body, src = _live(client, "pool", "/onchain/networks/%s/pools/%s"
                          % (record.NETWORK, address), {"include": "base_token,quote_token,dex"})
        sources.append(src)
        data = (body or {}).get("data")
        pools = [data] if data else []
    return (record.pool_record(pools[0]), src["id"]) if pools else (None, None)


def trending_rank(client, pool, sources):
    """(rank, source id) if the pool is on the Solana trending list now."""
    rank = 0
    for page in range(1, TRENDING_PAGES_SEARCHED + 1):
        body, src = _live(client, "trending_p%d" % page,
                          "/onchain/networks/%s/trending_pools" % record.NETWORK,
                          {"page": page, "include": "base_token"})
        sources.append(src)
        if body is None:
            return None, src["id"], False
        for p in body.get("data") or []:
            rank += 1
            if (p.get("attributes") or {}).get("address") == pool["pool_address"]:
                return rank, src["id"], True
    return None, src["id"], True


def flags(pool, src_id):
    out = []
    liq = record.to_float(pool.get("reserve_in_usd"))
    age = record_age_hours(pool.get("pool_created_at"))
    change = record.to_float(((pool.get("price_change_percentage") or {}).get("h24")))
    if liq is not None and liq < THIN_LIQUIDITY_USD:
        out.append({"flag": "thin_liquidity", "value_usd": liq, "source": src_id})
    if age is not None and age < VERY_NEW_HOURS:
        out.append({"flag": "very_new_pool", "age_hours": round(age, 1), "source": src_id})
    if change is not None and change > ALREADY_PUMPED_PCT:
        out.append({"flag": "already_up_a_lot_24h", "h24_change_pct": change, "source": src_id})
    return out


def record_age_hours(created):
    return evidence_age(created)


def evidence_age(created):
    if not created:
        return None
    try:
        dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
    except ValueError:
        return None
    return (datetime.now(timezone.utc) - dt).total_seconds() / 3600.0


def assess(address, client=None, grades=None):
    client = client or make_client()
    grades = grades if grades is not None else evidence.load_grades()
    sources = []
    pool, pool_src = find_pool(client, address, sources)
    result = {"address": address, "assessed_at": record.iso_now(), "sources": sources}
    if pool is None:
        result.update(verdict="NOT_FOUND",
                      summary="CoinGecko/GeckoTerminal has no Solana pool for this address.")
        return result

    rank, rank_src, listed_ok = trending_rank(client, pool, sources)
    result["pool"] = {k: pool.get(k) for k in (
        "pool_address", "pool_name", "dex", "base_token_price_usd", "reserve_in_usd",
        "volume_usd_h1", "volume_usd_h24", "fdv_usd", "market_cap_usd", "pool_created_at",
        "price_change_percentage")}
    result["pool"]["source"] = pool_src
    result["flags"] = flags(pool, pool_src)
    result["trending"] = {"rank": rank, "on_list": rank is not None,
                          "list_checked_fully": listed_ok,
                          "pages_searched": TRENDING_PAGES_SEARCHED, "source": rank_src}

    if rank is None:
        result["verdict"] = "NOT_TRENDING" if listed_ok else "UNKNOWN"
        result["summary"] = (
            "Not in the top %d of the Solana trending list right now [%s], so the "
            "crowd-tax evidence does not apply and no claim is made."
            % (TRENDING_PAGES_SEARCHED * 20, rank_src) if listed_ok else
            "The trending list could not be read, so no claim is made.")
        return result

    bucket = evidence.rank_bucket(rank)
    base = evidence.base_rate(grades, "24h", bucket, True)
    action, reason = sentinel.decide(base)
    result["evidence"] = {k: base.get(k) for k in (
        "n", "median_trending_return", "median_control_return", "median_difference",
        "difference_ci95", "share_trending_below_control", "rank_bucket", "horizon",
        "min_observations", "snapshots")}
    result["evidence"]["source"] = "dataset"
    result["verdict"] = action
    result["summary"] = (
        "Trending at rank %d [%s]. Dataset (first appearances in ranks %s, 24h, matched "
        "against control pools, n=%d): %s." % (rank, rank_src, bucket, base["n"], reason))
    return result

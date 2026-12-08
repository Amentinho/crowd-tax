"""Wallet check: what a Solana wallet holds, and what could stop it getting out.

Read only: it needs a public address, never a signature. Holdings and token
powers (freeze, mint, Token-2022 extensions) are read from Solana mainnet;
price, trading, liquidity and holder concentration come from CoinGecko.

It reports what is possible and what is measured now. It does not say a token
is a scam, safe, or worth buying: large stablecoins can be frozen and minted.
"""
import os
import time
from datetime import datetime, timezone

from webapp import core

MAINNET_RPC = "https://api.mainnet-beta.solana.com"
TOKEN_PROGRAMS = ("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
                  "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb")
API = "https://pro-api.coingecko.com/api/v3/onchain/networks/solana"
SOL = "So11111111111111111111111111111111111111112"
# Only pools against these count as a way out: a pool against an unknown token
# can claim any liquidity it likes.
EXIT_QUOTES = {SOL, "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
               "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"}

MAX_PRICED = 150            # token accounts looked up for a price
MAX_DETAILED = 10           # tokens checked in full (2 CoinGecko calls each)
MIN_POOL_VOLUME = 1000      # USD in 24h for a pool to count as active
MAX_TOP10_PCT = 50
MAX_SELL_IMPACT = 0.05
TOKEN_CACHE_SECONDS = 3600
MAX_WALLETS_PER_MINUTE = 4  # per server instance

_wallets, _tokens, _recent = {}, {}, []


def rpc(method, params):
    import requests
    url = os.environ.get("SOLANA_RPC_URL", "").strip() or MAINNET_RPC
    r = requests.post(url, timeout=20, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    body = r.json()
    if "result" not in body:
        raise core.Refused(502, "The Solana network did not answer. Try again shortly.")
    return body["result"]


def coingecko(path):
    """Parsed JSON, or None when CoinGecko has nothing or does not answer."""
    import requests
    try:
        r = requests.get(API + path, timeout=15,
                         headers={"x-cg-pro-api-key": os.environ.get("COINGECKO_API_KEY", "").strip()})
        return r.json() if r.status_code == 200 else None
    except (requests.RequestException, ValueError):
        return None


def number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def holdings(owner):
    """{mint: {"amount", "frozen"}} of the wallet's fungible tokens."""
    out = {}
    for program in TOKEN_PROGRAMS:
        result = rpc("getTokenAccountsByOwner", [owner, {"programId": program}, {"encoding": "jsonParsed"}])
        for account in result["value"]:
            info = account["account"]["data"]["parsed"]["info"]
            amount = info["tokenAmount"]
            ui = number(amount.get("uiAmountString")) or 0
            if ui <= 0 or (amount["decimals"] == 0 and ui == 1):  # empty, or an NFT
                continue
            held = out.setdefault(info["mint"], {"amount": 0.0, "frozen": False})
            held["amount"] += ui
            held["frozen"] = held["frozen"] or info.get("state") == "frozen"
    return out


def markets(mints):
    """{mint: attributes} from CoinGecko, 30 per call."""
    out = {}
    for i in range(0, len(mints), 30):
        body = coingecko("/tokens/multi/" + ",".join(mints[i:i + 30]))
        for row in (body or {}).get("data") or []:
            out[row["attributes"]["address"]] = row["attributes"]
    return out


def onchain_powers(mints):
    """{mint: parsed mint info} read from Solana."""
    result = rpc("getMultipleAccounts", [mints, {"encoding": "jsonParsed"}])
    out = {}
    for mint, account in zip(mints, result["value"]):
        data = (account or {}).get("data")
        if isinstance(data, dict):
            out[mint] = data["parsed"]["info"]
    return out


def token_detail(mint):
    """CoinGecko's holder data and pools of one token, cached."""
    hit = _tokens.get(mint)
    if hit and time.time() - hit[0] < TOKEN_CACHE_SECONDS:
        return hit[1]
    info = coingecko("/tokens/%s/info" % mint)
    pools = coingecko("/tokens/%s/pools?page=1" % mint)
    detail = {"info": ((info or {}).get("data") or {}).get("attributes"),
              "pools": (pools or {}).get("data")}
    if detail["info"] is not None and detail["pools"] is not None:
        if len(_tokens) > 500:
            _tokens.clear()
        _tokens[mint] = (time.time(), detail)
    return detail


def exit_liquidity(mint, pools):
    """Liquidity (USD, both sides) of the active pools against SOL, USDC or USDT."""
    total = 0.0
    for pool in pools:
        sides = {pool["relationships"][s]["data"]["id"].split("_", 1)[1]
                 for s in ("base_token", "quote_token")}
        attrs = pool["attributes"]
        if (sides - {mint}) & EXIT_QUOTES and (number(attrs["volume_usd"].get("h24")) or 0) >= MIN_POOL_VOLUME:
            total += number(attrs.get("reserve_in_usd")) or 0
    return total


def sell_impact(value, liquidity):
    """Rough share of the value lost to price movement when selling all of it,
    treating the pools as one constant-product pool. None without a pool."""
    if not liquidity or value is None:
        return None
    return value / (liquidity / 2 + value)


def findings(mint, held, value, market, mint_info, detail):
    """Warnings ("high" can stop you selling or take value; "note" is context)
    and the list of things that could not be checked."""
    flags, unknown = [], []

    def flag(code, level, text):
        flags.append({"flag": code, "level": level, "text": text})

    if held.get("frozen"):
        flag("FROZEN", "high", "Your tokens are frozen right now.")
    if mint_info is None:
        unknown.append("token powers on Solana")
    else:
        if mint_info.get("freezeAuthority"):
            flag("CAN_FREEZE", "high", "Someone can freeze your tokens.")
        if mint_info.get("mintAuthority"):
            flag("CAN_MINT", "note", "More can be created, which dilutes yours.")
        for ext in mint_info.get("extensions") or []:
            name, state = ext.get("extension"), ext.get("state") or {}
            if name == "permanentDelegate" and state.get("delegate"):
                flag("CAN_TAKE", "high", "Someone can move or destroy your tokens.")
            if name == "transferFeeConfig":
                fee = (state.get("newerTransferFee") or {}).get("transferFeeBasisPoints") or 0
                if fee:
                    flag("TRANSFER_FEE", "high", "Every transfer pays a %.2f%% fee." % (fee / 100))
            if name == "transferHook" and state.get("programId"):
                flag("TRANSFER_HOOK", "note", "A program runs on every transfer and could block it.")

    info = detail.get("info")
    if info is None:
        unknown.append("holders")
    else:
        if info.get("is_honeypot") in (True, "yes"):
            flag("HONEYPOT", "high", "CoinGecko marks it as a honeypot: buyers may be unable to sell.")
        top10 = number(((info.get("holders") or {}).get("distribution_percentage") or {}).get("top_10"))
        if top10 is None:
            unknown.append("holders")
        elif top10 > MAX_TOP10_PCT:
            flag("CONCENTRATED", "note",
                 "The 10 largest accounts hold %.0f%% (this can include exchanges and pools)." % top10)

    volume = number(((market or {}).get("volume_usd") or {}).get("h24"))
    if volume is not None and volume < MIN_POOL_VOLUME:
        flag("NO_TRADES", "high", "Only $%.0f traded in the last 24 hours." % volume)

    liquidity = impact = None
    if detail.get("pools") is None:
        unknown.append("selling cost")
    elif mint not in EXIT_QUOTES:
        liquidity = exit_liquidity(mint, detail["pools"])
        impact = sell_impact(value, liquidity)
        if not liquidity:
            flag("NO_EXIT_POOL", "high", "No active pool against SOL, USDC or USDT was found.")
        elif impact is not None and impact > MAX_SELL_IMPACT:
            flag("HARD_TO_SELL", "high",
                 "Selling all of it at once could lose about %.0f%% to price movement." % (impact * 100))
    return flags, unknown, liquidity, impact


def assess(owner):
    """The whole wallet answer. No budget guard: callers add their own."""
    held = holdings(owner)
    sol = rpc("getBalance", [owner])["value"] / 1e9
    mints = list(held)[:MAX_PRICED]
    market = markets([SOL] + [m for m in mints if m != SOL])

    def value_of(mint):
        price = number((market.get(mint) or {}).get("price_usd"))
        return None if price is None else price * held[mint]["amount"]

    def sellable(mint):
        # a spam token can show a huge price with no market behind it
        liquidity = number((market.get(mint) or {}).get("total_reserve_in_usd")) or 0
        return min(value_of(mint) or 0, liquidity)

    priced = [m for m in mints if value_of(m) is not None]
    chosen = sorted(priced, key=sellable, reverse=True)[:MAX_DETAILED]
    powers = onchain_powers(chosen) if chosen else {}
    tokens = []
    for mint in chosen:
        value = value_of(mint)
        flags, unknown, liquidity, impact = findings(
            mint, held[mint], value, market[mint], powers.get(mint), token_detail(mint))
        tokens.append({"mint": mint, "symbol": market[mint].get("symbol"), "name": market[mint].get("name"),
                       "amount": held[mint]["amount"], "value_usd": round(value, 2),
                       "exit_liquidity_usd": None if liquidity is None else round(liquidity),
                       "sell_impact": None if impact is None else round(impact, 4),
                       "flags": flags, "not_checked": unknown})
    tokens.sort(key=lambda t: (not any(f["level"] == "high" for f in t["flags"]), -t["value_usd"]))
    sol_price = number((market.get(SOL) or {}).get("price_usd"))
    return {"wallet": owner,
            "sol": {"amount": sol, "value_usd": None if sol_price is None else round(sol * sol_price, 2)},
            "tokens": tokens,
            "tokens_held": len(held),
            "tokens_checked": len(tokens),
            "without_price": len(mints) - len(priced),
            "not_looked_up": len(held) - len(mints),
            "with_serious_warnings": sum(any(f["level"] == "high" for f in t["flags"]) for t in tokens),
            "checked_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "note": "Facts about now, not advice. No warning does not mean safe.",
            "attribution": "Data provided by CoinGecko / GeckoTerminal"}


def checked(address):
    """Public, budget-guarded, cached answer."""
    address = core.valid_address(address)
    hit = _wallets.get(address)
    if hit and time.time() - hit[0] < core.CACHE_SECONDS:
        return hit[1]
    now = time.time()
    _recent[:] = [t for t in _recent if now - t < 60]
    if len(_recent) >= MAX_WALLETS_PER_MINUTE:
        raise core.Refused(429, "Too many wallet checks right now. Try again in a minute.")
    core.guard()
    _recent.append(now)
    try:
        out = assess(address)
    except core.Refused:
        raise
    except Exception as e:
        print("wallet check failed: %s" % type(e).__name__)
        raise core.Refused(502, "The wallet check failed. Try again shortly.")
    if len(_wallets) > 100:
        _wallets.clear()
    _wallets[address] = (time.time(), out)
    return out

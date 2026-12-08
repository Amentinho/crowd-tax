"""Wallet check: what a Solana wallet holds, and what could stop it getting out.

Read only: it needs a public address, never a signature. Holdings and token
powers (freeze, mint, Token-2022 extensions) are read from Solana mainnet;
price, trading, liquidity and holder concentration come from CoinGecko; what
selling would pay is a live Jupiter quote, with an estimate from CoinGecko pool
liquidity when Jupiter does not answer.

Every fungible token is checked, a page at a time so a large wallet neither
times out nor drains the data budget in one request.

It reports what is possible and what is measured now. It does not say a token
is a scam, safe, or worth buying: large stablecoins can be frozen and minted.
"""
import json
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

USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
# Regulated stablecoins: their issuers hold these powers openly.
ISSUED = {USDC, "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",
          "2b1kV6DkPAnxd5ixfnxCpjxmKwqjjaYmCZfHsFu24GXo"}
JUPITER = "https://lite-api.jup.ag/swap/v1/quote"
NO_ROUTE = {"TOKEN_NOT_TRADABLE", "COULD_NOT_FIND_ANY_ROUTE", "NO_ROUTES_FOUND"}

MAX_TOKENS = 600            # bound on one wallet (20 price calls)
PAGE = 10                   # priced tokens checked in full per request
MIN_POOL_VOLUME = 1000      # USD in 24h for a pool to count as active
MAX_TOP10_PCT = 50
MAX_SELL_IMPACT = 0.05
TOKEN_CACHE_SECONDS = 3600
MAX_PAGES_PER_MINUTE = 30   # per server instance

_wallets, _pages, _tokens, _recent = {}, {}, {}, []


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
            held = out.setdefault(info["mint"], {"amount": 0.0, "raw": 0, "frozen": False})
            held["amount"] += ui
            held["raw"] += int(amount.get("amount") or 0)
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
    """{mint: parsed mint info} read from Solana, 100 per call."""
    out = {}
    for i in range(0, len(mints), 100):
        batch = mints[i:i + 100]
        result = rpc("getMultipleAccounts", [batch, {"encoding": "jsonParsed"}])
        for mint, account in zip(batch, result["value"]):
            data = (account or {}).get("data")
            if isinstance(data, dict):
                out[mint] = data["parsed"]["info"]
    return out


def jupiter_quote(mint, raw):
    """USD (as USDC) a sale of everything would pay now. ("ok", usd),
    ("no_route", None) or ("unavailable", None)."""
    import requests
    for attempt in (0, 1):
        try:
            r = requests.get(JUPITER, timeout=10, params={"inputMint": mint, "outputMint": USDC, "amount": raw})
            body = r.json()
        except (requests.RequestException, ValueError):
            return "unavailable", None
        if r.status_code == 200 and body.get("outAmount"):
            return "ok", int(body["outAmount"]) / 1e6
        if body.get("errorCode") in NO_ROUTE:
            return "no_route", None
        if r.status_code != 429 or attempt:
            break
        time.sleep(1.5)
    return "unavailable", None


def cached(key, fetch):
    hit = _tokens.get(key)
    if hit and time.time() - hit[0] < TOKEN_CACHE_SECONDS:
        return hit[1]
    value = fetch()
    if value is not None:
        if len(_tokens) > 2000:
            _tokens.clear()
        _tokens[key] = (time.time(), value)
    return value


def token_info(mint):
    body = cached(("info", mint), lambda: coingecko("/tokens/%s/info" % mint))
    return ((body or {}).get("data") or {}).get("attributes")


def token_pools(mint):
    body = cached(("pools", mint), lambda: coingecko("/tokens/%s/pools?page=1" % mint))
    return (body or {}).get("data")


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


def tokenized_stocks():
    """Mints CoinGecko lists as xStocks. A list, not a name match, so a copy
    calling itself a stock gets no softer wording."""
    try:
        return set(json.loads((core.ROOT / "config" / "xstocks.json").read_text())["mints"])
    except (OSError, ValueError, KeyError):
        return set()


def power_flags(mint, held, mint_info):
    """Warnings from the chain itself, and what could not be read."""
    kind = "regulated stablecoin" if mint in ISSUED else \
        "tokenized stock" if mint in tokenized_stocks() else None
    flags, issued = [], kind is not None

    def flag(code, level, text):
        flags.append({"flag": code, "level": level, "text": text})

    if held.get("frozen"):
        flag("FROZEN", "high", "Your tokens are frozen right now.")
    if mint_info is None:
        return flags, ["token powers on Solana"]
    usual = " Usual for a %s." % kind
    if mint_info.get("freezeAuthority"):
        flag("CAN_FREEZE", "note" if issued else "high",
             "Its issuer can freeze it." + usual if issued else "Someone can freeze your tokens.")
    if mint_info.get("mintAuthority"):
        flag("CAN_MINT", "note",
             "Its issuer can create more." + usual if issued else "More can be created, which dilutes yours.")
    for ext in mint_info.get("extensions") or []:
        name, state = ext.get("extension"), ext.get("state") or {}
        if name == "permanentDelegate" and state.get("delegate"):
            flag("CAN_TAKE", "note" if issued else "high",
                 "Its issuer can move or destroy it." + usual if issued
                 else "Someone can move or destroy your tokens.")
        if name == "transferFeeConfig":
            fee = (state.get("newerTransferFee") or {}).get("transferFeeBasisPoints") or 0
            if fee:
                flag("TRANSFER_FEE", "high", "Every transfer pays a %.2f%% fee." % (fee / 100))
        if name == "transferHook" and state.get("programId"):
            flag("TRANSFER_HOOK", "note", "A program runs on every transfer and could block it.")
    return flags, []


def selling(mint, held, value):
    """(flags, what selling would pay, where the figure comes from, unchecked)."""
    if mint == USDC:
        return [], None, None, []
    status, pays = jupiter_quote(mint, held["raw"])
    if status == "no_route":
        return [{"flag": "NO_EXIT", "level": "high",
                 "text": "Jupiter finds no way to sell it."}], None, "jupiter", []
    source = "jupiter"
    if status == "unavailable":
        pools = token_pools(mint)
        if pools is None:
            return [], None, None, ["selling cost"]
        impact = sell_impact(value, exit_liquidity(mint, pools))
        if impact is None:
            return [{"flag": "NO_EXIT", "level": "high",
                     "text": "No active pool against SOL, USDC or USDT was found."}], None, "estimate", []
        pays, source = value * (1 - impact), "estimate"
    lost = 1 - pays / value if value else 0
    flags = []
    if lost > MAX_SELL_IMPACT and value >= 1:
        flags.append({"flag": "HARD_TO_SELL", "level": "high",
                      "text": "Selling all of it now would pay about %.0f%% less than its shown value%s."
                              % (lost * 100, "" if source == "jupiter" else " (estimate)")})
    return flags, pays, source, []


def check_token(mint, held, value, market, mint_info):
    """One priced token."""
    flags, unknown = power_flags(mint, held, mint_info)
    info = token_info(mint)
    top10 = None
    if info is not None:
        if info.get("is_honeypot") in (True, "yes"):
            flags.append({"flag": "HONEYPOT", "level": "high",
                          "text": "CoinGecko marks it as a honeypot: buyers may be unable to sell."})
        top10 = number(((info.get("holders") or {}).get("distribution_percentage") or {}).get("top_10"))
    if top10 is None:
        unknown.append("holders")
    elif top10 > MAX_TOP10_PCT and mint not in ISSUED:
        flags.append({"flag": "CONCENTRATED", "level": "note",
                      "text": "The 10 largest accounts hold %.0f%% (this can include exchanges and pools)." % top10})
    volume = number((market.get("volume_usd") or {}).get("h24"))
    if volume is not None and volume < MIN_POOL_VOLUME:
        flags.append({"flag": "NO_TRADES", "level": "high",
                      "text": "Only $%.0f traded in the last 24 hours." % volume})
    sell_flags, pays, source, unsold = selling(mint, held, value)
    return {"mint": mint, "symbol": market.get("symbol"), "name": market.get("name"),
            "amount": held["amount"], "value_usd": round(value, 2),
            "sell_pays_usd": None if pays is None else round(pays, 2), "sell_source": source,
            "flags": flags + sell_flags, "not_checked": unknown + unsold}


def unpriced_token(mint, held, mint_info):
    flags, unknown = power_flags(mint, held, mint_info)
    flags.append({"flag": "NO_MARKET", "level": "high", "text": "CoinGecko has no price or market for it."})
    return {"mint": mint, "symbol": None, "name": None, "amount": held["amount"], "value_usd": None,
            "sell_pays_usd": None, "sell_source": None, "flags": flags,
            "not_checked": unknown + ["holders", "selling cost"]}


def overview(owner):
    """Holdings and prices, shared by every page of one wallet (cached)."""
    hit = _wallets.get(owner)
    if hit and time.time() - hit[0] < core.CACHE_SECONDS:
        return hit[1]
    held = holdings(owner)
    sol = rpc("getBalance", [owner])["value"] / 1e9
    mints = sorted(held)[:MAX_TOKENS]
    market = markets([SOL] + [m for m in mints if m != SOL])

    def value_of(mint):
        price = number((market.get(mint) or {}).get("price_usd"))
        return None if price is None else price * held[mint]["amount"]

    def sellable(mint):
        # a spam token can show a huge price with no market behind it
        liquidity = number((market.get(mint) or {}).get("total_reserve_in_usd")) or 0
        return min(value_of(mint) or 0, liquidity)

    values = {m: value_of(m) for m in mints}
    priced = sorted((m for m in mints if values[m] is not None), key=lambda m: (-sellable(m), m))
    sol_price = number((market.get(SOL) or {}).get("price_usd"))
    out = {"held": held, "market": market, "values": values, "priced": priced,
           "unpriced": [m for m in mints if values[m] is None],
           "sol": {"amount": sol, "value_usd": None if sol_price is None else round(sol * sol_price, 2)}}
    if len(_wallets) > 100:
        _wallets.clear()
    _wallets[owner] = (time.time(), out)
    return out


def assess(owner, offset=0):
    """One page of the wallet answer. No budget guard: callers add their own.

    The first page also lists every token without a market price (those need no
    further CoinGecko calls)."""
    from concurrent.futures import ThreadPoolExecutor
    w = overview(owner)
    chosen = w["priced"][offset:offset + PAGE]
    unpriced = w["unpriced"] if offset == 0 else []
    powers = onchain_powers(chosen + unpriced) if chosen or unpriced else {}
    with ThreadPoolExecutor(4) as pool:
        tokens = list(pool.map(lambda m: check_token(
            m, w["held"][m], w["values"][m], w["market"][m], powers.get(m)), chosen))
    tokens += [unpriced_token(m, w["held"][m], powers.get(m)) for m in unpriced]
    following = offset + PAGE
    return {"wallet": owner,
            "sol": w["sol"],
            "tokens": tokens,
            "tokens_held": len(w["held"]),
            "priced": len(w["priced"]),
            "without_price": len(w["unpriced"]),
            "over_limit": max(0, len(w["held"]) - MAX_TOKENS),
            "next_offset": following if following < len(w["priced"]) else None,
            "checked_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "note": "Facts about now, not advice. No warning does not mean safe.",
            "attribution": "Data provided by CoinGecko / GeckoTerminal; selling quotes by Jupiter"}


def checked(address, offset="0"):
    """Public, budget-guarded, cached page."""
    address = core.valid_address(address)
    offset = str(offset or "0")
    if not offset.isdigit() or int(offset) > MAX_TOKENS or int(offset) % PAGE:
        raise core.Refused(400, "Bad offset.")
    key = (address, int(offset))
    hit = _pages.get(key)
    if hit and time.time() - hit[0] < core.CACHE_SECONDS:
        return hit[1]
    core.guard(_recent, MAX_PAGES_PER_MINUTE)
    try:
        out = assess(address, int(offset))
    except core.Refused:
        raise
    except Exception as e:
        print("wallet check failed: %s" % type(e).__name__)
        raise core.Refused(502, "The wallet check failed. Try again shortly.")
    if len(_pages) > 200:
        _pages.clear()
    _pages[key] = (time.time(), out)
    return out

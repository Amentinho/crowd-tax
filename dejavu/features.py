"""Feature and outcome calculation from hourly pool OHLCV.

Pure functions, no I/O. Candles are rows [timestamp, open, high, low, close,
volume] with timestamps in epoch seconds at the start of each hour, as returned
by CoinGecko (hours without a swap are absent). Missing data stays None: no
price or volume is ever filled in.

Liquidity is not a feature: CoinGecko has no historical pool liquidity, so
`liquidity_usd` is always None here (see config/dejavu.yaml).
"""

import math

HOUR = 3600


def _hour_floor(ts):
    return ts - ts % HOUR


def window(candles, start, hours):
    """Candles whose start lies in [start, start + hours), oldest first."""
    end = start + hours * HOUR
    return sorted((c for c in candles if start <= c[0] < end), key=lambda c: c[0])


def window_features(candles, created_ts, hours, now_ts=None):
    """Features of the first `hours` hours after creation."""
    start = _hour_floor(created_ts)
    rows = window(candles, start, hours)
    out = {"hours": hours, "complete": now_ts is None or now_ts >= start + hours * HOUR,
           "n_candles": len(rows), "liquidity_usd": None}
    if not rows:
        out.update(price_return=None, max_drawdown=None, volume_usd=None, volume_trend=None,
                   first_candle_offset_hours=None)
        return out
    first_close_open = rows[0][1]
    closes = [r[4] for r in rows]
    peak, worst = closes[0], 0.0
    for c in closes:
        peak = max(peak, c)
        if peak > 0:
            worst = min(worst, c / peak - 1)
    mid = start + (hours * HOUR) // 2
    v1 = sum(r[5] for r in rows if r[0] < mid)
    v2 = sum(r[5] for r in rows if r[0] >= mid)
    out.update(
        price_return=(closes[-1] / first_close_open - 1) if first_close_open else None,
        max_drawdown=worst,
        volume_usd=v1 + v2,
        volume_trend=((v2 - v1) / (v1 + v2)) if (v1 + v2) > 0 else None,
        first_candle_offset_hours=(rows[0][0] - created_ts) / HOUR)
    return out


def last_close(candles, end_ts):
    """(close, hours_since_that_candle_ended) of the last candle that ended at
    or before end_ts, or (None, None)."""
    done = [c for c in candles if c[0] + HOUR <= end_ts]
    if not done:
        return None, None
    last = max(done, key=lambda c: c[0])
    return last[4], (end_ts - (last[0] + HOUR)) / HOUR


def outcome(candles, created_ts, day, cfg, now_ts):
    """Price change and alive flag at `day` days after creation.

    None values mean "cannot be known yet or no data"; they are never guessed.
    alive: volume in the 24h ending at that day >= alive_min_volume_usd AND
    >= alive_min_share_of_early_daily_volume x (first-72h volume / 3)."""
    start = _hour_floor(created_ts)
    end = start + day * 24 * HOUR
    res = {"day": day, "matured": now_ts is not None and now_ts >= end}
    if not res["matured"]:
        res.update(alive=None, volume_usd_24h_window=None, price_usd=None,
                   hours_since_last_trade=None, change_from_24h=None, change_from_72h=None)
        return res
    win_h = int(cfg["alive_window_hours"])
    vol_window = sum(c[5] for c in window(candles, end - win_h * HOUR, win_h))
    early = window_features(candles, created_ts, int(cfg["early_window_hours"]), now_ts)
    early_daily = early["volume_usd"] / 3 if early["volume_usd"] is not None else None
    if early_daily is None:
        alive = vol_window >= cfg["alive_min_volume_usd"]
    else:
        alive = (vol_window >= cfg["alive_min_volume_usd"]
                 and vol_window >= cfg["alive_min_share_of_early_daily_volume"] * early_daily)
    price, stale = last_close(candles, end)
    res.update(alive=bool(alive), volume_usd_24h_window=vol_window, price_usd=price,
               hours_since_last_trade=stale)
    for anchor in (24, 72):
        base_price, _ = last_close(candles, start + anchor * HOUR)
        res["change_from_%dh" % anchor] = (price / base_price - 1) if (price and base_price) else None
    return res


def short_outcome(candles, created_ts, end_hours, cfg, now_ts):
    """Alive in the 24 hours ending `end_hours` after creation (hours 24-48 for
    48, 48-72 for 72). Same thresholds as the 7-day rule; the early reference
    volume is the first 24 hours. Features for these targets come from the
    first 24 hours only, so the target window never overlaps them."""
    start = _hour_floor(created_ts)
    end = start + end_hours * HOUR
    res = {"hours": end_hours, "matured": now_ts is not None and now_ts >= end}
    if not res["matured"]:
        res.update(alive=None, volume_usd_window=None, price_usd=None, change_from_24h=None)
        return res
    vol = sum(c[5] for c in window(candles, end - 24 * HOUR, 24))
    early = window_features(candles, created_ts, 24, now_ts)["volume_usd"]
    alive = vol >= cfg["alive_min_volume_usd"] and (
        early is None or vol >= cfg["alive_min_share_of_early_daily_volume"] * early)
    price, _ = last_close(candles, end)
    base, _ = last_close(candles, start + 24 * HOUR)
    res.update(alive=bool(alive), volume_usd_window=vol, price_usd=price,
               change_from_24h=(price / base - 1) if (price and base) else None)
    return res


def log_volume(v):
    """log10(1 + volume), the transform used before standardising."""
    return None if v is None else math.log10(1 + max(v, 0.0))

#!/usr/bin/env python3
"""Coin gems: does anything visible at the time pick out coins about to jump?
Rules: config/gems.yaml, declared first. No API calls.

  python dejavu/gem_study.py        writes reports/gems.md
"""
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
import tokens  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
HOUR = 3600


def series(watches):
    """{coin id: [(time, coin row)]}, oldest first."""
    out = {}
    for w in watches:
        t = tokens.ts(w["at"])
        for c in w["coins"]:
            if c.get("current_price"):
                out.setdefault(c["id"], []).append((t, c))
    for rows in out.values():
        rows.sort(key=lambda r: r[0])
    return out


def signals(rows, i, cfg):
    """Names of the signals the coin shows at reading i."""
    t, c = rows[i]
    vol, cap = c.get("total_volume") or 0, c.get("market_cap") or 0
    if vol < cfg["min_volume_usd"]:
        return set()
    change = c.get("price_change_percentage_24h")
    got = {"all"}
    if change is not None and change >= cfg["running_pct"]:
        got.add("running")
    if change is not None and cfg["early_pct"] <= change < cfg["running_pct"]:
        got.add("early_move")
    busy = cap > 0 and vol >= cfg["turnover_min"] * cap
    small = 0 < cap < cfg["small_cap_usd"]
    if busy:
        got.add("turnover")
    if small:
        got.add("small")
    if busy and small:
        got.add("small_busy")
    target = t - cfg["surge_hours"] * HOUR
    before = [r for r in rows[:i] if abs(r[0] - target) <= HOUR / 2]
    if before and (before[-1][1].get("total_volume") or 0) > 0 \
            and vol >= cfg["surge_multiple"] * before[-1][1]["total_volume"]:
        got.add("surge")
    return got


def outcome(rows, i, cfg):
    """What happened in the window after reading i, or None without later readings."""
    t, price = rows[i][0], rows[i][1]["current_price"]
    end = t + cfg["window_hours"] * HOUR + HOUR / 2
    later = [(s, c["current_price"]) for s, c in rows[i + 1:] if s <= end]
    if not later:
        return None
    ratios = [p / price - 1 for _, p in later]
    full = later[-1][0] >= t + (cfg["window_hours"] - 4) * HOUR
    return {"jumped": max(ratios) >= cfg["jump_up"], "crashed": min(ratios) <= -cfg["crash_down"],
            "end": ratios[-1] if full else None}


def first_signals(data, last_start, cfg):
    """{signal: [(time, coin id, outcome)]}, each coin at its first showing."""
    out = {}
    for coin, rows in data.items():
        seen = set()
        for i, (t, _) in enumerate(rows):
            if t > last_start:
                break
            for name in signals(rows, i, cfg) - seen:
                seen.add(name)
                out.setdefault(name, []).append((t, coin, outcome(rows, i, cfg)))
    return out


def summary(events):
    known = [o for _, _, o in events if o is not None]
    ends = [o["end"] for o in known if o["end"] is not None]
    n = len(known)
    return {"coins": len(events), "followed": n,
            "jumped": sum(o["jumped"] for o in known) / n if n else None,
            "crashed": sum(o["crashed"] for o in known) / n if n else None,
            "median_end": statistics.median(ends) if ends else None, "with_end": len(ends)}


def useful(halves, base, cfg):
    return all(h["followed"] >= cfg["min_coins"] and h["jumped"] > b["jumped"] and h["jumped"] > h["crashed"]
               for h, b in zip(halves, base))


LABELS = [("all", "Any coin (comparison)"), ("running", "Already up 50%+ in 24h"),
          ("early_move", "Up 10-50% in 24h"), ("turnover", "Traded more than its market cap"),
          ("small", "Market cap under $1M"), ("small_busy", "Small and heavily traded"),
          ("surge", "Volume tripled in 6h")]


def biggest(data, cfg, n=6):
    """The largest rises from a coin's first eligible reading to its later peak."""
    out = []
    for coin, rows in data.items():
        i = next((i for i, (_, c) in enumerate(rows) if (c.get("total_volume") or 0) >= cfg["min_volume_usd"]
                  and c.get("market_cap")), None)
        if i is None:
            continue
        start = rows[i][1]
        peak = max(c["current_price"] for _, c in rows[i:])
        out.append({"symbol": start["symbol"].upper(), "multiple": peak / start["current_price"],
                    "cap": start["market_cap"], "change": start.get("price_change_percentage_24h"),
                    "now_vs_peak": rows[-1][1]["current_price"] / peak - 1})
    return sorted(out, key=lambda x: -x["multiple"])[:n]


def pct(x, sign=False):
    return "n/a" if x is None else ("%+.1f%%" if sign else "%.0f%%") % (x * 100)


def main():
    cfg = config.load(ROOT / "config" / "gems.yaml")
    split = tokens.ts(cfg["split_utc"].strip('"'))
    watches = tokens.watches()
    data = series(watches)
    last = max(tokens.ts(w["at"]) for w in watches)
    found = first_signals(data, last - cfg["window_hours"] * HOUR, cfg)
    tables = {}
    for name, _ in LABELS:
        ev = found.get(name, [])
        tables[name] = [summary(ev), summary([e for e in ev if e[0] < split]),
                        summary([e for e in ev if e[0] >= split])]
    lines = ["# Coin gems: could we have seen them coming? (exploratory)", "",
             "Rules declared before computing: `config/gems.yaml`. %d hourly readings of the top 1,000 "
             "Solana-ecosystem coins, %s to %s. Prices ignore fees and slippage." %
             (len(watches), watches[0]["at"][:10], watches[-1]["at"][:10]), "",
             "Each coin counts once per signal, when it first shows it. Outcome over the next %d hours." %
             cfg["window_hours"], "",
             "| Signal | Coins | Jumped 50%+ | Fell 50%+ | Typical change after 24h | Looks useful |",
             "|---|---|---|---|---|---|"]
    base = tables["all"][1:]
    for name, label in LABELS:
        s, a, b = tables[name]
        verdict = "-" if name == "all" else "yes" if useful([a, b], base, cfg) else \
            "too few" if min(a["followed"], b["followed"]) < cfg["min_coins"] else "no"
        lines.append("| %s | %d | %s | %s | %s | %s |" % (
            label, s["followed"], pct(s["jumped"]), pct(s["crashed"]), pct(s["median_end"], True), verdict))
    lines += ["", "## The two halves", "",
              "| Signal | First half: coins, jumped, fell | Second half: coins, jumped, fell |", "|---|---|---|"]
    for name, label in LABELS:
        _, a, b = tables[name]
        lines.append("| %s | %d, %s, %s | %d, %s, %s |" % (
            label, a["followed"], pct(a["jumped"]), pct(a["crashed"]),
            b["followed"], pct(b["jumped"]), pct(b["crashed"])))
    gone = sum(1 for _, _, o in found.get("all", []) if o is None)
    lines += ["", "%d coins had no later reading (they left the top 1,000) and are not in the shares above." % gone]
    lines += ["", "## The biggest risers, and what they looked like when first seen", "",
              "Picked afterwards, so this describes them and proves nothing.", "",
              "| Coin | Rose to | Market cap then | 24h change then | Since its peak |", "|---|---|---|---|---|"]
    for g in biggest(data, cfg):
        lines.append("| %s | %.1fx | $%s | %s | %s |" % (
            g["symbol"], g["multiple"], format(int(g["cap"]), ","),
            "n/a" if g["change"] is None else "%+.0f%%" % g["change"], pct(g["now_vs_peak"], True)))
    (ROOT / "reports" / "gems.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()

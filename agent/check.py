"""check_before_chase: one answer from both pieces of evidence.

1. Crowd Tax (agent/assess.py): is the pool trending now, and what happened to
   earlier trending pools versus matched controls?
2. Déjà Vu (dejavu/match.py): what happened to past Solana pools whose first
   days looked most similar?

Nothing is combined into a score. The stance is a conservative reading of the
two: any caution signal wins, and with no evidence the answer says so. It
never says "buy".
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "dejavu"))
import assess  # noqa: E402

CAUTION_ALIVE_SHARE = 0.35  # low share of look-alikes still alive at 7d
CAUTION_FLAGS = {"thin_liquidity", "very_new_pool", "already_up_a_lot_24h"}


def stance(crowd, dv):
    """(stance, reasons) from the two results. Pure function."""
    reasons, caution, support = [], False, False
    cv = crowd.get("verdict")
    if cv == "AVOID":
        caution = True
        reasons.append("Crowd Tax: " + crowd.get("summary", ""))
    elif cv == "MOMENTUM_OK":
        support = True
        reasons.append("Crowd Tax: " + crowd.get("summary", ""))
    elif cv in ("NEUTRAL", "ABSTAIN"):
        reasons.append("Crowd Tax: " + crowd.get("summary", "no claim"))
    elif cv in ("NOT_TRENDING", "UNKNOWN", "NOT_FOUND"):
        reasons.append("Crowd Tax does not apply: " + crowd.get("summary", ""))
    flags = [f["flag"] for f in crowd.get("flags", []) if f["flag"] in CAUTION_FLAGS]
    if flags:
        caution = True
        reasons.append("Live flags: " + ", ".join(flags))
    if dv.get("verdict") == "ok":
        d7 = dv["day_7"]
        share = d7["share_alive"]
        reasons.append("Déjà Vu: %d look-alike pools, %.0f%% still alive at 7d, median 7d price change %s [dataset]"
                       % (d7["n"], 100 * share,
                          "n/a" if d7["median_change"] is None else "%+.0f%%" % (100 * d7["median_change"])))
        if share < CAUTION_ALIVE_SHARE:
            caution = True
    else:
        reasons.append("Déjà Vu: not enough evidence (%s)" % dv.get("reason", "unknown"))
    if caution:
        return "CAUTION", reasons
    if support:
        return "NO_RED_FLAGS", reasons
    have = cv in ("NEUTRAL", "MOMENTUM_OK") or dv.get("verdict") == "ok"
    return ("NO_RED_FLAGS" if have and not caution else "NO_EVIDENCE"), reasons


def check_before_chase(address, client=None, dv_client=None):
    crowd = assess.assess(address, client=client)
    pool_addr = (crowd.get("pool") or {}).get("pool_address")
    if pool_addr is None:
        dv = {"verdict": "not enough evidence", "reason": "pool not found"}
    else:
        try:
            import match
            dv = match.dejavu(pool_addr, client=dv_client)
        except FileNotFoundError:
            dv = {"verdict": "not enough evidence", "reason": "historical dataset not built yet"}
        except Exception as e:  # reported, not hidden
            dv = {"verdict": "not enough evidence", "reason": "Déjà Vu failed: %s" % e}
    s, reasons = stance(crowd, dv)
    return {"address": address, "stance": s, "reasons": reasons,
            "crowd_tax": crowd, "deja_vu": dv,
            "note": "Evidence summary, not advice. Prices ignore fees and slippage; "
                    "Déjà Vu has no holder or historical liquidity data. "
                    "Data provided by CoinGecko / GeckoTerminal."}

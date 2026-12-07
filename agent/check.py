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


def stance(crowd, dv, validated=()):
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
        for label, tg in dv["targets"].items():
            if tg.get("verdict") != "ok":
                reasons.append("Déjà Vu %s: not enough evidence (%s)" % (label, tg.get("reason")))
                continue
            line = ("Déjà Vu %s: %d look-alike pools, %.0f%% still alive (dataset base rate %.1f%%), median price change %s [dataset]"
                    % (label, tg["n"], 100 * tg["share_alive"], 100 * tg["dataset_alive_rate"],
                       "n/a" if tg["median_change"] is None else "%+.0f%%" % (100 * tg["median_change"])))
            if label in (validated or ()):
                if tg["share_alive"] < CAUTION_ALIVE_SHARE:
                    caution = True
                    line += " - validated on hold-out, below the caution level"
            else:
                line += " - shown for information: not validated, it has not beaten the base rate on hold-out"
            reasons.append(line)
        er = dv.get("exit_risk")
        if er:
            line = ("Exit risk: %d of %d pools that started like this traded nothing on day 2 (all pools: %.0f%%) [dataset]"
                    % (er["dead"], er["n"], 100 * er["base_rate"]))
            if "exit_risk" in (validated or ()):
                if er["share"] > er["base_rate"]:
                    caution = True
                    line += " - held on fresh pools, and worse than average"
            else:
                line += " - information only until the fresh-pool test holds"
            reasons.append(line)
    else:
        reasons.append("Déjà Vu: not enough evidence (%s)" % dv.get("reason", "unknown"))
    if caution:
        return "CAUTION", reasons
    if support:
        return "NO_RED_FLAGS", reasons
    have = cv in ("NEUTRAL", "MOMENTUM_OK") or dv.get("verdict") == "ok"
    return ("NO_RED_FLAGS" if have and not caution else "NO_EVIDENCE"), reasons


def validated_targets():
    """Targets whose hold-out evaluation beat the base rate (docs/dejavu.json).
    Only these may push the stance towards CAUTION."""
    import json
    f = HERE.parent / "docs" / "dejavu.json"
    if not f.exists():
        return set()
    doc = json.loads(f.read_text())
    ev = doc.get("evaluation", [])
    extra = {"exit_risk"} if ((doc.get("out_of_time") or {}).get("exit_risk") or {}).get("holds") else set()
    return extra | {"%sd" % e["target"] if str(e["target"]).isdigit() else e["target"]
            for e in ev if e.get("beats") and not e.get("degenerate")}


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
    s, reasons = stance(crowd, dv, validated_targets())
    return {"address": address, "stance": s, "reasons": reasons,
            "crowd_tax": crowd, "deja_vu": dv,
            "note": "Evidence summary, not advice. Prices ignore fees and slippage; "
                    "Déjà Vu has no holder or historical liquidity data. "
                    "Data provided by CoinGecko / GeckoTerminal."}

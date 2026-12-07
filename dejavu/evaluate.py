"""Step 4: honest hold-out evaluation. Writes reports/dejavu_eval.md.

20% of pools (seeded split) are held out. Each held-out pool is predicted
from its nearest neighbours among the other 80% only: predicted P(alive at 7d)
= share of neighbours alive. Score = Brier score against the training base
rate (always predict the overall share alive). The report is written whatever
the result; if the matcher does not beat the base rate, it says so.
"""
import json
import math
import random
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
import match  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "reports" / "dejavu_eval.md"


def brier(ps, ys):
    return statistics.fmean((p - y) ** 2 for p, y in zip(ps, ys))


def bootstrap_ci(diffs, seed=7, n=2000):
    rng = random.Random(seed)
    m = len(diffs)
    means = sorted(statistics.fmean(rng.choices(diffs, k=m)) for _ in range(n))
    return means[int(0.025 * n)], means[int(0.975 * n)]


def evaluate(window, target=7):
    cfg = config.load()
    rows = match.load_history(window, target)
    n = len(rows)
    if n < 100:
        return {"window": window, "target": str(target), "n": n, "note": "too few matured pools to evaluate"}
    rng = random.Random(int(cfg["sample_seed"]))
    idx = list(range(n))
    rng.shuffle(idx)
    cut = int(n * cfg["holdout_share"])
    test = [rows[i] for i in idx[:cut]]
    train = [rows[i] for i in idx[cut:]]
    base = statistics.fmean(r["out"]["alive"] for r in train)
    mu, sd = match.standardiser(train)
    k = int(cfg["neighbours"])
    ps, ys = [], []
    for r in test:
        near = match.neighbours(r["vec"], train, k, mu, sd)
        ps.append(sum(x["out"]["alive"] for _, x in near) / len(near))
        ys.append(1.0 if r["out"]["alive"] else 0.0)
    b_model, b_base = brier(ps, ys), brier([base] * len(ys), ys)
    diffs = [(base - y) ** 2 - (p - y) ** 2 for p, y in zip(ps, ys)]  # >0 = model better
    lo, hi = bootstrap_ci(diffs)
    bins = []
    for a, b in [(0, .2), (.2, .4), (.4, .6), (.6, .8), (.8, 1.01)]:
        sel = [(p, y) for p, y in zip(ps, ys) if a <= p < b]
        bins.append((a, min(b, 1.0), len(sel), statistics.fmean(p for p, _ in sel) if sel else None,
                     statistics.fmean(y for _, y in sel) if sel else None))
    n_alive = sum(1 for r in rows if r["out"]["alive"])
    return {"window": window, "target": str(target), "n": n, "n_alive_total": n_alive, "degenerate": n_alive < 10,
            "n_train": len(train), "n_test": len(test), "base_rate": base,
            "brier_model": b_model, "brier_base": b_base, "improvement": b_base - b_model,
            "ci95": [lo, hi], "beats": lo > 0, "bins": bins, "test_alive_rate": statistics.fmean(ys)}


def ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    out, i = [0.0] * len(xs), 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            out[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return out


def pearson(a, b):
    ma, mb = statistics.fmean(a), statistics.fmean(b)
    num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    den = (sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b)) ** 0.5
    return num / den if den else None


def spearman(a, b):
    return pearson(ranks(a), ranks(b))


def evaluate_continuous():
    """Exploratory target declared in config/dejavu.yaml before it was computed:
    log10(1 + USD volume in hours 24-48), forecast = mean over 30 neighbours."""
    cfg = config.load()
    rows = match.load_history("features_24h", "48h")
    n = len(rows)
    if n < 100:
        return {"n": n, "note": "too few matured pools to evaluate"}
    for r in rows:
        r["y"] = math.log10(1 + (r["out"].get("volume_usd_window") or 0.0))
    rng = random.Random(int(cfg["sample_seed"]))
    idx = list(range(n))
    rng.shuffle(idx)
    cut = int(n * cfg["holdout_share"])
    test = [rows[i] for i in idx[:cut]]
    train = [rows[i] for i in idx[cut:]]
    mean_tr = statistics.fmean(r["y"] for r in train)
    mu, sd = match.standardiser(train)
    k = int(cfg["neighbours"])
    pred, ys = [], []
    for r in test:
        near = match.neighbours(r["vec"], train, k, mu, sd)
        pred.append(statistics.fmean(x["y"] for _, x in near))
        ys.append(r["y"])
    se_m = [(p - y) ** 2 for p, y in zip(pred, ys)]
    se_b = [(mean_tr - y) ** 2 for y in ys]
    skill = 1 - statistics.fmean(se_m) / statistics.fmean(se_b)
    rho = spearman(pred, ys)
    rng2 = random.Random(7)
    sk, rh = [], []
    for _ in range(2000):
        ii = rng2.choices(range(len(ys)), k=len(ys))
        sk.append(1 - statistics.fmean(se_m[i] for i in ii) / statistics.fmean(se_b[i] for i in ii))
        v = spearman([pred[i] for i in ii], [ys[i] for i in ii])
        if v is not None:
            rh.append(v)
    sk.sort()
    rh.sort()
    ci = lambda a: [a[int(0.025 * len(a))], a[int(0.975 * len(a))]]
    diag = {}
    for name, cols in (("log volume only", [2]), ("without volume (return, drawdown, volume trend)", [0, 1, 3])):
        tr = [dict(r, vec=[r["vec"][c] for c in cols]) for r in train]
        mu2, sd2 = match.standardiser(tr)
        p2 = [statistics.fmean(x["y"] for _, x in match.neighbours([r["vec"][c] for c in cols], tr, k, mu2, sd2))
              for r in test]
        diag[name] = {"skill": 1 - statistics.fmean((a - b) ** 2 for a, b in zip(p2, ys)) / statistics.fmean(se_b),
                      "spearman": spearman(p2, ys)}
    return {"diagnostic_not_declared": diag, "target": "log10(1+volume hours 24-48)", "n": n, "n_train": len(train), "n_test": len(test),
            "share_zero_volume": sum(1 for r in rows if r["y"] == 0) / n,
            "mean_train": mean_tr, "skill": skill, "skill_ci95": ci(sk), "spearman": rho,
            "spearman_ci95": ci(rh), "shows_skill": ci(sk)[0] > 0}


def evaluate_fresh():
    """The declared out-of-time test: neighbours from the 6 December cohort,
    scored on pools created after it."""
    cfg = config.load()
    fresh_file = ROOT / "data" / "dejavu" / "fresh_pools.jsonl.gz"
    train = [r for r in match.load_history("features_24h", "48h") if r["out"].get("volume_usd_window") is not None]
    test = [r for r in match.load_history("features_24h", "48h", path=fresh_file)
            if r["out"].get("volume_usd_window") is not None] if fresh_file.exists() else []
    if len(test) < 100:
        return {"n_test": len(test), "note": "waiting: %d fresh pools have a day-2 outcome, 100 needed" % len(test)}
    k = int(cfg["neighbours"])
    mu, sd = match.standardiser(train)
    base_dead = statistics.fmean(1.0 if r["out"]["volume_usd_window"] == 0 else 0.0 for r in train)
    mean_vol = statistics.fmean(math.log10(1 + r["out"]["volume_usd_window"]) for r in train)
    p_dead, y_dead, p_vol, y_vol = [], [], [], []
    for r in test:
        near = [x for _, x in match.neighbours(r["vec"], train, k, mu, sd)]
        p_dead.append(sum(1 for x in near if x["out"]["volume_usd_window"] == 0) / len(near))
        y_dead.append(1.0 if r["out"]["volume_usd_window"] == 0 else 0.0)
        p_vol.append(statistics.fmean(math.log10(1 + x["out"]["volume_usd_window"]) for x in near))
        y_vol.append(math.log10(1 + r["out"]["volume_usd_window"]))
    gain = [(base_dead - y) ** 2 - (p - y) ** 2 for p, y in zip(p_dead, y_dead)]
    lo, hi = bootstrap_ci(gain)
    se_m = [(p - y) ** 2 for p, y in zip(p_vol, y_vol)]
    se_b = [(mean_vol - y) ** 2 for y in y_vol]
    rng = random.Random(7)
    sk = sorted(1 - statistics.fmean(se_m[i] for i in ii) / statistics.fmean(se_b[i] for i in ii)
                for ii in (rng.choices(range(len(test)), k=len(test)) for _ in range(2000)))
    return {"n_train": len(train), "n_test": len(test),
            "exit_risk": {"base_rate_train": base_dead, "share_dead_fresh": statistics.fmean(y_dead),
                          "brier_base": brier([base_dead] * len(y_dead), y_dead), "brier_model": brier(p_dead, y_dead),
                          "improvement": statistics.fmean(gain), "ci95": [lo, hi], "holds": lo > 0},
            "volume": {"skill": 1 - statistics.fmean(se_m) / statistics.fmean(se_b),
                       "ci95": [sk[50], sk[1949]], "holds": sk[50] > 0, "spearman": spearman(p_vol, y_vol)}}


def write_summary(res, cfg):
    """docs/dejavu.json for the scoreboard panel."""
    def load(name):
        f = ROOT / "data" / "dejavu" / name
        return json.loads(f.read_text()) if f.exists() else {}
    cohort, pools = load("cohort_manifest.json"), load("pools_manifest.json")
    out = {"generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "cohort": {"pools_sampled": cohort.get("pools_sampled"), "t0": cohort.get("t0"),
                      "pools_listed_in_windows": cohort.get("pools_listed_in_windows"),
                      "rule": cohort.get("rule")},
           "collected": {"pools_with_7d_outcome": pools.get("pools_with_7d_outcome"),
                         "build_date": pools.get("build_date")},
           "min_pools_to_answer": match.MIN_DATASET_POOLS, "min_pools_to_evaluate": 100,
           "alive_rule": {"min_volume_usd_24h": cfg["alive_min_volume_usd"],
                          "min_share_of_early_daily_volume": cfg["alive_min_share_of_early_daily_volume"]},
           "evaluation": res,
           "continuous": CONT,
           "out_of_time": FRESH,
           "attribution": "Data provided by CoinGecko / GeckoTerminal"}
    (ROOT / "docs" / "dejavu.json").write_text(json.dumps(out, indent=1) + "\n")


def fmt(x, d=4):
    return "n/a" if x is None else ("%.*f" % (d, x))


RUNS = [("features_24h", "48h", "alive in hours 24-48 (added 7 Dec, after the 7d result)"),
        ("features_24h", "72h", "alive in hours 48-72 (added 7 Dec, after the 7d result)"),
        ("features_72h", 7, "alive at day 7 (pre-registered 6 Dec)")]


CONT = None
FRESH = None


def main():
    global CONT, FRESH
    res = [evaluate(w, t) for w, t, _ in RUNS]
    CONT = evaluate_continuous()
    FRESH = evaluate_fresh()
    L = ["# Déjà Vu: hold-out evaluation", "",
         "Generated %s. Alive rule: `config/dejavu.yaml`, fixed before any outcome of that target was collected. "
         "The day-7 target was pre-registered on 6 December and turned out almost empty; the 48h and 72h targets were "
         "added on 7 December **after** seeing that result (declared in the config), and all three are reported. "
         "30-day outcomes cannot mature before the deadline." % datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
         "", "Method: seeded 80/20 split; each held-out pool is predicted by the share of its 30 nearest training neighbours "
         "that were alive (features standardised, volume log-transformed). Score: Brier score, lower is better, against always predicting the training base rate. "
         "The interval is a 95% bootstrap of the per-pool Brier difference.", ""]
    for r, (_, _, desc) in zip(res, RUNS):
        L.append("## Features from the first %s, target %s" % ("72h" if r["window"] == "features_72h" else "24h", desc))
        if "note" in r:
            L += ["", "Not evaluated: %s (n = %d)." % (r["note"], r["n"]), ""]
            continue
        if r["degenerate"]:
            verdict = ("**Degenerate target: only %d of %d pools were alive under the fixed rule.** "
                       "With almost no positives a hold-out score cannot tell a good matcher from the base rate, "
                       "so no claim is made either way. This is a finding about the target, not about the matcher: "
                       "most new Solana pools stop trading within days." % (r["n_alive_total"], r["n"]))
        else:
            verdict = ("**The matcher beats the base rate** (the interval is above zero)." if r["beats"] else
                       "**The matcher does not clearly beat the base rate** (the interval includes zero or is below it). The base rate is the honest forecast here.")
        L += ["", "| | |", "|---|---|", "| pools with outcome | %d (train %d, test %d), %d alive |"
              % (r["n"], r["n_train"], r["n_test"], r["n_alive_total"]),
              "| base rate alive (train) | %s |" % fmt(r["base_rate"], 3),
              "| Brier, base rate | %s |" % fmt(r["brier_base"]),
              "| Brier, neighbours | %s |" % fmt(r["brier_model"]),
              "| improvement (base − model) | %s, 95%% CI %s to %s |" % (fmt(r["improvement"]), fmt(r["ci95"][0]), fmt(r["ci95"][1])),
              "", verdict, "", "Calibration (predicted share alive vs what happened):", "",
              "| predicted | pools | mean predicted | actually alive |", "|---|---|---|---|"]
        for a, b, c, mp, ar in r["bins"]:
            L.append("| %.1f–%.1f | %d | %s | %s |" % (a, b, c, fmt(mp, 3), fmt(ar, 3)))
        L.append("")
    c = CONT
    L.append("## Exploratory: how much volume does the pool do on day 2?")
    L += ["", "Declared in `config/dejavu.yaml` before it was computed, after the binary targets had failed, so it is exploratory. "
          "Target: log10(1 + USD volume in hours 24-48), zeros included. Forecast: mean of the 30 nearest training neighbours. "
          "Skill = 1 - MSE(neighbours) / MSE(training mean); verdict rule fixed in advance: skill only if its 95% interval is entirely above 0.", ""]
    if "note" in c:
        L += ["Not evaluated: %s (n = %d)." % (c["note"], c["n"]), ""]
    else:
        L += ["| | |", "|---|---|", "| pools (train / test) | %d (%d / %d) |" % (c["n"], c["n_train"], c["n_test"]),
              "| share with zero volume in hours 24-48 | %s |" % fmt(c["share_zero_volume"], 3),
              "| skill vs training mean | %s, 95%% CI %s to %s |" % (fmt(c["skill"]), fmt(c["skill_ci95"][0]), fmt(c["skill_ci95"][1])),
              "| Spearman rank correlation | %s, 95%% CI %s to %s |" % (fmt(c["spearman"]), fmt(c["spearman_ci95"][0]), fmt(c["spearman_ci95"][1])),
              "", ("**The matcher shows skill on this target** (interval entirely above zero)." if c["shows_skill"] else
                   "**The matcher does not show skill on this target** (the interval includes zero or is below it)."), ""]
    if "diagnostic_not_declared" in c:
        L += ["Diagnostic, **not declared in advance** (added to check whether this is only volume persistence), same split:", "",
              "| features used | skill | Spearman |", "|---|---|---|",
              "| all four | %s | %s |" % (fmt(c["skill"], 3), fmt(c["spearman"], 3))]
        for name, d in c["diagnostic_not_declared"].items():
            L.append("| %s | %s | %s |" % (name, fmt(d["skill"], 3), fmt(d["spearman"], 3)))
        L.append("")
    o = FRESH
    L += ["## Out-of-time test: does it hold on pools created after the training cohort?", "",
          "Declared in `config/dejavu.yaml` before any fresh pool was sampled.", ""]
    if "note" in o:
        L += [o["note"] + ".", ""]
    else:
        e, v = o["exit_risk"], o["volume"]
        L += ["| | |", "|---|---|", "| fresh pools scored | %d (neighbours from %d training pools) |" % (o["n_test"], o["n_train"]),
              "| fresh pools with no trade on day 2 | %s |" % fmt(e["share_dead_fresh"], 3),
              "| exit risk: Brier, base rate vs look-alikes | %s vs %s |" % (fmt(e["brier_base"]), fmt(e["brier_model"])),
              "| exit risk: improvement, 95%% CI | %s (%s to %s) |" % (fmt(e["improvement"]), fmt(e["ci95"][0]), fmt(e["ci95"][1])),
              "| day-2 volume: skill, 95%% CI | %s (%s to %s) |" % (fmt(v["skill"]), fmt(v["ci95"][0]), fmt(v["ci95"][1])), "",
              "Exit risk **%s** on fresh pools. Day-2 volume **%s** on fresh pools." % (
                  "holds" if e["holds"] else "does not hold", "holds" if v["holds"] else "does not hold"), ""]
    L += ["## Caveats", "",
          "- One cohort (pools created 29 Nov–6 Dec 2026), one market regime; no out-of-time test is possible yet.",
          "- No historical liquidity or holder data, so the features are price and volume only.",
          "- Pools with no trades in the feature window have no features and are excluded, so the result applies to pools that traded at least once early on.",
          "- The 48h/72h targets were chosen after the 7d result; they are not pre-registered predictions.",
          "- Data provided by CoinGecko / GeckoTerminal.", ""]
    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text("\n".join(L))
    write_summary(res, cfg=config.load())
    print("\n".join(L))


if __name__ == "__main__":
    main()

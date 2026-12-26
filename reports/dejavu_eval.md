# Déjà Vu: hold-out evaluation

Generated 2026-12-26 12:01 UTC. Alive rule: `config/dejavu.yaml`, fixed before any outcome of that target was collected. The day-7 target was pre-registered on 6 December and turned out almost empty; the 48h and 72h targets were added on 7 December **after** seeing that result (declared in the config), and all three are reported. 30-day outcomes cannot mature before the deadline.

Method: seeded 80/20 split; each held-out pool is predicted by the share of its 30 nearest training neighbours that were alive (features standardised, volume log-transformed). Score: Brier score, lower is better, against always predicting the training base rate. The interval is a 95% bootstrap of the per-pool Brier difference.

## Features from the first 24h, target alive in hours 24-48 (added 7 Dec, after the 7d result)

| | |
|---|---|
| pools with outcome | 4195 (train 3356, test 839), 9 alive |
| base rate alive (train) | 0.002 |
| Brier, base rate | 0.0024 |
| Brier, neighbours | 0.0023 |
| improvement (base − model) | 0.0001, 95% CI -0.0001 to 0.0005 |

**Degenerate target: only 9 of 4195 pools were alive under the fixed rule.** With almost no positives a hold-out score cannot tell a good matcher from the base rate, so no claim is made either way. This is a finding about the target, not about the matcher: most new Solana pools stop trading within days.

Calibration (predicted share alive vs what happened):

| predicted | pools | mean predicted | actually alive |
|---|---|---|---|
| 0.0–0.2 | 839 | 0.001 | 0.002 |
| 0.2–0.4 | 0 | n/a | n/a |
| 0.4–0.6 | 0 | n/a | n/a |
| 0.6–0.8 | 0 | n/a | n/a |
| 0.8–1.0 | 0 | n/a | n/a |

## Features from the first 24h, target alive in hours 48-72 (added 7 Dec, after the 7d result)

| | |
|---|---|
| pools with outcome | 4195 (train 3356, test 839), 4 alive |
| base rate alive (train) | 0.001 |
| Brier, base rate | 0.0012 |
| Brier, neighbours | 0.0011 |
| improvement (base − model) | 0.0001, 95% CI -0.0000 to 0.0006 |

**Degenerate target: only 4 of 4195 pools were alive under the fixed rule.** With almost no positives a hold-out score cannot tell a good matcher from the base rate, so no claim is made either way. This is a finding about the target, not about the matcher: most new Solana pools stop trading within days.

Calibration (predicted share alive vs what happened):

| predicted | pools | mean predicted | actually alive |
|---|---|---|---|
| 0.0–0.2 | 839 | 0.001 | 0.001 |
| 0.2–0.4 | 0 | n/a | n/a |
| 0.4–0.6 | 0 | n/a | n/a |
| 0.6–0.8 | 0 | n/a | n/a |
| 0.8–1.0 | 0 | n/a | n/a |

## Features from the first 72h, target alive at day 7 (pre-registered 6 Dec)

| | |
|---|---|
| pools with outcome | 4197 (train 3358, test 839), 1 alive |
| base rate alive (train) | 0.000 |
| Brier, base rate | 0.0000 |
| Brier, neighbours | 0.0000 |
| improvement (base − model) | -0.0000, 95% CI -0.0000 to -0.0000 |

**Degenerate target: only 1 of 4197 pools were alive under the fixed rule.** With almost no positives a hold-out score cannot tell a good matcher from the base rate, so no claim is made either way. This is a finding about the target, not about the matcher: most new Solana pools stop trading within days.

Calibration (predicted share alive vs what happened):

| predicted | pools | mean predicted | actually alive |
|---|---|---|---|
| 0.0–0.2 | 839 | 0.000 | 0.000 |
| 0.2–0.4 | 0 | n/a | n/a |
| 0.4–0.6 | 0 | n/a | n/a |
| 0.6–0.8 | 0 | n/a | n/a |
| 0.8–1.0 | 0 | n/a | n/a |

## Exploratory: how much volume does the pool do on day 2?

Declared in `config/dejavu.yaml` before it was computed, after the binary targets had failed, so it is exploratory. Target: log10(1 + USD volume in hours 24-48), zeros included. Forecast: mean of the 30 nearest training neighbours. Skill = 1 - MSE(neighbours) / MSE(training mean); verdict rule fixed in advance: skill only if its 95% interval is entirely above 0.

| | |
|---|---|
| pools (train / test) | 4195 (3356 / 839) |
| share with zero volume in hours 24-48 | 0.904 |
| skill vs training mean | 0.2527, 95% CI 0.0763 to 0.3782 |
| Spearman rank correlation | 0.2607, 95% CI 0.1905 to 0.3241 |

**The matcher shows skill on this target** (interval entirely above zero).

Diagnostic, **not declared in advance** (added to check whether this is only volume persistence), same split:

| features used | skill | Spearman |
|---|---|---|
| all four | 0.253 | 0.261 |
| log volume only | 0.024 | 0.177 |
| without volume (return, drawdown, volume trend) | 0.165 | 0.248 |

## Out-of-time test: does it hold on pools created after the training cohort?

Declared in `config/dejavu.yaml` before any fresh pool was sampled.

| | |
|---|---|
| fresh pools scored | 10576 (neighbours from 4195 training pools) |
| fresh pools with no trade on day 2 | 0.906 |
| exit risk: Brier, base rate vs look-alikes | 0.0855 vs 0.0715 |
| exit risk: improvement, 95% CI | 0.0141 (0.0121 to 0.0159) |
| day-2 volume: skill, 95% CI | 0.2397 (0.2009 to 0.2772) |

Exit risk **holds** on fresh pools. Day-2 volume **holds** on fresh pools.

## Caveats

- One cohort (pools created 29 Nov–6 Dec 2026), one market regime; no out-of-time test is possible yet.
- No historical liquidity or holder data, so the features are price and volume only.
- Pools with no trades in the feature window have no features and are excluded, so the result applies to pools that traded at least once early on.
- The 48h/72h targets were chosen after the 7d result; they are not pre-registered predictions.
- Data provided by CoinGecko / GeckoTerminal.

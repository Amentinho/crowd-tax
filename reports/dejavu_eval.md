# Déjà Vu: hold-out evaluation

Generated 2026-12-08 08:08 UTC. Alive rule: `config/dejavu.yaml`, fixed before any outcome of that target was collected. The day-7 target was pre-registered on 6 December and turned out almost empty; the 48h and 72h targets were added on 7 December **after** seeing that result (declared in the config), and all three are reported. 30-day outcomes cannot mature before the deadline.

Method: seeded 80/20 split; each held-out pool is predicted by the share of its 30 nearest training neighbours that were alive (features standardised, volume log-transformed). Score: Brier score, lower is better, against always predicting the training base rate. The interval is a 95% bootstrap of the per-pool Brier difference.

## Features from the first 24h, target alive in hours 24-48 (added 7 Dec, after the 7d result)

| | |
|---|---|
| pools with outcome | 3920 (train 3136, test 784), 6 alive |
| base rate alive (train) | 0.002 |
| Brier, base rate | 0.0013 |
| Brier, neighbours | 0.0012 |
| improvement (base − model) | 0.0000, 95% CI -0.0001 to 0.0002 |

**Degenerate target: only 6 of 3920 pools were alive under the fixed rule.** With almost no positives a hold-out score cannot tell a good matcher from the base rate, so no claim is made either way. This is a finding about the target, not about the matcher: most new Solana pools stop trading within days.

Calibration (predicted share alive vs what happened):

| predicted | pools | mean predicted | actually alive |
|---|---|---|---|
| 0.0–0.2 | 784 | 0.001 | 0.001 |
| 0.2–0.4 | 0 | n/a | n/a |
| 0.4–0.6 | 0 | n/a | n/a |
| 0.6–0.8 | 0 | n/a | n/a |
| 0.8–1.0 | 0 | n/a | n/a |

## Features from the first 24h, target alive in hours 48-72 (added 7 Dec, after the 7d result)

| | |
|---|---|
| pools with outcome | 3297 (train 2638, test 659), 3 alive |
| base rate alive (train) | 0.001 |
| Brier, base rate | 0.0000 |
| Brier, neighbours | 0.0000 |
| improvement (base − model) | -0.0000, 95% CI -0.0001 to -0.0000 |

**Degenerate target: only 3 of 3297 pools were alive under the fixed rule.** With almost no positives a hold-out score cannot tell a good matcher from the base rate, so no claim is made either way. This is a finding about the target, not about the matcher: most new Solana pools stop trading within days.

Calibration (predicted share alive vs what happened):

| predicted | pools | mean predicted | actually alive |
|---|---|---|---|
| 0.0–0.2 | 659 | 0.001 | 0.000 |
| 0.2–0.4 | 0 | n/a | n/a |
| 0.4–0.6 | 0 | n/a | n/a |
| 0.6–0.8 | 0 | n/a | n/a |
| 0.8–1.0 | 0 | n/a | n/a |

## Features from the first 72h, target alive at day 7 (pre-registered 6 Dec)

| | |
|---|---|
| pools with outcome | 898 (train 719, test 179), 0 alive |
| base rate alive (train) | 0.000 |
| Brier, base rate | 0.0000 |
| Brier, neighbours | 0.0000 |
| improvement (base − model) | 0.0000, 95% CI 0.0000 to 0.0000 |

**Degenerate target: only 0 of 898 pools were alive under the fixed rule.** With almost no positives a hold-out score cannot tell a good matcher from the base rate, so no claim is made either way. This is a finding about the target, not about the matcher: most new Solana pools stop trading within days.

Calibration (predicted share alive vs what happened):

| predicted | pools | mean predicted | actually alive |
|---|---|---|---|
| 0.0–0.2 | 179 | 0.000 | 0.000 |
| 0.2–0.4 | 0 | n/a | n/a |
| 0.4–0.6 | 0 | n/a | n/a |
| 0.6–0.8 | 0 | n/a | n/a |
| 0.8–1.0 | 0 | n/a | n/a |

## Exploratory: how much volume does the pool do on day 2?

Declared in `config/dejavu.yaml` before it was computed, after the binary targets had failed, so it is exploratory. Target: log10(1 + USD volume in hours 24-48), zeros included. Forecast: mean of the 30 nearest training neighbours. Skill = 1 - MSE(neighbours) / MSE(training mean); verdict rule fixed in advance: skill only if its 95% interval is entirely above 0.

| | |
|---|---|
| pools (train / test) | 3920 (3136 / 784) |
| share with zero volume in hours 24-48 | 0.904 |
| skill vs training mean | 0.2298, 95% CI 0.1092 to 0.3194 |
| Spearman rank correlation | 0.2196, 95% CI 0.1447 to 0.2875 |

**The matcher shows skill on this target** (interval entirely above zero).

Diagnostic, **not declared in advance** (added to check whether this is only volume persistence), same split:

| features used | skill | Spearman |
|---|---|---|
| all four | 0.230 | 0.220 |
| log volume only | 0.068 | 0.129 |
| without volume (return, drawdown, volume trend) | 0.161 | 0.251 |

## Out-of-time test: does it hold on pools created after the training cohort?

Declared in `config/dejavu.yaml` before any fresh pool was sampled.

waiting: 0 fresh pools have a day-2 outcome, 100 needed.

## Caveats

- One cohort (pools created 29 Nov–6 Dec 2026), one market regime; no out-of-time test is possible yet.
- No historical liquidity or holder data, so the features are price and volume only.
- Pools with no trades in the feature window have no features and are excluded, so the result applies to pools that traded at least once early on.
- The 48h/72h targets were chosen after the 7d result; they are not pre-registered predictions.
- Data provided by CoinGecko / GeckoTerminal.

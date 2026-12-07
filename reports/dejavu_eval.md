# Déjà Vu: hold-out evaluation

Generated 2026-12-07 11:05 UTC. Alive rule: `config/dejavu.yaml`, fixed before any outcome of that target was collected. The day-7 target was pre-registered on 6 December and turned out almost empty; the 48h and 72h targets were added on 7 December **after** seeing that result (declared in the config), and all three are reported. 30-day outcomes cannot mature before the deadline.

Method: seeded 80/20 split; each held-out pool is predicted by the share of its 30 nearest training neighbours that were alive (features standardised, volume log-transformed). Score: Brier score, lower is better, against always predicting the training base rate. The interval is a 95% bootstrap of the per-pool Brier difference.

## Features from the first 24h, target alive in hours 24-48 (added 7 Dec, after the 7d result)

| | |
|---|---|
| pools with outcome | 3373 (train 2699, test 674), 6 alive |
| base rate alive (train) | 0.002 |
| Brier, base rate | 0.0000 |
| Brier, neighbours | 0.0002 |
| improvement (base − model) | -0.0002, 95% CI -0.0002 to -0.0001 |

**Degenerate target: only 6 of 3373 pools were alive under the fixed rule.** With almost no positives a hold-out score cannot tell a good matcher from the base rate, so no claim is made either way. This is a finding about the target, not about the matcher: most new Solana pools stop trading within days.

Calibration (predicted share alive vs what happened):

| predicted | pools | mean predicted | actually alive |
|---|---|---|---|
| 0.0–0.2 | 674 | 0.002 | 0.000 |
| 0.2–0.4 | 0 | n/a | n/a |
| 0.4–0.6 | 0 | n/a | n/a |
| 0.6–0.8 | 0 | n/a | n/a |
| 0.8–1.0 | 0 | n/a | n/a |

## Features from the first 24h, target alive in hours 48-72 (added 7 Dec, after the 7d result)

| | |
|---|---|
| pools with outcome | 2823 (train 2259, test 564), 2 alive |
| base rate alive (train) | 0.000 |
| Brier, base rate | 0.0018 |
| Brier, neighbours | 0.0018 |
| improvement (base − model) | -0.0000, 95% CI -0.0000 to -0.0000 |

**Degenerate target: only 2 of 2823 pools were alive under the fixed rule.** With almost no positives a hold-out score cannot tell a good matcher from the base rate, so no claim is made either way. This is a finding about the target, not about the matcher: most new Solana pools stop trading within days.

Calibration (predicted share alive vs what happened):

| predicted | pools | mean predicted | actually alive |
|---|---|---|---|
| 0.0–0.2 | 564 | 0.000 | 0.002 |
| 0.2–0.4 | 0 | n/a | n/a |
| 0.4–0.6 | 0 | n/a | n/a |
| 0.6–0.8 | 0 | n/a | n/a |
| 0.8–1.0 | 0 | n/a | n/a |

## Features from the first 72h, target alive at day 7 (pre-registered 6 Dec)

| | |
|---|---|
| pools with outcome | 403 (train 323, test 80), 0 alive |
| base rate alive (train) | 0.000 |
| Brier, base rate | 0.0000 |
| Brier, neighbours | 0.0000 |
| improvement (base − model) | 0.0000, 95% CI 0.0000 to 0.0000 |

**Degenerate target: only 0 of 403 pools were alive under the fixed rule.** With almost no positives a hold-out score cannot tell a good matcher from the base rate, so no claim is made either way. This is a finding about the target, not about the matcher: most new Solana pools stop trading within days.

Calibration (predicted share alive vs what happened):

| predicted | pools | mean predicted | actually alive |
|---|---|---|---|
| 0.0–0.2 | 80 | 0.000 | 0.000 |
| 0.2–0.4 | 0 | n/a | n/a |
| 0.4–0.6 | 0 | n/a | n/a |
| 0.6–0.8 | 0 | n/a | n/a |
| 0.8–1.0 | 0 | n/a | n/a |

## Caveats

- One cohort (pools created 29 Nov–6 Dec 2026), one market regime; no out-of-time test is possible yet.
- No historical liquidity or holder data, so the features are price and volume only.
- Pools with no trades in the feature window have no features and are excluded, so the result applies to pools that traded at least once early on.
- The 48h/72h targets were chosen after the 7d result; they are not pre-registered predictions.
- Data provided by CoinGecko / GeckoTerminal.

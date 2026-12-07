# Déjà Vu: hold-out evaluation

Generated 2026-12-07 10:44 UTC. Target: pool still **alive at 7 days** (alive rule in `config/dejavu.yaml`, fixed before any outcome was collected). 30-day outcomes are not available yet, so 30d is not evaluated.

Method: seeded 80/20 split; each held-out pool is predicted by the share of its 30 nearest training neighbours that were alive (features standardised, volume log-transformed). Score: Brier score, lower is better, against always predicting the training base rate. The interval is a 95% bootstrap of the per-pool Brier difference.

## Features from the first 72h

| | |
|---|---|
| pools with outcome | 375 (train 300, test 75) |
| base rate alive at 7d (train) | 0.000 |
| Brier, base rate | 0.0000 |
| Brier, neighbours | 0.0000 |
| improvement (base − model) | 0.0000, 95% CI 0.0000 to 0.0000 |

**Degenerate target: only 0 of 375 pools were alive at 7 days under the fixed rule.** With almost no positives a hold-out score cannot tell a good matcher from the base rate, so no claim is made either way. This is a finding about the target, not about the matcher: most new Solana pools stop trading within days.

Calibration (predicted share alive vs what happened):

| predicted | pools | mean predicted | actually alive |
|---|---|---|---|
| 0.0–0.2 | 75 | 0.000 | 0.000 |
| 0.2–0.4 | 0 | n/a | n/a |
| 0.4–0.6 | 0 | n/a | n/a |
| 0.6–0.8 | 0 | n/a | n/a |
| 0.8–1.0 | 0 | n/a | n/a |

## Features from the first 24h

| | |
|---|---|
| pools with outcome | 374 (train 300, test 74) |
| base rate alive at 7d (train) | 0.000 |
| Brier, base rate | 0.0000 |
| Brier, neighbours | 0.0000 |
| improvement (base − model) | 0.0000, 95% CI 0.0000 to 0.0000 |

**Degenerate target: only 0 of 374 pools were alive at 7 days under the fixed rule.** With almost no positives a hold-out score cannot tell a good matcher from the base rate, so no claim is made either way. This is a finding about the target, not about the matcher: most new Solana pools stop trading within days.

Calibration (predicted share alive vs what happened):

| predicted | pools | mean predicted | actually alive |
|---|---|---|---|
| 0.0–0.2 | 74 | 0.000 | 0.000 |
| 0.2–0.4 | 0 | n/a | n/a |
| 0.4–0.6 | 0 | n/a | n/a |
| 0.6–0.8 | 0 | n/a | n/a |
| 0.8–1.0 | 0 | n/a | n/a |

## Caveats

- One cohort (pools created 29 Nov–6 Dec 2026), one market regime; no out-of-time test is possible yet.
- No historical liquidity or holder data, so the features are price and volume only.
- Pools with no trades in the feature window have no features and are excluded, so the result applies to pools that traded at least once early on.
- Data provided by CoinGecko / GeckoTerminal.

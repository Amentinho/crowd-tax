# Coin gems: could we have seen them coming? (exploratory)

Rules declared before computing: `config/gems.yaml`. 70 hourly readings of the top 1,000 Solana-ecosystem coins, 2026-12-08 to 2026-12-11. Prices ignore fees and slippage.

Each coin counts once per signal, when it first shows it. Outcome over the next 24 hours.

| Signal | Coins | Jumped 50%+ | Fell 50%+ | Typical change after 24h | Looks useful |
|---|---|---|---|---|---|
| Any coin (comparison) | 619 | 1% | 1% | +0.1% | - |
| Already up 50%+ in 24h | 22 | 14% | 9% | -4.3% | too few |
| Up 10-50% in 24h | 132 | 3% | 0% | -4.9% | no |
| Traded more than its market cap | 106 | 3% | 5% | -0.0% | too few |
| Market cap under $1M | 189 | 3% | 3% | +0.2% | no |
| Small and heavily traded | 86 | 3% | 6% | +0.0% | too few |
| Volume tripled in 6h | 76 | 3% | 4% | -0.8% | no |

## The two halves

| Signal | First half: coins, jumped, fell | Second half: coins, jumped, fell |
|---|---|---|
| Any coin (comparison) | 588, 1%, 1% | 31, 6%, 3% |
| Already up 50%+ in 24h | 11, 18%, 9% | 11, 9%, 9% |
| Up 10-50% in 24h | 95, 0%, 0% | 37, 11%, 0% |
| Traded more than its market cap | 93, 2%, 4% | 13, 8%, 8% |
| Market cap under $1M | 174, 1%, 2% | 15, 20%, 7% |
| Small and heavily traded | 77, 3%, 5% | 9, 11%, 11% |
| Volume tripled in 6h | 45, 2%, 2% | 31, 3%, 6% |

0 coins had no later reading (they left the top 1,000) and are not in the shares above.

## The biggest risers, and what they looked like when first seen

Picked afterwards, so this describes them and proves nothing.

| Coin | Rose to | Market cap then | 24h change then | Since its peak |
|---|---|---|---|---|
| PUNCH | 16.1x | $316,902 | +74% | -33.1% |
| CHOMIK | 3.3x | $68,460 | +579% | -28.5% |
| TWO | 3.2x | $684,510 | n/a | -55.2% |
| AU79 | 2.6x | $809,465 | +223% | -14.9% |
| PENGUIN | 2.4x | $295,636 | +20% | -14.0% |
| MINT | 2.3x | $52,999 | +123% | -34.6% |

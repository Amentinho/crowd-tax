# Trending lifecycle and gems (exploratory)

Rules declared before computing: `config/lifecycle.yaml`. Updated 2026-12-16T16:27:01Z.
256 pools whose arrival on the trending list we saw. A few days of one market; medians of price moves, before fees.

## all (256 pools, 218 have left the list)

| Window | n | Median | 95% interval | Share up |
|---|---|---|---|---|
| before 24h | 112 | +26.0% | +8.1% to +50.8% | 76% |
| before 6h | 193 | +0.9% | -1.6% to +6.8% | 52% |
| before 1h | 255 | +0.5% | -0.3% to +1.3% | 52% |
| after 1h | 255 | -0.9% | -1.8% to -0.0% | 41% |
| after 6h | 248 | -6.9% | -13.2% to -2.3% | 35% |
| after 24h | 230 | -37.0% | -48.7% to -23.9% | 26% |
| after 48h | 198 | -44.0% | -57.5% to -26.5% | 23% |
| exit 1h | 218 | -0.1% | -0.8% to +0.0% | 42% |
| exit 6h | 216 | -1.3% | -2.6% to -0.2% | 41% |
| exit 24h | 194 | -8.5% | -17.7% to -4.1% | 32% |

## new (160 pools, 132 have left the list)

| Window | n | Median | 95% interval | Share up |
|---|---|---|---|---|
| before 24h | 19 | +124.1% | +86.9% to +275.4% | 95% |
| before 6h | 99 | +2.9% | -9.5% to +12.5% | 54% |
| before 1h | 160 | +2.6% | +0.5% to +5.4% | 59% |
| after 1h | 160 | -0.9% | -6.5% to +0.8% | 44% |
| after 6h | 154 | -26.6% | -37.9% to -13.3% | 31% |
| after 24h | 139 | -68.3% | -77.2% to -62.8% | 17% |
| after 48h | 113 | -78.8% | -87.1% to -69.6% | 12% |
| exit 1h | 132 | -0.0% | -2.5% to +0.0% | 40% |
| exit 6h | 131 | -2.8% | -6.5% to +0.0% | 39% |
| exit 24h | 114 | -22.4% | -31.4% to -13.2% | 25% |

## between (17 pools, 17 have left the list)

| Window | n | Median | 95% interval | Share up |
|---|---|---|---|---|
| before 24h | 17 | +15.7% | -4.9% to +72.4% | 71% |
| before 6h | 17 | -5.1% | -16.4% to +13.4% | 41% |
| before 1h | 17 | -2.7% | -6.0% to +1.9% | 35% |
| after 1h | 17 | +1.3% | -3.4% to +7.4% | 53% |
| after 6h | 17 | -1.3% | -12.0% to +12.1% | 41% |
| after 24h | 16 | -6.7% | -28.7% to +6.9% | 31% |
| after 48h | 15 | -27.9% | -58.7% to +5.6% | 33% |
| exit 1h | 17 | -3.0% | -4.6% to +1.1% | 29% |
| exit 6h | 16 | +0.7% | -4.1% to +11.0% | 56% |
| exit 24h | 15 | -18.6% | -28.5% to +33.4% | 33% |

## established (79 pools, 69 have left the list)

| Window | n | Median | 95% interval | Share up |
|---|---|---|---|---|
| before 24h | 76 | +9.1% | +3.2% to +34.5% | 72% |
| before 6h | 77 | +0.2% | -1.0% to +13.3% | 52% |
| before 1h | 78 | -0.3% | -0.8% to +0.1% | 41% |
| after 1h | 78 | -1.0% | -1.8% to -0.2% | 32% |
| after 6h | 77 | -0.5% | -2.1% to +0.1% | 43% |
| after 24h | 75 | -1.6% | -5.0% to +0.9% | 41% |
| after 48h | 70 | -2.2% | -8.2% to -0.2% | 39% |
| exit 1h | 69 | +0.0% | -0.5% to +0.2% | 48% |
| exit 6h | 69 | -0.5% | -1.4% to +0.3% | 41% |
| exit 24h | 65 | -0.3% | -3.8% to +0.8% | 45% |

## Gems

45 of 207 pools with a full window reached the declared multiple; 20 gems are needed before comparing traits.

| Known at appearance (median) | Gems | Others |
|---|---|---|
| age_days | 0.34681712962962963 | 1.2880150462962963 |
| liquidity_usd | 35626.1404 | 54313.74085 |
| volume_24h_usd | 1013818.85699425 | 599327.885829697 |
| volume_per_liquidity | 29.187416956297017 | 12.405285967659474 |
| unique_traders_1h | 430.0 | 167.0 |
| buys_per_sell | 1.28501579659997 | 1.2540983606557377 |
| rank | 54 | 54.0 |
| change_prev_24h | 1.1180829420479985 | 0.10543174985798787 |

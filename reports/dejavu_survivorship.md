# Déjà Vu step 1: survivorship test

Run on 2026-12-06T17:44:22Z (UTC) against the CoinGecko Pro API (seed 20261206). Raw numbers: `dejavu_survivorship.json`. No outcomes were looked at.

**Method.** For each of the last 12 weeks, 4 random 15-minute creation-time windows (1 hour of coverage per week), paged to exhaustion with `GET /onchain/pools/megafilter?networks=solana&sort=pool_created_at_desc&pool_created_hour_min/max`. No window hit the page cap. "Low liquidity" = reserve under $100 or null.

| Week | Age (days) | Pools seen (1h of windows) | Pools per hour | Low-liquidity pools | Low-liquidity share |
| --- | --- | --- | --- | --- | --- |
| 1 | 0-7 | 1714 | 1714 | 479 | 28% |
| 2 | 7-14 | 61 | 61 | 11 | 18% |
| 3 | 14-21 | 32 | 32 | 7 | 22% |
| 4 | 21-28 | 15 | 15 | 1 | 7% |
| 5 | 28-35 | 22 | 22 | 6 | 27% |
| 6 | 35-42 | 17 | 17 | 4 | 24% |
| 7 | 42-49 | 13 | 13 | 1 | 8% |
| 8 | 49-56 | 12 | 12 | 0 | 0% |
| 9 | 56-63 | 12 | 12 | 3 | 25% |
| 10 | 63-70 | 9 | 9 | 0 | 0% |
| 11 | 70-77 | 10 | 10 | 0 | 0% |
| 12 | 77-84 | 12 | 12 | 1 | 8% |

**History check (pools created 30-90 days ago, first 72h of hourly OHLCV).**
- Low-liquidity pools: 12 of 15 had any candle (median 3 candles).
- Normal-liquidity pools: 38 of 40 had any candle (median 18.0 candles).

## Judgement

Dead pools are largely dropped, so a sample of old pools is survivors only.

- Pools returned per hour fall from about 1,700 (week 1) to about 60 (week 2), about 30 (week 3) and then sit at 9 to 22 for weeks 4 to 12. Solana does not create 100 times fewer pools after the first week; the megafilter stops returning pools once they go quiet.
- The low-liquidity share does not rise with age (28% in week 1, 0% to 27% afterwards), which it would if dead pools stayed in the record.
- Pools that do remain mostly have price history, but the near-zero-liquidity ones have only a few candles (median 3 against 18).
- Caveats: about 10 to 20 pools per old week, so the shares are rough. Weekly totals are extrapolated from one hour of windows per week.

Consequence: "still alive at 30 days" measured on pools created 30 to 90 days ago would be inflated, because the pools that died are mostly not there to be counted.

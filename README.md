# crowd-tax

An hourly recorder of what is **trending on Solana** according to CoinGecko and GeckoTerminal. It also records a **random control sample** of comparable pools that are not trending.

The goal is to measure, later, what happens to tokens after they trend. That cost is the "crowd tax": what an agent pays for buying what every other bot can see.

Built for the Superteam x CoinGecko Long Tail hackathon (AI Agents track, Solana).

**Data collection started on 4 December 2026.**

## What each run records

Each run writes one JSON file to `data/YYYY-MM-DD/HH.json` (UTC hour of the run). If a file for that hour already exists, the new one is saved as `HH-MMSS.json`, so no earlier file is ever overwritten.

| Key | Contents |
| --- | --- |
| `trending_pools` | Solana trending pools (`/onchain/networks/solana/trending_pools`), with `rank`: top 60 (3 pages) on `pro`, top 20 on `demo` |
| `trending_search_coins` | All coins from the global trending search (`/search/trending`) |
| `trending_coins_on_solana` | The trending-search coins that have a Solana contract address (taken from `/coins/list?include_platform=true`), with onchain token data and their most liquid pool (`/onchain/networks/solana/tokens/multi/...?include=top_pools`) |
| `top_gainers_losers` | Paid plan only: CoinGecko global top gainers and losers (1h and 24h, all coins), with `solana_address` where the coin has one |
| `megafilter_h1_trending` | Paid plan only: Solana pools from the megafilter sorted by 1h trending, page 1 |
| `control_pools` | A random sample of non-trending Solana pools, matched one-to-one with the trending pools on liquidity and age where possible |
| `control_sampling` | Which candidate pages were drawn, candidate counts, and the matching rule |
| `run` | Timestamps, plan, random seed, and every endpoint call with its HTTP status, attempt number, latency and error (if any) |

Each pool record has: pool address and name, DEX, base and quote token addresses, base token price (USD), 1h and 24h volume (USD), reserve/liquidity (USD), pool creation time, FDV, market cap, price change percentages, and 1h and 24h transaction counts.

### Control group

- **`pro` plan:** for each trending pool, the megafilter is queried for Solana pools with liquidity **and** age within 0.5x–2x, with at least one trade in 24h. One is drawn at random from a random result page (1–5, falling back to page 1). The sort is by creation time, not activity or trending.
- **Fallback, and the `demo` method:** candidates come from 2 random pages (1–10) of `new_pools` and 2 of top pools by 24h volume. The draw is random among those within 0.5x–2x on liquidity and age, then on liquidity only; otherwise the nearest pool on log(liquidity) and log(age) is taken (`match_log_distance`).
- Control pools must have at least one buy or sell in the last hour, so they are comparable in activity. Snapshots before this rule (`run.control_rule` 1, up to 6 December 2026) required one trade in 24h; 46% of their control pools did not trade in the following hour, so `grades/summary.json` reports them separately under `legacy_control_rule_1`.
- Pools on the trending lists (including the megafilter list), and pools whose base token is trending, are excluded.
- Each control pool records `match_quality`, `candidate_source` and the trending pool it was matched to.
- The random seed is stored in `run.random_seed`, so the page choice and draw can be reproduced from the same candidate data.

### Data integrity

- If an endpoint fails, the failure is recorded in `run.calls` and `run.failed_endpoints`, and the run continues.
- Values are stored exactly as the API returns them (numbers often come back as strings). Missing values stay `null`. Nothing is invented, interpolated or filled in.

### API budget

With no failures, a run makes about **31–51 calls on `pro`** (one or two megafilter queries per trending pool) and **8 on `demo`**. At one run per hour that is roughly 22,000–37,000 calls per 30-day month on `pro` and 5,800 on `demo`. Calls are retried up to 3 times on 429 or 5xx errors.

Two limits protect the monthly credit quota: a run stops after 80 calls (including retries), and on `pro` each run first reads `/key` and records nothing but a `run.skipped` note once the account has used 400,000 credits that month. Data files with `schema_version` 1 (4 December 2026 only) predate the gainers/losers and megafilter sections and used a different control method.

## Grading

After each recording, `grader/grade.py` grades every trending and control pool whose 1h, 6h or 24h horizon has passed.

- **Entry** is the base token price recorded in the snapshot. **Exit** is the close of the last 1-minute candle ending at or before snapshot time plus the horizon (pool OHLCV).
- A pool with no trades after the snapshot gets no return (`no_trades_after_entry`). Check these counts next to any median, because quiet pools are not in it.
- Results are in `grades/`. `grades/summary.json` holds medians and the share of negative returns, for all appearances and for first appearances (not trending in the previous 24h of recordings), plus the trending-minus-control difference per pair. Recording began on 4 December, so first appearances on that day may have been trending before.
- Prices ignore fees, slippage and price impact.
- Grading adds up to 120 calls per hourly run once all horizons are maturing (more while clearing a backlog, capped at 600).

Run the tests with `python -m unittest discover tests`.

## How it runs

The GitHub Actions workflow `.github/workflows/record.yml` runs `recorder/record.py` and commits the new data file.

- The workflow only has a `workflow_dispatch` trigger. An external cron (cron-job.org) calls it every hour through the GitHub API.
- A `concurrency` group makes sure two runs never overlap. A second run queues until the first one finishes.
- The API key comes from the repository secret `COINGECKO_API_KEY`. It is sent only as a request header and is never logged or written to a file.
- The repository variable `COINGECKO_PLAN` picks the API: `demo` (the default, `api.coingecko.com`) or `pro` (`pro-api.coingecko.com`, for paid keys such as Analyst). Change it with `gh variable set COINGECKO_PLAN --body demo` (or `pro`). Each data file records the plan and base URL it used in `run.plan` and `run.base_url`.

To trigger a run by hand:

```bash
gh workflow run record.yml
```

## Run locally

Requirements: Python 3.11 and `requests`.

```bash
pip install requests
cp .env.example .env        # then put your Demo key in .env (git-ignored)
set -a; source .env; set +a
python recorder/record.py
```

Set `COINGECKO_PLAN=pro` in `.env` if your key is a paid one. Without a key, the script falls back to CoinGecko's keyless API. The onchain endpoints reject keyless calls with HTTP 401, and those failures are recorded in the output file.

## Roadmap

Planned: an MCP tool and a scoreboard.

## Attribution

Data provided by [CoinGecko](https://www.coingecko.com).
On-chain data provided by [GeckoTerminal](https://www.geckoterminal.com).

This project follows the [CoinGecko attribution guide](https://brand.coingecko.com/resources/attribution-guide). Every data file also carries an `attribution` field.

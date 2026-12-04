# crowd-tax

An hourly recorder of what is **trending on Solana** according to CoinGecko and GeckoTerminal. It also records a **random control sample** of comparable pools that are not trending.

The goal is to measure, later, what happens to tokens after they trend. That cost is the "crowd tax": what an agent pays for buying what every other bot can see.

Built for the Superteam x CoinGecko Long Tail hackathon (AI Agents track, Solana).

**Data collection started on 4 December 2026.**

## What each run records

Each run writes one JSON file to `data/YYYY-MM-DD/HH.json` (UTC hour of the run). If a file for that hour already exists, the new one is saved as `HH-MMSS.json`, so no earlier file is ever overwritten.

| Key | Contents |
| --- | --- |
| `trending_pools` | Solana trending pools (`/onchain/networks/solana/trending_pools`, page 1), with `rank` |
| `trending_search_coins` | All coins from the global trending search (`/search/trending`) |
| `trending_coins_on_solana` | The trending-search coins that have a Solana contract address (taken from `/coins/list?include_platform=true`), with onchain token data and their most liquid pool (`/onchain/networks/solana/tokens/multi/...?include=top_pools`) |
| `control_pools` | A random sample of non-trending Solana pools, matched one-to-one with the trending pools on liquidity and age where possible |
| `control_sampling` | Which candidate pages were drawn, candidate counts, and the matching rule |
| `run` | Timestamps, plan, random seed, and every endpoint call with its HTTP status, attempt number, latency and error (if any) |

Each pool record has: pool address and name, DEX, base and quote token addresses, base token price (USD), 1h and 24h volume (USD), reserve/liquidity (USD), pool creation time, FDV, market cap, price change percentages, and 1h and 24h transaction counts.

### Control group

- Candidates come from random pages (1–10) of Solana `new_pools`, top pools sorted by 24h volume, and top pools sorted by 24h transaction count. On the `pro` plan that is 3 + 4 + 3 pages (up to about 200 pools). On `demo` it is 2 + 2 pages (new pools and top by volume), to stay within the free credit budget. The pages drawn are stored in `control_sampling.candidate_pages`.
- Pools that are trending, and pools whose base token is a trending token, are excluded.
- For each trending pool, one candidate is drawn at random from those within 0.5x–2x of its liquidity **and** age. If there is none, the draw is made from those within 0.5x–2x of its liquidity only. If there is still none, the closest remaining pool is taken: the one with the smallest distance on log(liquidity) and log(age), stored as `match_log_distance`. Each control pool records `match_quality` (`liquidity_and_age`, `liquidity_only` or `nearest`) and the trending pool it was matched to. Analyses can filter out weak matches by `match_quality` or `match_log_distance`.
- The random seed is stored in `run.random_seed`, so the page choice and draw can be reproduced from the same candidate data.

### Data integrity

- If an endpoint fails, the failure is recorded in `run.calls` and `run.failed_endpoints`, and the run continues.
- Values are stored exactly as the API returns them (numbers often come back as strings). Missing values stay `null`. Nothing is invented, interpolated or filled in.

### API budget

The recorder only calls endpoints that are available on the free CoinGecko **Demo** plan, so it works with a Demo key or a paid key. With no failures, a run makes **14 calls on `pro`**, about 10,100 per 30-day month at one run per hour. On **`demo`** it makes **8 calls**, about 5,800 per month. Calls are retried up to 3 times on 429 or 5xx errors.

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

Planned additions:

- Top gainers and losers
- The pools megafilter (needs the Analyst plan)
- Outcome grading, an MCP tool and a scoreboard

## Attribution

Data provided by [CoinGecko](https://www.coingecko.com).
On-chain data provided by [GeckoTerminal](https://www.geckoterminal.com).

This project follows the [CoinGecko attribution guide](https://brand.coingecko.com/resources/attribution-guide). Every data file also carries an `attribution` field.

# crowd-tax

**Before you chase a Solana pool: can you still get out tomorrow, and has anyone measured what happens next?** In our random sample about 9 in 10 new pools did not trade at all on their second day (busy pools do far better).

**Demo video (under 3 minutes):** https://youtu.be/_OCCHfSdHV4

## Try it (2 minutes, nothing to install)

1. Open **https://crowd-tax.vercel.app** and click one of the example pools: you get a verdict, the warnings in plain words, and how pools that started like it did.
2. Lower on the same page, paste any Solana wallet under **Check what you already hold**, or press **Try an example public wallet** (read only, nothing to sign).
3. Optional: with a devnet wallet, press **Record this check on Solana devnet**.
4. See an agent's buy [**refused by our program on chain**](https://explorer.solana.com/tx/2BpRdi1km8TvqzVCYphTxmG3mboMGEk56TFcBtE6Mch5Le7odrgQpxhGy1HK21z3rvYYFRsu7AbzyTvhr6fuDMoe?cluster=devnet) (log line `guard: refused with code 1`).
5. Read the **live scoreboard**, rebuilt every hour: https://amentinho.github.io/crowd-tax/ and press a **Verify** button there.
6. From code: `curl "https://crowd-tax.vercel.app/api/check?address=<pool or token>"`. Agents can pay per check at `/api/paid`.

## What is in it

| Part | What it does | Where |
|---|---|---|
| Recorder | Hourly snapshot of Solana trending pools plus a matched control pool for each, then graded | `recorder/`, `grader/` |
| Check | One answer from live CoinGecko data, our dataset and look-alike pools; says when it cannot tell | `agent/check.py`, `web/`, `api/`, MCP `agent/mcp_server.py` |
| Wallet check (mainnet, read only) | Per holding: freeze, mint and Token-2022 powers read from Solana; trading and holder concentration from CoinGecko; a live Jupiter selling quote | `webapp/wallet.py`, `/api/wallet`, MCP `check_wallet` |
| On Solana (devnet) | Pay per check, a guard program that rejects a buy on CAUTION, decisions anchored for verification | `program/`, `agent/buyer.py`, `agent/onchain.py` |
| Studies | Rules written down before computing; failures reported | `config/`, `reports/` |

Built for the Superteam x CoinGecko Long Tail hackathon, **AI Agents** track, from scratch from 4 December 2026. Data collection started the same day and runs on GitHub Actions.

| Check a pool | Check a wallet |
|---|---|
| ![A pool check showing Caution and 30 look-alike pools](docs/img/check.jpg) | ![A wallet check showing tokens that cannot be sold](docs/img/wallet.jpg) |
| **Scoreboard** | **Token monitor** |
| ![Scoreboard comparing trending pools with control pools](docs/img/scoreboard.jpg) | ![Token monitor listing Solana coins with warnings](docs/img/token-monitor.jpg) |

Screenshots from 8 December 2026; the live pages change every hour.

## Wallet check: what could stop you getting out

`curl "https://crowd-tax.vercel.app/api/wallet?address=<wallet>"`

It reports facts about now, not a verdict on a token, and its limits matter:

- Every fungible token is checked, 10 priced ones per request (`next_offset` gives the rest), up to 600 per wallet. NFTs are not checked.
- What selling would pay is a live Jupiter quote for the whole holding, so it moves with the market. If Jupiter does not answer, it is a rough estimate from CoinGecko pool liquidity, and says so.
- Large legitimate tokens (USDC, for one) can be frozen and minted. The warning says what is possible, not that anyone will; for regulated stablecoins, and for the tokenized stocks CoinGecko lists as xStocks (`config/xstocks.json`), it is shown as a note. Other issuers of tokenized assets are not on that list yet.
- The 10 largest accounts can include exchanges and liquidity pools.
- The thresholds (50% held by the top 10, 5% selling cost, $1,000 daily volume) are our own choice and have not been tested against later losses.
- No warning does not mean safe.

## The agent

Two parts, both grounded in the dataset. Neither makes a claim without data behind it.

**1. MCP tools for an AI agent** (`agent/mcp_server.py`, standard library only)

| Tool | What it does |
| --- | --- |
| `check_before_chase` | **Start here.** One answer from both halves: the live Crowd Tax check plus Déjà Vu look-alikes. Returns `CAUTION`, `NO_RED_FLAGS` or `NO_EVIDENCE` with reasons and sources. Any caution signal wins (sentinel says AVOID, thin liquidity, very new pool, already up 100% in 24h, or under 35% of look-alikes still alive at 7d). Never says "buy"; says "not enough evidence" when that is the truth. |
| `assess_token` | Give it a Solana token or pool address. It reads live CoinGecko data, checks whether the pool is on the trending list right now, adds flags (thin liquidity, very new pool, already up a lot), and compares with what happened to earlier trending pools versus controls. Every figure carries a source tag (`live:N` with the endpoint and time, or `dataset` with the sample size). If the pool isn't trending, it says the evidence doesn't apply. With too little data it says so. |
| `check_wallet` | Every token a mainnet wallet holds and what could stop it getting out (needs `requests`). |
| `crowd_tax_evidence` | The measured difference at 1h, 6h and 24h with sample size and 95% interval, optionally by rank bucket. |
| `sentinel_log` | The sentinel's recent decisions, the evidence behind each, and its accuracy so far. |

Add to Claude Code:

```bash
claude mcp add crowd-tax -e COINGECKO_API_KEY=your-key -e COINGECKO_PLAN=pro -- python agent/mcp_server.py
```

Or from the command line: `python agent/cli.py assess <address>`. The `assess` GitHub workflow does the same from the Actions tab.

**2. The sentinel** (`agent/sentinel.py`, runs every hour after recording)

For every pool that newly appears on the trending list it decides, using only pairs that had matured when the snapshot was taken:

- `AVOID`: in this rank bucket, trending pools underperformed their controls by at least 2 points over 24h, with a 95% interval below zero
- `MOMENTUM_OK`: the opposite
- `NEUTRAL`: enough evidence, no clear difference
- `ABSTAIN`: fewer than 15 matured pairs, so no claim is made

Each decision is written once to `decisions/` and later scored against the 24h outcome. Decisions on snapshots that existed before the sentinel was first run are marked `backfilled`. They follow the same no-look-ahead rule but were not made live, and the scoreboard reports them separately. The decision rule is plain statistics, not a language model: the language model is the agent that calls the MCP tools.

## Public checker and Solana Blink

`web/` is one page: paste a pool or token address and get the same answer as `check_before_chase`. `api/check.py` serves it, and `api/action.py` is a [Solana Action](https://solana.com/docs/advanced/actions): it runs the check and returns an unsigned **devnet** transaction holding one memo (pool, time, stance) for the visitor's own wallet to sign. No funds move beyond the devnet fee, and nothing is signed on the server. Live at **https://crowd-tax.vercel.app**; its record button signs that same transaction with any Wallet Standard wallet, so it does not depend on a third-party Blink viewer.

Deploy: import the repository into Vercel and set one secret, `COINGECKO_API_KEY` (a paid key; for a demo key also set `COINGECKO_PLAN=demo`, with Déjà Vu then unavailable). Run locally with `pip install -r requirements.txt`, then `python webapp/dev.py`. Because the endpoints are public, they stop once the account has used 300,000 calls in the month (the recorder stops at 400,000), refuse if usage cannot be read, cache answers for 5 minutes and rate limit each instance.

### Agents pay per check, and the chain enforces the answer

All on **Solana devnet**; test SOL with no value.

- **Pay per check** (`api/paid.py`): `GET /api/paid?address=...` answers `402` with a price and a memo. The agent sends that transfer, repeats the request with `X-Payment: <signature>`, and gets the full evidence. In the style of HTTP 402, not the full x402 specification. The server holds no key. A payment covers one address for 10 minutes and could be reused within that time for the same address.
- **Guard program** (`program/`): a publisher writes a verdict per pool to its own program address. A `Guard` instruction placed in front of a swap makes the whole transaction fail on CAUTION, or on a missing or stale verdict. Built and tested by `.github/workflows/program.yml`.
- **Deployed:** program `3ikq7bktHGPBhWs7bzaYAg8Gjs7s8rdctTuS1FdzHqoM` on devnet. First run, 8 December: a [buy refused by the program](https://explorer.solana.com/tx/2BpRdi1km8TvqzVCYphTxmG3mboMGEk56TFcBtE6Mch5Le7odrgQpxhGy1HK21z3rvYYFRsu7AbzyTvhr6fuDMoe?cluster=devnet).
- **The agent** (`agent/buyer.py`, rules in `config/buyer.yaml`): pays, publishes, then enters through the guard, so a refusal is visible on chain. It is separate from the frozen paper agent. The service, publisher and counterparty are all ours, so this demonstrates the mechanism, not an independent market.

### Does the guard refuse worse pools? Not shown

Declared in [`config/guard_test.yaml`](config/guard_test.yaml) on 10 December, before any pool in it was checked: pools the agent allows or refuses until 14 December 00:00 UTC, compared by their return one hour later. It is read once, at 03:00 UTC that day, and published whatever it says in [`docs/guard_test.json`](docs/guard_test.json) (`dejavu/guard_test.py`).

**Result, read on 14 December: does not hold.** One hour later the median was -0.2% for 30 allowed pools and -0.7% for 81 refused pools. Allowed did 0.5 points better, with a 95% interval from -0.7 to +2.9 points, which includes zero. The guard enforces a verdict on chain; this test does not show that the verdict picks better pools over one hour.

The earlier checks that prompted it do not count. On those (26 allowed, 46 refused), allowed pools did about 8 points better at the median, with a 95% interval from -0.1 to +19 points: suggestive, not proven.

## Token monitor and trending predictor

**https://amentinho.github.io/crowd-tax/tokens.html** (agents: `tokens.json`), rebuilt hourly: the most traded Solana-ecosystem coins with ticker, fixed warning KPIs and trending status. They are measurements; none means buy. A fixed-rule predictor guesses which coins may reach the trending list and is scored forward against the base rate (`config/predictor.yaml`, committed before its first prediction; `predictions/`).

## Coins and the trending list

`dejavu/coin_study.py` compares every coin that arrives on CoinGecko's search trending list with a similar-sized Solana coin that never trended, over the same hours, including "if you had known beforehand" windows (`config/coins.yaml`, committed before computing; `reports/coins.md`). `dejavu/coin_watch.py` records the 1,000 most active Solana-ecosystem coins every hour.

**Can gems be seen coming?** A first look at coins that jumped 50% or more in a day, with signals declared in advance (`config/gems.yaml`): none of them passed, and the one that raised the odds most also raised the odds of a crash. Results in [`reports/gems.md`](reports/gems.md).

## Before, during and after trending

`dejavu/lifecycle.py` follows every pool whose arrival on the trending list we saw: its price before it arrived, after, and after it left, split into new and established pools, plus a "gem" comparison (price doubled within 48 hours). Rules are in `config/lifecycle.yaml`, committed before the first computation; results are in `reports/lifecycle.md` and on the scoreboard, updated daily. Exploratory, a few days of data.

## Déjà Vu: what happened to pools that started like this one?

Given a Solana pool at least 24 hours old, `dejavu(pool_address)` (`dejavu/match.py`) finds the past pools whose first 24h or 72h looked most alike and reports what happened to them.

- **Features** (from hourly candles): price return, maximum drawdown, total volume in USD (log-transformed), and volume trend (second half against first half). Liquidity is not used: CoinGecko has no historical pool liquidity.
- **Matching:** standardise, take the 30 nearest neighbours, return the share still alive at 7 days, the median and quartiles of their 7d price change, the neighbour list with links and the sample size.
- **"Not enough evidence"** is returned for a pool under 24h old, a pool with no early trades, fewer than 15 good neighbours, or a dataset under 300 matured pools.
- **Alive** means: in the 24 hours ending at day 7, the pool traded at least $1,000 **and** at least 20% of its average daily volume in its first 72h. It is a volume rule because historical liquidity cannot be obtained. The thresholds are in `config/dejavu.yaml`, were committed on 6 December before any outcome was collected, and are never tuned.

**Sampling rule (and why).** CoinGecko's pool list is complete only for pools up to 7 days old; older pools returned by the same query are survivors, so a look-alike dataset built from them would only contain winners. Instead the dataset is a **forward cohort**: for each of the 168 hours before 6 December 18:13 UTC, one random 15-minute window of pool creations is listed in full and 25 pools are sampled uniformly (seed 20261206), 4,200 pools in all. Their outcomes are collected as they reach 7 days (daily job `dejavu-daily.yml`). Data: `data/dejavu/` (`cohort.jsonl.gz`, `pools.jsonl.gz`, manifests). Pools that never traded have no features and are excluded.

**Evaluation and the result so far.** A seeded 20% hold-out; each held-out pool is predicted from its neighbours among the other 80%; the Brier score is compared with always predicting the overall base rate, with a bootstrap interval. `reports/dejavu_eval.md` is regenerated daily and states plainly when the matcher does not beat the base rate.

The pre-registered target (alive at day 7) turned out almost empty: of the first 403 pools that reached 7 days, none were alive. Two shorter targets (alive in hours 24-48 and 48-72, predicted from the first 24h) were added on 7 December **after** that result and are disclosed as such in `config/dejavu.yaml`. They are nearly empty too: 6 of 3,373 pools and 2 of 2,823. Under the fixed rule, almost every new Solana pool has stopped trading within a day, so with so few survivors no hold-out score can tell the matcher from the base rate, and the report says so instead of claiming a result. The finding is the survival curve itself. For the same reason `check_before_chase` shows Déjà Vu figures as information only and lets them raise CAUTION only for a target that has beaten the base rate on hold-out; none has.

**One exploratory result** (figures as of 7 December; the daily run re-evaluates on more data, and the scoreboard shows the current ones, which have moved lower). After the binary targets failed, a continuous target was declared in the config (commit `b97fc1b`, before it was computed): the USD volume a pool trades in hours 24-48, forecast from the 30 nearest look-alikes on a hold-out of 674 pools. 91% of pools trade nothing on day 2. The look-alike forecast has skill 0.29 over predicting the training mean (95% interval 0.07 to 0.45) and a Spearman correlation of 0.27, so by the rule fixed in advance it shows skill. It is not only volume persistence: a volume-only forecast has skill 0.03, while the return, drawdown and volume-trend features alone reach 0.21 (that diagnostic was added afterwards and is labelled so). It is exploratory because it was chosen after seeing the failures, from one cohort in one week, and it forecasts how much a pool will trade, not whether to buy it. `check_before_chase` shows it as information only.

**Exit risk and the out-of-time test.** The useful question for a buyer is whether they will be able to get out. Exit risk is the number of a pool's 30 look-alikes that traded nothing in hours 24-48. It is shown only while a pool is 24-48 hours old (trending pools of that age, plus the highest-volume pools created in that window) and inside `check_before_chase`. To find out whether it is real, fresh pools created after the training cohort are sampled every day (`dejavu/fresh.py`) and scored against the frozen 6 December neighbours; the test was declared in `config/dejavu.yaml` before any fresh pool was sampled, and its result is reported whatever it shows. Until it held, exit risk was information only. **Result (9 December): it held** on fresh pools, and again on 1,250 of them on 10 December, so it now counts towards the answer.

**A flaw we found on 8 December.** Until then exit risk, and the day-2 volume forecast behind it, were also computed for pools far older than two days, where they describe a period already over (a seven-month-old pool with $12M of daily volume was shown 20 of 30 look-alikes dead). The display is fixed. The paper agent's policy is frozen and its hash is on chain, so it was not changed: its day-2 filter still runs on older pools. Up to the fix, all 7 of its `dejavu_dies_early` skips and 2 of its entries rested on that filter for pools older than 48 hours, so they say nothing about whether the filter works.

**Verify it yourself.** The scoreboard has a button per anchored batch that recomputes the decisions' SHA-256 in your browser and compares it with the Memo read directly from Solana devnet.

**Known limits.** No holder history. The neighbours come from one cohort in one market week. Early volume only, no liquidity. Possible survivorship bias remains in who has candles at all. Look-alikes describe the past, not a forecast. Data provided by [CoinGecko](https://www.coingecko.com) / [GeckoTerminal](https://www.geckoterminal.com).

## Paper-trading agent and the on-chain log

The first half of the project measures; this half **acts, on paper**. `agent/paper.py` runs every hour after the sentinel. For each pool that newly appears on the trending list it decides ENTER or SKIP with a fixed policy (`config/paper.yaml`, committed on 7 December before the agent made its first decision, never tuned):

1. SKIP if liquidity is under $50,000 (`thin_liquidity`), the pool is under 24h old (`very_new`), or it is already up more than 100% in 24h (`already_pumped`);
2. SKIP if the sentinel says AVOID;
3. SKIP if at least half of its 30 Déjà Vu look-alikes traded nothing in hours 24-48 (`dejavu_dies_early`; if no look-alike evidence is available there is no filter, and the log says so);
4. otherwise ENTER.

Each ENTER is a $100 paper position, scored at 1h, 6h and 24h exits (the scoreboard headline is the 1h exit, for hourly feedback), net of a flat 1% round-trip cost that stands in for fees and slippage (an assumption, not a measurement). Positions with no trade after entry cannot be exited: they are counted as **stuck**, never dropped. `agent/paper_ledger.py` scores every decision against the graded outcomes at 1h, 6h and 24h and compares three groups: ALL (buy everything that newly trends), ENTER (what the agent bought) and SKIP (what it avoided). The agent only earns its place if ENTER beats ALL. The scoreboard shows the table, the recent decisions and the reasons. The agent never holds a wallet, signs a swap or places an order.

**Anchored on Solana devnet.** Every hourly batch of paper decisions is hashed (SHA-256 of the canonical decision lines) and written to Solana devnet in one Memo transaction (`agent/onchain.py`), signed by the project's devnet key. The transaction's block time proves the decisions existed before their outcomes. `python agent/onchain.py verify` recomputes each hash from `decisions/` and compares it with the memo stored on chain. The policy file is anchored first. A batch that is more than 3 hours old when the key is available is skipped, never backdated. The only thing the key can move is devnet test SOL for transaction fees (5,000 lamports each). The key is read from the secret `SOLANA_DEVNET_KEY` and is never printed or written to a file.

### Devnet settlement: a wallet balance you can check

To make the paper agent visible on Solana, every ENTER is also a real **Solana devnet** transaction (`agent/settle.py`, rules in `config/settlement.yaml`, committed before the first settled trade): the agent wallet sends 0.05 SOL to a vault wallet with a Memo naming the decision, pool and entry price. One hour later, once the pool's return has been graded, the vault sends back 0.05 SOL x (1 + return - 1% cost), never below zero, with a Memo naming the return. A pool with no trade after entry cannot be exited and is written off (nothing returned). The agent wallet balance on the Solana explorer is therefore its start balance plus the strategy's paper profit or loss, in test SOL.

What this is not: a market. The prices are real mainnet pool prices from the graded dataset, but the counterparty is our own vault, so a gain here does not prove the strategy would have made money, and it ignores real slippage. Devnet SOL has no value, and the code refuses to sign on any other cluster. Before a transaction is sent it checks the chain for the same memo, so a failed run cannot pay twice.

## How CoinGecko API is used

The whole product is CoinGecko data. Plan: Analyst (hackathon access); a Demo key also works with fewer features.

| Endpoint | Used for |
| --- | --- |
| `/onchain/networks/solana/trending_pools` | the trending list (top 60, 3 pages) with rank |
| `/search/trending`, `/coins/list?include_platform=true` | trending coins that have a Solana address |
| `/onchain/networks/solana/tokens/multi/{addresses}` | token and top-pool data for those coins |
| `/coins/top_gainers_losers` | gainers and losers at 1h and 24h, tagged with Solana addresses |
| `/onchain/pools/megafilter` | a 1h-trending list, and the control pools: for each trending pool, Solana pools within 0.5x to 2x of its liquidity and age that traded in the last hour |
| `/onchain/networks/solana/new_pools`, `/pools` | fallback control candidates |
| `/onchain/networks/solana/pools/{pool}/ohlcv/minute` | grading: the price 1h, 6h and 24h later |
| `/onchain/networks/solana/tokens/{address}/pools`, `/pools/{address}` | the live check in `assess_token` |
| `/onchain/pools/megafilter` (cohort), `/onchain/networks/solana/pools/{pool}/ohlcv/hour` | Déjà Vu cohort and hourly candles |
| `/onchain/networks/solana/tokens/multi/{addresses}`, `/tokens/{address}/info`, `/tokens/{address}/pools` | wallet check: price and trading of every holding, holder concentration, and pools for a selling estimate when no quote is available |
| `/coins/markets?category=solana-ecosystem` | the token monitor, predictor and coin study (top 1,000 Solana coins, hourly) |
| `/coins/{id}/market_chart` | coin prices around their time on the trending list |
| `/key` | budget guard (usage only, never written to the data files) |

Data is attributed wherever it is shown: the scoreboard footer, this README, and an `attribution` field in every data file, following the [CoinGecko attribution guide](https://brand.coingecko.com/resources/attribution-guide).

## How Solana is used

All data is Solana on-chain activity (pools, prices, liquidity and trades on Solana DEXes, as indexed by GeckoTerminal). The wallet check reads **mainnet**, signing nothing: token accounts, freeze and mint authorities and Token-2022 extensions, with a Jupiter quote for selling. Everything that writes is on **devnet** only: a guard program that rejects a buy on CAUTION, payment per check, an agent that uses both and settles on chain, decisions anchored with the Memo program, and wallet signing from the checker. Nothing swaps real tokens or moves real funds.

## What is recorded

One file per run: `data/YYYY-MM-DD/HH.json` (UTC; a second run in the same hour becomes `HH-MMSS.json`).

| Key | Contents |
| --- | --- |
| `trending_pools` | top 60 Solana trending pools with `rank`: price, 1h and 24h volume, liquidity, creation time, FDV, market cap |
| `trending_search_coins`, `trending_coins_on_solana` | global trending coins, and those with a Solana address plus on-chain data |
| `top_gainers_losers`, `megafilter_h1_trending` | gainers and losers (1h, 24h); megafilter 1h-trending list |
| `control_pools` | one matched control per trending pool, with `match_quality` and the pool it was matched to |
| `control_sampling`, `run` | sampling method, random seed, every endpoint call with its HTTP status |

If an endpoint fails the failure is recorded and the run continues. Values are stored as returned; missing values stay `null`. Nothing is invented or filled in.

### Controls

For each trending pool, the megafilter is queried for Solana pools with liquidity **and** age within 0.5x to 2x, with at least one buy or sell in the last hour (`run.control_rule` 2). One is drawn at random from a random result page, sorted by creation time, not by activity. Pools on the trending lists and pools of trending tokens are excluded. The fallback (and the Demo-plan method) draws from random pages of new pools and top pools, then takes the nearest pool by log-distance (`match_log_distance`).

Snapshots before 6 December 17:00 UTC used a weaker rule (one trade in 24h): 46% of their controls did not trade in the following hour. They are graded, but reported separately as legacy.

### Grading

`grader/grade.py` grades every trending and control pool at 1h, 6h and 24h:

- **Entry**: the base token price recorded in the snapshot. **Exit**: the close of the last 1-minute candle ending at or before the horizon.
- A pool with no trades after the snapshot has no return (`no_trades_after_entry`), and the count is reported next to each median.
- Prices ignore fees, slippage and price impact.
- Only the first time a pool trends in 24h counts as an independent observation. The scoreboard shows "all appearances" too, but their intervals are too narrow because one pool is counted again each hour it stays trending.

## Run it yourself

Requirements: Python 3.9 or newer (the workflows use 3.11) and `requests`. The commands below write new files under `data/` and `grades/` in your copy and use a few hundred CoinGecko calls.

```bash
pip install requests
cp .env.example .env          # put your CoinGecko key in .env (git-ignored)
set -a; source .env; set +a
python recorder/record.py     # one snapshot
python grader/grade.py        # grade matured horizons
python agent/sentinel.py      # decisions
python scoreboard/build.py    # docs/data.json for the scoreboard
python -m unittest discover tests
```

Open `docs/index.html` through any static server, for example `cd docs && python -m http.server`.

### On GitHub Actions

`.github/workflows/record.yml` records, grades, runs the sentinel, rebuilds the scoreboard data and commits. It only has a `workflow_dispatch` trigger: an external cron (cron-job.org) calls the GitHub API every hour. A concurrency group queues runs, and each run checks out the latest `main`. Secret `COINGECKO_API_KEY`; variable `COINGECKO_PLAN` (`demo` or `pro`). Keys are only ever sent as request headers and are never logged or written to a file.

### API budget

A run makes about 100 calls and grading about 120 (more while clearing a backlog). That is roughly 5,000 calls a day against a 500,000 monthly allowance. Two guards keep it safe: a run stops after 220 calls (grading after 600), and every run first reads `/key` and records nothing once the account has used 400,000 credits that month.

## Scoreboard

`docs/index.html` is a static page that reads `docs/data.json` (rebuilt every hour): the headline crowd tax, the table by horizon and rank bucket, the distribution of differences, the sentinel's decisions and accuracy, and collection health. It is served with GitHub Pages from the `main` branch, folder `/docs`.

## Limitations

- The study is short: it started on 4 December and the hackathon ends before most horizons give large samples. Intervals are reported so a thin result looks thin.
- Returns are mid-price changes and ignore costs, so a real buyer would do worse.
- Pools that stop trading have no return and are counted, not hidden.
- Four hourly snapshots (about 19:00-22:00 UTC on 6 December) were lost when a build error stopped the recorder from pushing; trending lists cannot be recorded after the fact, so the gap is permanent and shows on the scoreboard as 63 of 67 hours covered. A watchdog now raises an alert if recording stalls.
- CoinGecko's trending ranking is its own, and a pool that is on it may already be moving.

## What was built when

Everything in this repository was written from 4 December 2026, during the hackathon.

## Attribution

Data provided by [CoinGecko](https://www.coingecko.com). On-chain data provided by [GeckoTerminal](https://www.geckoterminal.com).

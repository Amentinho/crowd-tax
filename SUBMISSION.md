# Superteam Earn submission form

Track: AI Agents. Submit this project to this track only: the hackathon rules allow one track per project, even though the form's generic note says there is no limit.

Copy each answer into the matching field. Figures are as of 13 December, 11:00 UTC.

## Link to Your Submission

    https://crowd-tax.vercel.app

## Tweet Link

    [your post on X, optional]

## Public GitHub repository

    https://github.com/Amentinho/crowd-tax

## Demo video

    https://youtu.be/_OCCHfSdHV4

## Project name and one-line pitch

crowd-tax: an agent that checks a Solana pool before buying it, pays for the check in SOL, and lets a Solana program reject the buy on a caution verdict.

## What role does Coingecko API play in your project?

CoinGecko is the product's market data: every verdict is built on it.

- Trending pools and coins, recorded hourly since 4 December.
- Megafilter, to pick a matched control pool for each trending pool (similar liquidity and age) and to draw a random cohort of new pools.
- OHLCV, to grade what each pool did afterwards and to find past pools whose first day looked alike.
- Token info and token pools, for the wallet check: holder concentration, price and trading for each holding.
- Coin markets for the top 1,000 Solana coins, for a token monitor and studies around trending.
- The key endpoint, to stop the public service before it exceeds the plan.

Study rules are committed before computing. Findings from nine days: a day after first trending, pools did 3.0 points worse than similar pools that were not trending (210 pools, 95% interval 0.7 to 5.7). A warning based on look-alike pools held on 2,625 pools it had not seen, a modest improvement. Predicting which coins will trend did no better than chance.

## How does your project use Solana?

- A program on devnet (3ikq7bktHGPBhWs7bzaYAg8Gjs7s8rdctTuS1FdzHqoM): a publisher writes a verdict per pool, and a guard instruction placed before a swap fails the transaction on CAUTION or on a missing or stale verdict.
- Pay per check: the agent gets "payment required", pays in SOL and receives the evidence.
- The agent then buys through the guard. So far it has paid for 161 checks, gone on to buy 57 times and been refused 104 times.
- Its paper agent's decisions are hashed into Memo transactions, which anyone can verify in the browser.
- The wallet check reads mainnet, signing nothing: holdings, freeze and mint authorities, and Token-2022 powers.
- Visitors can record a check by signing with their own wallet, and a Solana Action offers the same.

Everything that writes is on devnet. The payment, publisher and counterparty wallets are our own, so this shows the mechanism, not a market.

## Team members' X handles

    @amentinho

## Any feedback on building with Coingecko API?

What helped: the onchain megafilter made matched controls possible; token info gives holders and mint and freeze authority in one call; the key endpoint let us protect our quota.

What we would like: historical pool liquidity, which we could not use in our look-alike matching. In our tests, pool lists were complete only for pools up to 7 days old, so older samples held only survivors and we had to sample forward. A token's top pool can report very large liquidity against a junk token, so we count only pools against SOL, USDC or USDT with real volume.

## Anything Else?

Scoreboard and on-chain verification: https://amentinho.github.io/crowd-tax/
Token monitor: https://amentinho.github.io/crowd-tax/tokens.html

It runs on its own: as of 13 December, scheduled jobs had recorded 205 of 209 hours since 4 December, and a watchdog raises an alert when runs stop. AI assistants can use the same checks through our MCP tools.

Everything was built during the hackathon, from an empty repository on 4 December.

Limits: nine days of data, no proof of profit, devnet transactions only. We also tested whether the pools our guard refuses do worse than the ones it allows, with rules committed in advance (config/guard_test.yaml). The result: not shown. One hour later the median was -0.2% for 30 allowed pools and -0.7% for 81 refused pools; the difference of 0.5 points has a 95% interval from -0.7 to +2.9, which includes zero (docs/guard_test.json).

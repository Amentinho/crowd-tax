# Submission answers (draft)

Track: **AI Agents**. Paste into Superteam Earn and adjust to the form's fields and limits.

## Links
- Live project: https://crowd-tax.vercel.app
- Track record: https://amentinho.github.io/crowd-tax/
- Code: https://github.com/Amentinho/crowd-tax
- Demo video: [add]

## One line
An agent that checks a Solana pool before buying it, pays for that check in SOL, and lets a Solana program reject the buy on a caution verdict. People and AI assistants can use the same checks.

## The agent
On newly trending pools, an agent pays for a check, the verdict is written to our program on devnet, and its buy starts with a guard that fails on CAUTION. The verdict comes from fixed rules and recorded CoinGecko data, not from a language model, and says when there is not enough data. An AI assistant gets the same answers through our MCP tools (`check_before_chase`, `check_wallet` and others).

## Runs on its own
As of 13 December, 11:00 UTC, scheduled jobs on GitHub Actions had done this with no one at the keyboard:
- recorded **205 of 209 hours** since 4 December (220 snapshots);
- paid for **161 checks**, going on to buy 57 times and being refused 104 times (devnet);
- graded past calls and rebuilt the public scoreboard every hour, with a watchdog that raises an alert when runs stop.

## The problem and who has it
Traders and trading bots all see the same trending list. In our random sample of new Solana pools, about 9 in 10 did not trade at all on their second day. Busy pools do far better, so the question is about the specific pool, at the moment of buying.

## What we found (nine days of data, as of 13 December)
- A day after first trending, pools did **3.0 points worse** than similar pools that were not trending (210 pools; 95% interval 0.7 to 5.7 points). At 6 hours the gap is 1.1 points and only just clear; at 1 hour there is no clear difference.
- Among pools followed around their time on the list, **new pools were down 65%** at the median a day later (80 pools); established ones were flat.
- Our look-alike warning for 24 to 48 hour old pools **held on 2,625 pools it had never seen**, in a test declared in advance. The improvement is modest.
- What did not work: predicting which coins will trend does no better than chance (14 of 880 picks hit, 1.6% against 2.1%), and we see no clear price effect for trending coins.

## How we used CoinGecko
CoinGecko is the product's market data (the one addition: Jupiter quotes in the wallet check).
- **Trending pools** (top 60) and trending coins, recorded every hour since 4 December.
- **Megafilter** to pick a matched control pool for each trending pool (similar liquidity and age), so a trending pool is compared with a similar one that was not trending; and to draw a random cohort of new pools.
- **OHLCV** (minute and hourly) to grade what each pool did afterwards, to find look-alike pools from their first day, and to follow pools before, during and after trending.
- **Token info and token pools** for the wallet check: holder concentration, price and trading for every holding, and active pools to estimate a selling cost when a quote is unavailable.
- **Coin markets and trending coins** to follow the top 1,000 Solana coins every hour: a study of prices around trending (no clear difference yet, too few cases), a public token monitor with warnings, and a trending predictor whose picks are logged and scored against chance.
- **Pool and token endpoints** for the live check; **top gainers and losers** recorded alongside; **/key** to keep the public service inside the plan's budget.

Rules for each study are committed before it is computed, and results that did not work are published.

## How we used Solana
The wallet check reads **mainnet** and signs nothing. Everything that writes is on **devnet**.
- **Wallet check:** token holdings, freeze and mint authorities and Token-2022 extensions (permanent delegate, transfer fee, transfer hook) read from the chain, and a live Jupiter quote for what selling each holding would pay.
- **A program** (`program/`, deployed at `3ikq7bktHGPBhWs7bzaYAg8Gjs7s8rdctTuS1FdzHqoM`): a publisher writes a verdict per pool; a guard instruction placed before a swap fails the transaction on CAUTION or on a missing or stale verdict.
- **Pay per check:** an agent gets "payment required", pays in SOL, and receives the full evidence.
- **An agent** that does both every hour, then settles its positions on chain. Refused buys are visible as failed transactions.
- **Verifiable record:** the paper agent's decisions are hashed into Memo transactions; the scoreboard checks them in your browser.
- **Wallets:** a visitor records a check from their own wallet; a Solana Action endpoint offers the same.
- The underlying data is Solana on-chain activity.

## What is new here
It does not predict winners. It measures what happens, says "not enough data" when that is the truth, and makes the warning enforceable: a swap can be built so that it cannot go through against it.

## What it is not
Not proof of profit. Transactions are devnet only; the payment, publisher and counterparty wallets are ours. About nine days of data, with no holder or liquidity history: the studies and the look-alike signal do not use holders. The wallet check shows today's facts, and its thresholds are our own, untested against later losses. The look-alike signal is only shown for pools 24 to 48 hours old. Whether the pools the guard refuses really do worse is being tested, with rules committed in advance (`config/guard_test.yaml`) [add the result on 14 December].

## Built during the hackathon
From an empty repository on 4 December 2026; the commit history shows each step.

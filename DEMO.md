# 3-minute demo script

Record with Loom or QuickTime; upload to YouTube, Loom or X ("anyone with the link"). Keep keys off screen: never show `.env`, `~/.config/crowd-tax/` or a terminal where a key was typed.

**The one line:** "Before an agent buys a trending Solana pool, it should know whether it can get out again. We measure that, we act on it on paper, and you can check our record on chain."

## Before recording (10 minutes)

- Open the scoreboard: https://amentinho.github.io/crowd-tax/
- Open the checker: https://crowd-tax.vercel.app and record one check with your test wallet before filming.
- **Read the numbers first and say only what they show.** In particular, under "Exit risk for pools 24-48 hours old", the note says whether the fresh-pool test has held, failed, or is still waiting. Use the matching sentence in step 2 below.
- Press one "Verify" button and wait for "✓ match". If devnet does not answer, try another batch.
- Pick a pool from the exit-risk table with a high count and one with a low count.
- Run `git pull` so the server reads the latest data.
- The `crowd-tax` MCP server is registered for this folder through `~/.config/crowd-tax/mcp.sh`, which reads the CoinGecko key from the macOS Keychain (item `coingecko-api-key`). Start a **new** Claude Code session in the repo, check that `crowd-tax` is connected, and ask your questions once before you hit record. Never put the key in a `claude mcp add -e` flag: that writes it to a config file.

## Script

**0:00 – 0:20 The problem.** Open on https://crowd-tax.vercel.app. "About nine in ten new Solana pools don't trade at all on their second day, in our random sample. Busy ones do far better. So before you chase one: which kind is it?" Click a second-day example and show the answer and the 30 dots. Then go to the scoreboard.

**0:20 – 1:05 Exit risk (the product).** Scroll to "Exit risk for pools 24-48 hours old". "For each pool we find the 30 pools whose first day looked most like it, out of a fixed random sample, and count how many had no trades at all on day 2." Compare your high pool with your low pool. Compare these busy young pools with each other: the all-pools figure (about 91%) includes tiny pools that never took off, so a busy pool is normally below it.

Then say **the one sentence that is true on the day**:
- If it held: "We tested this on fresh pools created after the training data, with the rule written down before we sampled them, and it held."
- If it failed: "We tested this on fresh pools and it did not hold, so the tool shows it as information only and never raises a warning from it."
- If still waiting: "The test on fresh pools was declared before sampling and is still maturing."

**1:05 – 1:50 The agent acts.** "A paper-trading agent decides ENTER or SKIP for every pool that newly trends, with a policy committed before its first decision." Show the decisions table with the skip reasons. Do not present `dejavu_dies_early` skips on pools older than 48 hours as good calls (see the README). Show ENTER against ALL and **read the sample size**. Then the "Devnet wallet" section: "Each ENTER is a real devnet transaction, settled an hour later with the pool's real return." Say the balance, gain or loss. Say plainly: "The prices are real, the counterparty is our own vault. It is not a market and not proof of profit."

**Agent that pays (fit into the section above).** Scoreboard, "The agent that pays for its checks": "It pays for each check, and its buy goes through our program on Solana. Here the chain refused a buy." Open a "refused on chain" transaction and point at `guard: refused with code 1`. Say: "All our own wallets, on devnet."

**1:50 – 2:20 Verify it yourself.** "You don't have to trust us." Press Verify. "Your browser recomputes the hash of the decisions and reads the record straight from Solana. The block time shows the decision was on chain before the outcome could be known. Our losses are in there too."

**2:20 – 2:45 Any agent can ask.** First show https://crowd-tax.vercel.app: paste a young pool, read the stance, press "Record this check on Solana devnet" with an empty test wallet set to devnet, and open the explorer link. Then, In Claude Code: "Should I buy `<pool address>`?" Show `check_before_chase`: the stance, the exit-risk line (use a pool 24-48 hours old from the table), the Crowd Tax sample size, the source tags. If time allows, ask about a pool under 24 hours old and show **not enough evidence**.

**2:45 – 3:00 Close.** CoinGecko for the data (trending pools, megafilter, OHLCV, gainers and losers), Solana for the pools and for the record. Repo link. One limitation: one week of data and no holder or historical liquidity information.

## If asked

- **Does the agent make money?** Say the current figure. "We don't claim it does."
- **What about the trending 'crowd tax'?** Read the 24h number and interval. If the interval includes zero: "No clear difference yet."
- **What did not work?** "Predicting which pools are still alive after a week: almost none are, so that target could not be scored. We report it, and the shorter targets we added afterwards are labelled as added afterwards."
- **Gaps in the data?** Four hourly snapshots on 6 December and one run on 7 December were lost to bugs; both are fixed and a watchdog now raises an alert.

**If something is empty on the day**, say so on camera instead of cutting around it.

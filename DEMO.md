# 3-minute demo script

Five beats: the problem, your own wallet, the chain saying no, proof you can check, what we are learning. Everything else stays in the README. The spoken lines are about 300 words, so keep the clicks brisk.

## Before recording (10 minutes)

- Tabs, in this order: https://crowd-tax.vercel.app, the scoreboard https://amentinho.github.io/crowd-tax/, and one **"refused on chain"** transaction from "The agent that pays for its checks", scrolled to the program log.
- Use an **empty devnet test wallet**. Record one check beforehand so the wallet is already connected.
- On the checker, try the example pools and pick one that shows CAUTION and has the 30 dots.
- On the checker, press **Try an example public wallet** under **Check what you already hold** and see that the first token still shows a large value "on paper" with no way to sell it. Call it "a public wallet"; do not name an owner. Never film your own wallet.
- On the scoreboard, press one "Verify" button and wait for "✓ match".
- Read the numbers in [square brackets] off the page that day and fill them in. Choose the exit-risk sentence that is true.
- Keep keys off screen: never show `.env`, `~/.config/crowd-tax/` or a terminal where a key was typed. Upload to YouTube, Loom or X as "anyone with the link".

- The scoreboard is in tabs: the agent and Verify sections are under **Agents on Solana**, the before-and-after tables under **Coins and pools**. Click the tab before filming that part.

## Script

**0:00 – 0:35 The problem** (checker)

> "About nine in ten new Solana pools don't trade at all on their second day, in our random sample. Busy ones do far better. So before you chase one: which kind is it?"

Click your pool.

> "Here: caution, and why, in plain words. These thirty dots are the thirty pools whose first day looked most like this one. Grey means no trades on day two."

Say **one** of these:
- Test held: "We tested this on fresh pools, with the rule written down first, and it held."
- Test failed: "We tested this on fresh pools and it did not hold, so it never triggers a warning."
- Still waiting: "The test on fresh pools is still running, so it is information only."

**0:35 – 1:05 What you already hold** (checker, wallet check)

Press **Try an example public wallet**.

> "And what you already own? This is a public wallet on Solana mainnet, read only. This token shows [value] on paper. But every transfer pays [N] percent, nothing traded today, and there is no way to sell it. Freeze and mint powers come from the chain; trading and holders from CoinGecko, selling quotes from Jupiter."

Read the figures off the card. If they changed, say what the card says.

**1:05 – 1:55 Agents, on Solana** (scoreboard, then the transaction)

> "Bots need this more than people do. Our agent pays for each check in SOL, the verdict is written to our program on Solana, and its buy has to pass through that program."

Show the refused transaction.

> "This buy was rejected by the chain itself: guard, refused. Any swap can put the same instruction in front of itself. So far [N] checks paid, [N] buys, [N] refused. It is all devnet, and these wallets are ours."

Only if you are running under time: back on the checker, press **Record this check**, approve, show the popup.

> "A person can record a check from their own wallet too."

**1:55 – 2:20 Check us** (scoreboard, "Verify it yourself")

> "You don't have to trust our record."

Press Verify.

> "Your browser rebuilds the hash of our paper agent's decisions and reads it back from Solana. They were on chain before the outcome was known, losses included."

**2:20 – 2:45 What we are learning** (scoreboard, "Before, during and after trending")

> "Every hour we record CoinGecko's trending pools. New pools tend to appear after a jump, and a day later the median pool we followed was down [X] percent, on [N] pools. That is a few days of data: a lead, not a law."

Only say this if the 24h interval still lies entirely below zero. Otherwise: "No clear pattern yet, and the page shows the intervals."

**2:45 – 3:00 Close**

> "CoinGecko for the data, Solana to pay, to enforce and to verify. It's live, the code is public, and it tells you when it doesn't know."

## If asked

- **Does a wallet warning mean a scam?** "No. USDC can be frozen and minted too. It says what is possible. And no warning does not mean safe."
- **Does the guard make money?** "We don't claim it does." Give refused against bought, with both counts.
- **Is the payment real?** "Devnet SOL, between our own wallets. It shows the mechanism, not customers."
- **The crowd tax itself?** Read the 24h number and interval. If it includes zero: "No clear difference yet."
- **What did not work?** "Predicting which pools survive a week: almost none do, so that target could not be scored. And our look-alike filter was first applied to old pools, which was meaningless; we fixed it and wrote it up."
- **Gaps in the data?** A few hourly snapshots were lost to bugs on 6 and 7 December; a watchdog now raises an alert.

**If something is empty on the day**, say so on camera instead of cutting around it.

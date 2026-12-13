# 3-minute demo script

Five beats: the problem, your own wallet, the chain saying no, proof you can check, what we are learning. Everything else stays in the README. The spoken lines are about 340 words, which is tight: keep the clicks brisk, and if you run over, skip the optional recording step and the last sentence of "What we are learning". Figures as of 13 December, 11:00 UTC.

## Before recording (10 minutes)

- Tabs, in this order: https://crowd-tax.vercel.app, the scoreboard https://amentinho.github.io/crowd-tax/, and one **"refused on chain"** transaction from "The agent that pays for its checks", scrolled to the program log.
- Use an **empty devnet test wallet**. Record one check beforehand so the wallet is already connected.
- On the checker, try the example pools and pick one that shows CAUTION and has the 30 dots.
- On the checker, press **Try an example public wallet** under **Check what you already hold** and see that the first token still shows a large value "on paper" with no way to sell it. Call it "a public wallet"; do not name an owner. Never film your own wallet.
- On the scoreboard, press one "Verify" button and wait for "✓ match".
- The figures are filled in below. Only the wallet beat has [square brackets]: that wallet changes, so read them off the card.
- Keep keys off screen: never show `.env`, `~/.config/crowd-tax/` or a terminal where a key was typed. Upload to YouTube, Loom or X as "anyone with the link".

- The scoreboard is in tabs: the agent and Verify sections are under **Agents on Solana**, the before-and-after tables under **Coins and pools**. Click the tab before filming that part.

## Script

**0:00 – 0:35 The problem** (checker)

> "This is crowd-tax, an agent that checks a Solana pool before buying it. About nine in ten new Solana pools don't trade at all on their second day, in our random sample. Busy ones do far better. So before you chase one: which kind is it?"

Click your pool.

> "Here: caution, and why, in plain words. These thirty dots are the thirty pools whose first day looked most like this one. Grey means no trades on day two."

> "We tested this on over two thousand pools it had never seen, with the rule written down first, and it held."

**0:35 – 1:05 What you already hold** (checker, wallet check)

Press **Try an example public wallet**.

> "And what you already own? This is a public wallet on Solana mainnet, read only. This token shows [value] on paper. But every transfer pays [N] percent, almost nothing traded today, and there is no way to sell it. Freeze and mint powers come from the chain; trading and holders from CoinGecko, selling quotes from Jupiter."

Read the figures off the card. If they changed, say what the card says.

**1:05 – 1:55 Agents, on Solana** (scoreboard, then the transaction)

> "Bots need this more than people do. Our agent pays for each check in SOL, the verdict is written to our program on Solana, and its buy has to pass through that program."

Show the refused transaction.

> "This buy was rejected by the chain itself: guard, refused. Any swap can put the same instruction in front of itself. So far it has paid for over a hundred checks, and been refused on about two in three. It is all devnet, and these wallets are ours."

Only if you are running under time: back on the checker, press **Record this check**, approve, show the popup.

> "A person can record a check from their own wallet too."

**1:55 – 2:20 Check us** (scoreboard, "Verify it yourself")

> "You don't have to trust our record."

Press Verify.

> "Your browser rebuilds the hash of our paper agent's decisions and reads it back from Solana. They were on chain before the outcome was known, losses included."

**2:20 – 2:45 What we are learning** (scoreboard, "Before, during and after trending")

> "Every hour we record CoinGecko's trending pools. A day after one starts trending, it has done about three points worse than a similar pool that wasn't. Brand-new pools are far worse: the typical one lost more than half. That's nine days of data. And we're now testing whether the pools our guard refuses really do worse, with the rules published in advance."

**2:45 – 3:00 Close**

> "CoinGecko for the data, Solana to pay, to enforce and to verify. It's live, the code is public, and it tells you when it doesn't know."

## If asked

- **Does a wallet warning mean a scam?** "No. USDC can be frozen and minted too. It says what is possible. And no warning does not mean safe."
- **Does the guard make money?** "We don't claim it does. After an hour, refused pools typically fell about 2 percent and allowed ones were flat, on 98 and 56 pools. A formal test reads on 14 December."
- **Is the payment real?** "Devnet SOL, between our own wallets. It shows the mechanism, not customers."
- **The crowd tax itself?** "3 points after 24 hours, on 210 pools; the 95% interval runs from 0.7 to 5.7 points. At 6 hours it is about 1 point, and at 1 hour there is no clear difference."
- **What did not work?** "Predicting which pools survive a week: almost none do, so that target could not be scored. And our look-alike filter was first applied to old pools, which was meaningless; we fixed it and wrote it up."
- **Gaps in the data?** A few hourly snapshots were lost to bugs on 6 and 7 December; a watchdog now raises an alert.

**If something is empty on the day**, say so on camera instead of cutting around it.

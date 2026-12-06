# 3-minute demo script

Record with Loom or QuickTime; upload to YouTube, Loom or X ("anyone with the link"). Keep the key off screen.

**0:00 – 0:25 The question.** "When a Solana token lands on CoinGecko's trending list, every bot sees it. What does an agent pay for buying it?" Show the scoreboard header and the one-line definition of the crowd tax.

**0:25 – 1:05 The data.** Open the repo: `data/` has an hourly snapshot since 4 December, committed by GitHub Actions. Open one file: trending pools with rank, a matched control pool for each (similar liquidity and age, traded in the last hour), and the per-call HTTP status. Say what is *not* done: no values are invented, failed calls are recorded.

**1:05 – 1:50 The result.** Scoreboard: headline number, then the table. Say the sample size out loud and read the interval, not just the median. Show the "earlier snapshots" block and explain why it is not the headline (quiet controls). If a result is not significant, say that.

**1:50 – 2:35 The agent.** In Claude Code with the MCP server added, ask: "Should I buy <currently trending token address>?" Show it calling `assess_token`: the live rank, the flags, the dataset sample size, and the source tags on every figure. Then ask about a token that is not trending: the answer is that the evidence doesn't apply. Then ask `sentinel_log`: decisions, abstentions, accuracy.

**2:35 – 3:00 Close.** CoinGecko endpoints used (trending pools, megafilter, OHLCV, gainers/losers), Solana data throughout, attribution, repo link. One honest limitation.

# 3-minute demo script

Record with Loom or QuickTime; upload to YouTube, Loom or X ("anyone with the link"). Keep the key off screen.

**Before recording (5 minutes).**
- Add the MCP server to Claude Code: `claude mcp add crowd-tax -e COINGECKO_API_KEY=... -e COINGECKO_PLAN=pro -- python agent/mcp_server.py` (type the key in your own terminal, off screen; `pip install requests` first).
- Open the scoreboard and read the Déjà Vu panel. Say only what it shows: if it still says "waiting", the dataset is still maturing, and you say that instead of a result.
- Pick a pool that is trending right now (rank 1–20 on the scoreboard's latest snapshot or GeckoTerminal), a token that is **not** trending, and a pool younger than 24 hours. Test all three questions once before you hit record.

**0:00 – 0:25 The question.** "When a Solana token lands on CoinGecko's trending list, every bot sees it. Before an agent chases it, what does the data say?" Show the scoreboard header and the one-line definition of the crowd tax.

**0:25 – 1:00 Two kinds of evidence, one tool.** Say it in one breath: "Crowd Tax measures what happened to earlier trending pools compared with matched control pools. Déjà Vu looks at past Solana pools whose first days looked like this one, and reports how many were still alive a week later. The agent gets both through one tool, `check_before_chase`." Open `data/` (hourly snapshots since 4 December, committed by GitHub Actions) and `data/dejavu/` (the fixed random cohort of 4,200 pools). Say what is *not* done: no values are invented, failed calls are recorded, and the alive rule was committed on 6 December before any outcome existed.

**1:00 – 1:40 The numbers, honestly.** Scoreboard: the crowd tax headline, sample size and interval, not just the median. If the interval includes zero, say "no clear difference yet". Then the Déjà Vu panel: pools collected, the Brier score against the base rate, and the calibration table. Whether it beats the base rate or not, read it out as it is. If it does not beat it, say "so the honest forecast is the base rate, and the tool tells the agent so". Skip the earlier-snapshots block unless asked.

**1:40 – 2:40 The agent.** In Claude Code, ask three questions:
1. "Should I buy `<currently trending pool address>`?" Show it calling `check_before_chase`. Read the stance (`CAUTION`, `NO_RED_FLAGS` or `NO_EVIDENCE`), then the reasons: the live rank and flags, the Crowd Tax sample size, the look-alike count and share still alive, the source tag on each figure. Point out that any caution signal wins and that the tool never says "buy".
2. "What about `<a token that is not trending>`?" The Crowd Tax half says its evidence doesn't apply; the Déjà Vu half still answers from look-alikes if the pool is old enough.
3. "And `<a pool under 24 hours old>`?" It answers **not enough evidence** and says why. This is the proof it does not guess. If the dataset is still under 300 matured pools, the same answer appears for every pool: say that is the guard working.
Finish with `sentinel_log` for 10 seconds: the autonomous decisions, abstentions and accuracy so far.

**2:40 – 3:00 Close.** CoinGecko endpoints used (trending pools, megafilter, OHLCV hourly and minute, gainers/losers), Solana data throughout, attribution, repo link. One honest limitation: no holder or historical liquidity data, and one week's cohort.

**If something is empty on the day.** Say so on camera ("this is collecting, here is the schedule") rather than cutting around it. The README and the scoreboard both state their limits, and a clear "not enough evidence" is the product working, not failing.

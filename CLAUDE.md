# crowd-tax

Hackathon entry (Superteam x CoinGecko Long Tail, placed 5th): records Solana trending
pools and matched control pools, grades them, and publishes checks. Details in README.md.

## Run

    pip install -r requirements.txt
    python -m unittest discover tests      # 73 tests, no key needed

Recorder, grader, sentinel and scoreboard: see README "Run it yourself" (needs a key).

## Rules

- Never print, log or commit API keys.
- Paper only: no real funds, no wallets, no mainnet signing.
- Do not change frozen policy files (`config/`) or rewrite recorded data or results.
- Never invent data. If something is missing, say so.
- Work on branches, ask before merging, stop after each task.
- Trading strategy work goes in the private repo `trend-lab`, never here.

## What runs (as of 22 December 2026)

- `record.yml`: hourly, started by cron-job.org. About 97 recorder + 360 grading calls a run.
- `fast-watch.yml`: every 5 min, cron-job.org. Paused since 18 Dec (over 200,000 monthly calls).
- `dejavu-daily.yml`: twice a day (GitHub schedule and an external dispatch).
- `watchdog.yml`: every 2 h, GitHub schedule. No CoinGecko calls.
- Vercel app: calls CoinGecko on visitor requests; stops at 300,000 monthly calls.
- Account usage was 278,990 on 23 Dec 09:35 UTC, growing about 16,000-17,000 a day.
  Expect the Vercel app to pause about 24 Dec and the recorder about 30 Dec (400,000). Hackathon key ends 31 December 2026.

## Status

- Setup done: docs read, tests pass.
- Task 1 (paper-table outliers): fix on the branch, not merged. Original figures unchanged; a 5%
  trimmed mean and a list of exits at 10x or more (`docs/paper_extreme.json`, with traded volume)
  added. A $100 volume rule was tried and dropped: it flagged over half of all exits.
- Task 2: low-budget mode merged into `main` on 23 Dec, not switched on. Steps in `LOW_BUDGET.md`.
  The 10:00 UTC run and the Vercel deployment succeeded after the merge.
- Analyst key (500,000 calls a month) saved as a network secret for `pro-api.coingecko.com` on
  Andrea's Default environment; it is for `trend-lab`. GitHub still uses the hackathon key; Andrea updated the Vercel key on 23 Dec,
  but a check at 10:55 UTC showed no calls on the new account; a redeploy is probably needed.
  Daily history available: BTC from 2013-04-28, ETH from 2015-08-07, SOL from 2020-04-10.

## Next steps

1. Andrea: approve merging the Task 1 fix.
2. Andrea: follow `LOW_BUDGET.md` (switch on 29 Dec).
3. Task 3 done on 23 Dec, in the private repo `trend-lab` (details there).

## Known doc mismatches (not yet fixed)

- README "API budget": says about 120 grading calls and 5,000 a day; actual about 360 and 16,000.
- `recorder/record.py` docstring: says 32-52 calls and a cap of 80; actual about 97, cap 220.
- `watchdog.yml` comment says 150 minutes; code uses 210.
- README says `dejavu-daily` runs once a day.

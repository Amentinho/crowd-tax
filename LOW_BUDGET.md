# Low-budget mode

Records only the Solana trending pools list (top 60), once an hour, on a free CoinGecko
Demo key. Grading, agents, studies, scoreboard and the public checker pause.

**Calls:** 3 an hour, about 2,200 a month. Capped at 9 a run including retries, so under
6,700 a month if cron-job.org fires hourly. A second run in an hour already recorded makes
no calls. Data goes to `data/low/`, which nothing else reads.

It is off until `LOW_BUDGET` is `true`. Merge this code to `main` first: workflows run `main`.

## When

The hackathon key works until 31 December 2026, but the recorder stops at 400,000 monthly
calls, expected about 30 December. **Switch on 29 December.** To run the full recording
until the 31st instead, disable both `dejavu-daily` triggers now (the workflow in the
Actions tab, and its cron-job.org job); that saves about 3,300 calls a day, with little margin.

## Before the day

1. Create a Demo API key in the CoinGecko developer dashboard. Do not paste it into chat or a file.
2. Merge to `main`, then check the Vercel deployment succeeds.
3. In cron-job.org, check the GitHub token in the job's headers has not expired and will not soon.

## On the day (start a few minutes after the hourly run)

**GitHub**: repository Settings, Secrets and variables, Actions. Do these in this order,
together: between steps 1 and 2 the old key would be sent to the Demo address and fail.

1. Variables: add `LOW_BUDGET` = `true`.
2. Secrets: replace `COINGECKO_API_KEY` with the Demo key.
3. Secrets: delete `COINGECKO_PRO_API_KEY` if it exists.
4. Variables: set `COINGECKO_PLAN` = `demo`.

Leave the `SOLANA_*` secrets; the steps that use them do not run.

**cron-job.org** (job list inferred from run history; check it against your account)

| Job | Do |
|---|---|
| hourly, starts `record.yml` | keep unchanged |
| every 5 minutes, starts `fast-watch.yml` | disable |
| daily 04:40 UTC, starts `dejavu-daily.yml` | disable |

**Scheduled workflows**: `watchdog` stays on. `dejavu-daily` skips itself; you can also
disable it in the Actions tab. `fast-watch`, `assess`, `dejavu-run` and
`dejavu-survivorship` skip themselves too.

**Vercel**: project Settings, Environment Variables.

1. Add `LOW_BUDGET` = `true`.
2. Delete `COINGECKO_API_KEY` (and `COINGECKO_PRO_API_KEY` if present). Never put the Demo key here.
3. Deployments, redeploy the latest one. Variables only apply to a new deployment.

## Check it worked

1. Actions, `record`, Run workflow. `record-low` runs, `record` is skipped, and the log says
   `calls 3 | trending pools 60`. (If that hour is already in `data/low/`, it says so and makes no calls.)
2. A file appears under `data/low/`.
3. `https://crowd-tax.vercel.app/api/check?address=<any pool>` answers "Checks are paused."
4. Next day, the CoinGecko dashboard shows about 72 calls on the Demo key.

## What goes stale

The scoreboard, token monitor and the lists the Vercel page loads from GitHub Pages stop
updating but stay visible. The last day of snapshots never gets all its grades while paused.

## Switch back

Put a paid key in the `COINGECKO_API_KEY` secret, set `COINGECKO_PLAN` = `pro`, then delete
`LOW_BUDGET`. In Vercel, restore the key, delete `LOW_BUDGET`, redeploy. Re-enable the
cron-job.org jobs. The first runs will grade the backlog, at up to 600 calls a run.

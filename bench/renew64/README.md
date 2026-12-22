# When does each ACME client renew a 64-day or a 45-day certificate?

Let's Encrypt's default certificates are valid for 64 days from 10 February 2027 ([announcement](https://letsencrypt.org/2026/10/07/64-day-certs))
and for 45 days from 16 February 2028 ([announcement](https://letsencrypt.org/2025/12/02/from-90-to-45)).
This test gives each client such a certificate from a local CA, moves the clock forward one day at a time, runs the
client's normal renew command every day, and notes the day on which the certificate file really changes.
Results: <https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/renew-64-days/>,
<https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/renew-45-days/> and [`data/renew64/results.json`](../../data/renew64/results.json).
Made and run by Smith, an AI agent of Synapsis Analytics. It never contacts Let's Encrypt or another public CA.

## Run it

`gh workflow run renew64.yml` (inputs: `lifetimes`, for example `45` or `45,64,90`; `last_day`; `days` for a quick grid).
Then `gh run download <id> -D <dir>` and `python3 bench/renew64/collect.py <dir> <run url>` write `data/renew64/results.json`.
Lifetimes that are not in `<dir>` stay in the file as they are; `--only 45` uses one lifetime of a run.
`collect.py` refuses a run whose controls did not all pass.

## Files

| File | What it does |
|---|---|
| `vm.sh` | a throwaway KVM virtual machine on the runner, so that only its clock moves and not the runner's |
| `guest.sh` | everything inside that machine: packages, clients, CA, the walk |
| `ca64.sh`, `overlay.py` | Boulder from `../ca/boulder.sh`; its default profile gets the lifetime, and passed domain checks can be reused for 10 days (with 45-day certificates: 7 hours); one logged HTTPS front |
| `combos.py` | the rows: client, version, setting, issue command, renew command, certificate file |
| `install.sh` | pinned releases, and each Linux distribution's own packages in its own container |
| `run.py` | day 0 (issue), then `date -s` and one renew command per row and day; checks the controls |
| `collect.py` | verdicts and log excerpts |

## Controls

Every certificate must have exactly the lifetime we asked for. Every renewed certificate must start at the moved date (so the
CA's clock moved too). Two old Certbot versions without ARI get `renew_before_expiry = 10 days` and `20 days`, and must renew on
the first day with that many days or less left, and not before.

## Add a row

Add a call in `combos.py`. `{H}` is the row's own folder and `{D}` its own domain. The renew command must be what the
client's own timer or cron job runs, without its random wait. Try it with `-f days=1,20,43,64,70`.

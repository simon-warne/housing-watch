# housing-watch

Which student rooms in Stockholm can you actually win with your queue days? This checks the queues every half hour and sends a phone alert when a room fits and is winnable.

**[Open the dashboard](https://simon-warne.github.io/housing-watch/)**: type in your own queue days and max rent to see where you would have won. What you type stays in your browser.

![Winning queue days per SSSB area, June to November 2026](docs/reports/evidence/dashboard-box-plots/sssb-table-1366.png)

## What it does

- **Alerts:** a push when a room is winnable, about five hours before it closes, and when someone passes you on a room you booked.
- **Weekly digest:** the rooms worth applying for, by deadline.
- **History:** what it took to win, per area and month, rebuilt every week.

| Source | What you get |
|---|---|
| SSSB, Bostadsförmedlingen, Förvaltaren | Alerts, compared with your own queue time |
| Akademisk kvart | Alerts for new sublets that fit (no queue) |
| Studentbostäder i Norden, Heimstaden | Weekly digest only, since they show no competition figure |

## How it works

Python on a GitHub Actions schedule, SQLite for the history and [ntfy](https://ntfy.sh) for the alerts. The criteria are in [`config.yaml`](config.yaml). Queue days and booked rooms are kept in GitHub secrets, never in the repo.

## Rules it follows

- It only notifies. It never logs in, books or declines.
- It only reads public pages, at most every 30 minutes, with a clear user agent.
- Sites that said no to automated reading are left out.

## Limits

- Past results are not a promise.
- SSSB doesn't publish what happens in a tie, so ties are marked as ties.
- It is built around one person's search. To use it for yours, change `config.yaml` and add your own secrets.

## Run the tests

```
uv sync
uv run pytest -q
```

Built with Claude Code. The reasoning behind the choices is in [`docs/DECISIONS.md`](docs/DECISIONS.md), and the research report on winning queue times is [here](docs/reports/history-analysis.md).

Unofficial, and not affiliated with any of the landlords or queues.

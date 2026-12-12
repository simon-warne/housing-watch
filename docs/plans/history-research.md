# Plan: history-research (approved by Simon 2026-12-12)

Goal: collect every historic data source on prices, sizes, queue days and applicants for the 7 sites (SSSB, BF, FV, SBS, Heimstaden, Wallenstam, HomeQ) plus city-wide context, so our own data (from 26 Nov 2026) can be compared with the past. Collection only; analysis is the next session.

1. Source catalogue (`research/history/SOURCES.md`): every source found, with its range, fields and status, the empty ones too. Wide web searches run in subagents.
2. SSSB: every Wayback copy of the listing feed (`/widgets/` objektlistabilder, 2015 onwards) and detail pages, normalised to one row per listing per snapshot (`sssb_snapshots.csv`), flagged by how close to the deadline the snapshot is.
3. BF: yearly queue-time statistics by area, plus archived listing pages that still hold data.
4. FV, SBS, Heimstaden, Wallenstam, HomeQ: whatever exists (rents, sizes, published queue times).
5. Tests first for each archived format (fixtures in `tests/fixtures/history/`), then the report `docs/reports/history-research.md`.

Load: Wayback at one request per 3 s; no requests to SSSB's live listings, at most a handful of GETs to sssb.se for PDFs. Raw downloads in `~/Documents/Personal/Housing/history-raw/` (not in git).

# Plan: history-analysis (revised 15 Dec after Simon's feedback)

Goal: a public research report, `docs/reports/history-analysis.md`, that answers what it takes to win a Stockholm rental (SSSB first, then BF and FV), using the full history in `research/history/` with our own watch data (26 Nov onward) as the check on the present. A separate private note applies it to Simon. Local data only: no requests to any live site.

## Research questions
1. **Level:** what queue time wins now, by area × type (SSSB days, BF years, FV points)?
2. **Trend:** is it getting easier or harder? SSSB 2007–2026, BF 1994–2026.
3. **Season:** is summer harder than winter? SSSB: sssb-stats medians by deadline month (Jun–Dec 2026), vacancies by month 2007–2026, press releases. BF: let month across 30 years (per-flat `let_date`).
4. **Within a listing:** how much do the leader's days grow from publication to deadline, and how often is a listing relisted, at what level? (Our data + sssb-stats snapshots.) This tells a booker how far early figures can be trusted.
5. **Routes:** which paths are realistic for a student: SSSB types, BF Studentlägenhet/Ungdom/Studentkorridor vs Hyresrätt, FV, and how they compare.
6. **Validity:** do our final values match sssb-stats and Nästet where they overlap (26 Nov–10 Dec)?

## Report structure
Abstract (5 lines) · Key findings (5–8 bullets, plain language) · 1 Introduction and questions · 2 Data (source table: range, n, what the figure means, licence) · 3 Method (definitions such as "winning days" = leader's days at the deadline; lower bounds; small-cell rule n < 5 → n only; median + IQR + n everywhere) · 4 Results, one section per question · 5 Discussion (what it means for someone queuing) · 6 Limitations (Wayback gaps, capture ≠ final, one year of monthly SSSB data, mix of areas over time) · 7 Conclusion · Appendix: full tables, how to reproduce. Target 8–12 pages.

## Steps
1. `research/analysis/`: loaders (public `history.sqlite` at a recorded `data` commit, history CSVs, the unlicensed collectors read in place from `history-raw/github/`), pure aggregation functions, then `build_report.py` writing tables (CSV) and figures (SVG) to `docs/reports/history-analysis/`. Every table and chart is generated; the prose is written once the numbers exist, and the review checks each quoted number against the tables.
2. New committed aggregate `bf_perflat_month_agg.csv` (let month × area group × type), built from the per-flat file, for the season question.
3. Write the report. Credit every source; unlicensed data (sssb-stats, Nästet) appears only as our aggregates.
4. Private note: `~/Documents/Personal/Housing/_claude/history-analysis.md`, from the Keychain like `digest_md`. It holds only Simon-specific conclusions and links to the public report for every general figure, so no fact lives in two places. Housing `status.md` gets a one-line pointer; `housing-report-2026-11.md` stays a dated snapshot.

## Tests first
Made-up fixtures: winning days = last observation per period (relisting = two periods); last observation's distance to the deadline; Stockholm month boundary; BF queue years; small-cell suppression; growth from first to final. Public outputs byte-identical for two different queue-day/BF-date/FV-point inputs. Then `./scripts/check.sh`, a fresh review (correctness, numbers vs tables, privacy), report, branch pushed; merge needs your yes.

## Needs your call
1. Format: Markdown + generated SVG charts (adds `matplotlib` in a separate `research` dependency group, not the watcher's). Dashboard later, reusing the same CSVs. Default: yes.
2. Two sessions: (A) data layer, tests, Q1, Q2, Q6, figures; (B) Q3–Q5, writing, review. Default: yes.
3. Move the BF per-flat raw folder (367 MB) from `~/Library/Application Support/housing-watch/` into `~/Documents/Personal/Housing/history-raw/bf_perflat/`, so all raw data is in one place. Default: yes.

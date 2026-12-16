# Plan: history-analysis (approved by Simon 2026-12-15)

Goal: a public research report, `docs/reports/history-analysis.md`, that answers what it takes to win a Stockholm rental (SSSB first, then BF and FV), using the full history in `research/history/` with our own watch data (26 Nov onward) as the check on the present. A separate private note applies it to Simon. Local data only: no requests to any live site.

**Quality bar (Simon):** executed like a professional research report. Length is set by the content, not a page target; scope is the six questions below. Every claim is backed by a table or figure, every figure states n, and every limitation that could change a conclusion is said where the conclusion is drawn, not only in §6.

## Research questions
1. **Level:** what queue time wins now, by area × type (SSSB days, BF years, FV points)?
2. **Trend:** is it getting easier or harder? SSSB 2007–2026, BF 1994–2026.
3. **Season:** is summer harder than winter? SSSB: sssb-stats medians by deadline month (Jun–Dec 2026), vacancies by month 2007–2026, press releases. BF: let month across 30 years (per-flat `let_date`).
4. **Within a listing:** how much do the leader's days grow from publication to deadline, and how often is a listing relisted, at what level? (Our data + sssb-stats snapshots.)
5. **Routes:** which paths are realistic for a student: SSSB types, BF Studentlägenhet/Ungdom/Studentkorridor vs Hyresrätt, FV, and how they compare.
6. **Validity:** do our final values match sssb-stats and Nästet where they overlap (26 Nov–10 Dec)?

## Report structure
Abstract · Key findings (plain language) · 1 Introduction and questions · 2 Data (source table: range, n, what the figure measures, licence) · 3 Method (definitions such as "winning days" = leader's days at the deadline; lower bounds; small-cell rule n < 5 → n only; median + IQR + n; how area mix is held constant across years) · 4 Results, one section per question · 5 Discussion (what it means for someone queuing) · 6 Limitations · 7 Conclusion · References · Appendix: full tables, reproduction steps, data commit.

## Sessions
- **A:** `research/analysis/` loaders (public `history.sqlite` at a recorded `data` commit, history CSVs, unlicensed collectors read in place from `history-raw/github/`), pure aggregation functions, `build_report.py` writing tables (CSV) and figures (SVG, `matplotlib` in a separate `research` dependency group) to `docs/reports/history-analysis/`. Questions 1, 2, 6 with figures. Tests first.
- **B:** `bf_perflat_month_agg.csv` (let month × area group × type) from `history-raw/bf_perflat/`; questions 3–5; write the full report; internal review subagent (correctness, every quoted number against the generated tables, privacy); private note.
- **C: peer review**, a fresh session (ideally another model) that has not seen A or B. It reads only the report, its tables and the code, and writes `docs/reports/history-analysis-review.md` as a journal referee: summary, major and minor issues, whether each conclusion follows from the evidence, missed analyses within scope. Then the author responds point by point in the same file (fixed / not fixed and why) and revises. Merge needs Simon's yes after C.

Every table and chart is generated; prose is written once the numbers exist. Credit every source; unlicensed data (sssb-stats, Nästet) appears only as our aggregates.

## Private note
`~/Documents/Personal/Housing/_claude/history-analysis.md`, from the Keychain like `digest_md`: only Simon-specific conclusions, linking to the public report for every general figure (no copies). Housing `status.md` gets a one-line pointer; `housing-report-2026-11.md` stays a dated snapshot.

## Tests first
Made-up fixtures: winning days = last observation per period (relisting = two periods); last observation's distance to the deadline; Stockholm month boundary; BF queue years; small-cell suppression; growth from first to final. Public outputs byte-identical for two different queue-day/BF-date/FV-point inputs. Then `./scripts/check.sh`, report, branch pushed.

## Decided
Markdown + SVG charts, dashboard later on the same CSVs; three sessions; BF raw data moved to `history-raw/bf_perflat/` (Simon, 2026-12-15).

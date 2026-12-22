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

## Follow-up approved 22 December
Check the official queue rules against the summer spike and distinguish a plausible explanation from applicant-level proof. Test synthetic snapshots first. At 48, 24, 6 and 1 hour, compare hypothetical leads against the final leader after overnight ageing. Compare overtakes with an equal-chance benchmark based on applicant counts, checking withdrawals and missing observations. Keep raw records local. Review and run the full checks.

Local reproduction with the frozen Svadola/sssb-stats data. Keep results local pending a cross-table disclosure check. Each cutoff takes the latest observation at or up to one hour before it. Last samples must be within one hour of closing. Thus the 1 h comparison starts 1–2 h before closing. Horizons cover different dates. The benchmark interval resamples closing dates 1,000 times and is exploratory given the small number of dates. A tie in the simulation is equality after allowing the maximum overnight gain.

```python
from research.analysis import agg, load
from pathlib import Path
from collections import Counter

root = Path.home() / "Documents/Personal/Housing/history-raw/github/sssb-stats"
stats = load.sssb_stats(root)
snaps = load.sssb_snapshots(root)
data = [{**s, "samples": snaps.get(s["key"], [])} for s in stats]
rows = agg.late_competition(data, [48, 24, 6, 1])
for label, group in [
    ("all", rows),
    ("corridor", [r for r in rows if r["type"] == "Rum i korridor"]),
    ("stable", [r for r in rows if not r["decline"]]),
    ("wide", agg.late_competition(data, [48, 24, 6, 1], max_age=4)),
]:
    for h in (48, 24, 6, 1):
        a = [r for r in group if r["hours"] == h]
        s = agg.margin_summary(a, 0)
        print(
            label,
            h,
            s["n"],
            s["days"],
            *[round(100 * x, 1) for x in [s["benchmark"], *s.get("difference_ci", [])]],
            [
                (m, round(100 * t["lost"], 1), round(100 * t["tied"], 1))
                for m in (0, 1, 30, 60, 90)
                for t in [agg.margin_summary(a, m)]
            ],
        )
for col in ("final_days", "status_days"):
    july = Counter(s[col] for s in stats if s["deadline"][5:7] == "07" and s[col] is not None)
    print(col, july.total(), [july[i] for i in (89, 90, 91)])
```

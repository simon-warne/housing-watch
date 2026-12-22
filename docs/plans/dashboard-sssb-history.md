# SSSB history before June 2026

Approved 22 December 2026 · [Implementation report](../reports/dashboard-sssb-history.md).

Show how queue times varied in earlier years for a selected area and room type. Keep the existing June 2026 onward comparison and personal queue calculations separate. All inputs are local.

1. **Test the boundary first.** Use synthetic listings on 31 May and 1 June, a listing spanning both dates, a missing leader, a real zero, sparse years and cells with four and five usable observations. Test overlapping official periods and a type missing from one source.
2. **Archive.** Filter `research/history/sssb_listings.csv` to require both `first_seen` and `last_seen` before 1 June 2026 before grouping. This leaves 3,665 of 4,216 records before missing values. The existing annual 2026 table includes 551 later records. Reuse the grouping in `build_report.sssb_trend_capture` and the existing area and type mappings. Show yearly median last-observed leader days and usable count by area and type. Label 2026 Jan–May. Explain that captures can precede closing by hours or days and miss later bids.
3. **SSSB statistics.** From `sssb_area_kotid.csv` show SSSB’s published rolling 12-month average winning days by exact period end (2016–2025). Deduplicate identical periods per area and type, flag conflicts and show dates. Overlapping periods share lettings. Never sum them or treat captures as contracts.
4. **Dashboard.** Add a collapsible history view under SSSB with shared area and type selection and two separately labelled series. Show gaps and explicit empty states. Keep archived leaders out of win estimates. Publish aggregates only. Apply the existing small-cell and overlap checks against the full-year report, especially Jan–May 2026. Hide unsafe values. Check the generated bundle for identifiers.
5. **Verify.** Reconcile complete years with the report tables and spot-check rolling periods against source rows. Run the existing privacy audit on the Mac and `./scripts/check.sh`. Check 375 px and desktop screenshots, keyboard selection, sparse areas and the existing June onward view. Include evidence in the milestone report.

## Compact view approved 22 December

Test latest period per end year, missing sources, conflicts, a real zero, shared scale and suppressed percentiles. Use one row per year with the archive box and eligible whiskers plus a distinct official marker. Expand a year for exact dates and all rolling periods. Check mobile, desktop and keyboard access. Keep the original aggregate and privacy rules.

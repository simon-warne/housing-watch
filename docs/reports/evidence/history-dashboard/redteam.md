# M8 red team: results (17 Dec 2026)

Headless Chrome against the built page (live data of 17 Dec, made-up typed values). Harness: a probe script injected into a copy of the page without its CSP (case I proves the real page runs under it). Raw results: `redteam-results.json`.

| Case | What was tried | Result |
|---|---|---|
| A | Fresh visit, nothing stored | 10 SSSB rows, 6 BF rows, FV hidden; no exceptions |
| B | 16 odd entries in every box: `-50`, `1e5`, `0.5`, `3,5`, HTML, 60 digits, ` 3 000 kr`, `Infinity`, `NaN`, `0x10`, full-width digits, a right-to-left mark, two lines, `0`, the limit and one over | Each refused with a short reason ("A whole number", "Too long", "At most 36,500") or accepted (` 3 000 kr`, `0`, `36500`); tables unchanged; no exceptions |
| C | Tampered storage: a `<script>` type, months 2099/1900/garbage, unknown BF type and size, `constructor` as size, `NaN`/`1e400`/`-1` as numbers, a 10,000-character value, `__proto__` key | Defaults used, nothing rendered as HTML, invalid numbers removed; no exceptions. Fixed: the oversized value was ignored but not removed; it is now swept on load. |
| D | Storage that throws on every call (private mode, blocked) | Page works, Forget works; no exceptions |
| E | Month ranges across the Nov–Dec 2026 seam, and reversed ranges | Snapped inside one source with a note. **Bug fixed:** picking a To month earlier than From (Dec → Nov) kept the wrong end (Dec–Dec); the picked month now stays (node test added). |
| F | Max rent 0, 100,000, empty | 0: every row folded under "Over your max rent" with a message; others normal; no exceptions |
| G | Every SSSB type × From × To, every BF range × type × size, every FV range × size (5214 combinations) | Error box never shown; no exceptions |
| H | 200 Förvaltaren toggles with typing, 50 Forgets | Stable; no exceptions |
| I | The real page with its CSP | Its own script runs: 10 SSSB rows drawn, bars placed, 0 policy violations |
| J | Injected `<script>`, tracking `<img>` and inline style into the page | All three refused by the browser (CSP) |
| K | Broken build inputs: missing or corrupt history, a missing table, a non-number in a table | Build exits 1 and writes no page, so the Action stops before upload and the last good page stays up |

Not tested: other browsers than Chrome (Safari on iPhone is the one that matters); screen readers.

Known and accepted: local storage is shared by every GitHub Pages site under the same account (`<owner>.github.io`), so another Pages site of the same owner could read the `hw.*` values (queue days, max rent). Low stakes; a custom domain would separate it. GitHub sees visits, as for any website (said on the page).

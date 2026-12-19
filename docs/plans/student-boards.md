# Plan: student housing boards (KTH, SSE and what they point to)

## Context
On 13 Dec, Simon decided that the next milestone was a reconnaissance of second-hand housing sites. The 17 Dec scan ([other-sources](docs/reports/other-sources.md)) covered Qasa, Samtrygg, Bostad Direkt, Boio and Booli. It did not cover the KTH and SSE housing boards. Simon (20 Dec): "let's test kth and sse housing board, not sure if they have one though".

A first web search suggests that neither KTH nor SSE runs a sublet board itself:
- KTH Housing is for first-year and international students, and subletting it is forbidden. KTH has a "Finding housing on your own" page that lists outside sites.
- SSE Housing is for international and exchange students only.
- SSSB's subletting page sends its tenants to **Akademisk kvart** to advertise sublets to other students for free. That makes it the likeliest real student second-hand board in Stockholm.

Outcome: a short report that says, for each board, whether it exists, who can see and post listings, whether a login is needed, what the terms and robots.txt allow, whether there is a feed, and how well it fits (a room or 1 rok ≤ 6,000 kr, move-in April–October 2027). Each board gets a verdict: watch with a scraper, watch by hand or alerts, or skip. **No code and no scraper this session.** A scraper would be its own milestone, after Simon's yes.

## Scope and rules
- Same method as the 17 Dec scan. Start with desk research: web search, plus the web-fetch tool on robots.txt, terms, help pages and at most one public listing page per site.
- If a site needs a closer look, make our own logged-out GETs. Limits: at most ~10 per site, a clear user-agent (`housing-watch/0.1 (+github.com/simon-warne/housing-watch)`), at least 5 s apart. Every request goes into the request log, the same format as `docs/reports/evidence/skb-requests.log`.
- Never log in, register, post or contact anyone. Pages behind a login (SASSE member pages, KTH or SSE intranets) only get the note "login needed".

## Sites, in order
1. **Akademisk kvart**, the board SSSB recommends. Who can post and who can view, whether a login is needed, price and length range, number of Stockholm listings, terms on automated collection, robots.txt, any RSS or JSON feed.
2. **KTH**: the "Finding housing on your own" page (list every board it names) and the KTH Housing rules (who qualifies, and whether Simon could).
3. **THS** (KTH student union): any housing board, marketplace or recommended group.
4. **SSE**: the SSE Housing pages (who qualifies) and **SASSE** (the SSE student association): any public housing board or a group they point to.
5. Boards these pages link to that the 17 Dec scan didn't cover: one page each to record what they are, without going deeper.

## Files (worktree `../housing-watch-analysis`, branch `student-boards` from `origin/main`)
- `docs/reports/student-boards.md`: a table in the same format as `other-sources.md` (Source · What it is · Automated collection · Login · Fit · Verdict), then findings, what wasn't checked, and sources.
- `docs/reports/evidence/student-boards-requests.log`, only if we make our own GETs.
- `docs/DECISIONS.md`: Simon's yes to this milestone (20 Dec), plus each later yes in the same turn.
- `docs/BACKLOG.md`: the second-hand item, updated with the outcome.
- `docs/STATUS.md`: updated at the end of the session.
- **Privacy audit (Simon, 20 Dec: yes, as recommended).** Log in DECISIONS: the combinations of three cells wait until before any public website; the counts tied to a protected value are accepted; git history is not rewritten. Add one dated note at the end of `docs/reports/history-analysis/d-hypotheses.md` saying the audit later held back some of the figures it quotes (no other edit). Mark the items in `report-privacy-audit.md` "Open for Simon" as decided.

## Verification
- Every claim in the report links to its source, or to a line in the request log.
- No credentials, cookies, my queue days or the ntfy topic appear in the files (`./scripts/check.sh`, which includes gitleaks).
- `uv run pytest -q` stays green (no code changes are expected).
- Push the branch. Merging into main waits for Simon's yes.

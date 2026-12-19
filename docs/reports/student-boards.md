# Student housing boards: KTH, SSE and what they point to (2026-12-20)

Scope: does KTH, THS, SSE or SASSE run a housing or sublet board, and is any board they point to worth watching for a room or 1 rok ≤ 6,000 kr, move-in April–October 2027? Desk research (web search, the web-fetch tool on 16 public pages), then 6 logged-out GETs of our own on Akademisk kvart ([request log](evidence/student-boards-requests.log)). Nothing was logged in to, posted or sent. [Plan](../plans/student-boards.md).

**Short answer:** neither KTH nor SSE has a board of its own. Both, and THS, point to **Akademisk kvart**, a free student sublet board run by the Stockholm student unions. It is the one new source worth watching, and it is easy to watch politely.

## Findings
| Source | What it is | Automated collection | Login | Fit | Verdict |
|---|---|---|---|---|---|
| **Akademisk kvart** (akademiskkvart.se) | Free, non-profit board where private people (BankID-verified, ads checked by hand) let rooms and flats to students; run by SSCO with SU, KTH, Södertörn and KI | Terms and privacy page say nothing on scraping or copying; robots.txt allows `/` (ClaudeBot and others named) and disallows only account paths; a public sitemap lists every ad | Not to read ads; messaging the landlord needs an account (`/conversations/` disallowed) | 58 live ads (whole Stockholm region); both ads read were furnished second-hand 1 rok, 16–18 m², 5,300 and 7,131 kr, until 30 Apr 2027; minimum letting 3 months | **Candidate: watch** (own milestone, needs Simon's yes) |
| **KTH / KTH Housing** | Housing for tuition-paying international students (first year guaranteed), joint master's and exchange students | – | – | Not for a Swedish degree student who pays no fees; subletting KTH Housing forbidden | Skip |
| **THS** | Only the SSSB queue page; recommends Akademisk kvart "or other subletting services" | – | – | – | Nothing to watch |
| **SSE Housing** | Limited housing for international students, PhD students, researchers and staff, by application in FullFabric | – | – | "International" throughout; tenancy terms forbid subletting | Skip |
| **SASSE** | Student association site; no housing page in the public navigation | – | Member pages behind a login (not opened) | – | Nothing public to watch |

Other boards the KTH and SSE pages list that the [17 Dec scan](other-sources.md) didn't cover, not looked at beyond their names: DIS student housing (sometimes free flats for KTH students), Findroommate, Housing Anywhere, Hyresvärdslistan, Bostadscentralen, UNITY Kista, plus short-stay (Wimdu, Generator). jagvillhabostad.nu is advice only. Already covered or watched: SSSB, SBS, Qasa/Blocket, Samtrygg, Colive, Bostadsförmedlingen.

## Akademisk kvart in detail
- **Who:** "en ideell verksamhet och finansieras av SSCO med stöd av Stockholms universitet, Kungliga tekniska högskolan, Södertörns högskola och Karolinska Institutet"; SSCO is the data controller. No fee, no queue ("Akademisk kvart har ingen bostadskö"); for "studenter och blivande studenter". SSSB itself tells tenants to advertise sublets there.
- **Rules for ads:** at least 3 months; deposit at most one month's rent. Some ads require student union membership ("Kårmedlemskap krävs").
- **How the pages work:** the search page is a Next.js app that loads listings in the browser. Each ad page has its facts in the server HTML: rent, type (Andrahand), move-in and move-out, housing type, m², rooms, kitchen, toilet, furnished, broadband, publication age. **It also shows the landlord's full name**, so raw pages must never be stored in the repo or the Actions log.
- **Flow:** the ad sitemap holds 58 ads with last changes between 16 Sep and 19 Dec 2026, 24 of them changed in December. That is a handful of new ads a week across the region, so fewer still under 6,000 kr in Stockholm.
- **Alerts of its own:** none visible logged out. robots.txt names an `/unsubscribe-newsletter/` path, so an email newsletter or alert may exist for account holders: not verified.

## What a watcher would look like (not built)
One GET of `/sv/housing-ad/sitemap.xml` per run (every 30 min or less often), then one GET per *new* ad URL. Keep only listing facts (no names, no description text), alert by the existing ntfy path: rent ≤ cap, room or 1 rok, move-in in the window, tagged "AK ·", with "Kårmedlemskap krävs" shown. No queue days, so "winnable" means "new"; the alert is about speed. Contacting the landlord stays manual (needs Simon's account).

Before building: (1) Simon checks, logged in, whether the site has its own saved-search email; if it does, that may be enough (as with Qasa and HomeQ). (2) Optional courtesy email to info@akademiskkvart.se, since it is a student-union service.

## Not checked
- Anything behind a login (Akademisk kvart account, SASSE member pages, KTH/SSE intranets).
- Rent and type across all 58 ads (would need 56 more GETs; 2 read).
- The boards listed above as "names only".

## Sources
[Akademisk kvart](https://www.akademiskkvart.se/) · [its robots.txt](https://akademiskkvart.se/robots.txt) · [advertising terms](https://www.akademiskkvart.se/sv/good-to-know/for-landlords/advertising-terms) · [personal data](https://www.akademiskkvart.se/sv/good-to-know/personal-data) · [SSSB subletting](https://sssb.se/en/subletting/) · [KTH: finding housing on your own](https://www.kth.se/en/student/studier/housing/finding-housing-on-your-own-1.810578) · [KTH Housing](https://www.kth.se/en/student/studier/housing) · [KTH Housing eligibility](https://www.kth.se/en/student/studier/newatkth/degree-programme-stu/kth-housing) · [KTH: bostad (sv)](https://www.kth.se/student/studier/nypakth/bostad-1.932409) · [THS: SSSB queue](https://ths.kth.se/membership/housing-queue-sssb) · [SSE housing](https://www.hhs.se/life-at-sse/housing/) · [SSE international students](https://www.hhs.se/life-at-sse/housing/international-students/) · [SSE housing FAQ](https://www.hhs.se/en/education/study-at-sse/housing/faq/) · [SASSE](https://www.sasse.se/) · [SASSE prospective students](https://www.sasse.se/prospective-student/)

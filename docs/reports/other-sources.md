# Other sources: scan and decision (2026-12-17)

Scope: sources beyond the joined queues (M6 is done): second-hand marketplaces, aggregators and private landlords, for a room or 1-room flat ≤ 6,000 kr, move-in April–October 2027. Desk research only: web search and the web-fetch tool on robots.txt, terms, help pages and one public page each on Boio and SKB. No listing endpoint or API was called, nothing was logged in to. Then one SKB check with Simon's yes ([request log](evidence/skb-requests.log)).

## Findings
| Source | What it is | Automated collection | Competition figure | Fit | Verdict |
|---|---|---|---|---|---|
| **Qasa** (Blocket's housing section closed 18 Nov 2025 and points to Qasa, which Blocket owns) | Second-hand rentals; also a new first-hand queue | **Forbidden without consent.** Footer on every page: "Regelbunden, systematisk eller kontinuerlig insamling … scraping …" is "strikt förbjuden utan tidigare skriftligt tillstånd från Qasa". robots.txt allows `/se/sv/find-home` but disallows its filter query strings; `Content-Signal: ai-train=no` | Applicant counts only with Premium (paid); landlord picks | The largest market; shared rooms ≤ 6,000 exist; first applicants matter | Own alerts now; ask for consent |
| **Boio** (boio.se) | Collects first-hand listings: SSSB, SKB, SBS, Heimstaden, Förvaltaren, Kungsvåningen | Terms protect only Boio's own material; robots.txt disallows `/api/` only | None | Duplicates sources already watched; extras (SKB, Kungsvåningen) need their own queues | Not now |
| **SKB** | Cooperative, own queue by membership date | robots.txt: `/wp-admin/` only; no terms clause found | None per listing; published averages "från 30–35 år" | Not for 2027 | No watch (see SKB check) |
| **Booli** | Sale listings and sold prices; rentals not confirmed | Unknown: 403 to automated fetches (robots.txt itself allows search pages) | None | Only for the backlog's market-data idea | Not now |
| **Samtrygg** | Second-hand with a 15 % tenant premium (min 750 kr/month) | robots.txt disallows `/RentalObject/Search`; terms §2.2 ban copying without written consent, §1.12 up to 20,000 kr per breach | None; landlord picks after viewing | Stockholm 1 rok seen at 23,000 kr | Not now |
| **Bostad Direkt** | Mostly company rentals | No clause; no robots.txt | None | None | Not now |
| **Akelius** | Sold its Swedish flats to Heimstaden in 2021 | — | — | Covered by Heimstaden | Gone |
| Co-living (Colive, Homii) | ~5,000–11,000 kr all-in | Not researched | — | Possible fallback | Skipped for now (Simon); researched 23 Dec: over budget ([report](co-living.md)) |

The watch's strength is a competition figure shown logged out (SSSB, BF, FV), which lets it say "winnable". None of these sources has one. On second-hand sites the landlord picks, so a scraper could only say "new listing", which the sites' own alerts already do.

## SKB check (Simon's yes)
SKB's "Köhistorik" (the queue time that won each flat) is not public: the link (`?a=publiceringstatistik`) redirects to `/sok-ledigt/kohistorik/`, which answers 302 with a "Sidan hittades inte" page when logged out. Stopped after 4 requests (3 GET, 1 HEAD to read the redirect, logged). What is public: average queue times "Stockholms innerstad: från 35 år", "Inre ytterstaden: från 35 år", "Yttre ytterstaden: från 30 år" (undated), viewings for the "50–60 medlemmar som har längst turordning", listings open Wednesday 08:00 to Tuesday 12:00, and the joining cost 2,250 kr (2,000 stake + 250 fee), then 1,000 kr/year stake (to 30,000) + 250 kr/year.

## Decided by Simon
- Qasa's own saved-search alerts are set up (done by Simon).
- Not now: Boio, Booli, Samtrygg, Bostad Direkt, and a Qasa scraper without consent. Co-living: skipped for now.
- Ask Qasa for written consent ([draft](qasa-consent-email.md)). If Qasa says no, or doesn't answer, weigh the trade-off below; Simon decides. Qasa said no: closed for now (below).

## If Qasa says no: the trade-off to weigh
- **For a scraper:** speed in a first-come market, and one feed with the move-in window and rent rules. It's only worth it if Qasa's own alerts turn out to be slow (daily or delayed). **Worth noting until then:** how long after a listing is published its Qasa alert arrives.
- **Against:** an explicit ban, a public repo under Simon's name, Simon's Qasa account (and its first-hand queue place, if joined) at risk, and a large owner (Blocket). It's the same reasoning that took HomeQ out.
- **If built with consent:** digest-style "new listing" alerts only, no "winnable". Qasa data stays out of the public `history.sqlite` (only seen ids in the encrypted `state.db`), as promised in the email.

## Qasa's answer and decision (17 Dec)
Qasa's support (its AI agent) answered the same day: a recurring, automated watch that fetches listing facts and links, "även om det bara är för privat bruk och utan inlogg", counts as using a technical aid to "kopiera, samla in eller skrapa" the site, which the terms forbid unless "uttryckligen har godkänts av Qasa på förhand". It gave no channel for asking that approval. HomeQ answered its consent email the same way the same day.

**Decided by Simon:** Qasa is closed for now: no scraper, Qasa's own alerts only (ideally app push; if slow, forward the alert e-mails from Simon's own inbox, which never touches Qasa's site). Back only with Qasa's written consent.

## Not verified
- Qasa's full user terms and help centre (404/403 to the fetch tool): the ban rests on the site footer. The speed and channel of Qasa's alerts and the rules of its first-hand queue are unknown.
- Booli's own pages (403). The first-come allocation of Kungsvåningen, Rikshem Direkt and Botkyrkabyggen comes from Boio's guide, not the landlords.

## Sources
[Qasa](https://qasa.com/se/sv) · [Qasa robots.txt](https://qasa.se/robots.txt) · [Boio on Blocket Bostad](https://boio.se/guide/blocket-bostad) · [Boio terms](https://boio.se/villkor) · [Boio: rentals without a queue](https://boio.se/guide/hyresratt-utan-ko-stockholm) · [Boio on Akelius](https://boio.se/guide/akelius-bostadsko) · [SKB vacant flats](https://www.skb.org/sok-ledigt/lagenheter/) · [SKB allocation](https://www.skb.org/att-soka-bostad-och-bo-hos-skb/) · [SKB membership](https://www.skb.org/mer-om-medlemskapet-i-skb/) · [Samtrygg terms](https://www.samtrygg.se/Home/Terms) · [Bostad Direkt terms](https://www.bostaddirekt.com/sv/villkor) · [Booli robots.txt](https://www.booli.se/robots.txt) · [Visit Stockholm on co-living](https://www.visitstockholm.com/live-work/your-life-stockholm/co-living-in-stockholm-i-wish-this-was-my-starting-point/)

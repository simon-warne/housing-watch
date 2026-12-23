# Plan: redesign the Sunday digest push

## Context
The push title packs in the counts of six sources and the body repeats them, then adds winning ranges for every area. In a quiet week all of it means "nothing to act on" ([BACKLOG](../BACKLOG.md), Simon 2026-12-23: "very cluttered").

## Behaviour (all examples made up)
Quiet week:

> **Week 14: nothing to apply for**
> 3 rooms you could win, but move-in is before April: Strix 2, Pax 1. From 4,000 kr.
> Full list on the Mac: 2027-W14

Busy week:

> **Week 14: 3 to apply for**
> • Strix corridor, 4,600 kr · by Mon 12 Apr
> • Farsta student flat (BF), 5,400 kr · by Wed 14 Apr
> • Solna flat (AK), 5,500 kr · new, fits
> Full list on the Mac: 2027-W14

- **Listed:** open rooms that meet the alert rules and aren't booked, by deadline (unknown last), at most 5, then "+2 more". Tags: tied, over budget, no applicants shown. Akademisk kvart has no queue: "new, fits". BF and Förvaltaren: "check queue" when the deadline is more than 48 h away (their queue is read once, then only close to the deadline), and "tied (maybe you)". SSSB rooms come from this run's list, not the 17:00 cutoff the counts use.
- **"Before April":** open, winnable or tied, watched type, rent up to `rent.max`, only the move-in is too early. SSSB only: other sources' queues are never read again for such rooms. No line at 0.
- **"Also in the full list":** open rooms that fit from the sources that never alert (SBS, Heimstaden, BF collective houses), as counts. No line at 0. Added by Claude while building: the digest is their only way to the phone.
- **Left out of the push:** seen and over-budget counts, winning ranges. They stay in the Mac file.
- **Mac file:** opens with the same block, with links; the rest is unchanged.
- Instant alerts, digest time and catch-up are unchanged.

## Steps
1. Tests first, made-up data, red output kept.
2. Code: `alerts.py`, `digest_md.py`, a deadline lookup in `history.py`.
3. Rebuild weeks 49–51 to a scratch folder and compare old and new.
4. `./scripts/check.sh`, a fresh review, then report, PRD §4, BACKLOG and STATUS. Push the branch.

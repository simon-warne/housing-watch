# SSSB relistings in the weekly digest

## Outcome

If an SSSB room disappears and returns under the same ID before Sunday, the digest includes the previous offer’s last observed top queue days in its area’s closed range. The new offer can still appear as open. This pairs the two dependent history and digest entries in the [backlog](../BACKLOG.md).

Saved snapshots confirm eight removal-and-return events across digest boundaries. They do not establish a missed range in a real week. The [reliability report](../reports/watch-reliability.md) describes the sample.

## Steps and acceptance

1. Reproduce the loss through the normal recorder and weekly digest using a synthetic listing. Remove it, return it with different top days, then rebuild the week. Verify the closed range uses the earlier value, and that the open offer and seen count each appear once under their existing counting rules.
2. Record observed SSSB availability periods in the same transaction as the observations. Cover repeat polls, retries, unchanged listing details on return, and multiple removals. Migrate a copy of the previous schema using only known dates. Preserve existing digest behavior where earlier boundaries cannot be recovered.
3. Exercise the phone summary and Mac Markdown rebuild, including removal and return on opposite sides of the weekly cutoff. Verify later observations cannot change an earlier week’s range. Run the full offline project check.

## Outcome of the plan

Simon approved the plan on 13 December 2026. The regression reproduced, both changes merged in `6fe83eb`, and the [milestone report](../reports/sssb-relisting-digest.md) records verification and rollout.

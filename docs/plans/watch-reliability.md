# Watch reliability

The six open December review items can be completed together on a feature branch using saved pages, temporary databases and fake GitHub and notification clients.

| Change | Regression to demonstrate first |
|---|---|
| Check each history table before sending alerts. | A shrinking table suppresses all sends and saves. |
| Use the existing low-floor rule when selecting unknown SSSB, BF and FV details. | With one slot left, a semi-basement gets the same priority as a ground-floor flat. |
| Scope setup-note deduplication to each source's configuration failure streak. | Repeated errors stay quiet until recovery. The same error after recovery alerts again. Preserve the private alert history and retry failed sends. |
| Restrict redirects in the three GET fetchers. | A redirect cannot send a request outside the source's allowed URLs. Verify request limits and ordinary fetches offline. |
| Select one Sunday maintenance slot for backups and keep-alive. | The regular 03:07 UTC run qualifies and 03:37 does not. Cover delayed starts and the existing backup readiness check. |
| Distinguish queued cancellations from watch timeouts in failure alerts. | A long wait with no executing job contributes nothing to the streak. An actual timeout still counts. |

Run the full check, have a fresh reviewer check the diff, and record the results. Production verification follows merge.

## Needs your call

Nothing needs you during implementation. One go covers all six changes.

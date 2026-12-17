#!/usr/bin/env bash
# Near the end of every finished main watch run (failed ones too): ping an outside check
# (healthchecks.io), so a dead trigger is noticed. No run at all means no heartbeat and no
# "run failed" alert (plan watch-hardening, Simon 2026-12-17). The check alerts Simon when no
# ping arrives for ~2 h (period 30 min, grace 90 min, set up on healthchecks.io).
# Env: HC_PING_URL (secret, holds the check's UUID: never printed). Unset or empty: no ping.
# A failed ping never fails the run.
set -u
[[ -n "${HC_PING_URL:-}" ]] || exit 0
curl -fsS -m 10 --retry 3 -o /dev/null "$HC_PING_URL" >/dev/null 2>&1 || echo "healthcheck ping failed"
exit 0

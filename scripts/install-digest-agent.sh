#!/usr/bin/env bash
# Install (or re-install) the launchd agent that builds the weekly Markdown digest on this Mac
# (M7): Sundays 17:20, `uv run python -m housing_watch.digest_md`, log in
# ~/Library/Logs/housing-watch-digest.log (paths only, never values).
#   --print      show the rendered plist, change nothing
#   --uninstall  stop and remove the agent
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
label=se.housingwatch.digest
uv=${UV:-$(command -v uv || true)}
[ -n "$uv" ] || { echo "uv not found (set UV=/path/to/uv)"; exit 1; }
plist=$(sed -e "s|@ROOT@|$root|g" -e "s|@UV@|$uv|g" -e "s|@HOME@|$HOME|g" \
  "$root/scripts/launchd/$label.plist.template")
if [ "${1:-}" = "--print" ]; then
  printf '%s\n' "$plist"
  exit 0
fi
dest="$HOME/Library/LaunchAgents/$label.plist"
domain="gui/$(id -u)"
launchctl bootout "$domain/$label" 2>/dev/null || true
if [ "${1:-}" = "--uninstall" ]; then
  rm -f "$dest"
  echo "removed $label"
  exit 0
fi
mkdir -p "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"
printf '%s\n' "$plist" > "$dest"
launchctl bootstrap "$domain" "$dest"
echo "installed $dest (Sundays 17:20). Run it now: launchctl kickstart $domain/$label"

#!/usr/bin/env bash
# Teardown for the Viewo agentic care demo: find, stop or delete every object the deploy creates (README, "Clean up").
#
#   scripts/teardown.sh <profile> --dry-run          read-only: what still exists and what bills while idle (changes nothing)
#   scripts/teardown.sh <profile>                    list, type DELETE, delete in dependency order, then re-check
#   scripts/teardown.sh <profile> --yes              the same without the prompt
#   scripts/teardown.sh <profile> --stop-only        stop apps and Lakebase compute, keep all data
#   options: --keep-secret-scope   --target <bundle target, default dev>
#
# Exit: 0 clean · 1 teardown incomplete or leftovers · 2 could not check, refused or not confirmed · 3 dry-run found demo objects
set -euo pipefail

if [ "$#" -lt 1 ] || [ "$1" = "-h" ] || [ "$1" = "--help" ]; then
  sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'
  exit 2
fi
case "$1" in
  --*) echo "First argument must be the Databricks CLI profile, for example: scripts/teardown.sh <profile> --dry-run" >&2; exit 2 ;;
esac

command -v databricks >/dev/null 2>&1 || { echo "Databricks CLI not found on PATH" >&2; exit 2; }
command -v python3 >/dev/null 2>&1 || { echo "python3 not found on PATH" >&2; exit 2; }

here="$(cd "$(dirname "$0")" && pwd)"
exec python3 "$here/teardown.py" "$@"

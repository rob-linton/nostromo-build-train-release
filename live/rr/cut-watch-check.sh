#!/bin/bash
# cut-watch-check.sh <cut-head40>: read-only check of rr/cut-watch.tsv against one cut head.
# Prints one CUT-WATCH-{CLEARED,NOT-APPLICABLE,OPEN} line per record, then CUT-WATCH-VERDICT last.
# Exit 0 no OPEN; 1 any OPEN/UNKNOWN; 2 cannot look. Logic: cut_watch_check.py beside this file.
set -uo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
exec python3 -I "$here/cut_watch_check.py" "$@" </dev/null

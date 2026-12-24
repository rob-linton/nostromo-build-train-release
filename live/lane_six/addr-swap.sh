#!/bin/bash
# L6 24 Dec 2026: addr-swap.sh <old ip> <new ip>: every file in addr-files.txt, backup beside it, atomic replace, stale key of the NEW ip removed first.
set -eu; O=$1 N=$2 TS=$(date -u +%Y%m%dT%H%M%SZ); eo=${O//./\\.} en=${N//./\\.}
while read -r f; do [ -f "$f" ] || { echo "MISSING $f"; continue; }
 cp -p "$f" "$f.bak-l6-addr-$TS"; t=$(mktemp "$(dirname "$f")/.addr.XXXXXX")
 case $f in *known_hosts*) grep -v "^$en " "$f" > "$t" || true;; *) cat "$f" > "$t";; esac
 sed -i "s/\b$eo\b/$N/g" "$t"; chmod --reference="$f" "$t"; case $f in *.sh) bash -n "$t" || { echo "SYNTAX $f"; rm -f "$t"; continue; };; esac
 mv -f "$t" "$f"; echo "$(grep -cF "$O" "$f") $(grep -cF "$N" "$f") $f"
done < /tmp/lane_six/addr-files.txt

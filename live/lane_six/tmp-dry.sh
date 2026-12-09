#!/bin/bash
# tmp-dry.sh (L6 9 Dec, XO/observer disk order 2b): DRY RUN ONLY, deletes nothing. Runs ON a build host via stdin (bash -s), niced by
# the caller. ONE du process (du -xk -d1 /tmp) sizes every top-level /tmp entry; it is killed at once if the host's 1-min load
# reaches 100 (STOP-LOAD; XO GO 03:0xZ). Entries older than 12 h (mtime of the top entry, find -maxdepth 1 -mmin +720) and with no live process
# cwd or open fd under them are counted, grouped by name prefix (the name up to the first -_. followed by 6+ alnum, digits cut).
set -u; T=/tmp; o=$(mktemp); trap 'rm -f "$o" "$o.old" "$o.live"' EXIT
l1=$(cut -d" " -f1 /proc/loadavg); [ "${l1%%.*}" -ge 100 ] && { echo "STOP-LOAD at start load1=$l1"; exit 3; }
du -xk -d1 "$T" > "$o" 2>/dev/null & D=$!
while kill -0 $D 2>/dev/null; do l1=$(cut -d" " -f1 /proc/loadavg); if [ "${l1%%.*}" -ge 100 ]; then kill $D; echo "STOP-LOAD load1=$l1 (du killed; partial)"; break; fi; sleep 5; done; wait $D 2>/dev/null
find "$T" -mindepth 1 -maxdepth 1 -mmin +720 -printf '%p\n' 2>/dev/null | sort > "$o.old"
for p in /proc/[0-9]*; do readlink $p/cwd 2>/dev/null; ls -l $p/fd 2>/dev/null | awk '{print $NF}'; done | grep -o "^$T/[^/]*" | sort -u > "$o.live"
echo "ENTRIES top=$(find "$T" -mindepth 1 -maxdepth 1 | wc -l) old12h=$(wc -l < "$o.old") live=$(wc -l < "$o.live") du-lines=$(wc -l < "$o")"
LIST=$HOME/l6-tmp-old-list.txt; : > "$LIST"
awk -v OLD="$o.old" -v LIVE="$o.live" -v T="$T" -v LIST="$LIST" '
  BEGIN { while ((getline l < OLD) > 0) old[l]=1; while ((getline l < LIVE) > 0) live[l]=1 }
  $2 == T { tot=$1; next }
  { p=$2; if (!(p in old)) { young+=$1; next } if (p in live) { lv+=$1; lvn++; next }
    n=p; sub(".*/", "", n); k=n; sub(/[-_.][0-9A-Za-z]{6,}.*$/, "", k); sub(/[0-9]+$/, "", k); if (k=="") k="(other)"
    c[k]++; s[k]+=$1; ac++; as+=$1; print $1, p > LIST }
  END { printf "TMP-TOTAL %.1f GB; old>12h not-live: %d entries %.1f GB; live (skipped): %d entries %.1f GB; younger than 12 h: %.1f GB\n", tot/1048576, ac, as/1048576, lvn, lv/1048576, young/1048576
        for (k in c) printf "PFX %8d %9.1f GB %s\n", c[k], s[k]/1048576, k }' "$o" | { read -r t; echo "$t"; sort -k3,3 -g -r | head -n 40; }
sort -n -r -o "$LIST" "$LIST"; echo "LIST $LIST $(wc -l < "$LIST") entries (kb path, largest first)"
head -n 10 "$LIST" | while read -r k f; do printf "TOP %9.1f GB %-10s %s %s\n" "$(awk -v k="$k" "BEGIN{print k/1048576}")" "$(stat -c %U "$f" 2>/dev/null)" "$(date -u -r "$f" +%m-%dT%H:%MZ 2>/dev/null)" "$f"; done
echo "DRY-DONE $(date -u +%TZ) (nothing deleted)"

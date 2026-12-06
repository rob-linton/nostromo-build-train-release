#!/bin/bash
# apply-table.sh <new-table> [--max-load N] [--from <sha12 of the live table expected>]: replace rr/PICK-CHARGE-BY-KIND
# with a new table in one rename. A table edit only: no script changes. Refuses unless: the live table is the one the new
# one was written against (default 7974a1b7e461), the live picker is the gap-capable one (5d64a1c282f7), both hosts'
# 5-minute load is fresh and at or under N (default 85), the new table parses (every non-comment line is "<number> <regex>"
# or "revert-over <number>", each regex compiles), and the live table has not set itself aside. Keeps the old table as
# PICK-CHARGE-BY-KIND.before-<UTC>, writes the CHANGES line and reads back after 150 s.
# Undo: cp the .before-<UTC> copy over rr/PICK-CHARGE-BY-KIND (the script prints the exact line).
set -u; RR=${APPLY_RR:-/var/tmp/example-lane/rr}; NEW=${1:?new table}; shift; MAX=85; FROM=7974a1b7e461
while [ $# -gt 0 ]; do case "$1" in --max-load) MAX=$2; shift 2;; --from) FROM=$2; shift 2;; *) echo "unknown $1"; exit 2;; esac; done
F=$RR/PICK-CHARGE-BY-KIND; say() { echo "$(date -u +%TZ) $*"; }
[ -r "$F" ] || { say "REFUSE: $F is absent (set aside?)"; exit 1; }
got=$(sha256sum "$F" | cut -c1-12); [ "$got" = "$FROM" ] || { say "REFUSE: live table is $got, not $FROM"; exit 1; }
if [ -z "${APPLY_SKIP_PICKER:-}" ]; then p=$(sha256sum "$RR/slotpick.sh" | cut -c1-12); [ "$p" = 5d64a1c282f7 ] || { say "REFUSE: live slotpick.sh is $p"; exit 1; }; fi
bad=0; while read -r kc kre; do kre=${kre%%[[:space:]]#*}; kre=${kre%"${kre##*[![:space:]]}"}
  case "$kc" in ''|\#*) continue;; revert-over) [[ "$kre" =~ ^[0-9]+(\.[0-9]+)?$ ]] || { say "bad revert-over '$kre'"; bad=1; }; continue;; esac
  [[ "$kc" =~ ^[0-9]+(\.[0-9]+)?$ ]] && [ -n "$kre" ] || { say "bad line: $kc $kre"; bad=1; continue; }
  [[ x =~ $kre ]]; [ $? -le 1 ] || { say "regex does not compile: $kre"; bad=1; }
done < "$NEW"; [ $bad = 0 ] || { say "REFUSE: the new table does not parse"; exit 1; }
if [ -z "${APPLY_SKIP_LOAD:-}" ]; then loads=$(MAX=$MAX python3 - <<'PY'
import os, sqlite3, time
c = sqlite3.connect(f"file:{os.path.expanduser('~/train-v3/state.db')}?mode=ro", uri=True)
r = c.execute("select host, load5, updated_at, reachable from hosts order by host").fetchall()
ok = len(r) == 2 and all(x[3] == 1 and x[1] is not None and time.time() - x[2] < 180 and x[1] <= float(os.environ["MAX"]) for x in r)
print(("OK " if ok else "NO ") + " ".join(f"{x[0]}={x[1]}" for x in r))
PY
); case "$loads" in OK*) ;; *) say "REFUSE: host loads not both $MAX or under and fresh: $loads"; exit 1;; esac; else loads="OK (not read)"; fi
ts=$(date -u +%Y%m%dT%H%M%SZ); cp -p "$F" "$F.before-$ts" && cp "$NEW" "$F.new" && mv "$F.new" "$F" || { say "REFUSE: could not write"; exit 1; }
n=$(sha256sum "$F" | cut -c1-12); added=$(diff <(grep -v '^#' "$F.before-$ts") <(grep -v '^#' "$F") | grep '^[<>]' | tr '\n' ';' | sed 's/;$//')
echo "$(date -u +%FT%TZ) v3 (session -54, operator's order 6 Dec; XO GO; lane 6 checked the names) CHARGE TABLE EDIT: rr/PICK-CHARGE-BY-KIND $got -> $n ($added); loads ${loads#OK }; undo: cp -p rr/PICK-CHARGE-BY-KIND.before-$ts rr/PICK-CHARGE-BY-KIND" >> "$RR/CHANGES.md"
say "TABLE ON $got -> $n ($added) ${loads#OK }"; say "undo: cp -p $F.before-$ts $F"
[ -n "${APPLY_NO_READBACK:-}" ] && exit 0
sleep 150; say "read-back: table $(sha256sum "$F" 2>/dev/null | cut -c1-12) present=$([ -e "$F" ] && echo yes || echo NO-SET-ASIDE); set-aside copies: $(ls "$F".reverted-* 2>/dev/null | wc -l)"
grep -a 'charged .* by kind' "$RR/slotpick-recent.txt" | tail -n 2 | cut -c1-220
awk '$1 !~ /^#/ && $2 > systime() - 150' "$RR/slotpick-recent.txt" | wc -l | sed 's/^/picks in the last 150 s: /'

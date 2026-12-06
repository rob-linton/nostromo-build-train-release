#!/bin/bash
# restore-table.sh <set-aside table file> [--max-load N] [--want <sha12>]: put a charge table that the picker set aside
# (rr/PICK-CHARGE-BY-KIND.reverted-<UTC>) back as rr/PICK-CHARGE-BY-KIND, in one rename. Refuses unless: no live table
# exists, the file is the expected one (default f7d9f1884ccc, table v4), it parses (check as in apply-table.sh), it carries
# a revert-over line, and both hosts' 5-minute load is fresh and at or under N (default 80). The set-aside file is kept.
# Writes the CHANGES line. Undo: rm rr/PICK-CHARGE-BY-KIND (the flat charge 10 applies again).
set -u; RR=${APPLY_RR:-/var/tmp/example-lane/rr}; SRC=${1:?the set-aside table}; shift; MAX=80; WANT=f7d9f1884ccc
while [ $# -gt 0 ]; do case "$1" in --max-load) MAX=$2; shift 2;; --want) WANT=$2; shift 2;; *) echo "unknown $1"; exit 2;; esac; done
F=$RR/PICK-CHARGE-BY-KIND; say() { echo "$(date -u +%TZ) $*"; }
[ ! -e "$F" ] || { say "REFUSE: $F exists (nothing to restore)"; exit 1; }
[ -r "$SRC" ] || { say "REFUSE: cannot read $SRC"; exit 1; }
got=$(sha256sum "$SRC" | cut -c1-12); [ "$got" = "$WANT" ] || { say "REFUSE: $SRC is $got, not $WANT"; exit 1; }
grep -qE '^revert-over [0-9]+(\.[0-9]+)?[[:space:]]*$' "$SRC" || { say "REFUSE: the table has no revert-over line"; exit 1; }
bad=0; while read -r kc kre; do kre=${kre%%[[:space:]]#*}; kre=${kre%"${kre##*[![:space:]]}"}
  case "$kc" in ''|\#*) continue;; revert-over) [[ "$kre" =~ ^[0-9]+(\.[0-9]+)?$ ]] || { say "bad revert-over '$kre'"; bad=1; }; continue;; esac
  [[ "$kc" =~ ^[0-9]+(\.[0-9]+)?$ ]] && [ -n "$kre" ] || { say "bad line: $kc $kre"; bad=1; continue; }
  [[ x =~ $kre ]]; [ $? -le 1 ] || { say "regex does not compile: $kre"; bad=1; }
done < "$SRC"; [ $bad = 0 ] || { say "REFUSE: the table does not parse"; exit 1; }
if [ -z "${APPLY_SKIP_LOAD:-}" ]; then loads=$(MAX=$MAX python3 - <<'PY'
import os, sqlite3, time
c = sqlite3.connect(f"file:{os.path.expanduser('~/train-v3/state.db')}?mode=ro", uri=True)
r = c.execute("select host, load5, updated_at, reachable from hosts order by host").fetchall()
ok = len(r) == 2 and all(x[3] == 1 and x[1] is not None and time.time() - x[2] < 180 and x[1] <= float(os.environ["MAX"]) for x in r)
print(("OK " if ok else "NO ") + " ".join(f"{x[0]}={x[1]}" for x in r))
PY
); case "$loads" in OK*) ;; *) say "REFUSE: host loads not both $MAX or under and fresh: $loads"; exit 1;; esac; else loads="OK (not read)"; fi
cp -p "$SRC" "$F.new" && mv "$F.new" "$F" || { say "REFUSE: could not write"; exit 1; }
n=$(sha256sum "$F" | cut -c1-12)
echo "$(date -u +%FT%TZ) v3 (session -54; XO GO ${RESTORE_GO:-}) CHARGE TABLE RESTORED: rr/PICK-CHARGE-BY-KIND $n put back from ${SRC##*/} (kept); the picker had set it aside at 09:58:57Z; loads ${loads#OK }; the start gap file stays set aside; undo: rm rr/PICK-CHARGE-BY-KIND" >> "$RR/CHANGES.md"
say "RESTORED $F $n (loads ${loads#OK }); undo: rm $F"

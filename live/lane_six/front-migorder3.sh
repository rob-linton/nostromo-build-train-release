#!/bin/bash
# front-migorder3.sh (L6, XO 22:5x AEDT 20 Dec): the migration watcher for #87830 #87872 #87857 #87751 (bounded 4 h).
# Every 30 s, for each watched PR in rr/automerge-queue.txt, at the queued sha:
#   stamp = the lowest migration stamp the PR adds or renames (diff vs merge-base with main, backend/migrations only)
#   HOLD  : stamp <= main's newest migration stamp -> qedit drop + rr/HOLD-<PR>.txt in both rr dirs (signer respects it)
#           + CHANGES line. Never lifted here: the PR re-stamps, then the XO's hand lifts.
#   ORDER : queued watched PRs sorted by stamp: the lowest is fronted, each next one directly after the one before.
# DRY=1 prints the decisions and edits nothing.
R=/var/tmp/example-lane/rr; Q=${Q_OVERRIDE:-$R/automerge-queue.txt}; C=$R/CHANGES; G=/home/reviewer/src/sample_project6
QE="python3 /var/tmp/lane-nine/qedit.py"; W="${W_OVERRIDE:-17830 17872 17857 17751}"; declare -A ST
say() { echo "$(date -u +%TZ) $*"; }
main_max() {
  local m; m=$(timeout 60 git -C $G ls-remote origin refs/heads/main | cut -c1-40); [ ${#m} = 40 ] || return 1
  git -C $G cat-file -e "$m^{commit}" 2>/dev/null || timeout 120 git -C $G fetch -q --no-write-fetch-head origin "$m:refs/l2sim/mw-main" || return 1
  MAIN=$m; MMAX=$(git -C $G ls-tree --name-only "$m" backend/migrations/ | sed 's#.*/##' | grep -oE '^[0-9]{14}' | sort | tail -n 1)
  [ -n "$MMAX" ]
}
stamp() {  # stamp <pr> <sha>: lowest added/renamed migration stamp, cached per sha; empty = no migration
  local p=$1 h=$2 b s; [ -n "${ST[$h]+x}" ] && { echo "${ST[$h]}"; return 0; }
  git -C $G cat-file -e "$h^{commit}" 2>/dev/null || timeout 120 git -C $G fetch -q --no-write-fetch-head origin "$h:refs/l2sim/mw-$p" || return 1
  b=$(git -C $G merge-base "$MAIN" "$h") || return 1
  s=$(git -C $G diff --name-status -M100% "$b" "$h" -- backend/migrations | awk '$1=="A"{print $2} $1 ~ /^R/{print $3}' | sed 's#.*/##' | grep -oE '^[0-9]{14}' | sort | head -n 1)
  ST[$h]=$s; echo "$s"
}
hold() {  # hold <pr> <sha> <stamp>
  local p=$1 h=$2 s=$3 line d
  line="HOLD #$p (head ${h:0:8}) placed by L6 front-migorder3 $(date -u +%Y%m%dT%H%M%SZ) on the XO's migration-order rule (22:5x AEDT 20 Dec). Reason: its migration $s sorts at or below main's newest $MMAX (main ${MAIN:0:8}), so it would apply out of order. Release: re-stamp above main's newest, then the XO's hand lifts it."
  [ "${DRY:-0}" = 1 ] && { say "DRY HOLD $p $s <= $MMAX"; return; }
  $QE $Q drop $p $h; for d in $R /home/reviewer/src/build-train/live/rr; do [ -e $d/HOLD-$p.txt ] || { printf '%s\n' "$line" > $d/HOLD-$p.txt.new && mv $d/HOLD-$p.txt.new $d/HOLD-$p.txt; }; done
  echo "$(date -u +%FT%TZ) L6 front-migorder3: HOLD #$p ${h:0:8}: migration $s <= main's newest $MMAX (${MAIN:0:8}); dropped from the queue + HOLD-$p.txt (both rr dirs)" >> $C; say "HOLD $p $s <= $MMAX"
}
for i in $(seq 1 480); do
  # XO URGENT 23:0x AEDT: #87554-#87557 are carried by #87751 (one unit); HOLD-<PR>.txt is set; any re-queue is dropped at once.
  for p in ${CARRIED:-17554 17555 17556 17557}; do h=$(awk -v p=$p '$1==p {print $2; exit}' $Q); [ -n "$h" ] || continue
    [ "${DRY:-0}" = 1 ] && { say "DRY CARRIED-DROP $p"; continue; }
    $QE $Q drop $p $h; echo "$(date -u +%FT%TZ) L6 front-migorder3: CARRIED-DROP #$p ${h:0:8} (re-queued; carried by #87751, HOLD-$p, XO 23:0x AEDT)" >> $C; say "CARRIED-DROP $p ${h:0:8}"; done
  # Observer 22:23 HOLD-17911 (the signer re-queued it at 11:54Z despite the HOLD file): drop on any re-queue until the observer lifts it.
  for p in ${OBSHELD:-17911}; do [ -e $R/HOLD-$p.txt ] || continue; h=$(awk -v p=$p '$1==p {print $2; exit}' $Q); [ -n "$h" ] || continue
    [ "${DRY:-0}" = 1 ] && { say "DRY HELD-DROP $p"; continue; }
    $QE $Q drop $p $h; echo "$(date -u +%FT%TZ) L6 front-migorder3: HELD-DROP #$p ${h:0:8} (re-queued by the signer despite rr/HOLD-$p.txt; observer 22:23 hold)" >> $C; say "HELD-DROP $p ${h:0:8}"; done
  main_max || { say "MAIN-READ-FAILED"; sleep 30; continue; }
  rows=""
  for p in $W; do
    h=$(awk -v p=$p '$1==p {print $2; exit}' $Q); [ -n "$h" ] || continue
    # 12:1xZ fix: #87830 merged 12:00:56Z, its queue line lingered, and its own migration (now main's newest) tripped the <= test.
    grep -q "AUTOMERGED #$p ${h:0:8}" $R/automerge-merged.txt 2>/dev/null && { say "MERGED-SKIP $p ${h:0:8}"; continue; }
    git -C $G merge-base --is-ancestor "$h" "$MAIN" 2>/dev/null && { say "IN-MAIN-SKIP $p ${h:0:8}"; continue; }
    s=$(stamp $p $h) || { say "STAMP-READ-FAILED $p ${h:0:8}"; continue; }
    [ -n "$s" ] || { say "NO-MIGRATION $p ${h:0:8}"; continue; }
    if [ "$s" \< "$MMAX" ] || [ "$s" = "$MMAX" ]; then hold $p $h $s; continue; fi
    rows="$rows$s $p"$'\n'
  done
  prev=""
  while read -r s p; do [ -n "$p" ] || continue
    if [ -z "$prev" ]; then
      [ "$(head -n 1 $Q | cut -d' ' -f1)" = "$p" ] || { [ "${DRY:-0}" = 1 ] && say "DRY FRONT $p ($s)" || { $QE $Q front $p; echo "$(date -u +%FT%TZ) L6 front-migorder3 qedit front $p (migration $s, lowest queued; XO order rule) rc=$?" >> $C; say "FRONT $p $s"; }; }
    else
      pl=$(grep -n "^$prev " $Q | head -n 1 | cut -d: -f1); ml=$(grep -n "^$p " $Q | head -n 1 | cut -d: -f1)
      [ -n "$pl" ] && [ "$ml" != "$((pl+1))" ] && { [ "${DRY:-0}" = 1 ] && say "DRY AFTER $p $prev" || { $QE $Q after $p $prev; echo "$(date -u +%FT%TZ) L6 front-migorder3 qedit after $p $prev (migration order) rc=$?" >> $C; say "AFTER $p $prev"; }; }
    fi
    prev=$p
  done < <(printf '%s' "$rows" | sort)
  [ "${DRY:-0}" = 1 ] && { say "DRY-PASS main=${MAIN:0:8} max=$MMAX queued:[$(printf '%s' "$rows" | sort | tr '\n' ';')]"; exit 0; }
  sleep 30
done
say "WATCH-END"

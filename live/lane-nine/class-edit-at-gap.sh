#!/bin/bash
# L9 11 Dec: generic one-gap class-file edit. Usage:
#   class-edit-at-gap.sh rm    <file> <ERE of the one line to remove> <tag-for-backup> <CHANGES text>
#   class-edit-at-gap.sh after <file> <ERE of the anchor line> <ERE the line after anchor must match> <linesfile> <tag-for-backup> <CHANGES text>
set -u
L=/var/tmp/lane-nine/autosign-timer.log; R=${CLASS_DIR:-/var/tmp/example-lane/rr}
gap() { local h n; h=$(grep -nE '^== .* round [0-9]+ ready' $L | tail -1 | cut -d: -f1); n=$(sed -n "${h}p" $L | sed -nE 's/.* round ([0-9]+) ready.*/\1/p')
  awk -v h="$h" -v n="$n" 'NR>h && $0 ~ "^== round " n " done"{f=1} END{exit !f}' $L || return 1
  pgrep -f '^python3 /var/tmp/lane-nine/autosign-l9.py --sign' >/dev/null && return 1
  pgrep -f '^bash /var/tmp/lane-nine/launch-missing.sh' >/dev/null && return 1; echo "$n"; }
MODE=$1; C=$R/$2
case "$MODE" in
  rm) PAT=$3; BT=$4; MSG=$5 ;;
  after) PAT=$3; NXT=$4; LF=$5; BT=$6; MSG=$7; [ -s "$LF" ] || { echo "ABORT: no lines file"; exit 1; } ;;
  *) echo usage; exit 2 ;;
esac
exec 9>${CLASS_LOCK:-/var/tmp/lane-nine/batch-gn/.class.lock}; flock 9
# NXT=__EOF__: the anchor must be the LAST line (append at the tail); else the line after it must match NXT.
nxt_ok() { if [ "$NXT" = __EOF__ ]; then [ "$1" -gt "$2" ]; else sed -n "$1p" "$3" | grep -qE "$NXT"; fi; }
for t in 1 2 3; do
  until N=$(gap); do sleep 2; done
  T=$(date -u +%Y%m%dT%H%M%SZ); n0=$(grep -c '' $C)
  [ "$(grep -cE "$PAT" $C)" = 1 ] || { echo "ABORT: need exactly one line matching $PAT"; exit 1; }
  if [ "$MODE" = rm ]; then
    grep -vE "$PAT" $C > $C.new.$$; want=$((n0-1))
    chk() { [ "$(grep -c '' $C.new.$$)" = $want ] && [ "$(grep -cE "$PAT" $C.new.$$)" = 0 ]; }
  else
    while IFS= read -r x; do k0=$(printf '%s' "$x" | cut -d' ' -f1); grep -qE "^${k0}( |\$)" $R/class-release.txt $R/class-members.txt $R/class-onething.txt && { echo "ABORT: $k0 already in a class file"; exit 1; }; done < "$LF"
    k=$(grep -nE "$PAT" $C | cut -d: -f1); nxt_ok $((k+1)) $n0 $C || { echo "ABORT: line after anchor does not match $NXT"; exit 1; }
    m=$(grep -c '' "$LF"); awk -v f="$LF" -v k=$k '{print} NR==k{while((getline x < f)>0) print x}' $C > $C.new.$$; want=$((n0+m))
    chk() { [ "$(grep -c '' $C.new.$$)" = $want ] && [ "$(sed -n "$((k+1)),$((k+m))p" $C.new.$$)" = "$(cat "$LF")" ] && nxt_ok $((k+m+1)) $want $C.new.$$ && diff <(grep -vxFf "$LF" $C.new.$$) $C >/dev/null; }
  fi
  chmod --reference=$C $C.new.$$
  chk || { echo "ABORT: count/placement"; rm -f $C.new.$$; exit 1; }
  cp -p $C $C.bak-l9-$BT-$T || { echo ABORT backup; rm -f $C.new.$$; exit 1; }
  gap >/dev/null || { echo "gap closed, retry $t"; rm -f $C.new.$$; continue; }
  mv $C.new.$$ $C
  echo "WROTE after round $N at $(date -u +%H:%M:%SZ): $2 $n0 -> $(grep -c '' $C)"
  echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) L9 rr/$2 at the round-$N gap: $MSG. Backup $2.bak-l9-$BT-$T" >> $R/CHANGES
  exit 0
done
echo "ABORT: 3 gaps closed"; exit 1

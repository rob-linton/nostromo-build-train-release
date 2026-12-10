#!/bin/bash
# cls-waiter-green.sh <PR> <head8> <launcher-script> <stem>...  (L9 10 Dec; orchestrator 07:0xZ: lift each class line on GREEN)
# Removes a class-release "tag:<stem>" line when that stem's row at <head8> ENDS GREEN. A row that ends any other way keeps
# its line (a red keystone fix is a new commit fronted the same way) and is reported as KEPT. A stem whose launcher is gone
# with no row at <head8> is reported NOT-STARTED and keeps its line too. Exits when every stem is decided.
P=$1; H8=$2; LS=$3; shift 3; left="$*"
R=/home/reviewer/src/build-train/train/bin/rows.py
CR=/var/tmp/example-lane/rr/class-release.txt
CH=/var/tmp/example-lane/rr/CHANGES
LOG=/var/tmp/lane-nine/cls$P-waiter.log
while [ -n "$left" ]; do
  out=$(python3 $R $P --all-heads 2>/dev/null)
  live=$(pgrep -fc "^bash $LS")
  nl=""
  for s in $left; do
    row=$(grep -E "^$s-$H8-" <<<"$out" | head -1)
    if [ -n "$row" ] && grep -q 'ended 20' <<<"$row"; then
      st=$(awk '{print $4}' <<<"$row"); rt=$(awk '{print $1}' <<<"$row")
      if [ "$st" = GREEN ]; then
        exec 9>/var/tmp/lane-nine/class-tidy/.class-release.lock; flock 9   # 10 Dec 09:03Z race fix
        line=$(grep -m1 "^tag:$s " "$CR")
        if [ -n "$line" ]; then
          old=$(md5sum "$CR" | cut -c1-8); cp -p "$CR" /var/tmp/lane-nine/class-tidy/class-release.bak-$(date -u +%Y%m%dT%H%M%SZ)-$s
          T=$(mktemp "$CR.XXXX"); grep -vxF -- "$line" "$CR" > "$T"; chmod --reference="$CR" "$T"; mv "$T" "$CR"
          new=$(md5sum "$CR" | cut -c1-8)
          echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) L9 class-release: removed 'tag:$s' (row $rt ENDED GREEN; out when they end); $old -> $new" >> "$CH"
        fi
        flock -u 9
        echo "$(date -u +%H:%M:%SZ) REMOVED tag:$s: row $rt ENDED GREEN" | tee -a "$LOG"
      else
        echo "$(date -u +%H:%M:%SZ) KEPT tag:$s: row $rt ENDED $st (not green; line stays for the fix's rows)" | tee -a "$LOG"
      fi
    elif [ -z "$row" ] && [ "$live" = 0 ]; then
      echo "$(date -u +%H:%M:%SZ) KEPT tag:$s: launcher gone, no row at $H8 (NOT-STARTED)" | tee -a "$LOG"
    else nl="$nl $s"; fi
  done
  left=$(echo $nl)
  [ -n "$left" ] && sleep 60
done
echo "$(date -u +%H:%M:%SZ) ALL-DECIDED" | tee -a "$LOG"

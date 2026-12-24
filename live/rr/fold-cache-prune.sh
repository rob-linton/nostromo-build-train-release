#!/bin/bash
# L6 24 Dec 2026 (XO order 13:24 AEDT): prune /var/tmp/l6-fold-cache. rr/fold-translate.sh unpacks about 47 MB per commit there and
# nothing removed it. Every entry can be rebuilt from git, so this only costs a re-extract. Hourly (l6-fold-cache-prune.timer).
#   Removes: <sha40> dirs made more than 48 h ago, and .tmp.*/.pruned.* leftovers older than 2 h.
#   Keeps:   an entry whose sha8 is in a build-box row that has not ended, in a running local process, or when either list cannot be read.
#   DRY=1 only prints. Log: rr/fold-cache-prune.log
set -u; B=${L6_FOLD_CACHE:-/var/tmp/l6-fold-cache}; H=${KEEP_MIN:-2880}; RR=/var/tmp/example-lane/rr; LOG=$RR/fold-cache-prune.log
say(){ echo "$(date -u +%FT%TZ) $*" | tee -a "$LOG"; }
[ -d "$B" ] && [ ! -L "$B" ] || { say "NO-LOOK $B is not a directory"; exit 2; }
exec 9>"$RR/fold-cache-prune.lock"; flock -n 9 || exit 0
live=$(timeout 90 bash $RR/lane_six-durable/rlog.sh 'for f in $(find . -maxdepth 1 -name "*.log" -mmin -4320); do t=$(tail -c 500 "$f"); case "$t" in *DETACHED-END*|*NOT-RUN*) ;; *) echo "$f";; esac; done; echo LIST-END' 2>/dev/null) || live=
grep -q '^LIST-END' <<< "$live" || { say "NO-LOOK the build box's row list could not be read; nothing removed"; exit 2; }
procs=$(ps -eo args) || { say "NO-LOOK ps failed; nothing removed"; exit 2; }
n=0 k=0
while IFS= read -r d; do
  s=$(basename "$d"); [[ "$s" =~ ^[0-9a-f]{40}$ ]] || continue
  if grep -qF -- "${s:0:8}" <<< "$live"$'\n'"$procs"; then k=$((k+1)); continue; fi
  n=$((n+1)); [ -n "${DRY:-}" ] && continue
  p="$B/.pruned.$s.$$"; mv -T -- "$d" "$p" && rm -rf -- "$p"
done < <(find "$B" -mindepth 1 -maxdepth 1 -type d -mmin +"$H" -name '[0-9a-f]*')
[ -n "${DRY:-}" ] || find "$B" -mindepth 1 -maxdepth 1 -type d \( -name '.tmp.*' -o -name '.pruned.*' \) -mmin +120 -exec rm -rf -- {} +
say "PRUNE${DRY:+-DRY} removed=$n kept-in-use=$k left=$(find "$B" -mindepth 1 -maxdepth 1 -type d | wc -l) free=$(df -h --output=avail /var/tmp | tail -1 | tr -d ' ')"

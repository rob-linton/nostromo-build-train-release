#!/bin/bash
# repoint-ip.sh <old-ip> <new-ip> <tag> [--apply]   (L9 2 Dec, build-fleet move: MOVE-092118698786.md step 6; L6's files on L6's GO)
# Repoints every live node_c file that names a build host's IP literally. Per file: cp -p to <file>.bak-<tag>, edit a COPY, bash -n the
# copy (shell files), then mv over the live file (atomic; a running reader keeps its old inode). known_hosts-interim: the old IP's
# line is replaced by "<new-ip> <key from lane-fleet/<host>/known_hosts>" (the console-pinned key bh.sh wrote), never a keyscan.
# Default is a DRY run: prints each file's changed lines and changes nothing. Exit 3 = a check failed, nothing after it written.
# Revert: for f in <files>; do mv "$f.bak-<tag>" "$f"; done
set -u; O=${1:?old ip}; N=${2:?new ip}; TAG=${3:?tag}; AP=${4:-}; T=${REPOINT_ROOT:-/var/tmp}   # REPOINT_ROOT: test fixtures only
[[ "$O" =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ && "$N" =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ ]] || { echo "bad ip"; exit 2; }
case "$O" in 198.51.100.66) H=worker_a;; 198.51.100.15) H=worker_b;; *) H=${REPOINT_HOST:?set REPOINT_HOST for this ip};; esac
FILES=(${REPOINT_FILES:-example-lane/rr/rcmd-l6.sh example-lane/rr/queueprobe.sh example-lane/rr/pg2-drain-restart.sh example-lane/rr/ssh-interim.sh
  example-lane/rr/hostsar.sh example-lane/rr/poll-detached.sh example-lane/rr/ec2-cancel-queued.sh example-lane/arm_worker/hostselchain-par-l9.sh
  example-lane/arm_worker/hostselchain.sh example-lane/arm_worker/hostselchain-par.sh build-train/ec2/env-worker_a.sh build-train/ec2/env-worker_b.sh
  build-train/ec2/env.sh})
KH=${REPOINT_KH:-build-train/ec2/known_hosts-interim}; PIN=${REPOINT_PIN:-$T/lane-fleet/$H/known_hosts}
oe=${O//./\\.}; n=0
for f in "${FILES[@]}"; do
  p=$T/$f; [ -f "$p" ] || { echo "MISSING $p"; exit 3; }
  grep -q "$oe" "$p" || continue
  c=$(dirname "$p")/.$(basename "$p").repoint; cp -p "$p" "$c"; sed -i "s/\b$oe\b/$N/g" "$c"
  case "$p" in *.sh) bash -n "$c" || { echo "SYNTAX $p"; rm -f "$c"; exit 3; };; esac
  grep -q "$oe" "$c" && { echo "LEFT $p still names $O"; rm -f "$c"; exit 3; }
  diff <(grep -n "$oe" "$p") <(grep -n "$N" "$c") | sed "s#^#  $f #" | grep -E '^  .* [<>] '; n=$((n + 1))
  if [ "$AP" = --apply ]; then cp -p "$p" "$p.bak-$TAG" && mv "$c" "$p" && echo "APPLIED $f"; else rm -f "$c"; fi
done
p=$T/$KH; [ -s "$PIN" ] || { echo "no pinned key for $H at $PIN (run bh.sh $H pin first)"; exit 3; }
key=$(awk 'NR == 1 {print $2, $3}' "$PIN"); [[ "$key" == ssh-0720c8b\ * ]] || { echo "pinned key unreadable"; exit 3; }
grep -q "^$oe " "$p" || { echo "known_hosts: no line for $O"; exit 3; }
c=$(dirname "$p")/.$(basename "$p").repoint; awk -v o="$O" -v l="$N $key" '$1 == o {print l; next} {print}' "$p" > "$c"
echo "  $KH: line '$O ...' -> '$N $(cut -c1-30 <<< "$key")...'"; n=$((n + 1))
if [ "$AP" = --apply ]; then cp -p "$p" "$p.bak-$TAG" && chmod --reference="$p" "$c" && mv "$c" "$p" && echo "APPLIED $KH"; else rm -f "$c"; fi
echo "$([ "$AP" = --apply ] && echo APPLIED || echo DRY) $n file(s): $O -> $N (tag $TAG)"

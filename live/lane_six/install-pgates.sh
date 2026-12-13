#!/usr/bin/env bash
# install-pgates.sh: install the api-one + parallel-gates staging (/tmp/lane_six/pgates-stage) into rr/. Each file: backup (cp -p),
# a prepared copy in the same directory with the live mode, bash -n, then an atomic rename over the live name (new inode, so a
# running bash that is reading the old file keeps reading the old file). Refuses if any live file moved since the snapshot.
set -u
RR=/var/tmp/example-lane/rr
ST=/tmp/lane_six/pgates-stage
S=$(date -u +%Y%m%dT%H%M%SZ)
dest() {
  case "$1" in
    queue-X-cut33pp.sh) echo "$RR/queue-X-cut33pp.sh" ;;
    *) echo "$RR/lintcut/$1" ;;
  esac
}
bad=0
for f in gates34-sched.sh sched-wholesuite-grade.sh sched-wholesuite-v2.sh sched-a5int.sh sched-api4h.sh queue-X-cut33pp.sh; do
  if ! cmp -s "$ST/live/$f" "$(dest "$f")"; then echo "LIVE-MOVED $f"; bad=1; fi
done
if [ -e "$(dest api-one.sh)" ]; then echo "API-ONE-EXISTS"; bad=1; fi
if [ "$bad" != 0 ]; then echo "INSTALL-REFUSED"; exit 1; fi
ref_mode=$(stat -c %a "$RR/lintcut/sched-api4h.sh")
for f in api-one.sh gates34-sched.sh sched-wholesuite-grade.sh sched-wholesuite-v2.sh sched-a5int.sh sched-api4h.sh queue-X-cut33pp.sh; do
  d=$(dest "$f")
  if [ -e "$d" ]; then m=$(stat -c %a "$d"); cp -p "$d" "$d.bak-l6-pgates-$S"; else m=$ref_mode; fi
  cp "$ST/$f" "$d.new-l6pg"
  chmod "$m" "$d.new-l6pg"
  if ! bash -n "$d.new-l6pg"; then echo "BASH-N-FAIL $f (stopped; earlier files are installed)"; exit 2; fi
  mv "$d.new-l6pg" "$d"
  echo "INSTALLED $f mode=$m sha=$(sha256sum "$d" | cut -c1-8) bak=.bak-l6-pgates-$S"
done
echo "INSTALL-DONE $S"

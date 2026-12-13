#!/bin/bash
# install-stage.sh <stage-dir> <tag> <prove-script> <changes-line>: L9 13 Dec. Swap stage/autosign-l9.py live at a signer gap, only if
# live is still byte-identical to stage/live-copy.py; .bak; read-back cmp; prove on bak vs live; CHANGES lines in both files.
set -u; S=$1; TAG=$2; PR=$3; MSG=$4; LV=/var/tmp/lane-nine/autosign-l9.py
for i in $(seq 1 300); do
  if bash /var/tmp/lane-nine/between-rounds.sh >/dev/null 2>&1; then
    cmp -s $LV $S/live-copy.py || { echo "LIVE MOVED since staging: abort"; exit 2; }
    B=$LV.bak-$TAG-$(date -u +%H%M%S); cp -p $LV $B; cp $S/autosign-l9.py $LV.$TAG.new && mv $LV.$TAG.new $LV
    cmp -s $LV $S/autosign-l9.py || { echo "READBACK FAILED"; exit 3; }
    M=$(md5sum $LV | cut -c1-8); echo "INSTALLED $(date -u +%TZ) md5 $M bak $B"
    python3 -I $S/$PR $B $LV | tail -1
    L="$(date -u +%FT%TZ) $MSG md5 $M, bak $B"; echo "$L" >> /var/tmp/lane-nine/CHANGES.md; echo "$L" >> /var/tmp/example-lane/rr/CHANGES; exit 0
  fi; sleep 6
done; echo TIMEOUT

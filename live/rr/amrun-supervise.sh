#!/bin/bash
# amrun-supervise.sh (L6 12 Dec ~19:0xZ, XO panel MAJOR 2: "the integration merge runner ... under a systemd --user unit with
# Restart=always"). Run by train-int-merge.service as:  one-copy.sh int-merge /bin/bash amrun-supervise.sh bash /var/tmp/lane-nine/amrun.sh
# It keeps the start rule the signer timer used (autosign-timer.sh): run amrun.sh when the int queue has a line, no amrun.sh runs,
# and /var/tmp/lane-nine/AMRUN-STOPPED is absent (amrun.sh writes it on a loop rc=2; a person removes it). Then wait 60 s and look again.
# The trailing args put the string "bash /var/tmp/lane-nine/amrun.sh" in THIS process's command line, so the signer timer's
# `pgrep -f 'bash /var/tmp/lane-nine/amrun.sh'` always sees a runner and never starts an unsupervised setsid copy.
# Plain English: one supervised loop now starts the integration merge runner; systemd restarts the loop if it dies.
set -u; D=${AMRUN_D:-/var/tmp/lane-nine}; Q=${AMRUN_Q:-/var/tmp/example-lane/rr/automerge-queue-int.txt}; L=$D/amrun.log
[ "$#" -ge 2 ] || { echo "usage: amrun-supervise.sh bash /var/tmp/lane-nine/amrun.sh" >&2; exit 2; }
echo "$(date -u +%TZ) amrun-supervise start pid $$ (train-int-merge.service)" >> $L
while :; do
  if [ -e $D/AMRUN-STOPPED ]; then :
  elif grep -qE '^[0-9]' $Q 2>/dev/null && ! pgrep -f "${AMRUN_PGREP:-^bash /var/tmp/lane-nine/amrun\.sh$}" >/dev/null; then
    "$@" </dev/null; rc=$?; [ $rc = 0 ] || echo "$(date -u +%TZ) amrun-supervise: amrun.sh rc=$rc" >> $L
  fi
  sleep "${AMRUN_SUPERVISE_SLEEP_S:-60}"
done

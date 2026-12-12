#!/bin/bash
# XO 2 Dec: one shared ssh-agent for build-train scripts (was one agent + one SSM fetch per call).
# Idempotent; flock-guarded. Key piped SSM -> ssh-add, never printed.
set -uo pipefail; umask 077
SH=${BUILD_AGENT_SOCK:-/run/user/$(id -u)/nostromo-build.agent}   # override only for tests
UNIT=${BUILD_AGENT_UNIT:-train-build-agent.service}
KEY_SSM=/nottracked/example-observer/ssh-nostromo-build-node_c-0720c8b.txt
SSM=$/nonexistent/review/credential-helper-disabled
exec 9>/run/user/$(id -u)/nostromo-build.agent.lock; flock -w 60 9 || { echo "STOP: lock"; exit 1; }
if SSH_AUTH_SOCK=$SH ssh-add -l >/dev/null 2>&1; then echo "UP $SH"; exit 0; fi
SSH_AUTH_SOCK=$SH ssh-add -l >/dev/null 2>&1; rc=$?
# L9 12 Dec (optimiser YES): never start our own agent. A stray one outside systemd blocks the unit's start (its
# ExecStartPre refuses while any agent answers). When none answers, ask systemd for the unit and wait for its key
# (the unit's ExecStartPost runs this script after its agent is up, so it sees rc 1 there, never 2, and loads the key below).
if [ $rc -eq 2 ]; then
  flock -u 9; exec 9>&-
  systemctl --user start --no-block "$UNIT" 2>/dev/null || { echo "STOP: could not start $UNIT"; exit 1; }
  for i in $(seq 1 120); do SSH_AUTH_SOCK=$SH ssh-add -l >/dev/null 2>&1 && { echo "STARTED-BY-UNIT $SH"; exit 0; }; sleep 0.25; done
  echo "STOP: $UNIT gave no key within 30 s"; exit 1
fi
python3 -I $SSM get $KEY_SSM --out - 2>/dev/null | SSH_AUTH_SOCK=$SH ssh-add -q - 2>/dev/null || { echo "STOP: key not loaded"; exit 1; }
SSH_AUTH_SOCK=$SH ssh-add -l >/dev/null 2>&1 && echo "STARTED $SH" || { echo "STOP: no key in agent"; exit 1; }

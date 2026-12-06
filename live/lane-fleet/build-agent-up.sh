#!/bin/bash
# XO 2 Dec: one shared ssh-agent for build-train scripts (was one agent + one SSM fetch per call).
# Idempotent; flock-guarded. Key piped SSM -> ssh-add, never printed.
set -uo pipefail; umask 077
SH=/run/user/$(id -u)/nostromo-build.agent
KEY_SSM=/nottracked/example-observer/ssh-nostromo-build-node_c-0720c8b.txt
SSM=$/nonexistent/review/credential-helper-disabled
exec 9>/run/user/$(id -u)/nostromo-build.agent.lock; flock -w 60 9 || { echo "STOP: lock"; exit 1; }
if SSH_AUTH_SOCK=$SH ssh-add -l >/dev/null 2>&1; then echo "UP $SH"; exit 0; fi
SSH_AUTH_SOCK=$SH ssh-add -l >/dev/null 2>&1; rc=$?
if [ $rc -eq 2 ]; then rm -f "$SH"; ssh-agent -a "$SH" >/dev/null || { echo "STOP: agent"; exit 1; }; fi
python3 -I $SSM get $KEY_SSM --out - 2>/dev/null | SSH_AUTH_SOCK=$SH ssh-add -q - 2>/dev/null || { echo "STOP: key not loaded"; exit 1; }
SSH_AUTH_SOCK=$SH ssh-add -l >/dev/null 2>&1 && echo "STARTED $SH" || { echo "STOP: no key in agent"; exit 1; }

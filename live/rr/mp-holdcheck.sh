#!/usr/bin/env bash
# mp-holdcheck.sh <PR> [main|integration]: the pre-squash hold re-read for merge-pinned.sh (main) and merge-int.sh / merge-int-l9.sh
# (integration). Prints one STOP line and exits 6 when ANY hold applies:
#   rr/HOLD-ALL; rr/HOLD-MAIN (main) or rr/HOLD-INTEGRATION (integration; an exact line "EXEMPT <PR>" in it lets that PR through,
#   as automerge-l9.sh does before its sim); rr/HOLD-<PR>.txt (exact name; a renamed .released-* / .lifted-* file is not a hold),
#   or a label on the PR whose name contains "hold" (hold, train-hold, ...: the same rule automerge-l9.sh applies before its sim).
# Fails closed: if the labels cannot be read, that is a STOP too (exit 6). Exit 0 = no hold.
# L6 18 Dec (XO order ~10:48Z, MAJOR false-merge path): #87546 merged at 10:45:47Z through rr/HOLD-17546.txt, placed at 10:43:01Z
# during the ~5-minute premerge sim, because merge-pinned.sh re-read only HOLD-ALL and HOLD-MAIN at squash time.
# Test: test-mp-holdcheck.sh. Overrides for the test only: MP_RR (hold dir), MP_GH (gh command).
set -u
PR=${1:?pr}; TGT=${2:-main}; RR=${MP_RR:-/var/tmp/example-lane/rr}; GH=${MP_GH:-gh}
cd "${MP_REPO:-/home/reviewer/src/sample_project6}" 2>/dev/null || { echo "STOP hold re-read: repo dir missing (fail closed)"; exit 6; }   # gh needs the repo as cwd
files() { local hf; for hf in HOLD-ALL "HOLD-$PR.txt" $([ "$TGT" = main ] && echo HOLD-MAIN || echo HOLD-INTEGRATION); do
  [ -e "$RR/$hf" ] || continue
  [ "$hf" = HOLD-INTEGRATION ] && grep -qxF "EXEMPT $PR" "$RR/$hf" 2>/dev/null && continue
  echo "STOP $hf present at squash time: $(head -c 120 "$RR/$hf" | tr '\n' ' ')"; exit 6; done; }
case "$TGT" in main|integration) ;; *) echo "STOP hold re-read: bad target '$TGT'"; exit 6;; esac
case "$PR" in ''|*[!0-9]*) echo "STOP hold re-read: bad PR number '$PR'"; exit 6;; esac
files
lj=$($GH pr view "$PR" --json labels -q '[.labels[].name]|join(",")' 2>/dev/null) || { echo "STOP hold re-read: labels of #$PR unreadable at squash time (fail closed)"; exit 6; }
hl=$(printf '%s' "$lj" | tr ',' '\n' | grep -i hold | paste -sd, -)
[ -n "$hl" ] && { echo "STOP hold label at squash time: $hl"; exit 6; }
# The file is re-read once more AFTER the gh call (about 1 s), so a hold written while gh ran is still seen.
files
exit 0

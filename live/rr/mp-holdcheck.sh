#!/usr/bin/env bash
# mp-holdcheck.sh <PR>: the pre-squash hold re-read for merge-pinned.sh. Prints one STOP line and exits 6 when ANY hold applies:
#   rr/HOLD-ALL, rr/HOLD-MAIN, rr/HOLD-<PR>.txt (exact name; a renamed .released-* / .lifted-* file is not a hold),
#   or a label on the PR whose name contains "hold" (hold, train-hold, ...: the same rule automerge-l9.sh applies before its sim).
# Fails closed: if the labels cannot be read, that is a STOP too (exit 6). Exit 0 = no hold.
# L6 18 Dec (XO order ~10:48Z, MAJOR false-merge path): #87546 merged at 10:45:47Z through rr/HOLD-17546.txt, placed at 10:43:01Z
# during the ~5-minute premerge sim, because merge-pinned.sh re-read only HOLD-ALL and HOLD-MAIN at squash time.
# Test: test-mp-holdcheck.sh. Overrides for the test only: MP_RR (hold dir), MP_GH (gh command).
set -u
PR=${1:?pr}; RR=${MP_RR:-/var/tmp/example-lane/rr}; GH=${MP_GH:-gh}
case "$PR" in ''|*[!0-9]*) echo "STOP hold re-read: bad PR number '$PR'"; exit 6;; esac
for hf in HOLD-ALL HOLD-MAIN "HOLD-$PR.txt"; do
  [ -e "$RR/$hf" ] && { echo "STOP $hf present at squash time: $(head -c 120 "$RR/$hf" | tr '\n' ' ')"; exit 6; }
done
lj=$($GH pr view "$PR" --json labels -q '[.labels[].name]|join(",")' 2>/dev/null) || { echo "STOP hold re-read: labels of #$PR unreadable at squash time (fail closed)"; exit 6; }
hl=$(printf '%s' "$lj" | tr ',' '\n' | grep -i hold | paste -sd, -)
[ -n "$hl" ] && { echo "STOP hold label at squash time: $hl"; exit 6; }
# The file is re-read once more AFTER the gh call (about 1 s), so a hold written while gh ran is still seen.
for hf in HOLD-ALL HOLD-MAIN "HOLD-$PR.txt"; do
  [ -e "$RR/$hf" ] && { echo "STOP $hf present at squash time: $(head -c 120 "$RR/$hf" | tr '\n' ' ')"; exit 6; }
done
exit 0

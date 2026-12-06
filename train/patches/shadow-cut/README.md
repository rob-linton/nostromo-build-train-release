# The picker hands the shadow the ledger lines it cuts

For lane 6's file (`rr/slotpick.sh`), proposed for after the release 37 cut, together with cutting the ledger by age
instead of by line count (`docs/SCHEDULER.md`, "Found in the shadow"). Not installed.

Why: after a pick the bash picker cuts its ledger to 600 lines, and the shadow engine runs after that cut, so on a pick
the engine cannot see every start the bash decision counted. On 6 December four shadowed picks in 57 differed for that
reason alone.

`python3 make-patched.py <picker> <out>` writes the picker with two changed lines (the cut, and the shadow function's
export line). The engine side is in `train/sched/pick.py` from the `head-rule` branch on (`SCHED_V3_BASH_CUT`).

Test: `bash train/sched/tests/shadow-trim.sh` is red in case A on the unpatched picker (the reproduction) and green on
the patched one: `bash train/sched/tests/shadow-trim.sh --patched`.

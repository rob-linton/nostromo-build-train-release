# A275: the Dart overlap check runs ahead of the merge loop

Why: `dart-overlap.sh` runs inside the merge step, about 100 s a time, and everything behind it in main's queue waits. 25 Dec 2026: 22 of the 60 minutes
to 21:53 AEDT, 24 signed changes waiting, the 3-hour time to merge at 65 minutes (alarm 45).

- `dart-overlap.sh` (on live 28dacf0d02ddfdfd): a PASS leaves a receipt; a later run with the same inputs uses it. Inputs: the head, the branch, the packages, the
  Flutter pin, and main's version of every `.dart`, `.yaml`, `.lock` and `.arb` file of the packages. Any of them changed on main = the check runs as before.
  Nothing is given up (the observer's condition, 25 Dec 21:58 AEDT). Off: `rr/DARTOV-RECEIPTS-OFF`.
- `dart-overlap-ahead.sh` (new, a service): asks for the first 8 main changes in the merge queue, three at once. Off: `rr/DARTOV-AHEAD-OFF`.
- `replay.py`, 24 h to 21:59 AEDT 25 Dec: 67 of 96 runs ready at their turn, 71 of 101 held minutes saved. It assumes the change was in the queue 110 s
  before its turn. The wider form (only the change's own files) gives 84 and 89: dropped, it lets a change in another file through.
- Tested on #89780 on the build machine: 77 s first, 0 s from the receipt, 64 s with receipts off, 49 s in full once the app had changed on main.
  The loop was tested with a stand-in check. Not tested before the install: a later main with the app unchanged.

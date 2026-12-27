# gitleaks-step: the pinned gitleaks for one gate step

State: STAGED 27 Dec 2026 11:00 AEDT, with the observer to read. Not installed.

- **Fault.** `scripts/test-secrets-gate.sh` fails one arm on the build machine: `/usr/bin/gitleaks` (Ubuntu's own build) blocks Amazon's published
  sample key, which the pinned 8.30.1 allows. #90827 waits for this gate only (row `l6gt20827-ebd4b71d-o`).
- **Change.** `rr/queue-X-gaterow.sh` (lane 6's file, base 059f663ca0a04548): that one step runs with `PATH=/home/builduser/bin:<system folders>` in
  its own command, after the program's path, version and sha256 were printed and compared. Other bytes or no file: the step is red and the gate
  does not run. No other gate's step text changes. The observer said no to that folder in every row's PATH (27 Dec 10:40 AEDT).
- **The number** 1a7c0f8b753934c6...: the program unpacked from `gitleaks_8.30.1_linux_x64.tar.gz` after its sha256 4cfbd04267c0c8fb... was checked.
- **Test.** `fixture.sh <launcher>` with `base.sh` (the live file) beside it, `GL=` the real program and `WT=` a checkout of #90827's head.
  Patch 13 of 13; the live file fails 10 of the 13.
- **Still needed.** One signer line (lane 9): the bare-command rule does not match a command with a `PATH=` prefix. It goes to the observer first.
- **Undo.** Put the `.bak` back.

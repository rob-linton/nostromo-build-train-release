# cloud-cli-step: the real aws and az for the two deploy-lane-refusal tests

State: STAGED. The observer's yes, 27 Dec 2026 11:13 AEDT, with one condition (az reaches nothing outside), met at 11:16. Lane 9 read it as second
reader. Lane 6 installs it after noon. Nothing installed yet.

- **Fault.** `deploy/cloudformation/tests/deploy-lane-refusal-test.sh` and `deploy/azure/tests/deploy-lane-refusal-test.sh` pass on the build
  machine but skip their arm with the real program: neither `aws` nor `az` is there. The signer wants two "REAL CLI" lines, so #90537, #90962 and
  #90043 cannot be signed. They stay out of release 44 if this is not in by 30 December 12:00.
- **Part 1**, `install-cloud-cli.sh` (on the build machine, as builder, no root): aws 2.31.35 and az 2.90.0 from the makers' own archives, both
  sha256-checked, into the new read-only folder `/home/builduser/opt/cloud-cli-aws2.31.35-az2.90.0` (870 MB). On nobody's PATH. It prints the
  folder's own sha256: 1ffa96177b05eb80... on two separate installs. The AWS key's fingerprint was compared with AWS's own install page (the observer, 11:13).
- **Part 2**, `rr/queue-X-gaterow.sh` (lane 6's file, base 83178e6a16626437, that is with `gitleaks-step` in): these two steps only get the
  folder LAST on PATH, in their own command. Before the test every file of the folder is hashed (2 s), and no system folder may hold
  either name. Anything else: the step is red and the test does not run. The check never uses the word PATH: the signer refuses it outside the command.
- **What the programs reach.** The tests give both made-up keys. aws: only 127.0.0.1 (traced; the tests turn the machine's metadata address
  off). az: the wrapper switches the telemetry off and
  sends every other address to a closed port of the machine itself. Without that it downloads Microsoft's newest version number on its first run in an
  empty home folder, and it has no switch for it. Traced 27 Dec 11:16: only 127.0.0.1.
- **Test.** `fixture.sh <launcher>` with `base.sh` (the live file) beside it, `CC=` an installed folder, `WT=` a checkout of #90962's head: patch 35 of
  35, with both real tests. Not proven yet: that both programs start on the build machine itself; the first row there shows it.
- **Still needed.** Two signer literals (lane 9): the bare-command rule does not match a `PATH=` prefix.
- **Undo.** Put the `.bak` back. The folder harms nobody and can stay.

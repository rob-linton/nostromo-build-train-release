# cloud-cli-step: the real aws and az for the two deploy-lane-refusal tests

State: STAGED 27 Dec 2026 11:13 AEDT, with the observer and lane 9 to read. Nothing installed.

- **Fault.** `deploy/cloudformation/tests/deploy-lane-refusal-test.sh` and `deploy/azure/tests/deploy-lane-refusal-test.sh` pass on the build
  machine but skip their arm with the real program: neither `aws` nor `az` is there. The signer wants two "REAL CLI" lines, so #90537, #90962 and
  #90043 cannot be signed. They stay out of release 44 if this is not in by 30 December 12:00.
- **Part 1**, `install-cloud-cli.sh` (on the build machine, as builder, no root): aws 2.31.35 and az 2.90.0 from the makers' own archives, both
  sha256-checked, into the new read-only folder `/home/builduser/opt/cloud-cli-aws2.31.35-az2.90.0` (870 MB). On nobody's PATH. It prints the
  folder's own sha256: 52a279e9b657c417... on two separate installs.
- **Part 2**, `rr/queue-X-gaterow.sh` (lane 6's file, base 059f663ca0a04548; it also applies after `gitleaks-step`): these two steps only get the
  folder LAST on PATH, in their own command. Before the test every file of the folder is hashed (2 s) and both names must resolve to it.
  Anything else: the step is red and the test does not run.
- **What the programs reach.** The tests give both made-up keys. aws: only 127.0.0.1 (traced; the tests turn the machine's metadata address
  off). az: the wrapper switches the telemetry off (its connection is gone in the trace). One connection stays: on the first run in an empty home
  folder az downloads Microsoft's public version number (`azcliprod.blob.core.windows.net`, port 443). It has no switch.
- **Test.** `fixture.sh <launcher>` with `base.sh` (the live file) beside it, `CC=` an installed folder, `WT=` a checkout of #90962's head: patch 33 of
  33, with both real tests. Not proven yet: that both programs start on the build machine itself; the first row there shows it.
- **Still needed.** Two signer literals (lane 9): the bare-command rule does not match a `PATH=` prefix.
- **Undo.** Put the `.bak` back. The folder harms nobody and can stay.

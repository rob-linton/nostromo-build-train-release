# auto-one: place a shell unit's own test (17 Dec 2026)

**State: staged, not installed.** Owner of `rr/auto-one.sh`: lane 6, which reviews and installs it.

**Defect** (found on #87260; lane 6 read the cause). The signer's reason "T: unit deploy/x.sh: no green gate row T:test-x at this head
(its own test)" matched no form in auto-one's planner, so it was logged "not placeable here" and the change waited for a person.
694 log lines, 46 distinct PRs since 12 Dec. How long each waited is not measured.

**Change.**
1. The label is mapped to the one script in the head's `scripts/local-gates.tsv` that has it, then takes the same road as a
   "gate=<script>" reason (arguments, carry check, strip exemption). No script or several: nothing placed, a note says a hand row is
   needed. Of the 46 PRs, 27 had only labels with exactly one script (read at #87260's head); 19 had a label with none.
2. The carry reader (`cv9`) knew only `scripts/` tokens. It now reads every path form `queue-X-gaterow.sh` accepts. Without this, change 1
   would launch a waiting `deploy/` gate again, and re-run a red one at each re-look.

Off switch for change 1: `AUTOONE_OWNGATE=0`.

| | sha256 (first 16) |
|---|---|
| live file it was made from | b4ac9e6ed6dd98e2 |
| patched file, `/var/tmp/bt-narrow-stage/own-gate/auto-one.sh.new` | 0d0495733dd10a24 |

**Proof.** `bash fixture.sh <auto-one.sh>` (temp repo and records only): patched 18 of 18; live file fails 8; change 1 without change 2
fails 2 (the duplicate launch and the re-run).

# auto-one: place a shell unit's own test (17 Dec 2026)

**State: v1 LIVE since 2026-12-17T11:05:59Z** (lane 6 reviewed and installed it, sha256 070ba89eebab50c2, with `bench/` added to the
paths the carry reader knows). **v2 LIVE since 2026-12-17T11:07:39Z** (23003fbc7a46d79b): one more guard, below. No real placement by it has been seen yet.

**Defect** (found on #87260; lane 6 read the cause). The signer's reason "T: unit deploy/x.sh: no green gate row T:test-x at this head
(its own test)" matched no form in auto-one's planner, so it was logged "not placeable here" and the change waited for a person.
694 log lines, 46 distinct PRs since 12 Dec. How long each waited is not measured.

**Change.**
1. The label is mapped to the one script in the head's `scripts/local-gates.tsv` that has it, then takes the same road as a
   "gate=<script>" reason (arguments, carry check, strip exemption). No script or several: nothing placed, a note says a hand row is
   needed. Of the 46 PRs, 27 had only labels with exactly one script (read at #87260's head); 19 had a label with none.
2. The carry reader (`cv9`) knew only `scripts/` tokens. It now reads every path form `queue-X-gaterow.sh` accepts. Without this, change 1
   would launch a waiting `deploy/` gate again, and re-run a red one at each re-look.

3. (v2) `queue-X-gaterow.sh` refuses a whole gate list when one path is outside the folders it accepts. Eight active gates are under
   `tests/`, `tools/`, `chat/` and `frontend/`. An own test there is left to a hand row, so it cannot take the head's other gates with it.

Off switch for change 1: `AUTOONE_OWNGATE=0`.

| | sha256 (first 16) |
|---|---|
| before | b4ac9e6ed6dd98e2 |
| v1 | 070ba89eebab50c2 |
| v2, `/var/tmp/bt-narrow-stage/own-gate/auto-one.sh.v2` (`auto-one.patch` is before to v2) | 23003fbc7a46d79b |

**Proof.** `bash fixture.sh <auto-one.sh>` (temp repo and records only): v2 passes 22 of 22; v1 fails the 2 refused-path arms; the file
before v1 fails 10.

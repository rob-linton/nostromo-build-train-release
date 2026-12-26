# hand-slot-ledger (A295): a hand row's slot is known to the picker at once

**State: LIVE since 26 Dec 2026, 11:25:49 AEDT (lane 6).** Direction: the observer, 11:13 AEDT ("a hand launch enters its slot in the picker's ledger: YES to
writing it"; reversible by the Captain). Route: the observer reads, then lane 6 installs (`rr/slotdefault.sh`, e73dd1133315753d -> bcb5e256fc417e7b).

In plain English: lane 6 starts some rows by hand on a slot it names. The picker sees such a row only when it stands on the build machine, some seconds
later. In between it gave the same slot to another row, which then waited until the hand row ended. In the 24 hours to 11:15 on 26 December that happened
to six rows, 149 minutes of waiting in all, with free slots beside them.

- One script, one place: `slotdefault.sh` is loaded by every launch script. When the slot is set already, it writes `<slot> <time>` into the picker's ledger,
  the line the picker itself writes for its own choice. The picker then leaves that slot alone for 90 seconds; by then it reads the row on the machine.
- A launch that is refused afterwards (a repeat, an exclusive slot) takes its line back (`UNPICK`). A caller that asked the picker itself gets no second line.
- A ledger that cannot be written stops no launch.
- **Pacing.** The line counts as a start: 10 points of load for 5 minutes, and one start in the start gap. With `FILL-FREE` on (live since 24 Dec) neither
  is asked while a slot is free and the load is under 288, so nothing else is held back; the test shows it. If `FILL-FREE` is ever off, for example after the
  step down to 28 slots, hand starts count like all others. Nothing in a pacing file changes.
- It does not cure the other way round: a hand row typed onto a slot the picker gave a moment ago. `rr/slotfree.py` (A292) does that for rows started
  through `lrs()`; gate rows started straight through `queue-X-gaterow.sh` do not pass it.

Test: `bash test-hand-slot-ledger.sh [slotdefault.sh]`: it runs a copy of the real `rr/slotpick.sh` against a stub host. 11 of 11 on the staged file; 3 fail on
the live one. Undo: put back the `.bak`.

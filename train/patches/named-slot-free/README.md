# named-slot-free (A292, optimiser, 26 Dec 2026): a hand row does not wait behind another row while slots are free

**Fault, measured 26 Dec 09:41 AEDT.** `mk.sh` starts lane 6's hand rows with `lrs <sha> <stem> <slot>`, which uses the typed slot as it is.
Since 09:10 none of 25 hand rows had a pick in the picker's ledger; 30 of 31 automatic rows had one. A row on a slot in use waits for the
row there: 15 rows from midnight to 09:41, 5.2 hours of waiting (3 rows the day before), with 6 to 20 slots free. Among them the noon package
(31 min) and #90075 (48 min).

**Cure.** `slotfree.py <slot>` prints the slot when it is free, else the warmest free one, and says `SLOT-MOVED` on stderr. It reads state.db, the launch
records and the picker's ledger, and writes only its own list `rr/slotfree-given.tsv`. Any doubt: the slot that was asked for, as before.
No row runs more, less or other steps; no pacing figure changes.

**Install (lane 6).** Copy `slotfree.py` to `rr/`; in `/tmp/lane_six/postcut-rows-11250.sh` (the text `mk.sh` copies from), in each `lrs()`:

    lrs() { local R=$1 TP=$2 s=$3; shift 3; H=$R;            # before
    lrs() { local R=$1 TP=$2 s; s=$(python3 -B /var/tmp/example-lane/rr/slotfree.py "$3"); s=${s:-$3}; shift 3; H=$R;   # after

**Undo.** `L6_SLOT_KEEP=1` for one row, or the line as it was. **Tests:** `test_slotfree.py` (8).
**Read again** after a day: rows that waited over 5 min on a slot in use (launched on a slot whose earlier row had not ended, from state.db); expected 0 with free slots.

## Second edition, 26 Dec 2026 10:47 AEDT (sha256 01160fdb5f2bf665)

At 10:25:00 the picker gave slot 3 to #90043; the helper had chosen it for a hand row seconds before. The picker learns of a hand row only when it stands on
the host, about 5 s after the choice, and both take the warmest free slot. With 8 or more slots free the helper now leaves the three warmest to the picker. The
gap itself is older than the helper: a slot typed by hand is as invisible. Replaces `rr/slotfree.py` 2c9519f1; nothing else changes.

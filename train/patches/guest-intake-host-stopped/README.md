# guest-intake-host-stopped: guest intake stops reaching a stopped build host

Proposed 12 Dec 2026 for lane 6 (the file is lane 6's: `rr/guest_gate.py`). Through the XO; not applied here.

## Why (measured 12 Dec 2026 ~08:30Z)

worker_a is stopped (`/var/tmp/lane-nine/HOST-STOPPED-worker_a`). Guest intake (`train-guest-intake`, `rr/guest-intake.py`,
one pass every 120 s) already skips a stopped host when it picks one (`host_for_guest`) and when it counts the guest cap
(`guest_rows_running`). It still asks the stopped host over ssh: `guest_rows_running()` and `busy()` read row states
through `guest_gate._row_states()`, which calls slot-mover's `poll_states()`, one ssh per host with a 120 s timeout.
At 08:3xZ, 40 of the 162 guest rows that intake reads (`guest-state/rows.tsv`, launch record under 24 h) sit on
worker_a slots, so every pass tries worker_a.

## The change

`_row_states()` leaves out the rows whose slot maps (slot-mover's `HOST_OF`) to a host with the flag
`HOST_STOPPED_DIR/HOST-STOPPED-<host>` (the same flag and folder `guest_gate.py` already reads). Those rows read
`UNKNOWN`, the answer the timed-out ssh gave (`poll_states`: no output is `UNKNOWN`), so every caller decides as before,
without the ssh. Delete the flag and the host is read again. `guest_gate.py.diff` holds the change (7 lines).

## Files

- `guest_gate.py.orig`: the live `rr/guest_gate.py` as read at 2026-12-12T08:40:42Z,
  sha256 `4e824d88688acfc41f0c7cb19829b0c9203fb37121faa18d9a3e10eafa91624c`
- `guest_gate.py`: the patched file. `guest_gate.py.diff`: the difference.
- `test-guest-gate-row-states-stopped.py`: 5 cases, no ssh and no live state. Green on `guest_gate.py`, red (5 of 5) on
  `guest_gate.py.orig`. Lane 6's own `rr/test-guest-gate-host-stopped.py guest_gate.py` stays green (8 of 8).

## Applying it (lane 6)

Rebuild on the live file if its sha256 is no longer the one above (read the live-against-orig diff first). Back up,
a line in `rr/CHANGES.md`, swap, read back. No restart is needed: `guest-intake-loop.sh` starts a new `python3
guest-intake.py` each pass, which loads `guest_gate.py` afresh (as do the other callers of `guest_gate.py`). Undo: put
the backup back.

# A331: the duplicate check compares the test files, not only the step's name (DRAFT, nothing built, nothing installed)

**What happens now.** A change usually gets two rows at one commit: the lane's proof row (`T:api18-...-nx`) and the change's own row
(`T:sample_project-api-named`). Both run the same test files. `rr/dupcheck.py` drops a step only when label and command are the same, so it never sees this pair.

**Measured, 27 Dec 2026 23:25 AEDT (`twice.py`, strict: a file counts only when the proof step names it whole):**

| Window | Own rows with named cargo tests | All their files in a green proof step | Row-hours of those rows (upper bound) |
|---|---|---|---|
| 24 h | 466 | 78 (3 proof ended before the launch, 75 side by side) | 35 of 842 |
| 7 days | 2,569 | 524 | 201 |

Upper bound, because an own row also holds other steps (rustfmt, analyze), and those stay. In 24 hours the own row ended after the proof row by 4.6 hours in all.
Example: #91587, the same 7 tests; proof row ended 22:57, own row 23:08.

**What would have been missed, 7 days:** in 6 of the 524 the own row was red. None was a fault of the change that the proof row had not shown:

| Row | Why |
|---|---|
| l6one18210-16cf21a8-o, l6one18234-004f3fdc-w | the "proof" only compiled (`--no-run`): must never count |
| l6one19252-c955020b-2, l6one20976-1647b03e-w | the green row was a later re-run of the same step; the own row came first |
| l6one18732-e72c56ed-2d, -656469df-2d | the own step lacked `--features mcp-server`; the proof step had it |

**The rule proposed.** In `dupcheck.py`, beside the present rule: a `T:<crate>-named` cargo step is left out when every test file in it is run whole by one step
of another row at the same 40-hex commit, for the same crate, with at least the same features, never `--no-run`, no `not test`, no `--skip`; that step is
green (row rc 0, not VOID) or still running. For "running" the present follower stays as it is: if that row ends without a result for it, the step is started then.
A red there is a red of the change, as today. Anything that cannot be read is kept.

**Not verified:** that the signer credits the proof step in every case where the own step is left out (`autosign-l9.py`, "no green step at this head ran a test of it"
reads any step at the head; L9 to confirm). The saving per step (the row logs hold no time per step for all rows).

**Order:** the observer's yes to draft; a replay over seven days in the real `dupcheck.py`; L9's word on the credit; lane 6 installs. Not before the package of 28 December is through.

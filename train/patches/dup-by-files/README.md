# A331: the duplicate check compares the test files, not only the step's name (PARKED, nothing built, nothing installed)

**Parked by the observer, 27 Dec 2026 23:29 AEDT:** at most 4 % of the row-hours, no row waited, and a wrong match is a test that silently did not run.
It reopens when one of these is measured: rows wait more than 10 minutes in two flow reviews running, or the same-files share (`twice.py`, A plus B, against all row-hours) passes 10 %.
Then: L9's dry read of one real pair on a copy of the signer, then the patch to the observer, then lane 6 installs. The smaller build machine after 44 FINAL (28 slots) is the likely time to look.

**What happens now.** A change usually gets two rows at one commit: the lane's proof row (`T:api18-...-nx`) and the change's own row
(`T:sample_project-api-named`). Both run the same test files. `rr/dupcheck.py` drops a step only when label and command are the same, so it never sees this pair.

**Measured, 27 Dec 2026 23:25 AEDT (`twice.py`, strict: a file counts only when the proof step names it whole):**

| Window | Own rows with named cargo tests | All their files in a green proof step | Row-hours of those rows (upper bound) |
|---|---|---|---|
| 24 h | 466 | 74 (2 proof ended before the launch, 72 side by side) | 34 of 842 |
| 7 days | 2,568 | 366 | 153 |

These are with L9's condition of 23:27 (a nextest step that names the file). Without it: 78 and 524, 35 and 201 row-hours.

Upper bound, because an own row also holds other steps (rustfmt, analyze), and those stay. In 24 hours the own row ended after the proof row by 4.2 hours in all.
Example: #91587, the same 7 tests; proof row ended 22:57, own row 23:08.

**What would have been missed, 7 days:** in 6 of the 524 (without L9's condition) the own row was red; with it 2 of 366 remain, both of the middle line. None was a fault of the change that the proof row had not shown:

| Row | Why |
|---|---|
| l6one18210-16cf21a8-o, l6one18234-004f3fdc-w | the "proof" only compiled (`--no-run`): must never count |
| l6one19252-c955020b-2, l6one20976-1647b03e-w | the green row was a later re-run of the same step; the own row came first |
| l6one18732-e72c56ed-2d, -656469df-2d | the own step lacked `--features mcp-server`; the proof step had it |

**The rule proposed.** In `dupcheck.py`, beside the present rule: a `T:<crate>-named` cargo step is left out when every test file in it is run whole by one step
of another row at the same 40-hex commit, for the same crate, with at least the same features, under nextest (a plain cargo step credits the crate, not the file), never `--no-run`, no `not test`, no `--skip`; that step is
green (row rc 0, not VOID) or still running. For "running" the present follower stays as it is: if that row ends without a result for it, the step is started then.
A red there is a red of the change, as today. Anything that cannot be read is kept.

**What the signer asks (L9, 27 Dec 2026 23:27 AEDT, by reading `autosign-l9.py`, no dry read run):**
1. The unit line (`t_unit_tested`, line 4176) takes any label: a step with rc 0 that ran at least one test of the crate.
2. NXONLY (`nxonly_t`, line 5001): every CHANGED test file needs a nextest pass of its own, green in that step's newest run.
3. A changed test file gated by a feature must have run in one green step WITH that feature: "at least the same features" holds per step, not over the row.
4. A red step in the proof row gives no credit and is expected to count as a red at the head. A proof row with a planted red never stands at the head's own id.

**Not verified:** whether a rule outside these asks for the `-named` label by name; whether every hand-built row's log is collected; the saving per step.

**Before anything is built, after the observer's yes to the draft:** L9 takes one real pair and dry-reads a COPY of the signer with the named step taken out of the own row's
log. No new "need" line may appear.

**Order:** the observer's yes to draft; a replay over seven days in the real `dupcheck.py`; L9's dry read on a copy; lane 6 installs. Not before the package of 28 December is through.

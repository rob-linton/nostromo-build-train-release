# One whole-crate run per change: the design for option B

For the observer's read before lane 4 builds. Written 6 Dec 2026, 13:02Z. Nothing here is built. The choice is the
operator's (6 Dec about 23:17 AEDT, at the observer's /blockers, relayed by the observer): [private quotation omitted], option B of `docs/TEST-SELECTION.md`. Order of work stays as ruled: release 37, then change-revision-7568dcca3 and change-revision-def9a821f,
then this.

## The size of it (measured from the event store, 5 Dec 09:14Z to 6 Dec 12:57Z, 1.15 days)

| | Count | Slot-hours |
|---|---|---|
| Full test-suite rows that ran an hour or more | 134 rows at 109 commits | 234 (202 a day) |
| Commits the signer signed that had such a row | 24 commits on 23 changes (20.8 a day; 15 on the chat branch, 9 on main) | |
| Commits that had such a row and were never signed in the window | 85 | |
| Long rows per signed commit | 1 row: 15 commits; 2 rows: 8; 3 rows: 1 | |
| Commits the signer refused ONLY for the full test-suite row (still running, queued or missing) | 16 on 16 changes (13.9 a day); 9 of them were later signed at that commit | |

So: 134 long rows ran where 24 commits were signed. One whole-crate run per signed commit is 24 rows in place of 134
(18%). At the long row's measured length (median 100 to 110 minutes) that is about 37 slot-hours a day against 202.
It is a floor: a commit that becomes ready and is then replaced costs option B one more row, and the store has not yet
counted how often that happens (see "Not known").

How a long row spends its time (process samples once a minute on both hosts, 6 Dec 11:17Z to 12:58Z, 1,224 row-minutes
of full test-suite rows): a compiler running in 28% of minutes, test programs running with no compiler in 55%, cargo
alone in 10%, neither in 7%. The sampler runs until about 14:17Z; the final figures replace these. The run is the
larger part, so the kept worktree (change-revision-def9a821f) cannot take more than about a third off such a row, and selection (fewer
test programs built AND run) is where the time is.

## How it works today (read from the live scripts)

1. Each pushed commit gets an arm (the cheap gates). The arm does not run `scripts/check-tests-lane.sh`; it records it
   NOT-RUN.
2. `rr/autocover.sh`: when the newest finished arm is at the change's current head, `rr/armcover-list.py` lists every
   NOT-RUN gate, and one cover row per gate is launched (`cover<PR>g<4 hex>-<head8>`; `gf384` is the full test-suite
   check). A gate with a launch record at that commit is not launched twice (`gate_launched`).
3. `rr/tlhold-int.sh` (`tlhold_filter`) can already take `scripts/check-tests-lane.sh` out of that list: today only for
   chat-branch changes while `rr/TL-HOLD-INT` exists.
4. Lanes also launch the same check by hand (`l<lane>tl<PR>` rows).
5. The signer (`/var/tmp/lane-nine/autosign-l9.py`) accepts the arm's NOT-RUN only beside a green gate row for that gate at
   the head (`arm_notrun_covered`), and has its own reading of whether a change touches a backend crate
   (`backend_scope_touched`, `t_units`): [private quotation omitted] refuses the change.

## The design

### 1. Two checks with two names

- `scripts/check-tests-lane.sh` keeps its name and meaning: every test program of the crates in scope. This is the
  whole-crate run. Its verdict lines do not change, so everything that reads them today still does.
- A new gate in the product repo, `scripts/check-tests-select.sh` (lane 4), listed in `scripts/local-gates.tsv` as its
  own line, NOT-RUN in the arm like the other cargo gates. Because it is a gate of its own, the arm, the cover list and
  autocover launch it on every pushed commit with no change to the train. Its row tag differs from `gf384` (the tag is
  cut from the gate's name), so the cap on full test-suite rows (`rr/TL-CAP`) and the charge table do not count it as
  one; it needs its own line in `rr/PICK-CHARGE-BY-KIND` once its real load is measured.
- Its last line names what it did, for the signer and the recorder:
  `check-tests-select: PASS rule=<id> selected=<n> of=<total> always=<m> base=<ref> merge_base=<sha> head=<sha>`, or
  `FAIL` with the failing test programs, or `WHOLE` (exit 3) when the rule cannot select safely.
- It must say WHOLE, never guess, when: the change touches `backend/Cargo.toml`, `backend/Cargo.lock`, a build script,
  a migration, a file under `tests/common` or any shared test helper, the selection rule's own files, or a file the rule
  cannot map to a module. WHOLE means the whole-crate run is this commit's only test evidence, as today.

### 2. What the selected run holds

Lane 4's rule R2b from its replay (`/var/tmp/l4-replay/out/`): the crate's unit tests, every test file the change
touches, every test file that names a changed module, and a fixed always-run set of whole-table tests (22 in R2b, 48 in
R2a). Measured on 113 commits of one week: R2b selects 3.6% of test programs, R2a 5.4%. Against that week's 55 red
results on 40 red commits, R2b would have run 24 and not run 31; R2a 32 and 23 (an upper bound on misses: some reds
were inherited or fail on unrelated changes). Under option B a miss is caught by the whole-crate run before the merge,
so the always-run set is tuned for speed of feedback, not for safety. The set lives in one file in the product repo
with a test that fails when a listed test no longer exists.

### 3. "Ready": one definition, the signer's

A commit is ready for its whole-crate run when the signer, asked about this change at this head with the full
test-suite requirement left out, would sign it. Nothing else: no second list of conditions that can drift from the
signer's.

- Mechanism: a small read-only script beside `rr/armcover-list.py`, `rr/wholecrate-due.py <PR> <head40>`, which loads
  the signer as a module (as `armcover-list.py` already does) and asks for its reasons at this head. Exit 0 (DUE) when
  every refusing reason is the missing whole-crate evidence for a crate the selected run covered; exit 1 with the other
  reasons; exit 2 when it could not look (never DUE on a failed look). Lane 9 owns the function it calls, so the
  signer's text is never parsed by another lane.
- A commit whose selected run said WHOLE is due at once (there is no other test evidence to wait for).
- A draft, a held change, a change with a conflict, or one whose selected run is red is never due.

### 4. Who launches it

`rr/autocover.sh` (lane 6), through the hook that exists: `tlhold_filter` drops `scripts/check-tests-lane.sh` from a
commit's cover list unless `wholecrate-due.py` says DUE for that commit. A commit whose whole-crate gate was held back
keeps its held marker, so every later pass asks again (the pass runs every few minutes; the signer's own round takes 10
to 13 minutes, which is why the question is asked directly and not left to the signer's round). The existing
`gate_launched` check makes it one row per commit: a second pass, a hand row or a relaunch cannot add another.

The row is launched with the hint that puts it in the picker's "ready" class (class 4), ahead of ordinary per-commit
rows, because a change is now waiting on nothing else.

### 5. When the head moves

- The reaper (live, mode all) already ends rows at a replaced head. Nothing new.
- The new commit gets a selected run; the whole-crate run is due again only when that commit is ready.
- A new commit that changes nothing the check reads (a sync with main that touches no backend file, a docs-only push)
  is the case the operator's [private quotation omitted] ruling covers: credit from a green run on an identical input
  tree. That design is lane 9's, after release 37, and is not part of this one; until it lands, such a push costs one
  more whole-crate run.

### 6. What the signer does (lane 9)

- A green `check-tests-select` row is NEVER evidence that a crate was tested. For a change that touches a crate the
  whole-crate check covers, the signer signs only with a green `check-tests-lane` row at the head, exactly as today.
  The selected run is not added to any of the signer's evidence maps for crate tests.
- A red `check-tests-select` row at the head refuses the change (a new reason), so a change is not signed on a green
  whole-crate row from before a selected run went red at the same head.
- The signer's reasons gain one stable class for "waiting only for the whole-crate run", which `wholecrate-due.py`
  and the store's count both read.

### 7. Hand-launched rows

A hand-launched `check-tests-lane` row at a commit counts as that commit's one whole-crate run (the launch-record check
sees it). Hand launches of it at commits that are not ready are what the operator's ruling ends; the limit is fleet
policy (the XO's), and the watchdog reports it: a new line "whole-crate rows at commits not ready: N in 24 h (rows)".

### 8. GitHub's two daily runs

They stay the backstop for everything outside the crate and for main as merged. The watchdog already reads them
(FULL-RUN-RED pages, FULL-RUN-MISSING warns at 14 hours, with the merges since the last green run).

## Tests, both ways, before any row is credited

| What | Must pass | Must fail |
|---|---|---|
| The select script | a change to one module selects its tests and the always-run set; verdict line as specified | a change to Cargo.lock, a migration or a shared helper: WHOLE, not PASS |
| A seeded break | a commit that breaks a test OUTSIDE the selection: the selected run is green, the whole-crate run is red, the signer refuses | the same commit with the whole-crate row removed: the signer must still refuse (a selected green alone never signs) |
| Due | fixture: every other reason clear: DUE | fixture: one other red reason; a draft; a failed look: not DUE |
| One per commit | DUE twice, and DUE beside a hand row: one launch record | a new head: the old commit's row is not counted for the new one |
| Side by side, record only | for one day both run on every commit as today; the recorder lists each commit where the selected run was green and the whole-crate run red, with the test | n/a: this is the measurement that sets the always-run set before the whole-crate run is held back |

The switch is one file (`rr/WHOLECRATE-WHEN-READY`; absent = today's behaviour: the whole-crate cover launches beside
the others). It goes on only after the side-by-side day, at a minute the XO names, and its removal is the undo.

## Not known (and how each gets measured)

- How often a commit becomes ready and is then replaced (each costs one more whole-crate run): `wholecrate-due.py` in
  record-only mode during the side-by-side day counts it.
- What a selected run costs: the compile of the crate itself is not reduced by selecting tests. The sampler's method
  (process classes per slot per minute) is run on the first selected rows.
- The lead-time effect: today the long run starts beside the other checks; under this design it starts after them, so a
  change that touches the crate waits longer by about the time its other checks take. The store has that per commit
  (first verdict at a head to "waiting only for the full test-suite row"); it is reported with the side-by-side day.
- Whether 13.9 commits a day waiting only on the long row (measured) or 20.8 signed commits a day with a long row
  (measured) is the better guide to the number of whole-crate rows: the first undercounts (a long row that finished
  before the other checks never shows as the only reason), the second ignores ready commits that were replaced.

## Owners and order

1. Lane 4: `check-tests-select.sh`, its always-run file, its tests, the gate line (product repo, through the train).
2. Lane 9: the signer's rule in section 6 and the function `wholecrate-due.py` calls, with the fixtures above.
3. Lane 6: the `tlhold_filter` change and the marker, with its fixture.
4. This session: the recorder's side-by-side table, the watchdog line, the measurement of a selected row, the charge
   line, and the skill text.
5. The XO: the minute for the switch file, and the policy on hand-launched rows.

# One whole-crate run per change: the design for option B

For the observer's read before lane 4 builds. Written 6 Dec 2026, 13:02Z. Nothing here is built. The choice is the
operator's (6 Dec about 23:17 AEDT, at the observer's /blockers, relayed by the observer): [private quotation omitted], option B of `docs/TEST-SELECTION.md`. Order of work stays as ruled: release 37, then change-revision-7568dcca3 and change-revision-def9a821f,
then this.

Read by the observer 7 Dec 00:05 AEDT and accepted with five changes and a split into two phases; this version (13:05Z)
carries them. The parts go to lanes 4, 6 and 9 through the XO.

## Two phases (the observer's sequencing point; this session's recommendation to the XO)

The saving in the table below (24 long rows where 134 ran) comes from WHEN the whole-crate run is launched, not from the
selected run. Holding the whole-crate cover until a commit is otherwise ready needs no change in the product repo. One
build host stops at 18:00 AEDT on Wednesday 9 December, so the part that saves the rows goes first.

| | Phase 1: the whole-crate cover waits until the commit is otherwise ready | Phase 2: the selected run on every pushed commit |
|---|---|---|
| What changes | lane 9's due function in the signer, `rr/wholecrate-due.py` (this session), lane 6's `tlhold_filter` change, one switch file | lane 4's new gate `scripts/check-tests-select.sh` in the product repo, through the train |
| Product-repo change | none | yes |
| Aim | recorded-only on Monday, on by Tuesday night | when lane 4's gate has landed and had its side-by-side day |
| What a lane loses meanwhile | no crate-wide test result on a commit until it is otherwise ready: a break outside the tests the lane ran itself shows one round later than today | nothing: the selected run gives each pushed commit a result in minutes |
| What a lane keeps meanwhile | everything it does today for early feedback: rows that name test programs (`cargo test --test <name>`), the arm, clippy and the other gates | the same |

If the XO or lane 9 finds that phase 1 cannot be safely live by Tuesday night, the observer is told on Monday: one host
on Wednesday then rests on the kept worktree (change-revision-def9a821f) and the scheduler alone.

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

How a long row spends its time (final; process samples once a minute on both hosts, 6 Dec 11:17Z to 14:16Z, 180
minutes; a minute counts as "compiler" when any compiler or linker process ran under the row's worktree, else "tests"
when a test program ran, else "cargo alone", else "neither"):

| Sample | Row-minutes | Compiler running | Test programs alone | Cargo alone | Neither |
|---|---|---|---|---|---|
| 7 full test-suite rows sampled from start to end (70 to 111 minutes, median 103) | 689 | 27% | 64% | 6% | 3% |
| every sampled minute of rows whose step is the full test-suite check, whole or part | 1,347 | 31% | 57% | 7% | 5% |

(The figure first sent, "28% and 55% of 1,224 row-minutes", had other cover rows mixed in by a loose tag match; the
table above counts only rows whose recorded step is the check.) So about two thirds of a full test-suite row is test
programs running and a little over a quarter is compiling and linking. The kept worktree (change-revision-def9a821f) acts on the compile
part: it cannot take more than about a third off such a row. Selection (fewer test programs built AND run) acts on
both. The first white paper's figure for this ("about 55 of 85 minutes is building them") is not what this sample
shows; this is one three-hour window on one night, by process class, not by cargo's own timings.

Minutes of a full test-suite row by what was in scope (the store, 144 rows whose scope line was read):

| In scope | Rows | Median minutes | 90th percentile |
|---|---|---|---|
| whole backend (a manifest or lock change, or a base the script could not narrow) | 93 | 105 | 117 |
| `sample_project-api` (alone or with others) | 15 | 115 | 132 |
| `sample_storage-api` with other crates, without `sample_project-api` | 17 | 43 | 45 |
| `sample_storage-api` only | 3 | 29 | 29 |
| other crates only (inference, iceberg) | 4 | 25 to 27 | |
| nothing in scope | 12 | 12 | 13 |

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

### 1. Two checks with two names (phase 2)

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

### 2. What the selected run holds (phase 2)

Lane 4's rule R2b from its replay (`/var/tmp/l4-replay/out/`): the crate's unit tests, every test file the change
touches, every test file that names a changed module, and a fixed always-run set of whole-table tests (22 in R2b, 48 in
R2a). Measured on 113 commits of one week: R2b selects 3.6% of test programs, R2a 5.4%. Against that week's 55 red
results on 40 red commits, R2b would have run 24 and not run 31; R2a 32 and 23 (an upper bound on misses: some reds
were inherited or fail on unrelated changes). Under option B a miss is caught by the whole-crate run before the merge,
so the always-run set is tuned for speed of feedback, not for safety. The set lives in one file in the product repo
with a test that fails when a listed test no longer exists.

Because a red selected run refuses a change (section 6), one flaky test in the always-run set would fail every change.
So the always-run file is built from lane 4's replay MINUS every target that went red on more than one unrelated change
in the replay week and MINUS the load tests (the timed tests that go red on a loaded host), each exclusion listed in the
file with its reason. And the train's rule for a red on a loaded host holds for this gate as for any other: a red from a
row whose host was above 85 on its 5-minute load is re-run before it is believed.

Other backend crates (the observer's question; minutes from the table above): the selected run selects inside
`sample_project-api` only. Every other crate is run whole, as today, because it is cheap: `sample_storage-api` (233 test files)
29 minutes alone and 43 with its neighbours, the small crates 25 to 27. Those crate-scoped runs are complete evidence
for their crates and need no second run at ready. A change that puts the whole backend in scope (manifest or lock) is
the case `rr/gated-rows.py` already narrows for the feature rows; narrowing it for this check is the separate design
owed to the observer ("route 2"), and until then such a change gets its one whole run when ready, like the big crate.

### 3. "Ready": one definition, the signer's

A commit is ready for its whole-crate run when the signer, asked about this change at this head with the full
test-suite requirement left out, would sign it. Nothing else: no second list of conditions that can drift from the
signer's.

- Mechanism: a small read-only script beside `rr/armcover-list.py`, `rr/wholecrate-due.py <PR> <head40>`, which loads
  the signer as a module (as `armcover-list.py` already does) and asks for its reasons at this head. Exit 0 (DUE) when
  every refusing reason is the missing whole-crate evidence for a crate the selected run covered; exit 1 with the other
  reasons; exit 2 when it could not look (never DUE on a failed look). Lane 9 owns the function it calls, so the
  signer's text is never parsed by another lane.
- A commit whose selected run said WHOLE is due when otherwise ready, like every other commit (the observer's change:
  "due at once" would put a whole-crate run on every pushed head of such a change, which is what the operator's choice
  ends). The record-only day counts how often WHOLE happens; if it is rare and the lanes need the early signal, it comes
  back as a measured exception.
- A draft, a held change, a change with a conflict, or one whose selected run is red is never due.
- A commit with any other row still running is NOT due under this definition (no red is not the same as green).

A second definition is recorded beside it, not acted on: "early" = the arm is green, the selected run is green (phase 2;
in phase 1: the lane's own named-test rows, if any, are not red) and nothing at this head is red yet, other rows may
still be running. Under the first definition the long run starts last and adds its whole length to the change; under
"early" it starts sooner and is wasted more often. During the record-only days `wholecrate-due.py` writes one line per
commit under BOTH: would the whole-crate run have been launched, when, and was that commit later signed at that head.
The choice between them is then made from wasted rows against lead time, from the record.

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
| A row still running | n/a | the due function asked about a commit with another row still running: not due (first definition); the same commit is "early" in the record |
| Base retargeted | a commit that was due, got its row, and then had its base changed: due again, once (the merge result differs), and only once however many passes ask | the same commit asked again after that second row: not due |
| Side by side, record only | for one day both run on every commit as today; the recorder lists each commit where the selected run was green and the whole-crate run red, with the test | n/a: this is the measurement that sets the always-run set before the whole-crate run is held back |

The switch is one file (`rr/WHOLECRATE-WHEN-READY`; absent = today's behaviour: the whole-crate cover launches beside
the others; first line `record` = today's behaviour plus the record under both definitions; `on` = the cover waits).
Phase 1 goes to `record` first and to `on` at a minute the XO names; removing the file is the undo. Phase 2's selected
run is credited for nothing until its own side-by-side day is read.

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

Phase 1 (aim: `record` on Monday, `on` by Tuesday night, before the host stops on Wednesday):

1. Lane 9: the function in the signer that answers [private quotation omitted], the stable reason class, the red-selected-run refusal left for phase 2; fixtures from the table.
2. This session: `rr/wholecrate-due.py` (calls lane 9's function; both definitions; record lines), the store's count of
   ready-then-replaced commits, the watchdog line, the skill text.
3. Lane 6: the `tlhold_filter` change and the held marker, with its fixture; the ready-class hint on the launch.
4. The XO: the minutes for `record` and `on`, and the policy on hand-launched whole-crate rows.

Phase 2 (after release 37, change-revision-7568dcca3 and change-revision-def9a821f):

5. Lane 4: `check-tests-select.sh`, its always-run file with the listed exclusions, its tests, the gate line.
6. Lane 9: a red selected run refuses; a green one is never crate evidence.
7. This session: the side-by-side table, the measurement of a selected row, its charge line.

## Phase 1 started (7 Dec 23:10Z, the XO): the interface as agreed between lanes 9, 6 and this session

- **Lane 9's function** `whole_crate_view(pr, head40)` in the signer (staged: `/var/tmp/lane-nine/after-cut/wholecrate/
  autosign-l9.wcd2.py`, revision-4f3d89d33; live after lane 9's swap). Read-only: its fetches go to `refs/l9wc/`, one GitHub
  call. It returns the nine keys of section 3 plus `class`, `why`, `oneoff_whole_crate`.
- **DUE** = looked, the head is current and `class` is exactly `W: waiting only for the whole-crate run` (lane 9's
  stable text). `rr/wholecrate-due.py` also reads the fields the class is computed from; when the two readings disagree
  the answer is NOT-DUE and the line says DISAGREE. A signer that names another class text is a failed look.
- **Exit codes** (lane 6's `tlhold_filter` calls `timeout 150 python3 rr/wholecrate-due.py <PR> <head40>`): 0 DUE, 1 not
  due, 2 or anything else (a timeout included) a failed look. One line on stdout:
  `<PR> <head40> DUE|NOT-DUE|NO-LOOK key=<key> class=<class or -> why=<text>`.
- **One launch per key** is this script's record: lane 6's launcher calls `rr/wholecrate-due.py --launched <PR> <head40>`
  after a successful launch; while the key is in that record the answer is NOT-DUE ([private quotation omitted]). A retargeted
  base is a new key: due again, once. A launch for a commit the script never answered for is recorded as a hand row.
- **Failed looks** (the XO's question 1): every failed look is a record line with its count of consecutive failed looks
  for that commit (`fail_n`), so a look that always fails (the function refuses to run `union-status.sh` and
  `precheck-doclinks.sh`) is visible per change. Lane 6's proposal for `on`, which this session agrees with: after 3
  consecutive failed looks the row launches as today, logged WC-FALLBACK. The record decides whether 3 is right.
- **Load** (the XO's question 3): one question is a full grade, 5.4 to 6.9 s and one GitHub call (measured on five real
  heads against the staged function, 7 Dec). A NOT-DUE answer is reused for 300 s (rows still running), 600 s (any other
  reason) or 900 s (already launched); DUE and failed looks are never reused. Every call writes a line (answer,
  milliseconds, reused or not) to `~/train-v3/wholecrate-calls.jsonl`; calls per pass and per hour, and the signer
  timer's transient refusals per round before and after `record` starts, are read from that and from the timer's log.
- **The answer comes from the signer's round, not from a question per commit** (measured 7 Dec 23:45Z and ruled the same
  hour by the XO and the observer). One direct question costs 3 to 5 GitHub GraphQL points (+5, +5, +2, +0 around four
  real questions; idle spells beside them +0 to +2) and 6 to 10 s; with about 168 ready changes and any reuse time that
  is 5,000 to 10,000 points an hour against a shared limit of 5,000. So lane 9's signer writes, at the end of each
  round, `/var/tmp/lane-nine/wholecrate-ready.json` (temp file then rename; it can neither fail nor slow a round):
  `{"t", "t_collect", "signer", "complete", "judged": ["<PR> <head40>", ...], "ready": {"<PR> <head40>": "<key>"}}`.
  `rr/wholecrate-due.py` then: a commit the round judged and did not list is NOT-DUE with no call; a listed commit gets
  ONE direct question, and only that says DUE (the list is a superset: the round knows neither a conflict nor the
  signer's own hold); a commit the round did not judge (pushed since, or a timed-out round) is asked directly; a
  missing, torn, misshapen or old file is a failed look. Old means over 60 minutes: lane 9 measured the gaps between
  rounds over 488 rounds at a median of 610 s and normal gaps up to 46 minutes, so the 30 minutes first proposed would
  have made failed looks out of ordinary slow rounds. Price, accepted by the XO: a whole-crate run starts up to one
  round later. A skipped change in a round carries its last full grade (up to 30 minutes old); the confirming question
  is fresh.
- **Ways back and early launches:** `--void <PR> <head40>` clears a launch mark once when the row ended with no green
  (due again exactly once; a second void is refused); `--launched-today` reports a launch by today's logic under
  `record` without changing any later answer; a row launched before any key was known is adopted by the first real key.
  The state file is locked for every read-change-write.
- **Phase 2, one line added at the observer's request:** lane 4's `check-tests-select.sh` measures a change against its
  OWN base branch (not main). Its fixture: a chat-branch change of three non-backend files (the shape of change-revision-ec59d7da3)
  selects no backend tests.

## PROPOSAL (7 Dec 03:50Z, lane 6's four points folded in 04:12Z; not built; lane 6 and this session, through the XO to the observer): the due question at the gate-row launcher

**Why.** The switch as built holds the whole-crate run back on two paths only: the cover loop (`rr/autocover.sh`, its
filter) and the tests-lane placer (`tlplace.sh`). Every other launch (a lane's row launcher, guest intake, a hand launch
through `lp.sh`, an old requeue file) goes through `rr/queue-X-gaterow.sh`, whose two tests-lane guards (TL-NOFIX,
TL-DUP) do not ask. Counted 7 Dec: since `record` began (01:25:00Z) 12 rows naming `scripts/check-tests-lane.sh` were
launched, 3 by the cover loop and 9 by the placer, none by another path (from the 116 launch records written in that
time); but 90 such gate rows were WAITING in 52 row launchers, 53 at their change's current head (16 pure test-suite
rows, 37 multi-gate rows carrying the gate; lane 6's count), held only by the pacing queue. At `on` each would start the
whole-crate run early as it got its slot.

**What.** One more guard in `rr/queue-X-gaterow.sh`, beside TL-DUP and of the same shape. For a row whose gate list
carries the PLAIN token `scripts/check-tests-lane.sh`, read the switch `rr/WHOLECRATE-WHEN-READY`. Only the plain token
(lane 6, 7 Dec): `scripts/check-tests-lane.sh+--self-test` is the script's self-test, not a whole-crate run, and is
never asked or dropped (a row can carry both forms; only the plain one is dropped); the pre-cut run's `+--all` form is
exempt by its tag (below); any other `+args` form is left alone and logged, so its count can be read later.

| switch | what the guard does |
|---|---|
| absent | nothing (today) |
| `record` | asks `rr/wholecrate-due.py <PR> <head40> --record`, drops nothing, and after the launch reports `--launched-today`: the record then sees every path |
| `on` | asks; DUE: the row launches as written and reports `--launched`; NOT-DUE: that ONE step is dropped and logged (`TL-NOTDUE <sha8> <gate> dropped for <tag>: <the script's reason>`), the row runs its other gates, and a row left with no gate is not launched; a failed look: counted per commit in the same held marker the cover loop uses, and after 3 in a row the row launches as today, logged `WC-FALLBACK` |

- The step dropped from a lane's row is not lost, by this route (read in `rr/autocover.sh` and `rr/armcover-list.py`):
  the cover loop takes, for a change's CURRENT head with a finished arm, the gates that arm reports as not run;
  `scripts/check-tests-lane.sh` is one of them until a green row of it exists at that head; the loop's filter asks the
  due question for it on every pass and launches it when the answer is DUE. A head with no finished arm gets no cover
  from the loop, and is not DUE either (DUE needs a green arm), so the two agree.
- What the signer sees for a multi-gate row that ran without the step: a row with its other gates' results and no
  result for the test-suite step; the arm's not-run line for `check-tests-lane.sh` stays uncovered, which is exactly
  the reason that makes the commit "waiting only for the whole-crate run" once everything else is clear.
- The lane sees `TL-NOTDUE` in its row's log with the reason. A lane that wants early crate-wide evidence launches a
  row naming the test programs it cares about (section on tests in the skill), not the whole-crate gate.
- The question is asked at the moment of launch; for most rows it is a 1 ms answer from the signer's list.
- The PR number (lane 6, 7 Dec: the script gets only the head, the tag prefix and the gate list, and a tag such as
  `l4g91x15923` carries other digits, so it is NOT parsed from the tag): the callers that know it export `L6_PR=<n>`
  (`lp.sh` gate and rows, the placer, the cover loop, the cover splitter) and the guard reads that first. Unset: one
  GitHub look for an open change whose head is this commit, counted as a look (a failure counts toward the three). No
  change found: [private quotation omitted], the row launches as today, logged.
- A relaunch by a mover re-runs the whole launcher command, so the guard would ask and report a second time for one
  run, and under `on` could drop a row whose first question passed. The movers export `L6_MOVED=1` (and the band-wait
  relaunch takes it from the launch record's environment); with it set the guard neither asks nor reports.
- Where it sits: after the slot is held (`slotdefault.sh` is sourced first; `lp.sh`, the placer and the pre-cut pins
  pass a slot already picked). Cost, accepted for `record` and to be measured there: under `on` a NOT-DUE that drops a
  row's only gate leaves a picked slot, and its pacing charge, unused. If the record shows that count is material, the
  lanes' launcher asks before it picks.
- **Exempt, and it has to be WRITTEN: the pre-cut whole-suite run.** It DOES go through this script (the observer's
  correction, 7 Dec; read in `/tmp/lane_six/crall-when-settled2.sh` line 10 and `/tmp/lane_six/placer-r37-crall.sh` line 41:
  `bash queue-X-gaterow.sh <main commit> crall scripts/check-tests-lane.sh+--all`). Its first argument is a commit of
  main, not a change's head, so the question cannot be answered for it; unexempted it would be dropped as not due, or
  launched only after three failed looks. The guard skips a row whose tag prefix (argument 2) is exactly `crall`, and
  says so in the row's log (`TL-NOTDUE-EXEMPT crall: the pre-cut whole-suite run`). The first draft of this proposal
  said the pre-cut run did not pass through this script; that was written without reading the launcher.
- Also exempt: a row the XO names, by an override variable in the launch (`L6_TL_NOTDUE_OK=1`, the form TL-NOFIX has),
  which the launch record keeps.
- The cover loop's filter and the placer's gate stay: they are the early checks; this guard is the one that cannot be
  walked round.

**Tests, both ways (lane 6's fixture, this session's script unchanged):** switch absent: the script's text path is
unchanged; `record`: asked, nothing dropped, launch reported; `on` and DUE: launched and reported; `on` and NOT-DUE: a
pure test-suite row is not launched, a multi-gate row launches without that step; `on` and three failed looks: launched
as today; the override: launched and the launch record shows it; a row with no readable PR: not asked; a row carrying
both the plain token and the `+--self-test` form: only the plain one is asked and dropped; `L6_MOVED=1`: neither asked
nor reported; `L6_PR` set against unset (the one GitHub look, and its failure counted);
**the pre-cut row (tag `crall`, gate `scripts/check-tests-lane.sh+--all`) is never asked and never dropped, under
`record` and under `on`, while an ordinary row with the same gate token IS asked** (the observer's case, both ways).
And one thing shown by a fixture or a real case under `record`, not by this text (the observer's point 2): for a commit
whose only whole-crate request was inside a hand row, the step is dropped there and the cover loop then launches the
commit's whole-crate cover when it becomes DUE.

**Order.** Lane 6 builds it with its fixture (today if it has the hands); the observer reads the difference; **it is not
installed inside the scheduler's install-to-switch-on window of 7 Dec** (the observer: two train changes in one evening
make any oddity impossible to place); the XO's minute after the switch-on has settled; it runs under `record`; then **`on` needs a third condition** (the XO, 7 Dec): a full day of `record` in which no whole-crate launch
reaches the record with `asked_before` false, except the pre-cut run. Tuesday 20:00 AEDT may move to Wednesday.

### Added to the proposal on 7 Dec 07:35Z, from the first night under the engine

- **Measured, why the guard is the bigger lever.** Of the ten full-suite rows running at 07:30Z (both hosts at the cap of
  5), 8 were never asked the due question before launch, 1 was told "not yet" and launched anyway (record mode), 1 was
  due. Since 03:17:56Z, 16 of 22 whole-crate launches reported were not asked first. In the 24 hours to 07:33Z: 1,650
  rows, 495 row-hours; 170 full-suite rows took 179 row-hours (36% of row time, median 70 min); 101 of them ran on a
  commit later replaced (108 row-hours, 22% of ALL row time); the time beyond one run per change was 47 row-hours (10%).
  What the guard can remove lies between those two figures; its own record measures where.
- **A hand order from the XO must be written into the guard.** Today a hand-placed launcher row (lane 6's
  `postcut-rows-795b`, the class-1 release row `l4gtl15957` of 7 Dec) is never asked, so the switch at `on` does not
  touch it; that is how the XO runs a full suite regardless. Once the guard is in, the same row would be answered
  NOT-DUE and lose its step. The guard therefore honours the cover loop's one-time force file
  (`rr/launch/.wholecrate-force-<PR>-<h8>`, read through `rr/tlhold-int.sh`), by change number and head, one CHANGES
  line each (the observer's terms, 7 Dec). The placer does not honour it and need not: an item the XO wants run
  regardless is placed by hand through a launcher.
- **The guard's ON condition (XO, 7 Dec, replacing "a full day of record"):** at least 30 guard questions through at
  least 3 launch paths since install; zero whole-crate launches with `asked_before` false other than the counted
  exemptions (the pre-cut run by tag, the self-test form, a mover's relaunch, a forced row); zero "not yet" for a change
  the signer had judged ready. No later than Tue 8 Dec 12:00 AEDT, or it goes back to the observer with the figures.
- **Fallback starts are counted by kind** (`train/bin/measure/wc_fallbacks.py`): "three failed looks in a row" apart
  from "24 hours after the first not-yet". If the 24-hour kind turns out to be many, that figure goes back to the
  observer with its count (XO, 7 Dec).
- **Dates (observer, 7 Dec 18:33 AEDT).** One file with lane 6's staged base-check change, built on the live
  `rr/queue-X-gaterow.sh` revision-6f2a11775; record from install on the observer's clean read; `on` as early as the record
  allows and no later than Tue 8 Dec 12:00 AEDT. Until then lane 6 asks the due question by hand before placing a set
  that holds a full-suite row.
- **A flip of the switch is followed in the same minute by a restart of the placer (found 7 Dec 07:42Z).** The cover
  loop reads the switch every pass. The placer reads it ONCE per pass over its whole item list (`tlplace.sh` line 43), and
  an item can wait hours for a slot: the pass running at the 07:38:11Z flip had read `record` and started the
  full-suite row `l4tl15924` change-revision-d1a719298 unasked at 07:42:21Z (reported in the record form; no question in the call log).
  Lane 6 stopped the placer by its STOP file at 07:46:23Z with 1 row through and the pass at item 42 of 145. The read
  after any flip therefore lists, per reader, the mode its first line logged, and counts launches reported in the old
  mode's form. The lasting fix (read the mode per item) is lane 6's, with the guard. The cover loop stamps its lines
  with the pass's start time, so count by the call log's times, not by its stamps.
- **The switch went to `on` for the two asking paths at 07:38:11Z on 7 Dec**, 23 s after signer round 256 ended (the cover loop `rr/autocover.sh` and the placer
  `/tmp/lane_six/tlplace/tlplace.sh`, both through `rr/tlhold-int.sh`), on the record since 03:17:56Z: 311 questions about 21
  changes, 3 due, 308 not yet, none of the "not yet" answers for a change the signer had judged ready, no failed look.
  In the placer a "not yet" holds the whole item (SKIP-NOTDUE) and a failed look falls back after 3 in a row or 24 h.

## The XO's rulings on phase 1 (7 Dec, received 13:07Z; relayed text, not verified by this session beyond reading it)

1. Lanes 9 and 6 are briefed and start only after the release 37 cut. `rr/wholecrate-due.py` may be written now,
   read-only and inert. Phase 2 is briefed after 37, change-revision-7568dcca3 and change-revision-def9a821f.
2. `record`: the first quiet minute after all three parts pass their fixtures and the observer has read them; target
   Monday afternoon AEDT. This session sends the minute, the XO confirms.
3. `on`: Tuesday 8 December 20:00 AEDT, on condition that the record has shown, on real heads, that each commit got at
   most one due launch and that no due launch happened on a head the signer then refused for another reason. If either
   fails, `on` waits and this session and the observer tell the XO on Tuesday.
4. Once `on`: no hand-launched whole-crate row at a commit that is not ready, except a row the XO names in
   `rr/CHANGES.md` with its reason. While `record` runs, hand rows are allowed and recorded as such.

## How red full-suite results came to sit on merged commits (traced 6 Dec 13:28Z; verified from the hosts' logs and the signer's log)

Lane 4's oracle found 11 red test targets on 8 commits that merged. Read-only trace of each commit's full test-suite
logs on both hosts (`~/review_lane/detached/*-<head8>-*.log`) and of the signer's own lines (`autosign-timer.log`):

| Change, commit | Full-suite logs at that commit | How it merged |
|---|---|---|
| change-revision-1ff794fdd revision-a8c7d836d | red 4 Dec 10:31Z, green 13:14Z | a second run at the same commit went green; the signer takes the newest |
| change-revision-95cfcac16 revision-458de4b75 | red 4 Dec 08:07Z, green 10:14Z | the same |
| change-revision-4efde8858 revision-ad53119a6 | green 4 Dec 07:24Z (one log) | its red was a later named-test re-run in another row, not the full suite |
| change-revision-6262da8f4 revision-44d8584dc | red 3 Dec 00:09Z, no other | by an XO hand ruling that removed the red row and the arm's NOT-RUN line for this head (merged 3 Dec 05:12Z) |
| change-revision-7dc67a1c6 revision-8dced2f78 | red 2 Dec 22:13Z, no other | by an XO hand ruling (merged 3 Dec 05:08Z) |
| change-revision-60482e091 revision-fc71e25c0 | red 2 Dec 23:35Z, no other | by an XO hand ruling (merged 3 Dec 07:12Z) |
| change-revision-6e4c164c6 revision-688959a88 | red 2 Dec 23:49Z, no other | by an XO hand ruling (merged 3 Dec 05:10Z) |
| change-revision-5725a2836 revision-0655adf58 | red 2 Dec 08:35Z, no other | by an XO hand ruling crediting a green run at another head (merged 2 Dec 14:18Z) |

**CORRECTED 13:59Z (lane 9 found it; then verified by this session in `/var/tmp/lane-nine/xo-go-oneoff.txt`).** The first
version of this section said the five merged because the signer counted the crate as tested through a small green row
and "the red full-suite row was not a refusing reason at that date". That was wrong. The red full-suite row WAS a
refusing reason, and so was the arm's NOT-RUN line for the check. Each was removed for that head by a recorded hand
ruling of the XO in the signer's one-off file:

| Change | One-off lines at its head (file line numbers) | The ruling's stated reason |
|---|---|---|
| change-revision-5725a2836 revision-0655adf58 | 20 to 31: `R: T:check-tests-lane newest rc=1`, `A: arm bad scripts/check-tests-lane.sh`, and others | XO 2 Dec 09:2xZ: tests-lane credited from a green full-suite row at another head that contained this change (`l4tl15169b-revision-e1b7ea634-c`) |
| change-revision-6e4c164c6 revision-688959a88 | 81 to 83, 93: the arm line, the red and the still-running full-suite rows | xo-go 3 Dec 10:36 and 12:1x AEDT (observer 10:33 and 12:17): a test-file-only head; its own changed test programs passed at this head; "other-program reds not this head's" |
| change-revision-7dc67a1c6 revision-8dced2f78 | 84, 85: the arm line and `R: T:check-tests-lane newest rc=1` | xo-go 3 Dec 10:36 AEDT: test-file-only head, its changed program passed at this head |
| change-revision-6262da8f4 revision-44d8584dc | 91, 92: the same two | xo-go 3 Dec 11:2x AEDT: the only failure was the timed load test, "not of this head" (it touches one other file); the program was re-run green |
| change-revision-60482e091 revision-fc71e25c0 | 94, 95: the same two | xo-go 3 Dec 11:5x AEDT: five reds "not of this head", with a same-base control row green and a confirmed cause fixed elsewhere |

So the route by which red full-suite runs merged was the hand ruling: a red judged not to be the change's own, or a
test-file-only change, each with its reason written down. The "OWN-T" line explains only why no separate [private quotation omitted] reason appeared once the two tests-lane reasons were dropped. How the error was made: the trace read the
signer's log at the signing, saw no tests-lane reason, and concluded there had been none, without looking for the file
that removes reasons. Lane 9 graded change-revision-6262da8f4 again on its 26 real logs with the one-off file emptied: it refuses, on the
red full-suite row, a clippy reason and the arm's NOT-RUN line.

What stays true and matters for the design: the "OWN-T" reading is met by a one-program row (today's verdicts show
`T:sample_project-api[embedded-frontend]` meeting it), so "a whole-crate run is missing" must be read from the arm's
uncovered NOT-RUN line, as below.

What this sets for the design:
- Lane 9's `whole_crate_view` takes "a whole-crate run is still missing" from the arm's uncovered NOT-RUN line for
  `scripts/check-tests-lane.sh`, never from "OWN-T", which a small row satisfies. (Built by lane 9 in a private copy,
  7 Dec: it names the gate, not crates, and does not count as other refusals the two reasons the whole-crate run itself
  clears.)
- The rule "a green selected run is never evidence that a crate was tested" (section 6) must be tested against the
  shape: a head whose only crate evidence is a small green row and a selected green row must be refused.
- A hand ruling in the one-off file can remove the whole-crate requirement for one head, as it can today. Phase 1 does
  not change that route; the record-only days should count how often it is used, since a due launch that a hand ruling
  then makes unnecessary is a wasted row.

Recorded as an observation, not a requirement (the observer, 7 Dec 00:28 AEDT: a stricter rule for crediting a green
re-run would be a new merge rule, and that is the operator's to make, on evidence): two of the eight are the re-run
pattern, a red and then a green at the same commit. (An earlier version said nothing recorded why the second run was
believed. Not so, at least for change-revision-1ff794fdd: the signer's one-off file, line 180, names its green run as "the rule-B re-run"
and quotes the host load at its start and end from the row's own LOAD-START and LOAD-END lines. This session has not
read what rule B is.) The two red rows in the store started and ended at host loads of 60 to 63 and 55 to 22, below the 85 at which a
red is re-run. The timed test `mcp_governed_retrieval_load_tests` is red on four of the eight commits; the observer has
asked that it go to its owning lane after the cut as a test defect. A week's table of red-then-green pairs with the
host load beside each is the evidence the operator could rule on; it is not built.

## Narrowing a manifest or lock change ("route 2"): measured, and not worth building (6 Dec 16:17Z)

Owed to the observer as a design. Measured first, over the 93 full test-suite rows in the store whose own log said
WHOLE-backend (165.9 slot-hours; `train/bin/measure/route2.py`, read-only: the store, the rows' scope lines, git
plumbing in the product clone). For each: why it went whole, and what a narrow rule would have put in scope. The
narrow rule for `backend/Cargo.lock` is lane 6's `rr/gated-rows.py` (only workspace crates whose locked graph
changed, and their dependents); for `backend/Cargo.toml`, a rule tried here only on paper (crates that inherit a
changed `[workspace.dependencies]` entry, and their dependents; any other change to the workspace manifest stays whole).

| Why the row ran the whole backend | Rows | Slot-hours | Under the narrow rule |
|---|---|---|---|
| The manifest or lock differ from MAIN only, not from the change's own base | 68 | 121.3 | not this rule's case: the base fix (change-revision-e93a4ba23/change-revision-39dd1c804) already narrows these |
| It changes `Cargo.lock` (14 rows) or both files (3 rows) against its own base | 17 | 30.3 | `sample_project-api` is still in scope in every one (10 to 63 crates affected) |
| It changes both files, and the workspace manifest changed outside its dependency table | 4 | 7.1 | stays whole |
| No manifest or lock in its diff (whole for another reason, not read) | 4 | 7.1 | not this rule's case |

So in none of the 21 rows that really change the manifest or lock would the narrow rule have taken `sample_project-api`
out of scope, and a run with that crate in scope costs as much as the whole backend (115 against 105 minutes). Measured
saving: nil. **Route 2 is withdrawn as a proposal.** The cost of these rows is the crate, not the widening; what
reduces it is running the crate's suite once per change (phase 1) and selecting inside it (phase 2).

### The gate-row guard ON (10:27:00Z on 7 Dec) and its first read (10:51:36Z; written 10:57Z)

Lane 6 moved `rr/WHOLECRATE-GATEROW` from record to on at 10:27:00.291Z on the XO's order (rr/CHANGES.md 10:27:06Z;
undo: the same move with `record`). First read, 25 minutes, with this session's `guard-effect.py` (scratch) and the
guard's own log `rr/gaterow-wcguard.log`:

- Rows started 34; whole-crate rows started 2: change-revision-3c2058f24 revision-60b26593a at 10:37:23Z (release 38: the guard answered NOT-DUE
  and the row launched once on its force file, logged EXEMPT-FORCE) and change-071804852 revision-0f8b932cb at 10:39:55Z (the placer's own
  DUE answer of 10:37:54Z). The guard has refused nothing yet, so there is no effect of the guard itself to measure.
- A third row first counted here, l5st15737 at 10:29:45Z, is `check-tests-lane.sh --self-test` (52 s), not a
  whole-crate run: the count matched on the script name. Lane 6 confirms the guard acts only on the exact gate token
  `scripts/check-tests-lane.sh`, so the self-test is outside it by design. Its hint does carry "check-tests-lane", so
  the asking-head rule and the picker's full-suite cap treat it as a full-suite waiter.
- Whole-crate share of row time: rows started since 10:27:00Z, 0.4 of 3.6 row-hours = 12%; counting rows already
  running across 10:27:00Z, 22%. Before: 30% for 07:38Z to 10:21Z, 37% in the 24 hours before option B.
- Due questions since: 215 about 57 commits, 212 NOT-DUE and 3 DUE. Launch reports 2, both asked first; unasked
  launches none. READY changes without a whole-crate row: none (change-071804852 and change-revision-95d7424d2 each have one running).

## Logged, not findings (8 Dec 2026)

Three hypotheses read from code by lane 9 and passed on by the XO at 03:56Z; none has been seen live, and the observer
ruled them "log, not a finding". No action.

1. `rr/queue-X-gaterow.sh:112` can launch a twin of a running whole-crate row: placeholder adoption runs only after
   the signer returns DUE, so three failed signer looks in a row reach WC-FALLBACK and launch anyway.
2. `L6_MOVED=1` (`queue-X-gaterow.sh:78`) and `L6_TL_NOTDUE_OK=1` (`:81`) skip the whole-crate ask entirely.
3. `rr/tl-dup.sh:11` fails open on an unreadable host log, so a duplicate whole-crate cover copy is not dropped then.

The first can be counted from the hourly whole-crate samples (`train/bin/measure/wc_fallbacks.py`) if it is to become
a finding.

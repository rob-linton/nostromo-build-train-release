# Implementation plan: throughput first, and a train another project can pick up

Written 28 Dec 2026, 00:29Z (11:29 AEDT) by the build-train session, on the operator's order of 28 Dec 2026: [private quotation omitted]

**Status: PROPOSED. Nothing in this plan is installed, and nothing in it has started.** The operator's answers of
28 Dec 2026, 12:02 AEDT (question dialog, in the build-train session): phase 0 does **not** start yet ("Not yet"); it
waits for his word. T1's automatic lift is built in record-only form only, and switching it on is his ruling after he
has seen the week ("Record-only, decide later").

**Nothing in this plan is installed.** It follows from the research paper beside it,
`agentic-git-and-cicd.md`. Every figure is from that paper, from `docs/CHANGE-TRACKER.md` or from a command run on
28 Dec 2026; where a figure is older its date is given. A step marked *hypothesis* has no measurement yet.

## Contents

1. What this plan keeps to
2. What is in and what is out
3. Part A: throughput (T1 to T6)
4. Part B: a train another project can pick up (P1 to P7)
5. Order of work
6. What a second project would change, as it stands today
7. Decisions this plan needs
8. Not verified

## 1. What this plan keeps to

- **No check is added that a change must pass before it lands.** Nothing here lowers the merge bar either: every
  landing still needs the signer's SIGN with 0 reasons at the exact head.
- **Nothing pauses, holds or throttles changes** (the operator, 9 Dec 2026). One recommendation of the paper, a cap on
  the heads a change may push after ready, is a throttle and is taken out (section 2).
- **Measure first, replay over several days, harm side first.** Each work package starts with a read-only measure and
  names the size at which it is dropped.
- **A lane's file is changed by its lane.** Changes to lane 6's and lane 9's live files go as patches under
  `train/patches/<name>/` through the XO. A change that cuts PR hours may be installed first and reviewed after
  (the operator, 12 Dec 2026); the sign bar, machines, GitHub settings and deletion keep the normal route.
- **The train stays specific to this product.** Part B separates and names the specific parts. It does not make them
  generic.
- **The simplest form first.** Where a table file or a document does the job, no framework is built.

## 2. What is in and what is out

| Finding of the paper | In or out | Why |
|---|---|---|
| Rule on classes of change, not on each change | **In: T1** | The largest pool: 393 pull-request hours stood on 22 signed changes at 23:51Z on 27 Dec |
| Cut rework after ready | **In: T2**, without the head cap | 275 pull-request hours a day (42%). The cap is a throttle: out |
| A compile cache keyed on content | **In: T3** | Rows run are 212 pull-request hours a day, and compile is the cost of a row |
| A door that is not a pull request | **In: T4** | 676 finished heads waited 216 head-hours for a first row in 24 h (A330's measure, 27 Dec) |
| The train rebases, not the lane | **In: T5** | A conflicting change lands nothing until a lane comes back to it |
| A verified pointer | **In: T6, small and conditional** | One ref and one line in the lanes' list. Kept only if its measure shows hours |
| A culprit finder and a machine revert | **Out** | Safety at a cost in machine time. A red on main already does not stop the changes behind it (the inherited-red waiver) |
| A reliability record for every test | **Out** | A record with no use at the merge bar is a check for its own sake |
| Test evidence keyed to content | **Out for now** | Measured on 6 Dec (`docs/RESULT-REUSE.md`): at most 22 slot-hours a day, 6%. Reopened only if T2's measure shows base moves are a large cause of rework |
| A selector that learns which tests a change breaks | **Out** | A narrow step runs a median of 9 tests. The cost is the build, which T3 addresses |
| Batching and speculation | **Out** | There is no queue lock to batch behind |
| Shard the daily whole run | **Out of this plan** | It is the net's capacity, not a change's wait. The scorecard's section 10 already shows it |
| A new version control system | **Out** | Not needed at about 500 landings a day |

## 3. Part A: throughput

Each package gives the pool it draws on, what already exists, the steps, who owns them, how success is read and the
size at which it is dropped. Owners are roles: the optimiser (this repo's session), lane 6 (launchers, picker, hold
files, main's merge loop), lane 9 (signer, integration merges), the XO, the observer, the operator.

**One thing changes the ranking soon.** Waiting for a slot is 0 minutes today on 96 processors and 64 slots. At
release 44 FINAL the build machine goes back to 48 processors and 28 slots (the operator, 25 Dec 2026). From then the
machine can be the constraint again, and T3 moves up.

### T1. Holds by class, with a default and a time limit

**Pool.** 22 signed changes on hold for 393 pull-request hours at 23:51Z on 27 Dec. 93 of the day's 380 merges were
held after signing, for 71 pull-request hours.

**What exists.** A hold is the `hold` label plus `rr/HOLD-<PR>.txt` with free text. `signed_on_hold.py` already sorts
open holds into OBSERVER, XO, ORDER, STALE-HEAD and MET. `held_line.py` (a 10-minute timer) tells lane 6 and the XO
once per head when a hold's reason is over. `plays_waiting.py` and `order_holds.py` read plays and landing orders.
The observer's rule of 27 Dec lets a change whose only missing thing is a play land first under four conditions.
All lifting is by hand.

**Steps.**

1. *Measure.* `hold_ledger.py <days>`: the recorder commits `live/rr/HOLD-*.txt` every 10 minutes, so git holds each
   hold's whole life. For every hold of the last 7 days: its class (the five above, plus play, reader, the operator's
   word, release scope), the hours from signature to lift, and who lifted. Output: holds and pull-request hours by
   class. Read-only. Owner: the optimiser.
2. *A first line a machine can read.* `class=<reader|order|play|operator|cut|other> until=<UTC> default=<land|keep>
   by=<role>` as line 1 of each hold file, free text below. Written by lane 6's hold writer (`op.sh` and its hold
   command). A file without the line is `other`, handled as today.
3. *Automatic lift where the condition is a fact.* `hold_lift.py`: for class `order` when the named change is merged,
   for `reader` when the reader's line with 0 HIGH stands at the head, and for today's MET. It removes the label and
   moves the file to `rr/held-done/`. One week record-only first: it logs what it would lift and when, beside the
   minute a hand did it. Off file: `rr/HOLD-AUTOLIFT-OFF`. Owner: lane 6 installs, the optimiser builds and measures.
4. *The time limit.* Past `until`: `default=land` lifts and tells the XO in one line; `default=keep` tells the hold's
   owner once. No hold stands without a date.
5. *The operator's own holds.* A hold of class `operator` goes into the next `/blockers` list by itself. A question
   with a standing yes (the operator, 25 Dec: [private quotation omitted]) is answered from a table of those yeses.

**Owner and route.** The classes, their defaults and their limits are the operator's and the observer's (section 7).
Steps 1 to 3 change no signature and add no check. The lift is a train script: observer review; install-first is
open to it as a PR-hour cut.

**Success.** `SIGNED AND STILL HELD` in `pr_flow.py` falls by half within a week of step 3 going on, and
`HELD AFTER SIGNING` per day with it.

**Brake.** A change lifted by the machine and reverted inside 24 hours counts against its class. Two in a week puts
that class back to hand lifting.

**Drop.** If the ledger shows over two thirds of the hours in class `operator` or `cut`, steps 3 and 4 are small and
only step 5 is built.

### T2. Rework after ready: one answer, early

**Pool.** 275 pull-request hours a day between ready and the commit that finally merges, 42% of all pull-request
hours. 250 head moves on 151 changes in 24 hours.

**What exists.** The signer prints every reason for a refusal (`autosign-l9.py <PR> --json`). Auto-one orders its
sweep READY first, then heads nobody has looked at (A314). The draft filler gives drafts their rows in free slots.
Launcher v9 (one test row plus one gate row from the signer's reasons) has been PLANNED since 12 Dec.

**Steps.**

1. *Measure.* `rework_why.py <hours>`: for each head a ready change replaced, the cause, read from the store and the
   signer's log at the old head: a red step, a conflict or a base merge, a reader's finding, a refusal the lane
   learned from a signer round, or none of these. Pull-request hours by cause, over 5 days. Read-only. Owner: the
   optimiser.
2. *Build only for the top causes.*
   - A refusal learned late: `verdict <PR>` for lanes, a wrapper over the signer's dry read that lists every open
     need at once, with the row that would close each. Lanes call it before marking ready. Owner: lane 9 for the
     read, the optimiser for the wrapper.
   - A reader's finding after the rows: the reader starts at READY beside the rows, not after them. Owner: the XO.
   - A base merge: goes to T5.
   - A red step found by a second row: finish launcher v9, so that all of a head's rows start together.
3. *No cap.* The paper's cap on heads after ready is not built.

**Success.** Stage 2 of `pr_flow.py` (rework after ready) under 30% of pull-request hours.

**Drop.** A cause under 10% of the rework hours gets nothing built.

### T3. Build once: the compile cache, then warm slots

**Pool.** Rows run are 212 pull-request hours a day (median 26 minutes, p90 70). On 14 Dec a row's first cargo step
held 42% of build hours, and 300 of 586 first steps compiled 30 or more crates.

**What exists.** A133: `sccache` on one slot. The form with a fixed path per slot saved 36% on a commit already in the
cache and about 10% on a new commit; the form keyed to each worktree is blocked on the observer's test 5. The
observer's YES stands for a shadow trial on one slot, with a bar of 15% of cargo time and no unexplained mismatch; it
has waited for a minute since mid-December. Kept worktrees were tried and saved nothing (`docs/STATE-2026-12-12.md`,
section 10). A270 shares one build among a row's API steps. A292 gives a hand row the warmest free slot.

**Steps.**

1. *Measure again.* `profile.py` with a fresh steps file. The 42% is two weeks old; the launcher, the slot count and
   the build-folder clean-up (A273, A296) changed since. Owner: the optimiser.
2. *Run the trial that is already approved.* A133's shadow trial on one slot, to its own bar. Owner: lane 6, on the
   XO's minute.
3. *If it passes:* every slot, one step of 8 slots at a time, each step read against the bar.
4. *If it fails:* the two untried forms, cheapest first. (a) Warm placement for automatic rows: the picker prefers
   the free slot whose build folder last built the nearest commit, as A292 does for hand rows. (b) One cargo command
   per head: fold a head's steps into one build, as A270 did inside a row.
5. *Keep slots warm.* `slot_empties.py` already reads what a cold slot costs (15 to 25 minutes a rebuild). At the
   step back to 28 slots, set the clean-up so a slot is emptied only when disk needs it.

**Success.** Median row time at the merged head under 20 minutes, and build-hours per merge under 0.8.

**Drop.** If step 1 shows the first cargo step under 25% of build hours, stop after step 2.

### T4. A finished head is tested and opened with no hand in between

**Pool.** A330's measure of 27 Dec: 676 finished heads in 24 hours waited a median of 10 minutes for a first row, 84
of them over 30 minutes, 216 head-hours. A bundle became a pull request in a median of 12 minutes from a local lane
and 27 from a remote one (25 Dec), and 65 of 78 waiting remote bundles had never been passed on.

**What exists.** `train-handoff-copy.timer` brings finished bundles from the remote lane machines every 3 minutes.
A330, the row starter (`train/patches/row-starter/`), starts a finished head's proof row from a small file of step
names: drafted, 17 of 17 tests, its dry day running since 28 Dec 01:40 AEDT, not installed. Lane 6 opens every pull
request; since 28 Dec lane 5 is a second hand, on hold only. The signer already credits a green step at the exact
head from any row, so a proof row counts when the pull request has the same commit.

**Steps.**

1. Finish A330 by the observer's five points, after the package of 28 Dec. Owner: the optimiser; lane 6 writes
   `rr/start-proof-row.sh`.
2. *Measure.* How many proof rows are at the commit that later became a pull request's head. Where the commit
   differs, the proof row bought nothing at the merge. Owner: the optimiser.
3. *The opener.* `pr_opener.py`: for a bundle with `.READY` whose head `heads_without_row.py --content` reads START
   and whose proof row is green, open the pull request at that exact commit, on hold, with the lane's page as its
   body. One opener a head (the lock lanes 5 and 6 share). Record-only for a day: what it would open against what
   the hands opened. Owner: lane 6's rule; the optimiser builds.
4. With T1, the hold such a change is opened with carries a class, so `reader` and `order` holds lift themselves.

**Success.** `bundles_waiting.py`: a bundle is a pull request within 5 minutes at the median, and none waits unseen.
Finished heads with no row over 30 minutes: 0.

**Drop.** None: steps 1 and 2 are already agreed work.

### T5. The train joins main for a signed change

**Pool.** 6 of 33 ready changes conflicted with main at 23:54Z on 27 Dec. 37 of 123 open changes clashed on 26 Dec.
The pull-request hours are not measured: step 1.

**What exists.** `change_stock.py` lists each clash, its files, and the files that stand in the clashes of three or
more changes. The watchdog tells a stale CONFLICTING from a true one by `git merge-tree` (A81). The rule today: the
change that lands second merges the base once, and its lane does it. The signer's restack credit carries green plain
cargo steps across a base merge when the patch is equal and the base's movement misses the tested crates.

**Steps.**

1. *Measure.* From the per-PR tracker's history: hours each ready change spent CONFLICTING over 5 days, and how many
   of those conflicts were confined to files with a mechanical answer. Owner: the optimiser.
2. *The joiner.* `auto_join.py`, in a scratch clone: merge the base into the change's branch. A clean merge is pushed
   as the new head. A conflict only in files on a short list with a rule each (generated files, lock files, lists
   that only grow) is resolved by that rule and pushed. Record-only first: what it would push, compared with what
   the lane later pushed.
3. *Any other conflict* goes at once to a standing join lane with the clash files, not back to an author lane that
   may be busy. Owner: the XO names the lane.
4. *The files that clash again and again* (three changes or more) each get one structural job, as the citation pages
   and the shared log did in December.

**The bar does not move.** The joined head is a new head. Its rows run, the restack credit applies where it holds,
and the signer grades it as any other.

**Success.** No signed change CONFLICTING for over 30 minutes. `signed but conflicting` in the scorecard at 0.

**Drop.** Under 20 pull-request hours a day in step 1: build nothing, keep step 4.

### T6. A pointer to the newest green main (conditional)

**Pool.** Not measured. *Hypothesis:* a lane that starts from a red main spends rows and a signer round learning
that its red is inherited.

**What exists.** Main's tip check gives a verdict per tip, about hourly. `rr/main-last-green.txt` is named in the
scripts and was never written. The signer waives an inherited red only when a base row shows the same failure.

**Steps.**

1. *Measure.* From the signer's receipts over 5 days: changes that carried `INHERITED` or `INHERITED-NO`, and the
   hours from their first red row to their signature. Owner: the optimiser.
2. *Only if step 1 shows over 20 pull-request hours a day:* the tip check writes the newest green commit to
   `rr/main-last-green.txt`, and the lanes' list tells a lane to start new work from it. One file, one line. No
   branch protection, no gate, nothing reads it at the merge.

**Not in this package:** a culprit search and a machine revert.

## 4. Part B: a train another project can pick up

### What was measured, 28 Dec 2026

The train's own code is already mostly generic. The product knowledge sits in three places: literals scattered
through the generic code, the lanes' launchers, and the signer.

| Program (`train/`) | Lines | Lines that name this product, its hosts or its toolchain |
|---|---|---|
| `bin/evlog.py` (event log and store) | 323 | 1 |
| `bin/reaper.py` | 670 | 1 |
| `bin/sched_guard.py` | 158 | 0 |
| `sched/pick.py` (the engine) | 2,298 | 18 |
| `bin/watchdog.py` | 5,044 | 34 |
| `host/rowscan.py` | 472 | 8 |
| `lib/trainlib.py` | 245 | 8 |
| `bin/measure/train-scorecard.py` | 518 | 25 |
| `bin/pairwatch.py` | 679 | 31 |

- `train/` holds 580 Python and shell files. A build host's name stands in 176 of them, lane 6's folder path in 198,
  the product's name in 206, and a Rust tool's name in 197.
- `train/lib/trainlib.py` takes four values from the environment already (`TRAIN_V3_STATE`, `TRAIN_RR`,
  `TRAIN_REPO_SLUG`, `TRAIN_PRODUCT_CLONE`). The hosts and the two branches are fixed in the file. The processor
  count 96 is fixed in four files (`docs/STATE-2026-12-12.md`, section 3).
- The lanes' live scripts hold the rest: the signer is 8,999 lines, auto-one 1,336, the picker 1,079.
  `live/rr/` has 3,051 files.
- `lanes/` (13 Dec, `docs/SOURCE-CONTROL.md` part C2) can already hold the merge-path files as source: a manifest of
  51 lines and `sync.py`. How far the lanes have adopted it was not checked.

### The four layers

| Layer | What it holds | Where it is today | For a second project |
|---|---|---|---|
| **Core** | The store and event log, the picker engine, the reaper, the guard, the watchdog's rule runner, the recorder, the status page, the flow measures | `train/lib`, `train/sched`, most of `train/bin` | Used as it is |
| **Site profile** | Repo name, branches, hosts, slots, processors, folder paths, the names of the required checks, the role names | Four environment values, and literals in 170 to 200 files | One file to write |
| **Project adapter** | What a change runs: steps by changed path, which tier each step runs in, the toolchain's own handling (cargo, Flutter, the RAM database, the compile limiter), the signer's product rules | Lane 6's launchers, lane 9's signer, the product repo's `scripts/local-gates.tsv`, and in `train/`: `pairwatch.py`, `guest_rows.py`, `optional_*.py`, `node_d/`, `github-full-run/` | Written anew. This is most of the work, and it should be |
| **Operating model** | Lanes, the XO, the observer, holds, the change log, the skills, `CLAUDE.md` | `.claude/`, `docs/` | Names change, the rules stay |

### The five contracts

A project's adapter is free to be as specific as it likes as long as it keeps five contracts. They exist today,
unwritten. Writing them down is the largest step toward a second project and changes no code.

| Contract | Between | Today's form |
|---|---|---|
| **Row** | Any launcher and the core | A tag `<stem>-<sha8>-<slot>`; a log with one `== rc=` line per step and an end line; the NOT-RUN stamp; steps as `[rc, "T:<label>"]`. Read by `rowscan.py` |
| **Pick** | Any launcher and the picker | Ask with a hint; the answer is a slot, HOLD or PAUSED (`docs/CALLERS.md`) |
| **Verdict** | The signer and everything that reads it | SIGN, or reasons by kind (T, G, R, A, V and the rest), as JSON; a receipt file named by the head's commit id |
| **Merge** | The signer and the merge loops | A queue line per signed head; a merge pinned to that head; the required statuses posted first |
| **Switch** | Every script and its operator | A file's presence in the control folder, read on every pass, undone by removing it, with a change-log line |

### Steps

**P1. A layer for every file, and a porting page made from it.** `train/LAYERS.tsv`: one line a file under `train/`
and `lanes/` with its layer (core, profile, adapter, model). `train/bin/measure/portability.py` writes
`docs/PORTING.md` from it: each file, its layer, and the product terms it names from a term list
(`train/profile/terms.txt`). It also prints the core files that name a product term: the work list for P2. Read-only,
no gate, run in the optimiser's pass like `script_coverage.py`. Owner: the optimiser.

**P2. One profile file.** `train/profile/ExampleOrg.env`, read by `trainlib.py` when `TRAIN_PROFILE` is unset: the repo,
the branches, the hosts with their slot digits, the processor count, the folder paths, the required check names, the
host-access command. The defaults are today's values, so nothing changes in behaviour. Then the core files (about
130 lines in the nine programs above) take their literals from `trainlib`. The measure tools follow when touched;
they are not converted in bulk. Proof: every existing suite passes unchanged, one suite at a time on the fleet box.
Install: services restart one at a time, five seconds apart. Route: the observer reads it first; it cuts no PR hours,
so the install-first exception does not apply. **After release 44 FINAL.** Owner: the optimiser.

**P3. The contracts as a page.** `docs/CONTRACTS.md`: the five contracts above, each with its exact fields, one real
example from the record and the test that pins it (`test_collectors.py`, `callers-test.sh` and the like). No code.
Owner: the optimiser; lanes 6 and 9 read their parts.

**P4. One steps table.** Today the launcher, the strip filter and the signer each carry their own list of what a
change needs, and they drift: the scorecard still found `T:clippy-p-*` steps running per change on 27 Dec, and the
shared moved-check file has been an open item since 12 Dec. One table, `steps.tsv`: label, command, the paths it
applies to, its tier (per change, main's tip, daily, cut), what it needs (database, cache port), its weight. The
product's `scripts/local-gates.tsv` is the model and may be the file. This is the adapter's centre: a second project
writes this table and little else for its first rows. It is also throughput work (fewer launcher gaps, no moved check
run per change). Start with the open item, the shared moved-check file, then add the tier column. Owners: lanes 6
and 9; the optimiser drafts the patch.

**P5. The signer's rules, sorted.** `docs/SIGNER-RULES.md`: every rule of `docs/STATE-2026-12-12.md` section 9 marked
generic or product. Generic: a result counts only at the exact head; a row ended by a signal with no step is no
result; the inherited-red waiver; the restack credit; the docs-only carry; a required step ordered for one head.
Product: clippy at the cut, the feature gates, the hermetic secrets test, the routing eval, the security-gate list.
**The signer itself is not refactored.** It is the sign bar, it is lane 9's, and its specificity is what makes it
fast. Owner: lane 9 reads; the optimiser writes.

**P6. The lanes' scripts with a source.** Finish `docs/SOURCE-CONTROL.md` part C2: the merge-path files installed
from `lanes/` with `lanes/sync.py`. A thing edited in place under `/tmp` cannot be handed to another project. First
find how far adoption got (not checked for this plan). Owners: lanes 6 and 9, through the XO.

**P7. A second profile that runs.** `train/profile/example.env` and a made-up repository of two steps (the row
starter's tests already build one). The core suites run under it on the fleet box, one at a time. What fails names a
product assumption the inventory missed. Then `docs/SETUP-FROM-SCRATCH.md` gets a Part 0, "For another project",
that points at the porting page, the profile, the contracts and the steps table. Owner: the optimiser.

### What Part B does not do

- It does not rewrite a launcher, the picker or the signer in a generic form.
- It does not hide cargo, Flutter or the RAM database behind an interface.
- It does not move live files. `LAYERS.tsv` names a file's layer where the file stands; folders are split only for
  new code, or when a second project starts.
- It adds no check that blocks a commit to this repo.

## 5. Order of work

| Phase | When | Work | Changes the live train |
|---|---|---|---|
| 0. Measure | On the operator's word (not yet, 28 Dec) | T1 step 1, T2 step 1, T3 step 1, T4 step 2, T5 step 1, T6 step 1, P1 | No: read-only tools, each with a test, each run over 5 days or more |
| 1. Finish what is agreed | After the package of 28 Dec | A330 the row starter (T4), A133's shadow trial (T3), launcher v9 and the shared moved-check file (T2, P4) | Yes, each by its existing route |
| 2. Build by measured size | As each measure of phase 0 lands | T1 steps 2 to 5, T5 steps 2 to 4, T4 step 3, T2 step 2, in the order of their measured hours | Yes: record-only first, then on, each with an off file |
| 3. Portability documents | Any time, beside the rest | P3, P5 | No |
| 4. Portability code | After release 44 FINAL | P2, P6, P7 | P2 restarts the v3 services once |

Phase 0 decides the order inside phase 2. A package whose measure falls under its drop line is closed in
`docs/CHANGE-TRACKER.md` with the figure, and not built.

## 6. What a second project would change, as it stands today

This list is the plan's starting estimate. P1 replaces it with a page made from the files.

| A second project | Does this |
|---|---|
| Writes | A profile file (P2). A steps table and the launcher that reads it (P4). Its signer's product rules. Its host set-up: toolchain, caches, test databases |
| Keeps, with new names | The roles, the hold and change-log conventions, the skills, the rules of `CLAUDE.md` |
| Uses unchanged | The store and event log, the picker engine and its rules, the reaper, the guard, the watchdog, the recorder, the status page, `pr_flow.py` and the scorecard's flow sections, the generic half of the signer's rules |
| Does not take | `pairwatch.py`'s cargo knowledge, the guest table, the optional runs, `node_d/`, `github-full-run/` steps, the release-cut scripts |

## 7. Decisions this plan needs

| Decision | Whose | Needed for |
|---|---|---|
| The hold classes, each one's default (land or keep) and time limit | The operator, with the observer | T1 steps 3 and 4 |
| May a machine lift a hold whose own condition is met? **Answered 28 Dec 2026, 12:02 AEDT: record-only, he decides after the week** | The operator | T1 step 3 |
| When phase 0 starts. **Answered 28 Dec 2026, 12:02 AEDT: not yet** | The operator | Phase 0 |
| A minute for A133's shadow trial on one slot | The XO | T3 step 2 |
| A standing join lane for conflicts | The XO | T5 step 3 |
| May a machine open a pull request, on hold, for a finished head with a green proof row? | The observer and lane 6 | T4 step 3 |
| P2's refactor after release 44 FINAL | The observer | P2 |

## 8. Not verified

- T5's and T6's pools are not measured; both packages are conditional on their first step.
- T3's 42% is from 14 Dec and predates the 64-slot machine and the build-folder clean-up.
- Whether A133's trial ran after mid-December was read from the tracker only, which says it waits.
- How far the lanes adopted `lanes/` (P6) was not checked.
- The counts of files that name a product term include tests, measure tools and comments. They size the scatter; they
  are not a count of work.
- The split of the signer's rules in P5 is from the state document's table, not from a reading of the signer's code.

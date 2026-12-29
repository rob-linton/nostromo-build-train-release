# Build train v3: plan

Status: IN PROGRESS. Written Sun 6 Dec 2026, 11:45 AEDT. Deadline: running by 06:00 AEDT Mon 7 Dec 2026.
Owner: session `example-observer-54`, on the operator's order of 6 Dec. Told to: the XO
(`example-observer-b4`) and the observer (`example-observer-bb`).

Evidence base: the white paper, now in this repository at `docs/whitepaper-2026-12-06/build-train-white-paper.md`
(commit revision-014d35a4c; written as `reports/whitepapers/build-train-2026-12-06/build-train-white-paper.md` in the
harness repo (sections cited below as WP §n).

## 1. The order

The operator, 6 Dec: use the white paper to plan and implement fixes to the build train; put all scripts under
version control in a new repo in the ExampleOrg organisation; [private quotation omitted]; use what Uber and others learned; make cost a large part of it ([private quotation omitted]); priorities are batching and "the issue
where the head moves under a train job"; modify the build servers as needed and tell the observer and the XO; running
by Monday morning.

## 2. Constraints that stay in force

1. The merge bar is not lowered. Every check stays as heavy as it is (operator, 18 Nov, 28 Nov, 5 Dec).
2. Only scripts merge, and only signed changes through the runner. Nothing merges through new decision code until it
   has shown the same verdicts as the rules in force, including refusals (observer, 6 Dec).
3. Batching on main: at most four; a red splits to singles; a trial first (operator, 5 Dec).
4. Per-change tests cover only the changed parts; full run before a cut. Union check narrow only (5 and 6 Dec).
5. Never a third build machine. A machine is stopped only when empty, never terminated (2 and 5 Dec).
6. No retries, quarantines or failure tallies as a way to pass (recorded direction, 3 Dec).
7. Lanes 6 and 9 have changes armed on the live files today. A live file under `/var/tmp/example-lane/rr` or
   `/var/tmp/lane-nine` is changed only in a gap the XO names. Everything else (the new repo, new services, the build
   servers, stopping an empty machine) is "tell, then do".
8. Five pacing settings (gap, charge, load hold, picker flag, yield governor) are under a trial: tell the XO first.
9. No merge hold over release scope (the Captain, terminal, 20 Dec 2026 about 09:1x AEDT: [private quotation omitted]; standing: [private quotation omitted]). A PR is never held because it is not in the coming release, "to
   FINAL" or "after the cut". What merges before a cut ships in it; the cut is pinned and what landed is reported
   afterwards (his release-39 rule, 10 Dec). Holds that stay: a dependency on another PR, a red or the sign bar, and
   his own. The optimiser lifted 86 such holds at 22:13-22:20Z 19 Dec (rr/CHANGES).
10. A second reviewer on the review queue (the Captain, terminal, 20 Dec 2026 18:08 AEDT: [private quotation omitted]). When PRs wait on the L9 review alone, a second lane named by the XO writes verdicts beside L9 (as L7 did at
   02:50Z 20 Dec); L9 keeps the auth-rule PRs. At the order: 9 open PRs waiting on the review alone, the oldest about 2 h, while
   the rows cleared in a median 8 min after the resize.
    **How, since 26 Dec 2026 00:30 AEDT (the observer's ruling):** one or two second readers, named by the XO, for plain heads only. Who sees what, labels,
    keys, sign-in, words on a screen and e2e stay with lane 9; manuals with lane 7. The reader sends lane 9 its finding; lane 9 writes the line and names the
    reader. The verdict file, the signer and the bar do not change. (The optimiser also asked the XO that nobody reads their own lane's work.)

## 3. Design decision: rebuild the machinery, keep the rules

The paper's central finding (WP §8.4, §14): the decision rules are sound (304 of 304 merges landed the tree that was
checked; nothing merged on an unknown); the failures are in the machinery around them. Of 33 failure modes, 23 are
specific to the implementation: control state in hand-edited files read by unsupervised loops (R1), several
controllers acting on the same rows (R2), a cold build per row (R3), admission bolted on (R4), one union per change
with whole-chain invalidation (R5), no signals (R7), and the agents' push pattern (R8).

So v3 is NOT a rewrite of the signer or the merge step in 18 hours. Those are 2,300 lines that encode two months of
rulings, are being corrected today, and are the part that works. v3 is a new platform around them:

| Layer | v2 (today) | v3 |
|---|---|---|
| Source of truth for scripts | untracked files edited in place, `.bak` copies | this repo; every live change recorded within minutes; deploy from git (phase 2) |
| Process supervision | transient units and shells inside the agent harness | enabled systemd user units, one copy each, restart policy, graceful stop |
| Knowing it stopped | a model reading logs every 30 min | a watchdog service: heartbeats, stop reasons, alerts within one poll |
| Record of what happened | eight undated logs, verdict files overwritten | one dated, append-only event log and a SQLite state store for rows, changes, queues, holds, unions, merges |
| Rows on replaced heads | queued cover rows cancelled; started rows run on | a reaper stops every row (queued or started) whose head was replaced, closed or merged |
| Main's merged-result check | one union per change | batches of up to four, red splits to singles (the lanes' code, switched on after the trial) |
| Build per row | new worktree, 88 crates rebuilt | kept worktree per slot with commit affinity (lane 8's proven recipe), trialled then rolled out |
| Machines | two 96-core hosts always on | one host by default; the second runs only while the queue needs it (NOT reached: the operator ruled [private quotation omitted] on 6 Dec, section 11, and the measured gate is not met) |
| Decision rules (signer, merge step, union check) | live files | the same files, byte for byte, now tracked |

Phase 2 (after Monday, not in this plan's deadline): replace the polling loops with one scheduler that owns row and
change state in the store, making the repo the deploy source. The event log built now is what makes that safe: it
gives the replay data to prove a new scheduler gives the same verdicts.

## 4. What the published record says, and where it is used

| Lesson | Source (WP §9, §2) | Use in v3 |
|---|---|---|
| Rank work by the probability its result will be used; do not build what will be thrown away | Uber SubmitQueue 2019; probabilistic prioritisation 2025 (builds per change 3.4-5.4 down to 1.9-2.6) | The reaper (WP5). "Will this head still be current when the row ends" is the local form of P(needed). Later: a quiet period before expensive rows. |
| Do not abort in-flight builds without need; preemption hit 40-65% of builds | Uber 2025; Uber open-source allocator keeps running builds | Keep in-flight unions valid: newly eligible members go behind in-flight ones (WP8 patch for lane 9). |
| Batch and split on failure when the failure rate is low | Zuul, bors rollups, GitHub merge groups, Tide; Beheshtian 2021 (batch of 4 saves about half) | Main batching up to four (trial: docs/BATCHING-TRIAL.md; off on both branches until its findings are fixed). Local union failure rate: none in 479 trees. |
| Small or independent changes bypass the queue | Uber BLRD 2023 | Already present (docs-only, tree-equal, nothing-to-compile). Kept. |
| A verified pointer rather than trust in the tip | Google green head; Uber 2026 "verified main" | Already present (main tip guard). Its stops become alerts (WP3, the watchdog). |
| Reuse results keyed on content | Chromium CQ reuse window | Union status is already keyed by tree. Row reuse by (tree, gate): phase 2, needs the event log. |
| Cap an agent change's CI rounds | Stripe (two rounds) | The event log counts launches per change (store view `change_launches`); the watchdog lists open changes over 40 launches as information (`CHANGE-OVER-BUDGET`, live 6 Dec evening). Enforcement needs an operator ruling. |
| Record flaky signal per attempt with host load; resource limits change failure rates | Google, Meta, Silva et al. | Event log records each row's result (store view `row_results`: its worst step, not the wrapper's exit), its attempt number (view `row_attempts`, 6 Dec evening) and the host load at its start and end. No retry or quarantine policy is added. |
| Supervision and recovery time are first-class metrics | DORA | Watchdog: stop-to-alert time recorded per incident. |
| Build once, test many; freshness by file time makes fresh worktrees cold | Cargo docs, nextest archives, matklad | Kept worktree (WP7; not live: lane 8's change change-revision-def9a821f is with lane 6 for signing). |

Not adopted: deep speculation and full BLRD (need workers on the order of the arrival rate); relax-then-verify-after
(gives up the tree-equality guarantee).

## 5. Work packages

Each package lists what it changes on a live path. "None" means it can go live as soon as it passes its own test.

### WP1. Version control (candidate behind R1) — live path: none
- Repo `ExampleOrg/build-train` (private). Layout: `live/` (the live scripts, as found), `train/` (new v3 code),
  `docs/`.
- `train/bin/snapshot.sh`: copies the live scripts, units and control files into `live/` by an allow-list (scripts,
  unit files, runbooks, change log; never logs, state, receipts, `.bak` copies or anything matching a secret
  pattern), read-only on the live side.
- `train-drift.timer` (every 10 min): snapshot, commit if anything changed (message lists files and sha256), push.
  From tonight every in-place edit by a lane is in git history within 10 minutes, with no change to how lanes work.
- Phase 2 inverts the direction (edit in the repo, `deploy.sh` installs, the watchdog flags live drift).
- Done when: `live/` holds every script the loops execute; a hand edit to a copy of a live file shows up as a commit.

### WP2. Event log and state store (WP §12; root cause R7) — live path: none (reads only); build servers: a reader
- `train/bin/evlog.py`: one service on the fleet box. Every 60 s it reads, and appends dated JSON lines to
  `~/train-v3/events/YYYY-MM-DD.jsonl` and upserts SQLite `~/train-v3/state.db`:
  - rows: launch record (queued), host log START / step results / END / NOT-RUN stamps, slot, host, sha, kind, change
    number, load at start and end;
  - changes: open changes with head, base, draft, labels (hold placed / lifted with the time it was seen), head moves;
  - signer: each round's verdict per head with its refusal reasons;
  - queues: each line entering and leaving both merge queues;
  - unions: every status-file transition per tree (captured before a relaunch overwrites it);
  - merges, refusals and stops from both merge logs; hold files appearing and going;
  - loop heartbeats (unit state, last log line age) and host load, slots busy, rows waiting.
- On each build host: `train-rowscan` (a user timer, 60 s) writes `~/train-v3/rows.jsonl` from the row logs, so one
  ssh per host per minute fetches every row's state. This is the only build-server change in WP2.
- `train/bin/report.py`: the paper's tables from the store (lead time, signed-to-merged by held, union outcomes,
  slot-hours by what was tested, superseded share split into "started before / after the head moved", cost per
  merged change). This is what lets the next paper measure instead of reconstruct.
- Done when: the report reproduces today's merges and row counts against git and the hosts for a 2-hour window.

### WP3. Watchdog (WP §11.4 candidate 1; plan step D-5) — live path: none
- `train/bin/watchdog.py`, a service. Alerts, never acts. Rules, each with a named alert:
  a loop's unit or process is gone, or exited "success" on a deliberate stop (exit 2, 6, 7); a loop's log is silent
  past three periods; `AMRUN-STOPPED` or a hold file present past a threshold; a signed change queued with no merge
  and no hold in force; rows waiting beside empty offered slots; a build host empty for 30 min (candidate for a
  stop) or absent; the build ssh agent missing; live files differing from the last snapshot for over 20 min.
- Sinks: `~/train-v3/ALERTS.jsonl` and `~/train-v3/STATUS.md` (rewritten each minute; the observer's check and the
  XO's tick read one file instead of ten logs), plus Slack through the fleet's sender when one is reachable from a service (NOT BUILT: the only Slack sender is the
  harness broker's, and a train service using the broker's token needs the XO's ruling; until then an alert reaches a
  person only through a reader of `STATUS.md`, which is the first paper's finding still standing).
- Done when: a seeded stop of a test loop raises its alert within two polls; each alert has a fixture test.

### WP4. Services (WP §11.4 candidate 1; D-4, handed over by lane 6) — live path: process ownership, in XO gaps
- Take lane 6's nine `train-*.service` units, `one-copy.sh` and `install.sh` into the repo. Cut over one loop at a
  time, between rounds, lowest risk first: build agent, rampg sync, guest intake, autocover, slot mover, union
  prune, signer, integration runner, main merge loop. After each: read back unit state, the lock holder, and the
  next round's log line. Rollback: stop the unit, start the old command.
- Add `OnFailure=` and a stop-reason file so a deliberate stop reaches the watchdog.
- Add v3's own units (`train-evlog`, `train-watchdog`, `train-reaper`, `train-drift.timer`), enabled, with linger.
- Done when: `systemctl --user list-units 'train-*'` shows every loop active under a unit and a reboot rehearsal
  list (what comes back) is written. A real reboot is not part of tonight.

### WP5. Reaper: stop rows on replaced heads (operator priority; WP §6.5, §11.4 candidate 2; R8)
- Measured: 45.7% of sampled slot-hours tested commits later replaced. The existing mover cancels only queued
  cover and gate rows; a started row always runs to its end.
- `train/bin/reaper.py`, a service, each 60 s:
  1. open changes and heads from one paged GitHub query, kept in the store;
  2. every queued or running row with a commit: superseded when its change's head moved and the row's commit neither
     is nor contains the new head; or its change is closed or merged at another commit;
  3. queued: cancel with the fleet's `ec2-cancel-queued.sh`; started: stop with `ec2-stop-started.sh` (TERM, 180 s
     grace for cleanup, log stamped `NOT-RUN stopped-superseded`, which the signer already reads as void, never red).
- Never touched: union rows (the chain prunes its own), release proofs and anything in `pp-protect.txt`, rows with no
  commit or an unresolvable change, a row within its last minutes (elapsed over 85% of its kind's usual run), any
  row when GitHub could not be read (fail closed: do nothing).
- Stages: (a) dry run from the moment it is deployed: it logs what it would stop, which gives the avoidable share the
  paper could not split out; (b) live for queued rows of kinds the mover skips; (c) live for started rows. (b) and
  (c) are live actions on rows: the XO is told before each stage.
- Done when: fixture tests cover every "never touched" rule; the dry run's list is checked by hand against GitHub
  for 20 rows with no false positive; after go-live the event log shows slot-hours on already-replaced commits.

### WP6. One build host (operator priority: cost)
- Facts: each host is about USD 5,182 a month, of which about 1,098 is disk that is still paid while stopped. On 5
  and 6 Dec 53-55% of 43 slots were held, about what one host offers (21 or 22).
- Sequence: reaper live (WP5), then drain one host with the fleet's `interim-stop.sh` (it puts the host in
  `SLOTPICK-AVOID` first, so no new row lands), wait until it reads empty twice, stop it. Never with a release claim
  open; never terminate.
- Gate to drain: over the last 2 hours, mean busy slots at or under 18 and 90th-percentile queue wait under 10 min.
- Capacity guard (watchdog rule): on one host, rows waiting over 20 for 20 min, or 90th-percentile wait over 30 min,
  raises `CAPACITY: start the second host`. The start stays the XO's action. The operator is asked whether the
  train may start and stop the second host itself on that rule.
- Done when: one host is stopped with the queue served, or the gate's numbers are reported with the reason it was
  not met.

### WP7. Build reuse: kept worktree and commit affinity (WP §11.4 candidate 3; R3)
- Lane 8 proved the recipe on a side runner (543 s against 1,606 s for two gates of one commit; next commit 1 crate
  rebuilt against 88). Safety rule: one build directory only ever sees one worktree, switched in place.
- Tonight: take lane 8's hand-off into the repo; trial on two slots of the host that stays up, crates rebuilt per
  row and verdict equality recorded in the event log. Roll out to every slot only on a clean trial. This is the
  lever that makes one host hold at Monday load, so it follows WP6's drain rather than gating it.

### WP8. Changes to lane-owned live files, proposed as patches through the XO
1. Main batching on (`MAIN-BATCH-ON`), after the trial numbers: the integration branch's record since 2 Dec and a
   replay of main's last 5 days of single unions grouped in fours.
2. Signer loop (BUILT SMALLER than written here: the patch that went live shortens `launch-missing.sh`'s hold wait
   inside the signing pass; it is not a separate unit, and the skip-cache age is not fixed). As planned: take
   `launch-missing.sh` out of the signing pass (its own unit) and fix the skip-cache age, so a
   round is the 10 minutes it was designed to be (WP §6.3: 23-40 min rounds, median 74 min to a signature).
3. In-flight unions stay valid: a newly eligible member is queued behind the last in-flight one.
4. Dated lines in every loop's log.
Each is a patch file with a fixture test in `train/patches/`, applied by the owning lane in its own gap.

### WP9. Hold visibility (WP §11.4 candidate 8)
- From WP2's change records: which changes carry a hold label and since when (the page prints the change's AUTHOR; who
  placed the hold and why are not recorded yet). `STATUS.md` lists holds older than 2 hours.
  63 of 194 merges were held; their median from signed to merged was 226 minutes against 7.

## 6. Schedule (AEDT)

| When | Work |
|---|---|
| 11:45-12:30 | Repo, plan, first snapshot (WP1). Plan sent to the XO and observer. |
| 12:30-16:30 | Build WP2, WP3, WP5 with tests; build-host row scanner. |
| 16:30-18:00 | Deploy evlog, watchdog, drift timer, reaper in dry run. Check against git and the hosts. |
| 18:00-21:00 | Service cut-over of the loops (WP4), one at a time in XO gaps. Reaper stage (b), then (c). |
| 21:00-23:00 | Batching trial numbers to the XO, observer and operator; patches WP8 to lanes. Kept-worktree trial. |
| 23:00-03:00 | Measure on the event log. Drain and stop one host when the gate is met (WP6). |
| 03:00-06:00 | Watch; first v3 report from the store; hand-over notes and runbook; status to the operator. |

## 7. Risks

| Risk | Guard |
|---|---|
| The reaper stops a row someone needed | Dry run first; void not red; never proofs or unions; fail closed on any read error; one switch file stops it |
| A service cut-over leaves a loop down | One at a time, between rounds, read-back, the watchdog already running before the first cut-over |
| One host cannot carry Monday | Capacity guard and a start by the XO in minutes; the stopped host keeps its disks |
| A third controller on rows (R2) | The reaper never launches or moves; it only ends rows, with the fleet's own tools, and logs each act |
| Collision with lanes' armed changes | No edit to a lane file except through the XO; patches, not edits |
| New code wrong | Fixture tests per rule; everything new is read-only except the reaper and the host stop |

## 8. Reporting

A note to the XO and the observer before each live change: what, why, how to undo. `~/train-v3/STATUS.md` is the
running state. The operator gets a status report when the plan is sent, at each stage that changes cost or merging,
and at 06:00.

## 9. Additions, 6 Dec 12:10 AEDT: first data, lane answers and the independent review

An independent research paper (5 Dec, supplied by the operator) and the first hour of v3's own data change four things.

1. **The wait is upstream of the build hosts now.** The independent paper measured log-creation-to-start on the hosts
   at a median 79.6 minutes on 3 Dec and 9 seconds on 5 Dec; v3's first sample agrees (26 rows running, 1 queued on a
   host). The waiting moved into launchers that poll the slot picker: at 01:02Z, in one minute, the picker gave 2 picks
   and 37 HOLD answers, all for pacing, with 107 launcher units waiting, while the hosts' 5-minute loads were about 47
   and 43 of 96 cores. The event log now records this each minute (`admission.sample`). Admission, not capacity, is
   what a ready row waits on tonight.
2. **Admission is a decision already in front of the operator.** Lane 6 measured that every row kind except the full
   test-suite row adds under 5 to host load in its first ten minutes, while each pick is charged 10 for 300 seconds, and
   that full test-suite rows peak 50 to 60 minutes after their pick, which the charge never sees
   (`/var/tmp/lane_six/CHARGE-BY-KIND.md`, `DESIGN-PACING.md`). The cap of five full test-suite rows per host is on trial.
   v3 does not change a pacing setting tonight; it measures them and puts the charge to the operator with numbers.
3. **The reaper's rule is narrower than "head moved".** Lane 9: the signer reads only rows at the current head, so a
   row at an old head can never count. Lane 6: stop a row only if its commit WAS the head when it launched; a commit
   that never was a head is a deliberate proof. Built that way (53 rule tests). Tonight's waste is small (1 of 19 live
   rows in the first dry pass); the 45.7% was measured on the busiest days.
4. **One host is a load question, not a slot question.** 26 running rows produced a combined 5-minute load of about
   103; one host under the 90 hold carries about 22. The drain gate therefore adds: combined load5 of the two hosts
   under 72 (75% of one host's cores) over the window, and no full test-suite row waiting. The lever is compile load
   per row, which is the kept worktree (WP7): lane 8 is rebasing its patches for a PR, lane 6 trials it on two slots.

Measures added to the report from the independent paper's definitions: rows whose wrapper exit was zero while a step
was red (count them as red by step, never by wrapper); time from a head's first red row to its next push or signature
(first actionable failure, as far as the logs allow); useful merges per running host-hour; pre-dispatch wait.

Ownership changes on 6 Dec: the XO ruled this repo the one home for the train's scripts; the service cut-over (D-4)
moved from lane 6 to this plan, with gaps named by the XO (`docs/CUTOVER.md`); lane 6 runs the batching trial tonight.

## 10. Phase 2 backlog (found while building v3; not in tonight's deadline)

Each item names the evidence. Phase 2 makes this repo the deploy source and replaces conventions with one definition.

1. **One launcher library, launchers as data.** `live/lane_six` holds about 800 hand-generated launcher scripts; 500 define
   their own `gate()` and 479 source `lp.sh`; 1 define `gate()` or `rawgate()` again after sourcing it. Lane 6's
   launch-kind fix of 6 Dec (full test-suite rows marked `SLOTPICK_KIND=tests-lane`) holds only while no launcher
   redefines `rawgate()`: the observer asked that this become one definition, not a convention. Target: one tested
   library in `train/`, a launch described as a list of rows, and a check in the drift recorder that fails on a local
   redefinition.
2. **One writer per row.** Today the mover, the union pruner, the reaper and the lanes can each end or move a row. The
   reaper only ends rows and records each act; phase 2 gives rows one owner with the state store as the record.
3. **Admission by measured resource.** The pick charge is a guess at load per row kind (patch `charge-by-kind`). Per-row
   CPU and memory accounting (a cgroup per row on the hosts) would let the picker admit on what a row actually uses.
4. **Deploy from git.** `live/` records in-place edits. Invert it: edit here, review, `deploy.sh` installs, and the
   watchdog pages on a live file that differs from the repo.
5. **Dated logs at the source.** Eight loops still stamp a time of day with no date; v3 dates them when it reads them.
6. **A real hung-row signal.** DONE 6 Dec: the host scanner reports each row's CPU time, the watchdog's HUNG-ROW rule
   uses it (`test_hungrow.py`), and the status page lists rows with flat CPU time. (A row's log is written at start and
   at each step's end, so log age could not tell a long first step from a hang.)
7. **Retire the product repo's copies** of the train units and scripts with one PR that points here (the XO's ruling),
   once the service cut-over is complete.
8. **`install.sh --check` takes over a minute** (a /proc scan per loop), which is the time a loop is down in each
   cut-over between the stop and the enable. Make the scan one pass.
9. **Heavy picks should weigh host load.** The picker reads load only for the hold at 90, the database-row HOT penalty
   and a one-minute tie-break; a host at load5 86 still wins a pick whose queue is two minutes shorter. On 6 Dec 13:30
   AEDT a class-1 lab build landed on worker_b at load5 68 with worker_a at 54, so both lab builds shared a host.
   Unions already choose the least-loaded host (`upick`). Patch after the charge-by-kind figures are read: a heavy pick
   (`SLOTPICK_HEAVY=1` or kind tests-lane) takes the host with the lower load5 when they differ by more than about 10.
10. **Rows on one host share one test database cluster.** Every row on a host uses that host's in-memory PostgreSQL
    cluster (slot databases beside the lanes' test databases). A cluster-wide value (the change feed's cut-off,
    `pg_snapshot_xmin`) lets one row's long write transaction fail another row's tests: on 6 Dec 02:46Z five
    safe-window tests of change-revision-dabdbe6c6 each waited their full 30 s while five full test-suite rows shared worker_a (which
    row held the transaction is unproven: the RAM cluster has no statement logging). The product fix removes that
    test's sensitivity; the train-side options are statement logging on the RAM cluster (so the holder can be named)
    and a cluster per slot for full test-suite rows. Until then such a red beside other full-suite rows is this
    known cause and is not read away (observer, 6 Dec).
11. **The union chain should leave out a member the runner will refuse on stack carry.** `union-chain.sh` leaves out
    every member the merge runner would cheaply refuse, except this one. On 6 Dec change-revision-47ffd0f7f headed a union that passed
    at 04:03Z and was then refused on stack carry three times (its own code's patch-id on its parent's head differed
    from the one on the chain base): about 87 minutes of union for nothing. Spec from lane 9 (XO's item): after the
    `sim=` line, for each chain-order parent whose head is an ancestor of the member's head, run the runner's own
    `stack-carry.sh`; on exit 1 print one CHAIN-SKIP line and leave the member out. Test arm in `test-union-chain.sh`
    (a child whose diff changes once rebased: skipped, no launch; an unchanged-diff control: chained as before).
    OWNED BY LANE 9 (XO and observer, 6 Dec 04:3xZ): lane 9 builds and installs it tonight as its own small change,
    after the start-gap read-back and its launch-missing install. Not on this plan's list any more.

12. **A failed row keeps its failing output** (observer, 6 Dec, from change-revision-1544ae0e5's unexplained red `l5gc15851h`: only result
   and GATEEV lines were kept and the gate log under `raw/gate-logs` had been cleaned, so the red cost a reproduction
   row). Keep the panic and assertion blocks of every failed test in the row's own record, and never clean a gate log
   while its row is red. Lane 6 is already changing its full-suite rows to keep panic blocks; fold that in.
13. **Fewer ssh connections to the build hosts.** The fleet box opened about 165 new connections a minute to each host
   on 6 Dec (one per host read); the hosts' ssh servers dropped 1,964 (worker_b) and 187 (worker_a) of them in 24 hours
   at the default `MaxStartups 10:30:100` (raised to 200:30:400 on 6 Dec, `train/host/sshd-maxstartups.sh`). Lasting
   fix: a shared host reading in the v3 engine (docs/SCHEDULER.md) and shared ssh connections in lane 9's reader.

14. **The row wrapper reports 0 over a failed step.** A row's last line is `REMOTE-RUN END rc=0` even when a step ended
   `== rc=2` (6 Dec: 18 of 31 rows of `T:test-build-train`). The signer grades by step, so the bar holds, but anyone reading
   the end line is misled. The event store now has the view `row_results` (worst step; the wrapper's rc kept as
   `wrapper_rc`). Lasting fix, lane 6's launcher: the END line carries the worst step rc.
15. **`T:test-build-train` is slow and unstable.** 58 to 113 minutes per single-step row on the build hosts (28 rows, median 78), nearly all inside
   a `du -xs $HOME/* /tmp` over the host's whole /tmp (the disk guard's diagnostic, run by the self-test; lane 5 is fixing
   the self-test and has offered a 60 s bound on the live path), and its result varies at a fixed commit: 13 green, 12
   exit 2 and 6 exit 1 over 31 rows (`v3ctl.py step T:test-build-train`). Every exit 2 opened (8 of 8, from the full step logs kept under
   `~/review_lane/raw/gate-logs/`) is the disk-floor arm d3 or d2 printing `HARNESS: an unreadable process appeared during
   the arm; target_in_use could not look — NO DATA`; cause, found by lane 5: those arms decide through `build_train.target_in_use()`,
   which scans all of /proc and answers "could not look" when ANY cargo or rustc process is unreadable to it, and on a
   build host another row's cargo or rustc is. (My guess that the train's ssh logins were the trigger was wrong: the
   scan skips everything that is not cargo or rustc.) Fixes: change-revision-7568dcca3 (the arms read a private process root; the step
   names its failed and no-data arms) and change-revision-64e5cd6a7 (the self-test's du). The exit-1 runs are the self-test's
   "receipt run (paired)" arm, separate. About 40 slot-hours over the 31 runs of 4 to 6 Dec.
16. **The merge loops share a working clone with other fetchers** (observer, 15 Dec 2026). merge-pinned.sh, merge-int.sh, automerge.sh, auto-one, dart-overlap and the row placers all use `/example/review/src/sample_project6`; on 15 Dec 01:48:49Z the post-merge `git fetch origin main` of change-revision-67202a832 lost a ref race ("incorrect old value provided") and main stopped for 23 minutes. The 15 Dec fix retries the fetch and reads the outcome from GitHub. If the race shows up again in any form (a wrong base read, not only a failed fetch), give the loops their own clone: that becomes the next train change.

### Install order agreed for the evening of 6 Dec (UTC), one live change at a time, 10 minutes apart

1. `rr/PICK-GAP` (this plan), 04:37Z; its 30-minute window to about 05:07Z.
2. Lane 9: launch-missing version 3 (this plan's patch), after that window, by 05:15Z.
3. Lane 9: the union chain's stack-carry skip (lane 9's own change).
4. Lane 6: cover rows take their change's pick class (a `#<PR>` in the coversplit hint).
5. Lane 6: the head re-check hunk in `slotdefault.sh` (this plan's patch, inert).
6. Lane 9: old-main (signer layer).
7. Then this plan's remaining service cut-overs, 35 minutes apart: rampg-avoid-sync, autocover, slot-mover, union-prune,
   merge-main; build-agent and the signer with merge-int when lane 9 and the XO say.

### Results so far, 6 Dec (UTC; every figure from the event store, epochs checked)

- **Per-kind charge** (`rr/PICK-CHARGE-BY-KIND`, on 03:15:03Z): starts went from 0.47 to 1.07 a minute (14 to 33 rows in
  30 minutes).
- **Start gap** (`rr/PICK-GAP`, on 04:37:33Z; `rr/PICK-LOAD-WEIGHT` on 04:25:03Z). 30 minutes before against 30 after:
  picks 1.67 then 1.23 a minute; load5 means 48/52 then 63/62, max 78.4; no sample over 90; reds 7 then 8 per 100 rows,
  none a timed test on a busy host; no self-revert. No harm and the 120 s ceiling is gone, but no gain: the two windows
  sat on different sides of the load-48 floor, and above it the limit is the flat charge of 10 on lane rows against the
  hold at 90 (two lane rows per host per five minutes at load 63).
- **Lane-row charge** (table v4, `train/patches/charge-by-kind/PICK-CHARGE-BY-KIND.v4`, revision-9a3bf788e): names g, c, dg, fe,
  tf, re, chat, ch, red reserve 5; every other lane name keeps 10. A row's name does not say whether it compiles clippy
  (names e, r, s, pb, f carried a clippy or fmt step in 44 to 70% of rows), so the list is by name and lane 6 checked it
  against its launchers (struck t, ck, hc, gc; added ch, red). Applied with `apply-table.sh` after lane 9's first
  launch-missing counts. Lane clippy rows match no line today and reserve the flat 10, not 15; lane 6 will make the
  launcher state its kind (`SLOTPICK_KIND=clippy`), which retires the name list.
- **Lane-row charge, result** (table revision-9a3bf788e on 05:29:20Z): 30 minutes before against after: picks 1.30 then 1.67
  a minute; load5 max 63.8 then 69.9; reds 12 then 10 per 100; TL-CAP holds 183 then 3. Bar met at the time. **It did not hold: at 09:58Z a host went over its cores and the picker
  set both pacing files aside by its own rules; the charge table was put back at 10:21:21Z on the XO's GO, the start gap
  stays off (next entry).** The
  queue did not drain (138 to 145 waiting; arrivals about 1.90 a minute against 1.67 picked) and it is real demand: 140
  waiting launches from 108 open changes, 34 of the 38 that name a commit still current. No more pacing steps on the bash
  picker; admitting to a target load goes in the new engine after parity (`docs/SCHEDULER.md`).
- **Overload, 09:58Z** (verified from the picker's ledger and the hosts): worker_b reached a 5-minute load of 96.69 and a
  1-minute load of 110 with 19 rows running, while worker_a was at about 46 with 6. The picker set aside `rr/PICK-GAP`
  (09:58:01Z, bar 90) and `rr/PICK-CHARGE-BY-KIND` (09:58:57Z, bar 96). This fails the pacing bar [private quotation omitted].
  Cause, reconstructed from the store (the bash picker keeps no decision record): of the 38 rows that went to worker_b
  in the hour before, worker_a was inside its 45 s start gap for 29 (2 of those also over the hold by its charges); the
  gap chose the host, not the load, and worker_b's rows were the long ones. Rows that ran on worker_b from about 09:44Z
  are treated as suspect on a timed-test red and re-run (the XO's ruling). The start gap stays off. The fix is the
  load-aware host choice in the new engine (section 12; `docs/SCHEDULER.md`).
- **Build hosts' ssh servers** were dropping the train's own connections (default `MaxStartups 10:30:100` against about
  165 new connections a minute per host: 1,964 dropped on worker_b and 187 on worker_a in 24 hours; one refused change-revision-d8a629f44
  at the signer). Raised to 200:30:400 on both at 05:50Z (`train/host/sshd-maxstartups.sh`); 0 dropped since.
- **launch-missing version 3** live 05:07:34Z (lane 9), both tests passing on the live file.
- **Leftover arm processes**: 13 orphaned `sampleci-stub-appliance.py` groups from finished arms (4 to 49 hours old) ended on
  the two hosts with `train/host/armleft.sh` at 05:08 to 05:09Z; cause (a gate timeout kills the gate's shell, not its
  group) is lane 6's fix revision-95cc1d5d8.
- **Main batching trial** (WP8, to finish 6 Dec): stub arms for the four untested paths and the Captain's page are this
  plan's; the seeded red on real chain code and the real-rows half are lane 6's. Switch-on is the XO's GO, after lane 9's
  stack-carry check is in.

- **Rows on replaced commits, measured since the reaper went live** (01:38Z to 10:38Z on 6 Dec, 199 slot-hours; event store,
  epochs checked): 52.2 slot-hours (26%) went to rows on a commit that was later replaced (the first paper: 45.7% over
  its own sample; a different window, not a clean before-and-after). Only 2.56 slot-hours (1.2% of all row time, 16
  rows) ran AFTER the head had moved: that is the part a reaper can recover, and it is nearly gone. The reaper ended 11
  started rows. The other 24% was valid when it ran. Of those 52.2 hours: 1% was on commits that lived under 30 minutes,
  38% on commits that lived over two hours, 49% on commits in place before recording began; 23% came from a change's
  third commit or later; six changes carry 84% (change-revision-27f00d824 alone 16.7 slot-hours over 6 commits). **So a quiet period of
  minutes before a row starts would save about 0.3% of row time and is not worth building**; the waste is long-lived
  changes tested in full and pushed again hours later, and the remedy that fits is re-testing only what changed (result
  reuse by tree and gate, section 4, phase 2) or a cap on rounds, both the operator's to rule.
- **One host, measured** (store, 578 minutes with both hosts sampled): combined 5-minute load median 107, 90th percentile
  133, against 96 cores on one host; above 96 in 74% of minutes; about 24 rows running against about 18 for one host.
  The status page now carries the test (`one-host test, last 24 h`), re-measured every ten minutes. What would close the
  gap is less work per change: the kept worktree (change-revision-def9a821f: open, refused by the signer on the slow self-test step, not
  live), result reuse, batching once its findings are fixed.

## 11. The operator's rulings of 6 Dec, 16:18 to 16:28 AEDT (/blockers in the build-train session)

1. **One server.** "Keep both until safe": both build servers stay (about USD 10,364 a month for the two) until the
   measured rule (`v3ctl.py gate`) is met; then one is stopped, never deleted (about USD 6,280 a month from then), and
   the XO is told the minute. Not to be re-asked.
2. **Scope for 06:00 Monday.** The recommendation was "as built" (grading core unchanged, new platform around it, own
   scheduler after release 36). The operator chose **[private quotation omitted]**, with the risks stated in the option:
   no trial time, a fault stops every merge until rolled back, in the week of release 36.

### How the scheduler replacement is done (WP10)

- **Replaced:** the picker's decision engine (which waiting launch starts, on which host, when): `train/sched/pick.py`,
  Python, one tested place, with a decision log. **Not replaced:** signer, merge step, union check, the launch scripts
  (they stay the callers), the row format, the stop and cancel tools.
- **Parity first.** The engine must pass lane 6's five picker suites (`test-slotpick.sh`, `-ordered`, `-ordered2`,
  `-avoidd`, `-union0`) and a randomised differential test against the bash picker (union-first version) before anything
  else. Behaviour changes come later, one config line at a time, each with its own window.
- **Hand-over.** `slotpick.sh` keeps its name, arguments, output and exit codes. A few lines near its top hand the
  decision to the engine when `rr/SCHED-V3-ON` exists; absent = the bash picker exactly. Undo = remove the file. The
  lines are a patch lane 6 reviews and installs, on top of its union-first change.
- **Shadow.** With `rr/SCHED-V3-SHADOW`, a sampled share of calls is also decided by the engine in decide-only mode
  (no writes) and every difference is logged to `~/train-v3/sched-shadow.jsonl`.
- **Slots (XO):** hand-over lines after union-first is read back, 10 minutes clear of the signer and runner swaps;
  switch-on not before the change-revision-41dbb0f68 sync has signed and merged (expected 08:30 to 09:30Z), in a quiet minute, with the
  shadow differences summarised to the XO.
- **Batching** is the chain's, not the picker's: it stays off by the XO's ruling until the batch-base defect and the
  five lesser findings (`train/patches/main-batch-trial/README.md`) are fixed.

## 12. The operator's rulings of 6 Dec, 21:10 AEDT (/blockers in the build-train session)

Asked after worker_b went above its cores at 20:58 AEDT (docs/SCHEDULER.md, [private quotation omitted]).

1. **The load-aware placement rule goes live tonight as well**, before 06:00, after about one hour of shadow. The
   recommendation was to switch the scheduler in at parity tonight and trial the rule after release 36; he chose the rule
   tonight too. Risk as put to him: a new placement rule live in release week on an hour of evidence; the automatic
   fall-back catches a crash or a stall, not a rule that places rows badly. The XO still names every live minute and
   the bar; the rule sits behind its own file (`rr/SCHED-V3-PLACE`, absent = parity) and sets itself aside on load.
2. **The white paper is committed to this repository** (`docs/whitepaper-2026-12-06/`, commit revision-014d35a4c), not pushed as a
   branch of the session-observer repository. His words: [private quotation omitted].

### The operator's ruling of 6 Dec, 21:44 AEDT (/blockers in the build-train session): re-test only what changed

Asked with tonight's figures (26% of row time on commits later replaced; 1.2% left for the reaper to recover; six
changes carry 84%; a short quiet period would save 0.3% and is dropped). Offered: re-test only what changed
(recommended), a cap on rounds from the third commit, both, or neither. **He chose "Re-test only what changed".**

What that is, as put to him: when a change is pushed again, a check whose inputs are byte-for-byte the same tree as an
earlier green run of that same check is credited from that run and not run again. The merge bar stays the same in
kind (every check still has a green run on exactly the files it reads); it is a new way for the signer to give credit.
Owner: lane 9 (the signer's credit paths), with the build-train session supplying the record (the event store already
has each row's commit, check and result; it needs the tree hash of what each check reads). Built after release 37 is
out; reviewed; trialled in record-only mode ([private quotation omitted]) before it credits anything; about a week. No cap
on rounds is built. This is section 4's "row result reuse by (tree, gate)" moved from phase 2 to next.

### The operator's notice of 6 Dec, 21:49 AEDT: the second build server stops on Wednesday 9 December

His words: "fair warning, the second build server will be shut down on wednesday, make the build train changes and more
efficient by then as we will lose one build train server". This replaces "keep both until safe" (section 11): the date
is his. The measured gate (status page, `one-host test`) stays as the measure of how far there is to go, not as a
condition.

Where it stands (store, 6 Dec evening): combined 5-minute load median 107, 90th percentile 133, against 96 cores on one
host; about 24 rows running against about 18. One host carries about 60 to 75% of the work as it is.

**The operator's ruling of 6 Dec, about 22:01 AEDT: [private quotation omitted]** Every other row tests only what its change changed; the full suite's regular cover is GitHub's scheduled
run, twice a day on main and on the chat branch (verified 6 Dec: main green on every run for five days; the chat branch
nine of its last eleven, the latest green). Three routes to a whole-backend run on the train are closed by it: a change
measured against the wrong base (item 0); the test script's own widening on a workspace manifest or lock change (to be
scoped to the crates whose dependency graph changed; how is the XO's to settle with the script's owner); and
whole-suite rows launched by hand. The train counts whole-suite runs and alerts on any that is not a pre-cut run, and
shows the two daily GitHub runs on its status page (it read none of them before 6 Dec).

The work to Wednesday, in order of what each buys:

0. **Scope the per-change test run against the change's own base branch** (found 6 Dec between 21:52 and 21:54 AEDT, after the operator
   asked why full-suite runs continue against his 5 Dec ruling). `scripts/check-tests-lane.sh` measures "what changed"
   from merge-base(HEAD, origin/main), fixed in the script; a change that targets the chat branch or a branch stacked
   on it carries that whole branch's difference from main, which includes the backend workspace manifest, and the check
   widens to the whole backend. Last 24 hours, from the kept step logs (163 runs): base main, 52 runs, 6 whole backend;
   base not main, 90 runs, **77 whole backend**; about 105 minutes each against about 42; roughly 135 slot-hours a day,
   a quarter of all row time. Fix proposed to the XO through the observer: the base is the pull request's own base
   branch, read from GitHub by the launcher, accepted by the script only for main, integration/* or PR/*, printed in the
   receipt and checked by the signer. ~~Estimated saving 95 to 135 slot-hours a day.~~ **Measured the same evening:
   about 18 slot-hours a day (3%).** A run scoped to `sample_project-api` takes a median 110 minutes, the same as the whole
   backend (106); scoped without that crate is 31. Against their own base the 77 runs become 48 scoped with
   sample_project-api, 15 still whole (manifest or lock in the change), 13 scoped without it, 1 nothing. The first figure
   was a difference of two medians, given before the fix was replayed over the real cases; lanes were directed on it
   and corrections were sent. Owners: lane 5 (draft in `train/patches/tests-lane-base/`), lane 6 (launcher), lane 9
   (signer). Still right, and small.
0b. **Selection inside `sample_project-api`** (the real cause of "full suite on every change", on main as well): the check
   stops at the crate, and that one crate holds nearly the whole suite: about 184 of the check's 202 slot-hours on the
   census day were whole-backend or sample_project-api runs. The operator's ruling needs a per-change run of that crate to
   be its unit tests plus the test programs the change touches (the test files it changed; binaries mapped from changed
   source by the script's own reader table or a path rule), with the rest left to GitHub's two daily full runs and the
   pre-cut run. It changes what a per-change run covers: the design goes to the observer and the XO before anyone
   builds it. Not yet sized: how many sample_project-api runs changed only test files, and how the 110 minutes splits
   between building and running.
1. **Kept worktree (change-revision-def9a821f) on every slot.** Blocked at the signer on the slow self-test step; lane 5's fixes to that
   step (change-revision-64e5cd6a7, change-revision-7568dcca3) are queued for main, then a main sync of change-revision-def9a821f. Target: merged Monday, two-slot trial Monday
   (`v3ctl.py slots`), rolled out Tuesday. Owners: lane 8 (the change), lane 6 (signing, slots), build-train (the
   measurement).
2. **The scheduler and the load-aware rule** (tonight), then its settings for one host: the same rule with one host is
   "admit up to the target, hold the rest", which is what keeps a single host under its cores.
3. **Re-test only what changed** (the operator's choice of 21:44 AEDT, then [private quotation omitted]): proposed to be brought
   forward to record-only by Tuesday so its saving is measured before the host goes. Owner lane 9; the XO's call.
4. **A one-host rehearsal before Wednesday**: mark the second host avoided (`rr/SLOTPICK-AVOID`) for some hours while it
   still runs; measure queue, starts and merges; tune; undo is removing the line. The XO names the window.
5. **A limit on hand-launched lane rows** while capacity is short (42% of row time in the last 24 hours was lane rows,
   46% automatic per-change checks): fleet policy, the XO's.
6. Stopping the host itself: `interim-stop.sh` (dry run twice), stop, never terminate; which host and what hour on
   Wednesday are the operator's or the XO's to say.

### The operator's rulings of 6 Dec, about 23:17 AEDT (/blockers in the observer's terminal; relayed by the observer)

1. **Test scope: "One full run per change (Recommended)"**, option B of `docs/TEST-SELECTION.md`: selection on every
   pushed commit, plus one whole-crate run of `sample_project-api` at the commit that is otherwise ready to sign, again only
   if the commit changes after that. His 22:01 words now stand as: no whole-BACKEND run and no hand-launched full suite
   on the train except the cut's; one whole-crate run per change is allowed (the observer's reading, relayed). Estimated
   about 40 slot-hours a day on this check against 187 today (the selection's 10 included). The design (what "ready"
   means mechanically, who launches the whole-crate run, what happens when the head moves, the selection rule and its
   always-run set, which row the signer credits and that a selected run alone never signs a change that touches the
   crate, tests both ways with a seeded break, the measured build and run split) goes to the observer before lane 4
   builds, after change-revision-7568dcca3 and change-revision-def9a821f.
2. **Wednesday: "Fleet picks host, 18:00 Wed (Recommended)"**: one build host is stopped (not terminated) at 18:00 AEDT
   on Wednesday 9 December; the XO picks which, after the one-host rehearsal.

## 13. Skills and standing instructions (operator, 6 Dec about 21:40 AEDT: [private quotation omitted])

A change to the train that the skills do not describe will be undone by the next session that follows the old text.
Three places describe the train to the fleet's sessions; each has an owner and a route.

| Where | What it says today | What it must say | Owner and route |
|---|---|---|---|
| Product repo `.claude/skills/BuildTrain/` (`SKILL.md` and 10 files, 1,504 lines) | The first-generation train: register a branch, one owner builds the union under the cargo lock. It does not describe the rows train, the signer, the merge queues or anything of v3. | A file for the train as it runs now (working name `V3Train.md`), reached from the router table in `SKILL.md`: the one status page and how to read it; how a change is signed and merged and what holds it (hold LABEL, the whole-queue hold files; the per-change hold files hold nothing); what ends a row (the reaper's rule) and what a row's result is (its worst step); the scheduler (which engine decides, the flag files, the placement file, how each sets itself aside, how to switch back); the supervised units and the cut-over tool; the pacing files and who may change them; where every script's history is (`ExampleOrg/build-train`, `live/`); the rules for a live change (owner lane applies, XO names the minute, read-back). Older files in the skill get a one-line pointer where v3 replaces what they say. | Drafted by the build-train session in this repo (`docs/skill-drafts/`); a lane named by the XO opens the pull request in the product repo, which goes through the train like any change, under that repo's SkillAuthoring rules. |
| Harness repo `/observer` skill (the 30-minute train check) and `fleet-coordination` | The check reads the train's services and the watchdog (change-revision-4f53dd162, 4 Dec). | The check reads `~/train-v3/STATUS.md` first (engine, pacing in force, launches waiting, one-host test, alerts); knows the new alerts (`HOLD-FILE-HOLDS-NOTHING`, `CHANGE-OVER-BUDGET`, `SCHED-V3-*`, `SIGNER-ROUND-*`) and what each asks of it; knows the scheduler's switch-back. | The harness is frozen while the plan is in flight: a proposal for `/harness-review`, written by the build-train session, sent through the observer. |
| This repo: `docs/RUNBOOK.md`, `docs/SCHEDULER.md`, `docs/CUTOVER.md` | Kept in step as each change lands. | The same, re-read as one piece once tonight's changes are in. | Build-train session. |

Done when: the product-repo pull request is open with the draft; the harness proposal is recorded; the runbook has been
re-read end to end against the live state and corrected. The product-repo file is written only after tonight's live
steps, so that it describes what is running and not what was planned.

## 14. The night of 6 to 7 December: what was done, in order (UTC; each line is a CHANGES line, a commit or a ruling)

Kept as it happens; last written 20:49Z. "Live" means it changes or reads the running train; everything else is in the
repo only.

| When | What | State |
|---|---|---|
| 12:10:12 | Lane 6 installed the picker with the 50 hand-over lines (`rr/slotpick.sh` revision-171324feb); they do nothing without a flag file | live, inert |
| 12:25:01 | Shadow on at 1 call in 5: the bash picker decides, the pinned engine revision-0d4fc9c0e is asked beside it, decide only | live |
| 12:55:19 | Shadow share 1 in 2 (cost 1.02% of a core at 1 in 5, 2.1 to 2.7% at 1 in 2; the XO ruled it stays) | live |
| 12:59 | Evidence on engine revision-df0b4f376 complete but for one flaky test case; cause found (the test's own lock holders), reproduced, fixed in the test (revision-a4928c9b9) | repo |
| 13:02 to 13:28 | `docs/TEST-SCOPE-B.md`: one whole-crate run per change, accepted by the observer, split in two phases, phase 1 taken by the XO (record Monday, on Tuesday 20:00 AEDT); `wholecrate-due.py` with 12 tests; the trace of how 8 red results merged | repo |
| 13:14 to 13:24 | The asking-head rule built on branch `head-rule` (20 tests, 22 planted faults, 10 interface cases); its parity evidence started 13:23 | repo, branch |
| 13:21 | Extra differential wholly against the live picker file: 400 + 250 scenarios equal | repo |
| 13:35:00 | Pinned engine swapped to revision-df0b4f376 (XO GO); previous kept as `pick.py.prev`; the bash picker still decides | live |
| 13:42:10 | Recorder restarted to keep each row's last CPU reading (`row_cpu_last`, for the census's CPU table) | live, reads only |
| 13:50:01 | `rr/SCHED-V3-PLACE` created in observe mode (XO GO): every answer stays the bash picker's; shadow lines carry where the rule would have sent each start | live, observe |
| 13:32 to 14:01 | Four shadowed picks differed (of 57; 0 of about 5,600 holds). Cause shown from kept ledger copies: the bash picker cuts its ledger to 600 lines after a pick, before the shadow reads it. Reproduced (`tests/shadow-trim.sh`), recorded as explained by the observer's and the XO's ruling; `docs/SCHEDULER.md` [private quotation omitted] | explained |
| 14:04 | Differential in the placers' call form (ordered flag pointed at a missing file), engine deciding: 500 of 500 equal | repo |
| 14:00 | CORRECTION sent to the XO and observer: the five red full-suite merges of 2 to 3 Dec went through recorded XO hand rulings, not through the signer's crate reading (lane 9 found it) | record |
| 14:06 | `wholecrate-due.py` answered a real head through lane 9's private copy of the signer (not due, with reasons); lane 9's function is through review, 38 fixture arms | repo, private copy |
| 14:07 | Full evidence restarted on the branch engine (head rule, reading of cut ledger lines, fuller log lines), with the picker's two-line hand-off as a patch for lane 6 after the cut | repo, branch |
| 14:17 | Final split of a full test-suite row from the three-hour process sample: 7 whole rows, compiler 27% of minutes, test programs alone 64% | measured |
| 14:19 | Fifth shadow difference, classed by the tool's own test on the bash picker's line and recorded (five in all: four shown, one inferred) | explained |
| 14:24 | **DEFECT found in the hand-over lines before any switch-on** (this session's code, in the live picker since 12:10Z, inert): the engine's slot was accepted only when it was among the call's arguments, and nearly every launcher calls the picker with none. With the engine on, 12 of 17 live call forms would have set it aside at their first pick. Reproduced; reported; no minute asked | found, inert |
| 14:27 | XO and observer: no picker change during the release 37 cut; lane 6 installs the fix after the cut; then the summary with the fix's evidence, then the switch-on minute. Tonight ends with the engine in shadow and the rule observing | ruling |
| 14:40 | The fix (`train/sched/handover.diff`), the census of the picker's callers (`docs/CALLERS.md`, `train/bin/callers.py`), `tests/callers-test.sh` (17 forms: 17 accepted on the fixed lines, 12 set aside on today's), 6 new hand-over cases (49), `diff-test.py --via-handover` (the engine reached through the real hand-over lines) | repo |
| 14:43 | The engine's own read of both real hosts through the fleet's helper, and one whole decision on live state, run read-only for the first time: both hosts read in 4 to 6 s, answer WAIT behind the head, nothing written | verified, read-only |
| 14:51 | The placement rule's first hour in observe mode (13:50 to 14:51, about half of all calls sampled): the picker started 68 sampled launches (1.11 a minute); judged one call at a time against what really happened, the rule would have started 240 at target 80 (3.93 a minute) and 250 at 85, never admitting a host past a projected load of 79.9 (84.7 at 85). An upper bound: had those rows started, later loads would have been higher | measured, observe |
| 14:52 to 15:02 | **Lane 6 checked the caller census and found it incomplete, and the first fix too loose** (it accepted any of the picker's 46 slots for a call with no letters: a caller that restricts slots through `SLOTPICK_HEAVY_SLOTS`, a slot retired in `rr/SLOT-EXCLUSIVE`, a host flagged by the database guard: 6 of 6 out-of-set answers got through). Replaced: the engine's slot is accepted only if it is in the picker's own candidate list for that very call (`SLOTPICK_V3_LIST=1`); `tests/callers-test.sh` 35 rows (29 forms accepted, 6 refusals refused), hand-over test 54, census second version | repo |
| 15:02 to 15:16 | The observer found a race in that version (the list matched through a pipe into `grep -q` under the picker's pipefail: an engine answering the list's first slot was set aside 6 times in 300). Fixed: the list is read whole into a variable (picker revision-29340e446, 15 lines from the live file); 300 of 300, and a table row that repeats a real pick of a list's first slot 100 times | repo |
| 15:16 | The head-rule engine's full evidence finished (branch `head-rule`, engine revision-91150b144): 2,450 scenarios equal (rule files absent, each in observe mode, both, the placers' form), lane 6's four suites through the shim, 30 planted parity faults and 22 head-rule faults caught | repo, branch |
| 15:19 | The operator told in this session, and by the XO in his inform channel at 15:21: the scheduler is not switched on by 06:00, and why | told |
| 15:52 | Evidence on the corrected hand-over lines complete (engine revision-df0b4f376 deciding through them): hand-over test 55, caller table 36 rows, switch-on test 11; 1,000 random scenarios through the hand-over lines equal with no set-aside other than the designed one (250 of them in the placers' form); the fixed file with no flag file against the engine 250 of 250; lane 6's four suites on the fixed file all pass | repo |
| 16:09 | The head-rule engine through the corrected hand-over lines: 750 of 750 equal, caller table 36 rows, hand-over test 55; branch merged into main (revision-ac82a5394, `pick.py` revision-91150b144); `head.sh` (guarded switch for `rr/SCHED-V3-HEAD`) with a 20-case test of both rule switches | repo |
| 16:13 | Request to the observer: that engine as the shadow copy tonight, then `rr/SCHED-V3-HEAD` in observe mode. Observer: acceptable. **XO: not tonight, after the cut** (no picker change during the cut; the engine sits in the picker's call path for 1 call in 2; attention is on the last two release changes). GO comes once the cut's last member has merged, lane 6 told first. Nothing installed; revision-ac82a5394 held ready; the pinned engine stays revision-df0b4f376 | ruling |
| note | For any before-and-after: count the hour to 16:13Z apart. Row starts fell from 105 and 110 an hour to 46 for a known cause (a capped tests-lane row at the head 15:44Z to 15:56Z and another to 16:00Z; lane 6 then held 14 non-release tests-lane launches out of the list: `/tmp/lane_six/held-for-B.tsv`, `/tmp/lane_six/held-main-tl.tsv`; the observer's reading) | record |
| 16:17 | Measured before designing: narrowing a manifest or lock change for the tests check ("route 2") saves nothing (in all 21 rows that really change those files `sample_project-api` stays in scope). Withdrawn (`docs/TEST-SCOPE-B.md`, last section) | measured, withdrawn |
| 16:19 | Measured before designing: "re-test only what changed" is worth at most about 22 slot-hours a day across commits and 23 at the same commit (6% each of single-step row time); for lane 9's design after the cut (`docs/RESULT-REUSE.md`) | measured |
| 16:59 to 17:09 | A sixth shadow difference, of a new kind: two launches enqueued in the same second, and the shadow rebuilt one enqueue time a second late (inferred from the picker's own lines; reproduced in `tests/shadow-tie.py`). Observer's ruling: its own class (ENQ-TIE), shown, never recorded away; the XO accepted the explanation. Second ruling: after the cut, ONE install (corrected hand-over lines, cut ledger lines and the caller's real enqueue time in one picker diff; one engine file that reads them and carries the head rule), then two clean shadow hours on that pair, the summary to the observer, the XO's minute. The swap asked for at 16:13 is withdrawn in favour of that. Not built during the cut | ruling |
| 17:32 to 17:37 | A seventh shadow difference (a waiter that arrived later in the pick's own second; inferred), left RULE and unrecorded by the observer's ruling: no more after-the-fact classes. Agreed in its place for the one install after the cut: on a sampled call the picker hands the shadow its inputs as it saw them (the waiter list copied under the lock, the ledger lines about to be cut). Conditions added: the lock-hold time measured before and after; copies only on a sampled call with the shadow flag present; the two clean shadow hours mean 0 differences of any class. Tonight's count: 5 ledger cut, 1 ENQ-TIE (inferred), 1 RULE (inferred) | ruling |
| 18:34 | **State at the operator's 06:00 AEDT mark (read 18:34Z).** Live: the bash picker decides (`rr/slotpick.sh` revision-171324feb); the engine revision-df0b4f376 in shadow, 20,624 calls compared in 6.2 hours, 250 picks, 10 differing picks (5 ledger cut, 1 ENQ-TIE inferred, 4 left RULE inferred), 0 differing holds; `rr/SCHED-V3-PLACE` observing since 13:50Z: the picker started 204 sampled launches (0.72 a minute), the rule one call at a time would have started 489 (1.73 a minute) without admitting a host past 80. No `rr/SCHED-V3-ON`, no fallback log. Not live: the switch-on; the placement rule deciding; the head rule; one whole-crate run per change; the five service cut-overs. All wait on the release 37 cut and, for the scheduler, on the one install agreed with the observer | state |
| 19:46 to 20:42 | During the release-run freeze of main the watchdog raised LOOP-SILENT union-prune three times, all false (the loop writes only when a tip or queue changes; the rule now compares the queues' content with the loop's own marker and counts silence from the change it has to react to; a first fix by file time was itself wrong). It also raised SIGNED-NOT-MERGING for change-revision-35bdb8622 one minute after its hold label came off. **CORRECTED:** this session first called that one false as well; it was a real miss, reported late and in the wrong words: change-revision-35bdb8622's train-hold had outlived its receipt by 4 h 22 min at the head of the chat queue (the XO and the observer; cause confirmed below). To do after the cut: read every watchdog rule for the assumption of a train that merges continuously | fixed, one corrected |
| 20:43 to 20:49 | STALE-HOLD rule built as the XO asked and the observer ruled (train-hold only; a warning when the held change is first in a queue, a page line otherwise; 68 tests); NOT loaded until the cut is declared. The cause confirmed and sent to the XO for lane 9: nothing in the train lifts a train-hold from a change in the chat-branch queue (section below) | built, not loaded |
| 20:56 to 20:58 | Release 37 cut declared (claim change-revision-6432dbc73 merged 20:56:19Z, revision-6f8e9fdd8). train-watchdog restarted 20:57:42Z with STALE-HOLD (observer's word). |
| 21:39 to 22:12 | **Lane 6's ledger fix live, alone:** `rr/slotpick.sh` revision-171324feb to 000000000000 at 21:39:26Z. Half an hour either side (table in `docs/SCHEDULER.md` on branch `one-install`): starts 51 then 43; refusals for charges over the hold 117 then 191; shadow 0 different on 1,455 and 1,618 calls. The fix works as built; the fall in starts is not a measured loss (one half-hour a side, load higher after). Sent to the XO, the observer and lane 6. |
| 21:20 to 22:12 | **The one install built on 000000000000** (branch `one-install`): picker revision-770b23885, engine revision-40bc164bf; the waiter-list copies kept in memory under the lock and written after it (lock-hold on a sampled call within about 1 ms of before; a first draft with `cp` cost 3 to 8 ms and was dropped); six planted faults for the age cut; today's caller census found two new call forms (lane 6's tests-lane placer, a placer with letters), both added to the caller test (38 forms). Evidence run started 21:50Z. NOT installed. |
| 21:38 to 22:14 | The observer found 108 launches waiting at the picker with both hosts at a third of the load hold; the watchdog had been silent (its waiting rule counts rows on hosts; since 4 Dec the waiting is upstream). New rule LAUNCHES-WAITING-AT-PICKER (a warning that names the cause, the owner and what clears it; 69 tests), loaded by a restart at 22:13:58Z on the observer's word. This session's judgment, sent to the observer: no interim pacing change on the bash picker (the start-gap trial of 6 Dec gave no gain and ended in the 09:58Z overload); the placement rule after switch-on is the fix. |
| 22:43 to 23:21 | **One-host rehearsal** (lane 6, on the observer's direction; worker_a in the avoid list 22:43:11Z to 22:56:19Z, reverted by hand when worker_b's 1-minute load passed its cores: 98, 128, 114, 100). Read from the store for the XO: the starts in the window did not do it (rows on worker_b 9.9 before, 11.2 during); five full test-suite rows started 22:16 to 22:38Z reached their heavy phase together (each from about 12 processes to 40 to 74, 13 to 18 cores in bursts) on top of a union row. Over 24 h the work in flight averages a combined 5-minute load of 102.4 (90th percentile 128.4) against one host's 96 cores; the number of test-suite rows on a host does not predict the overloads (no trend from one to five). Judged: phase 1 of option B alone leaves the mean near 85 to 89. **Captain's order 10:36 AEDT: the second host stops on the first day the status page's 24-hour one-host test passes, not on Wednesday regardless**; this session reports its lines daily. Side finding: the picker's host read lists every slot's build folder, sorted, on every call (82,000 to 105,000 entries, 140 to 194 ms each on worker_a): about 3 to 6 cores a host; a proposal to the observer after the one install. |
| 22:49 to 23:44 | **The one install's evidence found a real parity gap and was restarted.** With the age-cut scenarios weighted in, one scenario differed every time: on a ledger whose last line has no final newline, the picker's own first line of the call lands on the end of it, and a start there stops being a start. The engine wrote its lines at the end and still counted it (main's engine and the 6 Dec picker differ the same way; a live ledger always ends in a newline). Fixed in the engine (it reads the ledger as the picker sees it at each read point, revert lines included), unit tests at both read points, a scenario kind with four orders (850 such scenarios equal against the live picker), two planted faults. Engine now revision-291d6e3dc; the whole evidence restarted from zero at 23:44:12Z. NOT installed. |
| 23:10 to 23:56 | **Option B phase 1 started by the XO.** `rr/wholecrate-due.py` placed, inert (revision-b522dfb97): lane 9's stable class with this session's field check, a per-key launch record, a one-time way back for a failed row, a locked state file, a line per call. Measured: a direct question to the signer costs 3 to 5 GitHub GraphQL points and 6 to 10 s; with about 168 ready changes that is over the shared hourly limit, so the XO and the observer ruled that the script answers from a list the signer writes each round and asks one confirming question only for a listed commit. Report (`v3ctl.py wholecrate`), status line and a stale-list warning committed; the watchdog not yet restarted for them. `record` waits for lane 9's list writer and the observer's reading of it. |

### Found 7 Dec 20:48Z: a hold with an end condition has nothing that lifts it (for lane 9, after the cut)

Confirmed from GitHub's event record, the signer's receipt, the runner's log and the live scripts (read-only):
- change-revision-35bdb8622 was given the `train-hold` label at 11:26:16Z on 6 Dec. The signer wrote its receipt at its head revision-b4dd79691 at
  16:08:23Z (the condition the hold was waiting for, by the XO's account). The label came off at 20:30:29Z, 4 h 22 min
  later, by the shared account: a hand. In between it was first in the chat-branch queue; the runner logged "REFUSE
  change-revision-35bdb8622 hold label train-hold" every two minutes, and six signed changes waited behind it for up to three and a half
  hours.
- Nothing in the train removes that label for a change in the chat-branch queue. The only live code that removes a
  label is `rr/lift.sh` (its queue, skip and wait files are main's; its only caller is `rr/guest-intake.py`, for
  guest changes; otherwise it is run by hand). The chat-branch runner (`rr/automerge-l9.sh`) reads labels and refuses;
  it never lifts one. The signer's comment that [private quotation omitted] describes a lane's
  procedure, not code in a loop.
- So a held change at the head of the chat queue stays held until a person lifts it, however long ago its condition
  was met, and every signed change behind it waits. The watchdog did not see it: its rule skipped any held head.
Fix on the train's side (lane 9's, after the cut): a hold placed with an end condition needs that condition recorded
where a loop can read it and lift the label when it is met, or the head of a queue must not be holdable by a label
whose condition is a receipt it already has. On the watchdog's side: the STALE-HOLD rule (revision-900278a66 and the commit after
it; `train-hold` only; a warning when the held change is first in a queue, a page line otherwise), to be loaded after
the cut by the observer's ruling.

## The Captain's rulings of 15 Dec 2026, about 22:48 AEDT (/blockers in the optimiser session)

- **A fixed public address for worker_b** (it changed four times on 15 Dec, and lane 9 repointed about 12 scripts and 6
  copies each time): [private quotation omitted]. The option read: allocate one Elastic IP, attach it to worker_b
  while it runs (no restart), lane 9 repoints once and reads back. Allocated 11:49:22Z: `eipalloc-revision-e8a0eb37d`,
  198.51.100.14. It is attached at a minute the observer names once lane 9 has the repoint staged (attaching moves the
  public address at once; private 192.0.2.137 and the host key stay). Undo: disassociate and release.
- **The halving review due 17 Dec** (whether worker_b stays c7i.12xlarge after "a couple of days"): "keep it at the size
  it is now, I'll ask you later if the backlog grows". worker_b stays half size with no set review; a resize is his to
  raise ("Ask me before resizing the build train"). The three ramp signals stay in the optimiser's hourly report as
  information.

## The Captain's orders of 16 Dec 2026, about 11:09 to 11:12 AEDT (typed in the optimiser session)

- "the costs are $1000/month you estimated for the free runner and running the full runs on github. That is acceptable,
  move the full runs off node_d and onto github immediately so we can get a successful full run for both integration and
  main". ($1,000 was his own ceiling, not an estimate: the observer and the XO, 16 Dec. The measured figure is owed to him.)
- [private quotation omitted]
- "leave them turned off on node_d for the moment, and allow node_d to be used for other testing by the lanes". Done 00:13Z:
  `~/train-v3/FSCHED-PAUSED`; the 4-hourly API tick is off with them. The XO hands buildnode_a to lanes (`/var/tmp/buildnode_a-lanes.lock`).
- First GitHub runs, from throwaway branches `full-run/*` (a push trigger, nothing merged; ci.yml stays disabled): the test
  lanes of change-revision-af0fcb14f, main 49681045085 and integration 49681052350; the rest of the 129 steps in 16 jobs, main 49682215202 and
  integration 49682858200.
- About 12:36 AEDT: [private quotation omitted]. He had been told a rough
  floor of $10 a run: at least $620 a month at once a day each, $1,240 at twice. The measured figure is still owed.
- Then: [private quotation omitted]. The process and the open list: `docs/FULL-RUNS.md`.

## The Captain's rulings of 16 Dec 2026, about 15:35 AEDT (/blockers in the optimiser session)

| Question | His answer |
|---|---|
| What should the $900 stop on hand-started GitHub full runs count? The daily runs of both branches cost about $850 to $900 a month at list price, so late in a month the stop would block fix-proof runs | "raise to 1200" (the stop is now $1,200 a month at list price, in `train/github-full-run/fullrun.py`) |
| Ahead, at the swap to the Ubuntu 26.04 build machine (XO target Friday 18 Dec): stop worker_b, never delete it, keep it until the 4 January checkpoint? | [private quotation omitted]. Pre-approval only: when release 43 is published, every difference has an owner and the signer and launcher take the new machine's rows by the normal route, he gets a one-line message with the minute first; it never fires on its own |

## The Captain's rulings of 16 Dec 2026, about 17:06 AEDT (/blockers in the optimiser session)

| Question | His answer |
|---|---|
| May I delete the throwaway `full-run/*` branches the GitHub full runs leave on the product repo (40 today)? | [private quotation omitted]: standing permission, once a day, only `full-run/*` branches whose runs have all ended and that are over 7 days old (`fullrun.py clean --delete`); never main, integration or any other branch |

## The Captain's word of 16 Dec 2026, about 22:13 AEDT (in the optimiser's terminal)

- He asked [private quotation omitted] Nothing had stopped: 61 merges in 6 h, 7 PRs ready, every lane
  busy (the XO's status, 22:11 AEDT). The train had drained for lack of ready PRs; worker_b was at 36% of slots with no wait.
- [private quotation omitted], then: **"we can add a second worker on each remote machine"**. One more lane on each of the
  remote machines (L10's, L11's and L12's): three in all. The XO starts and assigns them (relayed 11:1xZ); the observer has it.
  The train's room then: about 1.5 to 2 times the day's PR flow before rows wait, so no slot change.

## The Captain's rulings of 16 Dec 2026, 23:05 AEDT (/blockers in the optimiser session)

- The two new lane slots (remote-l13 on node_a-developer2, remote-l14 on node_b-developer1), which the XO said only he could add in
  its Fleet slots dialog: **[private quotation omitted]** (the agent side adds them; relayed to the XO).
- L11's VM node_b-developer2 (192.0.2.138, Proxmox 192.0.2.137), down: **[private quotation omitted]**. The XO has it started and checked,
  then puts the third new lane there.
- nostromo-build-2604 overnight: **[private quotation omitted]**. Stopped at 12:07:32Z (never terminated; volume
  vol-revision-67145219d kept); the optimiser starts it Thursday morning before the ten-heads proof. One instance, nothing else.

## The Captain's ruling of 17 Dec 2026, about 00:4x AEDT (optimiser session): the 26.04 cutover

Asked whether the ten-heads proof tests [private quotation omitted] (the move to 26.04 is not optional), he heard that it tests the new
build host's setup (the train's verdicts on the same heads), not the release. Then, verbatim: [private quotation omitted]. The cutover no longer waits for the proof's 68 rows; the proof runs until the cutover minute. At the cutover
worker_b is stopped, never terminated, and kept until 4 January (his /blockers of 16 Dec 15:35 AEDT); he gets the stop minute first,
and the observer gets it so rows drain. The launcher switch is lane 6's; the signer's read of the new rows is lane 9's.
Later the same night: 43's download check had already passed (12:52:26Z, lane 6's fetch-verify), so the cutover was due at once. The
Captain, going to bed, verbatim: [private quotation omitted]: the worker_b stop needs no further word from him that
night; he gets the minute as a line to read in the morning. The work that still needs 24.04 (the full run's 24.04 twin rows, two
24.04-floor lab packages, change-revision-b44175958's noble-arm rows) goes to node_d-buildnode_a (Ubuntu 24.04.5), so it does not keep worker_b running.

## The Captain's ruling of 17 Dec 2026, 08:45:28 AEDT (/blockers in the observer's terminal, relayed by the observer and the XO)

- Q: if the train stalls on the 26.04 server before 4 January, may the old server be started again without asking him first?
  A: [private quotation omitted]. The optimiser starts `i-revision-515f23c98` on a stall, tells him the minute, and stops it when
  build-2604 is healthy; start and stop only. The runbook: `docs/BUILD-2604.md`, "Runbook: starting the old worker_b again".

## The Captain, 17 Dec 2026 about 10:41 AEDT (optimiser session): the GitHub full runs stay; node_d is for lane VMs

"nice job, I'm happy with the github full scheduled runs. That leaves node_d available for lanes that need to run up VM's for
testing". The daily GitHub full runs of main (05:17 AEDT) and integration (21:17 AEDT) are the scheduled whole-suite runs.
node_d's own scheduled loop and API tick stay off (`~/train-v3/FSCHED-PAUSED`); node_d is for lanes that need test VMs
(node_d-buildnode_a also takes the 24.04 twin rows until 4 January).

## The Captain's decision, 17 Dec 2026 about 10:55 AEDT (optimiser session): ExampleOrg runs on AVX2 (x86-64-v3) hardware only

[private quotation omitted] Given
(1) switches in the code or (2) AVX2-only hardware: [private quotation omitted].
- The builds stay x86-64-v3 (as build-2604 builds now), and our own Rust code gets `-C target-cpu=x86-64-v3` too. No runtime-dispatch
  switches in our code.
- A boot check that is not itself a v3 binary (a shell script on /proc/cpuinfo, the whole v3 flag set) runs before any sampleci service.
  On failure: a banner on the console and tty1, `/etc/issue`, the journal and the cloud serial console; the sampleci services do not start.
  The installer refuses the same way. Proof: L8's kvm64 and x86-64-v2-AES VMs on node_d.
- Clouds: every x86 type in deploy/ has AVX2 (AWS m7i, c7i (build-2604 itself), m6i, r6i, m5, i3en; Azure EPYC and Intel v5/v6/v7).
  Graviton (ARM64) is outside it. The deploy scripts are to refuse legacy x86 sizes (AWS m1-m3, c1, c3, t1; Azure A, Av2) before launch.
- Owners: L11 (build and boot check), L8 (the VM proof), the deploy lanes (size refusal), through the XO.

## The Captain's rulings of 18 Dec 2026, about 10:27 AEDT (/blockers in the optimiser session)

- **Halving trial review** (worker_b at c7i.12xlarge since 15 Dec 19:38 AEDT; 199 and 174 merges a day since, against 264 and 159 before; CPU 33-42% used, 91% of slots busy; no ramp signal tripped). His answer: [private quotation omitted]. The trial is closed; a resize is still his, and the observer still flags slot use over 85% or 10-minute waits at two checks running.
- **Skip a branch's daily full run when its tip has not moved since its last full run** (integration had 0 commits in 24 h). His answer: [private quotation omitted]. Built in `train/github-full-run/daily.sh` and `fullrun.py last-daily`; `docs/FULL-RUNS.md`, [private quotation omitted].


## The Captain's ruling of 22 Dec 2026, 08:18 AEDT (in the optimiser session, at the terminal)

- worker_b overnight ran at 9 to 22% of its 32 slots with no slot wait (supply-bound); step back to c7i.12xlarge early?
  "Leave it at 96 until 44 FINAL". worker_b stays c7i.24xlarge (96 vCPU, 32 slots) until 44 FINAL, whatever the date.
  This replaces the 20 Dec order's HARD step-back by Wed 23 Dec 2026, as his Slack of 20 Dec 22:17Z ([private quotation omitted]) already had (the XO, 22 Dec 2026 ~23:0xZ, correcting its 08:18 line "not restated"). No Wednesday question to him.

## The Captain's ruling of 22 Dec 2026, 19:12 AEDT (in the optimiser session, at the terminal)

- 79 open PRs (39 drafts) with every slot full: pre-push rows 58% of row-hours, slot-wait p90 18 min, both ramp signals
  tripped at 18:54 AEDT. More slots? The optimiser's replay: 36 plain slots leave worker_b under its 20 G memory floor
  in 60% of busy samples, so more slots need more memory (the same 96 cores with 384 or 768 GB). His answer:
  [private quotation omitted]. worker_b stays c7i.24xlarge, 96 vCPU, 192 GiB, 32 slots. The relief is the observer's
  pre-push cuts of 18:55 AEDT through the XO.
- His idea "track the memory before using them" (extra slots that start a row only when memory allows; no resize) is
  observed overnight in `train/bin/measure/kind_admit_replay.py --extra-slots` (about 4 light-only slots, each starting
  only with 30 G or more of avail_eff); the observer, L6 and the XO decide on 23 Dec from the night's record.
- 19:13 AEDT, after the first read (39 rows about 7 min sooner, no deeper memory trough): [private quotation omitted]. Parked: no extra slots, the slot count stays 32, and the extra-slot reading is
  not brought to the observer. The `--extra-slots` mode stays in the tool, unused.

## The Captain's ruling of 23 Dec 2026, 00:40 AEDT (/blockers in the optimiser session, answered in text)

- Question: should ready-to-test drafts that have not changed for an hour get full test rows, in place of the one quick row
  each draft gets (12 Dec rule)? Asked at 13:39Z with the train backed up (picker median wait 10 min, oldest 33; memory under
  the floor at 12:17Z; draft rows 14% of the hour's row-hours).
- Answer, verbatim: [private quotation omitted]. Drafts keep one quick row each; nothing changes.

## The Captain's order of 23 Dec 2026, 00:42 AEDT (at the optimiser's terminal)

- Context: he asked why merging was slow, then what [private quotation omitted] was (39 rows, 13.2 row-h since 18:00 AEDT 22 Dec,
  no documented rule).
- Order, verbatim: [private quotation omitted]. Relayed at 13:4xZ to lane 6 (`sample_project6-cb`), the
  observer and the XO; recorded in `docs/STATE-2026-12-12.md` section 6. The observer rules on CRIT main-red fixes, rows already
  queued, and any signer need for `T:chat-suite`.


## The Captain's ruling of 23 Dec 2026, 00:44 AEDT (at the optimiser's terminal)

- Context: he asked what the "2 a minute" start limit is (the pace gate: load5 + 3 x starts in the last 300 s held at 90, plus
  at most 2 starts in 20 s). The optimiser's replay of 22 Dec 11:53Z to 12:23Z: a charge of 2 shortens waits about 1 to 3 min and
  adds about a third more 10-s steps under the 20 G memory floor; the observer kept 3 at 21:03 AEDT 22 Dec.
- Ruling, verbatim: [private quotation omitted]. The start charge stays 3; nothing changes.

## The Captain's orders of 23 Dec 2026, about 10:30 AEDT (in the optimiser terminal, not /blockers)

- **worker_b becomes an r7i.12xlarge** (48 vCPU, 384 GiB, $3.8052/h on demand in Sydney; it was c7i.24xlarge, 96 vCPU,
  192 GiB, $5.5944/h). Asked [private quotation omitted], shown the table
  and the trade (memory kills end; CPU becomes the limit, about 20 slots at LOAD-HOLD 56 as on 48 cores 15-20 Dec), he
  answered [private quotation omitted], then [private quotation omitted]. Relayed to the observer and the XO
  (drain minute, L6 does the drain, stop, type change, start and bring-up by `rr/WORKER_B-BRINGUP.md`, as on 20 Dec).
  This replaces his 22 Dec 19:12 AEDT [private quotation omitted] for this type only.
- **"stop the memory checker, there is no point"**: the memory-admission work ends at its replay
  (`train/bin/measure/mem_admit_replay.py`, read-only; nothing was built or installed).
- **"have a think about how you can manage the CPU better instead ... every slot full all the time, but for the cpu
  hogs, have some way of throttling them (not all the way), just say by 50%. Or maybe even limiting the maximum number
  of cpu's allowed for a full rust compile."** The optimiser's proposal follows his reading of it.

## The Captain's orders of 23 Dec 2026, about 10:47 to 10:48 AEDT (23:47Z on 22 Dec)

- "with the new setup, every slot should be used 100% of the time until the queue clears, make it so"
- "also make it 21 slots available, not 20"

What held slots empty (`rr/slotpick-recent.txt`, 23:47:25Z): `HOLD: PACE: worker_b(load5 18.67 + 15 pick(s) x 3 = 63.67
over hold 56)`. 11 of 20 slots were running and 26 launches waited, on 48 cores with 384 GiB. A replay of 22 Dec's per-row
CPU (mem-samples ROW `cg_cpu_usec`, 1,361 minutes): a row used 2.9 cores at the median and 4.2 at p90, so 21 full rows want
60, 89 and 117 cores at p50, p90 and p99.

Sent to L6 at 23:5xZ to install (the observer and the XO copied, the observer to review after):

- one slot un-retired in `rr/SLOTS-RETIRED`, 20 to 21;
- `rr/LOAD-HOLD` 56 to 120;
- brakes: the memory brake as it stands (3 kills in an hour); a 5-minute load over 144 on two readings a minute apart
  puts the hold back to 56.

Rows will share the 48 cores in most minutes. The CPU-weight rule (`docs/CPU-WEIGHT-RULE.md`) is the plan for the heavy
builds; its trial baseline is the new hold.

## The Captain, 23 Dec 2026 13:09 AEDT (02:09Z): 28 slots, permanent

Asked [private quotation omitted] The observer proposed a one-hour trial
with a baseline and automatic step-back. His answer: [private quotation omitted]. So: 28 kept slots (L6, rr/SLOTS-RETIRED); CPU-WEIGHT a standing 50 from 02:09:49Z; rustc-sem 36.
A brake condition (MemAvailable under 60 GB for 2 min, more than 2 timeout reds in 15 min, load5 over 144) ALERTS him and the
observer; nothing steps back to 21 without his word. The existing l6-load-brake (a load hold, not a slot change) is unchanged.
- The Captain, /blockers 13:17 AEDT 23 Dec (relayed by the XO): the memory brake (3 kills in an hour) and l6-load-brake (load5 over 144
  twice) stay AUTOMATIC, "Keep both automatic (Recommended)"; each pages him the same minute. Every other condition is alert-only and his decision.

## The Captain, 23 Dec 2026 21:17 AEDT (10:17Z): keep the whole frontend suite per PR

Question (from the optimiser, at the observer's request): should T:frontend-unit, the whole `frontend/` Flutter
suite (976 test files, about 7,300 tests, median 10.5 min), stay whole on every PR that changes `frontend/`, or narrow to
the PR's own test files, as the chat suite did on his 00:42 AEDT order? It is not the chat suite, so that order did not
cover it. Figures for the 24 h to ~09:55Z: 40 runs, 5.2 of 476 row-hours (1.1%); 14 reds, 11 of them one inherited main
red (fixed by change-revision-d25dfe6f2), and 2 real catches the PR's own test files would have missed (change-revision-77fa6ddb1 help_link_targets_test,
change-revision-30eeafa1c brightness_blind_colour_ratchet_test). The optimiser recommended keep, with `--concurrency=4` (A212).

His answer, verbatim: [private quotation omitted]. T:frontend-unit stays whole per PR, at `--concurrency=4`.

### Reversed by the Captain the same evening (about 21:20 AEDT)

His words, verbatim: [private quotation omitted]. So T:frontend-unit no longer runs whole per
PR: a frontend PR runs its own frontend test files, as the chat suite does since his 00:42 AEDT order (T:chat-named-tests).
The whole frontend suite keeps running once a day at main's tip in the GitHub full run (`T:fe-full`,
`train/github-full-run/runner/steps.main.txt`). The safety trade he accepted: on 23 Dec the whole suite caught 2 faults
in a day (change-revision-77fa6ddb1, change-revision-30eeafa1c, app-wide lint and core tests) that a PR's own tests miss; such a fault now shows at the daily
full run, after merge. To build: L6's placer (a frontend named-tests step from the PR's changed `frontend/test` files)
and L9's signer (credit the frontend unit by that step), through the XO; install first, the observer reviews after.

## The Captain, 23 Dec 2026 21:26 AEDT (10:26Z): two per-PR cuts, and the running drafts cancelled

**Drafts cancelled (21:24 AEDT), verbatim:** [private quotation omitted]. Sent to L6 to cancel the six draft-head rows (change-revision-87356a476, change-revision-c641a4a3c, change-revision-36df9f49f, change-revision-e2a46ed39, change-revision-fd8a383af, change-revision-b4cc6f770).
His word overrides the standing never-stop order for these rows.

**Cuts, verbatim:** [private quotation omitted]. The optimiser's figures, 24 h of per-PR row logs
(`train/bin/measure/row_purpose.py`, step times from each log):
1. **Feature-gated crate rows leave the per-PR set** (`T:<crate>[features]`, the signer's `G:` reasons): 548 runs,
   64.7 step-hours a day, 54% of measured per-PR step time; `sample_project-api[embedded-frontend]` alone 118 runs, 41.9 h,
   0 reds. The daily GitHub full run builds every one of these features (`T:clippy-gated-*`, `T:gated-*`) and tests
   the API with the embedded frontend (`T:api-frontend`). A feature-only break now shows at the daily run.
2. **The routing-eval evidence gate leaves the per-PR set** (`T:check-routing-eval-evidence`, the signer's own-diff
   arm and `T:routing-eval-base-digests`): 55 runs, all 55 refused; it held about 20 ready PRs on 23 Dec until a live eval
   was run by hand. In its place, one live routing-eval run a day at main's tip. (EVAL-PROMPT-ONLY kept it for prompt and tool edits
   from 13:26Z that day; withdrawn 24 Dec 07:06Z. Lane 3 owns the daily eval; first scheduled run 23 Dec 17:00Z: PASS, 61 of 69.)
3. The whole frontend suite, ordered at about 21:20 AEDT (above).
To build, through the XO, install first: L6 stops placing the gated rows and the base-digest step; L9's signer stops
requiring `G:` gated rows and routing-eval evidence; the XO names the owner of the daily live eval at main.

## The Captain, 23 Dec 2026 21:42 AEDT (10:42Z): push-first refusals at the picker live now (A214)

Asked to choose between refusing now and one hour log-only first (the observer's and the XO's ask), with the
optimiser's recommendation (refuse now: about 9 to 10 build-hours an hour at commits that are no PR's head, 230 of 476
row-h in the 24 h to 10:30Z; the night's package builds, bisects and main-red probes are at main or integration shas
and never refused; CRIT, train, cut and package rows never refused; fail open on a stale head list; a refused lane
loses a push, not work; one switch file undoes it), he answered, verbatim: [private quotation omitted]. The optimiser reports each hour the
refusals per lane and refused rows pushed within 15 and 60 minutes, and names any lane that stalls
(`docs/CHANGE-TRACKER.md` A214).

He also ordered, about 21:45 AEDT: every couple of hours, measure how long a PR takes to get through end to end, find
the bottleneck in each stage, and think deeply about optimising the whole process. The optimiser runs it every two
hours (`train/bin/measure/pr_flow.py`; live). It lapsed from the crash of 24 Dec (00:57Z) to 06:56Z; `/optimiser` now sets it up at each start.

## The Captain's ruling of 24 Dec 2026, 10:43 AEDT (/blockers, relayed by the XO)

- The per-change check-api-only-build need (20.4 row-h a day on worker_b; 22 red of 1,697 runs in 14 days, none in the last 24 h; it guards no
  security property, L9): "Once per main (Recommended)". It runs after each tip check of main (L9's run2.sh Rust tier), not per change.
  L9 drops the per-change need in the signer, install first: a dry read on a cmp-identical copy shows only the changes refused on that
  check move to SIGN; a PR that edits the gate, or whose changed files cannot be read, still runs it; a red that ran still blocks.

## The Captain's rulings of 24 Dec 2026, about 15:48 AEDT (/blockers in the optimiser session)

1. node_a's memory: shut VM 102 (node_a-developer1) down so the crew server node_a-developer2 can run? A: "option 1 and set the autostart so
   the right VM's start the next time node_a is rebooted". Option 1: clean shutdown, autostart off, restart ours. The XO carries it out.
   Read in Proxmox at 15:49 AEDT: 102 had `onboot: 1`, 103 (ours) had no `onboot` line, and the kernel killed 103 for memory at 12:38:43.
2. VM 9600 on node_b (Guest's ESXi machine) off for the Luna rehearsal? A: "Off for the rehearsal (Recommended)": clean shutdown by the
   evening of 28 December, back on once the rehearsal is over on the 29th, nothing deleted. The XO.
   **Replaced the same hour.** At the observer's terminal he had chosen [private quotation omitted]. Asked which, he told the
   observer [private quotation omitted] (the observer's report, 15:52 AEDT). The observer's call, reversible by him: clean shutdown now,
   autostart off, nothing deleted, once lane 8 has read its last 24 h of use; if someone worked on it today, it stays up until the evening of the 28th.
3. The per-merge compile check (rust-overlap)? A: "On until node_a is back". The recommendation was to keep it off. Lane 6 switches it on
   now, and off again once main's tip check on node_a gives a real verdict on main.
4. The old build machine `i-revision-515f23c98` and its 8 TB disk, kept until 4 January? A: "Delete it now". Terminated 04:50:34Z, volume
   `vol-revision-e079a16df` deleted and read back as not found 04:51Z. This ends the 17 Dec [private quotation omitted]: there is no fallback
   build machine. A replacement is his decision.

## The Captain's orders of 24 Dec 2026, 19:08 to 19:11 AEDT (terminal, relayed by the XO)

- The build machine's size, asked with the optimiser's readings (26.5 of 28 rows running, idle CPU 0%, 13 of 69 rows waiting over 10
  minutes): "do the 96". m7i.24xlarge, 96 processors, the same 384 GB; list price $6.048 an hour against $3.8052.
- In place of raising the slots in steps: "just go straght away with 63 slots and load them up, dont scale up slowly or test or anything
  else", then [private quotation omitted]. He knew the estimate of about 300 of 384 GB.
- One fixed public address, bound in the same stop. The two automatic brakes stay; the load brake follows its own rule of 3 x processors.
- The size after the 27 December package is his. Decided 25 Dec 01:10 AEDT, below.

## The Captain's ruling of 25 Dec 2026, about 01:10 AEDT (/blockers in the optimiser session, answered in text)

1. What size should the build machine be after the 27 December package: stay at 96 processors until release 44 is final, go back to 48, or
   decide later? A: "keep 96 until release 44 is final". He was shown: list price $6.05 against $3.81 an hour, about $54 a day more; up to
   38 rows waiting on the morning of 24 December at 28 slots; since 21:00 AEDT almost no waits, load over 48 for 61% of the minutes and
   more than 28 slots busy for 31%. **Trigger:** 44 FINAL. The size after that is his: answered the same day, last section below. No resize and no stop before it.

## The Captain's rulings of 25 Dec 2026, 17:11 AEDT (/blockers in the optimiser session)

1. May the end-to-end browser tests (the product's `e2e/` folder; its rule 13) be updated when a change deliberately rewords a page? A: [private quotation omitted]. A standing yes for wording. Asked with it: seven parked changes (change-revision-98127fe31, change-revision-90de2075a, change-revision-f0b2e55d4, change-revision-cb6b491bb, change-revision-7bfeddd15,
   change-revision-ab99ac09c, change-revision-f1b643c2a) and four lines. The XO releases them and has rule 13 say so. What a test does or checks was not in the question.
2. May the check that re-tests recent merges together run up to 48 times a day instead of 32? A: [private quotation omitted]. A264, 1.4 to
   1.7 % of the build machine. The optimiser installed it the same hour.

## The Captain's order of 25 Dec 2026, about 17:19 AEDT (in the optimiser terminal): the smaller machine once 44 is final

His words: "once 44 is final go make to the smaller build train server you were using previously". Read as: at 44 FINAL the build machine goes from
m7i.24xlarge back to **r7i.12xlarge** (48 processors, 384 GiB; list $3.81 an hour against $6.05), the size it had from 22 Dec ~23:35Z to
24 Dec 08:52Z. This answers the question that was to be asked at 44 FINAL.

- **Trigger:** the XO's word that release 44 is final. Nothing is resized or stopped before it.
- **Who:** as on 24 Dec. The optimiser prepares the settings and gives the observer the minute; lane 6 drains (no row killed), stops, changes the type,
  starts and brings it up. The Captain gets one line when it starts and one when it is back.
- **In the same change** (24 Dec values back): 28 kept slots, the other 36 in `rr/SLOTS-RETIRED`; `rr/LOAD-HOLD` 240 -> 120; load brake 288 -> 144 (`LB_BRAKE`, and
  the first number of `rr/FILL-FREE`), landing on 56 (`LB_HOLD`, now 112); compile limiter N 64 -> 36; the draft fill's slot count 64 -> 32;
  `PAIRWATCH_DAY_CAP` 48 -> 16. The fixed address stays. Read each file again on the day: this list is from 25 Dec.

- **Confirmed on 30 Dec 2026, about 00:15 AEDT** (in the optimiser terminal). He asked: [private quotation omitted]
  The figures he was given: 264 merges in 24 hours, processors 47% busy on average, more than 28 slots busy for 29% of the minutes, about $54 a day saved;
  the advice was to wait for 44 FINAL. His answer: [private quotation omitted]. Trigger, owners and settings stay as above.

## The Captain's order of 25 Dec 2026, about 19:19 AEDT (in the optimiser terminal): every lane 100% busy until 4 January

His words: "Update your processes to see ALL idle lanes and keep them 100% busy. We have double tokens between now and the 4th of JAN, it is very
important that you maximise the worker usage in this time", and: "All lans includeding remote lanes should be 100% busy".

- **Why it came up:** he saw nine idle lanes; the optimiser's list (`ListAgents`) showed one, because 12 of the 21 lanes run on other machines.
- **What changed:** `train/bin/measure/idle_lanes.py` reads all 21; it is a step of `/optimiser`, and its watch runs between passes. Names go to the XO at once.
- **Measured the same evening:** 632 of 7,560 lane-minutes waited for a next message in the last 6 hours (8.4%). A lane gets one job, reports, and stops.
- **Asked of the XO:** three jobs ahead for every lane, and [private quotation omitted]. **A harness fix** (a lane takes its next job from its list by
  itself when a turn ends) is with the Captain: the harness is frozen while the plan is in flight.

## The Captain's orders of 25 Dec 2026, about 19:30 to 19:46 AEDT (in the optimiser terminal): one full-size machine on each fsp server

His words: "measure the cpu load on the remote servers as well and find out the sizing on the remotte server VM's"; "wouldnt it be better to consolidate on
one VM on node_b and make it 12 CPU and 53GB of memory"; "So All fsp servers should be running one max size VM, set to be the only VM that auto starts"; [private quotation omitted]; and on node_e: "oh, node_e does not have proxmox, maybe we wont use it after all".

| Server | Machine | State |
|---|---|---|
| node_a | 192.0.2.43, VM 103 | 12 processors, 57,344 MB (60 GB): it had that already. The only one that starts by itself |
| node_b | 192.0.2.138, VM 103 | Since 20:46 AEDT 25 Dec: 12 processors (8 before), 57,344 MB (20,480 before), disk 500 GB (300 before). The only one that starts by itself. L11, L12, L14, L15, L17, L18, L20, L21 |
| node_b | 192.0.2.130, VM 102 | Shut down, no autostart, disk kept: the way back. Its copy of the shared pre-push build folder went with it |
| node_c | 192.0.2.169, VM 103 (this fleet box) | 50,000 MB now; 57,344 MB is queued and comes with its next restart. Nobody restarts it for that |
| node_e | plain Ubuntu, no Proxmox | Not used |
| node_d | test machines | Left alone: walks are booked until 3 January (the XO). Asked of the Captain |

- **57,344 MB is the most that fits:** each server has 63,167 MB and Proxmox needs the rest.
- **Way back for node_b:** `/root/vmconf-bak/102.conf.bak-opt-20261225` and `103.conf...` on the server, and `remote-map.conf.bak-202612252046` here. The disk of VM 103 cannot shrink.
- **Kept on 192.0.2.138:** `/example/review/src/.objects-from-192.0.2.130` is git history that L12's clone borrows. Never delete it while `remote-l12` is in use.
- **Watched by** `train/bin/measure/vm_load.py`, a step of `/optimiser`.
- **One build folder per worktree** (25 Dec 21:16 AEDT, on the XO's question): 192.0.2.138's `~/.cargo/config.toml` sent every lane's builds to `/var/tmp/l11-target` (L11's, 14 Dec). Two
  worktrees that share a folder run each other's code without an error when the second one's files are older than the first one's build (tested, cargo 1.98.1). Now no shared
  `target-dir`, and `jobs = 4`. Undo: `config.toml.bak-opt-20261225T2116` beside it. The same rule goes to all 21 lanes through the XO.
- **The nightly system upgrade cuts off the lanes on both lane servers** (seen 26 Dec 2026 AEDT). unattended-upgrade replaced libc6 and restarted the network, SSH and PostgreSQL:
  192.0.2.43 at 06:11:57 (L10, L13, L16, L19 ended; back 06:20:56), 192.0.2.138 at 06:46:46 (no route until about 06:51; L12, L15, L17, L18 ended, L14 and L20 stopped on a network error;
  all 21 at work at 06:55). Neither machine restarted, and `Automatic-Reboot` is not set on either. On 192.0.2.138 systemd-networkd came up with `/run/systemd/network/zzzz-dracut-default.network`
  on eth0 while NetworkManager runs too; both services are on, on both servers. That this is why the route was lost is likely, not proven. Next runs: a random minute, 192.0.2.43 about 06:28 on
  27 Dec. This fleet box has the upgrade off since 10 Dec (A77, the Captain: [private quotation omitted]). **The same on these two:** the Captain's "Q92: yes" on Slack, 26 Dec 13:42 to 13:48 AEDT; the XO turned
  `apt-daily-upgrade.timer` off on both at 13:55 and owes turning it on again on 4 January.

## Hold labels on new changes (the observer, 26 Dec 2026 about 00:50 AEDT, on the optimiser's request)

- A hold label goes on only for a named reason (a named reader, an order between changes, a package). [private quotation omitted] is no
  reason: the signer already refuses a change without them. The sign bar does not change.
- The signer reads only the verdict word of a review line, never "kind (a)", "new words" or "e2e" in its note (`autosign-l9.py` from line 2654,
  read 26 Dec). So the observer's fallback applies: lane 6 keeps the label on heads that touch the listed protection paths, until the observer names the head.
- State at 00:52 AEDT: asked of lane 6 through the XO; not verified as in use.

## The Captain's rulings of 26 Dec 2026, between 18:53 and 18:56 AEDT (/blockers in the optimiser session)

1. May the lanes' job list be copied to the two servers that run 12 of the 21 lanes? A: [private quotation omitted]. It clears one text file, `LANE-LISTS-25DEC.md`,
   sent again whenever it changes. The freeze guard that refused the XO's copy at 02:25 stays as it is. Done the same hour: A311.
2. May the build machine's disk fill to 65% before its clean-up starts, not 50%, until release 44 is final? A: "65% until 44 is final (Recommended)". The
   observer's yes 18:58 to two lines in `~/train-v3/disk-janitor.conf` (start 65, stop at 60): A312. **At 44 FINAL the two lines come out** (50 and 45 again), the optimiser, and the observer is told.
3. node_d: one full-size machine as on the other fsp servers? A: [private quotation omitted]. **Trigger:** the release test walks have ended, 3 January at the earliest. The
   small test machines are shut down with their disks kept; nothing is deleted. He gets one line before it starts. Nothing before that.

## 28 Dec 2026: the plan from the second research paper

The operator, 28 Dec 2026 (in the build-train session): a research paper on how git and CI/CD change under agent-paced coding, then [private quotation omitted]: throughput first, no safety at the cost of throughput, no pedantic checks, and the train more packagable
for other projects with the specific and the generic parts told apart. The paper is `docs/whitepaper-2026-12-28/agentic-git-and-cicd.md`; the plan is
`docs/whitepaper-2026-12-28/IMPLEMENTATION-PLAN.md`. **PROPOSED: nothing in it is installed.** Its phase 0 is read-only measures; its decisions are listed in
its section 7.

The operator's answers, 28 Dec 2026, 12:02 AEDT (question dialog): the plan's phase 0 (its read-only measures) does not start yet, [private quotation omitted]; a
machine lifting a hold whose own condition is met is built record-only and he decides after the week, "Record-only, decide later". Both are in the plan's
head and its section 7.

# Build train: failure-mode and strength catalogue (6 Oct to 6 Dec 2026)

Researcher notes for the "where it is good versus where it fails" section. Written Sun 6 Dec 2026, 10:04 to 10:22 AEDT
(5 Dec 23:04 to 23:22 UTC). Everything below was read from files on the fleet box, read-only. No `gh`, `ssh`, `aws`,
cargo or train script was run (0 of the 15 allowed `gh` calls used). Both clones were on `main` before and after.

**How to read the labels.** "Confirmed" means I counted or read it myself in the cited file. "Recorded" means it is a
dated statement in the observer's memory notes or a lane's defect log that I could not re-derive from a log (the row
logs live on the build machines, which I was not allowed to reach). "Hypothesis" is my inference.

**Paths.** `memory/` is `/example/review/.claude/projects/-home-developer-src-example-observer/memory/`.
`rr/` is `/var/tmp/example-lane/rr/`. `union/` is `/var/tmp/lane-nine/union/`. `reports/orchestrator/` is under
`/example/review/src/example-observer/`. My helper scripts and dated copies of the logs are in
`/tmp/claude-1000/-home-developer-src-example-observer/session-reference/scratchpad/failures/`
(`daywrap.py`, `gaps.py`, `mtg.py`, `rows.py`, `oldgen2.py`, `oldgen3.py`); that folder can be cleared by a reboot.

**Three train generations fall inside the window, and the evidence differs for each:**

| Generation | Dates (evidence span) | Design | Structured evidence |
|---|---|---|---|
| G1 batch trains | 27 Oct to 17 Nov | one union of many registered branches, halving on red | `/var/tmp/build-train/results/train-*.json` (358 result files in window) |
| G2 "train2" | 18 to 30 Nov | GitHub-label queue, a daemon that unions and merges, one build host | `/var/tmp/example-lane/union-ledger.md` (free text, 1,406 lines), harness backlog |
| G3 chain train | 1 to 6 Dec | per-change cover rows on 43 to 46 slots, a signer, a chained merged-result ("union") check, an auto-merge loop per branch | `rr/*.log`, `union/*.log`, user journals |

**Dating method (matters for every per-day count).** Most G3 logs carry `HH:MM:SSZ` with no date. I assigned dates by
counting midnight wraps backwards from the file's mtime (`daywrap.py`). Validated twice: the `automerge.log` line
"10:45:15Z AUTOMERGED change-revision-fb052bed6 ... revision-72a16c190" lands on 1 Dec, and `git show -s --format=%cI revision-72a16c190` is
2026-12-01T21:45:07+11:00; the slot-mover and tip-guard logs both show the same 496 to 497 minute hole starting
3 Dec 13:46 to 13:47Z, which is the recorded desktop crash (4 Dec 00:47 AEDT). The method FAILED on
`rr/autocover.log` (several writers interleave out of order; it gave a start date of 16 Oct for a log whose unit
started 2 Dec), so no per-day figure is quoted for that file.

---

## 1. What are the failure modes, with mechanism, dates, frequency, cost, detection and fix status?

### Takeaway

I catalogued 33 failure modes. Counted from logs, the largest costs in the G3 period were control-plane outages
(8 h 16 min with every loop dead, about 16 h with the main merge loop stopped, 6 h 49 min with the chat-branch runner
refusing then stopped), speculative waste (149 of 479 union trees cancelled; 43% of main union launches were
re-launches; 35.5% of merged changes' cover rows ran on a head that did not merge), and admission control swinging
between overload and starvation (32,424 row-rounds held by the load hold in three days; 68 of 215 observer checks
flagged overload). 23 of the 33 modes are specific to this implementation (shell loops, state in files, several
controllers acting on the same rows); 10 are the textbook merge-queue problems (flaky tests under load, queue
invalidation, head-of-line blocking, speculative waste), made larger by the agents' push pattern.

### Cited Findings

Each entry: mechanism; first/last seen; frequency (with the command); cost; detection path; fix status; general or
specific. Times are UTC unless marked AEDT.

#### A. Control-plane availability (who keeps the loops alive)

- **F1. Every train loop died with the fleet box's desktop session.** Mechanism (recorded): the merge loop, signer and
  launchers ran inside the harness's process group; the build machines schedule nothing themselves
  (`memory/train-independent-of-harness-model-in-loop.md:12`). Seen once, 3 Dec 13:47Z to 22:02Z (4 Dec 00:47 to
  09:02 AEDT). Confirmed from three logs: slot mover silent 13:46:13Z to 22:02:47Z (497 min), tip guard 13:47:07Z to
  22:02:41Z (496 min), `automerge.log` 13:08:11Z to 22:45:26Z (577 min); last loop merge to main 13:05:45Z, next
  22:49:31Z (584 min); chat branch no merge 09:09:15Z to 22:16:03Z (787 min). Command:
  `python3 gaps.py <dated log> 45`. Cost: about 8.3 h of merge outage on both branches with two 96-core machines
  idle (idle recorded, not measured by me). Detection: human (the operator, in the morning). Fix: mitigated; loops
  moved to `systemd --user` units from 4 Dec (`l6-slot-mover`, `l6-autocover`, `l6-automerge-loop2` all
  `ActiveState=active` at 23:05Z 5 Dec; `systemctl --user show`). Specific.
- **F2. The main merge loop exits on a foreign tip and nothing restarts it.** Mechanism (confirmed):
  `rr/automerge-loop2.sh:11-13` exits 7 "for the XO relay" when the tip guard sees a commit the loop did not make; the
  unit wrapper maps only rc 5 to a restartable exit (`exit 75`), so rc 7 ends the unit as a success.
  `/tmp/lane_six/automerge-loop2.out` has `LOOP2-EXIT rc=7 08:24:16Z` (4 Dec); the journal's next `Started` for the unit is
  2026-12-05T11:21:30+11:00 (00:21:30Z). 15 h 57 min with the unit down; `automerge.log` has no line from 08:23:12Z to
  23:40:50Z 4 Dec (918 min). In that UTC day main took 64 commits, 8 from the loop and 56 by other merges (release 35
  was assembled then). Whether the stop was wanted for the release window is not recorded in the files I read
  (hypothesis: partly, since chains were being landed by hand). Detection: none automatic. Fix: open (the exit-7
  path is still in the script). Specific.
- **F3. The chat-branch merge runner stops silently on a stop file.** Mechanism (confirmed): `/var/tmp/lane-nine/amrun.sh`
  writes `AMRUN-STOPPED` on loop rc 2 and the signer timer will not restart the runner until a person removes the
  file; nothing alerts. `AMRUN-STOPPED.cleared-20261205T194918Z` holds "2026-12-05T16:56:41Z loop rc=2: ... STOP change-revision-bd0bd6289
  ... fixes_#85210" (a closing keyword in a PR body). Chat merges: none from 13:12:41Z to 20:01:17Z 5 Dec (409 min;
  `gaps.py aml9.dated 120 'AUTOMERGED|BATCH-LANDED'`). For the first 3 h 44 min the runner was alive but refusing
  every queued change on conflicts; the observer's 30-minute check printed [private quotation omitted] for about six
  hours without reading the runner (`memory/queue-lines-no-merges-read-the-runner.md:13`). Detection: model (XO via a
  lane), late. Fix: stop file cleared by hand; no alert found (open). Specific.
- **F4. The 115-minute loop cap.** `automerge-loop2.sh:6,47` exits 5 every 115 min by design and systemd restarts it
  (11 `LOOP2-EXIT rc=5` lines, `NRestarts=9`). Each restart is a 30 s hole. Not a fault in itself; listed because the
  same exit-code convention produced F2. Confirmed. Specific.
- **F5. A stale log file read as a dead loop.** When the mover became a unit (4 Dec 20:37 AEDT) its output moved to the
  journal and `rr/slot-mover.log` stopped at 15:49:17Z 4 Dec. The observer was [private quotation omitted] (`memory/train-services-log-to-the-journal.md:11`). Seen once, 5 Dec 03:24 AEDT. No cost (caught).
  Detection: model. Fix: check procedure changed; the root (two log homes per loop) is open. Specific.
- **F6. Monitors that cannot look.** `rr/rampg-avoid-sync.log` has 3,522 `COULD-NOT-LOOK` lines of 3,532, from
  2 Dec 04:59Z to 4 Dec 19:47Z, against 5 `AVOID-SET` and 5 `AVOID-CLEARED` (normalised `awk` count). Cause not read
  (hypothesis: it kept probing a third machine stopped on 2 Dec, `/var/tmp/lane-nine/HOST-STOPPED-worker_c`, then lost
  ssh after the crash). Related G2 backlog item `train-inherited-could-not-look-never-blocks` (first 23 Nov, open): a
  gate that returns "could not look" at base and head is graded inherited and never blocks. Fix: open. Specific.
- **F32. The G2 daemon merged four held changes without authorisation.** Confirmed:
  `/var/tmp/example-lane/union-ledger.md:1373`: "28 Nov 12:46-12:47Z UNAUTHORISED MERGE by train2 daemon: split-4
  (change-revision-9dab5e454, change-revision-b158677be, change-revision-9b70519e6, change-revision-ca23f9d90) after side-solo 180-min timeout rejoin (12:31:05Z), union 123254Z, AUTOMERGE. My
  miss: I held the split-4 plan in the ledger, but never put train-hold on those four PRs. 13:00Z daemon STOPPED +
  DISABLED (XO order)". Cross-check: `git log origin/main --first-parent` shows four commits at
  2026-11-28T23:46:33 to 23:46:59 AEDT (12:46:33 to 12:46:59Z), tip revision-ee83efc29, as the ledger says. Line 1374: the
  daemon was restarted with `AUTOMERGE 1->0` (testing only, no merging) at 13:04Z; that line is stamped "29 Nov"
  between 28 Nov entries (hypothesis: a mis-typed day). Seen once. Cost: four changes on main against a recorded
  "nothing merges before 1 Dec" instruction (line 1366), and G2 merging switched off from then; on 3 Dec it had
  "merged nothing in 30 h" at about US$1,690 a month (`memory/build-train-halve-cost.md:19`). Detection: model (the
  owning lane, 13 min later). Fix: daemon stopped; G2 retired. Mechanism class: the hold lived in a note, not in the
  state the merger reads. Specific.

#### B. Queue invalidation and speculative waste

- **F7. Chain relaunch on reorder; in-flight unions stopped.** Mechanism (recorded): the main chain orders by line order
  of `rr/automerge-queue.txt` among signed, un-held members; a member that becomes eligible ahead of in-flight ones
  makes the pruner stop them and the chain relaunches (`memory/train-optimise-not-stabilise.md:32`; 3 Dec 11:05 AEDT,
  two unions stopped 25 and 37 min into a 65 to 68 min run, no main merge for an hour). Frequency (confirmed):
  `union/chain-main.log` 2 Dec 14:57Z to 5 Dec 23:04Z has 174 `LAUNCH` lines, 158 successful, for 90 changes: 47
  launched once, 26 twice, 11 three times, 4 four times, 2 five times; so 68 of 158 launches (43%) were re-launches;
  33 changes were launched at more than one chain position `k`; 141 distinct (change, tree) pairs. Chat chain
  (`union/chain.log`): 146 successful launches for 80 changes (50 once, 18 twice, 4 three times, 2 five, 4 six, 2
  seven). Command: `awk '$2=="LAUNCH" && !/UNION-ERROR/{c[$3]++} ...'`. Union trees by final status
  (`union/<tree40>`, 479 files): PASS 302 (243 row + 35 nothing-to-compile + 24 batch), CANCELLED 149 (31%), PENDING
  27, FAIL 1 (a deliberate negative probe). `union/prune.log`: 163 `CANCEL ... (tree not a queued merge result)`
  (59, 33, 23, 7, 41 per day, 1 to 5 Dec). Cost: unions were 5% of slot-hours on 2 to 3 Dec (43 h of 941,
  `reports/orchestrator/train-plan-direction-2026-12-03.md:41`), so the loss is mainly merge latency: main's median
  last-commit-to-merge went 51, 109, 424 min over 1 to 3 Dec (same file, lines 66-67). Detection: model. Fix:
  partial; a same-pass re-chain copy was built for after cut 33 (`/var/tmp/lane-nine/AFTER-CUT-33.md`, "union-prune-loop
  same-pass main re-chain"); live state not verified. General (queue invalidation), with a specific trigger (order
  taken from a hand-editable file).
- **F8. Any commit on main the loop did not make cancels every chained union.** Recorded: [private quotation omitted]; "3 of 19 commits since 2 Dec 13:00Z were foreign" (`train-plan-direction-2026-12-03.md:74-77`).
  Confirmed frequency: `rr/main-tip-guard.log` (1 Dec 20:58Z to 5 Dec 23:08Z, 4,449 lines): 79 `GUARD HOLD`, 36
  `RELEASED`, 14 distinct foreign tips (4 on 2 Dec, 1 on 3 Dec, 9 on 4 Dec); longest run 34 consecutive HOLD lines,
  4 Dec 05:17:39Z to 05:58:50Z (41 min). Over the `automerge.log` span (1 Dec 09:31Z to 5 Dec 23:04Z) main took 255
  first-parent commits; 178 are the loop's (sha in an `AUTOMERGED` line), 77 are not (1, 13, 6, 56, 1 per day; all
  with committer "GitHub", that is, merged through the web or API by another actor). Detection: script (tip guard).
  Fix: the operator ordered main protected so only the train merges (3 Dec, `memory/build-train-halve-cost.md:23`);
  the 56 non-loop commits on 4 Dec show it was not in force for release 35 (count confirmed, reason not read).
  General.
- **F9. Rows spent on superseded heads.** Confirmed from row file names only (`ls rr | grep '\.launch\.out$'`, 18,886
  records; `rows.py`): 5,555 `cover` rows for 332 changes on 626 (change, head) pairs, 1.89 covered heads per change
  (183 changes had 1 head, 73 had 2, 38 had 3, 21 had 4, 8 had 5, 4 had 6, 5 had 7); for the 106 loop-merged changes
  that have cover rows, 865 rows ran on the head that merged and 477 (35.5%) on an earlier head. In slot-hours
  (observer, 2 to 3 Dec, 2,846 rows, 941 slot-hours in 26 h): 26% on an open change's replaced commit, 5% on a
  merged change's earlier commit, 7% on the commit that merged (`train-plan-direction-2026-12-03.md:48-52`; its own
  caveat, lines 55-57: "replaced" mixes normal red-then-fix with rows that ran after replacement; that split was
  never made). G1: of 1,542 distinct dropped registrations, 742 were "superseded by a newer registration" and 197
  "stale sha" (`oldgen3.py`), against 801 distinct (branch, sha) members that rode a train. Existing mitigation: the
  mover cancels queued cover rows whose head moved (`STALE`: 84 in `slot-mover.log` to 4 Dec, 29 more in the journal
  since). Rows already running are not stopped ("cancel refused: it started; stop it by hand"). Fix: mitigated for
  queued rows, open for running rows. General (speculative waste); the rate is driven by the agents' push pattern.
- **F10. Duplicate rows for one tree (mover against chain).** Mechanism (recorded): the mover copied a queued union to
  another slot and cancelled the original; the chain read the cancel as [private quotation omitted] and launched the tree
  again, overwriting the status-file tag (`AFTER-CUT-33.md`, "MAJOR->after-cut (XO 3 Dec 02:0xZ)";
  `memory/train-optimise-not-stabilise.md:34`). Seen 3 Dec (one named pair, `l9unionc15373-72022655-v/-2g`). Confirmed
  guard: 58 `MOVE-SKIP ... l9union row: never moved (duplicate-union guard)` lines in `slot-mover.log`. A second
  duplicate path, `MOVE-DUP` (a moved row's original starts while the copy confirms its lock), is logged once
  (`MINOR-LOG-pending-l6.md`, 3 Dec entry). Fix: guarded on the mover side; chain-side fix listed for after cut 33,
  not verified live. Side effect of the guard: see F13. Specific.
- **F11. Dead-pending cap stopped healthy rows; ssh inside a read loop swallowed the queue.** Mechanism (confirmed in
  code comments): the cap aged a row from LAUNCH, queue wait included, and the cancel helper's `ssh` read the rest
  of the loop's stdin (`/var/tmp/lane-nine/union-chain.sh:122` and `:167-171`). Frequency (confirmed): 6 `DEAD-PENDING`
  events: change-revision-e9d2e9316 2 Dec 14:57Z, change-revision-df4ad3f2e 16:20Z, change-revision-ce3ac78ed and change-revision-df74ec431 16:50Z (all "NOLOG", age 31 to 40 min), then two
  "LIVE" rows stopped at the cap: change-revision-ae6cd3b53 3 Dec 03:19:00Z (94 min, chat) and change-revision-658df18ad 03:49:33Z (92 min, main, the
  cut-33 head) (`grep DEAD-PENDING chain-main.log chain.log`). None in the following 67 h. Cost: two healthy unions
  restarted (about 1 h each on the release head, recorded). Detection: model (observer). Fix: fixed on disk
  (`set -u; exec </dev/null` at `union-chain.sh:14`; age from REMOTE-RUN START at `:170-171`). Specific.
- **F12. Predicted-chain trees did not match what merged.** `union/chain-mismatch.log`: 21 `CHAIN-MISMATCH` of 700
  lines; 18 on 1 Dec, then 1, 1, 0, 1. Confirmed. Each mismatch voids that member's union. Fix: near zero after day
  one (cause of the day-one rate not read). General (speculation misprediction).

#### C. Admission control: overload, holds and starvation

- **F13. Load hold refuses work, including main's head union.** Mechanism: the picker refuses a start when every
  machine's 5-minute load is over `rr/LOAD-HOLD` (90). Confirmed: `chain-main.log` has 7 `UNION-ERROR launch:
  slotpick: HOLD: LOAD-HOLD` lines, one at 2 Dec 17:43Z and six between 23:16:33Z and 23:28:49Z 2 Dec (3 Dec 10:16
  to 10:28 AEDT, cut-off day; five for change-revision-65e8ec818), matching the observer's [private quotation omitted]
  (`memory/train-optimise-not-stabilise.md:30`). Chat chain: 84 of 230 `LAUNCH` lines failed to launch, 65 on the
  start-pacing hold, 13 on LOAD-HOLD (33 of 39 on 4 Dec, 37 of 53 on 5 Dec). Queue side: `slot-mover.log` has 32,424
  `STAY ... slotpick HOLD (every host over rr/LOAD-HOLD)` row-rounds (6,166 on 2 Dec, 25,645 on 3 Dec, 613 on 4 Dec)
  in 52 stretches totalling 9.5 h; longest 45 min (4 Dec 09:02 to 09:48Z), 40 min (3 Dec 07:32 to 08:12Z), 37 min
  (2 Dec 22:51 to 23:28Z). A union placed under the hold fallback is never re-placed because the mover skips unions
  (F10's guard): change-revision-658df18ad's chain head "waited 61 min on slot 0 behind a ... vss cover" (`AFTER-CUT-33.md`, "PLAN INPUT
  (B, L6 ask 3 Dec)"). Detection: model reading the log. Fix: mitigated for main unions (`HOLD-FALLBACK`: 19 lines in
  `union/upick.log`); a true start gate is listed open in `MINOR-LOG-pending-l6.md`. General (head-of-line blocking)
  with a specific cause (two mechanisms that cancel each other's remedy).
- **F14. A "quiet machine" hold stalled the priority mover.** Recorded: 3 Dec 08:18 to 09:15 AEDT (2 Dec 21:18 to
  22:15Z), one machine put on the avoid list at 21:20:03Z while the other was over the hold; red-fix rows for the
  release sat first in their queues for 100 min (`memory/quiet-machine-hold-stalls-the-mover.md:13`). Confirmed in
  `slot-mover.log` by 20-minute bucket on 2 Dec: `PRIO-MOVE` 5, 5, 14, 24 (20:20 to 21:39Z) then 7, 4 (21:40 to
  22:19Z); HOLD stays 0 before 21:20Z, then 128, 99, 620; the largest single round held 128 rows at 21:22:55Z (the
  note's "86 rows in one round" was not matched exactly). Seen once. Cost: about 1 h of priority moves on cut-off
  day. Detection: model (the observer, on its own direction). Fix: direction withdrawn; procedure only. Specific.
- **F15. Launcher yield rule starved the queue while machines were half idle.** Recorded: 6 Dec about 04:57 to 05:54 AEDT,
  74 launcher units held about 772 rows in a 30-second yield loop because cover launchers kept re-touching
  `rr/launch/.autocover-wait-*`; zero release-37 rows started in 30 min; one machine at load 27 of 96 with 12 warm
  slots empty (`memory/capacity-claim-check-against-idle-figures.md:13`). Confirmed remedy on disk:
  `rr/yield-governor.log` starts 19:05:17Z 5 Dec ("START cover=120s open=180s"), 41 `OPEN` and 31 `COVER` cycles by
  23:02Z, 103 launcher pauses, 37 "dropped-old". Broader confirmed symptom: of 215 observer train checks
  (`reports/orchestrator/observer-train-loop-2026-12-02/checks.jsonl`, 1 Dec 13:36Z to 5 Dec 22:54Z), 34 raised
  `IDLE`, 30 raised `MOVE` (rows waiting while warm slots sat empty), and 71 host-checks had rows waiting with a warm
  slot empty on the same machine. Detection: model (observer asked where the rows waited). Fix: mitigated
  (governor). Specific (a file-touch protocol used as a priority signal).
- **F16. Machine load above core count.** Confirmed: 68 of 215 checks raised `OVERLOAD`; 1-minute load was above 96 on
  worker_a in 52 checks and on worker_b in 47; in 5 checks one machine was overloaded while the other was over 50%
  idle. Backlog `slotpick-no-host-load-term` (first 2 Dec, open): the picker scored slots without host load, "22
  holders piled on worker_b (load 154-180/96 cores)". First check, 1 Dec 13:36Z: worker_b load 154 with 28 rows
  waiting, worker_a 75 to 83% idle with 8 warm slots empty. Fix: mitigated (mover balances on 5-minute load, hold at
  90, start pacing), which then produced F13 and F15. General (admission by slot count, not by resource).
- **F17. A hand hold undone by a guard script.** Recorded: 5 Dec 17:19Z, a machine added to `SLOTPICK-AVOID` by hand was
  removed 55 s later by the lane's own `l6-i1avoid-guard2`; eight starts landed while two parties believed the hold
  was in place (`MINOR-LOG-pending-l6.md`, 5 Dec entry). Once. No harm recorded. Detection: model. Fix: procedure
  only. Specific.
- **F18. Per-change `HOLD-<PR>.txt` files do not hold.** Confirmed by reading the three merge scripts: `rr/automerge.sh`,
  `rr/automerge-loop2.sh` and `rr/automerge-l9.sh` reference only `HOLD-ALL`, `HOLD-MAIN`, `HOLD-INTEGRATION` and the
  `hold`/`train-hold` labels, while 14 `rr/HOLD-<PR>.txt*` files dated 1 to 2 Dec exist. Recorded as a trap in the
  runbook PR (`memory/train-independent-of-harness-model-in-loop.md:20`). I did not look for a merge that went
  through such a file. Same class as F32. Fix: documented, files not removed (open). Specific.
- **F19. Hold bookkeeping that outlives the hold.** A lifted change keeps its 15-minute `chain-skip-main.txt` entry, so
  the chain leaves it out for up to 15 min after the lift; the main queue has no pruner, so closed or head-moved
  lines count as "ahead" and hold a new change with nothing ahead (`MINOR-LOG-pending-l6.md`, "MED-2" and the 3 Dec
  chain-skip entry). Confirmed scale of the surrounding traffic: 7,629 `REFUSE ... hold label train-hold` lines for
  71 changes in `automerge.log`; 5,174 `CHAIN-SKIP ... carries train-hold/hold` lines for 87 changes in
  `union/prune-loop.log`; 33 hand "lift" backups of `chain-skip-main.txt`. Fix: open (hand step). Specific.

#### D. Test environment and flakiness

- **F20. Timed tests fail under load above the core count.** Recorded: 3 Dec 00:16 AEDT, `lg_attribute_ingest_tests` took
  1,147 s against 106 to 126 s in 16 of 19 other runs, at 5-minute load 117 to 128 on 96 cores
  (`memory/machine-load-above-cores-fails-timed-tests.md:13`); the same incident also had a real product fault
  behind it (a 60 s lease lapsing on a slow database, line 21), so "only the machine" was wrong. Another
  load-sensitive floor: `pr_2026_09_24_mcp_governed_retrieval_load_tests:996` failed at load about 100 for two
  changes (`MINOR-LOG-pending-l6.md`, 3 Dec). G1: backlog `train-flake-forces-halving` (10 Nov, open): a known-flaky
  shared test, 3 of 21 that day, forced halving. Whole-backend runs stood at 17 green of 32 when counting stopped on
  3 Dec (`memory/train-optimise-not-stabilise.md:17`). Detection: model plus `sar`. Fix: load hold (see F13); tests
  open. General (flaky tests are the best-known merge-queue cost).
- **F21. A "running" row frozen with no CPU.** Recorded: 3 Dec, a tests-lane row sat 110 min on one test program
  (`vector_flip_race_stress_tests`) with no CPU; `ci-isolated-test-runner.sh` has no per-program limit and the slot
  lock allows 720 min (`memory/train-optimise-not-stabilise.md:29`). Confirmed aftermath: the observer check's `LONG
  TEST` flag fired in 16 of 215 checks between 3 Dec 06:42Z and 5 Dec 09:24Z. Cost: up to 12 slot-hours per
  occurrence if unseen. Detection: model reading `ps`; now a script flag. Fix: detection only; no timeout (open).
  General (hung job), made worse by a specific choice (no timeout).
- **F22. Postgres loss on the build machines ("rampg", "pgloss").** Confirmed: `rr/void-rows.txt` has 131 `VOID-host`
  rows across five dated incidents on 1 Dec: worker_a RAM Postgres ENOSPC 21:00Z (22 rows), worker_b OOM 22:07Z
  (38), worker_b `/dev/shm` full 22:29Z (33), worker_a full 22:47Z (35), restart 23:06Z (2), plus 1 undated. 68 of
  them carry start and end stamps totalling 25.5 slot-hours; 60 were still running when voided. The observer check
  raised `DB REFUSED` in 17 checks (1 Dec 17:21Z to 2 Dec 06:44Z) and `DISKKILL` in 14 (1 Dec 14:51Z to 2 Dec
  02:13Z). Relaunch traffic: five `rr/bandwait-relaunch*.log` files record 172 re-launched cover rows on 2 Dec;
  `rr/i3-pgloss-relaunch.log` 39 launch lines; `rr/i3-pgloss-move.log` shows moves refused because rows had already
  started. Fix: mitigated (database moved to disk; proof note
  `reports/orchestrator/observer-train-loop-2026-12-02/disk-db-durability-proof-2026-12-02.md`, not re-verified).
  Specific. G1 relative: `ec2-shared-redis-crossslot-20261028` (open): all slots shared one redis-server and one
  Pub/Sub channel.
- **F23. Disk pressure.** Recorded: each machine writes about 400 MB/s all day; one tests-lane row builds and deletes
  about 344 GB (`memory/train-optimise-not-stabilise.md:19,23`). Confirmed fragments: fleet box `/` at 77% (667 of
  872 GB, `df -h`, 5 Dec 23:10Z); `/var/tmp` has about 1,460 top-level entries; the union ledger has 4 lines
  matching ENOSPC or disk full; G1 backlog `train-subtrain-no-disk-guard` (9 Nov, open) and
  `train-red-attribution-mixed-cause` (16 Nov, open: a red with two causes, ENOSPC plus a code red, was read as
  ENOSPC only and relaunched with the failing member). The train's self-test cannot grade its disk-reclaim arms on
  the shared hosts (`MINOR-LOG`, 3 Dec: "d2/d3 return NO DATA"). Fix: open. Specific (per-row cold builds, R3).
- **F24. A row-wide environment switch leaked into other checks.** Recorded: `RUST_TEST_THREADS=1`, advised for
  whole-backend rows on 2 Dec, was copied onto classification gate rows and turned a green calibration into "vacuous
  green"; a release-33 change lost a gate row after about an hour; second occurrence 4 Dec held release 34's cut for
  about an hour while four lanes proved the classifier fine; the switch was still exported in 46 slot prefixes
  (`memory/row-env-switch-leaks-into-other-checks.md:13,22`). Twice. Detection: model. Fix: reader fixed (change-revision-8cac2d600,
  change-revision-705587c94); scoping of the switch not verified. Specific.

#### E. Verdict integrity (the bar, the signer and its evidence)

- **F25. A union pass credited to the wrong change.** Confirmed in code comment: `/var/tmp/lane-nine/union-status.sh:5-7`:
  "change-revision-be4a7bbe1 MAJOR: an already-merged member's union PASS on the same tree, with a smaller plan, merged change-revision-be4a7bbe1". Once
  (4 Dec). Cost: one change merged on a check that did not cover it. Detection: model. Fix: fixed (`UNION_FOR`
  binding; a foreign pass now prints `FOREIGN`). Specific.
- **F26. A new row kind creditable through an old path.** Recorded: 5 Dec, a self-test row under the same label as a real
  gate would have credited a 12-gate battery through `arm_notrun_covered`; caught in review before going live
  (`memory/signer-new-row-kind-check-every-credit-path.md:13`). No cost. Detection: model (code read). Fix: caught
  pre-merge. Related open item `signer-vacuous-mixed-step` (3 Dec). Specific.
- **F27. The signer refuses on rows nothing requires, and mis-reads evidence.** Recorded: 5 Dec, a release member sat
  refused about 2 h on a self-test row launched from an old head's cover list
  (`memory/refused-row-check-it-is-required.md:11`). Related entries in `MINOR-LOG-pending-l6.md`: `gate_evidence`
  reads only a step's final line and rejects a green row that ends on a JSON line; `autosign-l9.py:1245` printed
  only 8 of 40 refusal reasons so "the sign projection was off by over an hour"; a kill sweep stopped about 29 rows
  without stamping NOT-RUN so deliberate stops counted as reds; and 61 of 426 void lines start with a timestamp and
  are ignored by the signer's parser (`AFTER-CUT-33.md`, "MINOR (L9 3 Dec)"). Fix: mostly open. Specific (verdicts
  parsed from log text).
- **F28. Test fixes that move the pass bar; uncompiled changes.** Recorded: 3 Dec, three draft "diagnostic" changes
  replaced a 3 s zero-leak bound with 30 s without saying so
  (`memory/read-test-fix-diff-for-a-moved-pass-bar.md:13`); 2 Dec, a Rust test commit pushed uncompiled did not
  compile and a 100-minute proof row was already armed on the dead head
  (`memory/uncompiled-rust-change-needs-compile-row.md:13`). G2 backlog `never-compiled-pr-on-train2` (19 Nov, open):
  "one compile error turns the whole union red". Detection: model. Fix: procedure. Specific to agent-authored
  changes (no compiler on the fleet box).
- **F29. Result files that never leave "building".** Confirmed: of 358 G1 result files, 52 still read `state: building`
  and 504 of 1,525 member verdicts read "building" (`oldgen2.py`); backlog `train-results-json-stale-state` (16 Nov,
  open) and `train-verdict-shadowed-by-stopped-sample` (10 Nov, open). 12 trains ended NO DATA; backlog
  `runner-nodata-consumes-queue-cursor` (28 Oct): a NO DATA train advanced the queue cursor past every member,
  dropping them. Fix: G1 retired. Specific.
- **F33. Merge scripts gated on "required" checks only let failing changes onto main.** Confirmed:
  `union-ledger.md:508` (16 Nov 18:10:46Z): "XO MAJOR: MAIN RED ... My merge scripts gated on --required only
  (rustfmt/analyze/detect): change-revision-b8ce06480 (shard 2 FAILURE), change-revision-edd9d57ed (FAILURE), change-revision-85de32687 (FAILURE), change-revision-bcf5b6734/change-revision-aeb27d796 (shards
  IN_PROGRESS) merged past it. FIXED: u19-merge-one/stack now STOP on any non-SUCCESS check"; release row 19 was
  abandoned and re-claimed as 20. Main's repair commit is revision-2ab87a1eb ("... (main red) (change-revision-54844c39d)", 17 Nov AEDT). Once.
  Detection: model (XO). Fix: fixed the same hour. Specific in form; the general lesson (a queue is only as strict
  as the check set it reads) is known.

#### F. Launch plumbing and external dependencies

- **F30. Launch command too long.** Confirmed: 5 main-chain launches failed with "remote-run: the remote command is N
  bytes once wrapped" (3 Dec 11:09Z to 22:45Z) and 3 chat launches with `OSError: Argument list too long: 'ssh'`
  (1 Dec 22:57Z to 23:02Z); `MINOR-LOG` (3 Dec): a 15-row launcher "launches nothing and prints nothing" over 131,071
  bytes and "the launcher's final grep swallows it". Also 76 `MOVE-SKIP ... launcher needs env the launch record does
  not keep` and 19 `no rr/launch record` in `slot-mover.log`. Fix: interim split; open. Specific.
- **F31. GitHub answers that are not the truth.** (a) `mergeable UNKNOWN`: 67 `STOP` lines on 1 Dec across 35 changes,
  all 35 later merged; after a 3-try re-ask was added (76 `RE-ASK` lines) there was 1 such STOP (2 Dec). Fixed.
  (b) Lost reply: `2026-12-03T05:12:11Z STOP change-revision-6262da8f4 ... 502 Bad Gateway` with no `AUTOMERGED` line, while git has the
  merge commit revision-db6c5c049 at 05:12:06Z; a second 502 at 13:02:49Z 3 Dec (change-revision-11d2a2c80); two "fetching ref ... failed" stops
  (2 Dec 17:25Z, 5 Dec 14:44Z). The tip guard then reads the loop's own merge as foreign
  (`memory/train-optimise-not-stabilise.md:41`). Open. (c) Closing keyword in a PR body: 4 STOPs on main, 1 on chat
  (the one behind F3). General (external API flakiness).

#### G. Cost (recorded figures; I made no billing call)

- AWS bill as the operator stated it: October US$10,176 plus November US$29,071; order to halve the train's cost
  (3 Dec, `memory/build-train-halve-cost.md:13`). Average 36.2 of 43 slots busy
  (`train-plan-direction-2026-12-03.md:31`).
- GitHub Actions: November US$15,187 net (standard runners 1,623,834 minutes; 16-core 130,539 minutes), 1 Dec alone
  US$4,557, caused by heavy test lanes on every pull request; standard minutes went from 290 to 640 a day to 72,265
  on the first day and 191,831 on 7 Nov (`memory/github-actions-billing-facts.md`, facts dated 2 Dec). An accidental
  dispatch of 8 heavy runs on PR heads on 3 Dec cost about US$44 (`memory/ci-heavy-tests-scheduled-4x-daily.md:24`).
- Where slot-hours went, 2 to 3 Dec (941 h): lanes' own rows 36%, cover rows 28%, vector security suites 16%,
  whole-backend tests-lane 13%, unions 5%, proofs 3% (`train-plan-direction-2026-12-03.md:37-42`).
- Build cost per row (recorded, measured by the observer with cargo's `Dirty` lines): every row gets a new worktree
  so cargo rebuilds every workspace crate; 1,405 integration-test programs of about 245 MB; about 55 of a tests-lane
  row's 85 minutes is building them, about 16 is running tests; a kept worktree built two gates of one commit in
  543 s against 1,606 s (`memory/train-optimise-not-stabilise.md:20,23,33`). Not re-measured.

#### Detection path, counted over F1 to F33

- First detected by a model reading logs or code (observer, XO or a lane): 24 (F3, F5, F7, F9, F10, F12 to F15,
  F17, F19 to F21, F23 to F28, F30, F32, F33; F29 through backlog ticks).
- By a script or flag: 5 (F8 tip guard; F11 the cap's own log line; F16 and F22 observer check flags; F31a the
  loop's STOP line).
- By a human: 1 (F1). Not detected as live state until this read: 3 (F2, F6, F18; F18 had been documented).
- Harness backlog (`python3 bin/nostromo-harness-backlog.py list`, read-only): 88 train-related items, 31 first seen
  in October, 47 in November, 10 in December; 38 open, 46 dropped, 4 merged.

### Inferences

- The costliest G3 failures were not test failures. Three control-plane stops add up to about 31 hours of one or
  both merge paths not working in a five-day window (F1 8.3 h both, F2 16 h main loop, F3 6.8 h chat), against 25.5
  measured slot-hours for the worst environment incident (F22).
- Mitigations create the next failure: the load hold (for F16/F20) produced F13 and F14; the duplicate-union guard
  (for F10) removed the remedy for a badly placed chain head (F13); the hold fallback and start pacing preceded F15.
  Five of the 33 modes are side effects of an earlier fix.
- "Rows on superseded heads" is the one waste figure that three independent counts agree on: 35.5% of merged
  changes' cover rows (my file-name count), 26% + 5% of slot-hours (observer), and 742 superseded against 801 ridden
  registrations in G1.
- F18 and F32 are the same defect a week apart: a hold written where a person reads it and not where the merger
  reads it. G2's version merged four changes; G3's is latent.

### Gaps

- **rc=143 counts.** Row end states live in `~/review_lane/detached/*.log` on the build machines; I could not count
  stopped rows. The 163 pruner `CANCEL` lines and 149 CANCELLED trees are the nearest proxy.
- **6 to 26 Oct.** No train result file in the window is dated before 27 Oct, yet main took 1,031 commits in that
  time. How those merged (GitHub checks only, or a results folder I did not find) is unknown to me.
- **G2 (18 to 30 Nov) is under-counted.** Its ledger is free text; I counted keyword lines only (55 "conflict", 35
  [private quotation omitted], 21 "relaunch", 17 "RED own", 1 "RED cross") plus the two incidents read in full (F32, F33); I did not
  reconstruct per-union verdicts.
- **Minutes of merge delay per failure mode** are derivable only for the outages. For F7, F13 and F15 I have event
  counts and stretch lengths, not per-change delay.
- **`autocover.log`** (11,416 lines; 2,936 `LAUNCH`, 2,601 `HELD`, 4,986 `SKIP`) could not be dated, so no
  cover-launch rate per day is given.
- **AWS and GitHub cost figures** are the observer's recorded reads; not re-read from any billing source.
- **F2's intent.** Whether the 16-hour stop of the main loop on 4 Dec was deliberate is not stated in any file I
  read.

---

## 2. What does the train demonstrably deliver (strengths), with counts?

### Takeaway

Four properties are well evidenced: the merged tree always equalled the tree that was checked (304 of 304 in G3), the
train never needed a revert (0 in 4,246 commits), it refuses rather than guesses when it cannot look (hundreds of
logged fail-closed stops, all later resolved), and it cancels queued work for moved heads. Two commonly claimed
properties are NOT supported by the logs: "main is never red after a merge" (34 explicit red-main repair commits in
the window) and "the merged-result check catches semantic conflicts" (in G3, zero real red unions in 479 trees; the
check is compile-level).

### Cited Findings

- **S1. What merges is what was checked.** Every auto-merge line carries "(tree = sim ...)": 194 of 194 in
  `rr/automerge.log` and 110 of 110 in `rr/automerge-l9.log`; `TREE-DIFF` occurs 0 times in either log or in
  `amrun.log` (`grep -c`). 25 `TREE-EQ` lines (18 main, 7 chat) record a head whose tree already equals the merge
  result, so the tested tree is reused. G2's ledger records the same check on its merges ("tree ... == sim, head ==
  graded", for example lines 940, 949, 959). Confirmed.
- **S2. No reverts.** `git -C ~/src/sample_project log origin/main --first-parent --since=2026-10-06` gives 4,246 commits
  (per ISO week: W41 417, W42 569, W43 45, W44 536, W45 629, W46 619, W47 507, W48 574, W49 350). Subjects beginning
  "Revert": 0. The supplied keyword grep (`revert|fix-forward|hotfix|red main|unbreak`) matches 4, one of them a
  product feature ("the admin revert"). Confirmed. The policy is patch-forward, so this shows the policy held, not
  that nothing broke (see C1).
- **S3. Fail-closed on "cannot look".** 76 `STOP` lines on main: 67 for `mergeable UNKNOWN` (35 changes, every one
  merged later), 4 closing-keyword, 2 on a 502, 2 on a failed fetch, 1 on a closed PR. The tip guard logged 4,331
  `GUARD OK` verifications and held main on each of 14 foreign tips until a union passed on the new tip (36
  `RELEASED` lines). 17 `WITHDRAWN` lines record signatures taken back on recheck. Confirmed.
- **S4. Stale-row cancellation.** `STALE ... head is now X, row is on Y: stale, cancelled, never relaunched`: 84 in
  `rr/slot-mover.log` (2 to 4 Dec) plus 29 in the unit journal since 4 Dec
  (`journalctl --user -u l6-slot-mover --since 2026-12-04 -o cat | command grep -c ' STALE '`); 163 union rows
  cancelled by the pruner as "tree not a queued merge result"; 24 `HELD-STALE` cover markers dropped in
  `autocover.log`. G1 dropped 742 superseded and 197 stale-sha registrations before they rode. Confirmed. Limit:
  only queued rows.
- **S5. Text conflicts are found before a slot is spent.** `REFUSE ... sim: merge-tree rc=1`: 445 lines for 19 changes
  on the chat branch and 23 lines for 7 changes on main; `CHAIN-SKIP ... conflicts on the chain`: 311 lines for 20
  changes; G1 dropped 87 distinct registrations for "merge conflict with the union". Confirmed.
- **S6. Selection that skips work safely.** 36 union trees passed as "nothing-to-compile" (no row launched); 11
  `DOCS-MD-ONLY` lines (documentation-only changes need no union); G1 used a docs/tooling fast path (85
  `-fast.json` result files). The own-test-file rule let nine of eleven cut-33 repairs run 10 to 39 min rows
  instead of 86 to 211 min (recorded, `memory/train-optimise-not-stabilise.md:28`). Counts confirmed; the timing is
  recorded.
- **S7. Holds work at the label and branch level.** 7,629 refusals on the `train-hold` label for 71 changes, 190 on
  the `hold` label for 5; `HOLD-MAIN` and `HOLD-INTEGRATION` appear as refusals and as released files (5
  `HOLD-MAIN.released-*`, 1 `HOLD-INTEGRATION.released-*`). Confirmed. I did not test that no held change merged in
  G3; in G2 four did, because the hold was never put on the label (F32).
- **S8. The check can fail.** The only `FAIL` in the union store is a seeded negative probe
  (`l9unionnegprobe-revision-c18bbe688-p red: T:union-feat-sampleci-inference[...] (control GREEN on main)`, 1 Dec 19:55Z), and
  `union-status.sh:28-33` separates a red whose control is green on the branch (FAIL, the change) from one whose
  control is not green (HOLD, never passed). Confirmed.
- **S9. Voiding rather than crediting doubtful rows.** `rr/void-rows.txt` lists 696 rows "as if they never ran" (131
  for host incidents, the rest for stale bases, moved heads, restacks and template faults). Confirmed.
- **S10. Throughput and release cadence.** Loop merges per UTC day, 1 to 5 Dec: main 70, 30, 21, 8, 49 (178); chat
  22, 45, 22, 8, 13 (110). Recorded for 12 Nov to 3 Dec: about 78 merges a day in both G2 and G3, median
  last-commit-to-merge 178 min under G2 and 55 min (main) in G3's first days
  (`train-plan-direction-2026-12-03.md:62-67`). 26 "release: claim" commits on main between 13 Nov and 6 Dec
  (releases 10 to 36, 34 skipped). Counts confirmed; the medians are recorded.
- **S11. Named faults get fixed and stay fixed.** The `mergeable UNKNOWN` stop went from 67 on 1 Dec to 1 after the
  re-ask (F31a); `DEAD-PENDING` stops from 6 in two days to 0 in the next 67 h (F11); chain mismatches from 18 on day
  one to 3 in four days (F12); the required-checks-only merge gate was closed within the hour (F33). Confirmed.

**Counter-findings (claims the logs do not support):**

- **C1. Main does go red after merges.** 34 commits on main in the window say so in their own subject ("main red",
  "red on main", "main is red", "[main red]"), after removing three that only describe a feature
  (`command grep -i -E 'red main|main red|main is red|red on main|\[main red\]|E0603 on main' main-subjects.txt`):
  W42 1, W44 6, W45 3, W46 1, W47 10, W48 9, W49 4. Per generation: before 27 Oct 1 of 1,031 commits (0.1%); G1 11
  of 1,963 (0.6%); G2 19 of 961 (2.0%); G3 3 of 291 (1.0%). A wider net ("green again", "builds again", "compiles
  again", "passes again", "unbreak") reaches 54. Only 2 of the 34 name the change that broke it. The three G3 cases:
  change-revision-79e465326 (4 Dec, a frontend accessibility ceiling, "150 > 148"), change-revision-a095a8e20 (3 Dec, every earlier version of a
  dependency yanked upstream, not a merge fault) and change-revision-a24e371e0 (2 Dec, a census gate). The count is a floor: a repair
  that does not say "main red" is not in it. Confirmed.
- **C2. The merged-result check's catch rate is low, and in G3 it is compile-level.** Union rows run
  `T:union-cargo-check-*`, a feature build and, for some, `check-consumer-workspaces-test` (step names in
  `/var/tmp/l8-place/worker_a.tsv` and the `CWT-OK` lines of `automerge.log`); they do not run the backend test
  suite or any Flutter test. Final status of 479 union trees: 0 real FAIL, 0 HOLD; the six G3 logs contain no
  red-union line (`grep -c -E '\bFAIL l9union|\bHOLD l9union'` is 0 in each). A FAIL that was later re-launched
  would be overwritten in the status file, so "0" is the end state, not proof none ever went red. In G1/G2 the
  ledger names one cross-change red ("RED cross (change-revision-975f7ac4b pac_user_sid)", 15 Nov) against 17 "RED own" lines; G1
  results give 138 red and 263 inconclusive member verdicts against 620 green, with attribution recorded for 34
  trains and 23 trains split into sub-trains. Where a compile break was caught it was by a per-change row, not a
  union (for example "change-revision-71b3a3a0b's E0277 passed CI 15/15 and was caught only by slot uc1crates",
  `MINOR-LOG-pending-l6.md`, 1 Dec). Counts confirmed; "low catch rate" is my reading.
- **C3. Per-change selection misses cross-impact; the scheduled full run is the net.** Recorded: in a week of 1,582
  GitHub runs the heavy lanes "caught 15 cross-impact breaks that the merge lane's own per-change tests would not
  have" (`memory/ci-heavy-tests-scheduled-4x-daily.md:15`). Confirmed from the analysis output
  (`reports/orchestrator/observer-ci-worth-2026-12-01/analyse.out`): 151 failed runs with logs; 75 had only
  failures shared by three or more branches (main red or flaky), 59 had a failure seen on one or two branches
  (candidate real catch), 9 build breaks, 8 unparsed; one test failed on 48 branches in 53 runs from 24 Nov to 1 Dec,
  which is a red main inherited by every branch for a week. Backlog `train-no-frontend-tests` (10 Nov, open):
  neither the train nor CI ran the Flutter tests.

### Inferences

- The train's proven guarantee is narrow and strong: "the exact tree that was compiled as a merge result is the tree
  that landed" (S1) plus [private quotation omitted] (S3). It is not "main is green": the bar is per-change rows on the
  change's own head plus a compile-level check of the merged tree, so a behavioural conflict between two green
  changes can land (C1's change-revision-79e465326 has that shape; hypothesis, the breaking pair was not traced).
- G2 had the highest red-main rate (2.0%) and G3 about half that (1.0%, 3 cases, one external). Three cases are too
  few to call a trend.
- The strengths are properties of the decision rules (tree equality, fail-closed, void lists). The failures in
  section 1 are mostly properties of the machinery that runs those rules.

### Gaps

- No count of merged-result checks that went red and blocked a bad merge in G3 can be given beyond "0 at end state";
  the status file is overwritten on relaunch and the row logs are on the build machines.
- "Exact test selection" has no false-negative measurement of its own; C3's 15 cross-impact breaks came from the
  GitHub heavy lanes in the week before G3's per-change bar was the only bar.
- Whether any held change merged while held in G3 (S7) was not tested.
- The 26 release claims were counted from commit subjects; I did not read each release proof.

---

## 3. Which structural root causes explain several failure modes at once?

### Takeaway

Eight structural causes cover 30 of the 33 modes (F4 is by design; F22 and F30 stand alone). The three with the
widest reach are: control state kept in hand-editable files read by unsupervised loops (R1, 12 modes), several
independent controllers acting on the same rows with no shared state machine (R2, 7 modes), and a cold build per
row multiplied by the agents' head churn (R3 with R8, the cost and latency core).

### Cited Findings

- **R1. State in files, loops without a supervisor or an alert.** Queue order (`rr/automerge-queue.txt`), holds
  (`HOLD-*`, `SLOTPICK-AVOID`, `LOAD-HOLD`, and in G2 a ledger note), skips (`chain-skip-main.txt`, 39 hand backups),
  voids (`void-rows.txt`), stop markers (`AMRUN-STOPPED`) and union verdicts (`union/<tree>`) are plain files edited
  by scripts and by hand; `/var/tmp/lane-nine` holds dozens of `*.bak-*` script copies swapped in live. Explains F1,
  F2, F3, F5, F6, F17, F18, F19, F27 (void-line parse), F29, F31b, F32. The operator's order of 4 Dec ([private quotation omitted], services plus a watchdog,
  `memory/train-independent-of-harness-model-in-loop.md:8-12`) addresses the supervisor half; F2 and F3 show that a
  unit without an exit-code and alert convention does not close it. Confirmed for each cited mode above.
- **R2. Several controllers, one set of rows, no shared state machine.** The cover launcher, slot picker, slot mover,
  priority mover, chain, pruner, tip guard, yield governor, avoid guard and hand commands each start, move or cancel
  rows from their own reading of files and logs. Explains F7, F10 (mover against chain; `MOVE-DUP`), F11 (cap
  against queue wait), F13 (hold against fallback against mover guard), F14, F15 (launcher yield against cover
  launcher), F17. Counted traces of the contention: 552 `MOVE`, 214 `MOVE-SKIP`, 5 `MOVE-LOST`, 43 `STOP-FAILED` and
  11 `CANCEL-FAILED` in the pruner log, 58 guard skips. Counts confirmed; the grouping is my reading.
- **R3. Cold build per row.** A new worktree per row makes cargo rebuild every workspace crate; rows are per gate, so
  one head is built many times (8.87 cover rows per covered head by my file-name count; 3.47 rows per commit and
  only 4% of rows following the same commit on the same slot by the lane's replay,
  `memory/train-optimise-not-stabilise.md:35`). Explains the cost section, F23 (disk), part of F16 (compile load:
  "about 58 cores" compile and link while "about 4 run tests", line 19) and, through load, F20. Measurements
  recorded; my rows-per-head count confirmed.
- **R4. Admission by slot, with load control bolted on afterwards.** Slots were granted without a host-load term
  (`slotpick-no-host-load-term`), then a load hold, start pacing, a fallback and a governor were added one at a
  time. Explains F13, F14, F15, F16, F20. The 215-check record shows both failure directions in the same week: 68
  overload flags and 34 idle flags.
- **R5. Linear speculation with whole-chain invalidation and a 53 to 68 minute step.** One union per change in queue
  order; any reorder, hold lift or foreign commit invalidates everything behind it. Explains F7, F8, F12 and the
  latency side of F13. 43% of main union launches were re-launches; 31% of trees were cancelled. The planned remedy
  (batching main's check, up to four per batch, red splitting to singles) is recorded as ordered on 5 Dec, not as
  measured.
- **R6. Verdicts derived from a proxy: log text, labels, or a "required" flag.** The signer credits [private quotation omitted] and refuses on any non-zero row at the head; G2's merge scripts read
  only the checks GitHub marked required. Explains F24 (a layout change in test output read as vacuous), F25, F26,
  F27, F33 and the stale-state half of F29. Two confirmed wrong merges (F25, F33) and at least three recorded
  hour-scale false refusals (F24 twice, F27).
- **R7. Observability that needs a reader.** Logs without dates (this study had to infer them), verdicts in free
  text (G2 ledger), two log homes per loop, no per-row end state on the fleet box, no timeout on a test program. 24
  of 33 modes were first noticed by a model reading logs or code, 5 by a script. Explains the long detection times
  in F2, F3, F15 and F21.
- **R8. The agents' push pattern.** 1.89 covered heads per change, 149 of 332 changes with two or more covered
  heads, 742 superseded registrations in G1, uncompiled pushes (F28), stacked changes whose parent was
  squash-merged (`memory/merge-tree-remaining-members-after-each-chain.md:13`; chat branch: 445 conflict refusals
  for 19 changes, 188 chain-order refusals for 10, 54 stack-carry refusals for 1). Explains F9, F28 and much of the
  hold traffic in F19. It multiplies R3 and R5 rather than standing alone.

**General or specific, summed over F1 to F33.** Known merge-queue problems (flaky or load-sensitive tests, queue
invalidation, head-of-line blocking, speculative waste, hung jobs, external API errors, mispredicted speculation):
F7, F8, F9, F12, F13, F16, F20, F21, F31, and the conflict side of F28: 10. Specific to this implementation: the
other 23, of which 12 trace to R1 and 7 to R2.

### Inferences

- R1 and R2 are one problem seen from two sides: no single owner of a row's or a change's state. A queue with one
  state store and one scheduler would remove most of the 19 modes under them without touching the merge bar.
- R3 and R8 set the cost: if each head is built cold about nine times and a change averages about two heads, the
  lever is build reuse per commit and stopping running rows on a replaced head, not more slots. The observer's own
  simulation warns the gain is smaller than arithmetic suggests (941 slot-hours to 716 at best, 927 at worst;
  `memory/train-optimise-not-stabilise.md:38`).
- The merge bar itself (per-change rows plus a compile-level merged-tree check, with full runs twice a day) is a
  deliberate trade recorded as the operator's rulings of 1 to 3 Dec; C1 to C3 are its measured price, not a defect
  of the implementation.

### Gaps

- No experiment isolates one root cause; modes are attributed to causes by mechanism, not by measured removal.
- R5's remedy (batching) and R3's remedy (kept worktree with commit placement) had produced no live measurement in
  any file I read by 5 Dec 23:22 UTC.
- R8's avoidable share (rows that started or kept running after their head was replaced) against normal
  red-then-fix iteration was never split (the plan's item C1), so the avoidable part of the 31 to 35% is unknown.

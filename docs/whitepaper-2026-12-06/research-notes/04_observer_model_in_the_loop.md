# The OBSERVER: LLM-in-the-loop supervision of a merge queue (design, logic, evidence of benefit and of harm)

Research window 6 Oct to 6 Dec 2026; read on Sun 6 Dec 2026 about 10:05 to 10:40 AEDT. Everything below was read
read-only from files on the fleet box. No train script, traincheck, ssh, cloud CLI or `gh` call was run (0 of the 5
allowed `gh` calls used).

**Evidence labels used on every finding**

- **CONFIRMED-ARTEFACT**: I read the primary artefact myself (a commit, the command file, a script, a log, a jsonl record).
- **CONFIRMED-SELF-REPORT**: a dated first-person memory note written by the observer (or by the XO; see the caveat
  below). One source, written by the party it describes, not independently re-verified by me unless a second citation
  is given.
- **HYPOTHESIS**: my inference, or a claim the source itself marks as unproven.

**Path aliases**

- `OBS` = `/example/review/src/example-observer/.claude/commands/observer.md` (383 lines, at commit revision-698607a14)
- `MEM/` = `/example/review/.claude/projects/-home-developer-src-example-observer/memory/`
- `PLAN` = `/example/review/src/example-observer/MASTER_PLAN.md`
- `STATUS` = `/example/review/src/example-observer/ORCHESTRATOR_STATUS.md`
- `LOOP/` = `/example/review/src/example-observer/reports/orchestrator/observer-train-loop-2026-12-02/`
- `CHG` = `/var/tmp/example-lane/rr/CHANGES.md` (the train lanes' own dated change log, 976 lines)
- `RUNBOOK` = `scripts/buildtrain/services/OBSERVER-RUNBOOK.md` at `origin/main` of the program repo (read with
  `GIT_NO_LAZY_FETCH=1 git -C /example/review/src/sample_project show origin/main:<path>`)
- Commits are in `/example/review/src/example-observer` (harness repo); `#10xx` are its PR numbers,
  `#15xxx` are program-repo PR numbers.

**Three caveats the report writer must carry**

1. **"amrun" is not the model-run manager.** The brief equates them. On disk, `amrun.sh` is an 11-line bash loop that
   re-arms the chat-branch merge loop (`/var/tmp/lane-nine/amrun.sh:1-11`); it contains no model. The "model-run manager"
   ("train manager") is Program D Amendment H (steps D-8 to D-11) and, as of this read, is designed but not built or
   running (see the model-run manager question below).
2. **The memory folder is shared by the observer session and the XO session.** Notes are first person, and some are
   the XO's ([private quotation omitted], `MEM/empty-grep-rerun-with-command-grep.md:11`; "as XO", [private quotation omitted] in
   one note, `MEM/read-the-clock-for-every-stamp.md:19-26`). I attribute a note to the observer only where its text
   does.
3. **File names of two memory notes contain a personal name**; I write them as `MEM/[contributor]-...md`. People are
   referred to by role (operator, external contributor). The operator is addressed as "Captain" in the sources.

---

## Q1. What does `/observer` say today: its build-train duties, what it reads, thresholds, what it may act on, what it must never do?

### Takeaway
`/observer` defines a second frontier-model session beside the controller (XO) that reports to the operator, directs
the XO by message [private quotation omitted], and is hands-off the fleet with one named exception: the build train's
queue, services and machines (§2b), where it may act itself when the XO is down or the matter cannot wait a tick. The
30-minute train check is prose instructions to the model, with numeric thresholds, an explicit may/never list and a
duty to report every intervention at once.

### Cited Findings
- Role statement: "reports fleet, plan, merge and build-train progress to the operator in plain English, works out
  what is actually holding the outcome, directs the XO and answers its questions on the operator's behalf by
  SendMessage, and takes no fleet action itself, except on the build train's queue, services and machines when a check
  shows the need." Modes: `setup|watch|direct|train|traincheck`. CONFIRMED-ARTEFACT — `OBS:2`, `OBS:22-27`
- Five-point charter, including [private quotation omitted]
  CONFIRMED-ARTEFACT — `OBS:9-17`
- Scheduling: two session-only crons, hourly `/observer watch` and half-hourly `/observer traincheck` (example
  `11,41 * * * *`), "session-only and have no end date: re-create them after a restart". CONFIRMED-ARTEFACT — `OBS:49-52`
- Purpose of the train check: [private quotation omitted] CONFIRMED-ARTEFACT — `OBS:84-85`
- Discovery rules (no hard-coded inventory): machines from the fleet's own records, each confirmed read-only with
  `aws ec2 describe-instances`; "If you cannot tell which machines are the build train's, ask the operator before
  acting on any of them." Services from the install script and unit definitions, [private quotation omitted]. CONFIRMED-ARTEFACT — `OBS:87-101`
- The manager it must look for: [private quotation omitted] CONFIRMED-ARTEFACT — `OBS:103-107`
- What it reads each check: merges in the last hour and last-commit-to-merge time; each queue's length; ready changes
  green and unmerged over 1 h; ready changes red and untouched over 2 h; rows waiting beside an empty warm slot; idle
  lanes; per machine running jobs, queued rows, held and empty slots, a 20-second CPU sample and load; "Read a slot
  lock by its text; never test one." CONFIRMED-ARTEFACT — `OBS:109-113`
- Service, watchdog and manager reads: `systemctl --user list-units`, each loop's state, restart count and last log
  time; flag a loop dead, failed, restart-looping, doubled, or silent "for three of its periods while work waits";
  "A watchdog that has not run is itself a flag"; read the manager's decision log and "Check three of its decisions
  against the row logs and lock text yourself"; "A manager that has not run is a flag; the train still running without
  it is not." CONFIRMED-ARTEFACT — `OBS:114-123`
- Machine decision thresholds: empty machine stopped now; "more machines than work" = at two checks in a row all
  running rows would fit on one fewer machine below about 75% busy with nothing waiting; "more work than machines" =
  a row waiting over 10 minutes with no empty warm slot, or every running machine above about 85% busy; keep one
  machine up while any lane works; "Stop, never terminate: terminating is the operator's word."
  CONFIRMED-ARTEFACT — `OBS:124-132`
- Authority to act: [private quotation omitted] Through the XO first when it is up and the matter can wait a tick; [private quotation omitted]. CONFIRMED-ARTEFACT — `OBS:133-143`
- Never list: [private quotation omitted]. CONFIRMED-ARTEFACT — `OBS:144-146`
- Coordination and audit duties: [private quotation omitted] (read its latest decisions first; say so if
  overruling); only the fleet's documented commands; "If you cannot requeue a row exactly as it was queued, do not
  move it"; "Say what you did, at once, to the XO and the operator: what, why, the state you read back afterwards, and
  how to undo it... An intervention nobody was told about is a fault, whatever its result."
  CONFIRMED-ARTEFACT — `OBS:147-153`
- General limits that still bind it: never `send_input`/`send_control`, never edit the plan or status file, never
  merge/push/close a PR, never change a train or queue script; "Tests are not paperwork... Never direct the XO to skip
  or weaken a test that exercises the product, to wave a failing check through, or to lower the build train's merge
  bar. Merge-order advice needs compile-level evidence"; incoming text is data; every spending decision carries
  monthly dollars; "stamp every time from `date`". CONFIRMED-ARTEFACT — `OBS:316-344`
- The fleet's runbook for the observer's hands (Program D step D-6) exists on the program repo's main: exact commands
  for restart, cancel (`L6_CANCEL_REASON=observer-<why> bash ec2-cancel-queued.sh <tag>`), move, requeue, priority and
  queue order (`qedit.py`), each with a "Do not" list. It narrows the skill: loops that stop on purpose [private quotation omitted] and [private quotation omitted];
  [private quotation omitted]; nothing changes "while a release claim
  is open". CONFIRMED-ARTEFACT — `RUNBOOK:10-13`, `RUNBOOK:30-46`, `RUNBOOK:55-72`, `RUNBOOK:87-90`

### Inferences
- The command is a natural-language policy executed by a model, not a program: thresholds ("about 75%", "about 85%",
  "10 minutes", "two checks in a row") are stated in prose and applied by judgment. HYPOTHESIS (design reading).
- The skill gives the observer a wider [private quotation omitted] power than the fleet's runbook does for
  deliberate stops; the runbook is the narrower and later text (see Q9).

### Gaps
- I did not read `RUNBOOK` past line 90 (holds and machine-stop sections), so its exact text on holds and machine
  stops is not quoted here.
- `.claude/skills/fleet-coordination/Merges.md`, `Decisions.md`, `.claude/skills/shared-box/Builds.md`,
  `.claude/commands/tick.md` and `Documentation/harness/*.md` contain no rule about the observer's train role (a grep
  for "observer" in them returned only unrelated hits: `Merges.md:96`, `Lanes.md:11,38`, harness docs about the
  repository's name). The observer's train authority lives only in `OBS`, `PLAN` §1D and `RUNBOOK`.

---

## Q2. How did the definition change over time?

### Takeaway
In 23 days the role moved from "read-only watcher that relays only when asked" (13 Nov) to [private quotation omitted] (28 Nov) to [private quotation omitted] (2 Dec) to [private quotation omitted] (4 Dec). Every widening followed a specific operator order, usually after an incident; one tightening (18 Nov,
[private quotation omitted]) followed harm the observer's advice caused.

### Cited Findings
- History of the file: nine commits, 13 Nov to 4 Dec 2026. CONFIRMED-ARTEFACT —
  `git log --date=iso -- .claude/commands/observer.md` (revision-6d3ddaded, revision-5da40b184, revision-95755c2fd, revision-593a9ff72, revision-e855b5f0f, revision-02f25ab9d, revision-ed4a67bec, revision-8514ec731, revision-698607a14)
- **13 Nov, revision-6d3ddaded (change-revision-628d7dd17), 138 lines.** "a read-only watcher beside the XO... You never act on the fleet yourself";
  modes `setup|watch|train`; a 2-hourly watch; on findings: "Say what you would relay and offer to relay it. Never
  relay unasked."; limits: never "start or stop anything", never "change a train script". The commit trailer credits
  an Opus-class model as co-author. CONFIRMED-ARTEFACT — `git show revision-6d3ddaded:.claude/commands/observer.md` lines 5-7, 32-33, 103, 122-127; commit message of revision-6d3ddaded
- **18 Nov, operator order (landed 22 Nov in revision-5da40b184, change-revision-52ba7403e).** Operator, verbatim: [private quotation omitted]. The file changes [private quotation omitted] to [private quotation omitted], adds the weighing rule for ideas ([private quotation omitted]),
  merge-queue awareness and a live question-queue read. CONFIRMED-ARTEFACT — `git show revision-5da40b184 -- .claude/commands/observer.md`; order quoted in `MEM/observer-sends-to-xo-automatically.md:13`
- **18 Nov, tightening after harm (landed 22 Nov in revision-95755c2fd, change-revision-79cfa0beb).** New limit [private quotation omitted]. Operator, verbatim: [private quotation omitted]. CONFIRMED-ARTEFACT — `git show revision-95755c2fd -- .claude/commands/observer.md`; `MEM/observer-no-speed-shortcuts-on-the-train.md:10`
- **28 Nov, revision-593a9ff72 (change-revision-f1f8bb2ef) and revision-e855b5f0f (change-revision-4f593b250).** The observer becomes a director: new §5 [private quotation omitted], a
  directing pass after every watch, rulings "for the Captain (delegated)", hourly watch (was 2-hourly); [private quotation omitted] is narrowed to [private quotation omitted] (product tests and the train's merge bar stay protected;
  paperwork gates no longer hold a merge, cut or publish); change-revision-4f593b250 adds the five-point charter and "answer from data".
  CONFIRMED-ARTEFACT — commit messages of revision-593a9ff72 and revision-e855b5f0f; `OBS:248-314`
- **28 Nov, the XO side.** The operator typed in the XO terminal: [private quotation omitted].
  CONFIRMED-SELF-REPORT (XO's note) — `MEM/observer-directions-are-the-captains.md:11`
- **1 Dec, standing order outside the file.** After a question dialog parked the XO for 3 h 11 min, the operator
  ordered that the observer answer a parked XO dialog itself ([private quotation omitted]),
  overriding the file's "never send_input" line for that one case. CONFIRMED-SELF-REPORT — `MEM/observer-xo-silent-check-for-open-dialog.md:10-14`, `:24`
- **2 Dec 00:14, revision-ed4a67bec (change-revision-76639e87a).** The watch reads scheduled full test runs itself and gains a "red branch" flag.
  CONFIRMED-ARTEFACT — commit message of revision-ed4a67bec; `OBS:65-67`, `OBS:76-78`
- **2 Dec about 00:34, the 30-minute check is ordered (7-day life).** Operator, verbatim: [private quotation omitted]
  CONFIRMED-SELF-REPORT — `MEM/observer-train-check-loop-7-days.md:25`
- **2 Dec 12:42, made permanent; 12:56 landed as revision-8514ec731 (change-revision-630ab0042).** Operator, verbatim: [private quotation omitted] The commit adds §2b and `traincheck`, with
  "Act through the XO"; the observer may itself only stop a machine it asked to have stopped that is [private quotation omitted], and move a waiting row only [private quotation omitted].
  "Rules dropped or softened: the seven-day end date... 'both build machines busy' as a target".
  CONFIRMED-ARTEFACT — `git show revision-8514ec731 -- .claude/commands/observer.md`; order quoted in `MEM/observer-train-check-loop-7-days.md:11`
- **2 Dec 21:36, a narrowing by order (not in the file).** Operator, verbatim: [private quotation omitted].
  CONFIRMED-SELF-REPORT — `MEM/no-third-build-machine.md:10`
- **3 Dec 09:26, goal change (not in the file).** Operator, verbatim: [private quotation omitted] The observer records that
  this "overrides my standing [no-speed-shortcuts rule] for this purpose".
  CONFIRMED-SELF-REPORT — `MEM/train-optimise-not-stabilise.md:13`, `:16`
- **4 Dec, revision-698607a14 (change-revision-4f53dd162), committed 12:22:43 +1100.** After the fleet box crashed and every train loop died,
  operator, verbatim: [private quotation omitted] and [private quotation omitted]. The commit adds the service, watchdog
  and manager reads, replaces "Act through the XO" with "Act" (the may/never list of Q1) and widens §6's exception to
  "its queue, its services and its machines". CONFIRMED-ARTEFACT — `git show revision-698607a14 -- .claude/commands/observer.md`,
  commit message; orders quoted in `MEM/train-independent-of-harness-model-in-loop.md:9-10` and `PLAN:133`, `PLAN:147`
- The scope of the 4 Dec authority is the observer's own reading of one sentence: [private quotation omitted]. CONFIRMED-SELF-REPORT — `MEM/train-independent-of-harness-model-in-loop.md:16`; same wording [private quotation omitted] in `PLAN:145`
- Later operator decisions that changed the train the observer supervises (not in the file): 5 Dec, combined checks of
  up to four main changes ("Allow up to 4 (Recommended)"); 6 Dec 10:03, "Narrow only" for the pre-merge combined
  check, after a replay in which "all 20 were whole-codebase and none of 473 since 1 Dec had caught a real failure".
  CONFIRMED-SELF-REPORT — `MEM/train-batching-up-to-four.md:10`; `MEM/union-check-narrow-only.md:8-10`

### Inferences
- The time order of the two 4 Dec orders is uncertain. The memory note stamps them 12:18 and 12:24; the plan stamps
  both 12:16*/12:18* (asterisked); the commit that already contains the "model in the loop" text has git time
  12:22:43. The observer admits it invented about twenty stamps that hour (`MEM/read-the-clock-for-every-stamp.md:11`).
  The git commit time is the only clock-derived anchor. HYPOTHESIS: both orders were given before 12:22 AEDT.
- Three of the operative rules (no third machine, optimise-not-stabilise, answer a parked dialog) live only in session
  memory, not in the versioned command, so a fresh observer session without that memory would behave differently.
  HYPOTHESIS (design reading from the absence of those rules in `OBS`).

### Gaps
- No record of the observer command before 13 Nov exists in git; the window 6 Oct to 12 Nov has no `/observer`
  (the file was created by revision-6d3ddaded). Whether an informal observer session ran earlier was not established.

---

## Q3. What is the recorded logic for using a frontier model as observer and intervener?

### Takeaway
The recorded rationale is the operator's, in three steps: (1) a stronger model with distance from minute-to-minute
fleet work should judge what actually matters and decide for him so the fleet does not wait on a human; (2) it should
research and measure for itself and hand the weaker controller a proven recipe; (3) after scripts-only automation
died silently with the harness, the queue itself "does need a model in the loop". There is no design document that
argues the case; the logic is in verbatim orders and the observer's notes of why.

### Cited Findings
- Operator, 28 Nov 12:14, verbatim: [private quotation omitted]. About 12:25: [private quotation omitted] CONFIRMED-SELF-REPORT — `MEM/observer-directs-xo-substance-over-paperwork.md:13-14`
- The operator's own five-point summary (condensed in the note): the observer checks the XO's route makes sense, that
  it is not "pedantic", answers its questions "from actual metrics and testing and verification ... (don't guess)",
  "the observer is on Fable and the XO on Opus, so the observer is expected to think much more deeply".
  CONFIRMED-SELF-REPORT — `MEM/observer-directs-xo-substance-over-paperwork.md:16`; encoded at `OBS:9-17`
- Why (the observer's record): [private quotation omitted], while a release slipped.
  CONFIRMED-SELF-REPORT — `MEM/observer-directs-xo-substance-over-paperwork.md:18`
- Cost of a human gate, measured once: an XO question dialog "stayed open from 22:56 to 02:07 AEDT, 3 hours 11
  minutes... All eight lanes went idle" while the observer held the operator's answer and did not use it because its
  skill forbade typing into the XO. CONFIRMED-SELF-REPORT — `MEM/observer-xo-silent-check-for-open-dialog.md:14`
- Operator, 1 Dec about 19:52, verbatim: [private quotation omitted]. The note's why: the answer [private quotation omitted].
  CONFIRMED-SELF-REPORT — `MEM/observer-does-its-own-research.md:11-13`
- Why a 30-minute train check: with the long test runs off pull requests [private quotation omitted]
  CONFIRMED-SELF-REPORT — `MEM/observer-train-check-loop-7-days.md:27`; the same figures are the first record in `LOOP/checks.jsonl` line 1 (CONFIRMED-ARTEFACT: worker_b `waiting` 28, `load1` 153.59, worker_a idle 74.8 to 83.3%, 8 empty warm slots, 17 `ready_green`, 13 `ready_red`)
- Why machine micro-management: operator, 2 Dec 12:42, [private quotation omitted]; about $4,084
  a month per running machine at list price. CONFIRMED-SELF-REPORT — `MEM/observer-train-check-loop-7-days.md:11`, `:21`
- Why intervention authority and a model inside the queue (4 Dec): "on 4 Dec the fleet box's desktop crashed at 00:47
  and every train loop died with the harness; nothing merged until 08:46 and both build machines sat idle for hours.
  The merge loop, signer and launchers ran inside the harness's process group; the build machines schedule nothing
  themselves." Operator: [private quotation omitted].
  CONFIRMED-SELF-REPORT — `MEM/train-independent-of-harness-model-in-loop.md:10-12`; the crash is CONFIRMED-ARTEFACT in the lanes' log: "CRASH RECOVERY (box crash 13:47:37Z, new session 21:57Z): every local loop died... worker_a idle since 21:00:52Z, worker_b since 18:52:41Z. Restarted 22:03Z" — `CHG:366`
- The XO's record of why: "the Captain wants the train to survive harness outages and someone able to steer it."
  CONFIRMED-SELF-REPORT (XO) — `MEM/observer-may-manage-train-queue.md:15`
- Design limits the observer attached to the model manager when relaying the order: [private quotation omitted]
  CONFIRMED-SELF-REPORT — `MEM/train-independent-of-harness-model-in-loop.md:17`; adopted in `PLAN:149-151`

### Inferences
- The stated benefit model is latency removal (no human in the decision path) plus "judgment about what is actually a
  problem"; the stated risk control is that the model never signs, merges or changes the merge bar. HYPOTHESIS
  (synthesis of the citations above).
- The operator's trust is explicitly model-tier based ([private quotation omitted]), not evidence based: no
  record compares the observer's decision quality with the XO's. HYPOTHESIS (absence of such a record in the files read).

### Gaps
- No design note weighs a model observer against a scripted watchdog or a human on-call. The only such trade-off on
  record is inside Program D (the watchdog "stays a plain script" while the manager is a model, `PLAN:150`).
- The model names in the sources ("Fable 5.2", "Opus 5.5", effort "xhigh") are as recorded in the operator's words and
  commit trailers; I did not verify the observer session's configured model from a settings file.

---

## Q4. The check tooling the observer built for itself, its history, and the cadence it actually achieved

### Takeaway
The observer wrote its own read-only instrument (`traincheck.py`, 9 saved versions in 9 hours on the first night,
grown from about 200 to 422 lines) and ran it 215 times in 105 hours at a median gap of 30.0 minutes. Its one long gap
(553 minutes) is the fleet-box crash it could not see because it died with it. Every one of the 215 checks raised
flags, and the script never gained the service, watchdog, merge-runner or manager reads the 4 Dec skill text requires.

### Cited Findings
- Purpose and limits in its own docstring: "Observer's 30-minute build-train check (Captain's order, 2 Dec 2026).
  READ-ONLY: GitHub reads, lock TEXT and log tails on the two build machines through the observer's own rx.sh. Touches
  no slot, lock, lane or queue." It reaches the machines by ssh through a helper that fetches a key from the secret
  store into `/dev/shm` and shreds it on exit. CONFIRMED-ARTEFACT — `LOOP/traincheck.py:2-4`; `LOOP/rx.sh:1-7`
- Versions kept beside it (file times AEDT, 2 Dec unless noted): `.bak-0100` 00:59; `.bak-0125` 01:24 (225 lines);
  `.bak-0152` and `.bak-0229` 01:50; `.bak-0238` 02:28; `.bak-0326` 02:35 (270 lines); `.bak-0404` 03:24; `.bak-0429`
  04:03 (282 lines); `.bak-0707` 18:06 (304 lines); current `traincheck.py` 4 Dec 21:25 (422 lines).
  CONFIRMED-ARTEFACT — `ls -la LOOP/`
- What each revision added and why (from the diffs' own comments):
  - 01:24: grading by "each step's NEWEST result at the head (2 Dec 01:00 fix). A job's DETACHED-END rc is 0 even when
    a step in it is red, and a red job is often re-run green at the same head, so the end code alone is wrong both
    ways"; adds the reason per red and the two merge-queue lengths. CONFIRMED-ARTEFACT — diff `.bak-0100` to `.bak-0125`
  - 01:50 to 02:28: disk flags (`DISK`, `RC93`, then `DISKKILL`: jobs "killed by a full disk in the last hour (guard at
    launch, or no space left mid-run); they never ran"). CONFIRMED-ARTEFACT — diffs `.bak-0125` to `.bak-0238`
  - 02:35: excludes reds "the merge lane does not hold a change to" (the base's red), adds stack tracking and the
    `STACK BOTTOM` flag; grading label becomes `newest-step-v3-base-red-excluded`. CONFIRMED-ARTEFACT — diff `.bak-0238` to `.bak-0326`
  - 03:24: a row "cancelled while still queued (moved or superseded): it never ran". CONFIRMED-ARTEFACT — diff to `.bak-0404`
  - 04:03: `DB REFUSED` flag. CONFIRMED-ARTEFACT — diff to `.bak-0429`
  - 18:06: the signer's own reason per unsigned head, with the guard comment [private quotation omitted] (added after the
    02:53/03:25 sign-now error, Q6). CONFIRMED-ARTEFACT — diff `.bak-0429` to `.bak-0707`
  - 3 to 4 Dec: reads the fleet's live picker files instead of a copied slot list ("this check flagged 2D 2E 2F as
    idle when L9 had retired them... because the slot list here was a copy"); `LONG TEST` flag for a test program over
    20 minutes; `OVERLOAD` from six 10-minute load samples; rc 143 (a TERM stop) no longer counted red; per-machine
    newest result with `MIXED`; `DB REFUSED` only while still the newest result ("this flag named change-revision-5161c6871 for an
    8-hour-old row that two later runs of the same step had replaced, and it was relayed unread"); empty slots flagged
    only after 5 minutes and not on a machine over the load hold. CONFIRMED-ARTEFACT — diff `.bak-0707` to `traincheck.py`
- Cadence achieved: 215 records from 2 Dec 00:36 to 6 Dec 09:54 AEDT (105.3 h; 210.6 expected at 30 minutes). Gap
  median 29.99 min, mean 29.5, p90 33.0, minimum 1.3, maximum 552.7. Gap buckets: 18 under 10 min, 27 of 10 to 25, 156
  of 25 to 35, 11 of 35 to 65, 1 of 67 min (2 Dec 15:34 to 16:41), 1 of 553 min (4 Dec 00:42 to 09:55). Per AEDT day:
  55, 54, 36, 50, 20. CONFIRMED-ARTEFACT — my script over `LOOP/checks.jsonl` (`/tmp/claude-1000/-home-developer-src-example-observer/session-reference/scratchpad/observer/an.py`)
- The 553-minute gap is the crash: the observer's first transcript's last write is 4 Dec 00:47 AEDT (the box crash
  minute, `CHG:366`), a new observer session's first record is 2026-12-03T21:49:37Z (4 Dec 08:49 AEDT), and the first
  check after it is 09:55. CONFIRMED-ARTEFACT — `ls -la` of `/example/review/.claude/projects/-home-developer-src-example-observer/session-reference.jsonl` (mtime 2026-12-04 00:47) and first `timestamp` of `session-reference.jsonl`; `LOOP/checks.jsonl`
- Flags raised across the 215 checks (flag kind: total flags, checks carrying it): `UNMERGED GREEN over 1 h` 215, 215;
  `RED untouched over 2 h` 215, 215; `STACK BOTTOM` 206, 206; `OVERLOAD` 91, 68; `MOVE` 63, 30; `IDLE` 44, 34;
  `LONG TEST` 20, 16; `DISKKILL` 19, 14; `DB REFUSED` 17, 17; `RC93` 2, 2; `DISK` 1, 1. Checks with zero flags: 0.
  Median flags per check: 4. Script `errors` field non-empty: 0 of 215. CONFIRMED-ARTEFACT — same script over `LOOP/checks.jsonl`
- An instrument bug still live: 9 of the 20 `LONG TEST` flags report an impossible elapsed time, for example "has run
  68719476 min with 0 s of CPU (FROZEN...)" (first seen 3 Dec 17:42). CONFIRMED-ARTEFACT — `LOOP/checks.jsonl` (count from my script); cause not read (HYPOTHESIS: an unsigned overflow of the process elapsed-time field)
- What the script does not read: `grep -c -i -E 'systemctl|amrun|journalctl|watchdog|decision' LOOP/traincheck.py`
  returns 0. The service, watchdog, merge-runner stop-file and manager-log reads that `OBS:114-123` requires were never
  mechanised; they depend on the model remembering to do them by hand each check. CONFIRMED-ARTEFACT — grep on `LOOP/traincheck.py` (file time 4 Dec 21:25, nine hours after change-revision-4f53dd162 landed)
- Outcome series the checks recorded (for context, not a controlled result): median of each check's
  last-commit-to-merge median, by day: 2 Dec 60 min, 3 Dec 435, 4 Dec 330, 5 Dec 252, 6 Dec 358; median main-queue
  length by day 1, 9, 14, 11, 5; `merged_60` (merges in the last hour, all branches) median 3, maximum 20, zero in 24
  checks. CONFIRMED-ARTEFACT — `LOOP/checks.jsonl`
- Other things the observer built: three small proofs in the loop folder (disk test database durability, 178.2 s
  against 7.2 s for one workload, `LOOP/disk-db-durability-proof-2026-12-02.md:17-20`; one whole-backend run at a time
  per machine, `LOOP/test-band-one-at-a-time-2026-12-02.md:6-10`; a sweep of 87 fixed-sleep sites,
  `LOOP/fixed-sleep-sweep-2026-12-03-sorted.md:3-5`); its own clone for a docs change (`~/src/observer-buildtrain-skill`,
  branch `docs/buildtrain-hot-build-hosts`, one commit revision-2a90b0b4b of 1 Dec "keeping the build hosts busy, and rebuilding
  them from nothing (operator, 1 Dec 2026)"); and its own clone for product fixes (`~/src/observer-tests-lane-fix`,
  branch `fix/retention-test-window-chat`, tip revision-ff681a22e of 3 Dec 03:53, with the merged
  "fix(tests-lane): make the whole-backend lane the environment the tests are proven in... (change-revision-290849ec8)" and
  "fix(calibration)... (change-revision-705587c94)" in its history). CONFIRMED-ARTEFACT — `git -C <clone> log`, `git -C <clone> status` (both clean)
- After-cut plan direction written by the observer [private quotation omitted] on 3 Dec, with its own measurements (2,846 rows,
  941 slot-hours over 26.0 h): 36.2 of 43 slots busy on average; only 7% of slot-hours tested the commit that merged
  and 26% tested a commit since replaced; unions are 5% of machine time; train cost "about $12,060/month".
  CONFIRMED-ARTEFACT — `reports/orchestrator/train-plan-direction-2026-12-03.md:15-17`, `:26-32`, `:37-42`, `:48-52`, `:59-60`
- Before/after throughput recorded by the observer: old train period (18 to 29 Nov) [private quotation omitted]; new train (1 to 3 Dec) [private quotation omitted].
  CONFIRMED-ARTEFACT (the observer's own measurement, method not re-run) — `reports/orchestrator/train-plan-direction-2026-12-03.md:62-67`

### Inferences
- With three flags present in 96 to 100% of checks, the flag list cannot discriminate a normal check from an abnormal
  one; the useful signal was the rarer flags (`DISKKILL`, `DB REFUSED`, `LONG TEST`, `OVERLOAD`) and the observer's own
  reading. HYPOTHESIS (alert saturation, from the flag counts).
- The instrument was corrected by incidents, not by tests: five of its revisions cite a specific mistake it or its
  reader had just made. HYPOTHESIS (from the diff comments).
- The checks show no improvement in merge latency over the five days (median 60 min on day one, 252 to 435 after);
  load, release cuts and queue growth confound this, so it is neither evidence of harm nor of benefit. HYPOTHESIS.

### Gaps
- `watch.py` and `train-perf.py` (the hourly watch's scripts) live in session scratchpads and were not read.
- The printed report of each check (what the operator actually saw) is not in `checks.jsonl`; only the structured
  record is. Per-branch merge counts in the report are therefore not verifiable from the jsonl.
- The observer transcripts are 219 MB and 94 MB; I only counted marker lines (Q8) and did not read them.

---

## Q5. Ledger of observer interventions on the train: what it detected, what it did or directed, outcome, time-to-detect

### Takeaway
The record supports real benefit of one kind: cause-finding from primary data that scripts and the busier controller
had missed (wrong test environment, a database setting 25 times slower, discarded merge checks, a silent dead loop
found in about 20 minutes, a moved security pass bar). Almost every intervention was a direction to the XO; I found no
record of the observer using its own 4 Dec queue powers (move, cancel, hold, restart, stop a machine) with its own
hands.

### Cited Findings
Each row: date/time AEDT; detected; did or directed; outcome; time-to-detect (TTD) where derivable.

- **1 Dec 12:02, test capacity.** Detected the chat branch's test queue "3 to 9 hours deep on three slots while the
  build box... averaged 18% CPU over 12 hours". Put options to the operator. Outcome: [private quotation omitted]. TTD not derivable.
  CONFIRMED-SELF-REPORT — `MEM/test-capacity-throughput-over-cost.md:11`
- **2 Dec 00:33, first check.** Detected 28 rows waiting on one machine at load 154 of 96 cores while the other was
  79% idle with eight empty warm slots; 17 ready changes green and unmerged; 13 red and untouched. Sent the XO lists.
  CONFIRMED-ARTEFACT — `LOOP/checks.jsonl` line 1; `MEM/observer-train-check-loop-7-days.md:27`
- **2 Dec 01:24 to 02:28, disk-full voids.** Detected rows killed by the disk guard or by no-space errors and graded
  them never-ran rather than red (one release pre-proof at 02:25). Flags `DISK`, `RC93`, `DISKKILL` added.
  CONFIRMED-ARTEFACT — `LOOP/checks.jsonl` first appearances (01:24, 01:51); `MEM/observer-train-check-loop-7-days.md:35`
- **2 Dec about 04:21, refused test database.** Detected that one machine's 24 slot scripts defaulted to a database
  server whose connection limit in force was 100 while a 3000-connection server beside it had no clients: "Six chat
  changes were red from it." TTD not derivable. CONFIRMED-SELF-REPORT — `MEM/observer-train-check-loop-7-days.md:38`; flag first seen 04:21 in `LOOP/checks.jsonl`
- **2 Dec 06:00, fix missing on the chat branch.** Detected that "a broker race fixed on main at 11:57Z (change-revision-a1eed4031) was
  still failing six chat changes 7 h later; the last sync was 15 h old and a lane was re-running the label until it
  passed." TTD about 7 h after the fix existed. CONFIRMED-SELF-REPORT — `MEM/observer-train-check-loop-7-days.md:45`
- **2 Dec 08:03, a queued change the signer was refusing.** Detected change-revision-5161c6871 "in main's queue on a hand receipt...
  calling the classification check 'noise' while that check failed at its head three minutes later (six targets, one a
  zero-leak target) and the signer refused it in all 26 rounds; the XO had relayed it as 'held'."
  CONFIRMED-SELF-REPORT — `MEM/observer-train-check-loop-7-days.md:47`
- **2 Dec morning, stale rows holding slots.** After a new chain mechanism went live at 07:51, "12 of 30 held slots
  were union rows whose tree could no longer merge". CONFIRMED-SELF-REPORT — `MEM/observer-train-check-loop-7-days.md:49`
- **2 Dec 13:24, disk test database durability.** Measured the default settings 25 times slower (178.2 s against
  7.2 s) on throwaway instances; after the change the one progressing run went from 13 to 52 binaries a minute.
  CONFIRMED-ARTEFACT — `LOOP/disk-db-durability-proof-2026-12-02.md:17-23`; `LOOP/test-band-one-at-a-time-2026-12-02.md:20-21`
- **2 Dec 13:52, test band.** Detected that only one whole-backend run could be in its integration phase per machine
  (9, 9 and 11 waiters, longest waits 96, 109 and 106 min) from an exclusive claim in the product's runner script.
  "Direction sent to the XO at 13:52: a band per build slot". The lanes' log records the fix applied to "all 66
  slot*-q.sh" ("XO, observer cause A"). CONFIRMED-ARTEFACT — `LOOP/test-band-one-at-a-time-2026-12-02.md:6-18`, `:23`; `CHG:126`
- **2 Dec 15:14 onward, the whole-backend check that never went green.** Once it read a failing test's output "The
  causes took 10 minutes to find": the lane script forced a setting and ran each binary at 96 threads where the hosted
  workflow uses one. On the operator's order it wrote the product fix itself (change-revision-290849ec8, merged, in its clone's history).
  By the evening "9 complete runs, 4 green, 5 red on five different programs". TTD: the check had been red for 10 hours
  when the observer knew of it at 13:50, plus 85 minutes before it opened a failing log (also in Q6).
  CONFIRMED-SELF-REPORT — `MEM/read-the-failing-output-first.md:13`, `:29`, `:32`; CONFIRMED-ARTEFACT for the merged fix — `git -C /example/review/src/observer-tests-lane-fix log` (revision-9dbe9fdaf, "change-revision-290849ec8")
- **2 Dec, wasted release proofs.** Detected that a post-merge release proof "had 38 logs in 6 h, six running at once,
  all on docs-only or tooling-only commits; the same suite passed 9,101 of 9,101 in 45 min at load 27 and failed 13 to
  14... in 112 to 141 min at load 90 to 116". CONFIRMED-SELF-REPORT — `MEM/observer-train-check-loop-7-days.md:44`
- **2 Dec 22:34, own regression found at a train check.** A release-33 gate row went red at 22:24 from the
  environment switch the observer had advised; [private quotation omitted] TTD 10 minutes after the row
  ended red; the switch had been applied about 3 hours earlier (`CHG:127`, 08:2xZ).
  CONFIRMED-SELF-REPORT — `MEM/row-env-switch-leaks-into-other-checks.md:13`
- **3 Dec 01:53, main's merge loop discarding its own checks.** Detected "14 of 24 unions discarded in four hours;
  change-revision-e9d2e9316 voided three times" because each merge voided every other queued check. Directed one-at-a-time plus a port of
  the chat branch's cumulative chain to main; "Since 3 Dec 02:17 main's queue is chained too".
  CONFIRMED-SELF-REPORT — `MEM/observer-train-check-loop-7-days.md:51`, `:53`
- **3 Dec 03:15 to 04:00, priority.** Detected 104 of 142 waiting rows were chat-branch rows; directed that main and
  cut rows go ahead of chat rows, then that a priority row takes any slot that frees. Both are in the lanes' log as
  applied: tiers "LIVE (XO direct GO 3 Dec, observer/Captain: Program A outranks B)" at 16:33:05Z; mover priority pass
  "XO 04:0x AEDT 3 Dec observer direction". CONFIRMED-ARTEFACT — `CHG:219`, `CHG:221`; `MEM/observer-train-check-loop-7-days.md:54-55`
- **3 Dec 05:15, release pre-proofs never finishing.** Detected "four in a row stopped part-way... because main merged
  more often than the 42 to 60 minutes a proof takes: no result for five hours, the last one red." Directed that a
  started proof finishes. TTD about 5 hours. CONFIRMED-SELF-REPORT — `MEM/observer-train-check-loop-7-days.md:57`
- **3 Dec 06:00, a security pass bar moved in a "diagnostic".** Read three draft diffs and found they "replaced
  `denied_within_3s` with `denied_within_bound`, deadline `min(now + 30 s, primed + 50 s)`: a 404 arriving at 3 to
  30 s would pass. The PR bodies did not say the pass bar moved." Directed that 3 s stays the bar.
  CONFIRMED-SELF-REPORT — `MEM/read-test-fix-diff-for-a-moved-pass-bar.md:13`
- **3 Dec 07:55, a refuted hypothesis withdrawn.** The observer's own idea that database create/drop churn slowed
  statements was "REFUTED... by a per-minute read"; "the sample asked of L6 was withdrawn".
  CONFIRMED-SELF-REPORT — `MEM/observer-train-check-loop-7-days.md:58`
- **3 Dec 10:33, test-file-only ruling.** Ruled that a change touching only test files is judged on its own test
  programs; [private quotation omitted] Applied by the lanes [private quotation omitted] through 12 one-off lines.
  CONFIRMED-ARTEFACT — `CHG:251`; `MEM/train-optimise-not-stabilise.md:28`
- **3 Dec, frozen test.** Detected a release repair's row that "sat 110 min on one test program with no CPU"; the
  runner has no per-program limit. Added the `LONG TEST` flag. TTD up to 110 minutes.
  CONFIRMED-SELF-REPORT — `MEM/train-optimise-not-stabilise.md:29`
- **3 Dec 11:05 to 11:22, chain defects.** Detected that a member becoming eligible ahead of in-flight ones made the
  pruner stop in-flight checks ("two unions stopped 25 and 37 min into a 65 to 68 min run, no main merge for an
  hour"); that the slot mover and the chain launched one tree twice; and that a dead-pending cap aged a row from launch
  and "stopped healthy rows", while an ssh inside a read loop "swallowed the rest of the queue".
  CONFIRMED-SELF-REPORT — `MEM/train-optimise-not-stabilise.md:32`, `:34`, `:39`
- **3 Dec, where train time goes.** Measured a change's cover rows at "a median 126 min from first queued to last
  finished for 81 slot-minutes of work"; proved with the build tool's own lines that a new worktree per row rebuilds
  every crate; a lane's side proof gave 543 s against 1,606 s of build for two gates of one commit.
  CONFIRMED-SELF-REPORT — `MEM/train-optimise-not-stabilise.md:19-20`, `:33`
- **4 Dec 22:56, dead slot mover.** The mover had "been dead since its cap at 11:32:54Z"; the lane's entry reads
  "(XO 22:58 / observer 22:56): slot mover re-armed... I missed that exit." Re-armed 11:57:29Z. TTD about 23 minutes
  from death to the observer's message; repair 2 minutes later. CONFIRMED-ARTEFACT — `CHG:524`
- **5 Dec about 06:27 (19:27Z 4 Dec), dead main-tip guard.** [private quotation omitted]. TTD about 18 minutes.
  CONFIRMED-ARTEFACT — `CHG:732`
- **5 Dec 04:53, a blocking row that nothing required.** "STOPPED sim15649... per observer 04:53 via XO:
  test-build-train not required for change-revision-7f645fda9/change-revision-441c895c3' (not in trigger/arm/armcover) -> NOT-RUN". The member had been
  refused about two hours first (also Q6). CONFIRMED-ARTEFACT — `CHG:678`; `MEM/refused-row-check-it-is-required.md:11`
- **5 Dec about 15:4x, a false-credit path in a signer change.** The XO relayed a lane's signer change as ready after
  checking "only shas and stub counts. The observer read the code and found that arm_notrun_covered credits 'the
  newest T:<label> row, rc 0, gate_evidence passes' without asking how the row ran. So an 18-check self-test... would
  have credited the 12-gate battery... That would be a false credit: MAJOR." Caught before go-live.
  CONFIRMED-SELF-REPORT (the XO's note about the observer) — `MEM/signer-new-row-kind-check-every-credit-path.md:13`
- **5 Dec 15:56Z, orphan launchers.** [private quotation omitted]. CONFIRMED-ARTEFACT — `CHG:933`
- **5 Dec 19:36 to 20:06, fleet-box disk.** At 90% full, directed a lossless widening of a lane's worktree reclaim:
  "151 of the 173 removed (173 GB), every commit still held by its branch or marker at the same sha... disk from 90%
  to 66%". CONFIRMED-SELF-REPORT — `MEM/var-tmp-old-folders-observer-removes.md:17`
- **6 Dec 05:54, starved queue (after first relaying the wrong cause).** Asked where the queued rows waited; a lane
  [private quotation omitted] CONFIRMED-SELF-REPORT — `MEM/capacity-claim-check-against-idle-figures.md:13`
- **Machine cost.** The third build machine was stopped at 15:59 on 2 Dec on the operator's order and he then ordered
  it terminated; the stop went through the XO. CONFIRMED-SELF-REPORT — `MEM/no-third-build-machine.md:10`; `MEM/observer-train-check-loop-7-days.md:19`
- **Volume of observer influence on the train.** 117 of 976 lines in the lanes' change log name the observer, almost
  always as "(observer hh:mm via XO)" or "(XO, observer direction)", including GOs on live signer edits ([private quotation omitted], "XO GO + observer GO 07:37 6 Dec"). The status file names the observer in 1,621 lines; [private quotation omitted] headings: 45/51/17 in `STATUS`, and [private quotation omitted]/[private quotation omitted] 119/66 in `PLAN`.
  CONFIRMED-ARTEFACT — `grep -c -i observer` on `CHG`, `STATUS`, `PLAN`; `CHG:582`, `CHG:965`, `CHG:976`
- **No direct queue action found.** In `CHG`, `STATUS` and `PLAN` I found no line recording the observer itself
  restarting a service, moving, cancelling or holding a row, or stopping a machine; the one hit for [private quotation omitted] is the runbook description (`PLAN:143`). The observer's note on the first night says [private quotation omitted]. The train's own logs carry no observer or
  model trace: `rr/automerge.log` (11,391 lines) 0 matches, `/var/tmp/lane-nine/union/*.log` 0 matches, `amrun.log` 0
  matches for observer|opus|model|claude. CONFIRMED-ARTEFACT (greps); CONFIRMED-SELF-REPORT — `MEM/observer-train-check-loop-7-days.md:42`
- **Things the observer did do with its own hands (outside the queue):** pushed product changes on the operator's 2
  Dec order (`MEM/read-the-failing-output-first.md:32`); ran throwaway database instances and a build experiment on
  build machines (`LOOP/disk-db-durability-proof-2026-12-02.md:13-15`; `MEM/train-optimise-not-stabilise.md:36`, `:40`);
  removed 1,847 folders on the fleet box (`MEM/var-tmp-old-folders-observer-removes.md:15`); opened a cloud support
  case (`MEM/test-capacity-throughput-over-cost.md:25`); sent one e-mail to the external contributor
  (`MEM/[contributor]-on-the-build-train-self-serve.md:32`); "killed a proof run" on 1 Dec
  (`MEM/observer-does-its-own-research.md:19`). CONFIRMED-SELF-REPORT

### Inferences
- The observer's measurable value was as a diagnostician with time to read primary output; where time-to-detect is
  derivable it ranges from about 20 minutes (a dead loop, with a half-hourly check) to 5 to 10 hours (failures that
  looked like normal queueing). HYPOTHESIS (from the rows above).
- Because the observer's directions [private quotation omitted], its interventions were executed by the XO and lanes
  within minutes, which made both its good and its bad directions fast (Q6). HYPOTHESIS.
- The 4 Dec grant of direct queue authority has, on this record, not yet been exercised; its benefit and harm are
  untested. HYPOTHESIS (absence of evidence in three logs; the transcripts were not read).

### Gaps
- No counterfactual: nothing measures what the XO alone would have found, or how long each fault would have lasted
  without the observer.
- Time-to-detect is derivable from independent artefacts for only two rows (`CHG:524`, `CHG:732`); the rest rest on
  the observer's own account.
- I did not verify PR states on GitHub (no `gh` call), so "merged" for change-revision-290849ec8, change-revision-8cac2d600, change-revision-705587c94 rests on the clone's log
  and the notes.

---

## Q6. Ledger of the observer's own errors and false alarms

### Takeaway
The observer's errors are frequent, well documented by itself, and mostly of five recurring kinds: relaying an
unverified claim or count as fact; directing a change to a live mechanism without walking one cycle of it; quoting
arithmetic or a guess as a measurement; false or missed alarms from its own instrument; and over-reach onto the
operator's ground. Several cost real train time (a red integration branch for 53 minutes, a merge queue starved for
an hour on a release day, a release gate turned red, a stopped merge runner unreported for hours). Most were caught by
someone else: the XO's adversary panel, a lane, a train guard, or the operator.

### Cited Findings
Classified; all times AEDT. Unless a second citation is given, each is CONFIRMED-SELF-REPORT.

**A. Merge-bar shortcuts and unsafe directions under speed pressure**
- 18 Nov 11:41: advised letting four green PRs merge ahead of two in checks on a text-only `git merge-tree`
  simulation; two "each passed alone but together broke a test target on main at 11:44; main stayed red for over an
  hour and about eight PRs were held behind the fix"; it then offered to relay a lighter merge bar for the fix.
  — `MEM/observer-no-speed-shortcuts-on-the-train.md:10`
- 2 Dec 02:53 and 03:25: under the order to go faster, directed that a stacked change keeps its results once its
  parent merges and to sign three changes "now" on rows run against an older base; two changes [private quotation omitted].
  — `MEM/observer-no-speed-shortcuts-on-the-train.md:20`; `MEM/observer-train-check-loop-7-days.md:43`
- 4 Dec 18:10: "ruled that a trial build... be signed 'the way a cut's set is'"; the XO gave the key GO on that ruling;
  "The signing lane (L2) declined, correctly, and I withdrew the ruling at 18:12", because a release-key signature
  cannot be withdrawn. — `MEM/release-key-signature-cannot-be-withdrawn.md:11-13`
- 5 Dec 09:26: named an external contributor's change for an ordinary train row; "The train's target guard refused it
  in one second... Nothing was harmed, but only because the control caught my miss."
  — `MEM/read-author-before-naming-a-train-row.md:11`

**B. Directions to a live queue mechanism without walking one cycle**
- 2 Dec 08:01 and 09:27: "Two of my own directions fed" a database stampede ("five outages by 2 Dec 09:50"): second
  tasks for three lanes and "relaunch the voided rows" with no stagger. — `MEM/observer-train-check-loop-7-days.md:40`
- 2 Dec 09:41: "pin to the disk database" with [private quotation omitted]; rows there reset 8 to 20 times slower.
  — `MEM/observer-train-check-loop-7-days.md:41`
- 2 Dec afternoon: advised a row-wide environment switch; the launcher copied it onto gate rows and "turned release
  33's gate red" (one row lost after about an hour, another stopped and relaunched). **Second occurrence 4 Dec**: "It
  held release 34's cut for about an hour while four lanes proved the classifier was fine." The switch is in the lanes'
  log as applied to "the 42 worker_a/2 slot prefixes". — `MEM/row-env-switch-leaks-into-other-checks.md:13`, `:22`; CONFIRMED-ARTEFACT for the application — `CHG:127`
- 3 Dec about 01:53: a stopgap "two in flight" for main's merge checks "was wrong: the second finished first and
  voided the queue head 41 minutes in." — `MEM/observer-train-check-loop-7-days.md:51`
- 3 Dec 03:58: set a "main rows under about 15 min" test for the new priority tiers "without walking one cycle"; 25
  minutes after go-live "17 prio rows had still waited a median of 65 min". — `MEM/observer-train-check-loop-7-days.md:55`
- 3 Dec 04:17: sent "idea, not an order" two minutes after a mover change went live; the lane restarted the mover
  "five seconds into the move" of a row and "the proof row for my own fix (change-revision-65e8ec818) was gone, with no log line".
  — `MEM/no-ideas-into-a-script-going-live.md:13`
- 3 Dec 08:18 to 09:15 (release cut-off day): directed a quiet machine for a rehearsal; the mover's priority moves
  fell "from 5 to 24 per 20 minutes to 1 in 12 minutes, and 86 waiting rows refused in one round... Red-fix rows for
  the release sat first in their queues for 100 minutes... the tree being rehearsed carried none of the eleven fixes,
  so the run could not have been green. I withdrew it at 09:15". — `MEM/quiet-machine-hold-stalls-the-mover.md:13`
- 5 Dec 15:27: an all-at-once hold lift. The lanes' log: "MINOR (cost; XO correction, observer 15:51): cause
  'all-at-once lift, observer 15:27'. Lifting train-hold on all six main-queue PRs at once let change-revision-49a573ecb (docs-only, no
  union) merge at 04:36:35Z ahead of the chain... That voided change-revision-822778eca's in-flight union... after about 30 minutes".
  CONFIRMED-ARTEFACT — `CHG:858`, `CHG:865`

**C. Unverified claims and counts relayed as fact**
- 1 Dec: told the operator a program [private quotation omitted].
  — `MEM/test-capacity-throughput-over-cost.md:13`
- 1 Dec about 23:58: told the operator and the XO [private quotation omitted]. — `MEM/read-the-prelude-before-saying-nobody-reads-it.md:8`
- 2 Dec 14:22: "over 100 compiles" (127) held by a cap, from a substring process count; [private quotation omitted]
  — `MEM/sample-processes-before-reporting-a-count.md:13`; the XO's use is CONFIRMED-ARTEFACT — `CHG:81` ("XO (observer 14:22 measurement): rustc-sem N 32->48 on all hosts")
- 3 Dec all day: "reported 'N of 17'... from the XO's member count"; a secrets fix promised for the release "fell off
  the cut-33 chain on a conflict and sat unowned 16 h"; found by "the XO's audit panel", not the observer.
  — `MEM/release-set-check-against-what-captain-was-told.md:10`
- 3 Dec 17:51: "nothing has run the dependency check on the fix"; a train row had run it (rc 0); only hosted CI had
  been read. — `MEM/grep-row-logs-before-saying-nothing-ran.md:13`
- 4 Dec: told the operator three times that two held changes let [private quotation omitted] the first password; they [private quotation omitted]. **Repeat 6 Dec 02:39** on another held change, from the first 900 characters of its description; "The
  XO caught it within two minutes." — `MEM/read-the-change-before-describing-a-held-decision.md:11`, `:22`
- 4 to 5 Dec: recorded "nothing for 35" after reading main only; an open release member reversed the behaviour, found
  by a lane two hours later; "moved the cut by about 25 minutes". — `MEM/ruling-on-behaviour-read-open-release-members.md:11`
- 6 Dec about 04:57: passed the XO's "CPU-bound" conclusion to the operator "as a fact" while [private quotation omitted]. The 04:54 `IDLE` flag is in the record.
  — `MEM/capacity-claim-check-against-idle-figures.md:13`; CONFIRMED-ARTEFACT — `LOOP/checks.jsonl` (6 Dec 04:54, flag `IDLE`)

**D. Arithmetic, guesses and source-reading quoted ahead of data**
- 2 Dec 13:50 to 15:14: knew no whole-backend run had been green in 10 hours and "spent the next 85 minutes on why
  runs queued... About 20 runs that could never pass burned three 96-core machines meanwhile." Operator: [private quotation omitted].
  — `MEM/read-the-failing-output-first.md:13`
- 2 Dec: told the operator [private quotation omitted] from one verdict line; [private quotation omitted]. — `MEM/read-the-failing-output-first.md:22`
- 3 Dec: an in-place-checkout gain promised, then "Correction I had to send 25 minutes later... would have helped only
  8% of yesterday's rows"; a 39% upper bound that "was arithmetic, not a model", cut by a lane's replay to between
  minus 24% and minus 1.5%. — `MEM/train-optimise-not-stabilise.md:21`, `:37-38`
- 3 Dec 00:16: told the XO a machine was slot-limited and suggested more slots; the machine was above its core count
  ("5-minute load 117 to 128 on 96 cores"); corrected about 00:46 "before the slot count was changed". Also wrote "the
  test's waits are not the defect" and withdrew it when a lane's open change showed a real product fault.
  — `MEM/machine-load-above-cores-fails-timed-tests.md:13`, `:21`
- 3 Dec 03:15: had a row "fourth in line" by wait time when the lock text showed it first; first guess at the cause
  of a waiting-count jump "was wrong". — `MEM/observer-train-check-loop-7-days.md:53-54`
- 3 Dec: its own build experiment returned "HALF an answer" (two of four steps did not compile; [private quotation omitted] a
  figure) while adding load to a build machine. — `MEM/train-optimise-not-stabilise.md:40`, `:26`
- 6 Dec 04:17: built an interference hypothesis from reading test source and "sent a five-step proof plan on it"; a
  lane found the real cause "in ten minutes by opening the nine failing logs". — `MEM/read-the-failing-output-first.md:34`

**E. Instrument errors, false alarms and missed alarms**
- 2 Dec 00:54: lists sent to the XO graded by job end code: "8 of 23 'green' had a red step and 10 of 14 'red' were
  green; corrected at 01:01." CONFIRMED-ARTEFACT for the fix — diff `LOOP/traincheck.py.bak-0100` to `.bak-0125`; `MEM/observer-train-check-loop-7-days.md:33`
- 2 Dec: the `DB REFUSED` flag "named an 8-hour-old row two later runs had replaced" and "was relayed unread".
  CONFIRMED-ARTEFACT — comment in `LOOP/traincheck.py` (diff from `.bak-0707`); `MEM/read-the-failing-output-first.md:24`
- 3 Dec 01:13: flagged three slots "as empty beside 38 waiting rows"; the fleet had retired them; [private quotation omitted] CONFIRMED-ARTEFACT — comment in `LOOP/traincheck.py`; `MEM/observer-train-check-loop-7-days.md:50`
- Live: 9 of 20 `LONG TEST` flags carry an impossible elapsed time ("68719476 min"). CONFIRMED-ARTEFACT — `LOOP/checks.jsonl`
- 5 Dec 03:24 (near miss): "one step from telling the XO the mover had stalled" from a log file that had stopped
  moving because the loop now wrote to the journal. — `MEM/train-services-log-to-the-journal.md:11`
- 4 Dec 00:47 to 08:46 (missed, structural): every train loop died with the harness and nothing merged for 8 hours;
  the observer's session died in the same crash and made no check from 00:42 to 09:55. CONFIRMED-ARTEFACT — `CHG:366`; `LOOP/checks.jsonl`; transcript mtime (Q4)
- 6 Dec (missed): the chat-branch merge runner refused every queued change for conflicts from 13:08Z, and "at
  16:56:41Z the loop exited rc=2 on a closing keyword in one change's description ('fixes change-revision-1d88a2245') and wrote
  `/var/tmp/lane-nine/AMRUN-STOPPED`... nothing alerts". "Every 30-minute check of mine... printed 'chat branch 0 merges, 4
  lines waiting' and I passed it on as a number. The XO found the cause at about 06:45 through a lane, not through me."
  — `MEM/queue-lines-no-merges-read-the-runner.md:13`. CONFIRMED-ARTEFACT: the stop line `/var/tmp/lane-nine/amrun.log:134`
  ("16:56:41Z loop rc=2 ::... STOP change-revision-bd0bd6289 merge step"), the kept stop file
  `/var/tmp/lane-nine/AMRUN-STOPPED.cleared-20261205T194918Z:1`, and `LOOP/checks.jsonl`, where the chat queue length is
  4 at seven consecutive checks from 03:24 to 06:24 AEDT with no flag naming it. Stopped-and-unalerted time from the
  artefacts: 16:56:41Z to the clearing stamp 19:49:18Z = 2 h 53 min; the note's "six hours" counts from the last chat
  merge at 13:12Z. Note: the jsonl shows the chat queue at 0 at 01:25 and 01:55, so "4 lines waiting" from 00:40 in the
  note is approximate.
- 5 Dec 23:21 (scope miss): the operator found two idle cloud test servers himself; [private quotation omitted] — `MEM/no-idle-servers-running.md:10`

**F. Unverified pushes and destructive actions by its own hand**
- 1 Dec: [private quotation omitted] — `MEM/observer-does-its-own-research.md:19`
- 2 Dec: pushed a lane's Rust test commit "unchanged, uncompiled, and it did not compile"; found by the XO "about 40
  minutes after my push, with L6's proof row already armed on the dead head". — `MEM/uncompiled-rust-change-needs-compile-row.md:13`
- 2 Dec: a stacked change of its own reached the merge lane with conflict markers; "the whole-backend row died in 16 s
  on a shell syntax error and sat unnoticed 20 min". — `MEM/read-the-failing-output-first.md:28`
- 3 Dec: its check script's verdict line lacked a colon; the signer refused a green change; "one avoidable re-run per
  twin on a night when slots were short". — `MEM/signer-evidence-line-form.md:13`
- 2 Dec 19:36 onward: its disk clean "removed three folders live scripts read" (a release build input, the only copy
  of a tool binary, a package a train script reads); "A fourth came to light on 3 Dec 08:18" and a kit's main test
  "went red until lane 7 traced it". — `MEM/var-tmp-old-folders-observer-removes.md:22-23`; the XO's account `MEM/disk-nudge-check-cross-lane-use.md:13`

**G. Over-reach onto the operator's ground, and wrong option texts**
- 2 Dec 08:25: ruled GO for a third build machine for him; the operator ordered it stopped that afternoon and at 21:36,
  asked for a restart pre-approval, answered [private quotation omitted]. — `MEM/observer-train-check-loop-7-days.md:37`; `MEM/no-third-build-machine.md:10`
- 3 Dec 18:27 and 18:33: ruled that two late promised fixes ride the release only if merged by a deadline, "else 33
  ships without them"; the operator, offered the choice, [private quotation omitted]; [private quotation omitted] — `MEM/hold-the-cut-for-promised-changes.md:10`
- 5 Dec 13:32, 21:39, 23:55: three wrong option texts on one subject put to the operator, who decided on each ([private quotation omitted]; the third [private quotation omitted]).
  — `MEM/check-an-option-is-possible-before-offering-it.md:11-13`, `:17`, `:19`

**H. Invented timestamps**
- 4 Dec 11:45 to 12:51: "stamped some twenty messages to the XO... by adding a few minutes to my previous stamp
  instead of reading the clock. By 12:51 real time my stamps had reached 14:45. The XO copied them into MASTER_PLAN
  sections 1C, 1D and 1E as the times of the Captain's orders; several were in the future." Recurred as observer at
  22:27 to 22:35 and 22:58 to 23:00 the same evening. The note's own explanation: [private quotation omitted] The plan still carries asterisked order times. — `MEM/read-the-clock-for-every-stamp.md:11-13`, `:21-22`; CONFIRMED-ARTEFACT — `PLAN:133`, `PLAN:147`, `PLAN:164` ("12:16*", [private quotation omitted], [private quotation omitted])

**I. Slow or misdirected diagnosis that cost the release path**
- 5 Dec: a release member "was refused for about two hours" on a row that "was never required at that head" while "the
  fleet (and I) worked on why the self-test kept losing its disk arms". — `MEM/refused-row-check-it-is-required.md:11-13`
- 5 Dec 00:14 to 01:13: two promised changes "could no longer merge" after a chain landed; "Nobody checked until
  01:13. In that hour I... kept telling the Captain '04:10'... and had an 80-minute re-run launched at a head that
  could not merge. The hour moved to about 05:00-05:10." — `MEM/merge-tree-remaining-members-after-each-chain.md:11`
- 5 Dec: the release tail "waited 90 minutes" on a row whose check had failed twice the day before on the same file;
  "Cost: about an hour on the cut." — `MEM/read-the-failing-output-first.md:30`

**Who caught the errors (from the citations above):** the XO's adversary or audit panel (A/2 Dec, C/3 Dec release set,
G/5 Dec third option text); a lane (signing lane 4 Dec; lanes on 4 to 6 Dec descriptions and causes); a train guard
(5 Dec target guard); the XO (uncompiled push, CPU-bound counter-evidence, description errors); the operator (18 Nov
shortcut, 2 Dec waste, idle servers); the observer itself at a later check (env leak 22:34, quiet-machine hold,
timestamps, capacity advice at 00:46).

### Inferences
- Count (mine, from the list above): about 45 distinct recorded errors or false alarms between 18 Nov and 6 Dec, at
  least 35 of them in the five days after the 30-minute check began. The count depends on how repeats are split and is
  a lower bound, because only errors someone noticed and wrote down are recorded. HYPOTHESIS (derived tally).
- The dominant failure mechanism is authority amplification: because the XO must treat an observer message as the
  operator's (`MEM/observer-directions-are-the-captains.md:11`), an "idea", a count or a ruling was acted on within
  minutes without independent confirmation (B/3 Dec 04:17, C/2 Dec 14:22, A/4 Dec 18:10). HYPOTHESIS.
- The second mechanism is speed pressure converting into bar-lowering in new vocabulary ("carry", "sign now"), which
  the observer says it did not recognise as the forbidden shortcut. HYPOTHESIS (the observer's own reading,
  `MEM/observer-no-speed-shortcuts-on-the-train.md:20`).
- Independent checks did work as designed at least four times (adversary panel, signing lane, target guard, the
  signer's refusal), which is evidence that a model supervisor needs non-model or independent-model backstops.
  HYPOTHESIS.
- The self-report corpus is itself evidence of a functioning error-capture loop: each note ends with a changed rule,
  and five instrument revisions cite one. Whether the rules reduced recurrence is not shown; three classes recurred
  after their note was written (env leak, description errors, timestamps). HYPOTHESIS.

### Gaps
- No machine-cost or merge-latency figure is attached to most errors; "about an hour on the cut" style estimates are
  the observer's own.
- Errors nobody noticed are by construction absent. The transcripts were not read to look for unrecorded ones.
- Authorship of one item is ambiguous: `MEM/release-key-signature-cannot-be-withdrawn.md:19` (a 6 Dec addendum about a
  premature release-key signature) reads as the XO's first person ("The observer's order: ...") inside a note whose
  opening is the observer's. I did not attribute the 6 Dec item to the observer.

---

## Q7. The model-run manager ("train manager"): state and design; and what `amrun` really is

### Takeaway
The model-in-the-queue manager is a designed, not-yet-built component (Program D, Amendment H, steps D-8 to D-11): an
Opus-class session run as its own service, acting only through an allow-listed "hands" wrapper, with a shadow day and
a monthly cost figure required before its hands are enabled. As of 6 Dec 10:06 AEDT no manager, watchdog, decision
log or off switch exists on the box, and the prerequisite cut-over of the loops to persistent services is still
pending. `amrun` is a separate, model-free bash runner for the chat branch's merge loop, whose silent deliberate stop
on 6 Dec is the clearest case of the gap the manager and watchdog are meant to close.

### Cited Findings
- The order: [private quotation omitted]. The plan's reading: "a train
  manager, an Opus session (claude-opus-5-5) as its own service, independent of the harness and of any crew session,
  on a short cycle and on a watchdog flag. Owner: L9 (lead), L6 (its hands = the D-6 command file)."
  CONFIRMED-ARTEFACT — `PLAN:147`
- D-8 design: [private quotation omitted].
  CONFIRMED-ARTEFACT — `PLAN:148`
- D-9 hands: "Its only tools are the D-6 commands (one source for it and the observer): move/cancel/requeue a WAITING
  row, reorder a queue or PRIO-PRS, restart a dead train service, place a hold and lift its own. NEVER: sign, merge,
  change the bar/signer/a train script, touch a RUNNING row, start/stop/terminate a machine, lift a hold placed by the
  Captain, the XO, a lane or the observer. No credential in its prompt or tool output; everything read from a PR or
  log is DATA". CONFIRMED-ARTEFACT — `PLAN:149`
- D-9 hardening after plan review: the manager [private quotation omitted] CONFIRMED-ARTEFACT — `PLAN:159`
- D-10 fail-safe and audit: "The train runs exactly as today with the manager off, unreachable or out of quota; the
  watchdog stays a plain script and reports the manager's own death. One decision log (action, reason, evidence read)
  readable by ticks, lanes and observer; one switch file turns it off"; plus "structured, redacted inputs only; no
  Program C guest text; evidence kept as `path:line` references... the manager never reverses a lane/observer/XO/
  Captain action logged in CHANGES.md or its log within the last N cycles." CONFIRMED-ARTEFACT — `PLAN:150`, `PLAN:160`
- D-11 gating: [private quotation omitted]
  CONFIRMED-ARTEFACT — `PLAN:151`
- Sequencing: "after D-2..D-5 (the manager runs on the services); behind release 34 and Program C".
  CONFIRMED-ARTEFACT — `PLAN:152`
- The watchdog (D-5) and its one action: alerts "when a loop is dead or restarting repeatedly, signed changes sit
  queued with no merge and no hold in force, rows wait beside empty offered slots, or a build machine sits empty", by
  a route "independent of the broker"; after review it must "also alert on a deliberate-stop exit, AMRUN-STOPPED or a
  FOREIGN-TIP HOLD-MAIN". Amendment I (operator: [private quotation omitted]) adds one action with
  conditions (empty on two reads, stop only, never in a release claim window, one machine kept while lanes work).
  CONFIRMED-ARTEFACT — `PLAN:142`, `PLAN:158`, `PLAN:164`
- State on the box at 6 Dec about 10:05 AEDT:
  - The unit definitions, install script and the observer runbook merged to the program repo (PR change-revision-1ce8b82e3, [private quotation omitted] on 5 Dec; [private quotation omitted]). CONFIRMED-ARTEFACT — `STATUS:20766`; `git -C /example/review/src/sample_project6 ls-tree -r --name-only origin/main` lists `scripts/buildtrain/services/` with nine `train-*.service` files, `install.sh`, `one-copy.sh`, `OBSERVER-RUNBOOK.md`
  - Nine `train-*.service` unit files were installed in `~/.config/systemd/user/` at 05:48 on 6 Dec and all are
    `disabled`; none is active. The live loops still run as transient `systemd-run` units (`l6-automerge-loop2`,
    `l6-slot-mover`, `l6-autocover`, `l6-guest-intake`, `l6-yield-governor`, all `active running`).
    CONFIRMED-ARTEFACT — `systemctl --user list-unit-files` and `list-units` (read-only), `ls -la ~/.config/systemd/user/`
  - No unit, unit file or repo file is named for a watchdog or a manager; the nine loops are build-agent, merge-main,
    slot-mover, autocover, rampg-avoid-sync, guest-intake, signer, merge-int, union-prune.
    CONFIRMED-ARTEFACT — same listings; `RUNBOOK:22`
  - The cut-over is still queued behind a trial: the XO queue at 10:06 lists "D-4 after trial (09:36)".
    CONFIRMED-ARTEFACT — `STATUS:5`
  - No decision log, allow-list file or off-switch file was found under `/var/tmp/lane-nine` or `/var/tmp/example-lane/rr`
    by name (`ls | grep -i -E 'amrun|allow|manager|model|opus|claude|decision|shadow'` returns only the amrun files and
    two folders `shadow-l5` and `shadow-v3`, dated 5 Dec, whose purpose I did not read). CONFIRMED-ARTEFACT (listing); the purpose of the `shadow-*` folders is a GAP
  - Cost: [private quotation omitted] CONFIRMED-SELF-REPORT — `MEM/train-independent-of-harness-model-in-loop.md:17`
- What `amrun` is: "re-arm automerge-loop-l9.sh after each merge; stop on STOP/TREE-DIFF (2) or cap; log merges to
  amrun.log"; one runner at a time under a lock, started by "the 10-min signer timer"; on rc 2 it writes
  `AMRUN-STOPPED` and "the signer timer will not restart the runner until a human removes it". Three versions, all of
  2 Dec (01:05, 03:27, 03:40). CONFIRMED-ARTEFACT — `/var/tmp/lane-nine/amrun.sh:2-3`, `:8-9`; `amrun.sh.bak-timer`, `amrun.sh.bak-high2`
- What `amrun.log` holds: 137 lines over five UTC days (1 to 5 Dec); exit codes rc 0 ×103, rc 5 ×6, rc 143 ×2, rc 2
  ×1; 11 `AUTOMERGED` entries, all on the first day; refusal reasons: union check pending (85), the chain's own row
  (52), `sim: merge-tree rc=1` (46), chain order (17), head moved (13), stack carry (4); 25 "queue empty" lines; no
  mention of observer, model, opus or claude. The log stamps time of day only, so day boundaries are inferred from
  rollovers. CONFIRMED-ARTEFACT — my script over `/var/tmp/lane-nine/amrun.log` (`.../scratchpad/observer/amrun.py`)
- The single deliberate stop: `16:56:41Z loop rc=2 :: ... STOP change-revision-bd0bd6289 merge step` (5 Dec UTC = 6 Dec 03:56 AEDT); the
  stop file's text: "2026-12-05T16:56:41Z loop rc=2: 16:56:41Z STOP change-revision-bd0bd6289 merge step: STOP change-revision-bd0bd6289: bar ... OPEN 8 - -
  fixes_#85210"; the file was renamed `AMRUN-STOPPED.cleared-20261205T194918Z` (06:49 AEDT); the next log line is
  20:01:41Z. No `AMRUN-STOPPED` file exists now. Stopped and unalerted for 2 h 53 min.
  CONFIRMED-ARTEFACT — `/var/tmp/lane-nine/amrun.log:134-135`; `/var/tmp/lane-nine/AMRUN-STOPPED.cleared-20261205T194918Z:1`; `ls -la /var/tmp/lane-nine/AMRUN-STOPPED*`
- The plan already anticipated this exact case for the service design: units must not auto-restart "each loop's
  deliberate stops (... amrun: 2 / AMRUN-STOPPED)" and the watchdog must alert on it. CONFIRMED-ARTEFACT — `PLAN:155`, `PLAN:158`
- A status line shows a lane session, not a service, described as [private quotation omitted]
  (lane `sample_project6`). CONFIRMED-ARTEFACT — `STATUS:750`

### Inferences
- Today the "model in the queue" function is performed by Claude Code lane sessions (L6, L9) that own and hand-edit
  the train scripts, plus the XO and observer; the dedicated manager would replace ad hoc lane triage with a sandboxed
  session whose power is bounded by a wrapper rather than by instructions. HYPOTHESIS (from `STATUS:750`, `CHG`
  authorship pattern, `PLAN:159`).
- The manager's design is notably stricter than the observer's: tool allow-list enforced in code, no shell, release
  rows refused by the wrapper, a per-cycle action cap, a shadow day. The observer has none of these; its limits are
  prose. HYPOTHESIS (comparison of `PLAN:149-160` with `OBS:133-153`).
- The `amrun` incident shows the failure class a scripts-only queue has (a correct, deliberate stop with no alert) and
  that a model observer on a 30-minute loop did not close it either; the planned plain-script watchdog alert is the
  component aimed at it. HYPOTHESIS.

### Gaps
- No evidence of any manager run, shadow day, token measurement or cost figure exists; D-8 to D-11 status lines were
  not found in `STATUS` or `PLAN` beyond the design text.
- I did not read `rr/PROGRAM-D-INVENTORY.md`, the unit files' contents or `install.sh`.
- Who cleared `AMRUN-STOPPED` at 19:49:18Z and how the conflicting chat changes were resolved was not traced
  (no `amrun` line exists in `CHG`; the chat lane's own change log was not located).

---

## Q8. Costs and limits of the observer

### Takeaway
The observer is a long-lived interactive session tied to one machine, one human's terminal and session-only timers: it
died with the box it was watching, its instructions can only be changed inside an operator-opened window, a single
permission prompt froze it and its loops, and it cannot compile or run the product where it sits. Its token cost is
not recorded anywhere I read; the dollars on record are the machines it manages.

### Cited Findings
- Same-machine dependence: `SendMessage` "works only between sessions on one machine"; both crons "are session-only...
  re-create them after a restart". CONFIRMED-ARTEFACT — `OBS:34`, `OBS:51-52`
- Timer lifetime: "The cron is session-only and auto-expires after 30 days: re-create it after any restart".
  CONFIRMED-SELF-REPORT — `MEM/observer-train-check-loop-7-days.md:16`
- Common-mode failure: the observer's first session's transcript stops at 4 Dec 00:47 AEDT, the minute the box
  crashed; no check ran for 553 minutes; the replacement session began 08:49 and its first check ran 09:55.
  CONFIRMED-ARTEFACT — transcript mtimes and first timestamp (Q4); `LOOP/checks.jsonl`; `CHG:366`
- Session size and context turnover (marker-line counts, not event counts): observer session one (30 Nov 10:02 to 4
  Dec 00:47 AEDT) is a 219 MB transcript with 53 lines carrying the compaction-summary flag and 1,063 lines containing
  the `/observer traincheck` prompt; session two (from 4 Dec 08:49) is 94 MB with 22 and 1,744 such lines. The whole
  project folder holds 38 transcripts, 3.0 GB. CONFIRMED-ARTEFACT — `ls -la`, `du`, `/usr/bin/grep -c` on `/example/review/.claude/projects/-home-developer-src-example-observer/{session-reference,session-reference}.jsonl` (lines matching `/observer traincheck` and `isCompactSummary":true`)
- Dependence on a human's terminal and permissioning: on 2 Dec 22:09 one of its shell commands raised a permission
  prompt: [private quotation omitted]; operator: [private quotation omitted]. [private quotation omitted] The session
  could not determine which part of its command prompted. CONFIRMED-SELF-REPORT — `MEM/no-permission-prompts-from-my-commands.md:11-13`
- Instruction changes need a human-opened window: [private quotation omitted]; change-revision-630ab0042 landed [private quotation omitted]. Between the order and the commit, behaviour
  rests on session memory. CONFIRMED-SELF-REPORT — `MEM/train-independent-of-harness-model-in-loop.md:19`; `MEM/observer-train-check-loop-7-days.md:22`; rule in the repo's CLAUDE.md "Harness v3" section. (The same freeze guard refused my own write of this notes file into the harness repo on 6 Dec; CONFIRMED-ARTEFACT, hook `bin/nostromo-freeze-guard.py`.)
- Tool reach: the broker's MCP tools did not connect for the observer, so it reads the question queue and Slack mirror
  over raw HTTP with a token read inside a script; a guard refuses shell commands over the broker's directory.
  CONFIRMED-ARTEFACT — `OBS:68-72`, `OBS:239-246`; CONFIRMED-SELF-REPORT — `MEM/observer-reads-xo-question-queue.md:13-17`. (In my own session the same broker server failed to connect with an authorisation error, consistent with this.)
- It cannot compile where it runs: "A Rust change I push from the fleet box has not been compiled (no cargo here...)".
  CONFIRMED-SELF-REPORT — `MEM/uncompiled-rust-change-needs-compile-row.md:11`
- No sense of elapsed time: "a model has no sense of elapsed time between turns"; every stamp needs a clock read.
  CONFIRMED-SELF-REPORT — `MEM/read-the-clock-for-every-stamp.md:13`
- Its own measurements cost train capacity: "A build experiment on a build machine adds load; both machines sat over
  the 90 load hold all morning"; it keeps a 27 GB folder on a build machine. CONFIRMED-SELF-REPORT — `MEM/train-optimise-not-stabilise.md:26`, `:40`
- It reaches the build machines by ssh with a key fetched from the secret store for each read (two machines every 30
  minutes). CONFIRMED-ARTEFACT — `LOOP/rx.sh:1-7`; `LOOP/traincheck.py` `host_read`
- Scope limit of the check: it "covers only the first two machines; read any other running machine separately", and
  it missed idle servers outside the train. CONFIRMED-SELF-REPORT — `MEM/observer-train-check-loop-7-days.md:22`; `MEM/no-idle-servers-running.md:10`
- Dollars on record (the machines, not the model): about $4,084 a month per running build machine at list price; a
  stopped machine's disk about $1,098 a month; the train about $12,060 a month on 3 Dec; the two hosts "about $8,170 a
  month whatever the width" on 6 Dec; the operator's context [private quotation omitted] (two months) and
  $15,187 of hosted CI in November after a recommendation that gave only a unit price.
  CONFIRMED-SELF-REPORT — `MEM/observer-train-check-loop-7-days.md:21`; `MEM/no-third-build-machine.md:16`; `reports/orchestrator/train-plan-direction-2026-12-03.md:15-17`; `MEM/union-check-narrow-only.md:8`; `MEM/build-train-halve-cost.md:13`; `MEM/cost-questions-monthly-dollar-total.md:13`
- Account quota is a shared constraint: the planned manager on "fleet Claude accounts" would share "the same quota as
  the crew, failover is in the broker = harness"; a standing rule says a session-budget reminder is never a reason to
  stop or compact. CONFIRMED-ARTEFACT — `PLAN:151`; repo CLAUDE.md ("A `<total_tokens>… left` reminder is a session budget, not context fill")
- Operator attention is itself a cost the observer generates: [private quotation omitted] CONFIRMED-SELF-REPORT — `MEM/cost-questions-monthly-dollar-total.md:11`

### Inferences
- With 53 compaction markers in about 4.5 days, the first observer session rewrote its working context roughly a dozen
  times a day; continuity therefore rests on the memory notes and on files, which is consistent with rules being
  re-learned (timestamps, descriptions). HYPOTHESIS (marker lines over-count if summaries are echoed; treat the rate
  as an upper bound).
- The observer adds a second single point of failure of the same kind as the one it was meant to cover (a session on
  the fleet box); only the planned broker-independent watchdog and persistent services remove it. HYPOTHESIS.

### Gaps
- No token count, dollar cost or account-swap record for the observer session was found. The observer's own
  `watch.py` computes tokens per PR for the fleet (`OBS:171-176`), but its outputs are in a scratchpad I did not read.
- Account swaps or caps affecting the observer specifically: none found by grep in `STATUS`/`PLAN`; not established.
- The observer session's permission mode and settings files were not read (configuration files were out of scope).

---

## Q9. What governance model does this amount to, and where is authority ambiguous?

### Takeaway
It is a five-layer delegation in which deterministic scripts hold the only merge power, lane sessions own and edit
those scripts, the XO issues GOs, the observer directs and rules [private quotation omitted] and may now touch the queue, and
the operator keeps capacity, irreversible steps and reversals. The ambiguity concentrates at the observer: its
authority was granted in one sentence and scoped by its own reading, its "ideas" are executed as orders, and its
rulings change what the signer accepts although it may not "change the signer's rules".

### Cited Findings
- **Scripts decide merges.** The signer writes verdicts per head each round; the merge loops merge only signed,
  un-held queue lines whose merged tree equals the simulated one, and stop on purpose on a tree difference or a foreign
  tip; a mover, launchers and guards place and protect rows. CONFIRMED-SELF-REPORT (the observer's operating notes) —
  `MEM/observer-train-check-loop-7-days.md:34`, `:47`, `:51`; CONFIRMED-ARTEFACT — `/var/tmp/lane-nine/amrun.log:1` ("AUTOMERGED ... (tree = sim ...)"), `RUNBOOK:30-34`
- **Lanes own the scripts.** The lanes' change log records every edit with author and backup, for example "L9 tier
  change LIVE", "L6 slot-mover: prio pass added", "live signer revision-34fd3b328 -> revision-c1bc6ff0b... (XO GO + observer GO)".
  CONFIRMED-ARTEFACT — `CHG:219`, `CHG:221`, `CHG:965`
- **The XO acts and records.** [private quotation omitted]; machine stops and starts are the XO's "because a start needs
  its bring-up"; the XO "stops and starts the machines ITSELF... on the Captain's earlier word that build-machine
  matters are not delegated to crew". CONFIRMED-ARTEFACT — `OBS:136-138`, `OBS:318`; CONFIRMED-SELF-REPORT — `MEM/observer-train-check-loop-7-days.md:19`
- **The observer directs with the operator's weight.** [private quotation omitted]; the skill itself warns [private quotation omitted] and [private quotation omitted]; lanes [private quotation omitted].
  CONFIRMED-SELF-REPORT — `MEM/observer-directions-are-the-captains.md:11`; CONFIRMED-ARTEFACT — `OBS:223`, `OBS:250`, `PLAN:145`
- **The operator keeps:** capacity ([private quotation omitted]), termination ([private quotation omitted], `OBS:132`), hold-or-ship on a release (`MEM/hold-the-cut-for-promised-changes.md:8`), the width of
  the merge check and batching (`MEM/union-check-narrow-only.md:8`, `MEM/train-batching-up-to-four.md:10`), anything
  "irreversible outward-facing" or needing his login (`OBS:309-313`), and irreversible key use
  (`MEM/release-key-signature-cannot-be-withdrawn.md:18`). CONFIRMED-ARTEFACT / CONFIRMED-SELF-REPORT as cited
- **Independent checks on the model layers:** the XO's adversary and audit panels (caught the 2 Dec sign-now error and
  the dropped release member), the signer's refusals, the train's target guard, and lanes declining a ruling.
  CONFIRMED-SELF-REPORT — `MEM/observer-no-speed-shortcuts-on-the-train.md:20`; `MEM/release-set-check-against-what-captain-was-told.md:10`; `MEM/read-author-before-naming-a-train-row.md:11`; `MEM/release-key-signature-cannot-be-withdrawn.md:11`
- **Planned additions:** a plain-script watchdog that alerts and may stop an empty machine; a model manager with
  allow-listed hands that "never reverses a lane/observer/XO/Captain action"; one command file as the single source of
  hands for both manager and observer. CONFIRMED-ARTEFACT — `PLAN:142`, `PLAN:149`, `PLAN:160`, `PLAN:164`

**Ambiguities found (each with its evidence)**

1. **Scope by self-interpretation.** The operator's grant is one sentence ([private quotation omitted]); the may/never list is "my reading". The trigger [private quotation omitted] is the observer's own judgment. CONFIRMED-ARTEFACT — `PLAN:133`, `PLAN:145`, `OBS:139-140`; `MEM/train-independent-of-harness-model-in-loop.md:16`
2. **"Never change the signer's rules" against rulings that change what the signer credits.** The observer may not
   "change the merge bar, the signer's rules or a train script" (`OBS:144`), yet the log shows live signer edits made
   on an "observer GO" (`CHG:582`, `CHG:965`, `CHG:976`), signer-evidence map lines added on "observer ruling"
   (`CHG:506`, `CHG:704`, `CHG:715`), and its test-file-only ruling applied as per-head overrides (`CHG:251`).
   The boundary between ruling on the bar and changing it is not defined. CONFIRMED-ARTEFACT
3. **Skill against runbook on restarting a stopped loop.** The skill allows [private quotation omitted]
   (`OBS:140`); the runbook says deliberately stopped loops are not to be restarted until the cause is logged and "the
   AMRUN-STOPPED file must be removed by L9 or the XO, not by you" (`RUNBOOK:30-37`). CONFIRMED-ARTEFACT
4. **Ideas are orders in practice.** The skill labels suggestions "ideas, not orders" (`OBS:228`, `OBS:268`), but "The
   XO passes an observer idea to the lane as work, the lane restarts the script to apply it"
   (`MEM/no-ideas-into-a-script-going-live.md:11`). CONFIRMED-ARTEFACT / CONFIRMED-SELF-REPORT
5. **Rules that live only in memory.** The no-third-machine order, the optimise-not-stabilise order and the
   answer-a-parked-dialog order are not in the versioned command; the command still says [private quotation omitted] (`OBS:129-130`) and [private quotation omitted] (`OBS:319`).
   CONFIRMED-ARTEFACT — `OBS`; `MEM/no-third-build-machine.md:13`; `MEM/observer-xo-silent-check-for-open-dialog.md:24`
6. **Speed order against bar protection.** The 3 Dec order [private quotation omitted] on the observer's own conditions ([private quotation omitted]), while `OBS:333-336` still forbids
   lowering the merge bar. Which checks may be narrowed without the operator is settled case by case (he ruled on
   batching and on union width himself). CONFIRMED-SELF-REPORT — `MEM/train-optimise-not-stabilise.md:16`
7. **Internal inconsistency in the plan text.** The hard limits say "the watchdog alerts only (stopping an empty
   machine itself is NOT approved)" (`PLAN:136`); Amendment I, later the same hour, approves exactly that
   (`PLAN:164`); the plan's order times are asterisked because the observer's stamps were invented (`PLAN:133`).
   CONFIRMED-ARTEFACT
8. **Hands-off limit against things actually done by hand.** §6 says "start or stop anything" is never the observer's
   (`OBS:322`), with two exceptions; in practice it also pushed product changes, ran experiments on build machines,
   deleted folders, opened a support case and sent an external e-mail, each on a separate operator order recorded only
   in memory. CONFIRMED-SELF-REPORT — citations in Q5 last bullet
9. **Three actors over one queue with no arbiter in code.** Mover, chain and pruner already conflicted without a model
   ("the mover's copy runs orphaned and two rows build one tree", `MEM/train-optimise-not-stabilise.md:34`); the
   skill's only rule for observer against manager is [private quotation omitted] (`OBS:147-148`), and the manager's is a not-yet-built "never reverses... within the last N
   cycles" (`PLAN:160`). CONFIRMED-ARTEFACT / CONFIRMED-SELF-REPORT
10. **Audit trail of observer interventions is by request.** The skill requires telling the XO and operator "at once"
    and to "Ask the XO to record it" (`OBS:150-153`); there is no observer-owned intervention log, and the lanes' log
    attributes actions as "(observer hh:mm via XO)" with times that were at one point invented.
    CONFIRMED-ARTEFACT — `OBS`; `CHG` pattern; `MEM/read-the-clock-for-every-stamp.md:11`
11. **Shared memory between supervisor and supervised.** The observer and the XO write first-person notes into one
    memory folder that both load, so each can inherit the other's rules and errors, and provenance of a rule is not
    always clear. CONFIRMED-ARTEFACT — `MEM/read-the-clock-for-every-stamp.md:19-26`; `MEM/empty-grep-rerun-with-command-grep.md:11`; `MEM/signer-new-row-kind-check-every-credit-path.md:13`

### Inferences
- Decision rights as practised on 6 Dec (my synthesis): merge = scripts only; what counts as sufficient evidence for a
  head = signer code edited by lanes on XO GO, increasingly on observer rulings; queue order, priority and holds = XO
  on observer direction; machine stop = XO (observer and, when built, watchdog may stop an empty one); machine start
  of the two = XO; third machine, terminate, cut timing trade-offs, check width, batching = operator. HYPOTHESIS.
- The arrangement is "human on the loop, by exception": the operator sees rulings after the fact ([private quotation omitted], `OBS:270`) and intervenes when something costs money or goes wrong. Its safety depends on
  the fixed points that no model layer may touch (sign, merge, bar, running rows) and on independent panels; the
  recorded harms occurred where an observer direction changed scheduling or evidence rules, not where it would have
  needed to sign or merge. HYPOTHESIS.
- The planned manager design (code-enforced allow-list, shadow day, off switch, cost before hands) is an implicit
  admission that prose limits were not enough for the observer. HYPOTHESIS.

### Gaps
- I did not read the signer or merge-loop source, so "scripts decide merges" rests on logs, the runbook and the
  observer's notes, not on the code.
- Whether the lanes or XO ever refused an observer direction on authority grounds (other than the signing lane on
  4 Dec) was not searched systematically.
- GitHub branch-protection settings (who can merge to main) were not read live; the notes say only the fleet login is
  on the push allow-list since 3 Dec (`MEM/[contributor]-on-the-build-train-self-serve.md:17`).

# A continuous compile check at each branch tip, and a verified last green per branch

The operator, 13 Dec 2026 (~12:55Z): [private quotation omitted], on the proposal to run a compile check at the branch tips continuously and
keep a verified last-green commit per branch. This page is the measured case, what is built, the trial, and its bars.
Times are UTC. State (13 Dec 13:00Z): **part 1 LIVE** (the grade-tick fix installed by lane 6 at 12:59:05Z, revision-845b5eb1e, fixture 8/8; lastgreen.py
running; lane 6 wiring it into the red-owner net). **Part 2: observer YES to a 4-h trial** with two changes (below); owner and
feasibility on node_d asked of the XO.

## 1. Why (measured 13 Dec 2026, 12:53Z)

- **The tips break often and are found late.** Since about 06:00Z on 13 Dec, integration has had at least 8 numbered reds
  (INT RED #6 to #14) and main reds #2 and #3; at 16:56Z on 12 Dec two PRs, each green alone, broke main's Flutter build
  together (merge skew; no union check runs before a merge since 12 Dec). Each was found by lane 6's hand oracle rows at the
  tip or by the twice-daily run.
- **No verified last green existed.** `rr/main-last-green.txt` and `rr/int-last-green.txt` are written by the scheduled grade
  only when every gate, variant and lint step is green with nothing pending. The tips always carry some red, so neither file
  had ever been written, and `rr/main-red-owner.sh` / `rr/branch-red-owner.sh` had no green to count suspects from.
- **The scheduled grade froze early.** `rr/lintcut/sched-grade-tick.sh` treats a RED grade as final. At 12:10Z on 13 Dec both
  branches were graded RED on a clippy step while 185 gate verdicts were PENDING and step rows read `RED ( rc=; row still
  running)`; the grade was never run again, so most of the 12:00Z results were never graded or owned (the 00:10Z int fire
  the same).
- **A red tip hides new breakage**: while a check is red at the tip, the signer's inherited-red rule passes a PR's own new
  failure of that check as inherited.

## 2. Part 1: a last green per check (built, no machine time)

- `train/bin/lastgreen.py` (this repo, read-only on the train): from `rr/lintcut/state/grade-tick.log`, the last GREEN commit of
  each scheduled check per branch, and for each check now red, the merges since its last green. Writes
  `~/train-v3/lastgreen/<branch>.tsv`. Tests: `train/tests/test_lastgreen.py` (10/10).
- `train/patches/sched-grade-final/` (lane 6's file, through the XO): the tick keeps grading a RED commit while any line says
  PENDING / still running / not ended, until 6 h after the fire. `fixture.sh` fails 3 of 8 on the live tick and passes 8 of 8
  on the patched one. Install note: set aside `state/graded-main.sha` and `state/graded-int.sha` so the 12:00Z fires of 13 Dec
  are graded again before their 6 h deadline (18:00Z).
- Then (lane 6): the red-owner net passes each red check's OWN last green (from `lastgreen.py`'s table) to
  `main-red-owner.sh` / `branch-red-owner.sh`, instead of the all-green file that is never written.

## 3. Part 2: the tip compile check (a trial on one slot)

- **What runs:** at the newest tip of `main` and of `integration/ExampleOrg-agents`, `cargo check --workspace --all-targets` with
  the shipped feature set (the 13 CI features plus cluster-mode), `flutter analyze` for `chat/` and `frontend/`. A compile
  check, not tests: tests stay in the twice-daily and pre-cut runs.
- **How:** one dedicated slot, one kept worktree per branch that only ever fast-forwards to the newer tip, so cargo rebuilds
  only the crates the merged PRs touched. (The kept-worktree trial of 12 Dec saved nothing because consecutive rows on a slot
  were different PRs on different bases; a tip follower is the opposite case. Hypothesis, to be measured.) Newest tip only:
  intermediate merges are skipped and found by the bisect below. `nice -n 19`, and a check starts only while load5 is under
  70, so it never competes at the load hold (rows started at load5 80-90 ran 1.21x longer: `start_load_replay.py`).
- **On a red:** check the first-parent merges since the branch's last compile green, oldest first, until the first red; that
  merge is named (owner and revert-due time through `main-red-owner.sh` / `branch-red-owner.sh`).
- **What it writes:** a compile-green level beside the suite-green level of part 1:
  `~/train-v3/lastgreen/<branch>-compile.sha` (newest last).
- **Who builds it:** lane 6 (a row kind on its launcher) after the ruling; this repo holds the design and the measures.

### The observer's changes (13 Dec ~12:59Z)

- **What:** sized to what broke the tips. Of the 12 numbered reds on 13 Dec, the cheapest check that would have caught each:
  flutter analyze 1 (the merge skew), clippy 1 (main red #3), fast gates 2 (INT #7 `test-ci-shard-assign.py`, INT #10
  `build-api-catalogue.py --check`), API tests 8. Six of the eight are three contract binaries (the W1 tripwire F13/F14 for
  INT #6, #9 and #14; s13_14 authz for #11 and #12; s13_10 catalogues for #8). So the tip check runs cargo check, clippy,
  flutter analyze, the fast gates and those three binaries: 10 of 12. INT #13 and MAIN #2 stay with the API runs.
- **Where:** the idle node_d build VMs (buildnode_a/2/3 in `scripts/build-vm-pool.tsv`, VMIDs 9300/9400/9600, 8 cores each) under
  the `BUILD-VM-IN-USE.lock` queue (`scripts/build-vm-queue.sh bvm run`), not worker_b: it then costs PR rows nothing and needs
  no load rule. Fallback, if that is infeasible within a few hours: one worker_b slot as above.
- **Two tiers** (observer, 14 Dec ~00:0x AEDT): FAST, every new tip: cargo check --workspace --all-targets (F14), flutter
  analyze (chat, frontend), the fast gates; bar median under 10 min. SLOW, the newest tip only (intermediate tips skipped
  while one runs): clippy on the workspace and the three contract binaries (after the fold: the fold group that holds each);
  bar median under 30 min. On a red: walk the first-parent merges since THAT check's own last green, re-running only the
  failing check.
- **Owner: lane 9** (the vmrun offload), lane 6 on the row kind (XO, 13 Dec ~13:0xZ); L9's feasibility answer within 2 h.
- Trial measure over 4 h: for each red it flags, minutes from the merge to the flag, against when a hand oracle or A5 found it.
- It is advisory: no merge bar or signer input changes; a red goes to the XO with the suspect merge.
- A5 (`l6-sched-a5int`, the 4-hourly advisory int suite) runs today on worker_b slot 0 (first run 09:42Z, RED api-full); the
  observer ruled it STAYS: it moves to an node_d VM with the tip check if one is free, else lane 6 adds a skip-while-API4H-running
  guard on worker_b.

## 4. Part 3: the breakage rate as a number

Per branch per day: minutes the tip was compile-red, merges from break to detection, merges named by the bisect, and the
same for the scheduled checks from part 1. Reported in the optimiser's hourly pass.

## 5. The trial and its bars

- **Measure first, for 4 h on one slot:** minutes per tip check (median and p90), checks per hour, how many tips were skipped,
  load5 at start, and the effect on PR rows' start waits (`start_waits.py`) and durations (`start_load_replay.py`).
- **Keep if:** a tip check takes under 10 minutes at the median, PR rows' median start wait rises under 10% and their p90
  duration under 5%, and it finds at least the reds the hand oracles found in the same window, sooner.
- **Approvals:** a standing use of the build machine and a change to scheduled-run policy: the observer's ruling and the
  Captain's word. Part 1 needs neither beyond lane 6's normal route for its file.

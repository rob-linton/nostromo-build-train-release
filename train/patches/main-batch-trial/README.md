# Main-branch batching trial: offline arms F to I (and P, B)

Offline tests for the four paths of the build train's main-branch batching (K0, operator's 5 Dec condition of a trial) that
no test covered, plus one arm (P) added when the reading showed the planner needed checking. Written Sun 6 Dec 2026 (UTC).
Nothing live was written, started, stopped or signalled; no gh, ssh, aws, sudo or cargo ran. The first version was committed
by the coordinator as 6cc3bbc. Another session's commit d688206 (06:01:35Z) took in the two script sets and a
mid-edit copy of the test (arm B before its last two edits); the final test, this README and the run outputs of the 06:05Z
update (arm B, FINDING-7, the second script set) are uncommitted in the working tree. This lane committed nothing.

**Result in one line:** the four paths behave as their code comments say in the main cases, and the trial found seven
defects (every failing check is tied to a numbered finding below). The most serious are not in arms F to I: a batch union
plans only its LAST member's change (FINDING-1), which happened on the integration train today, and a red integration batch
is bisected by a row that plans one member and credits the members in front of it (FINDING-7).

**Update, 6 Dec 06:05Z.** The live `union-chain.sh` changed at 05:37:58Z (`250935ae` to `03429012`): integration batching is
now OFF by default. Arm B (integration branch, red batch) was added for FINDING-7. Both script sets are kept and both were
run: `scripts-live-0515/` 59 pass / 12 fail, `scripts-live/` (current) 61 pass / 10 fail. See "Which findings are fixed on
the live file" below: **no finding is fixed in code; FINDING-1 and FINDING-7 are switched off on integration by the new
default and come back with `UNION_BATCH_N=4`; on main every finding stands and waits only on `rr/MAIN-BATCH-ON`.**

## Files

| File | What it is |
|---|---|
| `test-main-batch-paths.sh` | the arms: plain bash, `PASS`/`FAIL` lines, `RESULT pass=N fail=M`, exit 1 on any FAIL |
| `scripts-live/` | plain `cp` copies of the five live scripts as of 05:57:23Z, with `MANIFEST` (sha256 of each, re-read against the live file) |
| `scripts-live-0515/` | the copies taken 05:15:23Z (the set the first version ran on), with their own `MANIFEST` |
| `last-run.out` | output of all arms on `scripts-live/`, 06:04:07Z to 06:04:43Z |
| `last-run-0515.out` | output of all arms on `scripts-live-0515/`, 06:03:27Z to 06:04:06Z |
| `k0-on-live.out` | output of the other lane's arms A to E on `scripts-live/` (current), 06:06:53Z |
| `README.md` | this file |

Run: `bash test-main-batch-paths.sh [<script dir>]` (also `MBT_SC=` or `K0_SC=<dir>`; default `./scripts-live`). The dir must
hold `union-chain.sh` and `union-status.sh`; the other three are taken from it when present, else from `./scripts-live` (a
`NOTE` line says so). It writes only under `mktemp -d` (base `MBT_TMP`, else `TMPDIR`, else `/tmp`) and removes it on exit.
Every run reported here was made inside `bwrap --ro-bind / /` with only the scratch folder writable, so a stray write to
`/var/tmp` would have failed instead of landing.

## Scripts the arms ran against

`scripts-live/` (copied 05:57:23Z; live files re-checked equal at 06:05:24Z). In `scripts-live-0515/` only `union-chain.sh`
differs: `6946b08cc38e4b5fcab06afe75483ce7920f6ae46d362b14e16b6f4acad683ee`.

| Script | sha256 | Live source |
|---|---|---|
| `union-chain.sh` | `03429012dd49442e09850fd4886fb616606f5ec561d7ce705b6b64640f71e545` | `/var/tmp/lane-nine/union-chain.sh` (live mtime 05:37:58Z) |
| `union-status.sh` | `f70e2080f29ab3aa1c02c134470957c9b7e30e10d8774dacfb55b7837c464203` | `/var/tmp/lane-nine/union-status.sh` |
| `batch-preflight.sh` | `20e58676934d7c376df8daeb0aa9767da262ee5b34886b16c777a8597d5fd435` | `/var/tmp/lane-nine/batch-preflight.sh` |
| `union-check.sh` | `fe635d2156d47f0142da2d18e8d91555cee08e030c1c72b0604949fcea14d3e7` | `/var/tmp/lane-nine/union-check.sh` |
| `automerge.sh` | `0fb6c1e1ec9725a4d03bad1606b8806bf49c73bdfa8236e0a2e5fb0e8bcadb2f` | `/var/tmp/example-lane/rr/automerge.sh` |

What changed in the live `union-chain.sh` between the two sets (`diff`: `72c72,74`, nothing else):

```
< BN=${UNION_BATCH_N:-4}; [[ "$BN" =~ ^[0-9]+$ ]] || BN=4; [ "$BN" -gt 4 ] && BN=4   # the brief: N up to 4 (review LOW)
---
> # L9 6 Dec 05:3xZ (XO URGENT, -54 finding: a batch union plans only its tail member under NARROW): integration batching OFF by default
> # (singles only) until the base fix is live and ruled. Was: BN=${UNION_BATCH_N:-4}. UNION_BATCH_N=<n> still overrides (tests).
> BN=${UNION_BATCH_N:-0}; [[ "$BN" =~ ^[0-9]+$ ]] || BN=0; [ "$BN" -gt 4 ] && BN=4   # the brief: N up to 4 (review LOW)
```

Two lines were added, so **every `union-chain.sh` line number after 72 is 2 higher on the current file**. Line numbers in
FINDING-1 to FINDING-6 are those of the 05:15Z copy; FINDING-7 gives both. The batch base (line 204, now 206), the bisect
and the credit loop are byte-for-byte unchanged. `union-prune-loop.sh:26` runs the integration chain with no `UNION_BATCH_N`,
so the new default applies to the live integration train; `chain.log` from 05:42:48Z shows single launches only.

Difference from the copies the other lane tested (`/var/tmp/lane_six/batch-trial/scripts/`, `c42fcf68` and `8487053e`): three lines
in `union-chain.sh` (386ff09, 80b35cc, 4f0fe09) and one arm in `union-status.sh` (36a37,39), all for the new `WAITING` status
(a waiter unit asks for the row; checked with `systemctl --user is-active`). No main-batch line differs. The arms give the
same 56/8 result on the `c42fcf68` set (`K0_SC=/var/tmp/lane_six/batch-trial/scripts`; measured at 05:23Z, before arm B existed).

## What really runs, and what is a stub

| Real code (a copy, run whole) | Seams pointed into the mktemp dir |
|---|---|
| `union-chain.sh` | `UNION_G`, `UNION_DIR`, `UNION_RR` (so `rr/MAIN-CHAIN-ON`, `rr/MAIN-BATCH-ON`, `rr/HOLD-MAIN`, the queue and `gated-ok` are the test's own files), `UNION_CHECK`, `UNION_STATUS`, `UNION_DEAD`, `UNION_STARTED`, `UNION_HELD`, `UNION_OPEN`, `UNION_MERGED`, `UNION_TITLES`, `UNION_NOFETCH`, `UNION_TIP`, `UNION_REMOTE_TIP` |
| `union-status.sh` | `UNION_DIR`, `UNION_POLL` |
| `batch-preflight.sh` (main arm, `BATCH_BRANCH=main`) | `UNION_DIR`, `AM_GH`, `AM_CIGRADE`, `AM_OK_DIR`, `AM_BATCHMIG` |
| `union-check.sh`, **only** with `UNION_DRY=1` (arm P): the planner, lines 1 to 75; it exits before any placement or launch (line 76 on) | `UNION_G`, `UNION_DIR`, `UNION_GATED_ROWS` |
| `automerge.sh`: an **extract**, not the file | see below |

`automerge.sh` cannot be run offline: line 15 hard-codes `RR=/var/tmp/example-lane/rr` and `G=/home/reviewer/src/sample_project6`,
and line 16 appends every message to the live `automerge.log`, with no override. The test therefore lifts two pieces out of
the copy by text anchors (the `HOLD-ALL`/`HOLD-MAIN` lines 19 to 20, and the union gate from `turn() {` to the `TREE-EQ` line,
lines 77 to 118 less the docs-only line 88), rewrites the three live roots into the mktemp dir, refuses to run if any live
path is left, and runs that with a header that supplies what lines 15 to 76 compute (`P`, `H`, `T=main`, `CT` = the merged
tree, `HT` set unequal to it so the union path is taken, `DMD=0`, the same `say()`), and one footer line
`MERGE-STEP-REACHED` standing for lines 119 to 131. **Not exercised:** `automerge.sh` lines 1 to 18, 21 to 76 (the gh item
checks, signer recheck, CI, premerge sim, gate rows), 88, and 119 to 131 (the merge itself).

| Stub | What it replaced | So this is NOT proven |
|---|---|---|
| `stub/uc.sh` | `union-check.sh` as a launcher (the slot picker, the remote row) | that a real launch starts a row, or what the real picker prints; the refusal text is modelled on live `chain.log` lines (`UNION-ERROR launch: slotpick: HOLD: PACE: ...`) |
| verdicts written by the test (`PASS l9unionc5-x`, `CANCELLED ...`) and `stub/poll.sh` (prints nothing) | a finished row being graded by `union-status.sh` lines 14 to 36 | the grading of a real row; only the read-back and the `UNION_FOR` binding of `union-status.sh` run |
| `stub/dead.sh`, `stub/started.sh` | `union-dead.sh`, `union-started.sh` (ssh to the build host) | that a dead or over-long row is really detected |
| `rr/ec2-cancel-queued.sh`, `rr/ec2-stop-started.sh` (log only) | the real cancel and stop | that a row is really cancelled |
| `stub/gh-am.sh`, `stub/cigrade.py` | `gh pr view` and `ci-grade.py` inside the preflight | GitHub's real answers |
| `rr/union-cwt-check.sh` (prints an answer file) | the deferred-step check | that a union really printed the deferred step |
| `stub/gated-rows.py` | `gated-rows.py` (arm P) | the gated set in a plan (the file set and crates are the real planner's) |
| back-dated test files (`batch-main-tip` epoch, a status file's mtime, a `batch-error-main.txt` epoch) | 29 min to 25 h of waiting | nothing about the clock itself; the thresholds are the scripts' defaults (2700 s, 1800 s, 5520 s, 86400 s) |

Guards: `gh`, `ssh`, `scp`, `systemctl`, `systemd-run`, `aws`, `sudo`, `cargo`, `curl`, `flutter`, `rsync` on `PATH`, a `git`
wrapper that refuses `fetch`, `pull`, `push`, `ls-remote`, `clone`, `remote`, `submodule`, and guard files for every sibling
helper a copy could call (`union-ctl.sh`, `qedit.py`, `slotpick.sh`, `bh.sh`, `queue-X-l9union.sh`, `merge-pinned.sh`, ...).
Each records the call and exits 3; the last check fails if anything was recorded. Nothing was recorded in any run. Before
anything runs, an audit lists every `/var/tmp`, `/home` and `/tmp` path each copy names and refuses to run a copy that names
one the test has no seam for.

Fixture: a scratch git repo with a base commit and five heads: #1 a backend crate file, #2 `chat/`, #3 `frontend/`, #5
`docs/` only, #6 a second `chat/` file. The standard queue is #1, #2, #3, #5 on main with `rr/MAIN-BATCH-ON` present.

## The arms

Verdict words: `PASS`; `FAIL`; `FAIL ... [FINDING-n]` (the check asserts what the code's own comment promises and the live
code does not do it). Checks named "(what the code does)" record behaviour that is by design or has no guard; they pass
when the code does what is written in the label, and the label is the report.

### F. A batch launch that fails

| Check | Sets up | Asserts |
|---|---|---|
| F1 (4 checks) | the launcher refuses any launch carrying plan pairs (`UNION-ERROR`) | one batch try; `BATCH-LAUNCH-ERROR ... back to singles`; four singles in the same run, each on its own chained tree with no plan pairs; no cover record, no `PASS-BATCH`, no `batch-main.txt`; the tail tree once in `batch-error-main.txt`; each member has its own `PENDING` row |
| F2 + control | later run, launcher healthy, rows gone | singles again, the batch is not retried. Control: the error record aged to 25 h gives one batch with 4 pairs (so the record is what forces singles) |
| F3 | default in-flight cap 3 | the failed batch try uses no slot: three singles launch, the fourth `DEFER`s |
| F4 (2 checks) | the launcher refuses everything | no row, no cover record, no credit, all four still members, exit 0; next run launches four singles |
| F5 + control | after the fallback, the tail's own single PASSes and the others have no row | `NO-CREDIT #1`, its own union, no `PASS-BATCH`. Control: the same PASS after a batch that did launch credits 1, 2, 3 |
| F6 `[FINDING-3]`, F6 (what the code does) | the batch launch dies printing nothing (not `UNION-ERROR`) | fails: a cover record is written for a union that never started, no single is launched, the same batch is retried each run |
| F7 setup, F7 `[FINDING-2]` | a batch that did launch dies after 31 min; its relaunch is refused; singles; then the tail's own single PASSes while member 3's row was cleared | fails: member 3 is credited `PASS-BATCH` from the tail's single |

Proves: with a launch failure that prints `UNION-ERROR` (what the live picker prints for a refusal), the chain falls back to
singles at once, records nothing that could credit a member, and does not retry that batch for 24 h. Does not prove: that the
real launcher prints `UNION-ERROR` for every failure; F6 shows what happens when it does not.

### G. A batch revoked by the merge step's preflight

| Check | Sets up | Asserts |
|---|---|---|
| G0 control | batch credited, all later members fine | the merge gate takes #1's credit: real preflight `BATCH-OK 3 #2 #3 #5`, marker written, no revocation, merge step reached |
| G1 (2 checks) | #3's head has moved (gh fixture) | real `batch-preflight.sh` main arm: `BATCH-BROKEN #3 head moved`; the gate refuses #1; the three credits are deleted, the tail keeps its own PASS, `batch-revoked-main.txt` names the tail tree, no marker. The revocation file is written by the real `automerge.sh` lines, not by the test |
| G2 + control | the chain runs on that state | `BATCH-REVOKED`, singles for 1, 2, 3, no credit, no batch launch. Control: the same state without the revocation file re-credits 1, 2, 3 |
| G3 (2 checks) | singles PENDING, then PASS | nothing more launched or credited; the gate then takes #1 on its own single and never asks the preflight |
| G4 | in-flight cap 2 | two singles, #3 deferred; a later run still gives #3 a single, not a credit |
| G5 (what the code does) | the broken #3 leaves the queue | #5 re-sims to a new tail tree and a **new batch of 3** is launched (the revocation names the old tail only) |
| G6 (what the code does) | marker exists, then #3 moves its head | the preflight is never asked again for that batch: #2, and #1 again, pass the gate |

Proves: a revoked batch is not re-credited and its members get singles while the chain's trees are unchanged. Does not prove:
anything about `automerge.sh` before line 77 or the merge; the `REFUSE` then goes to `automerge-loop2.sh`, which was not run.

### H. Route B (`DEFERRED-TO-UNION: check-consumer-workspaces-test`)

Answer to "does the chain keep it out of a batch": yes. `union-chain.sh:222` marks the member from its receipt, `:227-228`
cut the window in front of it or send it alone, `:268` launches it as a single with no plan pairs.

| Check | Sets up | Asserts |
|---|---|---|
| H1 + control | route B first in the queue | one launch: its own single, reason "route B", no cover record. Control: plain receipt gives one batch of 4 |
| H2 (4 checks) | route B second of four | #1 alone first (a batch of 1); then #2 as its own single, nothing for #3 and #5 while it is PENDING; then #3 + #5 as one batch whose cover record leaves the route-B tree out; then only #3 credited |
| H3 + 2 controls | the gate, route-B receipt, merged tree has only a `PASS-BATCH` credit | `REFUSE ... credited from a batch: it needs its own single union`, preflight not asked. Controls: plain receipt passes; route B on its own single passes when the deferred-step stub says `CWT-OK` and is refused when it does not |
| H4, H4 (what the code does) | a later member's receipt becomes route B after the batch was credited | real preflight: `BATCH-BROKEN #3 route B`, batch revoked; the chain then launches #1 + #2 as a new batch of 2 in front of #3 |
| H5 `[FINDING-5]` | a route-B member already holds a `PASS-BATCH` credit | fails: the chain treats it as passed and never launches the single the gate says it needs |

Does not prove: that a real union prints the deferred step (`union-cwt-check.sh` is a stub). `union-chain.sh:244` (`NO-CREDIT
... route B`) cannot be reached, because `:227-228` never leave a route-B member inside a window behind a passing tree (by
reading; no test can reach it).

### I. A stalled main batch

What the code has, stated plainly:

1. **A stall guard that stops main, not one that frees it.** `union-chain.sh:93-106`: when the main tip's tree is a prefix the
   chain credited from a batch and stays so for 45 min, the chain writes `rr/HOLD-MAIN`. `automerge.sh:20` then refuses every
   main merge. **Nothing releases that hold automatically** (I2): the chain never removes it, even with the tip on the fully
   tested tail tree, and `main-tip-guard.sh:48` removes only a hold that starts `FOREIGN-TIP` (read, not run). A person
   removing it restarts the clock (I3), and it comes back 45 min later if the tip has not moved.
2. **No time limit in the chain for a batch row that never ends** when its host cannot be read (I5). A row the host calls
   DEAD after 30 min, or LIVE and over 92 min since its start, is cancelled and the same batch relaunched (I4).
   The only other limit is the merge loop's in-order timeout (`automerge-loop2.sh:38-43`, 4 h for a pending union, then a
   15-minute chain skip). That loop hard-codes its `RR` and never ends, so it was **not run: untestable offline**.
3. **The chain never reads `HOLD-MAIN`** except to decide whether to write its own: under a hold it goes on launching and
   crediting (I6). `batch-inflight-*` is integration's clock only (`union-chain.sh:82` skips it for main);
   `batch-preflight-main-<tail>` is the once-per-batch preflight marker, not a stall clock (G6).

| Check | Sets up | Asserts |
|---|---|---|
| I1 (3 checks) + 2 controls | #1 of a credited batch has landed (tip tree = its prefix) | `BATCH-PREFIX`, clock started, no hold; 44 min: no hold; 46 min: `BATCH-STALLED`, `rr/HOLD-MAIN` written, clock marked `held`; the gate refuses #2 at its HOLD line. Control: a tip that is not a credited prefix starts no clock |
| I2 (what the code does) | further runs, tip still the prefix, then tip = the tail tree | the hold is still there, unchanged |
| I3 (2 checks) | a person removes the hold | `BATCH-HOLD-CLEARED`, clock restarted; 46 min later the hold is written again |
| I4 (2 checks) + 2 controls | batch row PENDING 31 min + DEAD; LIVE and over the cap since its start | rewritten CANCELLED and the same batch (4 pairs) relaunched; cancel helper called and the batch relaunched. Controls: at 29 min the row is not even checked; LIVE with an unreadable start is kept |
| I5 (what the code does) | PENDING 13 h, host unreadable | nothing happens in the chain; members 1 to 3 have no row |
| I6 (what the code does) + control | `rr/HOLD-MAIN` present before the batch | the chain still launches and credits; the gate refuses. Control: hold removed, the gate passes |
| I7, I7 (what the code does) | another hold is on while the tip sits on a prefix 46 min | the chain does not overwrite it; the moment it is released the chain writes its own (the clock ran through the other hold) |
| I8 `[FINDING-4]` | batch revoked, #1 passed its own single and landed | fails: the guard still calls the tip "an untested batch prefix" and writes `HOLD-MAIN` after 46 min |

Read, not tested (hypothesis): the guard is only evaluated when the chain runs, and `union-prune-loop.sh:13-24` runs the chain
only when a tip or queue moves or a chain row is NONE, CANCELLED or PENDING over 30 min. On a quiet train with every row
passed, the 45-minute clock may not be looked at.

### P. What a batch union plans (the real planner, dry)

| Check | Sets up | Asserts |
|---|---|---|
| P0 control | flag off, four singles | each single plans its own change: #1 the whole backend workspace, #2 chat, #3 frontend, #5 nothing |
| P1 `[FINDING-1]` + control | flag on, the batch of #1, #2, #3, #5 | fails: the real planner answers `UNION-NOTHING` for the batch. Control: `UNION_NARROW=0` plans workspace + chat + frontend |
| P2 `[FINDING-1]` | batch of #1 (backend), #3 (frontend), #6 (chat, tail) | fails: the plan is `crates=[] ... chat=1: fe=0:` |
| P3 `[FINDING-1]` | the status `union-check.sh:68` writes for an empty plan (written by the test only because the planner said nothing-to-compile) | fails: members 1 to 3 are credited `PASS-BATCH` from it |
| P4 `[FINDING-6]` | the batch row lacks `plan-pairs=` | fails: `PLAN-PAIRS-MISSING ... must not be credited` is logged and the batch is credited anyway |

### B. A red batch on the INTEGRATION branch (added 06:05Z for FINDING-7)

The chain copy runs with `UNION_CHAIN_BRANCH=integration`, the queue `rr/automerge-queue-int.txt` in the mktemp dir, and the
same four heads (#1 backend crate, #2 chat, #3 frontend, #5 docs). Each launch goes through `stub/ucplan.sh`, which records
what the **real** `union-check.sh` planner answers (`UNION_DRY=1`) for the arguments the chain passed, then writes the
PENDING row. A small driver (`bworld`) runs the chain to rest and after each run gives every PENDING row its verdict by one
rule: the row on the tree that holds #5 goes red (`FAIL ... control GREEN`), every other row passes. The verdicts are
written by the test; no row is graded.

The assertion is the merge bar: **a member may hold a `PASS-BATCH` credit only from a row whose recorded plan contains that
member's own single plan** (#1: `crates=[__ALL__]`, #2: `chat=1:`, #3: `fe=1:`, the marks P0 measures). It is met either by
every member getting its own single or by a bisect row whose plan covers each member it credits. "Script default" = no
`UNION_BATCH_N` in the environment (how `union-prune-loop.sh:26` runs it); "batching on" = `UNION_BATCH_N=4`.

| Check | Sets up | Asserts |
|---|---|---|
| B0 control | no chain run: a hand-written credit of #1 from a row whose recorded plan is chat only, then the same with a workspace plan | the checker flags the first and accepts the second (the checker itself can fail) |
| B1 `[FINDING-7]` | script default, #5 red | no credit from a row that did not plan the member; #1 to #3 end passed; #5 left out |
| B2 setup, B2 `[FINDING-7]` | batching on, the batch of four launched as one row and red | the same assertion after the red batch |
| B2 control / B2n | the same red batch with `UNION_NARROW=0` | while B2 fails this is its control (the two-sided plans hold the earlier members, so the assertion can pass by the bisect route). Once B2 passes it becomes check B2n `[FINDING-7]`: the fix must also hold under `union-check.sh`'s own rollback switch |
| B3 `[FINDING-1]` | script default, all four green | no credit from a row that did not plan the member |
| B4 `[FINDING-1]` | batching on, all four green | the batch row's plan covers every member it credits |

What it shows on the 05:15Z copy (B1, B2) and on the current copy with batching on (B2): launches `c5 c2 c3`; the bisect row
on the #2 tree planned `crates=[] gated=[] tools=[] chat=1: fe=0:`; its PASS credited #1 (`for=#1<-c2`), the backend-crate
change, which no row compiled. Proves: the chain's choice of row, base and credit, and the real planner's answer for that
row. Does not prove: anything about a real row's run or grading, or `automerge-l9.sh` (integration's merge step, not run),
which is what would merge on the credit.

## Results

Current runs (all arms; `last-run-0515.out`, `last-run.out`):

| Arm | `scripts-live-0515/` (`250935ae`) PASS / FAIL | `scripts-live/` (`03429012`) PASS / FAIL | FAILs and their finding |
|---|---|---|---|
| audit + setup | 2 / 0 | 2 / 0 | |
| F | 13 / 2 | 13 / 2 | F6 FINDING-3; F7 FINDING-2 |
| G | 10 / 0 | 10 / 0 | |
| H | 11 / 1 | 11 / 1 | H5 FINDING-5 |
| I | 17 / 1 | 17 / 1 | I8 FINDING-4 |
| P | 2 / 4 | 2 / 4 | P1, P2, P3 FINDING-1; P4 FINDING-6 |
| B | 3 / 4 | 5 / 2 | 0515: B1, B2 FINDING-7; B3, B4 FINDING-1. Current: B2 FINDING-7; B4 FINDING-1 |
| guard | 1 / 0 | 1 / 0 | |
| **RESULT** | `pass=59 fail=12 (of which tied to a finding: 12)` | `pass=61 fail=10 (of which tied to a finding: 10)` | exit 1 on both |

### Which findings are fixed on the live file as of 2026-12-06T06:05:24Z

"Fixed" means the code path is gone or guarded. "Off by default" means the path is intact and a setting keeps the train off it.

| Finding | 05:15Z copy (`250935ae`) | Current live (`03429012`) | Status |
|---|---|---|---|
| FINDING-1 (batch plans its tail only) | reproduces: P1, P2, P3, B3, B4 | main: reproduces (P1, P2, P3). Integration: B3 passes on the default, B4 still fails with `UNION_BATCH_N=4` | **not fixed.** Integration: off by default (`union-chain.sh:74`). Main: unchanged, dormant only because `rr/MAIN-BATCH-ON` is absent. Line 206 is unchanged |
| FINDING-2 (cover record keyed by tree) | reproduces: F7 | reproduces: F7 | not fixed (main batching only) |
| FINDING-3 (fallback only on `UNION-ERROR`) | reproduces: F6 | reproduces: F6 | not fixed (main batching only) |
| FINDING-4 (stall guard holds a tested tip) | reproduces: I8 | reproduces: I8 | not fixed (main batching only) |
| FINDING-5 (route B stuck on a batch credit) | reproduces: H5 | reproduces: H5 | not fixed (main batching only) |
| FINDING-6 (`PLAN-PAIRS-MISSING` is a log line) | reproduces: P4 | reproduces: P4 | not fixed (main batching only) |
| FINDING-7 (integration bisect credits an unplanned member) | reproduces: B1, B2 | B1 passes on the default; B2 still fails with `UNION_BATCH_N=4` | **not fixed; off by default.** Lines 264 to 265 and the credit loop are unchanged. The intended fix (a red integration batch splits to singles like main) is not in the file |

Live state read at 06:03:11Z (read-only): `chain-integration.txt` has 8 members, each with its own `PASS l9unionc<its PR>` or
`PENDING` row, none on a `PASS-BATCH` credit; no `PASS-BATCH` file has been written since 05:37:58Z. One leftover:
`union/batch-inflight-1f162cd2eb63` (the batch whose first prefix never merged) still makes the chain log `BATCH-STALLED tail
1f162cd2eb63: no progress for 101 min` (05:46:32Z); whether `rr/HOLD-INTEGRATION` exists was not read.

First version's runs (05:21Z to 05:27Z, before arm B):

| Run | Scripts | Result |
|---|---|---|
| arms F to I + P, 05:26:26Z to 05:26:55Z (output in commit 6cc3bbc's `last-run.out`) | the 05:15Z set | `RESULT pass=56 fail=8 (of which tied to a finding: 8)`, exit 1. Every FAIL is one of F6, F7, H5, I8, P1, P2, P3, P4; the guard check passed |
| same arms | `/var/tmp/lane_six/batch-trial/scripts` (`c42fcf68`) | the same 56 / 8 |
| arms A to E, 05:21:59Z (`k0-on-live.out`) | the 05:15Z set | 15 PASS, 0 FAIL, `TEST-K0-MAIN-BATCH PASS`, exit 0: the five known paths hold on that code |
| arms A to E, 06:06:53Z (`k0-on-live.out`) | `scripts-live/` (`03429012`) | 15 PASS, 0 FAIL, `TEST-K0-MAIN-BATCH PASS`, exit 0: they hold on the current live code too |

Arms A to E were run from a copy of the other lane's test (sha256 `6d34e305...`) with one change: its `mktemp` base moved from
`/var/tmp/lane_six/batch-trial/tmp` to the scratch folder, because this task may not write under `/var/tmp`. `diff` shows that line
only. Note on arm A: "carrying all 4 plan pairs" is true of what the chain passes; FINDING-1 is that the planner ignores them.

Can the arms fail? Each guard was disabled in a scratch copy (one line each) and the arms re-run:

| Mutant (scratch only) | Checks that then fail (beyond the 8 findings) |
|---|---|
| `union-chain.sh:208` fallback off | F1 x4, F2, F3, F4 x2, F5, F7 setup |
| `union-chain.sh:241` revocation check off | G2, G3, G4 |
| `union-chain.sh:222` route-B mark off | H1, H2 x3, H4 |
| `union-chain.sh:102` hold write off | I1 x2, I3, I7 |
| `automerge.sh:101` route-B refusal off | H3 |
| `union-chain.sh:204` passing the batch's own base (`${ABASE[${3:-$i}]}`) as the base side | none; P1, P2, P3 then **pass** (59 / 5): the cause of FINDING-1 confirmed |

Arm B mutants (scratch copies, 06:04Z to 06:05Z; the eight FAILs of arms F to P stay as they are unless noted):

| Mutant (scratch only) | B1 | B2 | B3 | B4 | Meaning |
|---|---|---|---|---|---|
| none, 05:15Z copy | FAIL | FAIL | FAIL | FAIL | no guard |
| none, current copy | PASS | FAIL | PASS | FAIL | the default hides it; batching on brings it back |
| current copy, line 74 put back to `BN=${UNION_BATCH_N:-4}` (guard absent) | FAIL | FAIL | FAIL | FAIL | the one-line default is the only thing that changed B1 and B3: the arm fails when it is absent |
| 05:15Z copy, line 261 `if [ "$BRN" = main ]; then for ... split` made unconditional (a red batch splits to singles on integration too: the intended fix) | PASS | PASS | FAIL | FAIL | FINDING-7 gone (B2n also passes); FINDING-1 (a green batch) untouched |
| current copy, the same change on line 263 | PASS | PASS | PASS | FAIL | as above; B4 is FINDING-1 with batching on |
| current copy, line 206 base side `${ABASE[${3:-$i}]}` and line 265 `launch_i $m "bisect ..." $((g + 1))` (the bisect row gets the batch's base) | PASS | PASS | PASS | PASS | both findings gone under the narrow rule (P1, P2, P3 pass too: 65 / 6). **But B2n fails**: with `UNION_NARROW=0` the same change makes an integration batch or bisect row plan its tail member only, because integration passes no plan pairs (`union-chain.sh:201` builds them for main only). A base fix must be checked under both settings of `UNION_NARROW`, or integration must pass pairs too |

Run history, for the record: the first run of this test had a seam missing (the extract's call of the `union-status.sh` copy
had no `UNION_DIR`, so the copy looked for a tree file under its default live directory: a read of a file that does not
exist, inside the read-only sandbox, nothing written). Every merge-gate check failed for that reason; fixed before any
result quoted here.

## FINDINGS (most serious first)

**FINDING-1 (high; confirmed by P1, P2, P3, by a one-line mutant, and by live integration records).** A batch union plans only
its LAST member's own change, and its PASS credits every earlier member.
- `union-chain.sh:204`: `bash "$UC" "${ASIM[$i]}" "${ABASE[$i]}" "${AH[$i]}" "c${AP[$i]}"`: the base side passed for a batch is
  `ABASE[$i]`, the tree just before the tail member, not the batch's base.
- `union-check.sh:26`: `NARROW=${UNION_NARROW:-1}` (the default; installed about 6 Dec 00:33Z, going by the name of the backup taken before it, `union-check.sh.bak-narrow-20261206T003319Z`); `:32`: `files=$(git diff --name-only "$A" "$M")`;
  `:42`: `[ "$NARROW" = 1 ] && continue`, under the comment at `:41` "a batch's A..M already holds every member's net change,
  so a pair adds no files": with the base the chain passes, that is not so. The plan pairs are counted and ignored.
- This contradicts `union-chain.sh:76`: "a main batch union runs every member's own plan ... so no check is lighter than the
  singles."
- Live, integration train, today (read-only): the launch record `rr/launch/l9unionc15749-37f111ad-o.json` (a batch of 4,
  launched 03:58:35Z) has `U_CRATES='' U_CHAT=1` and one test file, while member #85548 of that batch changed
  `backend/crates/sample_project-api/tests/pr_2026_12_01_s13_14_phase1_route_authz_tests.rs`. `chain.log` 04:03:02Z credited
  #85548 `PASS-BATCH ... (prefix 1 of 4)`, and `automerge-l9.log` printed `UNION-OK #85548` on that credit five times from
  04:04:32Z (it did not merge: refused for stack carry, then head moved). The next batch (`l9unionc15750-5f975b8b-2`, 4
  chat changes touching 5 `chat/test` files) ran 1 test file; #85429 (04:32:04Z), #85744 (04:33:18Z) and #85749 (04:42:37Z)
  **merged to integration** on its credits. Integration then runs a post-merge tip check on the tail (not examined here;
  the one at 04:44:19Z printed `UNION-ERROR`); `automerge.sh` (main) has no such step.
- On main with `rr/MAIN-BATCH-ON`: a batch whose tail is docs-only is passed as "nothing to compile" at once and its backend,
  chat and frontend members are credited with nothing compiled (P1, P3).

**FINDING-2 (medium; confirmed by F7).** A cover record is keyed by the tail TREE, not by the union row that planned the
members, so a later single on the same tree inherits it. `union-chain.sh:214`: `echo "${ATR[$i]} $now$cov" >>
"$U/batch-covers.txt"`; `:240`: `else srct=${ATR[$pk]}; fi`; `:245` matches any PASS on that tree. Path: a batch launches (cover
written), its row dies, the relaunch is refused (`BATCH-LAUNCH-ERROR`, singles), the tail's own single (no plan pairs) PASSes
while an earlier member's row is NONE: that member is credited from a single that never planned it. This contradicts
`union-chain.sh:207`: "its tail's own single must never credit the prefix".

**FINDING-3 (medium-low; confirmed by F6).** The fallback fires only when the launch output starts `UNION-ERROR`.
`union-chain.sh:208`: `if [ -n "$pp" ] && [[ "$lo" == UNION-ERROR* ]]; then`. A batch launch that dies any other way (prints
nothing, a shell error) falls through to `:214`: a cover record is written for a union that never started (against `:207` "No
cover record is written for a failed batch"), no single is launched, and the same batch is retried every run with no
limit. The stale record also opens FINDING-2 without the dead-row step.

**FINDING-4 (medium; confirmed by I8).** The stall guard holds main on a tip that WAS tested. `union-chain.sh:94`:
`if awk -v t="$TIPTREE" '$1 == t {f=1} END {exit !f}' "$U/batch-main.txt"; then`: the test is only "was this tree ever credited
as a prefix in the last 24 h", never the tree's present status. After a revoked batch (`automerge.sh:106` deletes the credits
but not the `batch-main.txt` lines), a member that passes its own single and lands leaves a tip the guard calls "an untested
batch prefix", and 45 min without a new merge writes `rr/HOLD-MAIN`, which only a person removes.

**FINDING-5 (low; the stuck state is confirmed by H5, how a member gets there is a hypothesis).** A route-B member that holds
a `PASS-BATCH` credit (its receipt gained the line after the credit) is refused by `automerge.sh:101` ("it needs its own single
union") for ever, and the chain never gives it one: `union-chain.sh:224` and `:198` treat `PASS-BATCH` as passed. The refusal
does not drop the credit (the preflight path at `automerge.sh:106` does).

**FINDING-6 (low; confirmed by P4).** `PLAN-PAIRS-MISSING` is a log line only. `union-chain.sh:215`: `... || echo "... this
batch must not be credited" | tee -a "$LOG"`: nothing stops the credit, and the cover record was already written on `:214`.

**FINDING-7 (ruled MAJOR; reported by a reviewer; the description is CONFIRMED by reading and by B1, B2 and the mutants
above).** When an integration batch is red, the bisect row plans one member and its PASS credits the members in front of
it. It is FINDING-1 by the bisect route. Line numbers: current live file `03429012` (05:15Z copy `250935ae` in brackets).
- `union-chain.sh:263` (261): `if [ "$BRN" = main ]; then for ((j = g + 1; j < fk; j++)); do launch_i $j "split: batch tree
  $((fk - g)) is ${AST[$fk]%% *}, back to singles"; done; break; fi`: the split to singles is main only.
- `:264` (262): `m=$((g + (fk - g + 1) / 2)); [ $m -ge $fk ] && m=$((fk - 1))`; `:265` (263): `case "${AST[$m]}" in PENDING*) ;;
  *) launch_i $m "bisect: tree $((fk - g)) of the batch is ${AST[$fk]%% *}, front half first";; esac; break; fi`: no third
  argument (no first-member index).
- `:206` (204): `bash "$UC" "${ASIM[$i]}" "${ABASE[$i]}" "${AH[$i]}" "c${AP[$i]}"`: the bisect row's base side is `ABASE[m]`, the
  tree just before member m, so under the narrow rule (`union-check.sh:32`) it plans member m's own change only. `:201` (199)
  builds plan pairs only `if [ "$BRN" = main ] && [ -n "${3:-}" ]`, so integration never sends any.
- `:232` (230): `if [ $pk -ge 0 ] && { [ $fk -lt 0 ] || [ $pk -lt $fk ]; }; then` then `:236` (234) `for ((j = g + 1; j < pk;
  j++))` credits every member in front of the passing row; the only cover check is inside `:242` (240) `if [ "$BRN" = main ];
  then ...`, so off main nothing asks whether the row planned the member; `:251` (249) builds `PASS-BATCH ... (prefix $((j -
  g)) of $((pk - g))) for=#${AP[$j]}` and `:254` (252) writes it to the member's status file.
- Measured (B2): red batch of #1 backend, #2 chat, #3 frontend, #5; the bisect row `c2` planned `crates=[] ... chat=1: fe=0:`;
  #1 was credited from it. One correction to the description: the credited range is g+1..m-1 only when the row at m passes
  with nothing PENDING in front of it (`:235`, `:236` skip members below a PENDING one), which is the normal case.
- Reach on the live train: with the 05:37:58Z default (`:74`, `BN=${UNION_BATCH_N:-0}`) the integration chain launches
  singles and never reaches line 258 on; setting `UNION_BATCH_N` to 2 to 4, or restoring the default, brings it back
  unchanged. No red integration batch has ever been recorded (the other lane's replay: 0 `CHAIN-KEEP`, 0 bisect launches up
  to 6 Dec 00:22Z), so there is no sign this route has credited anything live; FINDING-1's green route did.
- The comment that promises otherwise, `union-chain.sh:70-71`: "A red tree is pinned on a member only when the tree before
  it is known good ... otherwise the batch is bisected front half first (one union on the middle prefix)": "one union on
  the middle prefix" reads as a check of the prefix, and the row checks one member.

**No guard, or by design (each confirmed by the "(what the code does)" check named):**
- The K0 `HOLD-MAIN` has no automatic release (I2); see arm I point 1. `union-chain.sh:102` writes it; no line removes it.
- No chain time limit for a batch row whose host cannot be read (I5); the merge loop's 4 h timeout was not testable.
- The 45-minute clock runs through any other hold: `union-chain.sh:102` `[ -e "$RR/HOLD-MAIN" ] || { ... }` skips the write
  and the `held` mark, so on release the chain's own hold lands at once (I7). The restart at `:97` needs the `held` mark.
- The chain launches and credits under `HOLD-MAIN` (I6).
- The main preflight runs once per batch (`automerge.sh:104-105`): after the marker, a later member that breaks is not
  re-checked for the prefixes still to land, and a first prefix that failed to merge after the marker is not re-checked
  either (G6). Each landing member still passes its own item checks in `automerge.sh` lines 22 to 64 (not run here).
- "Members get singles" after a revocation holds only while the chain's trees are unchanged; if a member leaves or turns
  route B, the rest are launched as a new batch under a new tail (G5, H4). That batch is planned afresh, so it is not unsafe.
- One refusal by the picker turns a batch into singles for 24 h (`union-chain.sh:208`, `:269`; F1, F2). Throughput only. The
  other lane's replay counted 95 refused launch attempts of 167 on integration, so this may be common on a loaded train.
- With batching on, the chain launches one window per run and waits for it; a route-B member in the middle makes four
  members take three union rounds in series (H2), where singles take two. Throughput only.
- A single that is refused inside the fallback still counts as launched for that run's cap (`union-chain.sh:204`
  `launched=$((launched + 1))`, undone on `:210` for the batch try only): under the default cap of 3 the fourth single waits
  one run. Cosmetic.

## Not covered by any test here

`automerge-loop2.sh` (queue edits, chain-skip, in-order timeouts), `main-tip-guard.sh`, `union-prune-loop.sh` (when the chain
runs, what it cancels), `union-prune.sh`, the real launcher and picker, real row grading, `NO-CREDIT` for a batch that did not
plan a member other than through F5, the integration post-merge tip check, `automerge-l9.sh` and `automerge-loop-l9.sh`
(integration's merge step and loop: arm B stops at the credit the chain writes), and the integration `batch-inflight-*`
stall clock.

## Results on lane 9's swap of 08:16Z (`scripts-live-0816/`: union-chain `a2fccc8f`, union-check `0721a458`; run 2026-12-06T09:37:04Z, `last-run-0816.out`)

`RESULT pass=72 fail=6 (of which tied to a finding: 6)`, of 78 checks (the earlier 71 plus arms B5 and B6, added for this run).
The same 78 on the older sets: `scripts-live/` (`03429012`) `pass=61 fail=12` (11 tied to a finding); `scripts-live-0515/`
(`250935ae`) `pass=59 fail=14` (13 tied). On those two older sets "B6 setup" fails without a finding tag: its last clause asks
for the batch row's plan to hold chat and frontend, which is FINDING-1 itself there.

| Finding | On `a2fccc8f` | Arms |
|---|---|---|
| FINDING-1 (a batch plans its tail only) | does not reproduce | P1, P2, P3, B3, B4 pass |
| FINDING-7 (integration bisect credits an unplanned member) | does not reproduce (a red batch now splits to singles) | B1, B2, B2n pass |
| FINDING-8 (integration credits without a cover record) | does not reproduce | B6 and its control pass (new arm) |
| FINDING-2 (cover record keyed by the tail tree) | **reproduces on main (F7) and on integration (B5, new arm)** | F7, B5 fail |
| FINDING-3 (fallback only on `UNION-ERROR`) | reproduces | F6 fails |
| FINDING-4 (stall guard holds a tested tip) | reproduces | I8 fails |
| FINDING-5 (route B stuck on a batch credit) | reproduces | H5 fails |
| FINDING-6 (`PLAN-PAIRS-MISSING` is a log line) | reproduces | P4 fails |

"Does not reproduce" means by these arms, on a copy, with stub rows; no real batch row has run on this script. Batch size is
0 on both branches, so none of the five open paths can run today.

**Arm B5 (FINDING-2 on integration), what it does.** Every step but the marked ones is the chain's own. (1) Four members,
`UNION_BATCH_N=4`: one batch row on the tail tree; one cover record listing all four member trees. (2) The test marks that
row red: the chain launches singles for #1, #2, #3. (3) The test marks them passed: the chain leaves #5 out (`CHAIN-SKIP`).
(4) The test removes the red row's status file (a person re-running a flake): the chain launches #5 alone on the SAME tail
tree ("batch of 1: members 4..4"); the real planner's answer for that row is `UNION-NOTHING` (a docs change), and a second
cover record is written for the same tree listing only the tail. (5) The test marks that row passed and removes #3's status
file (its row was cleared, as in F7): the chain credits #3 `PASS-BATCH ... (prefix 1 of 2)` from the lone row, on the
strength of the first record, which is still within its 24 h life. A frontend change is credited by a row that planned
nothing. The safe behaviour the arm asks for: `NO-CREDIT` and #3's own union. Does not prove: that step (5)'s precondition
(a member's status file gone while the tail's is PASS) arises on the real chain; F7 has the same precondition.

**Arm B6 (FINDING-8), what it does.** #1 already holds its own PASS, so the batch is members 2..4 and its plan holds chat and
frontend but not the backend workspace. The test then removes #1's status file and marks the batch row passed. On
`a2fccc8f`: `NO-CREDIT #1 ... did not plan this member`, #1 gets its own union, and when that passes #2 and #3 are credited
from the batch that planned them (the control). On `03429012` and `250935ae`: #1, #2 and #3 are all credited from the batch
row (reproduces).

## FINDING-8 (LOW; reported by the script's owner, lane 9, from the review of its own base fix, 6 Dec)

Integration batch credits have no cover record. Main checks `union/batch-covers.txt` (`union-chain.sh:249` at the time of the
report), but integration credits g+1..pk-1 from whatever PASS is at pk. If a status file in front of the window changes
between launch and credit, a member can be credited from a union that never planned it. It matters only while batching is
on. Status per the owner: its staged base fix records covers for integration batch launches and applies the main cover
check on both branches; this closes when that swap is live. **Arm B6 covers it; on the 08:16Z swap it does not reproduce.**

## FINDING-2, wider reach (observer, 6 Dec 06:17Z, from its read of lane 9's one-swap base fix)

Once the base fix records covers for integration batch launches too, FINDING-2 applies on the chat branch as well as main:
covers are keyed by the tail TREE, so a batch that launched and then died can lend its cover to a later single on the same
tree. It cannot fire while the batch size is 0. Listed by the XO as required on both branches before batching returns.
Arm F7 covers main; **arm B5 is the integration variant, and it reproduces on the 08:16Z swap** (results section above).

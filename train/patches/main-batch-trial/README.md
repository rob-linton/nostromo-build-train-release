# Main-branch batching trial: offline arms F to I (and P)

Offline tests for the four paths of the build train's main-branch batching (K0, operator's 5 Dec condition of a trial) that
no test covered, plus one arm (P) added when the reading showed the planner needed checking. Written Sun 6 Dec 2026 (UTC).
Nothing live was written, started, stopped or signalled; no gh, ssh, aws, sudo or cargo ran. Nothing here is committed.

**Result in one line:** the four paths behave as their code comments say in the main cases (56 checks pass), and the trial
found six defects (8 checks fail, each tied to a numbered finding below). The most serious one is not in arms F to I: a
batch union plans only its LAST member's change (FINDING-1), and that is already happening on the integration train today.

## Files

| File | What it is |
|---|---|
| `test-main-batch-paths.sh` | the arms: plain bash, `PASS`/`FAIL` lines, `RESULT pass=N fail=M`, exit 1 on any FAIL |
| `scripts-live/` | plain `cp` copies of the five live scripts, with `MANIFEST` (sha256 of each, re-read against the live file) |
| `last-run.out` | output of the arms on `scripts-live/`, 05:26:26Z to 05:26:55Z |
| `k0-on-live.out` | output of the other lane's arms A to E on `scripts-live/`, 05:21:59Z |
| `README.md` | this file |

Run: `bash test-main-batch-paths.sh [<script dir>]` (also `MBT_SC=` or `K0_SC=<dir>`; default `./scripts-live`). The dir must
hold `union-chain.sh` and `union-status.sh`; the other three are taken from it when present, else from `./scripts-live` (a
`NOTE` line says so). It writes only under `mktemp -d` (base `MBT_TMP`, else `TMPDIR`, else `/tmp`) and removes it on exit.
Every run reported here was made inside `bwrap --ro-bind / /` with only the scratch folder writable, so a stray write to
`/var/tmp` would have failed instead of landing.

## Scripts the arms ran against (sha256, copies taken 05:15:23Z, live files re-checked equal at 05:26:55Z)

| Script | sha256 | Live source |
|---|---|---|
| `union-chain.sh` | `6946b08cc38e4b5fcab06afe75483ce7920f6ae46d362b14e16b6f4acad683ee` | `/var/tmp/lane-nine/union-chain.sh` |
| `union-status.sh` | `f70e2080f29ab3aa1c02c134470957c9b7e30e10d8774dacfb55b7837c464203` | `/var/tmp/lane-nine/union-status.sh` |
| `batch-preflight.sh` | `20e58676934d7c376df8daeb0aa9767da262ee5b34886b16c777a8597d5fd435` | `/var/tmp/lane-nine/batch-preflight.sh` |
| `union-check.sh` | `fe635d2156d47f0142da2d18e8d91555cee08e030c1c72b0604949fcea14d3e7` | `/var/tmp/lane-nine/union-check.sh` |
| `automerge.sh` | `0fb6c1e1ec9725a4d03bad1606b8806bf49c73bdfa8236e0a2e5fb0e8bcadb2f` | `/var/tmp/example-lane/rr/automerge.sh` |

Difference from the copies the other lane tested (`/var/tmp/lane_six/batch-trial/scripts/`, `c42fcf68` and `8487053e`): three lines
in `union-chain.sh` (386ff09, 80b35cc, 4f0fe09) and one arm in `union-status.sh` (36a37,39), all for the new `WAITING` status
(a waiter unit asks for the row; checked with `systemctl --user is-active`). No main-batch line differs. The arms give the
same 56/8 result on the `c42fcf68` set (`K0_SC=/var/tmp/lane_six/batch-trial/scripts`).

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

## Results

| Run | Scripts | Result |
|---|---|---|
| arms F to I + P, 05:26:26Z to 05:26:55Z (`last-run.out`) | `scripts-live/` | `RESULT pass=56 fail=8 (of which tied to a finding: 8)`, exit 1. Every FAIL is one of F6, F7, H5, I8, P1, P2, P3, P4; the guard check passed |
| same arms | `/var/tmp/lane_six/batch-trial/scripts` (`c42fcf68`) | the same 56 / 8 |
| arms A to E, 05:21:59Z (`k0-on-live.out`) | `scripts-live/` | 15 PASS, 0 FAIL, `TEST-K0-MAIN-BATCH PASS`, exit 0: the five known paths hold on today's live code |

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
plan a member other than through F5, and the integration post-merge tip check.

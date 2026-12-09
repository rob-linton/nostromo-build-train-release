# The host read: what a decision costs, and the proposal to cut it

Written 7 Dec 2026 07:54Z by the build-train session, on the first night under the v3 engine. Status: **live. The engine was swapped in at 08:48:39Z on 7 Dec and the lean read switched on at 09:05:00Z**
(see "The swap, live" and "The lean flip, live" at the end). Read by: the observer first, then the XO.
Nothing here touches the load hold (90), the cap on full test-suite rows (5) or any pacing file.

## What was measured (7 Dec, both build hosts, 96 cores each)

Every call to the slot picker, by the old bash picker and by the engine alike, reads each host over ssh with one
command (`rr/slotpick.sh` line 198; `pick.py` `RCMD`), one host after the other. Timed on the hosts, each part alone,
at 07:48Z:

| part of one host read | worker_a (24 slots) | worker_b (36 slots) |
|---|---|---|
| ssh login | 0.5 s | 0.5 s |
| lock files (`grep`, `date`), per slot | 0.08 s | 0.17 s |
| `ls ~/review_lane-<slot>/remote-target-l6/debug/deps \| wc -l`, per slot | **1.94 s** (1,436,610 entries listed) | **6.79 s** (2,035,753 entries) |
| `vmstat 1 2` (the iowait figure) | 1.01 s | 1.01 s |
| counting full-suite rows (`find` + `grep`, 117 to 140 scripts) | 0.22 s | 0.28 s |

*Note, 9 Dec 2026, on the two slot counts in the table's heading.* The picker's slot lists are 22 on worker_a and 24
on worker_b (`train/sched/pick.py`, `I1` and `I2`), and they were the same when this was written (the file at commit
revision-3f032c0e2, the last before 08:00Z on 7 Dec). So "24 slots" and "36 slots" are not the picker's lists. What they
counted is not recorded here and has not been verified: the per-slot timings were taken on the hosts by hand. The
figures in the table are left as written.

That is the 9 to 12 s a decision takes (median 9.3 s in the engine's first ten minutes, 22 to 37 s when the hosts were
busy). The directory listing is about 70% of it.

**The listing's result is not used.** The count (`W`) appears once in the score: `[ W >= 1000 ] || n += cm`
(`slotpick.sh` line 361, `pick.py` line 1058), where `cm` is the cold-slot penalty, `SLOTPICK_COLD_MIN` for worker_a
and `SLOTPICK_COLD_MIN_WORKER_B` for worker_b. Both default to 0 since 2 Dec (`slotpick.sh` lines 125 to 127). Census
of the live launcher folders on 7 Dec 07:52Z: the only scripts that set either variable are three test scripts and
`sp-live-ctl.sh`, and every value set is 0. So every decision lists about 3.5 million directory entries across the two
hosts to add zero. The count also appears in the pick's log line (`of queue/deps b=1/61234`), which nothing parses for
that part (`slot-mover.py` reads the loads from the same line).

**The reads arrive in waves and are a visible part of the load they then read back.** About 130 to 140 launchers ask
every 30 to 45 s, about 150 decisions a minute. Sampled on worker_b every two seconds at 07:50Z (1-minute load 72 to 77),
runnable or blocked threads by program: postgres 20 to 44 (the base: the tests' database backends); `ls` 0, then 11, 44,
41, 21, then 0, then 12, 12, 18, 36, with 33 to 80 ssh sessions open at once. At 07:49:06Z, with the load at 102.9: 97
ssh sessions and 91 `vmstat` processes at the same instant.

**The load figure is not CPU demand.** `/proc/pressure/cpu` on worker_b at 07:50:24Z, with the 1-minute load at 76:
`some avg10=0.55 avg60=4.40 avg300=4.24`, that is, some task waited for a CPU 4.4% of the last minute. The observer's
ten-minute idle averages were 38 to 54% on both hosts. Today the placement file set itself aside at a 5-minute load of
92.01 (07:42:11Z) and the charge table at 96.61 (03:19:34Z).

**Which number the hold reads.** The read prints `HOSTLOAD <1-minute load> <cores> <iowait %> <5-minute load>`. The
1-minute and 5-minute loads come from `/proc/loadavg`. Only the iowait figure comes from `vmstat 1 2`. The load hold
reads the 5-minute load; the "hot host" rule reads the 1-minute load, the cores and the iowait figure. So removing the
listing changes no input of any rule; removing `vmstat` would change the hot-host rule's input and is NOT in step 1.

## Hypothesis to test (the observer's, 7 Dec; not a finding)

A loop: every waiter's poll costs a host read; the reads raise the load figure the hold and the revert bars read; a
higher figure holds more starts; more rows wait; more reads. If so, with the read made cheap and no pacing setting
touched, starts per minute rise and the 1-minute load falls. That is the before-and-after the trial is built around.

## Step 1 (proposed): no listing when it cannot matter

- A new settings file, `rr/SCHED-V3-READ`, read by the engine. Absent: the engine's host command is today's, byte for
  byte, and nothing else changes. `mode lean`: for a call whose two cold penalties are both 0, the host command prints
  0 for the count instead of listing the folder; for a call with either penalty non-zero, the listing is done as today.
- In lean mode the command also prints one more line, `PSI <cpu some avg10> <cpu some avg60> <io some avg10>`, which
  the engine writes into its decision log beside the loads. **Logged, never acted on.**
- In lean mode the cached load file `~/.slotpick-hostload`, which today is read at any age if it exists (it does not
  exist on either host), is read only when it is 15 s old or less; otherwise the figures are computed as today,
  `vmstat` included. This closes a way for a stale figure to sit in front of the hold; it is not a use of the cache.
- Expected (to be measured, not promised): a decision from about 10 s to about 4 s (the two logins, two `vmstat`
  seconds, the small parts); 3.5 million directory entries a decision no longer listed; the `ls` waves gone.
- The pick's log line reads `queue/deps b=1/0` in lean mode. Nothing parses that part.

### What the tests must show before anyone is asked for a minute

1. With `rr/SCHED-V3-READ` absent, the new engine equals the installed engine (revision-291d6e3dc) on every scenario of the
   differential: same answer, same exit code, same ledger bytes, same waiter file (`diff-test.py --ref-engine`).
2. With `mode lean` and both penalties 0: every decision equal to the full read's on the same host state, the pick
   line differing only in the `/W` figures; and the command sent to the host contains no `ls`.
3. With `mode lean` and a non-zero penalty (each variable in turn): the command sent is today's, with the listing, and
   the decision equals today's, a cold slot penalised.
4. The two commands, run against a made-up home folder, print the same lines in the same format except the count column
   and the added PSI line; a cached load file 16 s old is ignored and one 15 s old is used.
5. One-line faults planted in each of the above are caught (the mutant runner).
6. The engine's existing suites unchanged and passing.

## Step 2 (weighed, not proposed yet): one shared reading

One process on the fleet box reads each host every few seconds and every caller uses that reading. It removes the waves
and the logins entirely (a decision in tens of milliseconds, as in shadow). The safety question is a stale figure in
front of the hold. Bound proposed when it is built: a reading older than 10 s is not used and the caller reads the host
itself, as in step 1; note that today's decision already acts on a reading 9 to 12 s old by the time it answers. A slot
taken since the reading is already covered by the picker's own ledger (recent picks are counted per slot). It needs a new
service and new engine code, and its own proposal with the step-1 figures as its "before".

## The install route (step 1), without two hours back on the old picker

- **Same hash:** the picker `rr/slotpick.sh` revision-770b23885 (lane 6's file) is not touched.
- **New hash:** the engine. Its decision code is unchanged; the diff is the host command's composition, the PSI line's
  parsing and logging, and the reading of `rr/SCHED-V3-READ`.
- The switch-on tool's gate asks for two hours of shadow on the installed pair. The shadow cannot test this change (in
  shadow the engine is handed the picker's own readings and makes no read), and two hours of shadow means two hours
  without the engine and so without the asking-head rule. Proposed instead, as a new, separate path in
  `install-engine.sh`, for the observer to read as its own diff: `--swap-equal`, allowed only when (a) the engine being
  replaced is the one named in `rr/SCHED-V3-ON`, (b) the tool itself has just run the differential between that engine
  and the new one with no settings file of the new kind present and found no difference on at least 300 scenarios,
  and (c) no fallback log exists. It then switches off, installs, and switches on, in that order, so the old picker
  decides for the seconds in between; one CHANGES line names both hashes.
- `rr/SCHED-V3-READ` is created afterwards, at the XO's minute, as its own step, with its own before-and-after: decision
  time, `ls` and ssh sessions on the hosts, 1-minute and 5-minute loads, CPU pressure, starts per minute. Undo: remove
  the file.

## The fallback (lane 6's picker)

Unchanged for now. If the engine sets itself aside, the bash picker decides with today's full read, as it did until
06:32Z today. The same one-line change in `rr/slotpick.sh` line 198 is lane 6's, as a diff against live, and can ride
with the gate-row guard's install; until then the fallback is slower and correct.

## Not in this proposal

The load hold's level; the cap of 5; the placement rule (off until the load is understood); the charge table.
Whether 90 is the right number is a question for the Captain with a day of pressure figures beside the load.

## What is built (7 Dec 08:08Z, race fix 08:30Z; branch `host-read`, commit revision-f82c06233; nothing installed)

| file | installed / main | branch `host-read` |
|---|---|---|
| `train/sched/pick.py` (the engine) | revision-291d6e3dc | revision-ceb73ec4c |
| `train/sched/install-engine.sh` | revision-6155dd725 | revision-e9975dc7a at the swap (revision-2a80d239b before the race fix; revision-d0b405019 after a read-back wording fix) |
| `rr/slotpick.sh` (lane 6's picker) | revision-770b23885 | not touched |

The two diffs for the observer's read, and the test output, are in `~/train-v3/evidence-host-read/`:
`engine-revision-291d6e3dc-to-revision-ceb73ec4c.diff` (131 lines), `install-engine-swap-equal.v2.diff` (137 lines; the first version, 99 lines, is kept beside it),
`diff-test-two-options.diff` (73 lines), `test_read.out`, `read-mutants.out`, `swap-equal-test.out`,
`existing-suites.out`, `differentials.summary` with one file per differential.

**The engine diff, in words.** (1) The two cold penalties are computed by one function, `cold_penalties`, used by the
decision (where the same three lines stood) and by the read. (2) `RCMD_LEAN` is built from `RCMD` by three replacements,
each asserted to occur exactly once: the listing becomes `0`; the cached load file is used only at 15 s old or less; a
`PSI` line is printed before the closing line. (3) `read_params` and `read_is_lean`: only a first non-comment line
reading exactly `mode lean`, and only when both of the call's penalties are 0. (4) `read_hosts` passes that to
`read_host`. (5) The decision parses a `PSI` line into its log record and marks the record `read: lean`; both fields
are written to the decision log only when the lean read was used, so a full read's log line is unchanged. No rule
reads either.

**The observer's five conditions (7 Dec 18:56 AEDT) and where each is met.**
1. *Absent = today's command, checked as a string.* `test_read.py` holds the fingerprints of the command the installed
   engine composes (taken from `~/train-v3/sched/pick.py`, revision-291d6e3dc) for four slot lists and of its template, and
   checks them twice: against the new engine's `RCMD`, and against the command actually handed to the ssh helper's
   stand-in on a call with the settings file absent. (The differential does run the real command too: its stand-in
   helper executes it with HOME set to a made-up host folder. The string check is there all the same.)
2. *`--swap-equal` as its own diff.* Built as a separate path; the shadow gate of `--switch-on` is untouched. It runs
   the differential itself, between the pinned file and the source file, with the texts of `rr/SCHED-V3-HEAD` and
   `rr/SCHED-V3-PLACE` as they are at that moment on BOTH sides (`diff-test.py --settings-both`), 300 scenarios (only a
   folder that is not the live one may ask for fewer), and refuses on anything but `equal=300 diverging=0`. It also
   refuses when the flag is absent or names another engine than the pinned one, when a fallback log or a tripped flag
   exists, when the guard is not running, when `rr/SCHED-V3-READ` already exists, when the picker lacks the current
   hand-over lines, or when anything moved while the differential ran. Then flag off, install (the old engine kept as
   `pick.py.prev`), flag on with the new hash; one CHANGES line names both hashes and the differential's result. It
   reads back: the flag and the pinned hash; that `rr/SCHED-V3-HEAD` is present and unchanged; the guard's state and
   whether its start time moved; the fallback log and tripped flags; and, within 90 s, that the first decisions of the
   new engine carry the head rule. **This path is for an engine whose diff the observer has read and whose minute the XO
   has named. The tool cannot check that; the run sheet does.** `swap-equal-test.py`: 13 cases with the real
   differential (two swaps, one refusal for an engine that decides differently, ten other refusals).
3. *The engine diff read against the installed file.* It is the first file listed above; both hashes are in its name.
4. *Other readers of the count, and other listers of the folders.* `slot-mover.py` line 72 reads the pick line with
   `re.search(r"load5((?: [a-z0-9]+=[0-9.?]+)+)", line)`: the loads only. Census 08:06Z of the live script folders for
   anything naming a slot's `debug/deps`: the picker; `prio_move.py` line 216 (its own listing of every slot, not running
   and in no unit); `loadprobe.sh` and `hogprobe.sh` (lane 6's hand probes, last touched 3 Dec, not running);
   `sp-live-ctl.sh` (a copy of the picker under test control); the rest are row scripts that build in the folder. On a
   timer today, then: every call of the picker (launchers, the cover loop, the placer, the slot mover), and the
   observer's own train check, which it is changing to a first-entry test. This repository's watchdog, collectors and
   sampler do not list the folders.
5. *The lean flip is its own measured step*, at least 15 minutes clear of any other train change (lane 6's placer fix
   and the gate-row guard's install included), with: decision time, decisions per minute beside starts per minute, `ls`
   and ssh sessions on the hosts, both loads, CPU pressure. If starts do not rise when the read gets cheap, that is said
   plainly and the loop hypothesis is dropped.

**Test results** (the evidence files carry the lines): `test_read.py` 11 tests pass; `read-mutants.py` 20 of 20
one-place faults caught; `swap-equal-test.py` 13 cases pass; the engine's existing suites pass on the new file
(`test_decide` 52, `test_place` 38, `test_head` 20). The four differentials against the installed engine (settings
file absent, 300 scenarios; lean, 300; the live head setting on both sides, 300; lean with the live head setting, 200)
are recorded in `differentials.summary` when they end.

## A correction recorded here because this document's figures came out of it

At 07:44Z this session told the XO and the observer that worker_b's load spike was [private quotation omitted]. That was read from a sampler that counted any process whose command line named a slot folder, and the
picker's own `ls` of every slot's build folder does. Withdrawn at 07:51Z. The sampler now groups by program and by the
folder a process runs in (`train/bin/measure/load-sampler.sh`), and counts lane 9's offload route (jobs no slot holds)
under its own heading. What a full-suite row itself costs is measured by that sampler from now; one sample at 08:07Z
did show two full-suite rows with 39 and 21 runnable threads of their own (a compile and link phase) at a load of 69.

## The race at a flag-off (found by the observer reading the picker, 7 Dec 19:13 AEDT), and how the swap closes it

A caller of the picker tests for `rr/SCHED-V3-ON` (`rr/slotpick.sh` revision-770b23885, line 42), then reads the flag's engine name
and hashes the engine file (line 46). If the flag is taken away between those lines it reads no name; if the engine
file is replaced between the read and the hash it reads the old name beside the new file. Either way it takes the
mismatch branch (line 64, exit 112), APPENDS a line to `rr/sched-v3-fallback.log` (line 66) and tries to move the flag to
`.tripped` (line 67). With no flag there the move does nothing. **With a new flag already written, it sets the NEW engine
aside.** The same holds for a decision already running on the old engine that fails after the new flag exists.

What `--swap-equal` does about it (`install-engine.sh` revision-e9975dc7a):
1. After the flag is set aside it waits at least 3 s, then until no engine process that started before the flag-off is
   still running, at most 90 s. The bash picker decides throughout.
2. Before the new flag is written it reads the fallback log. Lines stamped at or after the flag-off with `exit=112` and
   the "names engine ... but the installed engine is ..." reason are this race: when the log holds only such lines it is
   renamed `sched-v3-fallback.log.flag-off-<stamp>` and the count printed. Any other line: the tool stops with the flag
   OFF and the new engine pinned, and says the bash picker decides.
3. Two seconds after the new flag it checks again: flag present, no tripped flag, no fallback log; otherwise it says
   PROBLEM AFTER THE SWAP and exits 4.
**A fallback line stamped at a flag-off is therefore expected**, at a swap and at a plain `--switch-off` (which now waits
3 s and sets such lines aside the same way). It is not an engine fault.

Who reacts to the fallback log (read from the code): the guard never reads it (it writes it when it sets the engine
aside itself); the watchdog's SCHED-V3-TRIPPED warning needs a tripped FLAG file and the engine not deciding, and uses
the log's last line only as its text. This repository's own tools refuse while the log exists, which is why the expected
lines are moved aside.

Shown (`tests/swap-race-test.py`: eight caller loops through the real hand-over lines of the installed picker file, the
engine's path the one string changed; 7 Dec 08:17Z to 08:28Z, evidence files `swap-race-test.out`,
`swap-race-slow-hash.out`):

| callers | off window | runs | result |
|---|---|---|---|
| ordinary | as built | 8 | 8 clean (566 to 809 picker calls a run) |
| ordinary | removed | 12 | 0 hit the race: the picker's own window is a few milliseconds, so this did not show it |
| their hash slowed by 0.4 s | removed | 6 | 6 ended with the tool reporting the problem; in 5 the new engine had been set aside |
| their hash slowed by 0.4 s | as built | 8 | 8 clean: flag names the new engine, no tripped flag, no fallback log |

`swap-equal-test.py` is 15 cases: the two added ones write a line into the fallback log the instant the flag
disappears (the expected kind: the swap completes and the line is kept in its own file; a real fault: the tool stops
with the flag off).

## Comparisons against the installed engine (all ended 7 Dec 08:25:06Z; `differentials.summary`)

| run | seed | scenarios | equal |
|---|---|---|---|
| settings file absent | 2026 | 300 | 300 (byte for byte, counts included) |
| the live head setting (`mode on`, `asking 119`) on both sides | 2028 | 300 | 300 |
| lean | 2027 | 300 | 300 (in 221 the reference pick line carried a real count, taken out of the comparison) |
| lean with the live head setting on both sides | 2029 | 200 | 200 (143 likewise) |

The 47 call forms through the installed hand-over lines with the new engine deciding: PASS (08:13:11Z). Not re-run: the
differential's own 37-mutant check (hours; its two new options are off by default); the observer asked for it overnight,
before the lean read is relied on for a day.

## The swap, live (7 Dec 2026, 08:48:39Z)

On the XO's start minute 08:44:00Z, after the observer's read of both diffs (19:13 and 19:32 AEDT).
`install-engine.sh --swap-equal` (revision-e9975dc7a) ran its own comparison under the live head setting on both sides:
`DIFF-TEST seed=1796633040 scenarios=300 equal=300 diverging=0` (08:44:00Z to 08:48:31Z). Flag off 08:48:31Z, on
08:48:39Z: **8 seconds**, in which the bash picker decided and the head rule was off (rr/CHANGES.md says so). No
engine process started before the flag-off was still running; no caller was caught inside the hand-over lines (no
fallback line); the 2 s re-check passed. Read-backs: flag and pinned engine revision-ceb73ec4c, the previous engine kept as
`pick.py.prev` (revision-291d6e3dc), `rr/SCHED-V3-HEAD` unchanged (`mode on`, `asking 119`), the guard active and not
restarted. The observer verified the same on disk at 08:49:20Z. The whole output is `swap-live-output.txt`.

First minute from the flag-on (08:48:39Z to 08:49:54Z): 213 decisions, 212 holds and 1 start, no other exit code;
decision time median 10.1 s, 90th percentile 11.0, worst 12.0; no lean read (the file was absent); the head rule on
all 54 lines that reached the ordered stage.

One wording fault found in the live run and corrected (revision-566e62a1e, the tool is now revision-d0b405019): the last read-back said
"31 decisions by the new engine since the swap" but counted from the flag-off, so it included decisions that had
started on the old engine. It now prints how many started after the flag-on.

The lean flip (`rr/SCHED-V3-READ`, `mode lean`) is a separate step at the XO's minute, at least 15 minutes after the
swap and 15 minutes clear of any other train change, with `read_trial.py`'s table before and after.

## The lean flip, live (7 Dec 2026, 09:05:00Z), and its before-and-after

`rr/SCHED-V3-READ` (`mode lean`) was written at 09:05:00Z on the XO's minute, 16 minutes after the swap and with no
other train change in the 15 minutes before (the XO held lane 6's and lane 9's work for it). The lean command had been
run once against both real hosts beforehand, read-only (08:33:54Z): the same lines as the full command except the count
column (0) and the added PSI line, about 1.7 s a host.

The first lean decision as logged (09:05:16Z): `"read": "lean"`, loads worker_a 65.04 and worker_b 35.76,
`"psi": {"worker_a": [3.32, 3.2, 2.56], "worker_b": [0.0, 0.03, 3.4]}` (cpu 10 s, cpu 60 s, io 10 s), 3,794 ms.

`read_trial.py`, 15 minutes each side (`lean-trial-before-after.txt`):

| | before, 08:50:00Z to 09:05:00Z | after, 09:05:00Z to 09:20:00Z |
|---|---|---|
| decisions | 2,421 (161 a minute) | 1,996 (133 a minute) |
| starts | 19 (1.27 a minute) | 23 (1.53 a minute) |
| decision time, s: median / 90th / worst | 10.1 / 12.0 / 18.5 | 3.8 / 4.3 / 11.6 |
| decisions on the lean read | 0 of 2,421 | 1,967 of 1,996 |
| holds by kind | PACE 1,329, WAIT 1,073 | WAIT 1,175, PACE 798 |
| worker_a 1-minute load: mean / highest | 55.5 / 80.1 | 43.9 / 75.7 |
| worker_a 5-minute load: mean / highest | 56.2 / 64.3 | 48.1 / 65.0 |
| worker_a CPU pressure %: median / highest | 0.8 / 3.6 | 0.1 / 3.1 |
| worker_a `ls` processes at a sample: mean / most | 4.5 / 18 | 0.0 / 0 |
| worker_a ssh sessions at a sample: mean / most | 12.0 / 34 | 4.1 / 11 |
| worker_b 1-minute load: mean / highest | 45.1 / 76.8 | 39.0 / 61.2 |
| worker_b 5-minute load: mean / highest | 45.6 / 54.7 | 36.8 / 49.7 |
| worker_b CPU pressure %: median / highest | 0.2 / 2.0 | 0.1 / 1.1 |
| worker_b `ls` processes at a sample: mean / most | 10.1 / 46 | 0.1 / 1 |
| worker_b ssh sessions at a sample: mean / most | 18.1 / 62 | 4.6 / 7 |

No sample over 96 cores in either window; no fallback log, no tripped flag, no exit code other than hold and start.
The 29 decisions not on the lean read after the flip were calls already inside their old read at 09:05:00Z (the after
window's worst time is one of them; the lean reads' own worst was 5.7 s).

**What it shows.** The cost of asking fell as forecast: a decision in under 4 s instead of 10, the listing processes
gone from the hosts, ssh sessions down by about two thirds.
**What it does not show.** That starts rise. 19 against 23 in two quiet quarter hours is not a rise anyone can claim;
with both hosts in the 40s and 50s against a hold of 90, pacing limits starts and the read does not. The loads are
lower on every line, in the direction the loop hypothesis predicts, and the rows running were not the same, so that
proves nothing either. The observer ruled (7 Dec 20:07 AEDT) that the hypothesis is neither dropped nor confirmed on
this pair: it is judged on the next busy stretch (a host over 80 on the 1-minute figure with over a hundred launches
waiting), against 07:25Z and 07:40Z, by starts a minute and the share of holds that are load holds; and if a day
passes without such a stretch because the read itself was the spike, that is said too.
**Not explained:** decisions a minute fell (161 to 133) though each call got shorter; the count of launches waiting was
about the same (123 and 121).
**What it leaves for the next proposal:** pacing (the 120 s gap and the 300 s charge) is now plainly the main brake on a
quiet train, which is the case the placement rule was built for; its next version has honest inputs (no listing waves in
the load, the pressure figure in the log) and one design point from 07:42Z (its own bar took it out while it was only
observing).


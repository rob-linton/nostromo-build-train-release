# The host read: what a decision costs, and the proposal to cut it

Written 7 Dec 2026 07:54Z by the build-train session, on the first night under the v3 engine. Status: **proposal; the
engine change is being built in this repository and is NOT installed.** Read by: the observer first, then the XO.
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

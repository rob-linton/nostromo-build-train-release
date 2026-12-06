# train/sched: the slot picker as one tested decision engine

`pick.py` answers the question every launch script asks ("which slot does this row start on, or must it wait?").
It is a behavioural port of the bash picker `rr/slotpick.sh` in its union0 version
(`/var/tmp/lane_six/stage-union0/slotpick.sh.new`, sha256 `4d9ed827ec3a…`). **No rule was changed.** Line numbers written
`bash:NNN` below, and in the comments of `pick.py`, are lines of that file.

Status on 6 Dec 2026: built and tested on stub hosts only. Nothing here has run against the live ledger, the live
waiter file or a real build host, and no flag file has been created anywhere. (The live control files, ledger and
waiter file were read, to copy them for `tests/live-replay.py`.) At 06:30Z the live `rr/slotpick.sh` had the same
sha256 as the union0 file this port follows.

| File | What it is |
|---|---|
| `pick.py` | the engine: Python 3 standard library, one file |
| `slotpick.sh` | a shim with the picker's name and interface; it runs `pick.py` |
| `handover.diff` | 33 added lines for the bash picker: the hand-over (`SCHED-V3-ON`) and the shadow (`SCHED-V3-SHADOW`) |
| `tests/run-parity.sh` | the five oracle suites on the bash reference, the engine and the patched bash picker |
| `tests/diff-test.py` | differential test: random scenarios, bash picker against engine, byte for byte |
| `tests/live-replay.py` | the same comparison on copies of the live control files, ledger and waiter file |
| `tests/mutation-check.sh` | shows that the differential test can fail: 30 one-rule mutants of the engine |
| `tests/test_decide.py` | 50 unit tests of the pure decision function |
| `tests/handover-test.sh` | 32 arms: the hand-over, its fail-safe, the overload rule, the shadow, bash and engine side by side on one lock |
| `tests/avoidd-engine.sh` | the avoid suite's seven cases through the picker's interface (see "The oracle") |
| `tests/arm15.sh`, `tests/gap-boundary.sh` | arm 15 of the ordered suites alone at a chosen part of a second; the same decision with the clock pinned |
| `tests/timing.sh` | time per call, bash against engine |
| `tests/fixture.sh` | the stub-host fixture the tests share |

## Design

One call runs three stages. Only the first reads, only the last writes.

**1. Inputs** (`gather`, `read_hosts`, `read_locked`):

- the arguments (slot letters) and the environment: every `SLOTPICK_*` variable the bash picker reads, with the same
  defaults and the same "not a number means the default" rules;
- the control files beside the called `slotpick.sh` (`$(dirname "$0")`, handed over as `SCHED_V3_DIR`):
  `SLOTPICK-PAUSE`, `SLOTPICK-AVOID`, `SLOTPICK-AVOID-DB`, `SLOTPICK-AVOID-DB.d/*`, `SLOT-EXCLUSIVE`, `PICKER-ORDERED`,
  `class-release.txt`, `class-members.txt`, `class-onething.txt`, `class-ready-prs.json`, `LOAD-HOLD`, `TL-CAP`,
  `PICK-GAP`, `PICK-CHARGE-BY-KIND`, `PRIO-PRS.txt`, `PICK-LOAD-WEIGHT`, `SLOTPICK-I3-DBCAP`;
- each host's slot state and load, through the same helper (`SLOTPICK_BH`, default `/var/tmp/lane-fleet/bh.sh`) with
  the same arguments: `timeout 40 bash $BH <host> run <command>`, one retry, outside the lock. The command text is
  byte-identical to the bash picker's (tested: `handover-test.sh` arm L);
- under the ledger lock (`flock` on `$SLOTPICK_LEDGER.lock`, wait `SLOTPICK_LOCK_WAIT`, the same lock file and the
  same kind of lock as the bash picker's fd 9, so the two can run side by side: arm K): the ledger, the waiter file,
  the pacing files and one reading of the clock.

**2. The decision** (`decide_steps`, wrapped by `decide`): a pure function. It gets `Inputs`, `HostState` and
`Locked` and returns a `Decision`: the answer (`out`, `rc`), the ordered list of effects, and the facts for the
decision log. It opens no file, runs no command and reads no clock (unit-tested: `test_decide_is_pure`). It is a
generator only so that the caller can do the two reads at the same points as the bash picker (hosts, then the lock);
`decide()` runs it from complete state for tests.

**3. Effects** (`apply_effects`, `main`), in this order: set-aside of a pacing file (rename); the ledger lines in ONE
write (an append, or one atomic replace when the pick trims the ledger to 600 lines); the waiter file in ONE atomic
replace; the decision-log line; stderr; stdout; exit code.

## The contract kept

- **stdout**: nothing, a slot, `PAUSED`, `HOLD` or `HOLD-FASTPOLL`, each under the bash picker's conditions
  (`HOLD` only for `SLOTPICK_HOLD_OK=1`, `HOLD-FASTPOLL` only for the ordered head that set `SLOTPICK_FASTPOLL_OK=1`).
- **exit code**: 0 (a slot; or nothing printed: every candidate avoided, or no known letter), 3 (paused; no
  readable queue), 4 (held: retry). Those are the only codes the bash picker returns (bash:43, 53, 58, 168, 185, 277,
  279, 326, 334). The engine adds one: **111**, its own fault, with nothing on stdout.
- **stderr**: the same `slotpick:` lines, in the same order, with the same text (the engine prints them together at
  the end). Bash's own error reports (an invalid pattern in a control file, a non-number in a `[ ]` test) are not
  reproduced.
- **ledger** (`SLOTPICK_LEDGER`): pick lines `<slot> <epoch>`, `# <epoch> CHARGE <slot> <charge>` before a pick
  when `PICK-CHARGE-BY-KIND` is on, a `# <epoch> <text>` line for every `slotpick:` stderr line, trimmed to its last
  600 lines at the same point of a pick (the pick's two closing lines land after the trim, as in bash).
- **waiter file** (`SLOTPICK_WAITERS`): `id class enq seen pid lastwait hint`, tab-separated; the same pruning
  (seen older than `SLOTPICK_WAITER_STALE_S`, pid gone), upsert, rank, drop on a pick, and WAIT stamp.
- **control files**: malformed means off or the default, exactly as in bash; `PICK-GAP` and `PICK-CHARGE-BY-KIND`
  are set aside (`<name>.reverted-<UTC>`) with one `GAP-REVERT` / `CHARGE-REVERT` line when a read host's load5 is
  over their `revert-over` line. Those two are the only self-reverts in the picker; the ordered picker has none.
  (When the hand-over runs the engine it does NOT perform them: see below.)
- **bash and awk arithmetic** is reproduced where it decides something: awk's "looks like a number" comparisons
  (a ledger slot `09` counts for slot `9`, a waiter id `42.0` equals `42`), `%.2f` sums of charges, octal for a
  leading 0 inside `$(( ))` but decimal inside `[ -gt ]`, `read` dropping a last line with no newline while awk
  keeps it, a tab-separated `read` collapsing empty fields, and the C library's own ERE matcher (through `ctypes`)
  for the patterns in `PICK-CHARGE-BY-KIND` and `PICK-LOAD-WEIGHT`, because that is the matcher bash calls.

### What the engine adds

| Variable | Meaning |
|---|---|
| `SCHED_V3_ENGINE` | path of `pick.py` for the SHIM (tests; default the working tree). The hand-over lines ignore it: they run the pinned copy `/home/reviewer/train-v3/sched/pick.py`, unless `SCHED-V3-TESTMODE` exists beside the picker (test fixtures only) |
| `SCHED_V3_DIR`, `SCHED_V3_PPID` | set by the shim and the hand-over: the called script's directory and the caller's pid |
| `SCHED_V3_HANDOVER=1` | set by the hand-over only: never set a pacing file aside, exit 111 instead |
| `SCHED_V3_DRY=1` | shadow: decide only |
| `SCHED_V3_DECISION_LOG`, `SCHED_V3_SHADOW_LOG` | log paths; `off` or empty = none |
| `SCHED_V3_TIMEOUT_S` | hand-over: hard limit on the engine (default 300 s) |
| `SCHED_V3_DEADLINE_S` | the engine's own deadline (default 280 s), after which it exits 111 by itself |
| `SCHED_V3_SHADOW_N` | shadow: sample 1 call in N |
| `SCHED_V3_TEST_NOW`, `SCHED_V3_FAULT` | tests only: pin the clock; force a fault (`1`) or a hang (`hang`) |

**Decision log.** When the engine decides (not in the shadow), it appends one JSON line to
`~/train-v3/sched-decisions.jsonl`:
`{"t", "hint", "kind", "class", "out", "rc", "host", "slot", "reason", "loads": {host: load5}, "charged": {host: total charged}, "waiters_ahead", "ms"}`.
A failure to write it is swallowed. **Chosen rule for tests:** both of the two offered. The default path is used only
when the ledger is the live ledger (`SLOTPICK_LEDGER` unset or equal to the live path); with any other ledger the
log is off unless `SCHED_V3_DECISION_LOG` names a file, and the tests here name one inside their temp dir. So the
five oracle suites, which know nothing of the log, cannot write the real one.

## The oracle, and what the parity claim rests on

`bash tests/run-parity.sh` printed this on 6 Dec 2026, 06:35 to 06:41Z, on the final files (`pick.py` sha256
`000000000000…`, `slotpick.sh` `9cbf5b6125c5…`, `handover.diff` `3dbc5cd792a8…`; the RESULT lines are cut after the
counts, they go on to name the temp paths):

```
suite           | bash reference         | engine (shim)          | bash + handover, no flag
test-slotpick   | 74 pass, 0 fail        | 74 pass, 0 fail        | 74 pass, 0 fail
ordered         | 16 pass, 0 fail        | 15 pass, 1 fail *      | 16 pass, 0 fail
ordered2        | 19 pass, 0 fail        | 18 pass, 1 fail *      | 19 pass, 0 fail
avoidd          | 7 pass, 0 fail         | n/a: source-text test  | 7 pass, 0 fail
union0          | 5 pass, 0 fail         | 5 pass, 0 fail         | 5 pass, 0 fail
avoidd-engine   | 7 pass, 0 fail         | 7 pass, 0 fail         | 7 pass, 0 fail
  * eng ordered: the one failure is arm 15, "picks -1 s": the start came in the second the gap opened. Arm 15 alone,
    by the part of a second it started on: 0 ms: PASS (4 s); 300 ms: FAIL (-1 s); 600 ms: FAIL (-1 s); 900 ms: FAIL (-1 s);
  * eng ordered2: the same, with the same four results.

ref test-slotpick  TEST-SLOTPICK PASS
ref ordered        RESULT 16 passed, 0 failed: none
ref ordered2       RESULT 19 passed, 0 failed: none
ref avoidd         TEST-SLOTPICK-AVOIDD: PASS
ref union0         RESULT pass=5 fail=0
eng test-slotpick  TEST-SLOTPICK PASS
eng ordered        RESULT 15 passed, 1 failed: 15
eng ordered2       RESULT 18 passed, 1 failed: 15
eng avoidd         TEST-SLOTPICK-AVOIDD: FAIL        (FAIL block not found: see 1 below)
eng union0         RESULT pass=5 fail=0
eng avoidd-engine  AVOIDD-ENGINE: PASS
pat test-slotpick  TEST-SLOTPICK PASS
pat ordered        RESULT 16 passed, 0 failed: none
pat ordered2       RESULT 19 passed, 0 failed: none
pat avoidd         TEST-SLOTPICK-AVOIDD: PASS
pat union0         RESULT pass=5 fail=0
GAP-BOUNDARY PASS (both hold at +119 s and pick at +120 s; same stderr and ledger)
RUN-PARITY ARM15-ONLY: every arm agrees except the starred arm-15 cells   (exit 3)
```

So: the engine passes every arm of the four suites that can test it except arm 15 of the two ordered suites (the
same arm, see 2 below); the bash reference and the patched bash picker with no flag pass everything, with equal
counts.

Two things about the oracle that a reader must know:

1. **`test-slotpick-avoidd.sh` cannot test a replacement.** It does not call the picker. It cuts the avoid block's
   own bash lines (bash:46-53) out of the file named by `SLOTPICK_FILE` and runs that text with a fake `host_of`. It
   also ignores `$1`: run as `test-slotpick-avoidd.sh <dir>` it tests the LIVE `rr/slotpick.sh` and passes whatever
   is in `<dir>`. On the shim it says "block not found" (shown as n/a above; not counted as an engine pass).
   `tests/avoidd-engine.sh` asks the same seven cases through the real interface, and passes on the engine and on
   the bash reference alike. The avoid rules are also in the unit tests and in the differential scenarios.
2. **Arm 15 of the two ordered suites tests the wall clock, and the engine usually fails it.** The arm seeds a
   start on each host 114 s ago, computes `topen` = that start + 121 s, and requires the head to pick between 0 and
   6 s after `topen`. The picker's gap opens at start + 120 s (bash:265, `-gt`), one second before `topen`. The
   launcher polls every 5 s, so its second poll comes 5 s plus two picker calls after the seed. The bash picker,
   at a third to half a second a call, has usually passed the second boundary by then and is reported as "picks 0 s".
   The engine, at about a tenth of a second a call, reads the clock in the second the gap opens, picks, and is
   reported as "picks -1 s": FAIL. Both made the same decision; `tests/gap-boundary.sh` shows it with the clock
   pinned (both say HOLD-FASTPOLL at + 119 s and pick at + 120 s, with the same stderr and ledger).
   Measured on 6 Dec, machine load average 16 to 21, arm 15 alone (the suite's own setup and arm-15 lines):
   (a) twelve runs back to back, no phase chosen: bash 12 of 12 PASS (0, 1 or 2 s); engine 0 of 12 (all -1 s).
   (b) started on a chosen part of a second (`tests/arm15.sh`), six runs each: bash 6 of 6 at 0 ms and 6 of 6 at 500 ms; engine 0 of 6
   at 0 ms and 2 of 6 at 500 ms. (c) inside the parity run above, once per phase and suite: engine PASS (4 s) at
   0 ms, FAIL (-1 s) at 300, 600 and 900 ms. (d) in the full suites: the engine's first full run passed arm 15 in
   `ordered` and failed it in `ordered2`; the final run failed it in both. The bash reference passed it in both of
   its full runs, the patched bash picker in its one.
   Not measured: the bash picker on a quiet machine. By the arithmetic above it would also be failed with -1 when
   the arm starts in the first third of a second; that is a calculation, not a result.
   `run-parity.sh` stars a suite whose only failure is arm 15 with exactly "picks -1 s", runs the arm alone at four
   phases for the record, requires `gap-boundary.sh` to pass, and exits 3 (not 0) so the star is never mistaken for
   a clean pass. The arm would stop depending on speed if its `+ 121` were `+ 120` (both suites, one line each);
   that file belongs to another lane and I have not touched it.

**Differential test** (`python3 tests/diff-test.py --n 600 --seed 1`). Each scenario is a random stub-host state in
the suites' fixture format: slot locks (holders, waiters, holder ages each side of the 45-minute bar), cargo-deps
counts each side of 1000, host loads (calm, near the hold, over it, and sitting exactly on a bar), 4-field and
malformed HOSTLOAD lines, failing host reads, TLCOUNT, every control file present, absent and malformed, ledger
history (pick lines at ages each side of every window, CHARGE lines, junk lines, ledgers around 600 lines), the
ordered picker on and off with waiter files (stale, dead pid, aged, duplicate and numeric-looking ids, junk lines),
class files and the ready-PR cache, hints, kinds, and the environment switches. The bash union0 picker and the
engine run on identical copies with the clock pinned for both (a stub `date` first on PATH for the bash picker and
the stub hosts; `SCHED_V3_TEST_NOW` for the engine). Compared byte for byte: stdout, exit code, stderr, and every
file of the state directory afterwards (ledger, waiter file, every control file and its name).

Normalisations, all of them:

1. bash's own error reports on stderr (`…/slotpick.sh: line N: [[: invalid regular expression …`, `[: : integer
   expected`) are dropped from the bash side and counted: they carry the script path and a line number. The decision
   after such an error is still compared.
2. nothing else. (The pid in a waiter id is equal on both sides because both runs are children of the test, and
   the epochs are equal because the clock is pinned.)

Result on the final `pick.py`, 6 Dec 2026:

| Generator | Seeds x scenarios | Scenarios | Equal | Diverging |
|---|---|---|---|---|
| final | 41, 42 x 250 | 500 | 500 | 0 |
| final | 77 x 250 (the mutation check's seed) | 250 | 250 | 0 |
| before its last three focus cases | 31, 32 x 300 | 600 | 600 | 0 |

None excluded: 1,350 scenarios on the final `pick.py`, 1,350 equal. Over seeds 41 and 42 the bash picker answered: 229 picks, 6 "nothing to pick" (exit 0), 3 PAUSED and
2 no-slot (exit 3), 92 HOLD, 1 HOLD-FASTPOLL and 167 silent holds (exit 4); normalisation 1 dropped 44 bash error
lines. Earlier runs, with earlier versions of the generator and an earlier `pick.py`, were also all equal: 1,112
scenarios (seeds 1, 3, 5 and 11 to 14). The decision function, the readers and the effects code did not change
between those runs and the final file (`git diff d688206 -- train/sched/pick.py` touches only the shadow, the deadline, and how the answer is
written out). No divergence was ever found, so no engine fix came out of this test; the mutation check below is
what shows the test is able to find one.

**On copies of the live files** (`python3 tests/live-replay.py`): the live control files, the live ledger (706
lines) and the live waiter file (141 waiters) are copied once (read only) and both pickers run on copies with stub
hosts.
Run 1 (150 scenarios, the copy as it was): 148 equal, 2 diverging. In both, the two pickers named a different head
and a rank one apart: the bash run, which goes first, counted one more waiter than the engine run a moment later.
The copied waiter file names the pids of live launchers, and both pickers drop a waiter whose pid is gone. The four
head pids were gone when checked twenty minutes later. That fits a launcher leaving between the two runs; it was
not proven for those two scenarios. Run 1 also held no pick at all (every caller stood behind the live queue).
Run 2 (200 scenarios): every pid in the copy replaced by a process of the test, and the copy varied (the caller
alone in the queue, the ordered picker off, the live avoid file kept or removed, the clock 0 to 400 s after the
copy): **200 equal, 0 diverging** (128 picks, 19 HOLD, 1 HOLD-FASTPOLL, 51 silent holds, 1 no-slot).

**Can it fail?** `bash tests/mutation-check.sh` makes 30 copies of the engine with one rule changed each (a boundary
moved by one, a default flipped, a format changed) and requires the same scenario generator to show a divergence
for every one: **30 of 30 caught** (seed 77, at most 250 scenarios each, final generator). The reference side of
that check is the engine itself, because it is several times faster than the bash picker; the seed-77 row of the
table above is what ties those scenarios back to the bash picker. The check earned its keep: the first generator
missed three of eight mutants (the load-hold bar, the ageing bar, the 90-second recent-pick window), the second
missed the two `PICK-GAP` bars in the 284 scenarios it ran before I stopped it, and the third missed the heavy-capable tie and the TL-CAP bar in
250. Scenarios that sit exactly on each bar were added each time, which is why the generator has "focus" cases.
A rule with no mutant here is not shown to be covered by the differential test; the suites and the unit tests are
its only cover.

**Not covered by any of this:** a real build host (the helper's ssh path), the live ledger's real history, and
`ps`-based waiter pids under a real launcher. The shadow mode exists to cover those before the flag goes on.

## Running the tests

```
bash tests/run-parity.sh                      # the gate: five suites x three pickers, ~6 min; exit 0 clean, 3 = only starred arm 15, 1 = fail
python3 tests/diff-test.py --n 600 --seed 1   # bash against engine, 1 to 4 s a scenario
python3 tests/live-replay.py --n 200          # the same on copies of the live control files, ledger and waiter file
bash tests/gap-boundary.sh                    # the gap's boundary second, clock pinned, both pickers
bash tests/arm15.sh <suite> <picker> [ms]     # arm 15 of an ordered suite alone, started on a chosen part of a second
MUT_PAR=3 bash tests/mutation-check.sh 250    # 30 mutants, each stops at its first divergence: 13 min here, 3 at a time
python3 tests/test_decide.py                  # unit tests, under a second
bash tests/handover-test.sh                   # hand-over, fail-safe, overload rule, shadow: ~1 min
bash tests/timing.sh                          # median time per call
```

Every test builds its state in a temp dir (`TMPDIR` is honoured) and points `SLOTPICK_LEDGER`, `SLOTPICK_BH` and
every other path variable into it. The suites and the reference picker are read from `/var/tmp` and never written.

## Time per call

`bash tests/timing.sh`: median of 50 calls, 4 slots on 2 stub hosts, a 40-line ledger, every call picks.
Measured twice on 6 Dec (the box is shared and was busy both times):

```
                     load average ~8          load average 13 to 15 (final files)
bash    flat         334.526 ms               331.247 ms
bash    ordered      542.333 ms               600.919 ms
engine  flat          92.968 ms               119.545 ms
engine  ordered       83.004 ms               103.098 ms
```

"flat" is the ordered picker off, "ordered" is on with the caller alone in the queue. The engine takes roughly a
third of the bash picker's time with ordering off and a sixth with it on. What is left is mostly the two host
reads (a `bash -c` each, as in the bash picker) and starting bash and Python. I did not time the decision function
by itself in a real call; the 50 unit tests, each one or more full decisions, run in 0.02 s together.

## Hand-over (`handover.diff`)

The patch adds 33 lines to the bash picker after `set -uo pipefail; exec </dev/null` (bash:21-22), before any
read or lock, and removes none. **With neither flag file present none of it runs**: `run-parity.sh`'s third column
is the five suites on the patched picker with no flag (table above).

**`rr/SCHED-V3-ON` present:** the bash picker runs `python3 -I -S "$SCHED_V3_ENGINE" "$@"` with
`SCHED_V3_HANDOVER=1` under `timeout -k 5 ${SCHED_V3_TIMEOUT_S:-300}`, capturing its stdout. It is run, not
exec'd.

- Exit 0, 3 or 4 with stdout the picker could have printed (nothing, a one- or two-character slot, `PAUSED`,
  `HOLD`, `HOLD-FASTPOLL`): that is the answer; it is printed and the picker exits with that code.
- Anything else (111; a timeout's 124 or 137; a Python crash; no interpreter; no engine file, which is exit 2; an
  answer outside the contract): in this order, one line is appended to `rr/sched-v3-fallback.log`
  (`<UTC> exit=<code> reason=<why> hint=<tag hint>`), the flag is set aside in one rename
  (`SCHED-V3-ON.tripped-<UTC>`), one `# <epoch> SCHED-V3-TRIP: …` line goes to the ledger and stderr, and the bash
  picker below answers this very call. Every later call finds no flag and never starts the engine, until a person
  puts the flag back.
- **Overload rule.** In this mode the engine never sets a pacing file aside. Where the rules would (a read host's
  load5 over the `revert-over` line of `PICK-GAP` or `PICK-CHARGE-BY-KIND`), it writes nothing and exits 111 with
  `SCHED-V3 overload: <host> load5 <x> over rr/<file>'s revert-over <y>`. The hand-over then removes the engine's
  flag, and the bash picker answers the call and applies its own revert, as it always has. The reason is in the
  fallback log line. (Without `SCHED_V3_HANDOVER`, which is how the shim, the five suites and the differential test
  run it, the engine performs the self-reverts itself, exactly like the bash picker.)
- **Why 300 s and not 60.** The bash picker's own worst case is 2 hosts x 2 reads x 40 s plus the 90 s lock wait,
  250 s, and the engine reads the hosts the same way. At 60 s one unreachable host (two reads, 80 s) would trip a
  healthy engine. The engine gives up by itself at 280 s (exit 111), so the outer limit is a backstop. The cost: on
  a hang, that one caller waits the limit and then the bash picker's own time.
- **Which faults can leave a half-written effect.** The engine decides everything first and writes last: one ledger
  write, then one waiter-file replace, then its answer. Its own deadline is switched off before the first write. A
  fault before the writes leaves nothing. What can still happen: (a) the process is killed from outside (the
  hand-over's timeout, `kill -9`, the machine) after the ledger write and before the answer is printed: the ledger
  holds a pick line for a start nobody made, the fallback then picks again, and for 300 s that host carries one
  extra charge (and the ordered caller, already dropped from the waiter file, re-enters as a new waiter); (b) the
  same kill between the ledger write and the waiter replace: as (a), with the waiter still listed until it is
  pruned as stale after 120 s; (c) a pacing-file rename done and then a kill (shim mode only): the file is set aside
  with no REVERT line. A write error (disk full, permissions) is reported on stderr and the call still answers,
  which is what the bash picker does.

**`rr/SCHED-V3-SHADOW` present (and no `SCHED-V3-ON`):** for 1 call in N (`SCHED_V3_SHADOW_N`, else the first
line of the flag file, else 5; 0 = none) the bash picker sets an EXIT trap. When the picker has decided, written
its ledger lines and is exiting, the trap closes the lock (fd 9) and starts the engine in the background with
`SCHED_V3_DRY=1`, its stdin, stdout and stderr on `/dev/null`, under `timeout -k 2 20`. The caller is not delayed
(measured: 271 to 326 ms for the whole call with a missing, faulting or hanging engine) and the exit code is the picker's own. The engine
is told what the bash picker answered (stdout word, exit code, the pick time, the call's last ledger line, the
loads it saw, and its waiter id). It re-reads the hosts and files, puts the state back to what the bash picker
decided on (ledger lines after the call's last line are ignored, the pick's own line is taken out, a head the pick
dropped from the waiter file is put back with its enqueue time, waiters that arrived later are ignored, the clock
is the bash picker's), decides, and appends one line to `~/train-v3/sched-shadow.jsonl`:

`{"t", "hint", "kind", "bash": {"out", "rc", "reason"}, "v3": {"out", "rc", "reason", "ms"}, "same", "loads": {"bash": {...}, "v3": {...}}, "class"}`

It writes nothing else: no ledger line, no waiter file, no control file (in dry mode `apply_effects` is never
called). Every failure in it is swallowed: a missing, faulting or hanging engine changes neither the answer nor the
exit code, and never trips anything (arm H).

Reading the shadow log: `same` is false when `out` or `rc` differ. A difference with different `loads` readings is
a timing artefact (the shadow reads the hosts a moment later). A difference with equal loads is not necessarily a
defect either: a slot's queue can change between the two reads, and another caller can leave the waiter file in
between (a waiter that picked cannot be put back). Those cases should be rare and should not repeat for one rule.

**Rollback:** `rm rr/SCHED-V3-ON` (or `rm rr/SCHED-V3-SHADOW`). The next call is the bash picker with no engine.
Nothing else needs undoing: the engine keeps no state of its own, and the ledger and waiter file are in the bash
picker's formats.

**To install** (not done; the picker is another lane's file): apply `handover.diff` to the union0 picker, run
`tests/run-parity.sh`, start with `SCHED-V3-SHADOW`, read the shadow log, then `SCHED-V3-ON`.

## Where the port may not be exact

Each of these is a place I could not prove equal by test, or where I chose not to copy a bash accident.

| bash | What bash does | What the engine does |
|---|---|---|
| bash:62 | `say` appends each `# <epoch> text` line to the ledger at once, also before the lock is held, stamped by a fresh `date +%s` | all of a call's lines go in one write after the decision, each stamped with the clock read at the matching stage (after each host read; under the lock). A stamp can differ by one second across a second boundary, and lines of concurrent pickers can interleave differently. Text and per-call order are equal. |
| bash:109, 121, 196 | three separate clock reads under the lock (upsert, wait, pick) | one. Across a second boundary bash's `seen` and pick time can differ by 1 s; the engine's cannot. |
| bash:24, 32, 37 | unquoted expansions: word splitting and pathname expansion | word splitting only. A letter argument containing `*`, `?` or `[` would be globbed by bash against the caller's cwd. |
| bash:57 | `grep -qx "$x"`: a candidate slot is used as a regular expression against the exclusive list | compared as plain text. Equal for every real slot name (letters and digits); differs only if `SLOTPICK_HEAVY_SLOTS` held a word with a regex character. |
| bash:43 | `head -c 120` on a `SLOTPICK-PAUSE` that cannot be read prints head's own error on stderr | prints `PAUSED: disk ()` with no extra error line. |
| bash:63-65, 296 | an environment number such as `SLOTPICK_JOB_MIN=08` makes `$(( ))` fail (invalid octal); the score keeps its previous value | read as decimal 8. Values with a leading 0 and only digits 0-7 are octal in both. |
| bash:157-159, 332 | walks `${!L5[@]}` / `${!HOT[@]}` in bash's hash order | fixed order worker_a, worker_b, which is what bash 5.3.9 gives for these two keys (measured). It decides the lower-load host on an exact tie and the order of names in the `over:` text. |
| bash:187 | `exec 9>>"$LED.lock"` failing (directory not writable) | treated as "lock not held": the WARN line, then the pick without the lock. I did not test what bash does when that `exec` fails. |
| bash:187 | `flock -w` with a `SLOTPICK_LOCK_WAIT` that is not a number: flock refuses, bash logs "lock busy" and picks without it | the same outcome, decided by a pattern (`digits[.digits]`), not by calling flock. |
| bash:230, 246 | the set-aside rename happens in the middle of the run, its name stamped then | the rename is the first effect after the decision; same name format, stamped then. A failed rename (another picker was first) logs nothing and still uses the default, as in bash. |
| bash:242, 287 | `[[ … =~ $re ]]` | the C library's `regcomp`/`regexec` through `ctypes` (the calls bash makes); an invalid pattern is "no match" as in bash (which also prints an error, not reproduced: normalisation 1). If `ctypes` cannot load, Python's `re` is used instead and POSIX classes such as `[[:space:]]` would no longer match. |
| bash:234, 263 | `PGAPMID` and `PGAPCEIL` are never initialised: an exported variable of that name shows through | reproduced (the engine reads them from the environment), not fixed. |
| bash:115, 120, 123 | the waiter file is rewritten up to three times a call, temp name `…tmp.$$` | once, with the final content, temp name `…tmp.<engine pid>`. Under the lock nobody can see the difference. |
| bash:330 | `tail -n 600 > $LED.tmp && mv` | one atomic replace through the same `$LED.tmp` name, including the lines the call wrote before the trim. |
| bash:96-100 | class 4 is decided by a `python3 -I -c` child using `time.time()` | the same expression in-process. |
| bash:104 | the caller's parent pid from `ps -o ppid=` | from `/proc/<pid>/stat`. |
| bash:23 | `host_of` prints the worker_c REFUSE line once for every call made with such a letter | printed at the same call sites; the differential scenarios with `3b` in the letters and in the heavy lists agree on the count, but the count depends on every call site being mirrored. |
| locale | bash and awk run in the caller's locale | bytes are kept as they are (surrogateescape); slot letters, numbers and the fleet's hints are ASCII. Not tested under a non-UTF-8, non-C locale. |

## What a later version could change

Not implemented: this version is parity only.

- Read both hosts at once (two helper calls in parallel): the read is most of a call's time, and a down host costs
  up to 160 s of it one after the other.
- Keep the host read for a few seconds and share it between callers: a burst of 20 launchers makes 40 reads of the
  same two hosts within a second.
- Drop the dead worker_c code (the DB preference, the `worker_c` cold penalty, the cap file) and the summary's
  `[worker_c DB preference: 0/12 busy]`, once nothing parses that text.
- Fix the accidents kept for parity: `PGAPMID`/`PGAPCEIL` read from the environment; a `PICK-CHARGE-BY-KIND` whose
  last line has no newline losing that line; an invalid pattern silently never matching; a ledger slot `09`
  counting for slot `9`; `LOAD-HOLD` under 1 becoming 1; the rank printed as "2th".
- One clock per call for every ledger stamp, and the stderr lines written as they happen.
- Make the waiter queue and the ledger one store with typed records (`~/train-v3/state.db` exists), keeping the
  two text files as rendered views while other tools still read them.
- Decide from the decision log: with `loads`, `charged` and `waiters_ahead` on every call, the charge by kind and
  the gap can be fitted to what rows were measured to add, and a HOLD can say when to come back instead of "retry".
- Let the head of the queue reserve the next start, so a HOLD-FASTPOLL head cannot lose it to a caller that is
  not in the waiter file yet.


## After lane 6's review of 6 Dec (commit after 2f46d5d)

- **H1, a caller that gives up.** The hand-over lines pass their own pid (`SCHED_V3_BASH_PID=$$`). The engine records that
  process's start time when it starts and, just before its writes, requires the same process to exist and the answer pipe to
  still have its reader; otherwise it writes nothing and exits 111 (`caller_alive`, `CallerGone`). Tests N1 (a subprocess
  timeout that kills the bash, as slot-mover does; a `timeout` around a command substitution; and a control); with the
  check disabled both fail.
- **M1, the caller's environment.** The engine path and the timeout are fixed in the hand-over lines, and the engine's test
  switches are unset, unless `SCHED-V3-TESTMODE` exists beside the picker. The shadow share comes from the flag file only.
- **M2, the shadow's host reads.** None. The bash picker hands the engine its own readings of this call
  (`SCHED_V3_HOSTREAD_<host>`, one added line in the host loop, inert unless this call is sampled); the shadow never runs
  the helper. Its children and inherited descriptors are closed before the exec.
- **L1** no fork without a flag (two file tests only). **L2** a slot is accepted only if this call offered it; HOLD and
  HOLD-FASTPOLL only if the caller asked for them. **L3** the path above. **L5** `rr/SCHED-V3-ON` must hold the sha256 of
  the installed engine (written by `install-engine.sh --switch-on`); a bare `touch`, or an engine changed after the
  switch, trips to the bash picker without running anything (exit 112).

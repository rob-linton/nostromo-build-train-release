# The 1-minute start (rr/SCHED-V3-LOAD1)

**State on 9 Dec 2026 (01:13Z): the rule is in the pinned engine, `revision-cb3038738`, which decides since 01:12:21Z
(`install-engine.sh --swap-equal`, 300 of 300 equal). `rr/SCHED-V3-LOAD1` is in OBSERVE since 01:12:39Z. It will NOT be
switched on as built: see "The replay that said no" below. It stays in observe because its record (each host's starts
in the charge window, with their ages and charges) is the evidence a charge window needs.** Change A8 of
`docs/CHANGE-TRACKER.md`. The text from "The fault" down is as written before the replay, and is kept for the record.

## The replay that said no (9 Dec 2026, 01:10Z)

The rule was built on a reading of three overloads and one idle host. Before it went on, it was replayed on the raw
record (`/var/tmp/train-v3-tools/load1-raw-whatif.py`: the engine's decisions, the charge file, the sampler's 1-minute
readings; its charge figures equal the record's own in 95% and 98% of host readings).

- **The overload hour, 8 Dec 23:00Z to 23:58Z.** Five stretches over 96. Starts made on that host in the five minutes
  before each, or during it: 6, 4, 4, 3, 2. The rule would have refused, at a window of 60 s: 1, 1, 1, 0, 0; at 120 s:
  1, 1, 1, 1, 0; at 300 s: 4, 3, 2, 2, 1. No window refuses them all. At 120 s it would also have turned 75 held asks
  by the head of the queue into starts, in 24 of the 58 minutes, at 1-minute loads up to 89. A row's load keeps
  climbing for minutes after it starts, so the 1-minute load at the start says little about where the host will be;
  the 300 s charge is the reserve for that climb.
- **The idle stretch, 9 Dec 00:46Z to 01:06Z** (54 rows waiting, both hosts under half used). Every window frees the
  same little: 11 or 12 held asks in 20 minutes. The hold was not what limited starts. Of 40 gaps between starts, the
  row with a clear path started on its first ask in 29; 78% of the time between starts was no eligible row having
  asked yet (a waiting row asks every 64 s, one row starts at a time). `/var/tmp/train-v3-tools/poll-latency.py`.

So the lever for idle machines is the next-rows rule (`docs/NEXT-RULE.md`), and a setting of this rule is judged
later from its observe record. The lesson is in the README's rules: count what the head of the queue was answered
before naming pacing as the cause, and replay a rule on the hour of the failure it is meant to prevent before
building it.

## The fault

The picker lets a host take a start when its **5-minute** load plus the charges of its recent starts is at or under the
hold (`rr/LOAD-HOLD`, 90). A 5-minute average answers five minutes late, in both directions. Both were measured on
9 Dec 2026 (AEDT) from the engine's own decision record and the load sampler:

- **It lets a host climb over its cores.** Three runs over 96 in one hour with last night's charge file in (worker_a
  105 s to a peak of 108; worker_b 95 s to 102.9 and 112 s to 122). The starts that fed them were made at 1-minute
  loads of 77 to 97 while the 5-minute load still read 58 to 74.
- **It refuses starts on a host gone quiet.** 23:56Z 8 Dec: worker_b 30% CPU busy, 1-minute load 46, 5-minute load 67
  plus charges: every start refused. After the disk survey of 00:20Z 9 Dec both hosts read 5-minute loads in the
  hundreds for a quarter of an hour at 1-minute loads of 36 and 56, and nothing started until the hold file was
  raised by hand.

What-if on every decision from 23:00Z to 23:58Z 8 Dec (58 minutes; 1-minute load plus charges against the hold): 14
starts would have been held, all of them the starts made while a host was climbing; a held head of queue would have
started in 8 of the 58 minutes.

## The rule

With the file's mode `on`, a host takes a start when

    its 1-minute load + the charges of its starts in the last <window> seconds  <=  the hold

Everything else stands exactly as it is:

- A host whose **5-minute** load alone is over the hold is still shut (the picker's LOAD-HOLD step, before the lock).
  So the 5-minute figure stays as the ceiling.
- The start gap (`rr/PICK-GAP`), the whole-suite cap (`rr/TL-CAP`), the head rule, the class floor.
- A host whose 1-minute load was not read is judged on its 5-minute load, as today.
- The charges are the same charges (`rr/PICK-CHARGE-BY-KIND`, or the flat charge), counted for the picks inside the
  window. Without a `window` line the window is the picker's charge window (300 s), so the only difference from today
  is which load figure is read. A 1-minute load already shows most of a row started two minutes ago, so a shorter
  window is the tuning knob; the observe record carries every pick's age and charge, so any window can be judged from
  the record before it is set.

The host-choice rule (`rr/SCHED-V3-PLACE`) in mode `on` would decide the hold itself and this rule would not be asked;
that rule was measured and dropped on 9 Dec, and its file is out.

## The file

    mode observe|on        default observe
    window <seconds>       30 to 300; default: the picker's charge window (300)
    revert-over <load>     80 to 96; default 92

`observe`: every answer, every line said and every file written is as without the file; each decision that reaches the
pace step records, for each host, the two loads, whether the gap shut it, every pick in the charge window as (age,
charge), and the hosts open under today's hold (`ok5`) and under the rule (`ok1`). Out-of-range or unreadable values
keep the default.

`revert-over`: while the mode is `on`, when a host's 5-minute load passes it the engine sets the file aside by itself
(`rr/SCHED-V3-LOAD1.reverted-<time>`, one ledger line `LOAD1-REVERT: ...`) and that same call is decided on the
5-minute load. A file in observe is never set aside.

Tool: `train/sched/load1.sh observe '<who>' [window <s>] | on '<who>' [window <s>] | window <s> '<why>' | off '<why>' |
status`. `on` only from observe and only while the engine decides; each change writes one CHANGES line.

## The watch

`train/sched/load1-watch.py`, kept up by `watch-run.sh SCHED-V3-LOAD1 load1-watch.py` while the file's first line is
`mode on`. One pull is `load1.sh observe`, then exit 3 (the wrapper says so loudly):

- **A.** a host's 1-minute load was over 96 on consecutive readings of the load sampler spanning 60 s or more, the run
  ending after the rule went on. One reading over 96 is not a run; a reading at or under 96 ends one. This is the
  observer's bar of 9 Dec ("back at once on a run over 96 of 60 s or more").
- **B.** a host has no sampler reading newer than 180 s: the watch is blind, and observe is what the train had before.
- **C.** the engine's flag is gone (a tripped or fallback file at once; the flag absent on two looks 20 s apart).

It reads `~/train-v3/load-spikes.log`, so the load sampler must be running (today a hand-started one; its unit is
built and waits for its minute, change A2).

## Evidence

- `tests/test_load1.py`: 23 cases, both halves of each clause, including a grid of 504 load-and-ledger scenarios in
  which observe must equal no file in answer, exit code and every effect.
- `tests/load1-mutants.py`: 33 of 33 one-line mutants of the rule caught (three were missed at first and each got a
  case: another host's start charged here, a start older than the charge window recorded as a charge, `ok5` ignoring
  the gap).
- `tests/load1-e2e.sh`: 15 of 15 on the stub fixture: the shim, the hand-over lines with the engine deciding, shadow,
  and the engine setting its own file aside.
- `tests/load1-watch-test.sh`: 26 cases: the bar on made-up readings (both sides of 60 s, of 96, of the blind limit,
  a run before the rule went on), then the real program in a temp folder, where a pull must leave the file in observe
  with one CHANGES line.
- Every other engine suite still passes (decide, place, head, floor, caphead, next, read).
- Differential runs against the bash picker that carries the ledger age rule (`slotpick.sh.ref-agetrim`), in
  `~/train-v3/evidence-load1/`: no file; the file in observe; the candidate against the installed engine under the
  live head and floor settings. Results are in the commit message and the observer's read-out.
- `train/bin/measure/load1_whatif.py <since UTC> [until] [--window S ...]`: what the rule would have answered, from the
  observe record: starts it would have held or sent to the other host, pace holds it would have turned into starts,
  for the file's window and any other.

## Sequence

1. Install the engine by `install-engine.sh --swap-equal` at the observer's minute, with the read-back of live against
   candidate. With no rule file every answer is unchanged.
2. `load1.sh observe` at the observer's minute. One live hour; `load1_whatif.py` for that hour to the observer.
3. `load1.sh on` at the observer's minute, with the watch started first (`watch-run.sh` waits for `mode on`).
4. One hour on without a run over 96 of 60 s: the whole-suite cap goes back to 7 (the observer's order of 9 Dec).

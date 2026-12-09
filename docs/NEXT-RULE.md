# The rows next to start are told to poll soon

**State on 9 Dec 2026: the rule is in the engine on main and in the pinned engine, revision-3df6e8065, which has decided
since 06:20:30Z on 8 Dec (`install-engine.sh --swap-equal`; `rr/CHANGES.md`). It is NOT switched on:
`rr/SCHED-V3-NEXT` does not exist. Its watch's unit file, `train/units/train-next-watch.service`, is in the repo and
not installed. It does nothing until lane 6's launchers ask for the fast-poll answer.** The state line below is as
first written, when the rule was on a branch; it is kept for the record.

Design and evidence, 8 Dec 2026 (AEDT), for the observer's read. **State: BUILT on branch `sched-next` (commit revision-a97231bff,
engine `train/sched/pick.py` sha256 revision-e0f2c19e2), NOT installed. `rr/SCHED-V3-NEXT` does not exist.** Ordered by the
observer (14:12 AEDT 8 Dec) from the table below.

## Why

A waiting launcher asks the picker, sleeps 30 s (lane rows) or 60 s (gate rows), and asks again; a decision takes 4 s.
Only the head of the ordered queue may start. The engine already answers the head `HOLD-FASTPOLL` ([private quotation omitted])
when only the pace holds it, for a caller that sets `SLOTPICK_FASTPOLL_OK=1`. Two things were wrong on 8 Dec:

1. No live launcher asked for it: of the engine's last 5,000 answers none was HOLD-FASTPOLL. Lane 6's launcher change
   (`/var/tmp/train-v3-fastpoll-proposal-20261208/`) fixes that.
2. The answer covers only a head that asked while the pace held it. The row that BECOMES the head when the one ahead
   starts learns it at its next ordinary poll. With the charge file in and a host open most of the time, that is the
   larger part (`train/bin/measure/open_time.py`, every second in one state):

| | 02:26Z to 02:56Z | 02:56Z to 03:11Z | 02:56Z to 03:26Z |
|---|---|---|---|
| starts an hour | 72 | 123 | 109 |
| pacing: no host would take a start | 58% | 25% | 36% |
| a host open; the head last asked while pacing held it | 21% | 20% | 24% |
| a host open; the head has not asked since it became the head | 13% | 52% | 37% |

## The rule

`rr/SCHED-V3-NEXT`, lines `mode observe|on` and `rows N` (1 to 8, default 4). Absent: every answer is as without it.

The first `rows` ASKING waiters in the picker's own order (asking: seen within the asking-head rule's `asking`
seconds) are answered `HOLD-FASTPOLL` instead of `HOLD`, at a pacing hold and at a wait behind the head, and only when
the caller asks for it. Four, because a row must already be polling fast when it becomes the head: with starts 20 to
30 s apart and ordinary polls 34 or 64 s apart the head changes up to three times inside one poll.

- It changes how soon a row asks again. It never changes who may start: the head rule, the floor and the pace are
  untouched, and every start, ledger line and waiter line is the same with and without the file.
- A waiter line that cannot be read: nobody is told. Outside the ordered picker the file is not read.
- The head keeps today's line (`HEAD-FASTPOLL`); a next row's pacing line says `NEXT-FASTPOLL: <row> is asking row N of
  the R next to start, re-poll in 5 s`.

Log: `next: {mode, rows, pos, would_fastpoll}` on every decision that is not a start.

## Cost and its bar

Four rows polling every 9 s instead of every 34 or 64 is about 27 decisions a minute on 126, about a fifth more, and
about two more host reads running at once. The observer's terms: decision time in every read-back; if the ten-minute
median passes 5 s or the 99% point passes 7 s with the rule on, it drops to two rows. `train/sched/next-watch.py` does
that once through `next.sh rows 2`; still over ten minutes later, it takes the rule back to observe itself (`next.sh observe`, one CHANGES line) and ends with 3.
The watch runs as a unit (`train-next-watch`, under `watch-run.sh`), where nobody hears an exit code: leaving the file "for a
person" would have left a rule that slows the decisions on, with its watch restarting every ten minutes. After the pull the
unit starts again and waits armed; `next.sh on` turns the rule on again.

## Tests

`tests/test_next.py` 18 cases. `tests/next-mutants.py` 24 of 24 one-line mutants caught. `tests/next-e2e.sh` 14 of 14 on
the stub fixture, including the hand-over lines accepting the answer only from a caller that set both variables.
`tests/next-watch-test.sh` 13 cases. Differential runs: `~/train-v3/evidence-next/`; with the file on and callers that
set the variable the engine differs from the bash picker by design, so those runs use `diff-test.py --no-fastpoll`.

## Switch and undo

`train/sched/next.sh observe|on [rows n]|rows n|off|status`. Install by `install-engine.sh --swap-equal` at the XO's
minute with the standing read-back; then observe; then on at the observer's word. Undo of on: `next.sh observe`.
It does nothing for a launcher that does not ask for the answer, so it follows lane 6's launcher change.

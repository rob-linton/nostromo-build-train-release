# The confined head: a host at its whole-crate cap is not shut to ordinary rows

**State on 9 Dec 2026: the rule is OFF. `rr/SCHED-V3-CAPHEAD` does not exist. The pinned engine is revision-3df6e8065, since
06:20:30Z on 8 Dec; it carries this rule as revision-526638acb did. The watch's unit file,
`train/units/train-caphead-watch.service`, is in the repo and not installed.** The state line below is as first
written, two hours before that swap; it is kept for the record.

Design and evidence, 8 Dec 2026 (AEDT), for the observer's read. **State: the engine that carries the rule is INSTALLED
and deciding since 04:16:08Z on 8 Dec (`train/sched/pick.py` sha256 revision-526638acb, swapped in from revision-bed9f7bf0 by
`install-engine.sh --swap-equal`; the tool's differential 300 of 300 equal); the rule itself is OFF:
`rr/SCHED-V3-CAPHEAD` does not exist. Next: `mode observe` on the observer's word, then `mode on` on its word.**
Ordered by the observer (13:31 AEDT 8 Dec): [private quotation omitted]

## The fault, measured

A whole-crate row (the picker's own test of the hint: `check-tests-lane` or a tag `l<N>tl<digits>`) is kept off a host
that already runs its five (`rr/TL-CAP`, per host). When such a row is the head of the ordered queue and the OTHER host
is paced, the head is refused; and the host at its cap, which the pace would let take a start, stays shut to every
other row, because only the head may start. The asking-head rule passes over whole-crate rows only when EVERY host is
at the cap.

One record, 00:08:20Z on 8 Dec: head `cover15134gf384` (a whole-crate cover, class 2), 36 rows behind it, refused on
worker_a by the points charged; worker_b was not offered to it at all; callers that had worker_b open were told to wait.

`train/bin/measure/head_confined.py` (read-only, the decision log; seconds in which a caller was told to wait behind
the head while a host it could use was open and the head's own last answer was a pacing refusal on other hosts only):

| window (UTC) | seconds | share of the window | stretches | longest |
|---|---|---|---|---|
| 7 Dec 14:00 to 20:00 | 90 | 0.4% | 7 | 63 s |
| 7 Dec 20:00 to 8 Dec 02:00 | 617 | 2.9% | 33 | 193 s |
| 8 Dec 00:00 to 02:10 | 591 | 7.6% | 30 | 193 s |
| 8 Dec 01:30 to 02:18 | 0 | 0% | | |

`open_time.py` puts it at 22% of 00:00Z to 01:30Z when the seconds between decisions are carried, and 0% after 02:56Z.
It comes when whole-crate rows head the queue and one host is at its cap: a relaunch sweep brings it back. A start
every 20 s through the 00:00Z to 02:10Z stretches would be 82 starts beside the 136 made (an upper bound, one-step).

## The rule

`rr/SCHED-V3-CAPHEAD`, lines `mode observe|on`. Absent: every answer is as without the rule. It has no numbers of its
own: it reads `rr/TL-CAP` and the asking-head rule's `asking`.

A caller that is NOT a whole-crate row, and whose own open hosts (those left to it after the pause, the load hold and
the pace) are ALL at the whole-crate cap, has no whole-crate row ahead of it on any host it could start on. For that
caller the effective head is found exactly as the asking-head rule finds it when every host is at the cap: whole-crate
rows and not-asking rows are passed over. If the caller is that effective head, it may start.

- Only with the asking-head rule present, and it acts only while that rule is `on`.
- A whole-crate caller never goes by it. A host whose count was not read is not "at the cap". No cap file: no host is.
- A better-ranked ordinary row that is asking is still ahead. A release row that is ordinary is never passed.
- A start the asking-head rule or the floor already gives is not counted as this rule's; a floor start keeps its mark.
- No pacing number moves. The whole-crate head keeps its place for the host it can use.

Log: every ordered decision carries `caphead: {mode, open, capped, confined, eff_head, n_passed, would_go_on}`; a start
by the rule says `CAPHEAD: <row> starts on <host>, at its cap for full test-suite rows; the head <row> cannot use it`.

## What it does to whole-crate rows

None loses its place. The five already running on the capped host get ordinary rows beside them up to what the pace
admits, as on the other host today. From 412 whole-crate rows over four days: green median 103 min with the host's load
under 40, 105 at 40 to 50, 106 at 50 to 60; reds do not rise with load.

## Tests

`tests/test_caphead.py` 21 cases, both halves of each clause. `tests/caphead-mutants.py` 22 of 22 one-line mutants
caught. `tests/caphead-e2e.sh` 9 of 9 on the stub fixture (engine, hand-over lines, shadow). The floor's and head
rule's own tests and mutants still pass (34 of 34, 22 of 22). Differential runs: `~/train-v3/evidence-caphead/`.

## Switch, undo, watch

Install by `install-engine.sh --swap-equal` at the XO's minute with the standing read-back of live against candidate;
the tool carries the file on both sides and its guard hashes it. Then `mode observe` and its lines read; then `mode on`
on the observer's word, through `train/sched/caphead.sh observe|on|off|status` (on only from observe and only with the
asking-head rule on). Undo of on: `caphead.sh observe`.

Its bar (the observer): no whole-crate head waits longer than it does today. Today, measured over 20 hours and 135
whole-crate rows from the decision log: a whole-crate row spent a median 0.6 minutes at the head of the queue before
it started, 90% under 2.6 minutes, 99% under 31. The watch `train/sched/caphead-watch.py` (15 test cases) runs only
while the file says on and puts it back to observe, once, when a whole-crate row has been at the head, asking, for
over 31 minutes AND the rule made a start in the last 10 minutes; or when the engine's flag goes. A long wait with no
start by the rule is not the rule's doing and does not pull.

## The differential runs and the swap, 8 Dec 2026

Seven runs, 03:06:52Z to 04:02:51Z, 1,850 scenarios, none diverging (`~/train-v3/evidence-caphead/`): no file against
the live picker (250); head and confined-head files in observe (250); all four rule files in observe (250); the rule
ON with the head rule only observing, the proof that it cannot act alone (250); through the hand-over lines in observe
(250); and the candidate against the installed engine under the live files on both sides (300, twice).

The swap, at the XO's minute 04:12:00Z: live revision-bed9f7bf0 against candidate revision-526638acb read back as 40 lines added
and 3 removed (the wait test gains ` and not cap_on`; the two log lines gain the `caphead` record), read by the
observer and the XO beforehand. The tool's differential 04:12:00Z to 04:16:05Z: seed 1796703120, 300 of 300 equal.
Flag off 04:16:05Z, on 04:16:08Z; no fallback line, no tripped flag, the guard not restarted.

What the swap showed that nobody had thought of: the three seconds with the flag off ended the charge watch, which is
built to stop when the engine's flag goes; the charge file was unwatched for 23 seconds until the session restarted
the watch. The floor's watch has the same clause as its pull C and was not caught only because its 15-second sample
fell either side. Fix: in every watch the flag counts as gone only on two looks 20 seconds apart.

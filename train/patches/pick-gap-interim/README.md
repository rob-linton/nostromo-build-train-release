# Interim pacing step: rr/PICK-GAP (NOT installed; ruled out for 7 Dec)

Asked for by the observer on 7 Dec (the pacing limit as the plan's main brake: over 120 launches waiting at the picker
with the hosts under the load hold). The real fix is the v3 engine's switch-on and then the placement rule; this is a
bridge until then, worth an estimated 10 to 20 percent more starts.

## What it is

`PICK-GAP` (three lines, the picker's own control file, no code change): `gap 60`, `above 60`, `revert-over 88`. The
start gap is 60 s only while a host's 5-minute load is from 48 to 60; above 60 it is today's 120 s; under 48 the 20 s
low-load gap as today; the file sets itself aside when any host the call read passes 88. `parse-readback.py` shows the
live picker's answer with and without the file at each band edge (as intended on 000000000000).

It differs from the trial of 6 Dec (gap 45 up to load 80, revert at 90, which ended with a host at 96.69) in stopping
at 60, so it cannot keep feeding a host that is already filling.

## The figures behind it (store, both hosts, the 24 hours to 01:31Z on 7 Dec; `train/bin/measure/pace_bands.py`)

| 5-minute load | share of host-minutes | starts per host-minute |
|---|---|---|
| under 48 (gap 20 s) | 41% | 0.92 |
| 48 to 60 (gap 120 s) | 32% | 0.43 (the gap alone allows 0.5) |
| 60 to 65 | 9% | 0.42 |
| 65 to 75 | 12% | 0.35 |
| 75 to 90 | 6% | 0.27 |

The 1-minute load passed 96 in 31 separate episodes that day (58 host-minutes, 2.0%), with no step at all, mostly on a
host that had been at 40 to 60 ten to twenty minutes before. So the 1-minute load is measured as a RATE; it cannot be a
revert bar.

## Rulings (the XO, 7 Dec 01:40Z, after this session reported the busier hours)

The first minute (02:45Z) was WITHDRAWN: in the two hours to 01:38Z the hosts were over 96 on the 1-minute load in 5.4%
of host-minutes and above a 5-minute load of 65 for 39% of the time, and an outside 8-core job was about to land on
worker_b. The step may be written before the engine's switch-on only when ALL hold:
- the preceding two hours show host-minutes over 96 under 3% and no 5-minute load over 90;
- no routing-eval run is on worker_b;
- the `record` first-hour table is with the XO and the observer.
This session tells them when the conditions hold; the XO then gives the minute. If no such window comes before the
engine's install minute, it does not run that day.

Bars when it runs, the two hours before against the two hours after:
- keep it if starts per host-minute in the 48-to-60 band rise by at least a quarter;
- off the same hour if the share of host-minutes over 96 rises by more than 2 points; if any over-96 minute, or a
  5-minute load over 90, falls on a host that was in the 48-to-60 band in the 20 minutes before; or if reds per 100 rows
  rise by more than 2. The file's own stop at 88 stays.
- timed-test reds from rows that ran in a minute over 96 get the green re-run under cores, as today (lane 6 counts them).
- it comes off at or before the engine's switch-on: `install-engine.sh --switch-on` refuses while it exists.
- the clone move's "after" window ends at this step's minute; dropped rows are stated beside the starts; lane 3's
  routing-eval windows on worker_b are marked in the tables.

## Final ruling for 7 Dec (the observer, 12:39 AEDT; the XO the same minute)

The step does NOT run today and no minute is named: 5.4% of host-minutes above the cores and a 5-minute load of 92.7
in the hours before it, a gain of perhaps fifty rows until the evening's fix, and this session's own lowered confidence
that overload minutes would stay flat; the timed tests are not traded for speed. The file stays staged and unread by
the picker. It comes back only if the engine's switch-on slips past tonight: then a fresh two-hour read, for a quiet
stretch, on the bars above, through the observer.

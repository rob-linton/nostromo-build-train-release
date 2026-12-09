# Build-train changes: tracker

Kept by the build-train session on the operator's order of 9 Dec 2026 ([private quotation omitted]). One row per change. The build-train session builds and tests; the observer session decides when and in
what order a change goes live ([private quotation omitted]). Updated by a
20-minute loop and whenever a row's state changes.

States: **live** (in use on the train), **in observe** (installed, recording, not deciding), **built** (on a branch,
tested, not installed), **building**, **planned**, **dropped** (measured and not taken), **reverted** (went live and came
back out).

Last updated: 9 Dec 2026 00:58Z (11:58 AEDT).

## Outstanding, in the order proposed to the observer

| # | Change | State | Where | Evidence | Waiting on |
|---|---|---|---|---|---|
| A1 | Watchdog batch: reader of `rr/placements.log` (rows asked for and never launched), store-open fix, disk alert at the row guard's line, refused-queue alerts, hold-file alert for gate holds, tests run the checkout's engine, report tools | **live** 9 Dec 00:06:08Z (main revision-912739086; train-watchdog restarted alone) | main | Dry run beside the live page at 00:00Z; watchdog 88, placements 23, store-open 7, guard 70, collectors 14 | Done |
| A1a | Two false readings from A1 in its first ten minutes, fixed: ROW-NOT-LAUNCHED for a row launched in the same second under its name with the commit twice (change-revision-6902a9624); UNION-NOT-LAUNCHED for changes queued behind a working chain (change-revision-afe549cc4, change-revision-b72a2a40a) | **live** 9 Dec 00:15:14Z (main revision-2748e61df; train-watchdog restarted alone) | main | Tests from the real log lines and refusal records; placements 24 with 59 of 59 planted faults caught; watchdog 88; the false page stood 9 minutes | Done. Lesson: one dry run sees one minute; replay a new rule over a day of the record before it goes live |
| A2 | Load sampler as a unit (`train-load-sampler`) | **live** 9 Dec 00:51:04Z (`install-v3.sh --enable train-load-sampler`, on the observer's go) | main | Trial in the unit's own environment reached both hosts; 3 s without a reading at the change-over; the two watch unit files copied with it are disabled and inactive | Done |
| A3 | Next-rows rule in observe | built, on main since 8 Dec; rule file not written | engine `revision-3df6e8065` carries it; `/var/tmp/train-v3-next-observe-at-20261208.sh` | Approved by the observer 8 Dec | 15 minutes with no picker-file edit; the observer's minute |
| A4 | Stall rule counts rows waiting at the picker, not launcher units | **live** 9 Dec 00:17:31Z to 00:18:16Z (main revision-e139b95b3; train-evlog, train-sched-guard, train-watchdog restarted one at a time) | main | Store count 49 against an independent count of 49 at install; replay of three days; guard 77, watchdog 88 | `~/train-v3/SCHED-GUARD-OFF` still in: the guard's first 15 minutes were spoiled by the 00:20Z disk survey; a fresh 15 minutes from the first quiet minute, then the observer's word |
| A5 | The watchdog says a silent load sampler (`LOAD-SAMPLER-SILENT`) and a stopped timer (`TIMER-STOPPED train-autoarm.timer`) | built; with the observer for its read since 00:57Z | branch `recorder-rule-files` (revision-e74ffa68e); `/var/tmp/train-v3-recorder-and-two-rules-20261209.diff` (revision-bee39bd28) | Watchdog 91 cases; replay of 48 hours of the sampler's log (one warning, no page) and of the timer's 18 firings (none); dry run beside the live page | The observer's word; then train-watchdog restarted alone |
| A6 | Recorder copies the rule, class and pacing files and v3's control files, and stops copying the picker's waiter list | built; with A5 in one diff | same branch | 73 checks on made-up files, 28 of which fail on the old recorder; a read-only pass over the live folders: 22 files to add, 2 to remove | The observer's word; no restart (the drift timer reads it fresh) |
| A7 | Charge watch keeps its host-minute count across a restart | planned | `train/sched/charges/charge-tripwire-v4.py` | Count reset to 0 at 8 Dec 15:45Z and 23:19Z | Build |
| A8 | Start decision reads the 1-minute load (`rr/SCHED-V3-LOAD1`, observe and on), with its switch tool, watch and what-if reader. Ranked next by the observer; no loosening of any pacing limit until it is live | built 9 Dec 00:44Z; not installed | branch `start-load1` (revision-97282ea37); `docs/LOAD1-RULE.md` | 23 cases, 33 of 33 planted faults, 15 end-to-end, 26 watch cases; differential runs in `~/train-v3/evidence-load1/` | Differential runs to finish; the observer's read; then engine swap, observe for an hour, on with the watch |
| A9 | Reaper reads "this row carries" from lane 9's carry line | planned | `train/bin/reaper.py` | Five never-list entries added by hand on 8 Dec for rows kept through a head move | Design with lane 9 |
| A10 | README, CLAUDE.md, four agent skills, from-scratch setup guide, stale docs corrected | **on main** 9 Dec 00:55Z (revision-b5dfb8e8e), docs only | main | Two writing passes and a correction pass against the state of 00:55Z; no file other than `.md` differs | Done; kept current with each change |
| A11 | Re-count of the first white paper's 50 findings against today's state | planned | `docs/WHITEPAPER-CONS-MAP.md` | Last counted 6 Dec: 6 live, 17 partly, 3 built not live, 24 not addressed | After A10 |
| A12 | `charge-at-v4.sh` pins an old engine hash | planned | `train/sched/charges/charge-at-v4.sh` | Found by the docs review | Build with A7 |

## Pacing changes made on 8 to 9 Dec (UTC), with their results

| When (UTC) | Change | State | Result |
|---|---|---|---|
| 8 Dec 23:01:17 | `~/train-v3/SCHED-GUARD-OFF`: the guard reports and does not trip the engine | live, temporary | Prevents a false hand-over to the bash picker; comes out with A4 |
| 8 Dec 23:10:35 | Charges lowered (light kinds 6 to 3, others) | reverted 23:19:04 by the charge watch | worker_a over 96 for 128 s; charges do not buy throughput on a host near its cores |
| 8 Dec 23:11:04 | `rr/PICK-GAP`: start gap 30 s at a 5-minute load of 48 to 80 | live | No harm seen; the charges and the hold decide first |
| 8 Dec 23:24:15 | Last night's charge file back (6, 7, 10) | live | |
| 8 Dec 23:38:07 | Middle charge file (light kinds 4) | reverted 23:45:35 on the brake | worker_b over 96 for 95 s; one extra light row on a full host |
| 8 Dec 23:42:04 | Whole-suite cap 5 to 7 a host | stepped back to 6 at 23:58:22 on the brake | Both hosts over 96 for about 110 s at 23:48Z to 23:51Z |
| 8 Dec 23:58:22 | Whole-suite cap 6 a host | live | |
| 9 Dec 00:19:30 | `rr/SCHED-V3-PLACE` (observe only) set aside by the engine itself | out, left out on the observer's word | A host's 5-minute load passed the file's revert level during the disk survey; no decision changed |
| 9 Dec 00:22:34 | Charge file withdrawn by the charge watch (flat 10 a start) | waiting to go back | Tripped by the disk survey's load (worker_b 5-minute load 350), not by the file; last night's file goes back on the observer's minute when both hosts are under 85 |
| 9 Dec 00:35:58 | `rr/LOAD-HOLD` raised temporarily (363, following the 5-minute load down), self-restoring to 90 | temporary, on the observer's direction | After the survey both hosts read 5-minute loads in the hundreds at 1-minute loads of 37 and 56 and nothing started for 16 minutes; first starts 00:36:30Z |

## Incidents on the build hosts that touched these changes

| When (UTC) | What | Effect on the changes |
|---|---|---|
| 9 Dec 00:14 to 00:30 | A disk survey forked one `du` for every folder under /tmp and /var/tmp (169,130 entries on worker_b), launched three times; loads peaked at about 1,900 (worker_b) and 980 (worker_a). Stopped by lane 6 and, on the XO's word, by this session (process group checked member by member; no row touched); zero at 00:30:30Z | The charge watch withdrew the charge file; the guard logged would-trip lines (it did not act: the off file was in); the engine set the observe-only host-choice file aside; no start for 16 minutes. The engine stayed on throughout |

## Measurements handed to the observer (decisions that are not the build-train session's)

| When (UTC) | Measurement | Result | Decision |
|---|---|---|---|
| 9 Dec 00:04 | Checks a change pays for twice: the three per-head copies of the union's checks (`dup-checks.py 3`) | 3.9% to about 12% of all row CPU over three days; 2 red of 1,020 per-head results; the union red on them 0 times in 138 rows | The observer is directing the XO and lane 9 to let the union carry the three; re-count a day after |
| 8 Dec 23:58 | Load against CPU busy (`load-vs-busy.py 24`) | A 5-minute load of 80 to 90 is a median 74% CPU busy; disk wait 2 to 3% in every band | The hold of 90 stays |
| 8 Dec 23:58 | Start decision on the 1-minute load (`hold1-whatif.py`) | Would have held the 14 starts made as a host climbed into each overload; a held head could have started in 8 of 58 minutes | Build it (A8) |

## Measured and dropped

| Change | Why dropped |
|---|---|
| Load-aware host choice, acting (`rr/SCHED-V3-PLACE` mode on) | Would hold 27% of starts over a day and 61% in the refill hour of 8 Dec; stays in observe |
| Strict redirect and the "third form" of placement | 5% of starts moved; the third form failed its worst-case test (8 Dec) |
| Turning off one whole-suite run per change | The whole-suite cap is the scarce thing; switching it off lengthens that queue |

## Live since the white paper (for reference)

v3 scheduler engine (7 Dec), head rule (7 Dec), class floor (8 Dec), charge by row kind (7 Dec), reaper in mode all with the
same-tree rule (8 Dec), watchdog and status page, one whole-suite run per change (7 Dec), scoped tests, state store.

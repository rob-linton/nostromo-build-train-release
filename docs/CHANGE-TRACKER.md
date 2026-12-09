# Build-train changes: tracker

Kept by the build-train session on the operator's order of 9 Dec 2026 ([private quotation omitted]). One row per change. The build-train session builds and tests; the observer session decides when and in
what order a change goes live ([private quotation omitted]). Updated by a
20-minute loop and whenever a row's state changes.

States: **live** (in use on the train), **in observe** (installed, recording, not deciding), **built** (on a branch,
tested, not installed), **building**, **planned**, **dropped** (measured and not taken), **reverted** (went live and came
back out).

Last updated: 9 Dec 2026 01:12Z (12:12 AEDT).

## Outstanding, in the order proposed to the observer

| # | Change | State | Where | Evidence | Waiting on |
|---|---|---|---|---|---|
| A1 | Watchdog batch: reader of `rr/placements.log` (rows asked for and never launched), store-open fix, disk alert at the row guard's line, refused-queue alerts, hold-file alert for gate holds, tests run the checkout's engine, report tools | **live** 9 Dec 00:06:08Z (main revision-912739086; train-watchdog restarted alone) | main | Dry run beside the live page at 00:00Z; watchdog 88, placements 23, store-open 7, guard 70, collectors 14 | Done |
| A1a | Two false readings from A1 in its first ten minutes, fixed: ROW-NOT-LAUNCHED for a row launched in the same second under its name with the commit twice (change-revision-6902a9624); UNION-NOT-LAUNCHED for changes queued behind a working chain (change-revision-afe549cc4, change-revision-b72a2a40a) | **live** 9 Dec 00:15:14Z (main revision-2748e61df; train-watchdog restarted alone) | main | Tests from the real log lines and refusal records; placements 24 with 59 of 59 planted faults caught; watchdog 88; the false page stood 9 minutes | Done. Lesson: one dry run sees one minute; replay a new rule over a day of the record before it goes live |
| A2 | Load sampler as a unit (`train-load-sampler`) | **live** 9 Dec 00:51:04Z (`install-v3.sh --enable train-load-sampler`, on the observer's go) | main | Trial in the unit's own environment reached both hosts; 3 s without a reading at the change-over; the two watch unit files copied with it are disabled and inactive | Done |
| A3 | Next-rows rule (`rr/SCHED-V3-NEXT`): the next four asking rows are told to ask again in 5 s | built, in the pinned engine since 8 Dec; rule file not written. **Now the first lever for idle machines** | main; `train/sched/next.sh`, `next-watch.py` | Approved by the observer 8 Dec. 9 Dec 01:10Z: in an idle 20 minutes with 54 rows waiting, 78% of the time between starts was no eligible row having asked yet; estimate 4.2 starts a minute against 2.0 (`poll-latency.py`) | The observer's word for observe, then on with its watch |
| A4 | Stall rule counts rows waiting at the picker, not launcher units | **live** 9 Dec 00:17:31Z (main revision-e139b95b3); guard ARMED again 01:04:57Z (`~/train-v3/SCHED-GUARD-OFF` out, kept under a dated name) | main | Store count equal to an independent count at install; no guard line in its fifteen quiet minutes 00:45:15Z to 01:00:15Z with 48 to 57 rows at the picker | Done |
| A5 | The watchdog says a silent load sampler (`LOAD-SAMPLER-SILENT`) and a stopped timer (`TIMER-STOPPED train-autoarm.timer`) | **live** 9 Dec 00:59:30Z (main revision-17e34d2e3; train-watchdog restarted alone) | main | Watchdog 91 cases; replay of 48 hours of the sampler's log and of the timer's firings; dry run beside the live page; both new status lines read back | Done |
| A6 | Recorder copies the rule, class and pacing files and v3's control files, and stops copying the picker's waiter list | **live** 9 Dec 01:00:06Z (first run, commit revision-569fc25ce) | main | 73 checks; its first run added the 22 files predicted and removed the waiter list; its secret scan passed | Done. Standing condition from the observer: a person's or customer's name in a control file's comment is written as a role |
| A7 | Charge watch keeps its host-minute count across a restart | planned | `train/sched/charges/charge-tripwire-v4.py` | Count reset to 0 at 8 Dec 15:45Z and 23:19Z | Build |
| A8 | 1-minute start rule (`rr/SCHED-V3-LOAD1`, observe and on), its switch tool, watch and what-if reader | built; engine swap under way 01:07:53Z on the observer's go, for OBSERVE only. **Will not go on as built** | main revision-788ec641d (engine revision-cb3038738); `docs/LOAD1-RULE.md` | Tests: 23 cases, 33 of 33 planted faults, 15 end-to-end, 26 watch cases, four differential runs all equal. What-if on the raw record: it fails the observer's test at every window (at 300 s it still makes 2 of 6, 1 of 4, 2 of 4, 1 of 3 and 1 of 2 of the starts before yesterday's five runs over 96; at 120 s it adds starts in 24 of 58 minutes of that hour), and in the idle stretch it frees almost nothing because the hold was not the limit | Stays in observe as a record of each host's picks; a charge window is judged from that record after A3 |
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
| 8 Dec 23:58 | Start decision on the 1-minute load (`hold1-whatif.py`) | Would have held the 14 starts made as a host climbed into each overload; a held head could have started in 8 of 58 minutes | Build it (A8). The fuller replay of 9 Dec 01:10Z corrected this: see the next two rows |
| 9 Dec 01:10 | The 1-minute rule on the raw record, windows 60 to 300 s (`load1-raw-whatif.py`; its charge figures equal the record's in 95% and 98% of readings) | No window refuses the starts before yesterday's runs over 96; short windows add starts in the overload hour; in the idle stretch every window frees 11 or 12 asks in 20 minutes | Not switched on |
| 9 Dec 01:10 | What held starts in an idle 20 minutes with 54 rows waiting (`poll-latency.py`) | The head of the queue started on its first ask in 29 of 40 gaps; 78% of the time between starts was no eligible row having asked yet (a waiting row asks every 64 s) | The next-rows rule (A3) first |

## Measured and dropped

| Change | Why dropped |
|---|---|
| Load-aware host choice, acting (`rr/SCHED-V3-PLACE` mode on) | Would hold 27% of starts over a day and 61% in the refill hour of 8 Dec; stays in observe |
| Strict redirect and the "third form" of placement | 5% of starts moved; the third form failed its worst-case test (8 Dec) |
| Turning off one whole-suite run per change | The whole-suite cap is the scarce thing; switching it off lengthens that queue |

## Live since the white paper (for reference)

v3 scheduler engine (7 Dec), head rule (7 Dec), class floor (8 Dec), charge by row kind (7 Dec), reaper in mode all with the
same-tree rule (8 Dec), watchdog and status page, one whole-suite run per change (7 Dec), scoped tests, state store.

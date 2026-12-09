# Build-train changes: tracker

Kept by the build-train session on the operator's order of 9 Dec 2026 ([private quotation omitted]). One row per change. The build-train session builds and tests; the observer session decides when and in
what order a change goes live ([private quotation omitted]). Updated by a
20-minute loop and whenever a row's state changes.

States: **live** (in use on the train), **in observe** (installed, recording, not deciding), **built** (on a branch,
tested, not installed), **building**, **planned**, **dropped** (measured and not taken), **reverted** (went live and came
back out).

Last updated: 9 Dec 2026 02:29Z (13:29 AEDT), by a read of the clock (the stamp before this one, "02:33Z", was written without one and ran ahead).

## Outstanding, in the order proposed to the observer

| # | Change | State | Where | Evidence | Waiting on |
|---|---|---|---|---|---|
| A1 | Watchdog batch: reader of `rr/placements.log` (rows asked for and never launched), store-open fix, disk alert at the row guard's line, refused-queue alerts, hold-file alert for gate holds, tests run the checkout's engine, report tools | **live** 9 Dec 00:06:08Z (main revision-912739086; train-watchdog restarted alone) | main | Dry run beside the live page at 00:00Z; watchdog 88, placements 23, store-open 7, guard 70, collectors 14 | Done |
| A1a | Two false readings from A1 in its first ten minutes, fixed: ROW-NOT-LAUNCHED for a row launched in the same second under its name with the commit twice (change-revision-6902a9624); UNION-NOT-LAUNCHED for changes queued behind a working chain (change-revision-afe549cc4, change-revision-b72a2a40a) | **live** 9 Dec 00:15:14Z (main revision-2748e61df; train-watchdog restarted alone) | main | Tests from the real log lines and refusal records; placements 24 with 59 of 59 planted faults caught; watchdog 88; the false page stood 9 minutes | Done. Lesson: one dry run sees one minute; replay a new rule over a day of the record before it goes live |
| A2 | Load sampler as a unit (`train-load-sampler`) | **live** 9 Dec 00:51:04Z (`install-v3.sh --enable train-load-sampler`, on the observer's go) | main | Trial in the unit's own environment reached both hosts; 3 s without a reading at the change-over; the two watch unit files copied with it are disabled and inactive | Done |
| A3 | Next-rows rule (`rr/SCHED-V3-NEXT`): the next four asking rows are told to ask again in 5 s | **live, ON** 9 Dec 01:23:16Z, rows 4; its watch is the unit `train-next-watch` | main | Ten minutes of observe record passed the observer's two conditions. On: the next eligible row asks 6 s after a start (20 s before); decision time unchanged (median 4.05 s); the picker's lock is held 5.3% of the time | Done. Polling is no longer the limit: 83% of the wait between starts is now the pace hold |
| A3b | Confined head (`rr/SCHED-V3-CAPHEAD`): with a whole-suite row at the head and the only open host at its whole-suite cap, an ordinary row may start there | in observe since 9 Dec 01:31:35Z (no case in thirty minutes of observe from 01:58:49Z to 02:28:53Z: 615 decisions, none would go; it stays in observe through the cut); its watch is the unit `train-caphead-watch` | main (in the engine since 8 Dec) | 9 Dec 01:24Z to 01:28Z: a promoted whole-suite row sat 206 s at the head; worker_a was open by pace for 179 s of it and 153 asks from ordinary rows were told to wait | A script switches it on the first time the observe record catches one qualifying case (the observer's standing word), then reads ten minutes with an automatic undo |
| A4 | Stall rule counts rows waiting at the picker, not launcher units | **live** 9 Dec 00:17:31Z (main revision-e139b95b3); guard ARMED again 01:04:57Z (`~/train-v3/SCHED-GUARD-OFF` out, kept under a dated name) | main | Store count equal to an independent count at install; no guard line in its fifteen quiet minutes 00:45:15Z to 01:00:15Z with 48 to 57 rows at the picker | Done |
| A5 | The watchdog says a silent load sampler (`LOAD-SAMPLER-SILENT`) and a stopped timer (`TIMER-STOPPED train-autoarm.timer`) | **live** 9 Dec 00:59:30Z (main revision-17e34d2e3; train-watchdog restarted alone) | main | Watchdog 91 cases; replay of 48 hours of the sampler's log and of the timer's firings; dry run beside the live page; both new status lines read back | Done |
| A6 | Recorder copies the rule, class and pacing files and v3's control files, and stops copying the picker's waiter list | **live** 9 Dec 01:00:06Z (first run, commit revision-569fc25ce) | main | 73 checks; its first run added the 22 files predicted and removed the waiter list; its secret scan passed | Done. Standing condition from the observer: a person's or customer's name in a control file's comment is written as a role |
| A7 | Charge watch keeps its host-minute count across a restart; floor watch does not pull on a promoted row's old wait | built 9 Dec 01:36Z | branch `charge-watch-count` (6186477); `/var/tmp/train-v3-watch-fixes-20261209.diff` (revision-59c324b5b) | Charge watch test file passes with 5 new cases; floor watch 12 cases, one with the exact 01:24Z sequence | The observer's read; then train-charge-watch and train-floor-watch restarted one at a time |
| A7b | The nothing-to-test pass (`rr/SCHED-V3-TLSCOPE`): a row whose launcher found that the change touches no backend crate says `tlscope=none` in its hint and does not ask the whole-suite cap. With it on the same branch: the balance clause (`rr/SCHED-V3-TLBAL`) and named rows ask the cap (`rr/SCHED-V3-TLNAME`), both held for after the cut | **built** 9 Dec 02:28Z, nothing installed | branch `tl-balance` (revision-eeb16b62d); `docs/TLBAL-RULE.md` | 36 hours of record: 95 of 211 whole-suite starts had nothing or little to test; they used 17 place-hours and waited 42 hours for a place (a lane's scoped ones: median 18 min, longest 205). A scoped row is NOT light by name: half cost what a full row costs. 43 unit cases, 45 of 45 planted faults, 21 end-to-end cases, differential against the bash picker equal with no file and in observe. CORRECTION: the first form of this row said seven whole-suite rows sat under a cap of six on worker_a at 01:35Z. It was six (the store, the picker's line of 01:40:23Z, the host's row scripts); the cap was exactly met, so a cap of 6 is the state that overran | The observer's read after the release's pre-cut rows have ended, observe first. The launcher's half is lane 6's, ordered by the observer through the XO (the version with no engine change first). The honesty check (`train/bin/measure/tlscope_honesty.py`, report-only) needs no engine change |
| A7c | When a start's load arrives: a full row uses one to two processors for twenty to twenty-five minutes and then four to eight, and a start is charged for five minutes, so rows started together through a lull peak together after their charges have gone. The per-row CPU record under-counts phases made of many short processes (test programs compiling and linking), so the table is built from each slot's own CPU accounting | planned (tomorrow's per-kind charge table gains a column: when) | `train/bin/measure/kind_ramp.py`, `tl_kinds_cpu.py` | Three overloads on 9 Dec each followed a lull (the survey, the guard's trip, the hold). 02:00:38Z to 02:19:24Z: 33 starts in nineteen minutes at 5-minute loads of 39 to 59, then both hosts over 96 | Build after the cut; the observer has the finding |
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
| 9 Dec 00:45:40 | Last night's charge file back | withdrawn again 01:38:36 by its watch | This time on the train's own load (worker_a 5-minute load 85 or more for 181 s) |
| 9 Dec 01:12:21 | Engine swapped while deciding, revision-3df6e8065 to revision-cb3038738 (it knows `rr/SCHED-V3-LOAD1`) | live | 300 of 300 equal; flag off 4 s |
| 9 Dec 01:12:39 | `rr/SCHED-V3-LOAD1` in observe | in observe; does not go on | Its replay: stricter than today's rule whenever a host climbs (it would have held 8 of 23 starts in a quarter hour) and frees almost nothing on an idle host |
| 9 Dec 01:23:16 | `rr/SCHED-V3-NEXT` on, rows 4 | live | First ask after a start 6 s against 20 s |
| 9 Dec 01:24:20 | `rr/SCHED-V3-FLOOR` pulled to observe by its watch; back on 01:29:01 on the observer's minute | live | The pull was a row promoted to the release class with 20 minutes of old wait, not a fault of the rule (fix: A7) |
| 9 Dec 01:31:35 | `rr/SCHED-V3-CAPHEAD` in observe | in observe | See A3b |
| 9 Dec 01:38:27 | Whole-suite cap 6 to 5 | live (the brake) | worker_a over 96 for three minutes from 01:35:06Z (peak 119.2, CPU 86 to 89% busy) with seven whole-suite rows on it |
| 9 Dec 01:38:36 | Charge file withdrawn by its watch: a flat 10 a start | live until the observer's minute | |
| 9 Dec 00:35:58 | `rr/LOAD-HOLD` raised temporarily (363, following the 5-minute load down), self-restoring to 90 | temporary, on the observer's direction | After the survey both hosts read 5-minute loads in the hundreds at 1-minute loads of 37 and 56 and nothing started for 16 minutes; first starts 00:36:30Z |
| 9 Dec 01:46:42 | The guard set the engine aside (overload clause) | fixed and re-armed 01:58:49 | The load was not the engine's doing. Fix live 01:57:48Z (main revision-dca8ea438): the overload clause needs three or more engine starts on that host in ten minutes; replayed on the record before it went in |
| 9 Dec 01:59:10 | `rr/SCHED-V3-FLOOR` on again, with the re-arm | live | |
| 9 Dec 02:00:38 | Last night's charge file back, on the observer's two conditions checked by the script | withdrawn 02:24:05 on the brake (one reading over 115) | Both hosts over 96 on the 1-minute load from 02:19Z (worker_a about four minutes, peak 128.5; worker_b peak 120.3). 33 rows had started in nineteen minutes onto drained hosts. The file is probably not the cause (the flat 10 admits about as many at those loads); it stays out until the release's pre-cut run has ended, on the observer's word |
| 9 Dec 02:15:07 | Comment in `rr/TL-CAP` corrected (six rows, not seven); the cap is still 5 | live | On the observer's word; the number did not change |

## Incidents on the build hosts that touched these changes

| When (UTC) | What | Effect on the changes |
|---|---|---|
| 9 Dec 00:14 to 00:30 | A disk survey forked one `du` for every folder under /tmp and /var/tmp (169,130 entries on worker_b), launched three times; loads peaked at about 1,900 (worker_b) and 980 (worker_a). Stopped by lane 6 and, on the XO's word, by this session (process group checked member by member; no row touched); zero at 00:30:30Z | The charge watch withdrew the charge file; the guard logged would-trip lines (it did not act: the off file was in); the engine set the observe-only host-choice file aside; no start for 16 minutes. The engine stayed on throughout |
| 9 Dec 02:19 to 02:24 | Both hosts over their processors after a refill: worker_a 1-minute load to 128.5, worker_b to 120.3, CPU pressure to 11.6% and 18.0% | Charge file withdrawn 02:24:05Z. 39 rows ran through it; at 02:30Z 9 green, 2 red (a chat row failing 38 byte-for-byte comparisons, its own red; lane row l3s1tl, one test failed, for lane 3 to read), 2 stopped on purpose, 26 running. The observer's term for the cut: its rows launch onto hosts steady for ten minutes |

## Measurements handed to the observer (decisions that are not the build-train session's)

| When (UTC) | Measurement | Result | Decision |
|---|---|---|---|
| 9 Dec 00:04 | Checks a change pays for twice: the three per-head copies of the union's checks (`dup-checks.py 3`) | 3.9% to about 12% of all row CPU over three days; 2 red of 1,020 per-head results; the union red on them 0 times in 138 rows | The observer is directing the XO and lane 9 to let the union carry the three; re-count a day after |
| 8 Dec 23:58 | Load against CPU busy (`load-vs-busy.py 24`) | A 5-minute load of 80 to 90 is a median 74% CPU busy; disk wait 2 to 3% in every band | The hold of 90 stays |
| 8 Dec 23:58 | Start decision on the 1-minute load (`hold1-whatif.py`) | Would have held the 14 starts made as a host climbed into each overload; a held head could have started in 8 of 58 minutes | Build it (A8). The fuller replay of 9 Dec 01:10Z corrected this: see the next two rows |
| 9 Dec 01:10 | The 1-minute rule on the raw record, windows 60 to 300 s (`load1-raw-whatif.py`; its charge figures equal the record's in 95% and 98% of readings) | No window refuses the starts before yesterday's runs over 96; short windows add starts in the overload hour; in the idle stretch every window frees 11 or 12 asks in 20 minutes | Not switched on |
| 9 Dec 01:10 | What held starts in an idle 20 minutes with 54 rows waiting (`poll-latency.py`) | The head of the queue started on its first ask in 29 of 40 gaps; 78% of the time between starts was no eligible row having asked yet (a waiting row asks every 64 s) | The next-rows rule (A3) first |

| 9 Dec 01:33 | What a row uses after it starts, by charge kind (`kind_ramp.py`, 1,172 rows) | First five minutes: a median 2.0 to 2.5 cores, 3.3 to 5.4 at the 90% point; peak minute of the first ten: 7 to 12 cores at the 90% point. Charges of 6 to 10 sit between the two | No loosening tonight; per-kind charges from this record, with its kind attribution fixed, replayed on the overshoots |
| 9 Dec 01:36 | Is the load figure the right thing to hold on (`load_vs_pressure.py`; red rows' logs scanned) | At loads of 90 to 110 the CPU is 82 to 85% busy at the median and CPU pressure appears there; timeout reds sit at high load AND high pressure, which move together; 40% of long green rows crossed 96 and passed | The hold is not on the wrong variable; the hosts run near 55% because of the charges' standing reserve |
| 9 Dec 02:02 | Balance clause replayed on 24 hours | 43 of 200 whole-suite starts went to the fuller host, 18 onto a host two or more ahead (an earlier count of 68 and 49 was too high: starts the store never saw end were taken as running). The clause would move 4 at once and make 14 wait, longest 1.6 min; one row off the fuller host on the night of 9 Dec. Cheap and modest | Observer: held for after the cut |
| 9 Dec 02:13 | How long a release row waits for a whole-suite place at a full cap | 132 whole-suite rows ended in 24 hours: from a random minute the next ends within ten minutes 56% of the time, within twenty 80%, longest gap 67 min. The cap has no pass for a release row | Observer: the cut's full row is launched first; no script raises the cap |

## Measured and dropped

| Change | Why dropped |
|---|---|
| Load-aware host choice, acting (`rr/SCHED-V3-PLACE` mode on) | Would hold 27% of starts over a day and 61% in the refill hour of 8 Dec; stays in observe |
| Strict redirect and the "third form" of placement | 5% of starts moved; the third form failed its worst-case test (8 Dec) |
| Turning off one whole-suite run per change | The whole-suite cap is the scarce thing; switching it off lengthens that queue |

## Live since the white paper (for reference)

v3 scheduler engine (7 Dec), head rule (7 Dec), class floor (8 Dec), charge by row kind (7 Dec), reaper in mode all with the
same-tree rule (8 Dec), watchdog and status page, one whole-suite run per change (7 Dec), scoped tests, state store.

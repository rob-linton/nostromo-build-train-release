# A319: more read helpers for the RAM test database (LIVE since 27 Dec 2026, 13:03:15 AEDT)

**What.** The test database in memory on the build machine (127.0.0.12, `/dev/shm/l6-rampg`, PostgreSQL 18.7) runs with
`io_method=worker` and the default `io_workers=3`. All 64 slots share those three processes for file reads. Raise it to 16.
It takes effect on a reload: no restart, no row is touched.

```
psql -X -h /dev/shm/l6-rampg/sock -U builder -d postgres -c "ALTER SYSTEM SET io_workers = 16" -c "SELECT pg_reload_conf()"
psql -X -h /dev/shm/l6-rampg/sock -U builder -d postgres -At -c "SHOW io_workers"      # must say 16
```

Undo, the same way: `ALTER SYSTEM RESET io_workers` and `SELECT pg_reload_conf()`; `SHOW io_workers` says 3. The folder is in
memory: after a restart of the machine lane 6's own start script makes it anew, so the line has to go in there too if it stays.

**Why (measured, read only).** `nextest-lanes` gives every test a fresh database and prints what that cost.

| Hour (UTC, by the row's last write) | Resets | Mean | Worst | Sum |
|---|---|---|---|---|
| 25 Dec 02 to 06 | 18,737 | about 0.24 s | 1.3 s | 73 min |
| 26 Dec 03 | 19,792 | 0.52 s | 6.3 s | 171 min |
| 26 Dec 22 | 17,655 | 0.72 s | 24.2 s | 211 min |
| 26 Dec 23 | 15,979 | 1.34 s | 37.1 s | 357 min |
| 27 Dec 00 | 12,733 | 1.54 s | 26.4 s | 326 min |
| 27 Dec 01 | 18,886 | 2.43 s | 30.3 s | 764 min |

The last line is 12.7 hours of test time in one hour (it runs side by side inside a row, so a row gets longer by less than that).
What the database showed at 02:00:05Z: 13 `CREATE DATABASE` all waiting on `AioIoCompletion`, the oldest 3.1 s, all three helpers
on the processor, and an autovacuum worker waiting on the same helpers. Not the cause: connections (48 to 183 of 3,000), idle
holders (none over 5 minutes), a transaction that holds the cleaning back (none).
The mass `DROP DATABASE` (up to 86 at once, up to 61 waiting on `ProcSignalBarrier`) looks worse, but no test waits for it
(`scripts/nextest-lanes.sh`, "Nothing waits on them").

**Confirmed:** the setting, the times, the waits. **Hypothesis:** that three helpers are the main reason, and that the rc 3 "pool timed
out, no test ran" steps (seven between 11:48 and 12:40 AEDT) are the same wait. The two hours after the change decide it.

**Before and after.** Mean and worst reset per hour, `resets.sh` beside this file, against the resets of the same hour; rc 3 "NO DATA" steps.
**Stated brake:** the mean of the first full hour is not lower than 1.5 s with 10,000 resets or more, or the machine's system share
of the processors rises by 5 points: undo, and look at `shared_buffers` (1 GB) next.

## Result, 27 Dec 2026 14:10 AEDT: kept

Rows that ended 12:03 to 13:03: 13,393 databases, 2.42 s on average, worst 28.9 s, 4 rows with "no test ran". Rows started after 13:03:15: 5,244, 0.35 s, worst 3.0 s,
none. System share of the processors 10 -> 9.5 %. The load was lighter in the second half of the hour, so part of the gain can be the load. Read again at 20:00.
Ruled out as the cause of the rise: connections, rows side by side, the template's size, the size of `pg_shdepend`'s index (a lookup takes 1 ms). What began about
09:00 AEDT on 27 December is not known.

## Second reading, 27 Dec 2026 20:32 AEDT: stays

| Hour (AEDT, by the row's last write) | Resets | Mean | Worst | System share of the processors |
|---|---|---|---|---|
| 14 | 13,889 | 0.36 s | 14.7 s | 7.6 % |
| 15 | 20,406 | 0.35 s | 2.8 s | 8.6 % |
| 16 | 8,310 | 0.34 s | 3.1 s | 6.3 % |
| 17 | 12,210 | 0.36 s | 2.3 s | 9.1 % |
| 18 | 11,228 | 0.33 s | 2.4 s | 7.8 % |
| 19 | 8,029 | 0.26 s | 2.2 s | 6.0 % |
| 20, to 20:32 | 4,290 | 0.26 s | 1.8 s | 4.1 % |

No step ended with "no test ran" (rc 3, pool timed out) in these hours; before the change there were six between 10:00 and 13:00. The hour from 15:00 made more
databases than any of the bad hours (20,406 against 12,733 to 18,886) at 66 % user time against 73 %, so the gain is not the lighter load alone. The 14.7 s of the
hour from 14:00 is one row that may have started before the change (not checked). The limit for looking further was 1 s on average: not reached, so what began
about 09:00 on 27 December is not taken up. `SHOW io_workers` says 16.

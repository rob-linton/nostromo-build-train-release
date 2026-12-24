# The idle-folder cleaner's load limit is the start hold

**Decided by** the observer, 22:58 AEDT 24 Dec 2026 (delegated). **Installed by** lane 6, on the XO's GO.

`rr/l6-reclaim-loop.sh` starts `~/l6-reclaim-idle.sh` on the build machine. That script did nothing while load1 was over
80, a limit from 8 Dec and a smaller machine. On 24 Dec it skipped four passes in a row at load 80 to 98 (11:35Z to
11:42Z) while the disk was falling about 200 GB an hour.

The loop now passes `LOADMAX` from line 1 of `rr/LOAD-HOLD` (240 today), read at every pass. No file or a bad value
means 80. The 40 GB size limit, the idle checks and the host script do not change.

1. Check that the live file is `l6-reclaim-loop.sh.before` (`SHA256SUMS`).
2. Keep a backup, install `l6-reclaim-loop.sh.after` by a same-folder `mv`, mode 0555.
3. `systemctl --user restart l6-reclaim-loop.service` (bash reads the old text until then), between passes: the last log
   line is `PASS worker_b`. A pass cut short can leave a `remote-target-l6.reclaim-*` folder; the janitor's `reclaim`
   scope removes it.
4. A line in `rr/CHANGES`. Undo: the backup back, and the same restart.

Fixture: `bash fixture.sh l6-reclaim-loop.sh.after` gives 7 passed; the old script fails 6. It touches no host.

**Read one hour after:** free GB and its fall per hour, slot wait p90, 3-hour time to merge. If the wait or the merge
time is worse and the fall is no better, put 80 back and tell the observer.

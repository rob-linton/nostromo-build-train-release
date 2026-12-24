# janitor-budget-on (A253): the janitor takes over the idle slots' build folders

**LIVE since 2026-12-24T16:18:05Z** (the observer's yes, 25 Dec 03:13 AEDT; lane 6 installed it and stopped its loop first). Corrected file 2422bf94 LIVE since 17:11:27Z. A settings file, no code: `~/train-v3/disk-janitor.conf` (there was none).

## Why the old loop stopped acting (measured 24 Dec 2026, 15:50Z to 16:05Z)

`~/l6-reclaim-idle.sh` scans every process on the machine again FOR EACH idle slot. One such scan took 54 s (2,013 processes, load 185). Sizing a folder took 0 to 8 s.
With 24 idle slots, the scans alone pass its 600 s limit; it deletes only after the last slot, so it deletes nothing. Its last delete was 14:33Z. The janitor scans once a pass.

## What it does

`budget` on; its load ceiling 240 (the start hold; 80 kept it from measuring or deleting anything tonight); a slot picked in the last 30 minutes is left alone (as long as
the picker's ledger remembers); a lock-queue folder is never a candidate. The operator's line is unchanged: it starts over 50% used and goes on to 45%.

## Dry runs, 24 Dec

| When | Free | Would clean | Measured | Took |
|---|---|---|---|---|
| 15:50Z, as shipped | 1,679 GB (60.6% used) | 22 paths, 4 of them lock queues | nothing: load 156 over the ceiling 80 | 47 s |
| 16:02Z, these settings, `budget` only | 1,611 GB (62.2%) | 18 paths, all idle slots or `target-sampleci-embed` | 347 GB, none unknown | 110 s |
| 16:06Z, this file, all four scopes | 1,609 GB (62.3%) | 18 paths, 15 of them build folders | 282 GB, none unknown | 142 s |

**It does not reach 45 to 50% by itself**: about 1,890 to 1,960 GB free, 54 to 56% used. The busy slots hold the rest: 64 slots held about 1,480 GiB at their last starts.
The other piece is 14 `remote-target-guest` folders, 244 GiB, newest file 17 to 24 Dec, most in busy slots, which this scope leaves alone.
They are IN USE: `rr/guest_gate.py` sends dependency-update and guest changes there (last rows 24 Dec 03:15Z to 03:39Z). A clean costs the next such row a full build; lane 6 stages any step.

## Cost

Rows with an API step in the last 15 h: 31.4 min at the median from an empty folder (16 rows), 31.0 from one over 30 GiB (131 rows); at the third quarter 55.6 against 40.1.
So near 0 at the median. If each of 18 cleaned slots cost 15 minutes once an hour, 4.5 build-hours of the 33 an hour. Small sample, rows not matched.

## Fault of 24 Dec 2026, 16:55Z and 17:04Z: two guest folders deleted

The observer had ruled at 03:21 AEDT (16:21Z) that `remote-target-guest` stays. The first settings file did not say so. The scope takes every warm target of an idle slot, and the
guest folders escaped the first passes only because their slots were busy. Slots 1 and n went idle, and 6.5 GB in each was deleted. No row was live there. The cost is one full build
for the next guest row in each of those two slots. The optimiser stopped the janitor at 17:07:55Z (`DISK-JANITOR-OFF`). This file now names the folder in `never_patterns`, and the
test has a line for it, which the first file fails.

## Install and undo

1. Lane 6: `systemctl --user disable --now l6-reclaim-loop.service`, then check that no `l6-reclaim-idle` process is left on the build machine. (The janitor stands back while one runs.)
2. Copy `disk-janitor.conf` to `~/train-v3/`, run `test-budget-conf.py` on the copy (9 ok), and read the next `train-disk-janitor` pass.

Undo: remove the file, then enable lane 6's loop again. `~/train-v3/DISK-JANITOR-OFF` stops every apply pass at once.

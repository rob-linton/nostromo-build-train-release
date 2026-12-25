# A273b: a tighter build-folder cap while the disk is short

At a row's start its slot's build folder is emptied over 60 GB while under 1,200 GB is free, over 30 GB under 800; above that as A273 (120 GB, 175 at 50% used
or less). `L6_CAP` overrides. The observer's yes: 25 Dec 2026 22:07 AEDT. `apply.py <rr> [--write]`, then `test.py <rr>` (24 lines OK).

Replay over 1,182 row starts in the 14 h to 22:06 AEDT 25 Dec: no extra cold start, because free space never went under 1,200 GB. With 60 GB in force all day,
363 rows would have started cold, so it stays tied to the free figure. The 11 folders over 60 GB held 1,034 GB.

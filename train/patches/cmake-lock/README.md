# A329 (the observer's YES of 27 Dec 2026 20:49 AEDT, on the file 61d15171df7d; INSTALLED on the build machine by lane 6, 29 Dec 2026 12:48 AEDT): one configure of aws-lc-fips-sys at a time

**The fault.** A row ends on `CMake Error at aws-lc/CMakeLists.txt:1471 (configure_file): No such file or directory`. The CMake file of the crate
(0.14.1, lines 1470 and 1471) writes two headers into the crate's own source folder, and all rows of the build machine share that folder
(`~/.cargo/registry/src`). CMake writes them through one fixed temporary name, so two configures in the same moment take the file from under each other.
Two kept outputs of 66,654 (17 to 27 December 2026) hold the line: #90939's package check, and row `l9Bf-468b3aec-1`. The second is the same by its words, not proven.

**The cure.** One file, `~/.cargo/bin/cmake`, on the build machine. That folder is first in the `PATH` of every row (12 of 12 running cargo processes read), so no
`PATH` changes and no variable is set. (The variable `CMAKE` would do it too, but cargo watches it for this crate: every warm build folder would build the crate
and all above it again. No build output watches `PATH`: two slots read.) The file:

- sends everything that is not a configure of `aws-lc-fips-sys-<version>` straight to `/usr/bin/cmake`;
- for that one, waits for a lock at most 120 s (`L6_CMAKE_WAIT`), then builds on WITHOUT it, as today; the same when the lock cannot be opened;
- changes no word given to cmake, prints nothing, gives cmake's own end code; the child does not inherit the lock;
- writes one line to `~/.cache/l6-cmake-lock/gave-up.log` when a wait gave up.

**The test** (`test.sh <file>`, about 5 minutes; a copy of the real crate in `/home/builduser/opt-cmake-scratch`, nothing else is touched), run twice on the build
machine, 27 December 2026, 20:38 and 20:43 AEDT:

| | without | with |
|---|---|---|
| 2 configures at once, 20 + 40 rounds | 7 rounds with the fault | 0 |
| 8 at once, 5 + 10 rounds | 4 rounds with the fault | 0 |
| one alone, median of 7 | 1.44 s / 1.23 s | 1.59 s / 1.26 s |
| the file and the lock by themselves, median of 40 | | 0.015 s / 0.012 s |

Also: the same stdout and stderr; the same 118 files (lines sorted, one time stamp left out; two runs of the real cmake give 0 differences by the same measure);
`CMAKE_COMMAND` in the cache is `/usr/bin/cmake`; a holder that does not let go: waited its 3 s, then ended well, one line in the log, none in the output; a holder
ended by SIGKILL and a helper left behind do not keep the lock; other projects do not wait; end code 37 arrives as 37. 20 of 20, twice.

**Not covered.** A build that does not take `~/.cargo/bin` first. A whole row was not run with it. The lock holds one machine.

**It has an end.** Version 0.14.2 of the crate writes the two headers only when `ENABLE_SOURCE_MODIFICATION` is on, and its build script turns that off: with that version
the fault is gone, and this file can go.

**The match on a real row** (the observer's condition 2). cargo printed for `l9Bf-468b3aec-1`, `~/review_lane/raw/named/468b3aec-l9Bf-0-yDYEyF.out`, line 903 (its folder shortened to `<slot>`):
`running: cd "<slot>/debug/build/aws-lc-fips-sys-9e50d57fd8c7562e/out/build" && CMAKE_PREFIX_PATH="" LC_ALL="C" "cmake" "/home/builduser/.cargo/registry/src/index.crates.io-f3df1c1be751f313/aws-lc-fips-sys-0.14.1" "-B" "<slot>/..." ...`
The program is called by its bare name, so the `PATH` decides, and the first word is the crate's folder: it matches.

**Install (lane 6; not before the 05:17 run and the package of 28 December are through).**
1. On each machine it goes to, first: `/usr/bin/cmake` exists, and `command -v cmake` with a row's `PATH` says `/usr/bin/cmake`. Both lines into the CHANGES entry. Where it is not so, do not install.
2. Copy `cmake` to `~/.cargo/bin/cmake`, mode 755, read the sha back (61d15171df7d), `cmake --version` once. The path goes into `train/bin/host-mirror.conf` (the optimiser).
3. The first row that builds the crate cold leaves a lock file in `~/.cache/l6-cmake-lock`: one line to the observer.

Undo: remove the file.
**After a day:** outputs with the line (wanted 0), lines in `gave-up.log` (wanted 0). **Brake:** any row that ends on the file itself, or three lines in `gave-up.log` in a day: remove it.

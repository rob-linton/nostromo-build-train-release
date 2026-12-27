# stop-guard: `rr/ec2-stop-started.sh` finds the row's own guard

The live script (d12e6ad8521a) looks for a process named `timeout`. On the build machine since 16 Dec 2026 a row's guard is `/usr/bin/gnutimeout`, so an
ordinary started row was never stopped ("REFUSE 0 timeout candidates"), and of a row with a timeout inside its step only that inner one ended.
The patch takes the outermost of the two names under the row's log; not exactly one = REFUSE. `L6_STOP_DRY=1` says which one, and stops nothing.

- new file: 35af61f610d0. The observer's yes: 28 Dec 2026 07:10 AEDT. Lane 6 installs. Undo: its backup beside the file.
- `python3 t.py <script>`: six shapes, dry only; it refuses a script without the dry switch.
- **Not proven until a real stop**: the first is of an optional row; the optimiser reads that the group is gone.
- **Known limit**: a row launched from under another timeout is refused (the walk goes up to process 1). For the next edition.
- Lane 6 stops its own rows with `rr/reap-pgid.sh`; that does not change.

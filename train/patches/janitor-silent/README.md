# janitor-silent: the watchdog says when the disk janitor has stopped

Proposed 12 Dec 2026 with the disk janitor (`docs/DISK-JANITOR.md`). A patch file, not applied: `train/bin/watchdog.py`
is unchanged in this branch. It goes in when the janitor's timer is installed, by the route in `CLAUDE.md` for a
train script (read by the observer first; restart `train-watchdog` and read its first journal lines).

## Why

The cleaner before the janitor was a hand-started loop. It died with a reboot of the fleet box at 11:24Z on 11 Dec
2026, nobody saw it stop, and worker_b lost about 2,760 GB of free space in 25 hours. The `DISK` alert speaks when
the disk is nearly full; nothing speaks when the cleaner is gone.

## The change (66 added lines, none removed)

- `janitor_facts()` reads `~/train-v3/disk-janitor.last`, which `disk_janitor.py --apply` writes on EVERY pass,
  whatever the pass did: `t` (when) and `ok_t` (the last pass that read its host and all its inputs).
- `rule_janitor_silent(f)` raises **`JANITOR-SILENT`** (warn) when the last pass is over 30 minutes old
  (`TRAIN_WD_JANITOR_SILENT_S`, default 1,800; the timer fires every 10 minutes and a pass takes 16 at most), when
  passes run but none has been good for 30 minutes (the message carries the last pass's own words), when the file
  cannot be read, or when the timer's unit file is installed and the file was never written.
- Not installed and never run: silent. Switched off by `~/train-v3/DISK-JANITOR-OFF`: one info line, `JANITOR-OFF`.
- The rule needs no store, so it still speaks while `train-evlog` is down.
- `TIMERS` gains `train-disk-janitor.timer` (period 600 s), so `TIMER-STOPPED` and `TIMER-RUN-FAILED` cover it too.
  A janitor pass that could not read its host or an input exits 1, which `TIMER-RUN-FAILED` reports at once.

## Files

- `watchdog.py.diff`: the difference, against `train/bin/watchdog.py` with sha256
  `e566b0c751585273909bf1e35150acd00982edf5492b7a5529e8a3f52c5a7ded` (origin/main at a5574bc0).
  `git apply --check train/patches/janitor-silent/watchdog.py.diff` passes on that file.
- `test-janitor-silent.py`: 24 cases on a temp copy of `train/` with the diff applied. The pass file it reads is
  written by the janitor's own `write_last()`. Its first case is the red: before the patch the rule does not exist.

## Checked on 12 Dec 2026

- `python3 train/patches/janitor-silent/test-janitor-silent.py`: 24 pass, 0 fail.
- `python3 train/tests/test_watchdog.py` on a copy of `train/` with the diff applied: 109 passed, 0 failed.
- Not done: a replay of the rule over a day of the record (`CLAUDE.md`, "before a new alert goes live"). There is no
  record to replay until the janitor has run; replay it over the first day's `disk-janitor.last` history
  (the `janitor.pass` events in the store) before relying on it.

## Undo

`git apply -R train/patches/janitor-silent/watchdog.py.diff`, restart `train-watchdog`.

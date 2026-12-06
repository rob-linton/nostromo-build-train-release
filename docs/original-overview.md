# build-train

The build train: the merge queue and pre-merge verification system for the product repositories.

- `docs/PLAN.md`: the v3 plan (6 Dec 2026) and its status.
- `live/`: the scripts, units and control files as they run on the fleet box, recorded by `train/bin/snapshot.py`
  (a timer commits every live change within minutes). Read `live/SKIPPED.txt` for what was not copied.
- `train/`: v3 code: event log and state store, watchdog, reaper, units, tests.

Nothing in `live/` is edited here yet: the live folders are the source and this is their history. Phase 2 of the
plan inverts that.

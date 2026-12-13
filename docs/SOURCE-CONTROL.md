# Putting the whole build train under source control

The operator, 13 Dec 2026 (~12:10Z): [private quotation omitted]. This page is the
measured state that morning, the fix in three parts, and who owns each step. Times are UTC.

## 1. What was true on 13 Dec 2026 (measured by the optimiser, 12:05-12:25Z)

- **Versioned, reviewed and tested:** v3's supervision code in `train/` (watchdog, reaper, recorder, cleaner, poster,
  measure tools), deployed from the installed checkout.
- **Recorded but not reviewed or tested: the merge path.** The merge loops (`rr/automerge-loop2.sh`, `rr/automerge.sh`,
  `rr/automerge-loop-l9.sh`, `rr/automerge-l9.sh`, `rr/merge-int-l9.sh`, `rr/merge-pinned.sh`, `rr/merge_bar.py`), the picker
  (`rr/slotpick.sh`, `rr/slotdefault.sh`), the launchers (`rr/auto-one.sh`, `rr/autocover.sh`, `rr/queue-X-*.sh`,
  `/tmp/lane_six/lp.sh`, `/tmp/lane_six/queue-X-l1-rows-run.sh`), the guards (`rr/headgate.sh`, `rr/rule2.sh`, `rr/premerge-sim*.sh`) and
  the signer (`/var/tmp/lane-nine/autosign-l9.py`, 6,588 lines, 571 KB) are edited in place by lanes 6 and 9, each edit with a
  `.bak` and a change-log line. The recorder (`train/bin/snapshot.py`, `train-drift.timer`) copies them into `live/` every
  10 minutes: an edit is recoverable and dated, but nothing reviews or tests it before it runs.
- **Gaps in the recorder.** It read only the top level of `rr/` and only listed names, so these had no history: the switch
  files (`CI-OFF`, `CLIPPY-AT-CUT`, `GATES34-SCHEDULED`, the `*-OFF` switches, `HOLD-<PR>.txt`), the control lists
  (`moved-to-cut.txt`, `CUT3-KEEP.txt`, `headgate-allow.txt`, `security-gates.txt`), lane 6's change log `rr/CHANGES`, and the
  folders `rr/lintcut/` (the scheduled-run, grade and CodeQL scripts that live units run), `rr/autoarm/` and
  `rr/lane_six-durable/`. `/tmp/lane_six/l7s3-deliver.sh` is skipped by the secret scan: a false positive (it reads its key from SSM;
  the scan matched an INI template line).
- **The age purge.** `/usr/lib/tmpfiles.d/tmp.conf` ages `/tmp` at 10 days and `/var/tmp` at 30 days, cleaned daily by
  `systemd-tmpfiles-clean.timer`; nothing exempts the train's folders. Live units run scripts from `/tmp/lane_six`
  (`headcache-writer.sh`, which writes `rr/pr-heads.tsv`; the `postcut-rows-*.sh` launchers; `arm-first-seq-noc.sh`), and
  live scripts call 26 more there. A file survives only while something reads it: on 13 Dec every file in the train's folders
  had been read at about 09:02Z on 12 Dec (one incidental full read), which is all that kept 65 files in
  `/var/tmp/build-train` (unchanged since 8-9 Nov) alive. By change time: 55 scripts in `/tmp/lane_six` were unchanged 10 days or
  more and 1,242 files in `rr/` 20 days or more. A switch file is tested by existence, never read, so it ages from its
  creation: `rr/CI-OFF` (12 Dec) would vanish about 11 Jan and the CI grade would silently come back.
- **The durable copy of `/tmp/lane_six` is stale.** `rr/lane_six-durable/restore.sh` (unit `l6-lane_six-restore`) puts back 5 files when
  they are missing. Two of them, `lp.sh` and `queue-X-l1-rows-run.sh`, differ from the live files: a restore would bring
  back old code without a word. Two files that live scripts call are already gone: `/tmp/lane_six/l6-docsgate-exec-par.py`
  (4 references) and `postcut-rows-N.sh` (a template name).

## 2. The fix

| Part | Change | Owner | Route | State |
|---|---|---|---|---|
| A. No purge | `/etc/tmpfiles.d/build-train.conf`: `x` lines for `/tmp/lane_six`, `/var/tmp/example-lane`, `/var/tmp/lane-nine`, `/var/tmp/lane-fleet`, `/var/tmp/build-train`, `/var/tmp/lane_six`, the lane 6 checkpoint folders and `/var/tmp/bt-narrow-stage`. Staged at `/var/tmp/bt-narrow-stage/tmpfiles/build-train.conf` (sha256 `revision-dd3d38138`), dry-run clean | optimiser | sudo: a minute the observer names, then read back with `systemd-tmpfiles --cat-config` | **LIVE** 13 Dec 12:22Z: the XO installed it (node_c root grant), sha256 `revision-329677304`, with 2 lines added (`/var/tmp/flutter-3.44.2`, `/var/tmp/developer-xo`); read back by the optimiser with `systemd-tmpfiles --cat-config` |
| B. Full record | The recorder copies the switch files, the control lists, `rr/CHANGES`, `rr/lintcut/`, `rr/autoarm/`, `rr/lane_six-durable/` (branch `recorder-switches` revision-dcd3d7dc7, 97 tests pass) | optimiser | a train script: the observer reads it, then it is pushed to `main` | **LIVE** 13 Dec 12:22Z on `main` (revision-e4d73ba25), observer-read; before it went in, the 57 new files passed the secret scan and a token-like scan with 0 flags. **Verified after the first run** (12:30Z, recorder commit revision-a62652894): 57 files added under `live/rr/` (the switch files incl. `CI-OFF`, `CHANGES`, `moved-to-cut.txt`, `CUT3-KEEP.txt`, `headgate-allow.txt`; 18 in `lintcut/`, 7 in `lane_six-durable/`, 2 in `autoarm/`); no SECRET-PATTERN line for them in `live/SKIPPED.txt`; a token-like rescan of the 57 committed files: 0 flags; no xo-go or one-off file came in |
| C1. No stale restore | `rr/lane_six-durable/restore.sh` restores every live-called `/tmp/lane_six` file from the newest recorded copy in `live/lane_six/` (10 minutes old at most), not from a hand-kept copy of 5 | lane 6 | lane 6's file: a patch through the XO | **The stale copies are refreshed** 13 Dec 12:21:23Z (lane 6; `lp.sh` revision-348ff3086, `queue-X-l1-rows-run.sh` revision-8243e48d4, all 5 copies equal to live, read back by the optimiser). Restoring the whole set from `live/lane_six/` is lane 6's, low priority behind W1 |
| C2. The repo is the source of the merge path | `lanes/` in this repo holds the merge-path files above at their live paths, with a manifest (repo path, live path, owner lane). `lanes/install.sh <file>` copies a committed file to its live path with a `.bak`, a sha read-back and a change-log line, and refuses if the live file changed since the last install (an in-place edit). The same model as the engine (`train/sched/install-engine.sh`) | optimiser builds the tools; lanes 6 and 9 move their editing | process change: the XO and the observer agree, lanes adopt per file | **Tools built** 13 Dec 12:25Z on branch `lanes-source`: `lanes/manifest.tsv` (26 files: 23 lane 6, 3 lane 9), `lanes/sync.py` (status, import, install), 23/23 tests (21 at first; I reported 24 by miscount); the 26 files imported as they ran (all SAME). Waiting for the observer's read, then lane 6 adopts first |
| C3. Drift alert | `lanes/drift.py`: a live merge-path file that differs from its committed copy is an alert on the status page (an edit made in place). It never stops a merge (the operator's order of 9 Dec: PRs are never paused) | optimiser | supervision code: the observer reads it | `lanes/sync.py status` gives the drift report now (read-only; the optimiser runs it hourly). The watchdog alert comes after lane 6 adopts |
| C4. Tests before install | The lanes' fixtures (for example `test-crit` 23/23, the DUPCHECK `fixture3.sh` 56/56, the slotpick tests) move to `lanes/tests/` and run on the repo copy before `install.sh` | lanes 6 and 9 | with C2 | proposed |

Order: A and B first (they lose nothing and change no behaviour); then C1; then C2 to C4 one lane at a time, the signer
last, between W1 rows.

## 3. Keeping this page current

When a part lands, set its state with the time and sha. When the recorder's scope changes, update README section 12,
"Known gaps".

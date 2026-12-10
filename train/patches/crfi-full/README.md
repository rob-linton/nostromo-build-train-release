# Patch: crfi, the frontend integration_test files in the cut's full run

The Captain's order 2 (15:37 AEDT 10 Dec 2026): from the next release, the cut's full run also runs
`frontend/integration_test` (95 entries on main f0f7cf0f: 93 `*_test.dart` files, three support files and one seed
script) beside crall and crfe-full, and only there ("the only full run is the pre-cut run"), not on every change. Any red is
fixed or named to him before the release. Owner of the cut row set: lane 6. This patch is lane 4's build-and-prove half,
handed to lane 6 through the XO (build-train rule: lane 6's `rr/` and `/tmp/lane_six` files are changed by lane 6).

*In plain English: the release check gains one more row that runs each frontend integration test file on its own, on a
build host with no screen, and says which files passed, failed or did not really run.*

## Files

| File | What | Goes to |
|---|---|---|
| `queue-X-feit.sh` | New. One row, one step `T:frontend-integration-tester`: `flutter pub get --enforce-lockfile`, then ONE `flutter test <file> -d flutter-tester` per `*_test.dart`, 900 s each | `/var/tmp/example-lane/rr/queue-X-feit.sh` |
| `cutready-nonbackend.sh` (+ `.orig`, `.diff`) | One `run crfi ...` line after crfe, the header comment and the CHANGES line | `/tmp/lane_six/cutready-nonbackend.sh` |
| `test-feit.sh` | The fixture test (below) | stays here |

`.orig` is the live `/tmp/lane_six/cutready-nonbackend.sh` as read on 10 Dec 2026 (sha256 973c004e76d9, equal to
`live/lane_six/cutready-nonbackend.sh`). Rebuild the hunk on the live file if it has moved by the swap minute.

## Why it is shaped like this

- **One `flutter test <file> -d flutter-tester` per file, headless:** the repo's documented per-file grading practice
  (FlutterFrontend `Testing.md`: "each `integration_test/*_test.dart` on its own with `-d flutter-tester`", 93 files in
  about 45 minutes on two worktrees). XO ruling (b), 10 Dec: chosen over `queue-X-chatit.sh`'s `-d linux` under
  `xvfb-run`, which builds and launches the Linux desktop app once per file and could pass the slot's 6 h timeout with
  93 files. One file per run, as chatit does (lane 6, 1 Dec: in one `flutter test integration_test -d linux` only the
  first app attached).
- **A file that needs a desktop device is NOT-RUN with its reason, never a pass** (the observer's condition, 10 Dec): a
  file that fails only on `MissingPluginException` (a platform plugin or window API flutter-tester lacks), with no
  assertion failure in it, reads `FEIT-FILE NOT-RUN ... reason=needs-desktop-device: <the exception>`. A file with both
  stays a FAIL. The dry run lists every such file, so it is known what the cut run does not cover.
- **Per-file lines:** `FEIT-FILE <PASS|FAIL|TIMEOUT|NOT-RUN> rc= secs= <file> <+pass ~skip -fail>`, a failing file's
  first 6 error lines under it, then `FEIT-SUMMARY files= pass= fail= notrun= RAW=` and `STEPSECS=`. A red names its
  file. Raw output per file is kept on the host: `~/review_lane/raw/feit/<tag>/<path with / as __>.out`.
- **NOT-RUN is not a pass:** a file that exits 0 with no passing test (all skipped, for example the live-seed files with
  no `SEED_FILE`) is listed as NOT-RUN and counted apart. The step still passes on NOT-RUN alone, so the cut is not
  blocked by a file that needs a live stack, but every such file is named in the result for the Captain.
- **No live backend:** every file gets `--dart-define=SAMPLECI_IT_BASE_URL=http://127.0.0.1:9` (a closed port). Two files
  default to a dev backend: `block_compression_toggle_test.dart` (`localhost:3001`, signs in as admin and toggles a
  setting) and `classification_review_bulk_resolve_test.dart` (`localhost:3004`). On a shared build host they must not
  reach whatever listens on those ports; with the closed port they fail fast and name themselves.
- **Floor:** fewer than `L6_FEIT_FLOOR` files (default 93, main f0f7cf0f's count) fails the step with
  `FEIT-FLOOR-FAIL` (rc 4), so files that go missing are not read as green.
- **Cut only:** refused unless `L6_CUT_FULL=1`, with one `NOFULL refused` line and nothing launched, as
  `queue-X-fe.sh full` is (the Captain's 22:00 order). `cutready-nonbackend.sh` sets it on the crfi line.
- **Flutter 3.44.2 only:** the step stops with `NO-FLUTTER-3.44.2` (rc 7) on a host without the pin.
- **Tag:** `crfi-<sha8>-<slot>`, no PR number, like the other cut rows. The class line `tag:crfi` joins the cut's
  exact-tag list at the cut GO (cut plan section 0).

## Test

`bash test-feit.sh`: a temp rr directory with a stub `slotdefault.sh` and a stub slot `q` that only records the step,
then the recorded step run against a fake checkout with stub `flutter` and `xvfb-run` on PATH. No live file, no slot
pick, no launch, no Flutter. 23 cases, `FAILS 0` on 10 Dec 2026 (one checks the row calls no `xvfb-run` and no Linux
desktop config; two cover the desktop-device NOT-RUN rule). Three mutations checked by hand: dropping the closed-port
`--dart-define` fails 1 case; counting an all-skipped file as a pass fails 3; dropping the desktop-device rule fails 2.

Not covered by the fixture: a real Flutter run on a build host. That is the dry-run row on main (below).

## Dry run

The XO's step 3: one dry-run row at main f0f7cf0f through lane 6, with `L6_CUT_FULL=1` set by the XO's word for that
row. Its per-file counts and wall time go to the XO, and every red on main is named with its cause from the raw output.

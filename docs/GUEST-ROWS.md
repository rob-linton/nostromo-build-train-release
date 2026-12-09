# Guest changes: their own test rows (`train/bin/guest_rows.py`)

The owner's order, 9 Dec 2026: [private quotation omitted].

A **guest** is an outside author: anyone other than the fleet's own logins (`TRAIN_FLEET_AUTHORS`, default
`demo-maintainer`) or a robot. The rule is `author_kind()` in `train/lib/guests.py`: one definition, used by the status page,
this planner and the watchdog. The planner does not load the page's module.

When a guest opens a change with the `train` label, guest intake admits it and the guest arm runs its STANDARD
checks. Until now nothing then started the change's OWN tests; lane 6 placed them by hand on 9 Dec. This program is
the missing step. Today it only PLANS: it works out which rows a guest change needs from the files it changes, prints
them as lane 6 would write them, and launches nothing.

## What is built, and what is not

| Part | State |
|---|---|
| `plan()`: files changed -> rows and notes | built, tested |
| `eligible()`: may the step act on this change at this commit | built, tested |
| The dry command | built |
| Launching the rows through lane 6's commands | NOT built. `--launch` refuses and ends 3 |
| The ledger (one line for each change and commit launched) | NOT built. Described below |
| The unit file `train-guest-rows` (every two minutes) | NOT built |
| The watchdog rule GUEST-WAITING (a guest change two hours with nothing started) | built and tested in `train/bin/watchdog.py`; live when the watchdog is next installed and restarted, which is not this change's to do |
| The watchdog warning on the note "files this step has no row for" | NOT built |

## The dry command

```
python3 train/bin/guest_rows.py --dry --cache /some/folder     # every open guest change
python3 train/bin/guest_rows.py --pr 86105 --cache /some/folder  # one change, whoever wrote it
python3 train/bin/guest_rows.py --dry --json plan.json           # also write the plan as JSON
```

`--dry` is the default and the only mode. For each change it prints: whether the step may act on it and why not; how
many files it changes; what it could read on this machine; each planned row with the line a launcher of lane 6 would
hold for it; and the notes.

What a dry run reads, and nothing else:

- the train's store `~/train-v3/state.db`, opened read-only;
- guest intake's admission files `rr/guest-state/armed-<PR>-<first 8 of the commit>`;
- the guest arm's result files `arm_worker/l6-<PR>-res-<host>-par.json` (the newest one for the change);
- GitHub, once for each change and commit: the change's file list. With `--cache` the list is kept in that folder and a
  second run does not ask GitHub again. Without `--cache` nothing is kept;
- lane 6's clone of the product, with git reads only (`cat-file`, `merge-base`, `ls-tree`). It never fetches into it;
- lane 6's `rr/gated-rows.py --labels`, its own calculator for the feature-gated rows (git reads and a table; no cargo);
- lane 6's `rr/docs_no_rows.py`, its one shared definition of a documentation file.

It writes one file only: the one `--json` names. It keeps no state.

`--ask-docs`: for a change that is documentation only by its file list, also ask lane 6's script for its verdict now.
It is off by default because that script reads GitHub and may fetch into lane 6's clone.

## Who is eligible

All of these must hold. Every one that fails is named in the printed reason.

1. The change is OPEN.
2. Its author is a guest.
3. It has a train label (`train` or `train2`).
4. It is not a draft.
5. It has no hold label (`HOLD_LABEL` in `train/lib/guests.py`, the pattern the status page uses).
6. Guest intake has admitted it AT THIS COMMIT. The step reads intake's decision; it never makes its own.
7. Its standard checks have a result that counts for this commit. That is `arm_state()` in `train/lib/guests.py`, the
   page's rule: the result file was written after the commit appeared, and when the arm's own log names a commit, the
   log decides. A result file that cannot be read (over 200 KB, not a list) is "not known", which is not a result.
8. The step has not already launched for this change at this commit (its ledger; empty today).

## The table: files changed -> rows

Row names follow lane 6's for guest rows. `<PR>` is the change number.

| Files changed | Row | Lane 6's command |
|---|---|---|
| `frontend/test/**/*_test.dart` | `gfe<PR>`: a Flutter FILE row over exactly those files | `queue-X-fe.sh file <commit>`, `L6_FETEST` |
| `frontend/lib/<folder>/...` | added to `gfe<PR>`: the test folder that mirrors it, `test/<folder>`, one level. And `gfa<PR>`: an analyze row | `queue-X-fe.sh file` and `analyze` |
| `frontend/assets/i18n/*.json`, or a `lib` file in an `i18n` folder | added to `gfe<PR>`: `test/core/i18n` | `queue-X-fe.sh file` |
| `backend/crates/<c>/tests/<name>.rs`, changed or new | `a<PR>r`: one step, that test program alone | `queue-X-l1-rows.sh` |
| any file of `backend/crates/<c>/` | `a<PR>r`: clippy and fmt for the changed crates together | `queue-X-l1-rows.sh` |
| any file of `backend/crates/<c>/` | `a<PR>tls`: the scoped tests-lane row | `nltl` of `/tmp/lane_six/nltl.inc` |
| a crate that a feature-gated row covers | `gatedef` (or `gated<PR>`): that gated row only | `queue-X-gated.sh <commit> <base>`, `L6_GATED_ONLY` |
| a standard check the arm could not run because cargo is blocked there | `gcb<PR>`: one gate row of exactly those scripts | `queue-X-gaterow.sh <commit> <tag> '<scripts>'` |
| documentation only, by lane 6's `rr/docs_no_rows.py` | none. Note: "documentation checks only" | |
| end-to-end files (`e2e/`, `frontend/integration_test/`), `.claude/`, lock and manifest files, `bench/`, `tests/embed/`, `MCP-chrome-testing/` | none. NAMED in a note: "nothing on the train runs these" | |
| anything else | none. Note: "files this step has no row for: ..." | |

The rules behind the rows:

- **Flutter.** Never the whole suite; the mode is `file` or `analyze`, never `full`. A changed test file is passed by
  its path under `frontend/`. For a changed `lib` file the folder that mirrors ITS folder is added, one level: when
  that folder holds tests only directly in it, the folder is passed (as lane 6 passed `test/core/i18n`); when it also
  has sub-folders with tests, only the tests directly in it are passed and a note says the sub-folders are left out.
  A mirror folder that does not exist at the commit adds nothing, and a note says so. A file directly under
  `frontend/lib` adds no folder (its mirror is the whole suite). When the commit's file tree cannot be read, no
  mirror folder is planned and a note names it. A file that sits inside a folder already in the list is not named
  twice. An analyze row is planned only when a file under `frontend/lib` changed.
- **Rust.** One step for each changed test program:
  `../scripts/test-lane.sh cargo test --locked -p <crate> [--features ...] --no-fail-fast --test <name> -- --test-threads=1`.
  Then one clippy step (`--all-targets -- -D warnings`) and one fmt step (`cargo fmt --check ... && echo FMT-OK`)
  over all changed crates together. NEVER a crate-wide `--tests`, `--lib` or a workspace-wide test: change-revision-647281ffe grew to
  393 GB that way. A crate's folder name is its package name (checked for all 75 crates on 9 Dec). The feature list of
  a crate comes from lane 6's own lines: `sample_project-api` and `sample_project-arrow-flight` are on record; any other crate
  gets its default features and a note. A file under `tests/<folder>/` is a helper, not a test program: no step, a note.
- **The scoped tests-lane row.** Planned when a file of a backend crate changed. The planner writes the `nltl` call
  with lane 6's step, byte for byte from its launcher 1483. `nltl` decides the pick hint itself at launch, from the
  product script's own plan output (`tlscope=none` when it says "crates=none" or "crates=0", else the capped hint).
  The planner only says which it expects. It is LEFT OUT, with a note, when `backend/Cargo.toml` or
  `backend/Cargo.lock` changed: the tests-lane script would then run the whole backend.
- **The gated row.** The dry run asks lane 6's own calculator which gated rows the change needs. One or more: one gated
  row limited to exactly those labels with `L6_GATED_ONLY` (for the embedded front-end alone the tag is lane 6's
  `gatedef`). None: no row, and a note. When the read cannot be done (a commit is not in the clone, the calculator is
  not there), the planner says "gated rows: not known without the gated read; lane 6's command computes them at
  launch" and plans a gated row with no filter, so `queue-X-gated.sh` decides (it prints GATED-NONE when none
  applies). It is left out, with a note, when `backend/Cargo.toml` changed: every gated row would run.
- **The cargo-blocked gate row.** Some standard checks cannot run where the arm runs, because cargo is blocked there on
  purpose. In the arm's result such an item has a result code that is not 0 together with a `cargo_blocked` count of 1
  or more, or the marker `L6-CARGO-BLOCKED` in its tail. They are "not run: needs a build host", not failed. One gate
  row runs exactly those scripts on a build host; past nine scripts it is split (`gcb<PR>`, `gcb<PR>b`, ...). An item
  the arm marked `NOT-RUN` is not planned by this rule and is listed in a note. A real failure (not 0, cargo not
  blocked) is not run again: "failed in the standard checks; for its author"; one that is on the hand-kept list of
  checks that fail on main too (`~/train-v3/ARM-RED-ON-MAIN.tsv`) is said so and not charged to the change. What became
  of each check is decided in ONE place, `classify()` in `train/lib/guests.py`, which the status page uses too; the
  planner holds no classifier and no reader of the arm's files of its own. The tail is read for the marker only; no
  tail text is copied anywhere.
- **Documentation.** The program holds no definition of a documentation file. It loads lane 6's script and asks its
  function about each path. For a change that is documentation by every file, the verdict (with lane 6's link checks)
  is the script's own, asked with `--ask-docs`; lane 6's commands ask it again at every launch anyway.
- **Caps.** At most 6 rows for one change, 40 entries in one Flutter row, 40 test programs in one Rust row, 9 scripts
  in one gate row. Whatever is left out is named in a note. Nothing is dropped unseen.
- **Names from a change are other people's text.** Lane 6's commands put test paths, crate names and script names into
  a shell line on the build host. So a name goes into a row only when it matches a strict pattern (letters, digits,
  `_ . / -`, no `..`, no leading dash). A name that does not is LEFT OUT and named in a note; it is never passed and
  never "fixed". Commands are kept as a list of words and a map of environment words, never as a shell string.

## What a planned row holds

`name`, `kind` (`fe-file`, `fe-analyze`, `l1-rows`, `gated`, `scoped-tl`, `gate-cargo-blocked`), `pick` (the launcher's
slot pick that comes first, or none when the command picks its own slot), `env` (lane 6's environment words in its
order; `L6_SLOT` is empty until a slot is picked), `argv` (the command as a list), `cwd`, `needs_db`, `timeout` (the
`timeout N` in front of the launch command, in seconds), `reason` (one line naming the files) and `files`.

## What it never does

- It never launches in this build. `--launch` prints "launching is not enabled in this build; the observer says when"
  and ends 3.
- It never writes to GitHub: no comment, no label, no status. The results reach the author through lane 9's existing
  guest verdict comment (unit `l9-ca2-verdict`), one comment kept up to date. For that writer to read them, the rows
  this step launches must be ordinary rows in the train's store, launched through lane 6's commands like anyone's.
- It never decides who is let in. It reads guest intake's admission file for the change and commit.
- It never plans for a commit that has moved, a draft, a held change, a change with no train label, or a fleet or robot
  author.
- It never plans the whole Flutter suite, a crate-wide `--tests`, a workspace-wide test or a whole-backend tests-lane run.
- It never passes a name it has not checked, and never puts a name into a string for a shell to evaluate.
- It never runs anything on a build host, never calls the slot picker, never runs a `queue-X` script.
- It never fetches into lane 6's clone and never writes under `~/train-v3`, `rr/` or `/tmp/lane_six`.
- It never raises a row's class, touches a running row or retries a red row.

## How the plan was checked against lane 6's hand choices

Lane 6 placed rows by hand on 9 Dec for change-revision-c46ac29c6 and change-revision-39f0a2977 (launcher 1475), change-revision-e6d7302e7 (launcher 1483) and change-revision-84c594e0c
(launcher 1490), and none for change-revision-c1f990e7b. `train/tests/test_guest_rows.py` keeps the six file lists as GitHub returned
them and lane 6's launcher lines byte for byte, and requires `launcher_line()` of each planned row to equal lane 6's
line. Where the plan differs on purpose, the name of the test says why. The side-by-side file for 9 Dec is
`/var/tmp/train-v3-guest-rows-dry-20261209.md`.

```
python3 train/tests/test_guest_rows.py        # the planner's cases: no network, no live store, no live folder
python3 train/tests/test_guests.py            # train/lib/guests.py: who is a guest, the arm's standard checks
python3 train/tests/guest-rows-mutants.py     # plants one fault at a time in the planner; the tests must go red for each
python3 train/tests/guests-mutants.py         # the same for the library and the watchdog's GUEST-WAITING rule
```

## Not built yet

1. **Launching.** One launcher for each change in lane 6's form (`/tmp/lane_six/postcut-rows-N.sh`, run by `systemd-run`),
   each row behind the slot picker as an ordinary row, lane 6's `res()` writing the line in `rr/placements.log`.
2. **The ledger.** One line for each change and commit launched: time, change, commit, the row names, the launcher
   number. It is what makes condition 8 above true, so a commit is launched once.
3. **The unit** `train-guest-rows`, every two minutes, dry until the observer says on.
4. **The watchdog warning** on a change whose notes hold "files this step has no row for".

## The watchdog rule GUEST-WAITING (built)

`train/bin/watchdog.py`, one warning naming every change it applies to: an OPEN change of a guest author with a train
label, not a draft, with no hold label and no line in `rr/hold-int.txt`, when either

1. it has been at its present commit for over two hours and the guest arm has no standard-check result for that commit
   ("armed, no standard checks"; the last line of the arm's own log `run-<PR>-par.log` is shown, at most 160 characters,
   made safe to print); or
2. its standard checks have a result for that commit and, for over two hours since that result, the store holds no row
   at that commit ("standard checks done, own tests not started"). A row counts in any state, by the commit's first 8
   hex in its name; a launch still waiting at the picker counts only once the store holds its row.

The watchdog has no file list and does not ask GitHub, so it cannot know that nothing of a change is runnable. Its
message says: [private quotation omitted]. Until this planner launches and keeps its ledger, such a change
stays in the warning: the ledger line "nothing runnable at this commit" is what will let the rule go quiet (open point).
The threshold is `TRAIN_WD_GUEST_WAITING_S` (default 7200). The rule reads the store twice and each guest change's small
arm file; it is skipped, and its alert held, while the recorder is not writing.

## Open points

- The field lane 9's verdict writer needs from this unit's ledger, if any.
- Which unit starts the standard checks the arm marked NOT-RUN for a guest (for change-revision-84c594e0c: check-bin-target-tests,
  check-integration-targets-compile, the two consumer-workspaces checks, check-vector-security-suites,
  check-share-cap-guard). This step lists them and plans none.
- A check that PASSED in the arm although cargo was blocked there (check-gate-nonvacuity-floors, in every guest
  result of 9 Dec). This step names it and does not run it again.
- A file outside `backend/` that a backend test reads (the product's `scripts/check-tests-lane-readers.tsv`). The
  tests-lane script knows these; a file list alone does not show them, so a change that touches only such a file
  gets no scoped tests-lane row here.
- The questions for lane 6 on its interface are in the dry comparison file of 9 Dec.

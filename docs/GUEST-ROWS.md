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
| Launching the rows through lane 6's commands (`train/bin/guest_launch.py`) | built and tested against a made-up launcher; DRY BY DEFAULT. It launches only with `--launch` AND the switch file at `mode on`. Never run against lane 6's real commands: see "things not verified" in the launch section |
| The ledger `<state>/guest-rows-ledger.jsonl` | built |
| The unit files `train/systemd/train-guest-rows.service` and `.timer` (every two minutes) | in the repo only; not installed, not started |
| The switch tool `train/bin/guest-rows.sh on | dry | status` | built |
| The watchdog rules GUEST-WAITING (a guest change two hours with nothing started) and GUEST-NOTHING-RUNNABLE (one that has nothing the train can run: an info line) | built and tested in `train/bin/watchdog.py`; live when the watchdog is next installed and restarted, which is not this change's to do |
| The watchdog saying "the train has no row for K of its files" | built, as part of GUEST-WAITING (two hours after the standard checks, when no row has started); the launch path says the same in its log at planning time |
| The watchdog rule GUEST-ROW-UNSEEN (a guest's row under a name the guest verdict writer cannot find) | built and tested; live when the watchdog is next installed and restarted |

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

- the train's store `~/train-v3/state.db`, opened read-only: the changes, and the rows at each change's commit;
- guest intake's admission files `rr/guest-state/armed-<PR>-<first 8 of the commit>`;
- the guest arm's result files `arm_worker/l6-<PR>-res-<host>-par.json` (the newest one for the change);
- GitHub, once for each change and commit: the change's file list. With `--cache` the list is kept in that folder and a
  second run does not ask GitHub again. Without `--cache` nothing is kept;
- lane 6's clone of the product, with git reads only (`cat-file`, `merge-base`, `ls-tree`, `show`). It never fetches
  into it and never makes a worktree in it;
- the product's own feature list for each changed crate (see "Rust" below);
- lane 6's `rr/gated-rows.py --labels`, its own calculator for the feature-gated rows (git reads and a table; no cargo);
- lane 6's `rr/docs_no_rows.py`, its one shared definition of a documentation file;
- lane 6's `rr/nltl-step.txt`, the published text of the scoped tests-lane step;
- lane 6's `rr/GUEST-CAPS`, the guest cap;
- lane 6's launch records `rr/launch/<row>.json` of the rows the store holds at the commit.

It writes one file only: the one `--json` names. It keeps no state.

`--ask-docs`: for a change that is documentation only by its file list, also ask lane 6's script for its verdict now.
It is off by default because that script reads GitHub and may fetch into lane 6's clone.

`--ignore-green`: plan as if no row were green at the commit yet. It is for comparing a plan with a hand-written
launcher; the default reads the rows.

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
| `frontend/test/**/*_test.dart`, `frontend/integration_test/**/*_test.dart` | `gfe<PR>`: a Flutter FILE row over exactly those files | `queue-X-fe.sh file <commit>`, `L6_FETEST` |
| `frontend/lib/<folder>/...` | added to `gfe<PR>`: the test folder that mirrors it, `test/<folder>`, one level. And `gfa<PR>`: an analyze row | `queue-X-fe.sh file` and `analyze` |
| `frontend/assets/i18n/*.json`, or a `lib` file in an `i18n` folder | added to `gfe<PR>`: `test/core/i18n` | `queue-X-fe.sh file` |
| `backend/crates/<c>/tests/<name>.rs`, changed or new | `a<PR>r`: that test program alone (one step each up to six in a crate; above six, one step for the crate naming each) | `queue-X-l1-rows.sh` |
| any file of `backend/crates/<c>/` | `a<PR>r`: clippy and fmt for the changed crates together | `queue-X-l1-rows.sh` |
| any file of `backend/crates/<c>/` | `a<PR>tls`: the scoped tests-lane row | `nltl` of `/tmp/lane_six/nltl.inc` |
| a crate that a feature-gated row covers | `gated<PR>`: that gated row only | `queue-X-gated.sh <commit> <base>`, `L6_GATED_ONLY` |
| the `Cargo.lock` of a Rust workspace other than the backend's own (`tools/*`, `backend/fuzz`, `backend/vendor/*`, `portal-auth`, ...) | `glk<PR>`: for each such workspace an advisories check, and for each that does not ship a locked-resolve check | `queue-X-l1-rows.sh`, no database |
| a standard check the arm could not run because cargo is blocked there | `gcb<PR>`: one gate row of exactly those scripts | `queue-X-gaterow.sh <commit> <tag> '<scripts>'` |
| documentation only, by lane 6's `rr/docs_no_rows.py` | none. Note: "documentation checks only" | |
| end-to-end browser specs and helpers (the signer's own pattern, below), notes under `e2e/`, `.claude/`, lock and manifest files, `bench/`, `tests/embed/`, `MCP-chrome-testing/` | none. NAMED in a note: "nothing on the train runs these" | |
| any other file under `e2e/` | none. Named separately: "under e2e/ but not a browser spec or helper: the signer has no rule for it" | |
| anything else | none. Note: "files this step has no row for: ..." | |

The rules behind the rows:

- **Flutter.** Never the whole suite; the mode is `file` or `analyze`, never `full`. A changed test file is passed by
  its path under `frontend/`; a file under `frontend/integration_test/` is a Flutter test like any other, NOT
  end-to-end (lane 6). For a changed `lib` file the folder that mirrors ITS folder is added, one level: when that
  folder holds tests only directly in it, the folder is passed (as lane 6 passed `test/core/i18n`); when it also has
  sub-folders with tests, only the tests directly in it are passed and a note says the sub-folders are left out. A
  mirror folder that does not exist at the commit adds nothing, and a note says so. A file directly under
  `frontend/lib` adds no folder (its mirror is the whole suite). When the commit's file tree cannot be read, no mirror
  folder is planned and a note names it. A file that sits inside a folder already in the list is not named twice. An
  analyze row is planned only when a file under `frontend/lib` changed. Every Flutter launcher line has the form
  `( H=<commit>; TP=<tag>; echo "<tag> <mode> :: $(res "$(...)")" ) &`, with H INSIDE the parentheses (lane 6).
- **Lock files.** The `Cargo.lock` of a Rust workspace other than the backend's own gets the row `glk<PR>`, through
  lane 6's row command with no database. For each such workspace:
  `cargo deny --manifest-path ../<folder>/Cargo.toml check advisories`. That is the product's own
  `.github/workflows/security.yml` (read at revision-c63d88732, lines 305 to 358): it finds EVERY folder that holds a
  `Cargo.lock` (not under `target/` or `node_modules/`) and runs `cargo deny --manifest-path "$MANIFEST" check
  advisories` for it (for `backend` itself `check advisories licenses bans`). It is also what lane 6's hand row for
  change-revision-1f93d2b34 ran on 9 Dec (its launch record `rr/launch/yk16108g-revision-d6f5ba9cc-q.json`), from the repo root; a step of lane
  6's row command runs from `backend/`, hence `../`. For each workspace that does not ship, also
  `cargo metadata --locked --format-version 1 --manifest-path ../<folder>/Cargo.toml > /dev/null && echo LOCKED-OK`,
  lane 6's recorded command for the resolver check. Lane 6's answers of 9 Dec, NOT verified here: [private quotation omitted] for
  these; that `tools/sampleci-ctl` and `tools/sampleci-console` are the tools that ship; and that for those two it also runs a
  build, `clippy --all-targets` and the tests by hand: no exact command is on record, so NOTHING is planned for that
  part, and a note says so. The backend's own `backend/Cargo.lock` is not in this row (the workflow's form for it is
  the whole backend's licence and bans check): it stays "files this step has no row for".
- **Rust.** A changed test program runs alone:
  `../scripts/test-lane.sh cargo test --locked -p <crate> [--features ...] --no-fail-fast --test <name> -- --test-threads=1`,
  with `../scripts/test-lane.sh` in front of every `cargo test`. Up to six changed programs in a crate get one step
  each; above six, ONE step for that crate with `--no-fail-fast` and every `--test <name>` (lane 6). Then one clippy
  step (`--all-targets -- -D warnings`) and one fmt step (`cargo fmt --check ... && echo FMT-OK`) over all changed
  crates together. NEVER a crate-wide `--tests`, `--lib` or a workspace-wide test: change-revision-647281ffe grew to 393 GB that way. A
  crate's folder name is its package name (checked for all 75 crates on 9 Dec). A file under `tests/<folder>/` is a
  helper, not a test program: no step, a note.
- **Feature lists.** The planner holds no table of features. The reads layer takes each changed crate's list from the
  product's own `scripts/check-tests-lane.sh --print-features <crate>`, WHOLE (lane 6: test-harness included; a hand
  list would leave tests behind a feature silently not run). It does so read-only: the script comes from the BASE
  commit (code already on the target branch; a guest's own copy of the script is never run on this box), each crate's
  `Cargo.toml` from the change's commit, both by `git show` into a throwaway folder that is removed again; that path
  of the script calls no cargo. The lists are kept in `--cache` for a commit. An empty list is default features and
  needs no note. A list that could not be read means no `--features` word and a note saying so.
- **Step labels.** A Rust test step is labelled `T:a-<crate>.<program>`, and a crate's one step `T:a-<crate>-tests`:
  UNIQUE FOR EACH TEST, because lane 9's signer keeps only the NEWEST result for a label, and a later green under the
  same label would hide an earlier red. No derived label begins `sampleci-inference` or `sync-mo` or ends `+self-test`
  (names the signer has rules of their own for); one that would is changed so that it cannot. The planner invents NO
  label for the two kinds the signer credits by exact label: a gate row's labels are written by lane 6's gate command
  as `T:<the script's base name, .sh removed, .py kept>`, and a gated row's by lane 6's gated command as
  `T:<crate>[<features>]`. Two scripts with the same base name would get the same gate label, so the second goes to
  another row and a note says so.
- **The scoped tests-lane row.** Planned when a file of a backend crate changed. Its step text is lane 6's, published
  as `rr/nltl-step.txt`: one line, the base written once as `@B@`. The reads layer reads it (at most 8 KB) and the row's
  last argument is that text with the base commit put in. The planner keeps NO copy. When the file is not there, or is
  not one line with exactly one `@B@`, the row is planned WITHOUT a step and marked "cannot be launched yet: lane 6's
  step file rr/nltl-step.txt is not published". `nltl` decides the pick hint itself at launch, from the product
  script's own plan output (`tlscope=none` when it says "crates=none" or "crates=0", else the capped hint); the planner
  only says which it expects. A green gate row of `scripts/check-tests-lane.sh` at the commit does NOT stand in for
  this row (lane 6, 9 Dec: it cannot confirm it; the gate form runs a wider scope): the planner does not skip on it
  and says so. The row is LEFT OUT, with a note, when `backend/Cargo.toml` or `backend/Cargo.lock`
  changed: the tests-lane script would then run the whole backend. The base is the merge base of the commit and its
  target branch (lane 6: right for this row and for the gated row).
- **The gated row.** The dry run asks lane 6's own calculator which gated rows the change needs. One or more: one gated
  row limited to exactly those labels with `L6_GATED_ONLY`, always under the name `gated<PR>` (lane 6's hand name
  `gatedef` holds no change number, so the guest verdict writer would never find the row). None: no row, and a note. When the read cannot be done (a commit is not in the clone, the calculator is
  not there), the planner says "gated rows: not known without the gated read; lane 6's command computes them at
  launch" and plans a gated row with no filter, so `queue-X-gated.sh` decides (it prints GATED-NONE when none
  applies). It is left out, with a note, when `backend/Cargo.toml` changed: every gated row would run. The pattern
  for two labels is `^T:(a\[x\]|b\[y\])$`; it NEVER holds an empty alternative such as `(a|)` (the box's grep fails on it).
- **The cargo-blocked gate row.** Some standard checks cannot run where the arm runs, because cargo is blocked there on
  purpose. In the arm's result such an item has a result code that is not 0 together with a `cargo_blocked` count of 1
  or more, or the marker `L6-CARGO-BLOCKED` in its tail. They are "not run: needs a build host", not failed. One gate
  row runs exactly those scripts WHOLE on a build host; past nine scripts it is split (`gcb<PR>`, `gcb<PR>b`, ...).
  A row that holds a script which runs cargo tests against PostgreSQL (governance-safety-battery.sh,
  check-vector-security-suites.sh, check-bin-target-tests.sh: lane 6's list, one constant) is picked with a database
  (`pick <tag> <PR> 1`, `SLOTPICK_DB=1`); any other gate row without. An item
  the arm marked `NOT-RUN` is not planned by this rule and is listed in a note. A real failure (not 0, cargo not
  blocked) is not run again: "failed in the standard checks; for its author"; one that is on the hand-kept list of
  checks that fail on main too (`~/train-v3/ARM-RED-ON-MAIN.tsv`) is said so and not charged to the change. What became
  of each check is decided in ONE place, `classify()` in `train/lib/guests.py`, which the status page uses too; the
  planner holds no classifier and no reader of the arm's files of its own. The tail is read for the marker only; no
  tail text is copied anywhere.
- **Documentation.** The program holds no definition of a documentation file. It loads lane 6's script and asks its
  function about each path. For a change that is documentation by every file, the verdict (with lane 6's link checks)
  is the script's own, asked with `--ask-docs`; lane 6's commands ask it again at every launch anyway.
- **End-to-end.** The pattern is the signer's own: `^e2e/(?:standalone|tests|tests-remote)/[^/]+\.spec\.ts$` and
  `^e2e/helpers/[^/]+\.ts$` are browser specs and helpers, which get no build-host row by ruling. A note under `e2e/`
  (`e2e/**.md`) is named with them, as the signer's own list has it. Any other file under `e2e/` is named separately:
  "under e2e/ but not a browser spec or helper: the signer has no rule for it".
- **Rows already green at the commit.** A planned row, step, test path or script that a GREEN row at the same commit
  already covers is not planned again ("or it pays twice", lane 6), and a note names the row that covers it. A row
  counts only when it ended with result 0 and every step 0, and a later red run of the same thing takes the green
  away. Only exact proof skips anything: a gate script by a row of the gate command whose launch record names it; a
  gated build by a row of the gated command with its exact label; Flutter files by a Flutter file row's `L6_FETEST`
  or a recorded plain `flutter test <paths>`; analyze likewise; a test program by its recorded
  `cargo test -p <crate> --features <the same list> --test <program>`; clippy, fmt and the tests-lane step by their
  recorded command, word for word. A label alone never proves a Flutter row or a test program. Where the match is not
  certain nothing is skipped, and a note says what could not be matched.
- **Caps.** At most 6 rows for one change, 40 entries in one Flutter row and its joined list under 8,000 characters (it
  travels in the remote command line), 40 test programs in one Rust row, 9 scripts in one gate row. Whatever is left
  out is named in a note. Nothing is dropped unseen.
- **The guest cap is another limit, and it is global.** `rr/GUEST-CAPS` (9 Dec: `inflight 8`, `rows 12`) limits the
  guest rows RUNNING at once across ALL guests and the guest changes in flight. Lane 6's gate refuses a launch over it
  with `DETACHED-LAUNCH rc=3 guest-cap`, and nothing of lane 6's retries it. The dry output says, for each change,
  "the guest cap allows N rows running at once across all guests and M changes in flight; this plan has K rows: they
  would be launched a few at a time, and a refusal for the cap is 'not yet', to be tried again".
- **Names from a change are other people's text.** Lane 6's commands put test paths, crate names and script names into
  a shell line on the build host. So a name goes into a row only when it matches a strict pattern (letters, digits,
  `_ . / -`, no `..`, no leading dash). A name that does not is LEFT OUT and named in a note; it is never passed and
  never "fixed". Commands are kept as a list of words and a map of environment words, never as a shell string.
- **At the release cut, not per change (the Captain's orders of 12 Dec 2026; the same rules as the fleet's signer).**
  The planner no longer plans these per change: clippy while `rr/CLIPPY-AT-CUT` exists (delete the flag and the clippy
  step comes back); the gates `check-vector-security-suites`, `check-bin-target-tests`, `governance-safety-battery`,
  `check-api-only-build`, `check-share-cap-guard`, `check-sampleci-package-manifest`, `check-retrieval-eval`,
  `check-full-surface-classification`, `check-vector-wire-conformance`, `milvus-pymilvus-e2e`, `test-sampleci-memory-dropin`
  (`AT_CUT_GATES`); and the feature variants (`crate[feature]` gated rows) unless the change touches feature-gated code
  (`fgate_touch`, the signer's rules: a `cfg(feature)` in a changed file, a module declared under one, a test with
  `required-features`, the crate's `Cargo.toml` or `build.rs`). A change that edits a gate's own files keeps that gate
  per change (the signer's own-file patterns for its five CUT3 gates; the script and its test for the rest), and so does
  a change listed in `rr/CUT3-KEEP.txt` (the five) or one that edits a test program the vector manifest runs. Anything
  not read (the clone, the manifest, a Cargo.toml) keeps the check per change. rustfmt, the changed test programs, the
  lock checks and the Flutter rows are unchanged. The plan's notes say "lint and the moved checks run at the release cut
  (Captain 12 Dec)" (kind `at-cut`) and why a moved check stayed (kind `per-pr`).

## What a planned row holds

`name`, `kind` (`fe-file`, `fe-analyze`, `l1-rows`, `gated`, `scoped-tl`, `gate-cargo-blocked`, `lock-deny`), `cannot_launch` (only on
a row that cannot be launched yet: why), `pick` (the launcher's
slot pick that comes first, or none when the command picks its own slot), `env` (lane 6's environment words in its
order; `L6_SLOT` is empty until a slot is picked), `argv` (the command as a list), `cwd`, `needs_db`, `timeout` (the
`timeout N` in front of the launch command, in seconds), `reason` (one line naming the files) and `files`.

## What it never does

- The planner (`guest_rows.py`) never launches: its `--launch` prints "launching is not enabled in this build; the
  observer says when" and ends 3. Launching is `guest_launch.py`, dry unless its switch says on (below).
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
line. Where the plan differs on purpose (the answers of lanes 6 and 9 of that day: H inside a Flutter line, the
product's own feature list, a label for each test), the name of the test says why and the test allows that
difference and no other. The side-by-side file for 9 Dec is `/var/tmp/train-v3-guest-rows-dry-20261209.md` (its
first form, before the answers, is kept beside it as `...-dry-20261209-v1.md`).

```
python3 train/tests/test_guest_rows.py        # the planner's cases: no network, no live store, no live folder
python3 train/tests/test_guests.py            # train/lib/guests.py: who is a guest, the arm's standard checks
python3 train/tests/guest-rows-mutants.py     # plants one fault at a time in the planner; the tests must go red for each
python3 train/tests/guests-mutants.py         # the same for the library and the watchdog's guest rules
python3 train/tests/test_guest_launch.py      # the launch path, against a made-up launcher in a temp folder
python3 train/tests/guest-launch-mutants.py   # planted faults in the launch path and the switch tool
```

## The launch path (`train/bin/guest_launch.py`): built, dry by default

One round, for each eligible guest change (the planner's `eligible()`, unchanged): plan again just before acting, then
for each planned row that is not already launched for that change AND commit, not marked `cannot_launch`, and whose
every word passes its pattern: build ONE call of lane 6's own command and hand it to the launcher.

```
python3 train/bin/guest_launch.py --dry --cache DIR [--dry-log FILE]      # the default: print what it would launch
python3 train/bin/guest_launch.py --launch --cache DIR --dry-log FILE     # launch ONLY while the switch says "mode on"
bash train/bin/guest-rows.sh status | on '<who gave the word>' | dry '<why>'
```

### The conditions for a launch

1. `--launch` was given AND the switch file `<state>/GUEST-ROWS-MODE` reads `mode on` on its first line that is not a
   comment. Absent, unreadable or anything else is dry. The switch is read at the start of each round and again
   IMMEDIATELY before each launch: turned off in the middle of a round, it stops the round.
2. `guest-rows.sh on` writes the switch, and REFUSES unless the last 30 minutes of the step's log hold one full DRY
   round with no error (`ROUND-START ... mode=dry` and its `ROUND-END ... errors=0`), and unless the sha256 of lane
   6's tests-lane step is pinned (5 below). `guest-rows.sh dry` turns it off.
3. The change is eligible, and the row is in the plan made in this round (so a row that went green meanwhile is not
   started).
4. The ledger does not hold the row as launched, unknown, skipped for good, or failed three times, for this change
   and commit.
5. A row that needs lane 6's tests-lane step: `rr/nltl-step.txt` is read NOW, and its sha256 must equal the value a
   person put in `<state>/GUEST-ROWS-NLTL-SHA` after reading the file. No pin, a missing file or another sha256: the
   row is "skipped: step text changed" (or [private quotation omitted]), and the other rows go on. The text is never kept here.
6. The pace: at most 2 launches a round (`--max-per-round`). The cap: never more guest rows in flight than
   `rr/GUEST-CAPS` allows (`rows`), nor more guest changes in flight (`inflight`); "in flight" is counted from the
   store, read-only: rows queued or running that belong to an open guest change or sit at its commit. A cap file that
   cannot be read is taken as 0, as lane 6's gate reads it.
7. Two rounds never launch side by side (a lock file, `<state>/guest-rows.lock`).

A dry round writes nothing but its log (`--dry-log`) and the planner's cache of file lists (`--cache`). The step
writes nothing to the store and nothing to GitHub in either mode.

### The call

`build_call()` gives a list of words and a map of environment words: `timeout 300 bash <lane 6's command> <words>`.
It is never joined into a string for a shell. It inherits a short fixed list of the program's own environment (HOME,
PATH, USER, LOGNAME, LANG, SSH_AUTH_SOCK, XDG_RUNTIME_DIR) and nothing else. The words are those the planner's
`launcher_line()` prints for a person, with three differences, because this is a program on a two-minute timer and not
a launcher that waits:

- no slot is picked first: `L6_SLOT` is left unset, so lane 6's command picks the slot itself (its `slotdefault.sh`),
  with the hint its launchers give the picker (`SLOTPICK_TAGHINT='<row> #<change>'`; for the tests-lane row the capped
  hint, which also names `check-tests-lane`) and the same `SLOTPICK_DB`;
- it does not wait for a slot inside the call (`SLOTPICK_HOLD_WAIT_S=0`): no slot now is "not yet";
- the commit is checked again at the slot (`L6_HEADCHECK='<change> <commit>'`), and lane 6's launch record gets the
  change and the commit (`L6_PLACE_PR`, `L6_PLACE_HEAD`).

The scoped tests-lane row goes to `/tmp/lane_six/queue-X-l1-rows-run.sh <name> <commit> <step>` directly (what lane 6's
`nltl` runs after its pick); `nltl` itself is a shell function and is not called. So the hint is always the capped
one: the `tlscope=none` form, which `nltl` chooses from the product script's plan, is not used.

### Once only, and the ledger

`<state>/guest-rows-ledger.jsonl`, append-only, one JSON line for each row and outcome; each line is written and
synced before anything else happens, and its time is read from the clock at the write:

```
{"t": "2026-12-09T06:10:52Z", "pr": 16108, "head": "<40 hex>", "row": "glk16108", "kind": "lock-deny",
 "labels": ["l-deny-backend-fuzz", ...], "id": "glk16108-revision-d6f5ba9cc-1", "outcome": "launched",
 "tag": "glk16108-revision-d6f5ba9cc-q", "why": "...", "rc": 0}
```

| Outcome | When | Next round |
|---|---|---|
| `intent` | written BEFORE the launcher is called | |
| `launched` | lane 6's own success line was seen (`<tag> DETACHED-LAUNCH rc=0 ...`), or its launch record `rr/launch/<tag>.json` was written since the call | never launched again for this change and commit |
| `not-yet` | the guest gate refused it for now (`DETACHED-LAUNCH rc=3 tag=<tag> guest-cap` or `guest-unknown`, read from lane 6's `rr/<tag>.launch.out`), or the picker gave no slot (`HELD-NOT-LAUNCHED`, `slotpick gave no slot`) | tried again, with no limit; never counted as launched and never as a result |
| `failed` | proof that nothing was launched, for any other reason (`DETACHED-LAUNCH rc=N` with N not 0, a refusal of lane 6's command); the text is made safe | tried at most 3 times for a row and commit, then left, with a warning every round |
| `skipped` | with the reason; `"final": true` when the reason cannot change for this commit (lane 6's command says documentation only, the commit moved, no gated row, a word failed its pattern) | final: never again; not final (the step text): looked at again |
| `unknown` | the call ran out of time, or its answer is none of the known ones | NOT launched again; warned every round |
| `settled` | a line a PERSON adds, with the `id` of the unknown call, after looking for the row on the train | the row may be tried again |

A row is launched at most ONCE for a change and commit. The proof under a crash: an `intent` with no outcome (the
machine went down between the launcher's success and the ledger write, or between the intent and the call: the two
cannot be told apart) is "unknown": the row is NOT launched again, and every round warns. When the store shows a row
of that name at the commit, the unknown is settled as launched without a call. Only PROOF that nothing was launched
(`not-yet`, `failed`) allows another try. Neither lane 9's signer nor its guest verdict writer opens the ledger (lane
9, 9 Dec): it carries no field for them.

### Names and labels: lane 9's conditions (9 Dec 2026), each a hard check before a launch

- **The row's name.** The guest verdict writer finds a guest's runs ONLY by the name of their job log on the hosts:
  `^[a-z]+<PR>([a-z][a-z0-9]*)?-<sha8>-[a-z0-9]+\.log$`. The pattern has ONE copy, `row_stem_ok()` / `row_seen()` in
  `train/lib/guests.py`, used by the launch path and by the watchdog rule GUEST-ROW-UNSEEN. Every name the planner
  makes passes it (`gfe<PR>`, `gfa<PR>`, `a<PR>r`, `gated<PR>`, `a<PR>tls`, `gcb<PR>`, `glk<PR>`); lane 6's hand name
  `gatedef` does not, so the gated row is always `gated<PR>`.
- **A known gap:** lane 6's Flutter command names its row `<name>-file-<sha8>-<slot>` (or `-analyze-`): the mode
  stands before the commit, so a Flutter row is NOT found by the writer whatever name it is given. The launch path
  launches it and warns in its log; lane 6 or lane 9 must close this (open point).
- **A step label** holds no space and at most 120 characters, is unique in its row, and no two words of one launch
  begin with the same `T:<label>|` (the signer finds a step's command by its one launch argument).
  `T:a-<crate>.<program>` and `T:a-<crate>-tests` are accepted by the signer as they are (lane 9). Its red exception
  for the prefix `T:sampleci-inference` does not apply to a label `T:a-sampleci-inference...`: stricter, not looser.
- **A step's text** holds no single quote (lane 6's launchers wrap a step in single quotes) and, when this program
  builds it, no double quote (the signer reads a step's command up to the first double quote); it is at most 4,000
  bytes (lane 6 knows of no limit; its longest steps are about 1.5 KB). Lane 6's own published tests-lane step holds
  double quotes; it is the pinned text, and it is the one step of its launch.

### Injection: every string that comes from the change

A guest controls file paths, crate names, test-program names, script keys in the arm's result, and its branch name.
The planner leaves out a name that fails its pattern; the launch path checks every word again by itself
(`check_row()`), rejects the row and never repairs or escapes.

| String from the change | Pattern it must match, whole | Where it is used |
|---|---|---|
| the change number | a whole number from the store, 1 to 9,999,999 | the row's name, `SLOTPICK_TAGHINT`, `L6_HEADCHECK`, `L6_PLACE_PR`, `L6_TAGSFX` |
| the commit; the base commit | `[0-9a-f]{40}` | words of the call, `L6_HEADCHECK`, `L6_PLACE_HEAD`; the base also inside lane 6's tests-lane step, at `@B@` |
| a Flutter test path or folder | `(test|integration_test)(/[A-Za-z0-9_][A-Za-z0-9_.-]*)+`, no `..`, at most 300 characters; at most 40 of them, under 8,000 characters joined | `L6_FETEST` (lane 6's command puts it into a host shell line) |
| a crate folder name | `[a-z0-9][a-z0-9_-]{0,63}` | `-p <crate>` and the label of a step |
| a test-program name | `[A-Za-z0-9_][A-Za-z0-9_-]{0,127}` | `--test <name>` and the label of a step |
| a workspace folder (of a changed Cargo.lock) | `[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}` up to six deep, no `..`, not `target` or `node_modules` | `--manifest-path ../<folder>/Cargo.toml` and the label of a lock step |
| a standard check's key from the arm's result | `(scripts|Documentation|deploy|docs|.claude|keyservice)/[A-Za-z0-9._/-]+.(sh|py)` with `+args` of `[A-Za-z0-9._=:,/-]`, no `..`, at most 300 characters, at most 9 a row | the one word of the gate list (lane 6's gate command checks the same allow-list itself) |
| a gated label (from lane 6's own gated read) | `crate[features]`, plain | `L6_GATED_ONLY`, as `^T:label$` or `^T:(a|b)$`, never an empty alternative |
| a feature list (from the product's own script at the base commit) | `[A-Za-z0-9_][A-Za-z0-9_,/-]{0,400}` | `--features <list>` in a step |
| the branch name, the title, the author's login, the labels | NOT USED in any command, file name or ledger key | only printed, through `safe_line` |
| lane 6's and the arm's output | never a command; at most 300 characters kept, through `safe_line` | the `why` of a ledger line, the log |

A step handed to lane 6's row command is `T:label|command`, and a shell on the build host runs the command. So a
step is accepted only when it is, WHOLE, one of the fixed forms (`STEP_FORMS`, `LOCK_FORMS` in `guest_launch.py`): a
fixed template in which each value above stands, having passed its own pattern. A fixed form with one more word is
rejected. File names this program writes (the ledger, the log, the lock, the switch) hold nothing from a change; the
one file it opens by a name from outside is lane 6's `rr/<tag>.launch.out`, and only for a tag of `[A-Za-z0-9_.-]`
that lane 6's command printed.

### The unit files and the switch tool

`train/systemd/train-guest-rows.service` and `.timer` (every two minutes) run
`guest_launch.py --launch --dry-log ~/train-v3/guest-rows.log --cache ~/train-v3/guest-rows-cache`, which is dry until
the switch says on. They are in the repo only: `train/bin/install-v3.sh` copies from `train/units` and does not know
them. `train/bin/guest-rows.sh on | dry | status` is the switch.

### What lane 6's commands answer, as read on 9 Dec 2026 (none of it tried: nothing was launched)

| Answer | Where it is printed | What this step makes of it |
|---|---|---|
| `<tag> DETACHED-LAUNCH rc=0 tag=<tag> log=...`, cut at 40 characters after the tag | lane 6's `q()` in `rr/slot<slot>-q.sh` (line 5 of `slotj-q.sh`): `echo "$tag $(tail -n 1 $tag.launch.out | cut -c1-40)"`; the queue-X command lets it through its `grep -E 'DETACHED-LAUNCH|ERROR|Error'` | launched |
| `DETACHED-LAUNCH rc={returncode} tag={tag} log=~/review_lane/detached/{tag}.log` | `rr/detached-rr.py` line 157, to its error output, which `q()` sends to `rr/<tag>.launch.out` | the source of the line above |
| `GUEST-CAP tag={tag} (...): not launched` then `DETACHED-LAUNCH rc=3 tag={tag} guest-cap`, exit 3 | `rr/slot_tier.py` line 93, then `raise SystemExit(3)` (the gate's answer comes from `rr/guest_gate.py` `row_gate`, line 347: [private quotation omitted]) | not-yet. The line `q()` prints is cut at 40 characters, BEFORE the word `guest-cap`, so the word is read from `rr/<tag>.launch.out` |
| `... guest-unknown` (the gate could not decide) | the same lines | not-yet |
| `... guest-deny` | the same lines | failed |
| `DETACHED-LAUNCH rc=3 tag={tag} slot-tier-load-fail` | `rr/detached-rr.py` line 196 | failed |
| `HELD-NOT-LAUNCHED <script> <args> : every host stayed over rr/LOAD-HOLD ...`, exit 4 | `rr/slotdefault.sh` line 40, to its error output | not-yet |
| `ERROR: slotpick gave no slot (...); not launching`, exit 3 | `rr/slotdefault.sh` line 41, to its error output | not-yet |
| `HEAD-MOVED-NOT-LAUNCHED #<PR> <sha8> -> ...`, exit 6 | `rr/slotdefault.sh` lines 56-57 | skipped, final |
| `DOCS-ONLY-NO-ROW <sha8> <script>: ...; nothing launched`, exit 0 | `rr/slotdefault.sh` line 12 | skipped, final |
| `GATED-NONE <sha8>`, exit 0 | `rr/queue-X-gated-nx.sh` line 18 | skipped, final |
| `ERROR gate key refused: ...`, exit 2 | `rr/queue-X-gaterow.sh` lines 5-8 | failed |

### Things not verified without the real launcher

Nothing here was ever run against lane 6's commands. The table above is from reading its scripts. Not verified:

- that the success line reaches this program as `<tag> DETACHED-LAUNCH rc=0 ...` (it passes two filters on its way);
- that a guest-cap refusal leaves `DETACHED-LAUNCH rc=3 tag=<tag> guest-cap` as a line of `rr/<tag>.launch.out`, and
  that the file is there when the command returns;
- the exit code of each queue-X command in each case (each ends in a pipe into `grep`, so its code is grep's);
- that leaving `L6_SLOT` unset makes each of the five commands pick its own slot with the hint given, and that
  `SLOTPICK_HOLD_WAIT_S=0` makes `slotdefault.sh` give up at once (read: its loop tests the wait before it sleeps);
- that `L6_HEADCHECK`, `L6_PLACE_PR` and `L6_PLACE_HEAD` are taken as read;
- that `/tmp/lane_six/queue-X-l1-rows-run.sh`, called directly, launches the tests-lane row as lane 6's `nltl` does;
- that 300 seconds is enough for one call, and what a call killed at that limit leaves behind;
- that the build hosts have `cargo-deny` and can reach the advisory database for the lock row (lane 6's hand row of
  9 Dec ran both commands green there);
- the step text of the lock row as a host shell runs it (`> /dev/null && echo LOCKED-OK`).

## Not built yet

1. A first round against lane 6's real commands, watched by lane 6, with `--max-per-round 1`.
2. The `tlscope=none` pick hint for a tests-lane row whose plan names no crate (`nltl` decides it from the product
   script's plan; this step always uses the capped hint).
3. Skipping a guest commit whose TREE is already under test or green under another commit (open point below).
4. A build, clippy and the tests for the shipping tools on a lock-file change (lane 6 runs them by hand; no exact
   command is on record).

## The watchdog rules GUEST-WAITING, GUEST-NOTHING-RUNNABLE and GUEST-ROW-UNSEEN (built)

`train/bin/watchdog.py`. They look at every OPEN change of a guest author with a train label, not a draft, with no hold
label and no line in `rr/hold-int.txt`.

**GUEST-WAITING** (a warning, one for all the changes it names), when either

1. the change has been at its present commit for over two hours and the guest arm has no standard-check result for
   that commit ("armed, no standard checks"; the last line of the arm's own log `run-<PR>-par.log` is shown, at most 160
   characters, made safe to print); or
2. its standard checks have a result for that commit and, for over two hours since that result, the store holds no row
   at that commit ("standard checks done, own tests not started"). A row counts in any state, by the commit's first 8
   hex in its name; a launch still waiting at the picker counts only once the store holds its row.

**Is anything of it runnable?** A change with nothing the train can run (browser specs, instruction files,
documentation) would be named by case 2 all day, and a warning that names the same change all day is read once and
ignored. So for case 2 the watchdog works out "runnable", with no GitHub call:

- it READS the status page's cache `~/train-v3/pr-changes.json` (the page writes each open change's file list there
  every ten minutes; at most 4 MB is read, and it is parsed again only when the file changes);
- the file list is KNOWN only when it is whole (GitHub lists at most 100 paths: the list must be as long as the count
  beside it) and was read after the change's present commit appeared;
- it asks this planner's pure `plan()` with what it has: the files, the number, the commit, a placeholder base of 40
  zeros (so the rows that need a base still count as rows), no arm result, no gated read, no file tree, and lane 6's
  documentation rule when it can be loaded.

| Answer | What is said |
|---|---|
| runnable: the plan has at least one row | GUEST-WAITING case 2, as above. When some of its files have no row all the same, the text adds "; K of its files have no row" |
| nothing to run: the plan has no row and EVERY file is in a class the planner names as not run on the train (documentation by lane 6's rule, end-to-end, instruction files, lock and manifest files outside the build trees, bench, tests/embed, MCP-chrome-testing) | NO warning. The change is counted in one info line, **GUEST-NOTHING-RUNNABLE**: [private quotation omitted] The reason is `why_nothing()` of the plan's own notes |
| no row: the plan has no row and at least one file is in NO such class | GUEST-WAITING case 2, worded "#N (standard checks done; the train has no row for K of its files, for example <up to three paths>: someone must say what tests them)". "The planner has no row for them" is not "nothing to run": it is "nobody has said what tests these", the hand-holding this rule exists to show. The paths are made safe to print and cut at 80 characters. The files are `no_row_files()` of the plan |
| not known: no cache, a list cut short or older than the commit, the planner failed | GUEST-WAITING case 2, and its text for that change ends "(what it touches is not known here, so it may have nothing runnable)" |

Case 1 is not touched by this: a change with no standard checks is owed them whatever it touches. Each line names at
most six changes ("and N more"; the evidence keeps them all). The page's cache holds paths and no word on whether a
file was added or deleted, so a deleted test file counts as a changed one here.

**GUEST-ROW-UNSEEN** (a warning): an OPEN guest change has a row at its PRESENT commit (a row the store gives to that
change, or to no change) whose name does not begin `<letters><PR><optional letter-led suffix>-<sha8>-`. Lane 9's guest
verdict writer finds a guest's runs only by that name, so such a run is never shown to the guest. 9 Dec 2026: lane 6
placed change-revision-1f93d2b34's rows by hand as `l5yk16108r/g/c`; the controller caught it by eye. One alert, naming each change and up
to six such rows. Rows at other commits are not counted.

The threshold is `TRAIN_WD_GUEST_WAITING_S` (default 7200). The rule reads the store twice and each guest change's small
arm file; the cache and the planner are used only when some change has had its checks and has no row. Both lines are
skipped, and held, while the recorder is not writing.

## Open points

- CLOSED (lane 9, 9 Dec): the signer accepts the labels `T:a-<crate>.<program>` and `T:a-<crate>-tests` as they are,
  under the conditions in "Names and labels" above. CLOSED (lane 9, 9 Dec): the ledger needs no field for lane 9.
- Lane 6 or lane 9: a Flutter row's name on the train is `<name>-file-<sha8>-<slot>`, which the guest verdict writer
  does not find. Either lane 6's Flutter command names it `<name>-<sha8>-<slot>`, or the writer's pattern allows the
  mode. Until then a guest's Flutter results do not show in its verdict (three such rows in the store on 9 Dec:
  gfe16075, gfe16078, gfe16105).
- Lane 9: does a green gate row of `scripts/check-tests-lane.sh` at the commit earn the credit the scoped tests-lane
  row would? Lane 6 cannot confirm that it stands in; the planner does not skip on it.
- The XO and lane 9: a guest commit whose TREE is identical to a commit already under test or green (9 Dec: change-revision-1f93d2b34
  `revision-d6f5ba9cc` and lane 5's `revision-1b09329a9` have the same tree, and rows `l5ykc-revision-1b09329a9` and `l5ykg-revision-1b09329a9` ended green)
  should not be launched a second time; whether rows credit by tree is theirs to rule. The store records no tree id
  for a row or a change (only the `unions` table has a `tree` column), so this step cannot know it from the store;
  nothing is built for it.
- The lock row runs each workspace's check as its own step, and lane 6's hand row ran them as one loop in one step.
  The planner matches a green step word for word, so after lane 6's hand row it would run the same checks again
  ("pays twice"). Lane 6: is the planner's step form the one you want recorded?
- Which unit starts the standard checks the arm marked NOT-RUN for a guest. On 9 Dec the cover loop was seen starting
  them (`cover<PR>g...` rows); this step lists them and plans none. The three that run only on the merged result
  (check-consumer-workspaces-compile, -test, check-integration-targets-compile) are NOT-RUN in the arm as expected, by
  the observer's ruling, and the planner says so.
- A check that PASSED in the arm although cargo was blocked there (check-gate-nonvacuity-floors, in every guest
  result of 9 Dec). This step names it and does not run it again.
- A file outside `backend/` that a backend test reads (the product's `scripts/check-tests-lane-readers.tsv`). The
  tests-lane script knows these; a file list alone does not show them, so a change that touches only such a file
  gets no scoped tests-lane row here.
- A build, clippy and the tests for the shipping tools on a lock-file change: lane 6's exact commands.

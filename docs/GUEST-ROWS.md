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
| The watchdog rules GUEST-WAITING (a guest change two hours with nothing started) and GUEST-NOTHING-RUNNABLE (one that has nothing the train can run: an info line) | built and tested in `train/bin/watchdog.py`; live when the watchdog is next installed and restarted, which is not this change's to do |
| The watchdog saying "the train has no row for K of its files" | built, as part of GUEST-WAITING (two hours after the standard checks, when no row has started) |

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
| a crate that a feature-gated row covers | `gatedef` (or `gated<PR>`): that gated row only | `queue-X-gated.sh <commit> <base>`, `L6_GATED_ONLY` |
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
  only says which it expects. The row is LEFT OUT, with a note, when `backend/Cargo.toml` or `backend/Cargo.lock`
  changed: the tests-lane script would then run the whole backend. The base is the merge base of the commit and its
  target branch (lane 6: right for this row and for the gated row).
- **The gated row.** The dry run asks lane 6's own calculator which gated rows the change needs. One or more: one gated
  row limited to exactly those labels with `L6_GATED_ONLY` (for the embedded front-end alone the tag is lane 6's
  `gatedef`). None: no row, and a note. When the read cannot be done (a commit is not in the clone, the calculator is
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

## What a planned row holds

`name`, `kind` (`fe-file`, `fe-analyze`, `l1-rows`, `gated`, `scoped-tl`, `gate-cargo-blocked`), `cannot_launch` (only on
a row that cannot be launched yet: why), `pick` (the launcher's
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
line. Where the plan differs on purpose (the answers of lanes 6 and 9 of that day: H inside a Flutter line, the
product's own feature list, a label for each test), the name of the test says why and the test allows that
difference and no other. The side-by-side file for 9 Dec is `/var/tmp/train-v3-guest-rows-dry-20261209.md` (its
first form, before the answers, is kept beside it as `...-dry-20261209-v1.md`).

```
python3 train/tests/test_guest_rows.py        # the planner's cases: no network, no live store, no live folder
python3 train/tests/test_guests.py            # train/lib/guests.py: who is a guest, the arm's standard checks
python3 train/tests/guest-rows-mutants.py     # plants one fault at a time in the planner; the tests must go red for each
python3 train/tests/guests-mutants.py         # the same for the library and the watchdog's GUEST-WAITING rule
```

## Not built yet

1. **Launching.** One launcher for each change in lane 6's form (`/tmp/lane_six/postcut-rows-N.sh`, run by `systemd-run`),
   each row behind the slot picker as an ordinary row, lane 6's `res()` writing the line in `rr/placements.log`.
   REQUIREMENTS of the launch path: (a) a guest-cap refusal (`DETACHED-LAUNCH rc=3 guest-cap`) is "not yet": it is
   retried, never recorded as a result and never written to the ledger as launched; (b) rows go out a few at a time,
   under the cap; (c) a row marked `cannot_launch` is not launched; (d) the plan is made again just before launching,
   so a row that went green meanwhile is not started twice.
2. **The ledger.** One line for each change and commit launched: time, change, commit, the row names, the launcher
   number. It is what makes condition 8 above true, so a commit is launched once.
3. **The unit** `train-guest-rows`, every two minutes, dry until the observer says on.
4. **A warning from this unit itself**, at planning time, on a change whose notes hold [private quotation omitted]. (The watchdog already says it two hours after the standard checks when no row has started: below.)

## The watchdog rules GUEST-WAITING and GUEST-NOTHING-RUNNABLE (built)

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

The threshold is `TRAIN_WD_GUEST_WAITING_S` (default 7200). The rule reads the store twice and each guest change's small
arm file; the cache and the planner are used only when some change has had its checks and has no row. Both lines are
skipped, and held, while the recorder is not writing.

## Open points

- The field lane 9's verdict writer needs from this unit's ledger, if any.
- Lane 9: does the signer accept the derived step labels `T:a-<crate>.<program>` and `T:a-<crate>-tests`? Lane 6's
  readers do not parse the text after `T:`; lane 9 said own-test credit reads the step's RECORDED COMMAND, so the
  labels should be free, but it has not seen these exact forms.
- Lane 6: does a green gate row of `scripts/check-tests-lane.sh` at the commit (the cover loop runs one) stand for the
  scoped tests-lane row? The planner does not skip on it today and says so in a note.
- Which unit starts the standard checks the arm marked NOT-RUN for a guest. On 9 Dec the cover loop was seen starting
  them (`cover<PR>g...` rows); this step lists them and plans none.
- A check that PASSED in the arm although cargo was blocked there (check-gate-nonvacuity-floors, in every guest
  result of 9 Dec). This step names it and does not run it again.
- A file outside `backend/` that a backend test reads (the product's `scripts/check-tests-lane-readers.tsv`). The
  tests-lane script knows these; a file list alone does not show them, so a change that touches only such a file
  gets no scoped tests-lane row here.
- Lock files inside the build trees (`backend/fuzz`, `backend/vendor/*`, `tools/*`: change-revision-1f93d2b34 on 9 Dec) have no row in the
  table. The arm leaves the consumer-workspace checks as NOT-RUN and this step plans none of them; which unit covers
  those files is not settled.

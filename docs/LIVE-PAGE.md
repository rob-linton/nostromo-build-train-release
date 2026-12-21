# The build servers' live page

A page of both build hosts, the queue and the open changes, rewritten every five seconds. It is for a person to
read; nothing on the train reads it and it changes nothing on the train. The page the train's operators act on is
still `~/train-v3/STATUS.md` (the watchdog's).

**Where:** `https://service.invalid/reference` from the office network or the VPN (plain http, no login), or the file
`~/train-v3/live.html` on the fleet box. As text: `python3 train/bin/live.py --once`.

## What runs it

| Unit | Program | What it does |
|---|---|---|
| `train-live-page` | `train/bin/live.py --html ~/train-v3/live.html --every 5 --hours 24` | Rewrites the page every 5 s. Reads the store (`~/train-v3/state.db`, read-only), the picker's files in `rr/` (waiter list, decision log, `class-release.txt`, pacing files), the last 400 KB of the automatic launcher's log (`rr/autocover.log`), the guest arm's result files for the open guest changes (`arm_worker/l6-<change>-res-<host>-par.json`, read only) the shared documentation pattern (`rr/docs-at-once.ere`) and ONE batched GitHub listing of the open changes every ten minutes (`gh api graphql`, 40 changes a request, about 11 requests for 413 changes; cached in `~/train-v3/pr-changes.json`, about 1.1 MB). The listing takes most of a minute, so the running page makes it beside the page and is never kept waiting; if GitHub does not answer, the old cache is kept and it asks again in two minutes. The unit restarts it when its 24 hours end. |
| `train-live-serve` | `train/bin/live_serve.py --bind 192.0.2.169 --port 8480 --file ~/train-v3/live.html` | Serves that ONE file at `/` and `/live.html`, GET and HEAD only. Every other path is 404 and every other method 405: no folder listing, no other file of the state folder. It is bound to the fleet box's office-network address, not to every interface. |

Install and start, one at a time (`train/bin/install-v3.sh`):

```
bash train/bin/install-v3.sh --enable train-live-page
bash train/bin/install-v3.sh --enable train-live-serve
systemctl --user status train-live-page train-live-serve
curl -s -o /dev/null -w '%{http_code}\n' https://service.invalid/reference          # 200
curl -s -o /dev/null -w '%{http_code}\n' https://service.invalid/reference  # 404
```

On another box change the address and port in `train/units/train-live-serve.service` first. The page carries change
titles and descriptions and has no login: bind it only to an address that the people who may read it can reach.

## What is on it

1. **Changes** (top card). Merged and opened in the last hour and the last 24 hours; the average merged an hour over
   12 hours; an hour-by-hour strip of merged against opened for 12 hours (local time); how many changes are open and
   the difference from a day ago; the oldest open change that targets main and is not a draft. Then every open change
   counted ONCE by where it stands, and the same total split by kind and by target branch. Last line: **Documentation
   only: N open (M drafts)**.
2. **Guest changes** (directly under it). The changes written by outside authors: how many are open and from whom,
   what became of the others, the test runs the train gave them, and one row for each open one. See "Guest changes"
   below.
3. **How to read this page.** Folds away (click its title); the choice is kept in the browser.
4. **One card for each build host:** load now and over five minutes, cores in use, slots in use, what is holding the
   next start, and a tile for each slot with the change it is testing.
   The core count is the host's own (`os.cpu_count()` on rowscan's HOST line, kept by evlog in kv `host.cores.<host>`), read each round, so the card follows a resize with no code change (the Captain, 21 Dec 2026; it was a fixed 48). 48 is used only until a host has reported.
5. **Waiting for a slot,** by priority and wait. **Last hour.** **Open changes: what each group means.**

A change that touches documentation only carries a **docs only** chip wherever it is shown, and a whole-suite run's tile
shows the usual time of runs like it: see "What a change touches" below.

Pointing at a slot tile, a waiting change or a row of the guest table shows a note that stays until the pointer leaves,
and the page does not update underneath it ("updates paused while you read"). The note says: the change in plain
words; what it is for (the "In plain English" paragraph of its description when it has one, otherwise its first
sentences); the release it is aimed at; its kind; for a guest's change, its author; and the run on that slot.

## How a change's kind and release are worked out

From the change's TITLE and from the BRANCH ITS STACK ENDS ON (a change stacked on another change's branch is followed
down to the bottom). A wrongly titled change is wrongly coloured; the page's legend says so. The rule is one function,
`kind_of` in `train/bin/live.py`, in this order:

| Chip | Kind | When |
|---|---|---|
| tooling | Build train or test tooling | The title names it: `build-train`, `buildtrain`, `tests-lane`, `check-tests-lane`, `autocover` anywhere; `train`, `ci`, `gate`, `signer` in the prefix or scope; or the prefix is `build`, `ci` or `check` |
| plan | Part of the master plan | The title carries a plan step (`S14.15`, `[A20, B17]`), or the stack ends on `integration/ExampleOrg-agents` |
| fix NN | Bug fix for the next release | The prefix is `fix` and the stack ends on `main` |
| other | Anything else | Documentation, a dependency update, a feature with no plan step, and so on, said in words |

**Release:** a stack that ends on `main` is "the next release, NN"; a change or row named in `rr/class-release.txt`
is "release NN: in the release being cut" and carries the `release NN` tag; a stack that ends on the agents branch
reaches a release when that branch merges to main. A stack that ends on a branch no open change owns is "not known".

**The release number NN** is the first number in `~/train-v3/NEXT-RELEASE` (one line; write the next number there at
each cut). Without that file: the number most often following "rides " in `rr/class-release.txt`; without that, the
label is plain "release".

## What a change touches

The GitHub listing carries, for each open change, the paths of the files it touches (the first 100) and how many there
are. Two questions are answered from that list, each yes, no or **not known**:

| Question | Rule (`train/bin/live.py`) |
|---|---|
| documentation only? | every path matches THE one shared pattern: the single line of `/var/tmp/example-lane/rr/docs-at-once.ere` (an extended regular expression; `TRAIN_DOCS_ERE` names another file). The pattern is never copied into the page's code. No file, an empty file or a pattern that does not compile: not known, and then nothing on the page claims "documentation" (`docs_pattern`, `docs_only`) |
| touches the backend? | any path under `backend/crates/<name>/` or `backend/migrations/`, any path ending `.sql`, `backend/Cargo.toml` or `backend/Cargo.lock` (`touches_backend`). **This is the page's own reading, for a time estimate only: the tests-lane script decides for real what a run tests** |

A change with more files than GitHub listed (over 100), or none listed, has **files not fully known**: both answers are
"not known", except where the part that is listed settles it (a listed backend path proves "touches the backend"; a
listed path that is not documentation proves "not documentation only"). A part of a list never proves "documentation
only" or "does not touch the backend".

**The honest time on a tile.** A whole-suite run ("Whole-crate tests for this change") comes in two sorts: one that
finds little or nothing to test ends in about ten minutes; one that tests the backend takes well over an hour. The page
keeps a usual time for each, from the store's green whole-suite runs of the last 48 hours, split at 30 minutes
(`two_typicals`; the figures of the same sort of row are used when there are three or more, else all whole-suite runs).
The tile then shows the usual time of runs LIKE IT (`suite_time`, `honest_time`):

| The change | The tile says |
|---|---|
| does not touch the backend | "N min of ~11 min", and under it "nothing in the backend changed, so this run finds little or nothing to test" |
| touches the backend | "N min of ~1 h 45 min", as before |
| not known | "N min", and under it "of ~11 min or ~1 h 45 min: what this change touches is not known" |

The thin bar and the hover note's run line follow the same figure. The "long" flag is still measured against a full
run. Other kinds of run keep their one usual time.

**Documentation only.** Such a change carries a text chip **docs only** on its slot tile, its row of "Waiting for a
slot" and its row of the guest table, and its note says "Tests: documentation checks only. This change needs no run on
a build machine; it is checked in seconds and merged when signed (the owner's rule of 9 Dec)." If it HAS a run on a
slot, the tile also says "started before the documentation rule, or by hand". The Changes card counts them.

**The cache.** `pr-changes.json` replaced `pr-meta.json` on 9 Dec (the old file has no file lists; it is read once, for
its titles, when the new one does not exist yet, and never written: it can be deleted). The page parses the cache only
when the file changes, and works out what each change touches only when the listing or the pattern file changes, so
the five-second build does neither. GitHub's `mergeable` is kept in the cache (`m`) but not used: the batched listing
answers UNKNOWN for close to half the changes, so the "signed, but it clashes with its target" group still comes from
the signer alone.

## Guest changes

A **guest** is an outside author: anyone other than the fleet's own account or a robot. The rule is one function,
`author_kind` in `train/lib/guests.py`. That library is the ONE definition of who is a guest and of what became of each
of the guest arm's standard checks; the page (`train/bin/live.py`), the planner of a guest's own rows
(`train/bin/guest_rows.py`) and the watchdog (`train/bin/watchdog.py`, rule GUEST-WAITING) all use it, and none of them
holds a copy. The page must be run from the checkout, with `train/lib` beside `train/bin`.

| Answer | When |
|---|---|
| fleet | the login is in the fleet's own list: `TRAIN_FLEET_AUTHORS`, comma-separated, default `demo-maintainer` |
| bot | the login ends in `[bot]` (as GitHub writes a robot) or starts with `app/` (as the store does), so `dependabot[bot]` and `app/dependabot` are one robot |
| guest | anyone else |
| not known | no login on record: never counted as a guest |

**Settings.** `TRAIN_DOCS_ERE=<file>` is the shared documentation pattern (default `rr/docs-at-once.ere`).
`TRAIN_ARM_WORKER=<folder>` is where the guest arm's result files are read from (tests point it at a temp
folder). `TRAIN_ARM_RED_ON_MAIN=<file>` is the hand-kept list of standard checks that fail on main too (default
`~/train-v3/ARM-RED-ON-MAIN.tsv`). `TRAIN_FLEET_AUTHORS=demo-maintainer,second-login` in the environment of `train-live-page` (an `Environment=`
line in the unit) names more than one fleet account. Unset or empty means `demo-maintainer`. Case does not matter.

**The author** of an open change is the login GitHub lists (`user` in `pr-changes.json`, from the same one read every ten
minutes: there is no read per change); of any other change, the login the store keeps (`changes.author`). When both
name someone and the names differ, GitHub's is used and the card says how many differ.

**The card** (`guest_summary`, `guests_card`):

- **Open now,** with each guest login and its count. **Opened** in the last 24 hours and the last 7 days: an open
  change's opening time is GitHub's; a merged or closed one's is GitHub's while the cache still holds it (a week),
  else the store's first sight of it when that is later than the store's own first day. A change that was already
  there when the store began has no opening date on record; while the week reaches back past that day the card says
  how many such changes are left out.
- **Merged** and **closed without merging:** all the store has seen, and those in the last 24 hours. A change counts at
  the moment the store first saw it merged or closed, so one closed long before the store began is counted on the day
  the store caught up with it.
- **Standard checks run:** how many open guest changes have had the standard checks on their present commit, how many
  checks ran in all and how many failed. See "The standard checks" below.
- **Own test runs finished,** in all and in the last 24 hours, and how many ended red (the same rule as the rest of the page:
  `ended_red`; a run stopped on purpose because a newer commit replaced it is neither, and is counted apart). How many
  runs are on a slot now and how many launches wait for one. **Build-slot hours used:** the time those runs spent on a
  slot, and that as a share of every run on the store's record (added up at most once a minute).
- **One row for each open guest change,** oldest first, at most 12 ("and N more" after that): number, title in plain
  words, author, how long open, where it stands (the same group as the Changes card: `stands`), its standard checks
  and under them its own tests (finished, red, running, waiting), the time from opening to its first test run
  starting, and its labels.
- **The two marks** are for a change that is ready (not a draft, not held by a label or by the signer) and has been
  open for more than 2 hours. The badge and the first sentence of the card count each apart.
  - **"not yet tested":** neither the standard checks nor a test run of its own on its present commit.
  - **"own tests not yet run":** the standard checks ran on its present commit, and no test run of its own has started
    on it. The row says "standard checks passed; its own tests not yet run", or "passed except N, being read" when
    some failed. A launch still waiting for a slot does not clear it: no run has started.
  A test run of its own counts for the present commit when it is on a slot now, carries that commit, or started after
  the commit appeared. A change whose checks cannot be read gets neither mark: the page does not guess.
- **The automatic launcher.** For a row with no run of its own on its present commit and nothing waiting, the last 400 KB of `rr/autocover.log`
  is searched for `NONE #<number>` lines (the launcher looked at the change that round and found nothing to launch).
  If there are any the row says how many times and when it last looked; otherwise it says nothing. The log carries
  clock times with no date and a few lines written late, so `launcher_looks` works the dates out from the file's time.

**The standard checks** are a set of quick checks the train runs for an outside author's change before any of the
change's own tests. The guest arm records them itself, NOT in the train's row store, so the page reads the arm's own
record: `l6-<change>-res-<host>-par.json` in the arm_worker folder (`TRAIN_ARM_WORKER`, default
`/var/tmp/example-lane/arm_worker`), a JSON list with one item for each check. Only `key`, `rc` and `cargo_blocked` are read; the
checks' output (`tail`) is searched for one literal marker and never reaches the page. With a file from each of two hosts the newer is used. A file over 200 KB, or
one that is not a JSON list, reads as "not known". The reader is `read_arm` and the table below is `classify`, both in
`train/lib/guests.py`; whether a result counts for a change's present commit is `arm_state` there (the file is later
than the commit, and the arm's own log decides when it names a commit).

| In the file | Counted as |
|---|---|
| `rc` 0 | run, passed (the library keeps "passed although cargo was blocked" as a class of its own for the planner; the page counts it with the passed) |
| `rc` another number, and `cargo_blocked` 1 or more or the marker `L6-CARGO-BLOCKED` in its `tail` | run, **needs a build host**: not a failure; its key is named |
| `rc` another number with neither of those, or `TIMEOUT`, and its key is on the hand-kept list (below) | run, **fails on main too**: not charged to the change; its key and the list's note are shown |
| `rc` another number with neither of those, or `TIMEOUT` | run, failed: its key is named, shortened to the script's file name (`short_key`) |
| `rc` any other word (`NOT-RUN`, `N/A`) | not run: the arm left it alone (the train's own rows build it, or it could not look) |

A standard check that needs cargo cannot run where the guest arm runs (cargo is blocked there on purpose): it is shown
as "needs a build host" and is settled by one of the change's own rows on a build host. "Failed" is said only of a real
failure: "standard checks: 32 run, 30 passed, 2 need a build host (...); 7 not run", and in the mark's sentence
"standard checks passed (2 need a build host); its own tests not yet run". A change whose checks ALL need a build host
has not been checked by the arm at all, and can be "not yet tested".

**Checks that fail on main too.** The page cannot tell by itself that a failed standard check fails the same way on
main, so it reads a short list kept by hand: `~/train-v3/ARM-RED-ON-MAIN.tsv` (`TRAIN_ARM_RED_ON_MAIN` names another
file). A failed check whose key is on it is shown as "fails on main too" and is not charged to the change:
"standard checks: 11 run, 10 passed, 1 fails on main too (clearance-leak/run.sh selftest: being fixed on main)", and
in the mark's sentence "standard checks passed (1 fails on main too); its own tests not yet run". One entry a line,
three fields separated by TABS:

```
<the check's key exactly as the guest arm records it><TAB><a short note in plain words><TAB><who judged it and when, with the evidence>
bench/clearance-leak/run.sh selftest	being fixed on main	lane 3, 9 Dec 2026: main revision-d95c6d8fa and the change both give 2 failed, 681 passed
```

A line starting with `#` is a comment. A line without all three fields, or with no key or an empty third field, is
ignored; an empty note reads "being fixed on main"; the note is cut at 80 characters on the page. A missing file is no
entries. At most 64 KB is read, and the file is parsed again only when it changes, so a new line shows within one
5-second round with no restart. **Who may add a line:** someone who has shown that the same check fails on main at a
named commit of main, with that evidence in the third field. **Take the line out when main is fixed.** The list moves
real failures only: a check on it that passed stays passed, and one that needs a build host stays so (`known_red`,
`read_known`, `arm_result`).

A result counts for the change's PRESENT commit only when the file is later than the time that commit appeared (the
store's `head_since`, else GitHub's `created_at`); an older one reads "standard checks ran on an earlier commit". Where
the arm's log (`run-<change>-par.log`) begins with an `ARM ... head=<commit>` line and was written with the result
file, the commit it names settles the question either way; a later refused attempt overwrites that log, and then only
the file's time is used. The rules are `arm_result`, `read_arm` and `arm_at_head`. Build-slot hours count a change's
own test runs only: the standard checks are not on a train slot.

What the card cannot know it says: a run's time "from opening" is "not known" for a change opened before the store's
record of runs began; a log or a store read that fails gives "not known" in that spot and the rest of the page is built.

A guest's change also carries a `guest` chip beside its kind chip on a slot tile and in "Waiting for a slot", and its
note gains "Author: <login>, a guest (outside) author". The fleet's own changes show nothing new.

## Where each open change stands

Each open change is in exactly ONE group, the first that fits, in this order (`GROUPS` and `status_of`):

| Group | Meaning |
|---|---|
| held on purpose | it carries a hold label, or the signer has marked it held |
| signed, waiting to merge | every check passed and it is in a merge queue |
| being tested now | a test run for it is on a build slot |
| waiting for a build slot | a test run for it has been asked for and none is running yet |
| draft | its author has not marked it ready, and nothing is running for it |
| tests failed: waiting for its author | the newest run of at least one check on its current commit ended red (a deliberate "prove it fails" run counts) |
| signed, but it clashes with its target | every check passed, but GitHub says it no longer merges cleanly |
| waiting on another change | stacked on another change's branch, or the merge order names a change that must go first |
| nothing running and nothing asked for | the rest |

## Changing the page

It is display only, so it does not wait for a minute from the observer; tell the observer what changed.

1. Side branch in a worktree; never edit the installed checkout.
2. `python3 train/tests/test_live.py` and `python3 train/tests/test_live_serve.py` (no network, no live store).
3. Build a preview without touching the live page, and LOOK at it in a browser:
   `TRAIN_V3_CACHE=/tmp/<scratch> python3 train/bin/live.py --html /tmp/<scratch>/live.html --rounds 1`
4. Merge to main, `git pull --rebase` in the installed checkout, then `systemctl --user restart train-live-page`
   (and `train-live-serve` only if `live_serve.py` or its unit changed). Read the page back.

File paths from GitHub are read to answer the two questions above and are never shown on the page.
Text from GitHub and the store (titles, descriptions, branch names, logins, labels) is other people's: every piece is
escaped before it reaches the page, the page has one script of its own, and the server sends a content policy that
lets the browser load nothing from elsewhere. The tests hold a hostile title, description, login and label to prove it.

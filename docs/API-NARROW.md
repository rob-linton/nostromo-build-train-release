# Narrowing the API crate's test runs (9 Dec 2026)

The Captain's order, 18:20 AEDT 9 Dec 2026: [private quotation omitted].

The product's `scripts/check-tests-lane.sh` runs a changed crate WHOLE. For `sample_project-api` that is every integration
test program under `backend/crates/sample_project-api/tests` (1,167 at product commit revision-c63d88732; about 1,440 at the commits
the train ran on 9 Dec), about an hour and a half of a slot for one change. Most changes touch 0 to 3 of them.

Three things are in this repo. The change to the product script is lane 6's; the signer's credit is lane 9's.

## 1. The selection: `train/patches/check-tests-lane-api-select.py`

ONE standalone file (Python 3, standard library only, no import from this repo). Lane 6 ships it byte for byte as the
product's `scripts/check-tests-lane-api-select.py`.

```
git diff --name-only <base> <head> | check-tests-lane-api-select.py [--root <repo>]
check-tests-lane-api-select.py --selftest
```

| | |
|---|---|
| input | changed paths on standard input, one a line, relative to the repo root; `--root` (default: the current folder) |
| stdout | exactly ONE line: `SELECT <name> <name> ...` (unique, sorted, each `[A-Za-z0-9_][A-Za-z0-9_-]{0,127}`) or `NONE` |
| stderr | `why <name>: changed`, `why <name>: includes changed helper tests/<dir>`, `ignored <path>: <reason>` |
| exit | 0 answered; 2 could not look (the root or the tests folder cannot be read, a read error). Never 0 on a failed read |

The rules:

1. `backend/crates/sample_project-api/tests/<name>.rs` changed and the file EXISTS under the root: `<name>`. A path that is
   not there was deleted: not selected.
2. A file under `backend/crates/sample_project-api/tests/<dir>/` changed: every program `tests/*.rs` that includes that
   helper folder by one of the two forms the tree uses:
   - `mod <dir>;` at the start of a line (spaces, `pub` or `pub(crate)` before it allowed). In the tree:
     `mod common;` in 774 programs, `mod vector_support;` 65, `mod mcp_harness;` 42, `mod retrieval_eval_common;` 2.
   - `#[path = "<dir>/...` anywhere in a line. In the tree: `#[path = "support/share_email.rs"]` 30,
     `#[path = "support/fake_ocr.rs"]` 4, `#[path = "common/mod.rs"]` 2, `#[path = "common/license_signing.rs"]` 1,
     `#[path = "common/license.rs"]` 1.
   A comment, a string, `mod commons;` or `use crate::common` does not count. When `tests/<dir>/main.rs` exists, `<dir>`
   is a test program of its own (Cargo's rule) and is selected as changed (the tree has none today).
3. Anything else: nothing. A change under `src/` alone selects no program (the lib tests are another step).

Known limits, each said on stderr when it happens:

- `tests/fixtures/` is read by ONE program through a path in a string, not by either form: a change there selects
  nothing ([private quotation omitted]).
- A change to `tests/common/` selects 775 programs: most of the crate. Narrowing by the single helper FILE is possible
  for the `#[path = ...]` form only; it is not done.
- A program that reads a source file as text (`include_str!("../src/...")`: 15 programs) is not selected by a change to
  that source file.

sha256 of the file: `d47926df1b504fb98fa4cdc63c878b08a873a83cb8ac177595bb6d16f200f67f`.

## 2. The replay: `train/bin/measure/api_narrow_replay.py`

Read-only. It imports the selection file by path (the product checkout's copy when it has one, else `train/patches`)
and holds no second copy of the rule. Over the store's ended rows of the last 24 hours with `T:check-tests-lane`:
the change's files (the status page's cache; git in a clone when the cache has none), the programs that ran against
the programs selected at THAT commit, the measured seconds, and an estimate of the narrowed seconds.

The time model is measured: lane 6's hand rows of the last 7 days that built the API crate and ran a few NAMED
programs (all steps green, no clippy step), by how many programs they named. The header of the script states it in full.

```
python3 train/bin/measure/api_narrow_replay.py [--hours 24] [--out ~/train-v3/evidence-api-narrow]
```

## 3. The watchdog line: ROW-WHOLE-BACKEND

A warning when a per-change row ended in the last hour having run `T:check-tests-lane` for a change that touches
`backend/Cargo.toml` or `backend/Cargo.lock`: the product script then runs EVERY crate.

- **Per-change row:** one the store gives a change number, whose kind is not `release` and whose name is not a cut
  name. A release's pre-cut rows carry no change number and are named for the cut (`crall`, `crcon`, `cr3bin`,
  `crctl`, `crks`, `crscr`, `crimg`, `crlkh`, `crtools`, `crfe-full`; `cut39-clippy-prod`).
- **The limit, said in the alert:** the only place that says a row ran the whole backend is the row's own log on the
  build host ("check-tests-lane: WHOLE-backend lib + integration"), which the watchdog cannot read. The alert is
  inferred from the store and the file list in the status page's cache.
- A row whose change has no file list in the cache, or a list cut short with neither file in it, is not judged; the
  alert says how many. A row still running is not seen: the store names a step only once it has ended.
- The window is `TRAIN_WD_WHOLE_BACKEND_S` (3600).

## Tests

```
python3 train/tests/test_api_select.py        # the selection file and the replay's pure parts
python3 train/tests/api-select-mutants.py     # planted faults in the selection, the replay and the watchdog rule
python3 train/tests/test_watchdog.py          # case a_per_change_row_that_ran_the_whole_backend_is_said
```

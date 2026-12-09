# Narrowing the API crate's test runs (9 Dec 2026)

The Captain's order, 18:20 AEDT 9 Dec 2026: [private quotation omitted].

The product's `scripts/check-tests-lane.sh` runs a changed crate WHOLE. For `sample_project-api` that is every integration
test program under `backend/crates/sample_project-api/tests` (1,167 at product commit revision-c63d88732; about 1,440 at the commits
the train ran on 9 Dec), about an hour and a half of a slot for one change. Most changes touch 0 to 3 of them.

Three things are in this repo. The change to the product script is lane 6's; the signer's credit is lane 9's.

## 1. The selection: `train/patches/check-tests-lane-api-select.py`

ONE standalone file (Python 3, standard library only, no import from this repo). Lane 6 ships it byte for byte as the
product's `scripts/check-tests-lane-api-select.py`. It reads files under the root and writes nothing.

```
git diff --name-only <base> <head> | check-tests-lane-api-select.py [--root <repo>] [--crate <name>]...
check-tests-lane-api-select.py --selftest
```

| | |
|---|---|
| input | changed paths on standard input, one a line, relative to the repo root; `--root` (default: the current folder) |
| `--crate` | the crate whose `backend/crates/<name>/tests/` is read. Default `sample_project-api`. The name must match `[a-z0-9][a-z0-9_-]{0,63}` and the crate must have a tests folder. May be given several times |
| stdout, one crate (or none named) | exactly ONE line: `SELECT <name> <name> ...` (unique, sorted, each `[A-Za-z0-9_][A-Za-z0-9_-]{0,127}`), `NONE`, or `WHOLE` |
| stdout, several `--crate` | one line for each crate, in the order given, the crate as the second word: `SELECT <crate> <name> ...`, `NONE <crate>`, `WHOLE <crate>` |
| stderr | `why <name>: <reason>` for each selected program; `whole: <path>: <reason>` when the answer is WHOLE; `ignored <path>: <reason>` for a path in a tests folder it cannot place. With several crates: `why <crate> <name>: ...`, `whole <crate>: ...` |
| exit | 0 answered; 2 could not look (the root or a crate's tests folder cannot be read, a crate name that is not plain, a crate named twice, a read error). Never 0 on a failed read, and then not one line on stdout, for any crate |

The rules, for a crate C at `backend/crates/C`:

1. `tests/<name>.rs` changed and the file EXISTS under the root: `<name>`. A path that is not there was deleted: not
   selected.
2. A file under `tests/<dir>/` changed: every program `tests/*.rs` that includes that helper folder by one of the two
   forms the tree uses:
   - `mod <dir>;` at the start of a line (spaces, `pub` or `pub(crate)` before it allowed). In sample_project-api:
     `mod common;` in 774 programs, `mod vector_support;` 65, `mod mcp_harness;` 42, `mod retrieval_eval_common;` 2.
   - `#[path = "<dir>/...` anywhere in a line. In sample_project-api: `#[path = "support/share_email.rs"]` 30,
     `#[path = "support/fake_ocr.rs"]` 4, `#[path = "common/mod.rs"]` 2, `#[path = "common/license_signing.rs"]` 1,
     `#[path = "common/license.rs"]` 1.
   A comment, a string, `mod commons;` or `use crate::common` does not count. When `tests/<dir>/main.rs` exists, `<dir>`
   is a test program of its own (Cargo's rule) and is selected as changed (no crate has one today).
3. READERS (the observer's ruling, 9 Dec 2026: [private quotation omitted]; lane 6's spec). A changed
   file under `src/` (any file), a changed file under `tests/<dir>/` that no program includes by rule 2, or a changed
   file directly in `tests/` that is not a `.rs` program: every program whose source NAMES it inside a string literal
   (`"..."`, `r"..."`, `r#"..."#`, `b"..."`; a comment does not count):
   - its file name, alone or at the end of a path: `"sample.pdf"`, `"src/ocr/sample.pdf"`,
     `include_str!("../src/routes/users.rs")`. Not as part of a longer name (`"xsample.pdf"`).
   - for a file in `tests/<dir>/` only: the folder, as `"<dir>/"` (`"fixtures/"`, `"/tests/fixtures/x.json"`: a test
     that builds the path from the folder). Not as part of a longer name (`"myfixtures/"`).
4. A changed file under `src/` (code or data) that no program names: nothing beyond the crate's `SRC_WALKERS` (the
   lib tests are another step: the Captain's rule; the observer's ruling of 9 Dec: templates and catalogues are
   compiled into the lib its tests load), and nothing is said. ANY `src/` change of a crate also selects that crate's
   `SRC_WALKERS` that exist in the tree: the programs that walk `src/` and name no file. Today the list holds five
   programs of sample_project-api and no other crate: `classification_label_write_invalidation_audit`,
   `pr_1703_followup_parked_library_query_audit`, `pr_2026_07_12_cold_ratchet_tests`,
   `pr_2026_07_27_node_fingerprint_single_implementation_tests`, `pr_2026_10_09_label_source_write_site_census_tests`.
   A changed `.rs` file in a tests folder that no program includes or names: nothing, and it is said on stderr.
5. A changed DATA file (not `.rs`) under `tests/` that NO program names: `WHOLE`. The crate runs whole, so that a test
   data edit cannot go unseen. WHOLE wins over any selection for that crate. Except a `.md` file under `tests/` that
   no program names: a note, it selects nothing, and it is said on stderr (the observer, 9 Dec).
6. Anything else: nothing. The crate's own `Cargo.toml` and `build.rs`, a path outside `backend/crates/C`, another
   crate's files. Migrations are the tests-lane's own exception, not this script's.

What the rules give on the real tree (product commit revision-c63d88732, every tracked file of the 45 crates that have a
tests folder asked ONE at a time; 27 crates have no tests folder, and `--crate` on one of them is exit 2):

| the changed file | sample_project-api | the other 44 crates |
|---|---|---|
| a `.rs` file under `src/` | 1 to 5 programs 301; 6 to 20 programs 27 (the walkers are in each) | NONE 898; 1 to 5 programs 49; 6 to 20 programs 1 |
| a data file under `src/` | 1 to 5 programs 13; 6 to 20 programs 1 (the walkers) | NONE 7 |
| a data file under `tests/` that is not `.md` | 1 to 5 programs 2 | 1 to 5 programs 27; 6 to 20 programs 7; over 20 programs 28; WHOLE 16 |
| a `.md` file under `tests/` | NONE 1 | NONE 3; 1 to 5 programs 3 (a program names it) |
| a `.rs` file in a tests helper folder | over 20 programs 12; 1 to 5 programs 1 | over 20 programs 4; 6 to 20 programs 8; 1 to 5 programs 9; NONE 4 |

Known limits:

- `SRC_WALKERS` is a list written by hand from a reading of sample_project-api's tests at product commit revision-c63d88732. A
  new program that walks `src/` is not on it until someone adds it, and no other crate has a list.
- A program of crate A that names a source file of crate B (`"sample_project-db/src/queries/folders.rs"` in an API test)
  is selected only by its file name, and only when A is one of the crates asked and the changed file is under A.
  A change to crate B's file does not select crate A's program: each crate is answered from its own files.
- A file name that is also an everyday word in the tests selects the programs that use the word: a changed
  `src/routes/mod.rs` selects 5 programs that hold `"mod.rs"`; a test data file named `x.pdf` would select the two
  programs that hold the string `"x.pdf"`, and so would NOT answer WHOLE.
- Rule 5's exception is for a `.md` file that reaches rule 5. A `.md` file inside a helper folder that programs
  include (a `tests/common/README.md`) is a changed file of that folder under rule 2 and selects every program that
  includes it. No crate has such a file today.
- A file name that only holds `.md` (`notes.md.bin`, `x.mdx`) is test data, not a note.
- A change to `tests/common/` in sample_project-api selects 775 programs: most of the crate. Narrowing by the single
  helper FILE is possible for the `#[path = ...]` form only; it is not done.
- String literals are found by a small scan of the Rust text (comments, raw strings, strings, char literals). A
  macro that builds a file name from pieces (`concat!("sam", "ple.pdf")`) is not seen; nested block comments are
  read as one comment up to the first `*/`.

sha256 of the file: `2c9e7fb0cc9c7f7d14295e43d28c5170ea063313b0b0a6ea04f2fd0e80b26c7d`.

## 2. The replay: `train/bin/measure/api_narrow_replay.py`

Read-only. It imports the selection file by path (the product checkout's copy when it has one, else `train/patches`)
and holds no second copy of the rule. It asks for `sample_project-api` only (the time model is measured for that crate
alone). A row whose selection answers WHOLE is left at its measured seconds: nothing saved. Over the store's ended rows of the last 24 hours with `T:check-tests-lane`:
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

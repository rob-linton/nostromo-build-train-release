# wide-tests-edges (A249): tests that count a whole folder run when the folder changes

**State: STAGED and OFF. It waits for the Captain's word** (the observer and the XO, 25 Dec 2026 about 02:03 AEDT: what runs on each
change is widened by the Captain alone). The same tests on main: `train/patches/tip-scanners/`. Order: the XO, 25 Dec 01:38 and 01:51 AEDT, from L16's list of tests
nobody runs. Route: the observer reads, lane 6 installs.

In plain English: some tests read a whole folder and fail when anything in it breaks a rule. Until now they ran only when their own
file was edited, so a change could break one and merge green. Two new steps run them when the folder they read changes.

| Rule in `rr/auto-one.sh` | A change to | Runs (one step) | Measured on worker_b |
|---|---|---|---|
| (q) `T:edge-chat-wide-tests` | `sampleci-mcp/src/**` | the two chat tests that read that folder | 6 s |
| | `chat/assets/i18n/*.json` | the 41 chat tests that name the word files | 38 s |
| | `chat/lib/**` | `test/lint`, every `*_lint_test`, seven tests that walk `lib/` | 51 s |
| | all three | 63 files, each once | 49 s |
| (r) `T:edge-backend-scanners` | any `backend/crates/*/src/**.rs` | the `always` lines of the product's `scripts/check-tests-lane-scanners.tsv` (7 programs) | 2 min alone on a quiet machine (build 60 s, run 60 s, most of the run is the 661 migrations of a new test database); about 3 min with load 120 on 96 processors |

**What it would have caught:** #89494 (chat words), #89306 (lake names) and #89094 (device trust) were all red on main on 25 Dec,
for 1 to 4 hours, unreported. (#89494 merged after main's last chat pass began, so that check had not yet had its chance.) The timing rows for this patch found them.

**Cost:** over the seven days to 25 Dec, 55 merges a day touched `chat/lib`, 29 the word files, 16 `sampleci-mcp/src` and 90 a backend
`src` file. Each merge is about 2.4 rows over its heads, so roughly 1.4 h (chat) and 7 h (scanners; 11 h at 3 minutes) of slot time a day,
estimated, of 1,536. In a row that has already built the API's tests the scanners took 1 min 46 s at load 120 (`optsb-c6602ee0-2f`). Neither step is the longest in a normal row, so with free slots a change waits no longer.

**The XO's limits, kept in the code's comment:** (r) reads only the `always` lines, and never takes more than 3 minutes. The
`if-built` lines need the API's tests (8 to 11 minutes) and stay out.

- Not on a draft fill, not when the head already has the label, and a file the chat named step holds is not run twice.
- The list is read at the head. A line whose names hold anything but plain letters is left out, so a change cannot put shell text in a row.
- Switches: `AUTOONE_CHATWIDE=0`, `AUTOONE_SCANNERS=0`. Undo: put back the `.bak`.
- **Before the install:** main is red on three of these tests. A head that carries one of those reds is refused unless the signer's
  INHERITED rule finds the same failure in a plain-main row: `optch-c6602ee0-3`, `optsa-c6602ee0-2d` and `optwe-e02481aa-l` are such rows.
  Best installed after L16's and L19's cures are on main.

Test: `bash test-wide-edges.sh <auto-one.sh>`: 21 of 21 on the staged file, 13 fail on the live one (ab2a99fd). It starts nothing.
Not in this patch: rows 3, 1, 15 (label writes, `settings.rs`) and 8 (the nearest 60 chat tests) of L16's list; they come next.

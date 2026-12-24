# A258: Iceberg and sample_storage count the test files that are really there (25 Dec 2026)

**State: LIVE since 25 Dec 2026 08:46 AEDT** (lane 6, 01e8a1a6). First used by the run of 26 Dec 05:17 AEDT.

**Why.** The two jobs of the daily run checked their results against fixed numbers: 18 for Iceberg, where 113 gave a result on 23
Dec, and 207 for sample_storage, where 313 did. A test file lost on a green run would not have shown. No loss is known.

**What, `tests.yml` only (sha in SHA256SUMS).** Each job counts its test files, adds the library and the program, and asks for that
many results. On 23 Dec that is 111 + 2 and 311 + 2, exactly what ran. The API shards already count against their own list.

**Check.** `python3 test-true-floors.py <tests.yml> <a clone of the product> <commit>`: the two jobs' own shell with a stand-in for
cargo, then the product's own `assert-tests-ran.py`. 4 of 4; today's file fails the 2 that lose a test file. The repo's 22 tests pass.

**Not covered.** The count is of files, not of single tests; the lowest number of passed tests (731 and 1,398) is unchanged and old.

**Install.** While `train-fullrun-daily-main.service` is inactive: `tests.yml` to `train/github-full-run/runner/`. **Undo:** revert the commit.

# sample_storage-shares-api-build (A269): the storage test step uses the API build the row already has

For lane 6: a new file `rr/sample_storage-share.sh` and two lines (one a comment) in `/tmp/lane_six/queue-X-l1-rows-run.sh`, built on 5bff0dba. Put the helper in first.

- **Why.** Built alone, sample_storage-api asks for fewer features than sample_project-api's tests do (bytes without serde, tokio without test-util, and others), so cargo builds datafusion, the AWS crates and
  sample_project-api a second time. Cargo's build plan on main 895f3e2c: 158 pieces to build beside the API step; 5 when the command names both packages.
- **Before:** 21 rows with `T:sample_storage-api-named` in the 24 h to 15:47 AEDT 25 Dec 2026, 18 of them with an API step beside it. In those of the last three days this step mostly built for 12 to 20 minutes (up to 27).
- **After:** measuring row optsd-895f3e2c-8: the API step built in 12 min 13 s; the 12 storage test files were linked at most 33 s later. All 12 passed (126 tests, among them the audit and redaction ones).
- **When it applies.** The conditions are at the top of `sample_storage-share.sh`. In any doubt the step runs byte-identical to today; it never refuses a row.
- **The signer** reads a step's command from the launch record, which holds the command as asked for (without the added package), and credits a crate by the test files that ran. Its live functions, run on
  the real log and on row l6one19657-cc743a52-7 from before, give the same: sample_storage-api credited, sample_project-api not.
- **What is lost.** The step no longer proves that sample_storage-api's tests build with that crate's own features. The daily GitHub run does, once a day: job "cargo test -p sample_storage-api (full features)"
  (`train/github-full-run/runner/tests.yml`) runs every test file with that package alone.
- **Changed since the measuring row:** the message goes to stderr, where the launcher keeps it (it was lost on stdout), and wording in comments.

Check: `bash test-sample_storage-share.sh` (23 pass). Off: `touch rr/SAMPLE_STORAGE-SHARE-OFF`. Undo: the launcher's `.bak`.

# The daily full runs on GitHub, and how their errors get fixed

The Captain, 16 Dec 2026 (typed in the optimiser session): [private quotation omitted] (about 12:36 AEDT), then [private quotation omitted]. Owner: the optimiser.

**State, 16 Dec 12:5xZ: the schedule is LIVE, on the fleet box.** Two systemd user timers start `train/github-full-run/daily.sh`,
which fetches the branch's tip and starts the same two runs a hand run does (`fullrun.py tests --swap --fresh-db` and `rest`, **26.04 since 17 Dec** (the Captain, about 10:45 AEDT: [private quotation omitted]; build 44 ships on 26.04; 24.04 to 16 Dec), debug off) on `full-run/<main|int>-daily-<UTC date>` and `...r`. fullrun.py's spend stop applies. The timers are
`train-fullrun-daily-int.timer` (10:17Z) and `train-fullrun-daily-main.timer` (18:17Z), kept in `train/systemd/`. To switch one
off: `systemctl --user disable --now train-fullrun-daily-<b>.timer`. The 21:17 AEDT integration slot of 16 Dec was missed and
started by hand at 23:4x AEDT (integration revision-faf6ebf6b: tests 49798501118, rest 49798669465). The timers chose the simplest route:
the runs are GitHub's, only the start is on the fleet box, so main's workflow files are untouched and no PR goes through the
train. change-revision-af0fcb14f (main only, twice a day, part of the suite) was closed on the XO's word. Verdicts go to the XO; a real red gets a lane
within the hour.

## The schedule

| Branch | Start (UTC) | Start (AEDT) | Why then |
|---|---|---|---|
| `integration/ExampleOrg-agents` | 10:17 | 21:17 | Read before the daily 02:00 AEDT integration-to-main window |
| `main` | 18:17 | 05:17 | After that window, so the morning starts with the result of what it merged |

- One commit per run, for all of its jobs. A run on a moving tip proves nothing about one commit.
- **Skipped when unmoved** (the Captain, /blockers 18 Dec 2026 about 10:27 AEDT, [private quotation omitted]): `daily.sh` asks `fullrun.py last-daily <branch>` for the commit its newest complete daily pair ran on; when the tip is still that commit it logs `DAILY <b> SKIPPED-UNMOVED` and runs nothing. `FULLRUN_DAILY_FORCE=1` runs anyway; an unreadable pair runs.
- Debug symbols are off in every build. `symbols.sh` reads the built programs in each Rust job and fails it on debug info.
- `ci.yml` stays disabled: its `pull_request` trigger would start a run on every PR.

- **Share-save hand check until release 44 is cut** (the observer's request, 18 Dec 2026 11:34 AEDT; the observer stops it at the cut): after a main merge that touches `sample_project-api/src/routes/files.rs`, `sampleci-nas/src/writeback_stream.rs` or the share-save test file, `train/github-full-run/share-save-watch.sh` runs `sample_storage-api/tests/pr_2026_12_18_share_save_of_a_waiting_file_tests.rs` at main's tip as a one-step GitHub run (26.04, one at a time, about $0.1-0.3 each). The optimiser session calls it every 15 minutes (session job revision-c5e14a4dc) and sends the XO each result. It gates, holds and re-queues nothing. State: `/var/tmp/optimiser-share-save/`.

## Starting and reading a run by hand

`train/github-full-run/fullrun.py` (its `--help` has the whole usage; tests in `train/tests/test_github_full_run.py`):

```
python3 train/github-full-run/fullrun.py tests main <40-char sha> tests --os 24.04 --swap     # API, Iceberg, sample_storage, format, analyze
python3 train/github-full-run/fullrun.py rest  main <40-char sha> rest --os 24.04             # the other checks, 15 jobs
python3 train/github-full-run/fullrun.py only  int  <40-char sha> hsm --os 24.04 --step 'crypto|cargo test --locked -p sample_project-crypto --lib'
python3 train/github-full-run/fullrun.py log   <run> 'shard 4'                     # saves the log; says MACHINE when GitHub lost it
python3 train/github-full-run/fullrun.py watch <run> <run>
```

Each starts by pushing a throwaway branch `full-run/<branch>-<suffix>`; add `--dry` to build the commit and push nothing.
`runner/` holds what GitHub's machine runs: `tests.yml` and `rest.yml` (the workflows), `setup.sh` (makes the machine look like
buildnode_a), `run.sh` (one group's steps), `groups.tsv`, `steps.main.txt` and `steps.int.txt` (copied from buildnode_a on 16 Dec; they go
stale when the product's checks change), `symbols.sh`, `azr/` (the Azure stand-in, dummy credentials only), and
`api-fold-ci-run.sh` (the product's script plus the fresh-database switch, until that is merged there).

**Not in the daily run: `api-cluster`** (the XO, 16 Dec: the Captain's order is single server only, and a red that concerns only
clusters is not graded). It holds only the `api_cluster*` test programs, built with `cluster-mode`. `--groups api-cluster` still runs it by
name. It lost its machine twice on 16 Dec while compiling two things at once; one at a time is not yet tried to the end.

**Which Ubuntu.** `--os` is required: 24.04 (with PostgreSQL 16) or 26.04 (with PostgreSQL 18). Every run up to 02:34Z on 16 Dec was on 26.04.1
without anyone choosing it, because GitHub moved its `ubuntu-latest` label in November. In those runs the API, storage and Iceberg jobs used PostgreSQL 16
in a container; the other checks used the machine's own, which should be 18 (not printed then; printed as `SYSTEM` from now on). Release 43 ships on
24.04, so a run for 43 is `--os 24.04`. Build 44 ships on 26.04: the daily runs are `--os 26.04` from 17 Dec, and so is 44's pre-cut run.

**A release gets its own run** (the XO, 16 Dec): the release's final commit is run by hand before it is published, and counts as
main's run for the day. A real product red holds the release; a machine or setup red does not, but a test with no result is
named as such and never read as a pass.

A check the train host cannot run (16 Dec 2026, the XO for change-revision-05baa5ef9): `fullrun.py only <main|int> <PR head> <suffix> --os <os>
--step 'label|command'` runs one named command on a throwaway runner at a PR's head, for cents. The first was the IMDS guard (ci.yml's
own steps: the userns sysctl, nftables, linger, then deploy/cloudformation/tests/imds-guard-test.py) at revision-71e94c06f: PASS on 24.04
(49764417284) and 26.04 (49764635884), 6 of 6 arms. A step runs in backend/, so the command starts `cd ..`. Only on the XO's ask,
for a check the signer names as needing a CI runner; never a moved check or a whole suite on a change.

## From a red to a fix

1. **Read within the hour.** The hourly `/optimiser` pass puts the newest run of each branch first, and reads every failed
   job's log. A job with no log is a lost machine, not a test result.
2. **Sort each failure**, by what the log shows:

| Kind | How to tell | Who fixes it |
|---|---|---|
| Machine | "shutdown signal", "lost communication", "running out of disk space" | Optimiser: fix the job's setup, re-run only the lost jobs |
| Setup | A missing tool, table, address or option on GitHub's machine | Optimiser: same |
| Test order | Fails after another file in the shard, passes alone | Optimiser if the runner can isolate it; else the test's lane |
| Real | The product or its test is wrong at that commit | The lane that owns the code, named by the XO |

   **A buildcheck red:** first compare the 12 `T:buildcheck-` lines of `runner/steps.main.txt` (from line 119) and `steps.int.txt` (from line 118) with the live `rr/lintcut/buildcheck-steps.txt`; `test_the_buildcheck_steps_carry_one_pin_and_match_the_cut` fails when they differ.
   The runner carries its own copy of the waiver list, so whoever installs a new buildcheck bundle copies those 12 lines here in the same turn.

3. **Hand over a real red at once**, main's first: to the XO, with the test name, branch, commit, run and job, and the
   cause if read. The XO names one lane within the hour (agreed 16 Dec). One cause is one PR, on both branches when both have it.
4. **Put it in the list below** with its owner. A red without an owner and a PR after 4 hours, or still open after a day,
   goes to the XO again each hour. The Captain hears of open reds once a day, or at once when one blocks a release (the
   observer, 16 Dec).
5. **Prove the fix early.** A fix that needs something only GitHub's machine has (SoftHSM, for example) gets a small run of
   its own tests at the PR's head. Name the commit explicitly, never `FETCH_HEAD`: another session can move it.
   - A small run must show that tests ran: read the "N passed" count, not the green. A test file behind a feature passes with 0 tests when the
     feature is left out (16 Dec, 40 empty greens).
6. **Close it only on evidence**: the next full run of that branch passes that test, by name. A merged PR does not close it.

## Cost and clean-up (the observer's review, 16 Dec)

- **The limit.** The Captain's ceiling is $1,000 a month. `fullrun.py cost` adds up the month's billed minutes (each job rounded up, every
  attempt, hand runs and the daily schedule) at $0.006 a minute, before the included minutes. The hourly pass reads its last line
  (`FULL-RUN-COST`). A hand push is refused at $1,200 (the Captain, /blockers 16 Dec 2026 15:35 AEDT: [private quotation omitted]; it was $900), or when the cost cannot be read; `--over-limit` pushes anyway. The daily schedule
  does not go through this script, so change-revision-af0fcb14f needs its own check before it goes live.
- **The right commit.** GitHub starts a schedule from main's workflow file. The integration job must print the commit it checked out and fail
  when that is not integration's tip at the start of the run. To be built and proven in change-revision-af0fcb14f before it goes live.
- **Throwaway branches.** `fullrun.py clean` lists the `full-run/*` branches that can go: every run on them ended, and older than seven days or
  named in `--read`. It deletes only with `--delete`, and only that prefix. The runs and their logs stay on GitHub.

## Tests that failed only on a shared database

A fresh database per file gives a clear result, but it hides a real fault that shows only on data another feature left behind. So each
one is listed with the reason found. "Test order" without a reason is not an answer.

| Test file (shard) | Why it failed on the shared database | How sure |
|---|---|---|
| `pr_2026_12_07_s132c_run_token_exchange_tests`, 1 test (1) | `s142b_include_items_tests` had minted the runner's secret as the value this test uses as the wrong one | Read in both files |
| `pr_2026_06_02_iceberg_column_labels_tests`, 9; `..._iceberg_cred_restricted_columns_tests`, 2 (4) | The admin's login answers 401. The file before them, `pr_2026_05_06_upload_chunk_race_tests`, empties tables and adds users with a dummy password hash | Likely: read, not tried. All pass on a fresh database (49693132103) |
| `pr_2026_06_14_b13_ingest_status_tests`, 12; `..._relabel_restamp_tests`, 6; `pr_2026_07_24_nas_consent_read_tests`, 7 (9) | The login gives no token. The file before them, `pr_2026_05_26_totp_anti_replay_tests`, works with the admin's one-time codes | Likely: read, not tried, and not yet passed on a fresh database |
| `pr_2026_09_24_mcp_governed_surface_no_throttle_tests`, 1 (9) | The admin's list call is denied a collection another file left behind | Hypothesis; the XO wants the fresh-database result by name |


A full run never blocks or pauses a merge by itself (the operator, 9 Dec: PRs are never stopped). No test is skipped, retried
or quarantined to turn a run green. Document citations are re-pointed only at the release cut (the Captain), so their two
checks stay red until then; they are reported as known, never hidden.

**Not built yet:** the hourly pass lives only while the optimiser session does. A watchdog alert for [private quotation omitted]
and "a red has no owner" is the planned cover for that.

## Full-surface classification (the XO's decision, 16 Dec 2026 03:52Z)

Under the Captain's once-a-day order, the GitHub daily run of each branch runs the classification lane with `--debug-only` (about 2 h).
One 2-core machine cannot also run the release half: on 16 Dec it reached 40 of 218 release programs in 3.2 h, and on main the machine
was lost.

- The step is `full-surface-debug-half`. It passes only when the lane reports `VERDICT=PARTIAL arms=debug:pass,release:skipped`
  (exit 2), and then prints `FULL-SURFACE-DAILY PARTIAL`. Any other result fails the step.
- **It is reported as PARTIAL, never as green**: "debug half N/N passed; release half not run".
- The release half runs at each cut on worker_b, as the cut's whole run already requires (L6). There is no product change for a
  release-only switch.
- A red in the debug half is a red like any other, and gets an owner within the hour.

## Cleaning the throwaway branches

The Captain, /blockers 16 Dec 2026 about 17:06 AEDT: [private quotation omitted]. Once a day the optimiser runs
`python3 train/github-full-run/fullrun.py clean --delete`, which deletes only `full-run/*` branches whose runs have all ended and that
are over 7 days old. It never deletes main, integration or any other branch, and never a branch with a run still going. Run logs stay
on GitHub for 90 days.

## Release 43's final run (16 Dec 2026)

The XO named main revision-5531c558f (change-revision-f2eaf2950) as 43's final commit at 04:25Z; "re-point" there meant the release's claim, not a citation
re-point. It stays 43's final commit (the XO, 05:00Z); the claim change-revision-3a3385e20 merged on top as revision-b2b7a3c00. Its full run is pinned to
Ubuntu 24.04 with PostgreSQL 16: tests run reference-revision-77274057f (swap, a fresh database per file) and the rest 49718568399 (every daily
group). Started 04:27Z.

The light group there (on 24.04) had 17 steps pass and 2 fail, both the citation checks: check-anchors 76 failed, and one
check-chat-design-citations break (model-output-render-contract.md:48). By the Captain's order, citations are fixed at the cut: L6's
after-cut docs PR carries them and merges before 43 publishes. Once it merges, the light group runs again on main; both checks go to
the XO by name.

**Security group, setup faults (16 Dec 2026, 04:55Z, integration run reference-revision-4b33fc630):** `buildcheck-audit` failed with [private quotation omitted] (a GitHub runner has no cargo-audit), and `buildcheck-codeql` (after 4.4 h) and `buildcheck-codeqljs` ran out of Java heap: CodeQL's
default on a 7 GB runner gave the evaluator 530 MiB, with 16 threads (worker_b's size). `setup.sh` now installs cargo-audit 0.22.2
(worker_b's version) and writes `--ram 5632` to `~/.config/codeql/config` (2.3 GB heap plus 2.1 GB off-heap), and `rest.yml` sets
`BUILDCHECK_CODEQL_THREADS=2`. The other eight buildcheck steps passed. Proof: security only on 43's commit, run reference-revision-7b7ccd1db (24.04).
The proof is GREEN (09:41Z 16 Dec, 279 min, within the 6-hour limit): all 12 buildcheck steps PASS at revision-ae48cdd79 (revision-5531c558f plus the runner's
files). cargo-audit: 880 crates, 0 advisories. CodeQL: 4,781 Rust files in 3 chunks, NEW-BLOCK 0, 268 of the 279 minutes; CodeQL JS
18/18 shipped, NEW-BLOCK 0; trivy CRITICAL 0, HIGH 0. This is 43's security result. The CodeQL split after 43 still stands: 268 min
leaves 90 min of headroom on 2 cores.
Next runner change, after 43 (the XO, 16 Dec): split CodeQL's chunks into separate jobs, so no one job nears GitHub's 6-hour
limit on 2 cores (the old-setup security jobs were killed at 355 min on main and integration). For 43, L6 also places cargo-audit
and CodeQL (with the upload by the existing gh token) as cut rows at revision-b2b7a3c00 on worker_b.

**43's first results (05:48Z):** API shard 0 failed one test. `pr_2026_12_08_w1_off_is_main_tripwire_tests::w1_every_chat_switch_off_behaves_as_main`
finds `chat_on_runner` in `/api/v1/admin/license/doctor` and `/api/v1/admin/settings` with W1 off, where main has none. That switch came
from change-revision-390df9721 (revision-23aa4039c); it is a real red and blocks the release, and the XO has it. Iceberg hit ci.yml's 75-minute limit (67 min on main and
75 on integration earlier today), so `tests.yml` now allows 120. Iceberg re-runs on revision-5531c558f as run reference-revision-d5a5576c4.
Iceberg on revision-5531c558f (49729093093, 07:09Z): 1,776 passed, 0 failed, all 18 targets, in 81 min.
Package on revision-5531c558f (49718568399): green after 196 min. Light at main revision-816c90bd3, after change-revision-47e279d7c (49743746562, 07:51Z): check-chat-design-citations
PASS (107, 0 broken); check-anchors still red, 80 failed. change-revision-47e279d7c changed 8 files and 9 lines, not the 76 Documentation/verification anchors;
the list is in /var/tmp/xo-handoff/anchors43/. The XO ruled it is the cut's fix-anchors step (L6), not L3: generated citation pages are
not committed in PRs (the Captain, 12 Dec). L6's change-revision-e8db95419 (revision-bad601dd3, 96 files, 521 citations) fixed it: light at revision-bad601dd3 (49750699812,
08:28Z) is green, 19 of 19, with check-anchors FAILED 0 and the chat-design citations PASS. CLOSED.
sample_storage-api (06:01Z): 1,632 passed and 2 failed. One is the known propkey `LabelNamesNoColumn` (L11). The other is NEW, from change-revision-7fd79110c (revision-785f6ba2a):
`pr_2026_12_16_s3_anon_lake_material_tests::s3_an_older_public_policy_on_the_catalogs_library_hands_out_no_lake_data` fails in its harness
with a duplicate `lakekeeper-catalog` library (23505 on `idx_libraries_bucket_name`) despite a fresh database per file; it goes to change-revision-7fd79110c's owner
through the XO.

**43's reds, as ruled (the XO, 06:4xZ, 16 Dec):**

| Red | Ruling | Fix |
|---|---|---|
| W1 tripwire, `chat_on_runner` | Test fault: the observer ruled at 16:49 AEDT, from features.rs:584 at revision-5531c558f, that the tripwire's list of known switches was out of date. The corrected test is green against revision-5531c558f's product code (L2 on node_a; train row lw1u-revision-4baaab718, 0 SELF-SKIP) | change-revision-a1c225fe0, merged as revision-41d1dc71f |
| sample_storage, change-revision-7fd79110c's anon catalog-library test | Test isolation: green alone at revision-5531c558f (log read by the XO) | change-revision-085858154, after 43 |
| KMIP `lockout_verify...` on 24.04 | Test only, from L4's code read (no product diff in kms or admin_kms_switch.rs; the fake is `#[cfg(test)]`). It passes on 26.04 (build-2604) | L4 |
| classify `text_unmapped_marking_fails_closed` | Test fault; the product fails closed (L7) | change-revision-58d80b66f |
| sample_storage propkey | Fails closed (403, nothing served); known issue (L11) | L11 |
| check-anchors, check-chat-design-citations | Docs | L6's change-revision-e8db95419; CLOSED: green at revision-bad601dd3 (49750699812) |

These are the owners' rulings, recorded as given; the optimiser has not re-read the product code for them. Still to come: Iceberg
(49729093093) and the security proof (49722931054).

## Open reds (first runs: main revision-8f40f61f0, integration revision-8bc28ed0c)

**Newest integration run, 17 Dec (revision-faf6ebf6b, the same commit as on 16 Dec: integration has not moved since 12:41 AEDT that day):** tests 50029806004 ended green, the first full green of the test half on 26.04. Checks 50029996208 ended 14:03Z: 13 of 15 jobs green. Red, both known lines below: `rest light` on `check-anchors` (184) and `rest security` on CodeQL `connection_link.rs:435`, its only NEW-BLOCK. That finding was already waived; the run started 13 minutes before its copy of the waiver list was updated.

**S22.4, integration on 26.04 against 24.04 at revision-faf6ebf6b (compared 18 Dec):** no test or step is red on 26.04 only, and nothing ran on one side only
(14,323 tests by name; 133 steps, 20,221 of their tests by name). Red on both: `check-anchors` and CodeQL `connection_link.rs:435`. Red on 24.04 only:
40 API tests (test order: only the 26.04 run had a fresh database per file) and `text_unmapped_marking_fails_closed` (change-revision-58d80b66f). Details and limits:
`/var/tmp/xo-handoff/s22-4-int-compare-20261218.md`.

**S22.4, main on 26.04 against 24.04 (compared 18 Dec 2026 about 10:3x AEDT):** main's first 26.04 daily (tests 50124308307, checks 50124507785, at revision-3c61bbd56) against the 24.04 daily (49870086635, 49870287927 at revision-ea4fc28c6): 14,944 tests by name, 0 parse mismatches. 26.04 has 10 FAILED. 7 are in the list below; 3 are new (rows below), red on 26.04 and green on 24.04 at revision-ea4fc28c6. The re-run on 24.04 at revision-3c61bbd56 (run reference-revision-195fcbd8a, `full-run/main-s224-new3`) failed all 3 there too, so **no red is 26.04-only**: they came with the code between revision-ea4fc28c6 and revision-3c61bbd56. In the same re-run, `chat_reads_level_sweep::boundary_on_the_runner_after_she_is_lowered_from_3_to_1` failed as well (green in the 26.04 daily, which gives each file a fresh database; this re-run did not, so test order is likely, not verified). That re-run was under the XO's S22.4 ruling (17 Dec, about 22:04 AEDT): no second full main run on 24.04. Every red in the checks run is already in the list. Red on 24.04 only: 20 (the 16 Dec reds since fixed, and the test-order reds). Files: `/var/tmp/xo-handoff/s22-4-main-gh2604-50124308307.tsv`, `s22-4-main-diff-20261218.txt`.

Integration's first run with every fix in: revision-faf6ebf6b, checks run reference-revision-12329fd24, tests run reference-revision-79d911b5b.
Main's: revision-9badedea1 (change-revision-ead6c789b, change-revision-52987ddb4 and change-revision-43757bf55 in), tests run reference-revision-b6a657f65, checks run reference-revision-15703c50a.

| Branch | What | Kind | Owner and fix | State 16 Dec 04:16Z |
|---|---|---|---|---|
| main | sample_project-api unit tests did not compile (`AclEntry`) | Real | change-revision-ead6c789b | Merged revision-e9f6b34e5; waits for the next run |
| main | pkcs11 `module_path_text_refuses_metacharacters_dotdot_and_relative` | Real | L4, change-revision-52987ddb4 | Merged revision-90f587f9f; its tests passed on GitHub at revision-5c6dd5870 |
| integration | the same test | Real | L5, change-revision-93b14004a | CLOSED: passed by name in 50029996208 (26.04, 17 Dec), crates-b, at revision-faf6ebf6b |
| integration | `governed_chat_budget_test` | Real | L5, change-revision-163ee8709 | CLOSED: passed at revision-faf6ebf6b (49695045522, 02:56Z) |
| main | clippy, `pr_2026_12_16_kms_remembered_key_audit_tests.rs:62` | Real | L6, change-revision-43757bf55 | CLOSED 06:31Z: 43's run reference-revision-aeeed694b (revision-5531c558f) clippy passed |
| integration | `pr_2026_12_15_s18_hsm_reconnect_tests`: no `test-short-key-cache` option there | Branch behind main | Next main-into-integration sync | Open |
| integration | `s14_11_an_agent_naming_a_starter...` and `s13_7` floor-stamp (shard 8, 49798501118 at revision-faf6ebf6b): `notifications_notification_type_check` refuses an agent type | Test pollution: `pr_2026_09_17_migration_rollback_tests::manual_check_widen_backout_round_trips` put back August's CHECK on the shared database (not merge skew, as first guessed) | L3, change-revision-2aaf53c37 (test-only), merged to main revision-c365bb99e 15:04Z | Open until an integration run that has taken main passes shard 8. Shard 8 passed at the same commit revision-faf6ebf6b in 50029806004 (26.04, a fresh database per test file, 17 Dec): the fresh database hides the pollution, and change-revision-2aaf53c37 is not on integration yet |
| main | `pr_2026_12_01_s132b_run_token_tests::s14_10_the_run_token_is_minted_at_the_administrators_ceiling` (rest vector-security): "premise: the owner is above the agent's level" | Test order: clearance pollution (L2: the "stored=high" line is the test's own loop, not the cap) | change-revision-b11d3b3c9 | Open until a daily run passes it: revision-ea4fc28c6, run reference-revision-5fd26ec36 |
| main | `pr_2026_08_27_restore_cluster_composed_tests`: three `cleared_caller_*` tests (shard 9), 404 where 200 or 409 | From change-revision-dc473bdd8 | change-revision-901110839 | Open until a daily run passes it: revision-ea4fc28c6, run reference-revision-a8610bd84 |
| main | Iceberg `metrics_exposition_tests::a_loadtable_redaction_failure_moves_its_counter_and_a_clean_one_does_not` (:444): the clean LoadTable got 503 before the mint | Not verified: set-up or timing likely; may be the first 26.04 run's owned Iceberg red | XO | Open: daily revision-ea4fc28c6, run reference-revision-a8610bd84 |
| main | lake_metadata assistant level and label ×6 (shards 1, 2): the change-revision-0ed9cfe03 fixture, fixed in change-revision-f5ba3d6e8. Still unexplained: answer_label ×3, chat_reads_level_sweep, table_lane_no_exact_label (fixed by L3's change-revision-3c8aebbda, revision-87f58bcb8, merged 22:20Z, after this run's revision-ea4fc28c6), answer_label and chat_reads_level_sweep (L12, which first tests the optimiser's S14.10 cap hypothesis at revision-dee9fd189^, now less likely); restore_item_own_label ×2, nas_acl_mapping, mcp_p2a_classify_live (L13, which first checks change-revision-901110839's head) | Mixed: test fixtures; the rest not verified | XO: change-revision-f5ba3d6e8, L12, L13 | Open until a daily run passes it: revision-ea4fc28c6, run reference-revision-a8610bd84 |
| main | `rest security`: CodeQL NEW-BLOCK critical `rust/unsafe-deserialization` at `backend/crates/sample_project-api/src/routes/admin_kms_switch/pkcs11.rs:469` (`serde_json::from_slice` into the typed KmsProviderRequest), from change-revision-7c1a32b6f (revision-c950d94a3), head revision-fcda09f4a, job 000000000000; blocks the cut. Every other security step PASS | Security: the same shape as integration's connection_link.rs:435; the optimiser's read, not a ruling, is a CodeQL false positive on serde into a fixed struct | XO: L4 (change-revision-7c1a32b6f's lane), one owner per site (the baseline is per rule and file); L9 confirms, L6 records | WAIVED as a false positive (XO GO, L4 and L9, 23:15Z 16 Dec) in the buildcheck list revision-10293f030; the full run's copy took that list at 10:32Z 17 Dec (revision-ccd7c4f35). Closes when main's 18:17Z 17 Dec run passes it; last red 49870287927, before the waiver CLOSED: rest security PASSED in the release-44 proof run reference-revision-5e83f70a5 at revision-874372d53 (job 000000000000, ended 06:57:38Z 18 Dec): CodeQL rust NEW-BLOCK=0 (24 NEW-MINOR in tests), CodeQL JS NEW-BLOCK=0, every buildcheck step rc 0 |
| main | `rest security` (checks run reference-revision-142ee4ab3 at revision-3c61bbd56, the first 26.04 daily): 4 CodeQL NEW-BLOCK: critical `rust/unsafe-deserialization` at `sample_project-api/src/settings.rs:5300` and `sample_project-api/src/routes/agents.rs:2676`; high `rust/cleartext-logging` at `sampleci-nas/src/nfs/open_owner_tests.rs:516` and `:517`. Every other security step PASS | Security: L9's false-positive reads (a fixed BackgroundTaskSettings struct validated after the parse; RunNowRequest, one bool, deny_unknown_fields; a #[cfg(test)] module logging test-made ids) | XO; L9 read, L6 baselined | WAIVED as false positives (XO, observer agreed 08:31 AEDT 18 Dec) in buildcheck bundle revision-1aad4d01a (build-train revision-2f102939b); the full run's template re-pinned revision-10293f030 -> revision-1aad4d01a in both steps files the same morning, with a test that the pin matches the cut's copy. Closes when main's 05:17 AEDT 19 Dec run passes it CLOSED: rest security PASSED in the release-44 proof run reference-revision-5e83f70a5 at revision-874372d53 (job 000000000000, ended 06:57:38Z 18 Dec): CodeQL rust NEW-BLOCK=0 (24 NEW-MINOR in tests), CodeQL JS NEW-BLOCK=0, every buildcheck step rc 0 |
| main | `rest package` (checks run reference-revision-142ee4ab3 at revision-3c61bbd56): SAMPLECI-PACKAGE-MANIFEST VERDICT=FAIL findings=18, every one an unexpected entry with no manifest row: the deb's `usr/lib/sampleci/sampleci-cpu-check`, `etc/systemd/system/sampleci-cpu-check.service` and the `10-cpu-check.conf` drop-ins for sampleci, sampleci-* and lakekeeper; the tar's `sampleci-cpu-check`, `sampleci-cpu-check.service` and `systemd-cpu-check/`. Every other package check PASS (lakekeeper FIPS binary, FIPS module CFLAGS, X86-BASELINE v3) | Real: the x86-64-v3 CPU check (change-revision-2d399f26b, L11, merged 13:46 AEDT 17 Dec; change-revision-89bdca1e7 extends it) ships files that `scripts/check-sampleci-package-manifest.sh`'s manifest does not list; the manifest check moved to the cut, so no PR row ran it. Blocks the 44 cut | XO: L11 (change-revision-2d399f26b's lane) adds the manifest rows; still missing on main revision-6a391cf81 (read 21:5xZ) | Open. Sent to the XO 08:5x AEDT 18 Dec; L11 dispatched (one PR, the 18 manifest rows, ahead of Stage 24). Closes when main's 05:17 AEDT 19 Dec run passes it CLOSED: rest package passed in the release-44 proof run reference-revision-5e83f70a5 at revision-874372d53, 18 Dec |
| main | `check-anchors` (rest light): FAILED 60, green at revision-bad601dd3 | Citations | The release cut | Open: daily revision-ea4fc28c6, run reference-revision-5fd26ec36; FAILED 133 at revision-3c61bbd56 (main's first daily on 26.04, run reference-revision-142ee4ab3, read 18:50Z 17 Dec while the run was going), the only failed step in that job |
| main | Coverage gap, not a red: sample_project-crypto `pr_2026_12_16_kms_local_key_cache_tests` (`#![cfg(feature = "test-short-key-cache")]`) compiled to nothing in every job of the run at revision-3c61bbd56 (crates-b: `RESULT ... passed=0`). Found by the 18 Dec look-back (`/var/tmp/xo-handoff/lookback-listed-tests-20261218.md`) | Job setup | Optimiser: `runner/steps.main.txt` gains `T:gated-sample_project-crypto[test-short-key-cache]` (main only; integration has no such feature yet) | Fixed for the next main daily; L6 runs the file by hand on 18 Dec |
| main | `pr_2026_12_17_s18_6_hsm_lockout_console_way_back_tests` (api shard 1): PREREQUISITE MISSING, because the runner's hand list of key-cache files (SKC_STEMS) lacked this third S18 file, so it ran without `test-short-key-cache` | Job setup | Optimiser: `runner/tests.yml` now finds the files that call `allow_short_key_cache_for_tests()` (18 Dec 2026) | Fixed for the next run; open until a run passes it (run reference-revision-4afde296d at revision-3c61bbd56) CLOSED: passed in the release-44 proof run (50212047398 / 50212230005) at revision-874372d53, 18 Dec |
| main | `classification_label_write_invalidation_audit::all_label_writers_are_registered`, `::registry_has_no_stale_entries`, `pr_2026_10_09_label_source_write_site_census_tests::every_file_label_write_stamps_label_source_or_is_allowlisted` (api shard 7): `put_object_onto` in sample_storage-api `operations/objects.rs` (line 1593) writes a sensitivity label unregistered and unstamped; put_object lost `publish_download_context_invalidate` | Real, code scan | change-revision-e0c201215 (revision-83a7585cb); fix L1's change-revision-66cbc2836 (tests only; draft at 19:53Z). The same two scans are the only red in `rest full-surface` (run reference-revision-142ee4ab3, FLOOR FAIL, read 20:50Z) | Open: run reference-revision-4afde296d at revision-3c61bbd56 (main's first 26.04 daily, 18:18Z 17 Dec); green 16 Dec at revision-151e43373. To the XO 19:55Z CLOSED: passed in the release-44 proof run (50212047398 / 50212230005) at revision-874372d53, 18 Dec |
| main | `every_lake_name_comparison_uses_the_catalogs_rule` (sample_project-db `pr_2026_12_09_iceberg_name_collation_tests`, rest crates-b): `classification_review.rs` 688-698 compare lake names without `COLLATE iceberg_name` | Real, code scan | change-revision-5c4a6a48b (revision-29452f44d, signed through a one-off line); fixed by change-revision-84a22f6bd, merged 19:46Z 17 Dec (revision-7778e564c) | Open until a run passes it: run reference-revision-142ee4ab3 at revision-3c61bbd56; to the XO 19:55Z CLOSED: passed in the release-44 proof run (50212047398 / 50212230005) at revision-874372d53, 18 Dec |
| main | `pr_2026_10_12_nas_open_file_bucket_tests::the_real_open_file_answer_steers_the_engine_to_the_files_own_library` (api shard 8): "write-back: the file's record answered 404 Not Found" | Real: also red on build-2604 at revision-d7ddc0a7f (L6) | change-revision-d2389f565; fix change-revision-05f3da1ba (green 3 of 3 at revision-7ff14c711 on build-2604, open at 19:53Z) | Open: run reference-revision-4afde296d at revision-3c61bbd56; green 16 Dec CLOSED: passed in the release-44 proof run (50212047398 / 50212230005) at revision-874372d53, 18 Dec |
| main | `pr_2026_09_26_purge_label_gate_tests::purge_binds_to_the_deepest_live_folder_both_halves` (api shard 6): "§17: the refused purge must be a recorded DENY" | Real: L6's bisect on build-2604 (18 Dec) | change-revision-901110839 (a binned item follows its folder's current ACL); with the XO | Open: run reference-revision-4afde296d at revision-3c61bbd56; green 16 Dec CLOSED: passed in the release-44 proof run (50212047398 / 50212230005) at revision-874372d53, 18 Dec |
| main | `pr_2026_11_22_bin_self_deleter_deny_tests::self_deleted_file_is_hidden_when_payroll_is_denied_to_an_inheriting_member` (api shard 9): "fixture: the binned file still anchors at the root" | Real: L6's bisect on build-2604 (18 Dec) | change-revision-901110839, the same cause as the purge test; with the XO | Open: run reference-revision-4afde296d at revision-3c61bbd56; green 16 Dec CLOSED: passed in the release-44 proof run (50212047398 / 50212230005) at revision-874372d53, 18 Dec |
| main | sample_storage-api `pr_2026_10_12_nas_two_share_writeback_tests`: `a_save_through_a_second_share_lands_in_that_shares_library` (:193), `every_save_path_targets_the_files_own_library_and_the_export_library_still_saves` (:421): "write-back: the file's record answered 404 Not Found" after [private quotation omitted] | Hypothesis: the same cause as `nas_open_file_bucket` (change-revision-d2389f565, fix change-revision-05f3da1ba), the same message. Green on 24.04 at revision-ea4fc28c6 | XO and L5 told 18 Dec; owners through the XO | Open: run reference-revision-4afde296d at revision-3c61bbd56. NOT a 26.04 red: also red on 24.04 at the same commit (run reference-revision-195fcbd8a, ended 00:27Z 18 Dec) CLOSED: passed in the release-44 proof run (50212047398 / 50212230005) at revision-874372d53, 18 Dec |
| main | `pr_2026_12_16_chat_reads_level_sweep_tests::the_list_every_offered_tool_and_mode_has_a_case_or_a_reason` (api_23, shard 5, :324): Conversation `s3_put_object`, `office_write` and `classify` (create_label, apply, read, list_labels, bulk_apply) have [private quotation omitted] | Likely code: tools offered after revision-ea4fc28c6 and not added to the sweep. Green on 24.04 at revision-ea4fc28c6 | XO and L5 told 18 Dec; owners through the XO | Open: run reference-revision-4afde296d at revision-3c61bbd56. NOT a 26.04 red: also red on 24.04 at the same commit (run reference-revision-195fcbd8a, ended 00:27Z 18 Dec) CLOSED: passed in the release-44 proof run (50212047398 / 50212230005) at revision-874372d53, 18 Dec |
| main | sample_storage-api `pr_2026_12_18_share_save_of_a_waiting_file_tests` (new with change-revision-cf78ec88a, revision-ffe0e5a34, merged 23:02Z 17 Dec): 5 of 15 FAILED at main revision-e03351a72 in a one-step run, 50186959330 (26.04, ended 00:24:54Z 18 Dec): `a_refused_save_over_nfs_overwrites_and_deletes_nothing`, `office_saves_in_a_library_that_holds_new_files_over_nfs`, `..._over_smb`, `saves_of_a_waiting_file_over_nfs`, `saves_over_nfs_keep_the_document` (:1983, "... is not the same document") | Merge skew, the XO's reading (not proven by this run): change-revision-cf78ec88a signed at revision-fc89b12f8 without change-revision-017a87128, whose read gate (revision-764b0d5ff) blocks part 2's replace move for a waiting temp; the tip check runs no Rust integration tests | XO, with L6's control rows (l1ma-revision-ffe0e5a34, l1mb-revision-fc89b12f8) | Open: closes when a run at a later main passes the file (the 05:17 AEDT 19 Dec daily runs it). Still RED at revision-551a102a0 (after change-revision-3b33d177e), the same 5, run reference-revision-08a2e10a5 (01:1xZ 18 Dec, share-save hand check). At revision-61770880c (after change-revision-497c7c2e4): 12 passed, 3 failed (office_saves_in_a_library_that_holds_new_files_over_nfs, ..._over_smb, saves_of_a_waiting_file_over_nfs), run reference-revision-4c290e357; GREEN at revision-e3fe70900 (after change-revision-a32730889): 17 passed, 0 failed, run reference-revision-0fa039a0a (03:14Z 18 Dec). Closes when the proof full run or a daily passes it too CLOSED: passed in the release-44 proof run (50212047398 / 50212230005) at revision-874372d53, 18 Dec |
| integration | `rest security`: CodeQL NEW-BLOCK critical `rust/unsafe-deserialization` at `backend/crates/sample_project-api/src/connection_link.rs:435` (`serde_json::from_slice` into the typed StartBody, S15 Connections), head revision-3b0268a80, job 000000000000; blocks the cut. 22 NEW-MINOR cleartext-logging in tests/ | Security: real or false positive not yet ruled | L5 (XO, urgent, 17 Dec ~09:5x AEDT): fix forward or record the dismissal BUILDCHECK reads | WAIVED as a false positive (XO, L9 and L5, 22:52Z 16 Dec) in the buildcheck list revision-10293f030; the full run's copy took that list at 10:32Z 17 Dec (revision-ccd7c4f35). Run reference-revision-1b12d3561 (14:03Z 17 Dec) was red on it only because it started at 10:19Z with the old list. Closes when integration's 10:17Z 18 Dec run passes it. Missed by the optimiser at the run's end, found 16 Dec 22:4xZ |
| integration | 38 tests in seven API files (shard 1: 1; shard 4: 11; shard 9: 26), most failing at login. Shard 1's, `s132c_the_exchange_refuses_a_dead_run_...` ("a wrong runner secret" accepted), is NOT a hole: `s142b_include_items_tests` had minted the secret as the same `cd` value the test uses as wrong | Test order; `governed_retrieval_reads_still_authorization_gated_both_halves` has its own line | Optimiser: a fresh database per test file | CLOSED: all ten API shards passed at revision-faf6ebf6b in 50029806004 (26.04, a fresh database per test file, 17 Dec); `s132c_the_exchange_refuses_a_dead_run_...` passed by name |
| both | storage `backup_restore_round_trip`, `kek_rotation_durability`; the Azure stand-in | Setup | Optimiser | Fixed, waits for the next run. Integration: both storage tests passed by name in 50029996208 (26.04, 17 Dec). Main and the Azure stand-in: not read here |
| both | Iceberg: no swap loses the machine at about 22 minutes; swap without stripped builds fills the disk | Machine | Optimiser: both, swap and stripped builds | Being proven, see below |
| both | API and sample_storage shards lose their machine: 16 of 20 without swap; with it, all five API shards that ended had a real result (main 0; integration 1, 2, 7, 9; 01:58Z) | Machine: memory, strongly indicated | Optimiser: 8 GB of swap | Being proven, see below |
| main | `pr_2026_11_15_s87_import_api_tests::a_folder_allow_that_does_not_reach_everything_below_is_not_carried_over` ("iodeny: below": Reader, expected None), run reference-revision-aa60fb9c9 shard 2 at revision-8f40f61f0 | Two merges together: change-revision-59f67e7d5 stores an imported list in source order, and change-revision-1f561e75a makes items below follow the stored list, so an allow before a deny wins (read from the code) | L2, with L9 reading. The XO's ruling, 16 Dec: the test is out of date and does not hold release 43. On a real Windows Server 2022 the member gets in when the allow comes first and is refused when the deny comes first, as the product does (`/var/tmp/xo-handoff/l2-acl-order/windows-2022.txt`). L2 corrects the test in one PR with the share-list test | Open. Release 43's cut revision-9badedea1 has the same code; its shard 2 (49696308959) will confirm |
| main | `pr_2026_10_04_share_inherited_label_tests::add_recipient_refusal_never_names_a_member_the_manager_acl_hides` (404, expected 403), run reference-revision-cfd017f7f shard 6 at revision-8f40f61f0 | The test is out of date: change-revision-1927acc87 made a share on an item its creator can no longer open answer as one that never existed | L12, which wrote change-revision-1927acc87 and also checks the other sharing tests; the XO agrees the test is out of date and it does not hold release 43 | Open. Expected red at revision-9badedea1 too |
| main | `pr_2026_11_16_nas_export_share_acl_tests::the_vector_entitlement_below_an_anchor_is_capped_by_the_share_acl` (None, expected Editor), run reference-revision-efbfa293c shard 9 at revision-8f40f61f0 | Since change-revision-1f561e75a the level below an anchor comes from the list entries a file inherits; the test's entry has ace_flags 0, so none do. It stops at its baseline, so its share-cap checks are not tested | L2, in the same PR as the import red; the XO agrees the test is out of date and it does not hold release 43 | Open. Expected red at revision-9badedea1 too |
| both | `governed_retrieval_reads_still_authorization_gated_both_halves` (shard 9) | Hypothesis, test order: the admin's list call is denied a collection another test file left in the shared database | Optimiser: fresh database per file. The XO wants the result by name either way | Main: CLOSED with a fresh database per file: shard 9 at revision-9badedea1 (49696308959) had 987 passed and 1 failed, the share-list test, where it had 27 failed before. Integration: CLOSED too, shard 9 of 49696252930 passed 988 of 988 (03:26Z). XO closed it 03:13Z |
| integration | API shards 3 and 5: every test passed, then pass 3 asked for `test-short-key-cache`, which integration does not have | Job setup | Optimiser: `tests.yml` asks for it only where the branch has it | CLOSED: full-run/int-skc-a (49700354546) ran pass 3 cleanly on both shards; shard 5 passed 933 of 933 |
| integration | `tail_completed_stream_matches_snapshot` (sampleci-inference, `pr_2026_06_26_f3_bandgate_tail_tests`): 503 `auth_check_unavailable` where 200 was expected, in 49695045522 at revision-faf6ebf6b | Not known. A database or Redis lookup failed and the service failed closed. It passed at revision-8bc28ed0c, and neither the test nor sampleci-inference changed between the two. Not reproduced: 60 repeats of the file at revision-faf6ebf6b, 9 tests each, all passed (49701285629, 02:44Z), so it is rare or needs the rest of the group running | Optimiser until the cause is known, then the XO | CLOSED: passed by name at revision-faf6ebf6b in 50029996208 (26.04, 17 Dec), crates-a. The cause was never found; reopen it on the next 503 |
| both | `api-other` lost its machine on integration while compiling two things at once | Machine | Optimiser: one compiler at a time | CLOSED: one compiler at a time passed api-other in full on integration (49697394166, 03:34Z) and on main (49696347307, 03:24Z) |
| integration | `chat-tests` ended 1 with "All tests passed" (7,082), in 49695045522 | Job setup: the step also writes its log to a folder the runner never made | Optimiser: `run.sh` makes it | CLOSED: rc 0, 7,082 passed, in 50029996208 (26.04, 17 Dec) |
| main | `sample_project-classify-banks` `text_unmapped_marking_fails_closed::a_mapped_marking_keeps_its_own_level`: `Unavailable(OverBudget)` after 323 ms, where `Classified` was expected, in 49696347307 crates-b at revision-9badedea1; again on integration revision-faf6ebf6b, full-surface debug half, 563 ms (run reference-revision-12329fd24, 05:48Z); and in 43's full-surface debug half at revision-5531c558f (49718568399, 06:34Z; 222 of 223 programs green), though its crates-b passed it | Hypothesis, load: the default time budget ran out on a 2-core machine during a batch. Unchanged since change-revision-51baf2c00, and it passed in integration's crates-b at revision-faf6ebf6b | L7 (XO 03:05Z): an explicit budget in the test if load holds | TEST fault (L7, 06:0xZ, measured on node_a pinned to 2 cores, /var/tmp/l7/cb/): the first timed call pays the one-time detector compile (100 ms idle, 600-680 ms under load, budget 300 ms); warm calls never go over (0 of 3,900). Both products warm the detectors before accepting connections. Fix change-revision-58d80b66f (warm-up in the test, budget unchanged). On integration, which lacks change-revision-58d80b66f: red again on 24.04 (49798669465, 565 ms), passed on 26.04 (50029996208). Open until a later run passes it |
| main | `sample_project-crypto` `pr_2026_12_15_s19_2a_kmip_kms_tests::start_is_refused_for_a_certificate_password_or_key_the_server_will_not_take`: the ALLOW case (right password) got `KMIP_AUTH_FAILED` at line 318, in 49696347307 crates-b at revision-9badedea1 | Not known. Only main has change-revision-17de9766c (revision-e7f0d9246), which changed this test and the KMIP sealer; integration's crates-b passed without it | L4, with L10 (change-revision-17de9766c) behind (XO 03:05Z). The cause was change-revision-517b2a1f0's lockout: the test now sets KMS_PASSPHRASE so a wrong password's refusal does not hold back the right one | CLOSED 05:44Z: 43's run reference-revision-aeeed694b (revision-5531c558f) crates-b passed |
| main | `pr_2026_12_07_s132c_run_token_exchange_tests::s132c_the_exchange_refuses_a_dead_run_a_missing_secret_and_an_audless_subject`: "after undoing an inactive owner, the live run exchanges" got 400 `invalid_grant` ([private quotation omitted]), in 49696308959 shard 1 at revision-9badedea1, with a fresh database per file | Hypothesis: change-revision-acd452fb2 (revision-39f122cd0, main only: an owner turned back on gets their agents back paused) changed what undoing an inactive owner does, and this test still expects the run to exchange. It passed on integration, which lacks change-revision-acd452fb2 | L3, with L2 (change-revision-acd452fb2) behind (XO 03:16Z) | Open |
| main | `pr_1703_followup_parked_library_query_audit::parked_at_is_null_filter_covers_every_library_query`: four library queries lack the `parked_at IS NULL` filter (acl.rs:130 from change-revision-1f561e75a; folders.rs:5606 and governance_headers.rs:174 from the SR-G172B fix revision-553dcff26; vector.rs:375 from change-revision-4fc59f333), in 49696308959 shard 8 at revision-9badedea1 | Real: a source check. Each site either needs the filter or an allowlist line saying why parked libraries are visible there. All four came onto main today; integration lacks them | L1, all four sites in one PR; impact by about 03:50Z; possibly a 43 must-have (XO 03:27Z) | Open |
| main | `pr_2026_12_14_zl_deny_absent_equal_work_tests` ×5 (zl_deny_and_absent_do_equal_work_on_every_zero_leak_route: classify 403 CLEARANCE_INSUFFICIENT_FOR_LABEL where 200 is expected; zl_13843_hidden_and_absent_ids_do_equal_work, zl_17444_the_journal_names_no_file_above_the_readers_clearance, zl_residual_share_feed_and_citation_check_do_equal_work, zl_w1_agent_refusals_and_absent_ids_do_equal_work: unequal work, e.g. GET /files/{id}/activity warm A vs L) and `pr_2026_12_14_zl_held_absent_equal_work_tests::zl_held_and_absent_do_equal_work_on_every_content_route` (16 content-route phases unequal), in the release-44 proof run reference-revision-02277df07 shards 8 and 1 at revision-874372d53; green in the revision-3c61bbd56 daily; no test file changed between | Real: code. Cause found by L4: change-revision-017a87128 left the absent-id pad on the old read | L4 fixing; L11 confirms the zl_deny five (XO 18 Dec) |
| main | `pr_2026_08_28_classification_e2e_failure_tests::needs_ocr_is_a_visible_none_state_with_a_would_add_tag`: "needs_ocr falls through to none (the OCR review rule ships disabled)", left review right none, in 50212047398 shard 8 at revision-874372d53; ok in the revision-3c61bbd56 daily | Real: something now turns the OCR review rule on | L12, after its perf PR (XO 18 Dec) |
| main | `pr_2026_11_21_in_product_doc_links_tests::every_in_product_doc_link_resolves_to_a_built_page_and_anchor`: 1 link with no manual page or anchor, frontend/lib/features/files/widgets/page_parts.dart:107, in 50212047398 shard 8 at revision-874372d53 | Real: a doc link | L2, fix change-revision-4a016d8c9 (CLEAN, XO 18 Dec) |
| main | `pr_2026_12_01_vector_guide_check_tests::l_iceberg_collections_are_searched_and_name_the_datalake_table` (H-2, from change-revision-5984ead51), in 50212047398 shard 6 at revision-874372d53 | Real; cured by change-revision-56bc09dd4 at 38305993 (L6 cut gate l6cw-38305993-4 green) | L5; closes when a later full run passes it |
| main | sampleci-inference `s16_1_conversation_run_routing` (rest crates-a), 2 failed: `a_conversation_run_in_a_clean_level_0_chat_goes_to_the_lowest_engine` "routed by the chat's level 0", left 0 right 1, in the proof run reference-revision-5e83f70a5 at revision-874372d53; not red in the revision-3c61bbd56 daily; test file unchanged since revision-9b3164020 | Real: code, between revision-3c61bbd56 and revision-874372d53; level-0 routing | L5 (XO 18 Dec) |
| main | `pr_2026_12_16_chat_reads_level_sweep_tests::tier1_versions_fetch_of_a_file` (api shard 5): harness panic "HARNESS (versions fetch): a chat at level 0 starts on level0-engine" (chat_reads_harness/mod.rs:1205), in 50212047398 at revision-874372d53 | Real; likely the same level-0 routing cause as s16_1 | L5 (XO 18 Dec) |
| main | sample_project-acl `share_cap_guard::every_acl_entries_query_applies_the_share_cap` (rest crates-b and light `check-share-cap-guard`): `sample_project-db/src/queries/files.rs::file_is_narrower_than_its_folder` and `::file_is_narrower_than_file` read acl_entries with no nas_share_cap and no `share-cap: exempt (...)`, in 50212230005 at revision-874372d53 | Real: the functions came in with change-revision-ffbef135e (revision-6ea1945d2) | L3 (XO 18 Dec) |
| main | sample_storage-api `pr_2026_10_31_s1_l2_seal_gz_meta_red_tests::propkey_label_nonschema_a_label_only_name_is_served_nowhere_through_a_catalog_vended_key`: the catalog's LoadTable redaction returned `LabelNamesNoColumn` (403), in 49696308959 at revision-9badedea1; 1,626 passed, 1 failed | Two changes meet: change-revision-444c857c9 (revision-c84b9f2f8, main only, today) added that refusal for a label naming no column; the test (change-revision-59af495f4) expects a schema-less labelled name to be served nowhere, not refused. Out-of-date test or a real change of behaviour | L11, who wrote change-revision-444c857c9 (XO 03:30Z) | Open |
| both | `full-surface-classification-lane` | Machine, not product. Integration (49683345136): the debug half passed in full, 4,437 tests and 0 failed, but the release half got through only 40 of its 218 programs in 3.2 h; no test failed. Main (49696347307): the machine was lost after 94 min | Decided by the XO, 16 Dec 2026 03:52Z, under the Captain's once-a-day order: see [private quotation omitted] below. The step is now `full-surface-debug-half` | Settled; main still has no complete pass today |
| main | `pr_2026_12_15_s19_3a_kmip_switch_routes_tests::lockout_verify_clears_only_the_refusal_recorded_for_the_credential_it_accepted`: `KMIP_UNREACHABLE` ([private quotation omitted]) from the test's own in-process fake server, in 49696308959 shard 3 at revision-9badedea1; 730 passed, 1 failed | Test set-up (L4 read and ran it, XO 04:10Z): the last arm names "localhost", the route pins the first resolved address, Ubuntu resolves localhost to ::1 first, and the fake listens only on 127.0.0.1 | L4: a test fix after the re-point. Until then a baseline line in L4's name, "remove when the fix merges" | Open: stays on this list until the fix merges, baseline or not |
| main | clippy-workspace and clippy-workspace-s3-azure: `duplicated_attributes` (`allow(dead_code)` twice) in `sample_project-crypto` test `pr_2026_12_16_kms_credential_lockout_tests`, in 49696347307 at revision-9badedea1. The 23 gated clippy steps passed | Real, lint | change-revision-8c2402444 (32012289) | CLOSED 06:31Z: 43's run reference-revision-aeeed694b (revision-5531c558f) clippy passed (change-revision-8c2402444) |
| integration | `pr_2026_12_04_s1325_guide_timing_tests::measure_guide_time_with_and_without_holders_under_a_soft_deleted_folder`: "slope 0.0293 us per hidden holder is not under the MDD 0.0278" (5% over), in 49700354546 shard 3 at revision-faf6ebf6b; 727 passed, 1 failed | Hypothesis, load: a timing measurement on a 2-core machine. It passed in the same shard of 49696252930 at the same commit | XO to name an owner (a timing bound in a daily run) | CLOSED: passed by name at revision-faf6ebf6b in 50029806004 (26.04, a fresh database per test file, 17 Dec). It is a timing bound, so it can come back |
| both | `check-anchors`; main also `check-chat-design-citations` | Citations | The release cut | CLOSED on main: green at revision-bad601dd3 (49750699812). Integration still red: 184 at revision-faf6ebf6b (49798669465, 16 Dec 16:2xZ), until it takes main |

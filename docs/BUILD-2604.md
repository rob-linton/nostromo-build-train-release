# The Ubuntu 26.04 build machine

State, 16 Dec 2026 03:32Z: **running and set up, shadow only; every `setup.sh check` line ok after a reboot.** The Captain said yes in the optimiser's session at about 03:06Z (14:06 AEDT).
Instance `i-revision-263203a69`, private IP 192.0.2.243, disk `vol-revision-67145219d`. The optimiser leads.

**Why.** The appliance moves to Ubuntu 26.04 with PostgreSQL 18 before the release candidate of about 9 January. Release 43 stays
on 24.04 with PostgreSQL 16. The order, as the observer and the XO relayed it (16 Dec, 02:34:30Z): [private quotation omitted].

## The machine

| | worker_b today | nostromo-build-2604 |
|---|---|---|
| Size (as built; m7i.24xlarge, 96 processors, 384 GB since 24 Dec 2026, address 198.51.100.14: `docs/STATE-2026-12-12.md`) | c7i.12xlarge, 48 cores, 92 GB | the same |
| System | 24.04.5, PostgreSQL 16, Redis 7.0 | 26.04, PostgreSQL 18.7, Redis 8.0 |
| Other 24.04 machines | node_d buildnode_a (VM 9300, lent to the lanes) | The fleet box, node_a and node_b-1 are already on 26.04.1 (read 03:07Z); node_b-2 did not answer |
| Disk | 8 TB, 2.6 TB used | 4 TB, the same speed, encrypted |
| Access | ssh only | the same security group and key, no AWS role |
| `builder` | has passwordless sudo | no sudo: no test row uses it |
| List price | about $67 a day plus $36 disk | about $67 a day plus $23 disk |

## Bringing it up (`train/host/build-2604/`)

1. `bash launch.sh` checks everything, prints the launch and the price, and asks AWS for a dry run. It starts nothing. `--go` starts the machine.
2. `bash bring.sh <instance-id>` pins the host key from the console, sends the product's source by git push, and runs `setup.sh`.
3. `setup.sh check` prints one `CHECK` line for each part and fails if any is wrong. Every script can be run again safely.

Every download is pinned: rustup, cargo-nextest, cargo-deny, cargo-audit (added 20 Dec: the machine was first built without it, so the nightly security row read NO DATA on its two audit steps), Node and promtool by checksum, Flutter by commit. Still unpinned: the engine files that
`flutter precache` fetches, which Flutter picks by its own commit. A manual step found during bring-up goes into `setup.sh` the same day.

Not covered yet, added in the order rows use them. A row that needs one is counted [private quotation omitted], never as a difference on 26.04: the Azurite stand-in and its certificates, `~/opt/buildcheck`,
`osv-scanner`, the Azure and AWS command lines, the second disk PostgreSQL (`l6-pg2`), the check arm's files, and the pinned KMS package.

## Rules until the swap (the XO, 16 Dec)

- **Shadow only.** It runs the same commits as worker_b. No signer, launcher, ledger or slot picker takes a result from it.
- **Never copy a `target` folder or compile cache from 24.04 to 26.04.** Cargo does not notice the change, and a program built on 26.04 will
  not start on 24.04. A package for release 43 is built on 24.04 only.
- **Compare by test name.** A test that fails only on 26.04 goes to the XO for lane 11's list, or it is a fault in this set-up.
- **Swap when all three hold:** 43 is published; every difference has an owner; the signer and launcher take its rows by the normal route.
  Ask the XO first. Then worker_b is stopped, never deleted, and kept until the checkpoint of 4 January.
- The API tests on PostgreSQL 18 are the first shadow run, because nothing has proven them there.
- Ten slots to start. More only on a measured memory peak (observer, 16 Dec).
- Nothing for this runs on worker_b.

## Shadow runs

- 16 Dec 2026, 04:12Z: the sample_project-api tests at main revision-e8c33d0e2 (`shadow-api.sh`), against GitHub run reference-revision-b5123f491 (24.04, PostgreSQL 16,
  the same commit). Restarted at 04:27Z with the 10 shards side by side: run one file at a time, the suite used one of 48 cores.
- Result (06:22Z): 13,836 passed, 2 failed, in 1 h 55 min on one machine (GitHub: 10 machines, up to 105 min). Compared by test name with
  GitHub's 24.04 run, the same 11,019 tests ran on both: 10,990 ok, 27 ignored, 2 failed on each. Two results differ:
  - `pr_2026_12_15_s19_3a_kmip_switch_routes_tests::lockout_verify_clears_only_the_refusal_recorded_for_the_credential_it_accepted`
    FAILS on 24.04 and passes on 26.04 (L4: localhost resolves to ::1 first on 24.04, while the fake listens on 127.0.0.1).
  - `pr_2026_12_04_s1325_guide_timing_tests::measure_guide_time_with_and_without_holders_under_a_soft_deleted_folder` passes on 24.04
    and FAILS on 26.04: slope 0.9313 us per hidden holder against an MDD of 0.0499 (diff p50 18.6 ms at 20,000 holders). Re-run alone
    on the idle machine to separate load from PostgreSQL 18: it PASSED 3 of 3 alone (06:28-06:51Z), slope at 20,000 holders
    0.0528, 0.0092 and 0.0006 us per holder (handler clock), against 0.9313 with ten shards at once. Load, not PostgreSQL 18.
  - The W1 tripwire fails the same way on both (change-revision-390df9721's `chat_on_runner`): a product red, not a system difference.

## Before the swap (the observer's ruling, 16 Dec 2026 17:45 AEDT, through the XO)

1. The guide-timing test alone, 3 tries (load or PostgreSQL 18), and L7's window measurement (hide the folder, time the call every
   10 s until it is fast, with n_dead_tup, last_autovacuum and the gram table's reloptions), run by the optimiser from L7's script.
2. The other row kinds, by hand, at a head worker_b ran them for, compared by test name: frontend and chat (pub get, analyze, unit),
   sampleci-ctl, iceberg, the package build, and the gates test-addon-offline-install `--suite resolute`, test-frontdoor-tls12-toggle and
   test-frontdoor-tls-offer. build-2604 has what they need: `unshare -Ur true` returns 0, OpenSSL 3.5.5, /usr/sbin/nginx, no sudo used.
   Runner: `rk-run.sh` / `rk-all.sh` (step lines from rr/launch/<tag>.json), logs in ~builder/rk/<tag>/run.log.
   First reading (07:27Z, 16 Dec; rows at revision-e579a6f7e, revision-61ae0b0b8, revision-e98980cd4; still running): rustfmt, flutter-analyze, chat analyze,
   sampleci-ctl-lib, i18n, the package target-dir test and check-config-key-registry pass as on worker_b. frontend-unit fails the same
   test as worker_b's row did (pound_literal_test.dart, a red at that PR head). The other differences are my hand runner lacking
   L6's slot setting, not 26.04: sampleci-ctl-bins needs SAMPLECI_CTL_PG_TEST_URL (2 PREREQUISITE MISSING), the governance battery is
   BLOCKED without SAMPLECI_BATTERY_DB, and sample_project-api[embedded-frontend] needs L6's folded-program translation ([private quotation omitted]). So Thursday's ten heads run with L6's slot prelude, not bare step lines. One
   26.04 finding to own: test-addon-offline-install `--suite resolute` FAILS N2: the bundle's offline install stops at
   "dpkg: error processing package passwd (--configure): old passwd package postinst maintainer script subprocess failed"
   (worker_b runs only the noble suite). It reproduces at main's tip revision-816c90bd3, which has change-revision-07d7a89a2 (ADDON-RC=2, 07:30Z), so it is not
   an old copy of the test. L5 (07:4xZ, reproduced on the fleet box): a TEST-RECIPE defect, not the bundle. The bundle upgrades passwd
   to the archive's version, whose postinst requires the shadow group at gid 42, but the test's base recipe
   (test-addon-offline-install.sh:163) sets every gid to 0. L5's fix, change-revision-34831f84c at revision-f7060c5af (recipe 5, a groupadd shim for the true gid),
   PASSES on build-2604: N1-N5, rc 0, 08:27Z 16 Dec. The 26.04 bundle is now named sampleci-ocr-offline_<v>_<arch>.tar.gz.
   The frontdoor TLS pair passes on 26.04 (tls12-toggle rc 0, tls-offer rc 0).
   Final step-by-step comparison (07:50Z, all three rows ended; 27 step labels): 20 SAME exit code on both machines (rustfmt, the
   analyzers, the six i18n steps, the named API, crypto, Iceberg and sample_storage tests, chat-named-tests, frontend-unit red on both,
   the package target-dir and config-key gates). 7 DIFF, none from 26.04: sampleci-ctl-lib and sampleci-ctl-bins (the same 2 PREREQUISITE
   MISSING tests: SAMPLECI_CTL_PG_TEST_URL, and euid 0 for chown, which the slot provides), the governance battery (no SAMPLECI_BATTERY_DB),
   embedded-frontend (the folded-program translation), the resolute offline install (L5's test recipe), and the two frontdoor TLS
   gates (green on 26.04; worker_b does not run them). Data: the optimiser scratchpad rk/i2.txt and rk/b26.txt.
   L7's window probe (proof 1, 08:01-08:25Z, 7053891601, PostgreSQL 18.7). Quiet: slope 0.8865 us/holder before the first autovacuum,
   then 0.0001, 0.0168, -0.0251 (fast from 31 s). Busy (load 97 on 48 cores): 0.2593 before the autovacuum, then +-0.28 noise with
   n_dead_tup 0 (fast from 608 s). The slow window ends at the first autovacuum; the busy run's later points are timing noise.
   Logs in /var/tmp/xo-handoff/l7win/. L7 agreed (08:3xZ): the window closes at the first autovacuum, 31 s quiet and 77 s at load 97;
   the later points are load noise above the probe's 0.1 threshold.
   change-revision-e6586d34a (L7's fix: the test waits for the gram table's autovacuum), at revision-2b9f4ffec on build-2604, the guide-timing test alone:
   4 of 4 PASS, 3 quiet (residual 0.0132, 0.0046, 0.0104 us/holder; autovacuum at 44, 33, 45 s) and 1 at load 61-97 (0.0116; 30 s;
   3,047 s against about 700 s quiet). Ceiling 2.0. change-revision-e6586d34a merged at revision-3156a422f at 10:06Z; the last two busy tries were stopped.
   The 10-shard failure of 16 Dec is closed by change-revision-e6586d34a. The first attempt printed NO EXE: cargo 1.94 prints the test program's path
   relative to backend/, and the probe matched only an absolute path (one-line fix, L7 agreed).
3. The signer proof: no live launcher or signer change before the swap. L6 gives the step commands for ten recent merged heads, the
   optimiser runs them on build-2604, L9 reads those logs with a COPY of the signer and compares each verdict with the live verdict
   worker_b's rows got. Ten of ten the same, any difference explained by name. Thursday, after 43. The live host entry is made once,
   at the swap. Swap target: Friday 18 Dec.

## What differs on 26.04

- `ls`, `date`, `mkdir` and `sudo` are Rust rewrites. Lock with `flock`, never with `mkdir`.
- PostgreSQL 18 turns data checksums on. Ubuntu 26.04 has no PostgreSQL 16, and we don't add the site that does.
- There is no `python3.12`; it is 3.14.
- `/tmp` is in memory by default (half the RAM, 47 GB here). `setup.sh` masks `tmp.mount`; `bring.sh` reboots once so it takes effect (16 Dec).
- When `builder`'s last login ends, logind deletes its files in `/dev/shm`, the in-memory PostgreSQL's data among them. `setup.sh` turns
  linger on, as worker_b has it (16 Dec: the server lost its data at the first logout).
- `sudo -E` is ignored with only a warning; name the variable with `sudo --preserve-env=NAME` (lane 11).
- PostgreSQL's JIT is a separate package, `postgresql-18-jit`. `setup.sh` names it, because worker_b's PostgreSQL 16 has JIT built in.
- A script that writes to `/etc/postgresql/16` does nothing on 18 and says nothing (lane 11: point-in-time backup was silently off that way).
- Already on 26.04: node_a (main's tip checks, PostgreSQL 18.7), and every GitHub full run of 16 Dec before revision-be163dbe5. On GitHub the API tests
  used PostgreSQL 16 in a container, so they are not yet proven on 18.

## Passwordless sudo for builder (17 Dec 2026 13:18Z)

The ten-heads proof's row `l6gv16952-revision-f8ece96bf-o` failed `T:test-kms-egress-enforced` rc 2 on build-2604: "COULD NOT LOOK: needs
passwordless sudo to start system units". On worker_b `sudo -n -l` shows builder `(ALL) NOPASSWD: ALL`; build-2604 had none. A
host-setup difference, not 26.04. The Captain authorised the fix in the optimiser session ([private quotation omitted], about 00:1x
AEDT 17 Dec). Done through the `ubuntu` account: `/etc/sudoers.d/90-builder-nopasswd` (`builder ALL=(ALL) NOPASSWD: ALL`, 0440,
`visudo -c` clean, sha256 revision-8663e0f1f...2838). Undo: `sudo rm /etc/sudoers.d/90-builder-nopasswd`. The row is re-run alone.

## The cutover (17 Dec 2026 13:39:45Z = 00:39:45 AEDT)

On the Captain's [private quotation omitted] (43 checked 12:52:26Z). Lane 6 switched at 13:39:45Z: the
launcher's `env-worker_b.sh` and `rr/ssh-interim.sh` worker_b case now reach build-2604 (198.51.100.4), so the train's state scan,
reaper, disk janitor and picker read it under the name `worker_b` with no code change (`trainlib.HOSTS` untouched: the kept slot
names are worker_b's, `0 1 2 2j 2k 3 4 5 6 7 l m n o t u v`, 17; `2c 2g w` retired). `bh.sh worker_b` still reaches the OLD box.
Lane 9's signer credits build-2604 rows (probe `l4q17134-revision-da1fe0a27-v`, rc 0, credited green). The ten-heads proof was stopped at
13:35:55Z after 24 of 68 rows (logs in build-2604 `~/proof10/detached/`): no 26.04 product difference; the differences were
builder's sudo (fixed), the SoftHSM path test at an old head (fixed on main by change-revision-52987ddb4) and a missing proof input.
Still on the OLD box, draining: the 24.04 twin rows, lcpl, lcpm; they show 'lost' in the rows DB after 30 min, which is expected.
Arms still bind only on worker_b until lane 9 confirms an arm bound from build-2604. Then worker_b is STOPPED (never terminated),
kept until 4 January, under the Captain's advance authorisation.

## Disk PostgreSQL and the KMIP test server (17 Dec 2026 ~13:5xZ)

The XO's gap after the cutover: KMIP and DB-path rows read NO DATA on build-2604. Now set up as on worker_b, as builder:
- **Disk PostgreSQL on 127.0.0.2** (the rows' fallback when the RAM PG is off): `/example/review/l6-pg2/data`, socket dir `l6-pg2/sock`,
  worker_b's `pg_hba.conf` and `postgresql.auto.conf` (max_connections 300; fsync, synchronous_commit, full_page_writes off).
  PostgreSQL **18.7**, the 26.04 distro's, as the RAM PG on 127.0.0.12 (worker_b ran 16). Started at boot by builder's `@reboot`
  crontab line. Script: build-2604 `~/bring/pg2-2604.sh`.
- **KMIP test server**: main's `scripts/kmip-test-server/start.sh` `fetch`, `start`, `check` (Cosmian 5.30.0 FIPS, pinned sha256s),
  user unit `sampleci-kmip-test`, 127.0.0.1:5696, PKI in `~/.sampleci-kmip-test/pki`; check OK, a client from another CA refused.

## uutils `timeout` (17 Dec 2026 ~14:17Z, lane 6)

26.04's `timeout` is uutils coreutils 0.10.0. It passes an inherited ignored HUP or INT on to its child (GNU 9.4 resets them), so
every row step on build-2604 ran with INT and HUP ignored, and `test-gate-verdict-lines`' INT and HUP arms went red there. Lane 6's
fix in `rr/detached-rr.py` (`L6_GNUT` prefix; rr/CHANGES; backup `.bak-l6-gnut-20261216T141649Z`): on a host with
`/usr/bin/gnutimeout` and a non-GNU `timeout`, the row's outer timeout runs GNU's through `~/review_lane/gnut/timeout`; row steps
still see the host's own uutils `timeout`. Proof: launch 5228 `l6b26rv`, checks=28 failed=0. A 26.04 difference that customers'
hosts share: whether product scripts that call `timeout` need the same care is for the 26.04 differences list.

## The old worker_b stopped (16 Dec 2026 17:20:05Z = 04:20:05 AEDT 17 Dec)

**DELETED 24 Dec 2026** on the Captain's word (/blockers about 15:48 AEDT, [private quotation omitted]): instance `i-revision-515f23c98` terminated 04:50:34Z, disk
`vol-revision-e079a16df` gone 04:51Z, its old row logs with it. The rest of this section is the record.
Its Elastic IP 198.51.100.14 is still allocated, attached to nothing. `/var/tmp/lane-fleet/bh.sh worker_b` can never work again.

`i-revision-515f23c98` (198.51.100.14, c7i.12xlarge) stopped, not terminated; kept until 4 January (the Captain's /blockers of 16 Dec
15:35 AEDT and his "authorised in advance" of 17 Dec ~00:4x AEDT). Before the stop: every row there had ended (the 24.04 twins
`l6b24c1-revision-6deb5a818-w` and `l6b24c2-revision-6deb5a818-l` and five others recorded from the old box into state.db through evlog's own
`fold_row`, with a `row.backfill` event each); arms moved to build-2604 at 14:06:04Z; the 24.04 twins and arms-as-gate-rows run on
node_d-buildnode_a until 4 January; lane 9's signer stopped reading the old box at 17:18:50Z (signer .98, signer-only flag
`/var/tmp/lane-nine/SIGNER-SKIP-worker_b-oldbox`; copy proof over 15 open PRs, 0 moves).
**Never write `HOST-STOPPED-worker_b`:** `trainlib.host_stopped('worker_b')` is read by evlog, disk_janitor, watchdog, guest
intake, guest_gate and slot-mover, and the train's `worker_b` is build-2604; the flag would blind the train to its live host.
`/var/tmp/lane-fleet/bh.sh worker_b` reaches the stopped old box and now fails; the train's route is `rr/bh-train.sh`.

## The amd64v3 apt variant (found 17 Dec 2026, by L6)

build-2604 carries `APT::Architecture-Variants "amd64v3"` in `/etc/apt/apt.conf.d/99enable-amd64v3` and `90arch-variant`
(dated 11 Dec, from the source image, not a package). Its gcc is the v3 variant, so C dependencies compile at x86-64-v3,
and offline bundles fetched there are amd64v3 .debs: 26.04 sampleci binaries built there die on CPUs below v3. **Kept on
purpose** (the optimiser, 17 Dec): the fix goes in the product (L11: a forced baseline `-march`, a baseline-only fetch, and
a test that checks the built binaries' ISA level), and that test runs here, where it fails without the fix.

## Memory: the second OOM and the rustc-sem change (16 Dec 2026)

Two OOM events in one night, 14:32Z and 20:32:15-35Z (`oom_kill` 9 since boot at 20:44:27Z). At 20:32Z the kernel's task
dump held about eight rustc at about 8.5 GB each (≈69 GB, sample_project_api-sized) and postgres about 13.6 GB, on 92 GB with
no swap. rustc-sem (`~/locks/rustc-sem.sh`, N=24, MIN_GB=24) checks free memory at admission only, and a heavy rustc grows
about 9 GB after it. Killed first, because user services carry `oom_score_adj` 200: the KMIP test server, builder's dbus and
`systemd --user` (all came back by themselves), then one rustc (row `l1nx17160-revision-fbd854c6e`, a superseded head, already re-placed at revision-e8f0a3d5e; the optimiser first named `l6r26c1-revision-87ace8224-26f` from a grep that matched a passing test's name, wrong).
**Ruled by the observer, installed by L6 at 20:45:59Z** (sha256 revision-40ceccfb4...7253, bak `~/locks/rustc-sem.sh.bak-l6-20261216T204559Z`; the brake is `echo 24 > ~/locks/rustc-sem.min`, read on every gate check): (1) the wrapper writes 500 to `/proc/self/oom_score_adj` before exec rustc, so
an OOM kills a rustc (one re-runnable red row), not a service; (2) MIN_GB 24 to 34 on build-2604. Brake: picker slot-wait
p90 over 10 min at two checks puts MIN_GB back to 24 at once. Before: oom_kill 9 (2 events), slot wait median and p90 0;
the optimiser reports the 24-hour after. A row red in the kill window is read as OOM until re-run.

## VOID since 24 Dec 2026: starting the old worker_b again on a 26.04 stall

**This machine no longer exists.** If build-2604 fails there is no fallback: tell the observer, the XO and the Captain at once. A replacement is his
decision (`docs/SETUP-FROM-SCRATCH.md` builds one). The text below is the record only.

**Authority:** the Captain, /blockers in the observer's terminal, 08:45:28 AEDT 17 Dec 2026, [private quotation omitted]:
the optimiser may START `i-revision-515f23c98` when the train is stalled on build-2604, tells him the minute, and stops it
again as soon as build-2604 is healthy. Start and stop only: never terminate, never resize, no other machine.
**Cost:** $2.7972 an hour on demand in Sydney (AWS price list, APS2-BoxUsage:c7i.12xlarge), about $2,042 for a 730-hour month.

**A stall** means build-2604 cannot run rows and the observer and L6 cannot bring it back within 30 minutes: ssh to it fails,
or rows wait at the picker with free slots and every new row there dies at set-up. A slow train, or a red, is not a stall.

**Bring it back as a SWAP, never as a second "worker_b"** (the train has one name, `worker_b`, for one host):
1. Send the observer and the XO the minute. `aws ec2 start-instances --region ap-southeast-2 --instance-ids i-revision-515f23c98`,
   then `aws ec2 wait instance-running`. Its Elastic IP `198.51.100.14` stays, so `/var/tmp/lane-fleet/bh.sh worker_b run uptime` reaches it.
2. L6 reverses the cutover: `/var/tmp/l6-cutover-2604/undo.sh A` restores `rr/ssh-interim.sh` and the other phase-A files from
   their `.bak-cut2604-A-20261216T133945Z` copies; L6 points `rr/bh-train.sh` and the arms back too. The train's `worker_b` is then the old box.
3. L9 removes `/var/tmp/lane-nine/SIGNER-SKIP-worker_b-oldbox`, after a dry read. **Never write `HOST-STOPPED-worker_b`**, for either host.
4. Tell the Captain the minute it started.

**Stop it again** when build-2604 is healthy: L6 re-runs its cutover (`go.sh`), L9 sets the signer skip, the old box drains (no live row:
the evlog backfill for rows that end there, as on 16 Dec), then `aws ec2 stop-instances` and read back `stopped`. Tell the Captain the minute.

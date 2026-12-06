# Current architecture of the build train, as it runs on Sunday 6 December 2026 (AEDT)

Read-only research. Everything below was read from the live scripts, unit definitions, process table and state files on
the fleet box between about 10:00 and 10:45 AEDT on 6 Dec 2026 (23:00 to 23:45Z on 5 Dec), and from the product repo at
`origin/main` = `revision-43602a761`. The live scripts are edited in place several times a day (the signer was last changed at
09:42 AEDT on 6 Dec), so line numbers are those of each file as read at that time.

**Labels.**
- "confirmed" = I read the cited line or ran the cited read-only command myself.
- "confirmed (sub-read)" = read by one of two delegated readers, which returned the path, line and quote. I did not
  re-open those lines. One reader covered the signer; the other covered the tracked documents and scripts on
  `origin/main`.
- "hypothesis" = inferred, not read.

People are named by role only.

**Citation legend** (every citation is `[<file>:<line>]`):

| Short form | Full path |
|---|---|
| `RR/` | `/var/tmp/example-lane/rr/` (lane L6's live train directory, about 24,000 files) |
| `STAGE89/` | `/var/tmp/lane-nine/` (lane L9's live signer and union directory); `S` = `STAGE89/autosign-l9.py` |
| `UN/` | `/var/tmp/lane-nine/union/` (union state: one status file per merged tree) |
| `HA/` | `/var/tmp/example-lane/arm_worker/` (check-arm results) |
| `LANE_SIX/` | `/tmp/lane_six/` (launcher helpers, loop output) |
| `UNITS/` | `/example/review/.config/systemd/user/` |
| `SD:` | the product repo `/example/review/src/sample_project`, read with `git show origin/main:<path>` |
| `HBH` | `SD:.claude/skills/BuildTrain/HotBuildHosts.md` |
| `BT/` | `SD:scripts/buildtrain/`; `RUN` = `BT/services/OBSERVER-RUNBOOK.md` |
| `WCR` | `SD:.claude/skills/CICD/WhereChecksRun.md` |
| `MP` | `/example/review/src/example-observer/MASTER_PLAN.md` (the fleet's plan in flight) |
| `live:` | output of a read-only command run during this research (command given) |

**Terms used.** Fleet box = the one shared Linux machine (12 cores) that runs every agent session and every train control
loop. Build hosts = worker_a and worker_b, the two EC2 machines that run rows. Row = one detached job in one slot on a
build host. Tag = a row's name, `<stem>-<head8>-<slot>`. Head = the 40-hex commit at the tip of a pull request (PR).
Arm = a per-head run of the repo's script gates on a build host with cargo stubbed out.

## 1. What are the components and where do they live?

### Takeaway
The live train is the third of three generations in the repo: about twelve bash and Python polling loops on the fleet
box, split between two owner lanes (L6: merging, slots, covers; L9: signing, unions), that drive 43 usable slots on two
96-core build hosts over ssh and merge through the GitHub CLI. The scripts that run are untracked files under `/var/tmp`
that are edited in place; the tracked copies in `scripts/buildtrain/` are an older, unrun port.

### Cited Findings

**Three generations.**
- The repo's skill names two runners in the tree, an older `scripts/build_train.py` (one owner lane builds the union of
  registered branches under one cargo lock) and "train2", a daemon; the slot-row tools are a third set — confirmed,
  [SD:.claude/skills/BuildTrain/SKILL.md, "In plain English"] `**train2** (S8.9, November 2026) is **disabled since 28
  Nov**` and ["The build-train tools"] `The slot rows, check arm, picker, re-queue, grading, merge and offload tools
  are tracked in scripts/buildtrain/`.
- The live row launcher still executes `scripts/build_train.py remote-run` unchanged for queueing, lock, disk guard and
  worktree; only the ssh session is replaced — confirmed, [RR/detached-rr.py:2-9] `It runs scripts/build_train.py
  unchanged (same queue, same lock, same disk guard, same worktree guard, same REMOTE-RUN START/END receipts)` and
  [RR/detached-rr.py:123-125].
- The live scripts have drifted far from their tracked copies: live `RR/slotpick.sh` is 29,094 bytes against 7,575 for
  `BT/rr/slotpick.sh`; live `RR/automerge.sh` is 13,536 against 6,704 — confirmed, [live: `ls -la` in RR; `git ls-tree
  -r -l origin/main -- scripts/buildtrain`]. The tracked port says of itself `draft, tweaking continues ... The scripts
  were not run during the port (only bash -n / py_compile)` — confirmed (sub-read), [BT/MANIFEST.md:1,5]. The plan says
  the service units run `the LIVE /var/tmp scripts, not the unrun scripts/buildtrain ports` — confirmed, [MP:155].
- Not tracked at all: `automerge-loop2.sh`, `slot-mover.py`, `autocover-loop.sh`, `rampg-avoid-sync.sh`, `l6cap.sh`,
  `guest-intake.py`, `autosign-timer.sh`, `launch-missing.sh`, `amrun.sh`, `union-prune-loop.sh`, `qedit.py`,
  `queue-X-coversplit.sh`, the chat launchers — confirmed (sub-read), [reader's Gaps list against `git ls-tree`].
- The live signer `S` (2,096 lines, 179,199 bytes, modified 09:42 AEDT 6 Dec) sits beside about 130
  `autosign-l9.py.bak-*` copies dated 2 to 6 Dec, each a prior in-place edit — confirmed, [live: `ls -la STAGE89`].

**Component table.** Period = the loop's sleep between rounds; a round's own run time is extra.

| # | Component (owner) | Script | Runs as (6 Dec) | Period / cap | Reads | Writes | Citation |
|---|---|---|---|---|---|---|---|
| 1 | Main merge loop (L6) | `RR/automerge-loop2.sh` → `RR/automerge.sh <PR> <head40> main` per queue line | transient unit `l6-automerge-loop2` | 60 s; exits 5 after 6,900 s | `RR/automerge-queue.txt`, hold files, `UN/<tree>`, `gated-ok/<head>`, GitHub | `RR/automerge.log`, `automerge-merged.txt`, `automerge-stopped.txt`, `UN/chain-skip-main.txt`, `UN/inorder-wait-main.txt`, `main-tips-verified.txt` | [RR/automerge-loop2.sh:7-9,46-47] |
| 2 | Main tip guard (L6) | `RR/main-tip-guard.sh`, first call in every round of #1 | inside #1 | per round | `git ls-remote` main, `automerge.log` | `RR/HOLD-MAIN` (FOREIGN-TIP), `main-tips-verified.txt`, `main-tip-guard.state` | [RR/automerge-loop2.sh:12-14], [RR/main-tip-guard.sh:1-9] |
| 3 | Signer timer (L9) | `STAGE89/autosign-timer.sh` → `autosign-l9.py --sign --queue <every ready PR>`, then `prune-int-queue.sh`, `launch-missing.sh 8`, then starts #4 | background shell in the harness cgroup | nominal 600 s; measured 23 to 40 min | GitHub, row logs on hosts (one ssh per host per pass), `HA/` results | `gated-ok/<head40>` receipts, both queue files (through `qedit.py`), `autosign-timer.log`, `skip-cache.json` | [STAGE89/autosign-timer.sh:8-19] |
| 4 | Integration merge runner "amrun" (L9) | `STAGE89/amrun.sh` → `RR/automerge-loop-l9.sh` → `RR/automerge-l9.sh` | started by #3 with `setsid nohup`; not running at 10:1x | 120 s rounds; loop exits 0 after one merge, 5 after 6,900 s, 2 on STOP | `RR/automerge-queue-int.txt` | `STAGE89/amrun.log`, `STAGE89/AMRUN-STOPPED`, `RR/automerge-l9.log`, `UN/chain-skip.txt`, `UN/inorder-wait.txt` | [STAGE89/amrun.sh:1-12], [RR/automerge-loop-l9.sh:5-8,35] |
| 5 | Union prune loop (L9) | `STAGE89/union-prune-loop.sh` → `union-chain.sh` (integration), `union-chain.sh` (main), `union-prune.sh` | background shell in the harness cgroup | 120 s | branch tips (`git ls-remote`), md5 of both queue files, `UN/chain-*.txt` | `UN/chain-integration.txt`, `UN/chain-main.txt`, `UN/<tree>` status, `UN/prune-loop.log`, `UN/prune.log` | [STAGE89/union-prune-loop.sh, the `while :` loop ending `sleep 120`] |
| 6 | Union chain (L9) | `STAGE89/union-chain.sh` | called by #5 under `timeout 900` | on a tip or queue change, or a stuck row | a queue snapshot, `gated-ok/`, `RR/chain-order.txt`, `UN/chain-skip*.txt`, the open-PR list | sim commits, `UN/chain-*.txt`; launches union rows | [STAGE89/union-chain.sh:1-13,20-26] |
| 7 | Union check / status (L9) | `STAGE89/union-check.sh`, `STAGE89/union-status.sh`, row script `RR/queue-X-l9union.sh` | called by #1, #2, #4, #6 | per need | changed files of both merge sides | `UN/<tree>` = `PENDING <tag> …` / `PASS` / `FAIL` / `HOLD` / `CANCELLED` | [STAGE89/union-check.sh:1-6,131], [STAGE89/union-status.sh:1-3] |
| 8 | Autocover (L6) | `RR/autocover-loop.sh` → `timeout 600 bash RR/autocover.sh` | transient unit `l6-autocover` (Restart=always) | 60 s after each pass | new arm results in `HA/`, PR heads, open-PR list | cover rows (`queue-X-coversplit.sh`), `RR/launch/.autocover-{wait,held}-*`, `RR/autocover.log` | [RR/autocover-loop.sh:4], [RR/autocover.sh:1-8] |
| 9 | Slot picker (L9 wrote it; L6 edits it) | `RR/slotpick.sh`, reached through `RR/slotdefault.sh` sourced by every `queue-X-*.sh` | called per launch and per poll | callers poll every 30 or 60 s | each slot's lock file and host load over ssh; `RR/LOAD-HOLD`, `SLOTPICK-AVOID*`, `SLOT-EXCLUSIVE`, `TL-CAP` | `RR/slotpick-recent.txt` (the pick ledger) | [RR/slotpick.sh:1-22,153,264] |
| 10 | Slot mover (L6) | `RR/slot-mover.py` | transient unit `l6-slot-mover` (Restart=always) | 60 s; exits 5 after 115 min | `RR/launch/<tag>.json`, row logs over ssh, PR heads | relaunches through `move-queued.sh`, cancels stale rows, `RR/move-inflight/`, `RR/move-lost/` | [RR/slot-mover.py:1-16,320-327,762-767] |
| 11 | Yield governor (L6) | `RR/yield-governor.sh` | transient unit `l6-yield-governor` (Restart=no) | 5 s tick; 120 s cover window + 180 s open window | `RR/launch/.autocover-wait-*` | renames them to `.autocover-paused-*` and back | [RR/yield-governor.sh:2-13,22-26] |
| 12 | RAM-disk PostgreSQL avoid sync (L6) | `RR/rampg-avoid-sync.sh` | transient unit `l6-rampg-avoid-sync` (Restart=no) | 30 s | `~/review_lane/raw/rampg/AVOID` on each host | `RR/SLOTPICK-AVOID-DB.d/rampg-<host>` | [RR/rampg-avoid-sync.sh:2-17] |
| 13 | Guest intake (L6) | `RR/guest-intake.py` | transient unit `l6-guest-intake` (Restart=no): `while :; do timeout 900 python3 …; sleep 120; done` | 120 s | open PRs by listed guests, `RR/GUESTS`, `GUEST-CAPS`, signer skip-cache | `RR/guest-state/verdict/<PR>.json`; arms and gate rows for guests | [RR/guest-intake.py:2-13], [live: `systemctl --user show l6-guest-intake`] |
| 14 | Guest verdict comments (L9) | `STAGE89/ca2/train-verdict.py` | transient timer `l9-ca2-verdict.timer` | 300 s (`OnUnitActiveSec=5min`) | `guest-state/verdict/` | PR comments and a `sampleci-train` commit status, `STAGE89/ca2/pass.log` | [live: `systemctl --user cat l9-ca2-verdict.timer`] |
| 15 | Queue editor (L9) | `STAGE89/qedit.py` | called by #1, #3, #4 and by hand | per write | queue file | the queue file, by lock + temp file + rename, with a result check | [STAGE89/qedit.py:2-17] |
| 16 | Row launcher | `RR/slot<X>-q.sh` function `q()`, `RR/detached-rr.py`, `SD:scripts/build_train.py remote-run`, `SD:scripts/build-vm-queue.sh` on the host | one per row | – | launch environment | `RR/launch/<tag>.json`, `RR/<tag>.launch.out`, host log `~/review_lane/detached/<tag>.log` | [RR/detached-rr.py:59-66,91-102] |
| 17 | Check arm | `RR/arm-par.sh` → `HA/hostselchain-par.sh` → `remote-arm-par.sh` on the host | started by lanes, as transient units `l6-arm-*` or session waiters | one per PR head | PR head, `scripts/local-gates.tsv` at that head | `HA/run-<PR>-par.log`, `HA/l6-<PR>-res-<host>-par.json` | [RR/arm-par.sh:1-8], [HA/hostselchain-par.sh:2,35-36] |
| 18 | Lane row launchers | `LANE_SIX/postcut-rows-<N>.sh` and `RR/queue-X-*.sh` | one transient unit per launcher: 92 active at 10:09 AEDT | each waits up to 480 × 30 s for a slot | PR head, picker | rows | [LANE_SIX/postcut-rows-343.sh:5-31], [live: `systemctl --user list-units 'l6-postcut-rows-*' --state=active`] |
| 19 | Build ssh agent (L9) | `ssh-agent -a /run/user/1000/nostromo-build.agent`, loaded by `/var/tmp/lane-fleet/build-agent-up.sh` | a process in the harness cgroup | – | key from the cloud secret store | the agent socket every loop's ssh uses | [live: `ps` cgroup column, pid 3971071], [/var/tmp/lane-fleet/bh.sh:23-30] |
| 20 | Host access helpers | `/var/tmp/lane-fleet/bh.sh <host> run`, `RR/ssh-interim.sh`, `RR/poll-detached.sh`, `RR/ec2-cancel-queued.sh`, `RR/ec2-stop-started.sh` | called everywhere | – | – | – | [RR/ssh-interim.sh:2-7], [RR/poll-detached.sh:2-7] |

**Control files (operator-visible switches).**

| File | Meaning | State at 10:1x AEDT 6 Dec | Citation |
|---|---|---|---|
| `RR/HOLD-ALL`, `RR/HOLD-MAIN`, `RR/HOLD-INTEGRATION` | stop every merge / main merges / integration merges | none present | [RR/automerge.sh:19-21], [live: `ls`] |
| any label containing "hold" (`hold`, `train-hold`) | the merge step refuses the PR; the chain leaves it out | – | [RR/automerge.sh:29-30], [STAGE89/union-chain.sh:114,126] |
| `RR/HOLD-<PR>.txt` | NOT a merge hold; the signer only uses it to skip grading PRs older than 7 days | 6 present | [RUN:115] `rr/HOLD-<PR>.txt ... is NOT a merge hold` (sub-read); [S:1775] (sub-read) |
| `RR/automerge-queue.txt`, `RR/automerge-queue-int.txt` | merge queues, one line `<PR> <head40> <target>`; line order = merge order | 3 lines, 2 lines | [RR/automerge-loop2.sh:19], [live: `cat`] |
| `RR/chain-order.txt` | pairs `A B`: PR A must merge before PR B | 236 lines | [RR/automerge.sh:33-36] |
| `RR/PRIO-PRS.txt` | priority list, first field a PR number; decides the slot-queue tier | 74 data lines | [RR/slot_tier.py:5-7] |
| `RR/LOAD-HOLD` | 5-minute load above which a host gets no new row | `90` | [RR/slotpick.sh:153], [live: `cat`] |
| `RR/TL-CAP` | cap on resident tests-lane rows per host | `5` (trial on since 22:29Z 5 Dec) | [RR/slotpick.sh:174], [RR/CHANGES.md:975] |
| `RR/SLOTPICK-AVOID`, `-AVOID-DB`, `-AVOID-DB.d/` | hosts never picked / not picked for database rows | both name only `worker_c` | [RR/slotpick.sh:46-53], [live: `cat`] |
| `RR/SLOT-EXCLUSIVE` | slots never offered | 24 worker_c slots plus `1e`, `2f`, `2e` | [RR/slotpick.sh:56-57], [live: `cat`] |
| `RR/SLOTPICK-PAUSE` | refuse every pick | absent | [RR/slotpick.sh:43] |
| `RR/MAIN-CHAIN-ON` | main's unions are launched only by the chain | present since 3 Dec | [STAGE89/union-chain.sh:31-32], [RR/automerge.sh:115] |
| `RR/MAIN-BATCH-ON` | main chain batches up to four | absent | [STAGE89/union-chain.sh:77-78] |
| `RR/PICKER-ORDERED` | class-ordered picker | absent (trial auto-reverted 21:46Z 5 Dec) | [RR/slotpick.sh:74], [RR/CHANGES.md:969-971] |
| `STAGE89/AMRUN-STOPPED` | integration runner must not restart | absent (cleared 19:49Z 5 Dec) | [STAGE89/amrun.sh:8], [STAGE89/autosign-timer.sh:16] |
| `UN/CG-ON`, `UN/CWT-ON-main` | extra union steps on | both present | [STAGE89/union-check.sh:92,101-119] |
| `STAGE89/VACUOUS-ON`, `STAGE89/ETXTBSY-PAIR-ON` | signer rule switches | both present | [S:926,840-864] (sub-read), [live: `ls`] |
| `STAGE89/HOST-STOPPED-<host>` | host deliberately stopped; mover and signer skip it | `worker_c` | [RR/slot-mover.py:30-39] |
| `STAGE89/xo-go-oneoff.txt` | per-head hand rulings read by the signer | 336 lines | [S:978-992] (sub-read) |
| `STAGE89/void-rows.txt` | row tags treated as never run | 696 lines | [S:633-635] (sub-read) |
| `/var/tmp/build-train/claims.json` | open release claim; blocks service installs | not read | [BT/services/install.sh:18,39] (sub-read) |

### Inferences
- The system is a set of cooperating polling loops with files as the only shared state, not a single scheduler. No
  component holds a global view of what is waiting where; the plan's step D-8 lists that view as the first job of a
  future manager [MP:148].
- Because the running code is untracked and edited in place, the architecture is a moving target: for 5 Dec alone the
  change log records about 25 live swaps of train scripts [RR/CHANGES.md:949-976].

### Gaps
- `SD:scripts/build_train.py` (994 KB) and `SD:scripts/train-host-ec2.sh` (175 KB) were read only by targeted grep.
- `RR/armcover-list.py`, `RR/queue-X-gated.sh`, `RR/guest_gate.py` and `RR/merge-int.sh` were not read line by line;
  their roles are taken from their callers.

## 2. Which loops run as systemd user units now, which are still ad hoc shells, and what watchdog exists?

### Takeaway
"Program D" (make the train independent of the agent harness) is half done. Nine `train-*.service` unit files were
installed on 5 Dec at 18:49Z, and all nine are disabled and inactive. The loops still run as seven transient
`systemd-run` units (lost on a reboot) plus three processes inside the harness's own cgroup (signer, union prune loop,
build ssh agent). No train watchdog exists on disk: not as a file, not as a unit, not in the repo.

### Cited Findings
- Installed but not in use: `train-autocover`, `train-build-agent`, `train-guest-intake`, `train-merge-int`,
  `train-merge-main`, `train-rampg-avoid-sync`, `train-signer`, `train-slot-mover`, `train-union-prune` are each
  `disabled` and `inactive` — confirmed, [live: `systemctl --user is-enabled` / `is-active`; `list-unit-files`]. The
  install note: `INSTALLED … 9 train-*.service into ~/.config/systemd/user, daemon-reload. Nothing enabled/started.` —
  confirmed, [RR/CHANGES.md:950].
- Live transient units (each `FragmentPath` is under `/run/user/1000/systemd/transient/`) — confirmed, [live:
  `systemctl --user show <unit> -p ExecStart -p Restart -p FragmentPath -p ActiveEnterTimestamp`]:

  | Unit | Restart | Up since (AEDT) | What it runs |
  |---|---|---|---|
  | `l6-automerge-loop2` | on-failure | 6 Dec 10:00:01 | `automerge-loop2.sh`; the wrapper maps exit 5 to exit 75 and every other exit to 0 |
  | `l6-slot-mover` | always | 6 Dec 09:46:36 | `python3 slot-mover.py` |
  | `l6-autocover` | always | 5 Dec 11:20:03 | `autocover-loop.sh` |
  | `l6-guest-intake` | no | 4 Dec 11:38:09 | the `while :; do timeout 900 … ; sleep 120; done` loop |
  | `l6-rampg-avoid-sync` | no | 4 Dec 09:02:44 | `rampg-avoid-sync.sh` |
  | `l6-yield-governor` | no | 6 Dec 06:05:17 | `yield-governor.sh` |
  | `l9-ca2-verdict.timer` | – | every 5 min | `train-verdict.py` |
  | `l6-postcut-rows-*` (92 active), `l6-arm-*`, `l6-armpar-*`, `l6-launch-*`, `l6-solo15853`, `l6-tlcap-guard`, `l6-tlcap-waits`, `l6-w3watch`, `l6-guard-alone` | no | various | one-shot launchers, waiters and trial watchers |

- The main loop's unit command ends `r=$?; … [ $r = 5 ] && exit 75; exit 0` with `Restart=on-failure` — confirmed,
  [live: `systemctl --user show l6-automerge-loop2 -p ExecStart -p Restart`]. So the 115-minute cap (exit 5) restarts
  the loop, and a TREE-DIFF (exit 2) or a foreign tip (exit 7) leaves it stopped with unit result "success". Its
  output shows eleven cap exits about 117 minutes apart and one `LOOP2-EXIT rc=7 08:24:16Z` — confirmed,
  [LANE_SIX/automerge-loop2.out, `grep LOOP2-EXIT`].
- Still inside the harness cgroup `app.slice/nostromo-stack-20261203T214726Z-3942983.scope` — confirmed, [live: `ps -eo
  pid,ppid,etimes,cgroup,args`]: `bash ./autosign-timer.sh` (pid 4050963, up 176,337 s), `bash ./union-prune-loop.sh`
  (pid 4068976), `ssh-agent -a /run/user/1000/nostromo-build.agent` (pid 3971071), plus lane watchers. The inventory
  says what that means: `It dies when that session or the stack ends (the 4 Dec 00:47 AEDT crash: no main merge for
  about 8 h…)` — confirmed, [RR/PROGRAM-D-INVENTORY.md:8-9].
- Linger is on (`Linger=yes`), so user units outlive the desktop session — confirmed, [live: `loginctl show-user`].
- The designed units — confirmed, [UNITS/train-merge-main.service], [UNITS/train-slot-mover.service],
  [UNITS/train-merge-int.service], [UNITS/train-signer.service]: `ExecStart=/usr/bin/env -i … /bin/bash RR/one-copy.sh
  <loop> <the live script>`, `KillMode=mixed`, `StartLimitBurst=10` per 1,800 s. Per unit (restart policy; graceful
  stop wait / `TimeoutStopSec`) — confirmed (sub-read), [BT/services/*.service]:

  | Unit | Restart | Stop wait / TimeoutStopSec (s) |
  |---|---|---|
  | build-agent (`ssh-agent -D`) | on-failure, 30 s | – |
  | merge-main | on-failure, 60 s, not on exit 2 or 7 | 840 / 900 |
  | slot-mover | on-failure, 60 s, not on exit 6 | 540 / 600 |
  | autocover | on-failure, 60 s | 660 / 720 |
  | rampg-avoid-sync | on-failure, 60 s | 60 / 120 |
  | guest-intake | on-failure, 60 s | 960 / 1,020 |
  | signer | on-failure, 60 s | 1,560 / 1,620 |
  | merge-int | always, 600 s, not on exit 2; `ExecCondition` that `AMRUN-STOPPED` is absent | 840 / 900 |
  | union-prune | on-failure, 60 s | 300 / 360 |

- Exit-code contract — confirmed, [RR/one-copy.sh:9-10], [RUN:31-34] (sub-read): 75 = a second copy; 5 = a cap; 2 =
  merge-main TREE-DIFF or merge-int stop; 7 = FOREIGN-TIP; 6 = MOVE-LOST. 2, 6 and 7 never restart.
- `one-copy.sh`: `flock -n -o -E 75` on `RR/loop-locks/<loop>.lock`; on SIGTERM the runner waits up to
  `TRAIN_STOP_WAIT_S` (default 600) for the loop to be "between rounds" (every child a shell or a `sleep`) before it
  TERMs it — confirmed, [RR/one-copy.sh:7-19,26-39,44]. `RR/loop-locks/` is empty and the live `automerge-loop2.sh` has
  no guard line, so nothing prevents a second main merge loop today — confirmed, [live: `ls RR/loop-locks`],
  [RR/automerge-loop2.sh:1-9]; the inventory agrees: `**none**: neither automerge-loop2.sh nor automerge.sh takes a
  lock, so a second copy would run` [RR/PROGRAM-D-INVENTORY.md:24].
- `install.sh`: the default action copies files and reloads, and `Never starts, stops or enables a unit`; `--check`
  fails on a `TOKEN|SECRET|CLAUDE_|OBSERVER_` environment name; `--enable <loop>` refuses if the live script has no
  guard or a copy runs outside the unit; every change refuses while a release claim is open — confirmed (sub-read),
  [BT/services/install.sh:4-13,34,39,102-103].
- The runbook and units were merged to main as PR change-revision-1ce8b82e3 on 5 Dec 11:14Z; its body says `Nothing is installed by
  merging it` and lists as open `exits 2, 6 and 7 need an OnFailure= notice (D-5 watchdog)` — confirmed, [live: `gh pr
  view 15578 --json state,mergedAt,title,files,body`].
- The signer cannot be cut over until its timer starts the integration runner as its own unit. That edit is staged,
  not live: `STAGE89/stage-d4/autosign-timer.sh` replaces `setsid nohup bash $D/amrun.sh` with `systemctl --user start
  train-merge-int.service` — confirmed, [live: `diff STAGE89/autosign-timer.sh STAGE89/stage-d4/autosign-timer.sh`].
- **Watchdog (plan step D-5): none exists.** Planned as `Its own service; alerts (never acts) when a loop is dead or
  restarting repeatedly, signed changes sit queued with no merge and no hold in force, rows wait beside empty offered
  slots, or a build machine sits empty`, ordered `D-5 after D-4's first loop` — confirmed, [MP:142,146]. Searches —
  confirmed (negative):
  - no file with "watchdog" in its name under `/var/tmp` to depth 3 except `/var/tmp/nostromo-watchdog-memdirs.txt`
    (the harness's own memory watchdog, unrelated) [live: `find /var/tmp -maxdepth 3 -iname '*watchdog*'`];
  - no train watchdog in the repo: the only matches are a chat-step stall plan, a chat UI class and two unrelated
    reports [live: `git ls-tree -r --name-only origin/main | grep -i watchdog`];
  - no such unit file or running unit [live: `systemctl --user list-unit-files`; `list-units`];
  - the runbook names "the watchdog's rule" but no watchdog unit is tracked [RUN:124] (sub-read).
- The only enabled train-related unit files are a 30-minute lane checkpoint timer and a one-shot that restores launcher
  helpers into `/tmp/lane_six` at login — confirmed, [UNITS/l6-checkpoint.timer], [UNITS/l6-lane_six-restore.service], [live: `ls
  UNITS/*.wants`].
- The monitor that exists today is a separate agent session (the "observer") running a train check every 30 minutes
  inside the harness; the runbook gives it queue actions (restart a service; cancel, move or requeue a waiting row;
  edit order through `qedit.py`; place its own `hold` label; stop an empty machine after two dry runs) and forbids
  touching a started row or starting or terminating a machine — confirmed (sub-read), [RUN:10-13,27,55-70,82-93,
  102-113,124-140].

### Inferences
- A reboot of the fleet box today would lose every transient unit, the build ssh agent and the three harness-scope
  loops; only the two enabled unit files would come back. The plan's proof step calls the reboot half "designed, NOT
  proven" [MP:144].
- A harness crash today would stop signing and union launching/pruning. Host reads would continue more slowly, because
  `bh.sh` falls back to a per-call agent loaded from the secret store [/var/tmp/lane-fleet/bh.sh:24-29].

### Gaps
- `OBSERVER-RUNBOOK.md` and `install.sh` were read by the delegated reader, not by me.
- Whether the observer's 30-minute check reads these units correctly was not tested.

## 3. How does a pull request flow from "pushed" to [private quotation omitted], and how does the integration (chat) branch differ?

### Takeaway
A change reaches main only through `gh pr merge --squash --match-head-commit`, issued by the main merge loop after:
(a) three light GitHub checks are green; (b) a per-head arm, its cover rows, feature-gated rows and lane rows have run
on the build hosts; (c) the signer has written a receipt for that exact head and appended a queue line; and (d) a
compile-level "union" check has passed on the exact tree the squash will produce. Each hand-off between those stages is
a polling loop, so the floor on latency is the sum of the poll periods, dominated by the signer's 23 to 40 minute
round.

### Cited Findings

**What GitHub Actions still runs (all sub-read).**
- Required checks are three `ci.yml` jobs: `["Detect Rust changes","Rustfmt","Flutter analyze"]` — confirmed (sub-read),
  [WCR:94-97], [SD:.github/workflows/ci.yml:4-5]. All run on `ubuntu-latest`.
- Three workflows trigger on `pull_request`: `ci.yml` (:27), `dependency-review.yml` (:27) and the path-filtered,
  non-required `tools-desktop.yml` (:17-22, Windows and macOS runners) — confirmed (sub-read).
- The heavy test lanes never run on a PR: `github.event_name != 'pull_request'` at [ci.yml:342,512,682] (Iceberg,
  sample_storage-api, ten sample_project-api shards) — confirmed (sub-read).
- The heavy lanes run on a schedule twice a day: `cron: '0 0,12 * * *'` in `ci.yml:33` (main) and
  `scheduled-dispatch.yml:20` (the integration-branch leg); each leg skips a tip that already passed; `one full lane
  is about 745 job-minutes ... at most 4 x 745 = 2,980 job-minutes a day` — confirmed (sub-read), [ci.yml:15-21].
- Other schedules: `ci-nightly.yml` `0 6 * * *` (static checks only), `security.yml` weekly, `supply-chain-nightly.yml`
  `0 5 * * *`, `codeql.yml` `0 7 * * *`; `cb-macos-proof.yml` is `workflow_dispatch` only — confirmed (sub-read).
- Tests moved off GitHub: `Clippy runs in ci-nightly.yml and /commit-pull-push; unit tests run in /check-tests and on
  the build train` — confirmed (sub-read), [ci.yml:6-7].
- How the train reads CI: the merge step needs `GREEN` from `ci-grade.py`; an unfinished heavy check is dropped, a
  finished red still counts; cancelled duplicate runs are ignored; no checks at all fails — confirmed,
  [RR/ci-grade.py:9-36], [RR/merge-pinned.sh:20-21].

**End-to-end sequence for a main PR (numbered for a diagram: actor → action → state written).**

1. **Lane agent → push and open PR** against `main`. The three required GitHub checks start.
2. **Lane (or L6) → arm.** `arm-par.sh <host> <PR> <head40>` takes one of four per-host locks
   `/tmp/l6-arm_worker-par-i{1,2}.{a,b,c,d}` (polling every 30 s), then `hostselchain-par.sh` fetches the head, asks the
   guest gate, pushes the refs to the host and runs `remote-arm-par.sh` there under `timeout 7200`. Results:
   `HA/run-<PR>-par.log` and `HA/l6-<PR>-res-<host>-par.json` — confirmed, [RR/arm-par.sh:4-8],
   [HA/hostselchain-par.sh:22-36]. The arm selects gates from `scripts/local-gates.tsv` by the PR's changed files,
   runs up to 4 gates in parallel, and stubs cargo (`exit 97`), so cargo-needing gates come back NOT-RUN or
   cargo-blocked — confirmed (sub-read), [BT/arm_worker/l6-docsgate-sel.py:2,7-8], [BT/arm_worker/l6-docsgate-exec-par.py:9],
   [BT/arm_worker/nocargo/cargo:3]. Arms are started by hand or by per-PR waiters, not by a loop
   [RR/PROGRAM-D-INVENTORY.md:31-32]; the live arm launcher waits for a host whose 5-minute load is under 90
   [LANE_SIX/arm-first-seq-noc.sh:8-9].
3. **Autocover (every 60 s) → cover rows.** For each arm result newer than its stamp, if the arm's head is still the
   PR's head on origin and the PR is open, `armcover-list.py` lists the gates the arm could not run; each becomes its
   own row through `queue-X-coversplit.sh` → `queue-X-gaterow.sh` (real cargo) — confirmed, [RR/autocover.sh:4-8,
   52-71], [RR/queue-X-coversplit.sh:2-5,8-13]. The launch runs in the background and waits up to 14,400 s for a slot
   [RR/autocover.sh:49-50].
4. **Lanes → their own rows** (feature-gated rows, tests-lane rows, chat rows, single-test rows) from launcher scripts
   that check the PR head, poll the picker every 30 s up to 480 times, re-check the head after the pick, then launch —
   confirmed, [LANE_SIX/postcut-rows-343.sh:7-17], [RR/lane_six-durable/lp.sh:8-13].
5. **Every launch → slot pick → slot queue → run.** `slotdefault.sh` calls `slotpick.sh`; on `HOLD` it sleeps 60 s and
   re-picks for up to 14,400 s; the slot's `q()` builds the row command; `detached-rr.py` starts `build_train.py
   remote-run` detached on the host (`setsid -f nohup`), where `build-vm-queue.sh` queues it on that slot's lock file
   by tier (union, prio, rest, guest) — confirmed, [RR/slotdefault.sh:16-29], [RR/detached-rr.py:59-66],
   [SD:scripts/build-vm-queue.sh:79-82]. The launch record `RR/launch/<tag>.json` is written only after a successful
   launch [RR/detached-rr.py:82-102].
6. **Slot mover (every 60 s) → relocation and stale cancel.** A row still queued after 120 s (30 s on a host over the
   load hold) is moved to an empty slot of its kind; a queued cover or gate row whose head is no longer the PR head is
   cancelled — confirmed, [RR/slot-mover.py:16,326-327,345-346,364-366].
7. **Signer timer → receipt and queue line.** Each round lists every open non-draft PR on both bases, runs
   `autosign-l9.py --sign --queue` over all of them (`timeout 1500`), prunes the integration queue, runs
   `launch-missing.sh 8` (launches required feature-gated rows nobody started), then starts the integration runner —
   confirmed, [STAGE89/autosign-timer.sh:10-19]. A signed head gets `gated-ok/<head40>` (written once, never deleted) and a
   line in the queue for its base — confirmed (sub-read), [S:2049-2055,2063].
8. **Union prune loop (every 120 s) → chain.** When a tip or either queue file changed, or a chain row is stuck, it
   rebuilds the integration chain, then main's chain, then prunes — confirmed, [STAGE89/union-prune-loop.sh, the `why=`
   lines and three `timeout 900` calls]. The chain walks a snapshot of the queue in order (at most 10 members); leaves
   out held, not-open, skip-listed, receipt-less, parent-blocked and conflicting members; computes each member's tree
   as `git merge-tree --write-tree <previous sim> <head>`; makes a sim commit; and launches the union of each tree with
   no status, up to 3 main unions in flight — confirmed, [STAGE89/union-chain.sh:38-41,58,124-158,180-191].
9. **Union row.** `union-check.sh` derives the steps from the files either side changed and launches
   `queue-X-l9union.sh` in tier "union"; the status file `UN/<tree>` becomes `PENDING <tag> …` — confirmed,
   [STAGE89/union-check.sh:19,29-48,122,131], [RR/queue-X-l9union.sh:12].
10. **Main merge loop (every 60 s) → merge decision.** Per round: tip guard; drop merged or closed lines; hold checks;
    then `automerge.sh` for each queue line — confirmed, [RR/automerge-loop2.sh:12-20]. `automerge.sh` checks in order:
    hold files; PR open, not draft, base = target, head unmoved, no hold label; chain-order parents; receipt exists;
    signer re-check at this head (`--recheck`, `timeout 300`); vec row; CI green; pre-merge sim (merge-tree clean,
    documentation anchors and page regeneration on the result); NOT-ARM gate rows named in the receipt; then one of
    TREE-EQ / DOCS-MD-ONLY / union PASS on the sim tree — confirmed, [RR/automerge.sh:19-58,63-64,84-118].
11. **Merge.** `merge-pinned.sh` re-checks the bar from one `gh pr view`, re-reads the hold files, and runs `gh pr merge
    "$PR" --squash --match-head-commit "$HEAD"`; `automerge.sh` then fetches and requires the merged tree to equal the
    sim tree, printing `AUTOMERGED #P <head8> -> main <sha> (tree = sim <tree8>)` — confirmed,
    [RR/merge-pinned.sh:9-41], [RR/automerge.sh:119-131].
12. **After the merge.** The loop drops the line, appends to `automerge-merged.txt`, and re-reads the queue at once so
    the next PR is simulated against the new tip — confirmed, [RR/automerge-loop2.sh:22,46]. The next prune-loop pass
    sees the tip change, rebuilds the chain and cancels union rows whose tree is no longer a queued merge result
    [STAGE89/union-prune.sh:2-7,31-44].
13. **Tip guard.** A main tip with a first-parent commit that has no `AUTOMERGED` line (a hand merge) writes
    `HOLD-MAIN` (`FOREIGN-TIP <sha>`), launches a union on that tip, makes the loop exit 7, and is released only by a
    union PASS on the tip's tree — confirmed, [RR/main-tip-guard.sh:28-55], [RR/automerge-loop2.sh:13].

**Refusal handling in the main loop** — confirmed, [RR/automerge-loop2.sh:21-44]:
- a merge → drop the line, re-read the queue;
- `TREE-DIFF` → exit 2;
- "not its turn" → wait;
- `STOP … mergeable UNKNOWN` → retry next round;
- any other `STOP` → move the line to `automerge-stopped.txt` and carry on;
- an item-specific refusal (CI red, no receipt, head moved, hold label, draft, stacked, conflict, chain order, …) → a
  15-minute entry in `UN/chain-skip-main.txt`, so the chain leaves that member out;
- any other refusal → timed in `UN/inorder-wait-main.txt` and turned into a skip after 5,400 s (14,400 s for a pending
  union).

**Live sample of one main round** — confirmed, [LANE_SIX/automerge-loop2.out tail]: `23:02:01Z GUARD OK revision-43602a761 verified` …
`23:02:55Z REFUSE change-revision-c2c04dcea union check pending on the main chain` … `23:03:56Z GUARD OK`. A three-line queue took about
55 s to walk plus the 60 s sleep, so a round is about 2 minutes.

**The integration branch (`integration/ExampleOrg-agents`, the chat program).**
- Same signer; a separate queue file, runner, log and clone (`/example/review/src/sample_project`; main's runner uses
  `/example/review/src/sample_project6`) — confirmed, [RR/automerge-l9.sh, the `G=` line], [RR/automerge.sh:15].
- The runner merges strictly in queue order: on a refusal that is not item-specific it waits and does not try the
  lines behind (`IN-ORDER-WAIT … break`); main's loop `still tries every line each round` — confirmed,
  [RR/automerge-loop-l9.sh:16-19,33], [RR/automerge-loop2.sh:34].
- The loop exits after ONE merge and is re-armed by `amrun.sh`. Any `STOP` or `TREE-DIFF` exits 2, which writes
  `STAGE89/AMRUN-STOPPED`; the signer timer then refuses to restart the runner `until a human removes` the file — confirmed,
  [RR/automerge-loop-l9.sh:5,15], [STAGE89/amrun.sh:7-9], [STAGE89/autosign-timer.sh:16]. On main a `STOP` parks only that line.
- Unions on integration are batched up to four; main is one union per member (section 7).
- After each integration merge a union of the new tip is queued (`UN/post-int.txt`); a red one writes
  `HOLD-INTEGRATION` — confirmed, [STAGE89/union-post-poll.sh:2-11]. Main has no post-merge check of its own merges; the
  tip guard checks only foreign tips.
- A main→integration sync PR lands with `--merge` (two parents), feature PRs with `--squash`; the chain simulates
  each accordingly — confirmed, [STAGE89/union-chain.sh:3-5,49-50,180-181].
- Signer differences: `hold-int.txt` and stage-title rules let an integration head be signed but not queued; the
  NOT-ARM gate rule (N) applies to main only — confirmed (sub-read), [S:961-973,1968].

**Guest (external contributor) PRs.**
- Documented flow: the guest's command pushes, marks the PR ready and adds the `train` label; it `does not merge and
  does not wait`. Intake requires ready, on `main`, not a fork, no `hold` label, author on the guest list. `No test is
  dropped or lightened for a guest ... Guest rows wait behind every waiting fleet row` — confirmed (sub-read),
  [SD:.claude/skills/BuildTrain/GuestGuide.md:19-28,39-46].
- `guest-intake.py` (every 2 minutes) classifies each open guest PR as refused / waiting / armed; the caps are now
  `inflight 1`, `rows 2` — confirmed, [RR/guest-intake.py:2-13], [RR/GUEST-CAPS].
- Guest rows wait in the last slot-queue tier (3) and are refused outright when over the cap or unplaceable
  (`DETACHED-LAUNCH rc=3`) — confirmed, [RR/slot_tier.py:9-15], [SD:scripts/build-vm-queue.sh:79].
- No file a guest authored is executed on the fleet box: the pre-merge sim refuses a guest PR that changes a file the
  sim executes and runs the rest in a throwaway clone under `env -i` — confirmed, [RR/premerge-sim.sh:3-7,19-28].
- `launch-missing.sh` launches nothing for a PR whose author is not the fleet login — confirmed,
  [STAGE89/launch-missing.sh:6-8,19].
- The verdict is one PR comment edited in place plus a `sampleci-train` status; the CI grader ignores that status so a
  guest PR does not wait on itself — confirmed, [RR/ci-grade.py:6-8]; (sub-read) [GuestGuide.md:52-62].

### Inferences
- Floor on control-plane latency for a main PR with zero slot wait, from the poll periods alone: autocover up to 60 s
  plus its pass; picker start gap 20 to 120 s per start per host; signer round 23 to 40 minutes; prune loop up to
  120 s; merge loop about 2 minutes. A head whose last row went green just after a signer round began waits a full
  round before it is queued.
- The union is launched only after signing (the chain requires the receipt, [STAGE89/union-chain.sh:147]), so for a given
  head the cover rows and the union run in series, never in parallel. With a median union of about 45 minutes
  (section 4), "signed" to "merged" cannot be under about 45 minutes for a change that is not tree-equal or docs-only.
- Every merge moves the tip. The chain exists to make each member's predicted tree equal the real one so that the
  union already running stays valid [STAGE89/union-chain.sh:3-9].

### Gaps
- `queue-X-gated.sh` (how a feature-gated row's command is built) was not traced beyond its callers.

## 4. What exactly is the merge bar, what does the signer check, and what makes a row stale?

### Takeaway
The bar has two layers. Layer 1, per head, is graded by the signer: three light CI checks, the arm, cover rows for the
arm gates that need cargo, feature-gated rows for changed crates, "own tests" for every changed code unit, and clippy
for every crate with a changed Rust file. Layer 2, per merge result, is enforced by the merge step: the receipt, a
signer re-check, green CI, a clean pre-merge simulation, and either tree equality, a docs-only exemption, or a
compile-only union PASS on the exact tree that will land. Rows become stale when the head moves (queued cover and gate
rows are cancelled) or when the tree stops being a queued merge result (union rows are cancelled or stopped mid-run).

### Cited Findings

**Layer 1: the signer's per-head bar (all sub-read from `S`).**
- The verdict is SIGN only when the reason list is empty: `verdict='SIGN' if not why else 'REFUSE'` [S:2042]. Reasons
  are added in this order:
  - **State:** open and not draft [S:1908].
  - **R (rows):** at least one job log at the head; none still running; each step label's newest result is rc 0
    [S:869-955].
  - **V (vacuous):** a green step that names a test and ran 0 tests refuses (`but ran 0 tests`), while
    `STAGE89/VACUOUS-ON` exists [S:831,926].
  - **P:** per-PR required job stems from `required-rows.txt` [S:1917-1924].
  - **G (feature-gated rows):** every label `gated-rows.py` selects must have a newest rc-0 step `T:<label>`
    [S:1961-1964].
  - **T (own tests):** every changed code unit needs a green step at the head that ran at least one test of that
    unit [S:1583-1611].
  - **T (feature gate):** a crate with file-level `#![cfg(feature…)]` test files is credited only by a step whose cargo
    command turns those features on [S:1491-1521].
  - **T (clippy):** every crate with a changed `.rs` needs a `cargo clippy` call covering it with `--all-targets` and
    `-D warnings` [S:1659].
  - **N (main only):** a touched NOT-ARM gate needs a `GATEROW-GREEN <script>` line in the receipt [S:1968-1978].
  - **A (arm):** the newest arm of that PR on that host must be at this head and finished; each arm gate must be rc 0,
    or identical to a fixed baseline failure (`SAME-TAIL`), or, if NOT-RUN or cargo-blocked, covered by a green cover
    row [S:671,1980-2006].
  - **C:** `ci-grade.py` prints `GREEN` [S:2029].
- **Classification ("what decides the relevant tests").** The map from path to unit is `t_units` [S:1221-1247]:
  - code = `T_CODE_EXT = ('.rs', '.toml', '.sql', '.py', '.sh', '.dart', '.ts', '.js')` plus `Cargo.lock`;
  - `.claude/`, `docs/`, `reports/` and `*.md` are skipped;
  - `backend/crates/<c>` and `keyservice/crates/<c>` are crate units; `tools/<x>` is a tool unit;
  - `chat`, `frontend`, `packages/<p>` are Flutter units;
  - `backend/migrations` and other `backend/` files are workspace units, credited by any backend crate's test binary;
  - a loose `.sh` or `.py` is a script unit; anything else is `other`, which always refuses (`has no tests (no rule
    maps it to a test row)`) [S:1600].
  Test binaries are tied to units through `Cargo.toml` lib, test and bin names and nextest ids [S:1251-1276].
- **Feature-gated row selection** (`gated-rows.py` over a 19-row table): crates whose files changed;
  `backend/Cargo.toml` selects every row; `Cargo.lock` selects crates whose locked dependency graph changed;
  `backend/migrations/` selects every database-backed row; two cluster-mode rows are never required per PR —
  [RR/gated-rows.py:27-28,65,82] (sub-read); the tracked copy agrees [BT/rr/gated-rows.py:3-4,65-66] (sub-read).
- **By change type** (beyond state, CI and arm):

  | Change | What the code requires | Citation (sub-read) |
  |---|---|---|
  | Docs only (every path matches the docs pattern) | no job log or test; documentation anchors rc 0; page regeneration check if verification docs are touched; doc links ok; then TREE-EQ or a union PASS, unless every file is `docs/**.md` | [S:1013,1048-1064,1089] |
  | Rust test file only | no relaxation in code: own tests for the crate, feature-gate rule for touched gated files, clippy, feature-gated rows. Per-head hand rulings in `xo-go-oneoff.txt` relax it case by case | [S:1583-1611,979-992] |
  | Rust crate code | R, G, own tests, clippy | as above |
  | Flutter / chat / web | the unit must hold a `*_test.dart`; credit is `All tests passed!` in a green step that names the unit, or `CHAT-TESTS VERDICT=PASS … failed=0`; the signer itself requires no analyze step (GitHub's required "Flutter analyze" covers it) | [S:134-136,1283,1299-1301] |
  | Scripts | a `test-*`/`check-*` script needs its own green gate row; others need a sibling self-test, a `script-serves.txt` gate, or a green `<stem>+self-test` row | [S:1178-1206] |
  | CI / workflow `.yml` | not a code extension and not docs, so only rule R applies: at least one green job log at the head | [S:872] |
  | Migrations | workspace unit plus every database-backed feature-gated row; no clippy | [S:1229] |

- **How a step is graded.** The unit of evidence is a `== rc=N T:<label>` line; the newest per label wins [S:901-902].
  A newer green re-run clears an older red for every label except `T:sampleci-inference*` (`a green re-run does not clear
  it`) [S:936-937]; there is no attempt cap, and the signer never re-runs anything itself. Not-run classes (re-run
  needed, not red): every failing test refused by the slot database, a disk-guard death, a `--no-run` step
  [S:53-67,584,891-899]. Gate rows need rc 0, a tracked unmodified script, `bad=0`, and a recognised final line (27
  exact entries in `GATE_SUCCESS_MAP`, 25 strict self-test entries, or the generic `<name>: PASS` / `VERDICT=PASS`)
  [S:178-233,396-448,477-563]. The bad-line scanner runs on the build host [RR/l6-gateev.snip:1].
- **Binding.** Rows bind to the 8-character head prefix in the log file name [S:1909]; the receipt, queue line,
  one-off rulings and re-check use all 40 characters [S:2049,2063,986,2033]. A moved base does not void rows: the
  feature-gated set and merge tree are recomputed each pass [S:1771].
- **Void and withdrawal.** Tags in `void-rows.txt` are dropped as if never run; 78 of its 696 lines start with a
  timestamp and are therefore ignored [S:633-635]. Any refusal of a queued head drops its queue line [S:2037-2040]. The
  signer cancels no row and deletes no receipt.
- **Holds in the signer.** It reads no labels at all (the requested JSON fields contain none) [S:1889]; holds by label
  are enforced only at the chain and the merge step.
- **"Receipt".** In the live train the receipt is the file `gated-ok/<head40>`; "receipt row" is not a term in the
  signer [S:2049-2055]. In the older runner, "receipt rows" is a switch that is off and `receipts are no longer a merge
  condition` [SD:.claude/skills/BuildTrain/ReceiptRows.md:7-11].
- **Comment and code disagree** in the signer: the docstring's rule [private quotation omitted] is replaced by the
  own-tests rule; the "standing host-blind set" is empty yet the receipt still prints "standing host-blind excluded";
  `keep_signed`'s docstring describes a softer rule than its code (`return not why`) [S:34,1000-1005,1942,2002,2053].

**Layer 2: the merge step's checks (all confirmed by my own read).**
- `A receipt never outranks the signer's latest grade`: just before merging, `autosign-l9.py --recheck <PR> <head>`
  runs with `timeout 300`; exit 1 withdraws the queue line, any other non-zero exit refuses this round —
  [RR/automerge.sh:39-45].
- CI is graded from `statusCheckRollup`, latest non-cancelled entry per check; an unfinished heavy check is dropped:
  `no WAIT for the heavy lanes; an unfinished heavy check is dropped, a finished red still counts` —
  [RR/ci-grade.py:9-27].
- `merge-pinned.sh` also requires `mergeable == MERGEABLE`, every check `SUCCESS/SKIPPED/NEUTRAL`, the PR's diff to be
  exactly the file list its caller computed, no closing keyword (`fixes #N` …) and no `OPERATOR-HOLD:` /
  `OPERATOR-GATE:` line in the body, `ls-remote main == expected`, and it re-reads `HOLD-ALL` / `HOLD-MAIN`
  immediately before the squash — [RR/merge-pinned.sh:13-25,30-39].
- NOT-ARM gates (four named scripts that need real cargo) whose trigger globs in `scripts/local-gates.tsv` at the head
  match a changed file must each appear in the receipt as `GATEROW-GREEN <script> <tag>` — [RR/gaterow-need.py:2-12],
  [RR/automerge.sh:61-64].
- Tree rule — [RR/automerge.sh:65-118]:
  - `TREE-EQ`: the head's tree equals the merge result → no union.
  - `DOCS-MD-ONLY`: every changed file matches `^docs/.+\.md$` and the receipt carries the signer's docs note → no
    union (`nothing to compile`).
  - otherwise the union status of the sim tree must be `PASS` for this PR; a PASS recorded for another PR prints
    `FOREIGN` and gives no credit.
  - a no-union merge may land only "at its turn" (no chain member ahead of it in the queue), because it would void the
    chained unions ahead of it [RR/automerge.sh:69-81].
  - "route B": a receipt that deferred `check-consumer-workspaces-test` to the union needs a union even when
    tree-equal, and that union must have printed `== rc=0 T:check-consumer-workspaces-test` [RR/automerge.sh:82-84,109].

**What the union check adds (confirmed by my own read).**
- Purpose: `merge only if the TESTED tree (the head's) EQUALS the merge result, or a compile-level UNION check of the
  MERGED tree passed` — [RR/automerge.sh:65-67].
- Plan from the files either side changed since the merge-base — [STAGE89/union-check.sh:29-48]:

  | Changed path | Union step |
  |---|---|
  | `backend/crates/*`, `Cargo.lock`, `backend/Cargo.{lock,toml}`, `backend/vendor/*`, `backend/migrations/*`, `.cargo/*`, toolchain files | whole workspace (`__ALL__`) |
  | `tools/<x>/…` with its own `Cargo.toml` | that manifest |
  | `chat/*` | chat analyze + the touched `chat/test/*_test.dart` |
  | `frontend/*` | frontend analyze + the touched `frontend/test/*_test.dart` |
  | `packages/*`, `.flutter-pub-cache/*` | both apps |
  | `*.md`, `Documentation/*`, `docs/*`, `.github/*` | nothing |
  | any other path under a Rust manifest | that manifest (or the whole backend) |

- Nothing to compile → the status is written `PASS nothing-to-compile` at once [STAGE89/union-check.sh:51].
- Rust steps are compile-only: `cargo check --locked --tests --workspace`; `cargo check --locked --tests -p
  sample_project-api --features <13-feature CI set>`; one compile-only check per selected feature-gated row (its `cargo
  test` rewritten to `cargo check --tests`); plus, by switch files, two compile gates as their real scripts
  (`UN/CG-ON`) and `check-consumer-workspaces-test.sh` on main (`UN/CWT-ON-main`) — [RR/queue-X-l9union.sh:23-40],
  [STAGE89/union-check.sh:89-119].
- Dart steps: `pub get`, `flutter analyze`, and the touched unit-test files; the 40 `chat/integration_test` files are
  never run on the build hosts (`no ninja, no GTK 3 dev files`) — [RR/queue-X-l9union.sh:5-6,42-44].
- Grading — [STAGE89/union-status.sh:14-35]: PASS needs `DETACHED-END rc=0` and at least as many `== rc=` step lines as
  the plan implies. A red step whose control row on that branch's bare tip is GREEN is `FAIL` (the change); a red step
  with no green control is `HOLD` ("held, never passed"). A row that ended with no step, or incomplete, is cleared to
  `NONE` and relaunched. Controls live in `UN/controls.tsv` [STAGE89/union-ctl.sh:2-7].
- Union run time on main (the after-cut plan, 3 Dec; not re-measured by me): `29 main unions, median 45 min, p90 about
  56` — confirmed as a quote, [/var/tmp/l8-train-plan/PLAN.md, section B, row "Measured union time"]; the chain's own
  comment gives `p90 45.5 min, 40 rows, 2 Dec` [STAGE89/union-chain.sh:160-161].

**What makes a row stale and get cancelled (confirmed by my own read).**
- *Cover and gate rows, by head.* The slot mover matches tags `^(cover|gatefsc|gate)<PR>…-<head8>-<slot>$`, reads the
  PR head from GitHub (cached 60 s), and if the head differs and the row's commit does not contain the PR head, cancels
  the queued row (`stale, cancelled, never relaunched`). A started row is not touched (`cancel refused: it started;
  stop it by hand`) — [RR/slot-mover.py:284,296-306,320-324,364-366].
- *Arms, by head.* Autocover ignores an arm whose head is not the PR's current origin head and drops a held-cover
  marker when the head moves (`HELD-STALE`) — [RR/autocover.sh:57,80].
- *Lane rows, by head.* Launchers re-read the head before and after the pick and skip on a move —
  [RR/lane_six-durable/lp.sh:4-5,12].
- *Guest rows.* `A new head cancels the old head's QUEUED guest rows (a started row is never killed)` —
  [RR/guest-intake.py:10].
- *Union rows, by tree.* `union-prune.sh` keeps a PENDING union only if its tree is a chained tree or a queued line's
  direct merge result. Otherwise it cancels a waiting row or **stops a running one**, writing `CANCELLED …
  tree-not-queued`; finished rows and post-merge tip checks are kept — [STAGE89/union-prune.sh:2-8,31-44]. `UN/prune.log`
  holds 163 `CANCEL` lines and 11 `CANCEL-FAILED` [live: `grep -c`].
- *Union rows, by age.* A PENDING union older than 1,800 s is checked on its host; `DEAD` (log exists, no process holds
  it, quiet 600 s) or running more than 5,520 s since its start → cancelled or stopped, then relaunched; `NOLOG` is
  never taken as death — [STAGE89/union-chain.sh:159-179], [STAGE89/union-dead.sh:2-5].
- *Queue lines.* A line whose PR is merged or closed is dropped each main round; an integration line whose PR is not
  open or whose head moved is dropped each signer round — [RR/qprune-merged.sh:2-10], [STAGE89/prune-int-queue.sh:2-15]. A
  moved head on main is refused and skipped every round until the signer withdraws it (live: `REFUSE change-revision-d3104a300 head moved
  revision-8a7e5143d` repeating every 2 minutes) [LANE_SIX/automerge-loop2.out tail].
- *Cancelled rows are void, not red.* The cancel tools stamp the log `NOT-RUN <reason>` —
  [RR/ec2-cancel-queued.sh:5-7], [RR/ec2-stop-started.sh:2-4].

**Signer cadence and cost (confirmed by my own read of the log, cross-checked by the delegated reader).**
- Nominal period 600 s with a 60 s minimum sleep — [STAGE89/autosign-timer.sh:19].
- Measured: rounds 135 to 146 started between 16:52:06Z and 22:43:06Z on 5 Dec, 23 to 40 minutes apart; the signing
  pass took 493 to 876 s for 165 to 172 ready PRs — [STAGE89/autosign-timer.log, lines `== <time> round N ready: …` and `==
  round N done in S s`].
- The rest of each round is `launch-missing.sh 8`: each launch runs under `timeout 180` and a failed launch still
  counts toward the cap of 8; the last round shows lines of the form `LAUNCH change-revision-07c2de2da revision-329f001b2 sampleci-mcp[mcp-server]: no
  output`, and the same row has been retried in rounds 141 to 146 — [STAGE89/launch-missing.sh:13,16,23-24],
  [STAGE89/autosign-timer.log tail]; (sub-read) three such launches took 547 s in the round sampled.
- The skip cache is not working: `SKIP-SUMMARY graded=172 skipped=0` in the last six rounds, because the cache's age
  limit `SKIP_MAXAGE` = 1,800 s is shorter than the round — confirmed, [STAGE89/autosign-timer.log tail]; (sub-read)
  [S:1760,1778].
- Calls per pass (sub-read): one `gh pr list` (limit 400), about one `gh pr view` per graded PR (about 170), one ssh
  per build host covering all heads (timeout 200 s) [S:1889,2028,571-572,44].
- Output is printed only after every PR is graded, at most 8 reasons per PR; `launch-missing.sh` parses that output,
  so a missing-row reason in position 9 or later is never launched (sub-read) [S:2089-2092], [STAGE89/launch-missing.sh:11].

### Inferences
- The union is a compile-only check. Test execution on the merged result is not part of the main bar, except
  `check-consumer-workspaces-test` on Rust changes. The guarantee is "the merged tree compiles with its tests, and the
  head's own tests passed on the head", not "the tests pass on the merged tree".
- `launch-missing.sh` blocks the signer loop for up to 8 × 180 s = 24 minutes per round. While the picker is holding,
  `timeout 180` kills each launch during its wait, so nothing is launched and the same rows are retried next round.
  This is the likely cause of the 23 to 40 minute signer period (hypothesis: the timing and the `no output` lines
  match, but one launch was not traced end to end).
- A slow round feeds itself: the round is longer than the cache age, so every PR is re-graded, so the round stays long.
- Because any refusal withdraws a queued head and a read failure (ssh, GitHub, fetch) becomes a refusal reason
  [S:1925,2028-2029,1933,2039] (sub-read), a transient outage can empty the merge queue; the heads return one signer
  round later.
- A union row is stopped as soon as its tree leaves the chain, so a reorder ahead of a running union, or a merge the
  chain did not predict, discards the minutes already spent. Lane L6's trial note for the 24 h to 22:1xZ on 5 Dec: `40
  union rows cancelled as superseded (of ~105 union launches …) = 586 row-minutes … median 7.4 min before cancel, max
  51.7` [LANE_SIX/trial/design-notes.txt:1-3] (not re-derived by me).

### Gaps
- The rule in `armcover-list.py` for which arm gates get a cover was not read.
- Whether the open-PR count could exceed the timer's `--limit 200` per base was not checked (172 ready PRs in total
  today, so not now).
- The one-PR exception path in the signer loop (no per-PR guard, [S:1904-2069] sub-read) has not been seen to fire: the
  log holds no traceback.

## 5. How are slots, worktrees and cargo target directories arranged on the build machines?

### Takeaway
Each build host is a 96-vCPU machine carved into named slots: 21 usable on worker_a and 22 on worker_b. A slot is a
lock file plus a directory root holding its own clone, worktrees, persistent cargo target directory and Redis server.
Every row creates a brand-new git worktree and builds into the slot's target with incremental compilation off, no
sccache, 12 or 16 cargo jobs and a host-wide cap of 48 rustc processes. Test databases come from a RAM-disk PostgreSQL
(three concurrent "fresh" users per host) with a disk fallback. Admission is governed by a 5-minute-load hold at 90
plus a pacing rule, not by the slot count.

### Cited Findings

**Hosts and slots.**
- Two hosts: `c7i.24xlarge: 96 vCPU, 185 GB; one 3,000 GiB gp3 root volume at 40,000 IOPS and 2,000 MB/s, encrypted;
  Ubuntu 24.04; as read 2026-12-01` — confirmed (sub-read), [HBH:57-59]. Later notes give a larger volume: `8 TiB gp3
  40000/2000` for worker_b's clone recipe [STAGE89/third-machine-launch.md, section 2] and `7.8T` [RR/slotpick.sh:29] —
  confirmed. The fleet box has 12 cores [STAGE89/OFFLOAD-README.md:3-4].
- worker_c was terminated on 2 Dec by operator order and every tool refuses it — confirmed, [RR/slotpick.sh:23],
  [RR/ssh-interim.sh:3].
- A slot: `One slot is a lock file /example/review/locks/BUILD-VM-IN-USE-<X>.lock and a root
  /example/review/review_lane-<x>/ holding remote-clone, remote-wt and remote-target-l6` — confirmed (sub-read),
  [HBH:75-77].
- Slot map: worker_a = `h i j k p q r s x y z a b c d e f g 1b 1c 1d 1e` (22); worker_b = `l m n o t u v w 0-9 2b 2c
  2d 2e 2f 2g` (24) — confirmed, [RR/slotpick.sh:23], [RR/slot-mover.py:24-27]; 46 slot helper files map to those two
  hosts [live: `grep -l env-interim{1,2}.sh RR/slot*-q.sh`]. Slots `1e`, `2f` and `2e` are withdrawn in
  `RR/SLOT-EXCLUSIVE`, leaving 21 + 22 = 43 — confirmed, [live: `cat RR/SLOT-EXCLUSIVE`]. Tracked documents lag: 42
  slot ids on 2 Dec [BT/rr/mkslot.sh:13-14] (sub-read).
- The slot→host map is hard-coded separately in at least seven live files (`slotpick.sh:23`, `slot-mover.py:24-27`,
  `union-dead.sh:9`, `union-started.sh:10`, `poll-detached.sh:4`, `ec2-cancel-queued.sh`, `ec2-stop-started.sh`) —
  confirmed. One incident is recorded: `two-letter worker_a slots 1b-1e used to fall through to worker_b, read NOLOG
  there, and were relaunched` [STAGE89/union-dead.sh:6-7].
- "Heavy" slots (may hold a large target): `g a c 0 1 n b d 2c 2g h i p x`; light slots that may also take a heavy
  row: `j k q r s y z e f` — confirmed, [RR/slotpick.sh:27-37].
- Extra concurrency beside the slots: four arm locks per host plus one guest arm lock; four gates in parallel per arm;
  up to four "offload" slots per host for lanes' own gate runs — confirmed, [RR/arm-par.sh:5],
  [RR/guest-intake.py:20-22]; (sub-read) [BT/arm_worker/l6-docsgate-exec-par.py:9], [HBH:123].

**What a row gets (from slot J's live helper; the template is the same for every slot).**
- `BUILD_TRAIN_BUILD_LOCK=/example/review/locks/BUILD-VM-IN-USE-J.lock BUILD_TRAIN_VM_OWN_ROOT=/example/review/review_lane-j
  BUILD_TRAIN_JOBS=16` — confirmed, [RR/slotj-q.sh:2]. Jobs are 12 on most slots and 16 on eight (sub-read)
  [BT/rr/slot-q.template.sh:8-10].
- Per-row environment — confirmed, [RR/slotj-q.sh:4]: `SAMPLECI_TEST_LANES=10-33 SAMPLECI_TEST_LANE_WAIT=1800
  RUST_TEST_THREADS=1`; a per-slot Redis (`slot-redis.sh 6409`, `REDIS_URL=redis://localhost:6409`);
  `RUSTC_WRAPPER=/example/review/locks/rustc-sem.sh`; per-slot database name prefixes; `CARGO_INCREMENTAL=0
  CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_TEST_DEBUG=0`, `…_STRIP=symbols`, `unset RUSTFLAGS`.
- Host rustc cap: `N=${RUSTC_SEM_N:-48}; MIN=${RUSTC_SEM_MIN_GB:-24}`; permits are lock files held by the running
  rustc; `running tests is never held` — confirmed (sub-read), [BT/rr/rustc-sem.sh:3-7]. Raised from 32 on 2 Dec
  [HBH:358].
- Target directory: the row aborts (`TARGET-GUARD-FAIL`, exit 3) unless `CARGO_TARGET_DIR` is
  `/example/review/review_lane-<slot>/remote-target-l6` (or `…/remote-target-guest` for a guest head); the cargo build
  lock is `$CARGO_TARGET_DIR.buildlock` — confirmed, [RR/slotj-q.sh:4]; `target = f"{own_root}/remote-target-{lane}"`
  (sub-read) [SD:scripts/build_train.py:14900]. So each slot has one persistent target, used by every row in that slot
  whatever commit it builds, and never shared between slots.
- Disk guard per row: `DISK-AT-START avail=…G target=…G need=45G cap=175G`; if the target is over the cap or free space
  is under the need, the whole target is deleted (`TARGET-CLEANED`); still short → `DISK-ABORT`, exit 3 — confirmed,
  [RR/slotj-q.sh:4].
- `/dev/shm` guard: waits up to 1,800 s while `/dev/shm` is at or above 85 %; union rows pass 101 to disable it —
  confirmed, [RR/slotj-q.sh:4], [STAGE89/union-check.sh:122].
- sccache: not used on the build hosts. `RUSTC_WRAPPER` is the rustc semaphore, and `scripts/build_train.py` has no
  sccache reference — confirmed, [RR/slotj-q.sh:4]; (sub-read) zero matches in `build_train.py`, `HBH` and `BT/`. It
  is on for the fleet box's own builds [SD:.claude/skills/RustCompile/SKILL.md:394-396] (sub-read). The observer's
  reading of sccache's documentation is that test executables link and so cannot be cached (the monitor's note, not
  measured) [memory note `train-optimise-not-stabilise.md`].
- nextest: feature-gated rows run through `scripts/nextest-lanes.sh` at 12 nextest slots, each with a private database
  and Redis cloned from a migrated template; plain rows run serial (`RUST_TEST_THREADS=1`) over 24 shared test lanes
  per host — confirmed (sub-read), [BT/rr/queue-X-gated-nx.sh:24], [SD:scripts/nextest-lanes.sh:4-8], [HBH:133-135].
- The isolated runner clones a per-binary database from `<prefix>_template` — confirmed (sub-read),
  [SD:scripts/ci-isolated-test-runner.sh:13,650-654].

**Worktrees.**
- A new worktree per row, removed afterwards: `git worktree add --detach "$wt" "$sha"`, with `wt =
  <root>/remote-wt/<sha40>-<epoch>`; guard `HEAD == sha` and a clean tree — confirmed, [SD:scripts/build_train.py:14963];
  (sub-read) [:14905,14967-14969,15020]; [STAGE89/union-started.sh:4-6].
- The kept-worktree mode (`BUILD_TRAIN_KEPT_WT=1`: one worktree per slot, switched in place) is **not live and not
  merged**: the variable occurs in no live slot helper, not in the fleet clone's `build_train.py`, and not on
  `origin/main` — confirmed (negative), [live: `grep -l BUILD_TRAIN_KEPT_WT RR/slot*-q.sh` = 0 files; `grep -c
  KEPT_WT` = 0 in both copies]. The hand-off: `Nothing here is live. This is a COPY: local branch
  l8/kept-worktree-copy … not pushed` — confirmed, [/var/tmp/l8-kept/HANDOFF.md:3-4].
- Why it matters (lane L8's side-runner figures, 3 Dec; not re-measured): two gates of one commit back to back cost
  `536 s + 7 s` of build in a kept worktree against `780 s + 826 s` in new worktrees, `88 crates rebuilt every row`;
  but `Only 109 (4%)` of 2,852 rows followed a row of the same commit on the same slot, so it `needs a second rule:
  send all rows of one commit to the same slot` — confirmed as quotes, [/var/tmp/l8-kept/HANDOFF.md, [private quotation omitted] and
  "LIMIT"].
- The commit-affinity placement change is also not live (`Copies of L6's live scripts`); its replay over 2,846 rows
  gives build reuse 4.8 % today, 12.6 % at tolerance 0 and 41.1 % at tolerance 60 minutes, and states `NO setting
  keeps every row at or below today` for added wait — confirmed as quotes, [/var/tmp/l8-place/PLACEMENT-HANDOFF.md:3
  and its table].
- The safety rule any reuse must keep: `one target must only ever see ONE worktree, switched in place after the
  previous build ended`, because cargo judges freshness by file times — confirmed as a quote,
  [/var/tmp/l8-kept/HANDOFF.md, "Safety rule"].

**Timeouts and limits.**
- Per-row timeout: `REMOTE_RUN_TIMEOUT = os.environ.get("BUILD_TRAIN_REMOTE_RUN_TIMEOUT", "21600")  # 6 h`, applied as
  `setsid timeout --kill-after=60` — confirmed, [SD:scripts/build_train.py:14915,14994]. Gate rows that hold the
  tests-lane or vector-security gate, or six or more gates, raise it to 43,200 s — confirmed,
  [RR/queue-X-gaterow.sh:27-32].
- Slot lock: the row's lock line carries `expected_minutes = REMOTE_RUN_TIMEOUT / 60` (360, or 720 for long gate
  rows) — confirmed, [SD:scripts/build_train.py:15037]. There is no queue-depth limit on a slot; the queue has tiers, a
  10 s tick, and drops a waiter whose heartbeat is 5 minutes old — confirmed (sub-read),
  [SD:scripts/build-vm-queue.sh:19,57-94].
- Slot queue order: `union` (0) < `prio` (1) < the rest (2) < `guest` (3), first-come within a tier, never ahead of the
  holder — confirmed, [SD:scripts/build-vm-queue.sh:79-82], [RR/slot_tier.py:3-4]. `prio` = cut-proof tags, a PR in
  `PRIO-PRS.txt`, or any change based on main [RR/slot_tier.py:5-8].
- Arm: whole-arm ssh cap 7,200 s live (3,600 in the tracked copy); one gate 900 s, a long gate 2,700 s — confirmed,
  [HA/hostselchain-par.sh:4,35]; (sub-read) [BT/arm_worker/l6-docsgate-exec-par.py:28,88].
- One ssh argument may not exceed 131,072 bytes; larger row commands travel as a sha256-checked input file —
  confirmed, [RR/detached-rr.py:20-23,69-73]. Launchers keep a gate row to nine gates for that reason
  [LANE_SIX/postcut-rows-343.sh:3-4].

**Admission control in the picker (all confirmed, [RR/slotpick.sh]).**
- Score per candidate slot in minutes: `(holder + waiters + picks in the last 90 s) × 15`, plus a cold-target penalty
  (now 0 on both hosts), plus 600 for a database row on a "hot" host (load over 1.3 × cores, or iowait ≥ 20 %), plus 1
  on the higher-load host [lines 12-16,63-65,137-143,229-234].
- LOAD-HOLD: a host whose 5-minute load is above `RR/LOAD-HOLD` (90) is not a candidate; if every read host is over,
  the picker prints `HOLD` and exits 4 [lines 147-168].
- PACE: a host that started a row in the last 120 s (20 s when its load is under 48) is not a candidate; and each pick
  on a host in the last 300 s adds 10 to the load compared with the hold [lines 187-200,211-226]. The bypass for
  priority-list launches was removed on 5 Dec [lines 207-210].
- Stale holder: a slot whose holder is older than 45 minutes is not a candidate while any other is [lines 243-247].
- TL-CAP: no new tests-lane-class row on a host that already has 5 resident [lines 169-184], [RR/TL-CAP].
- `SLOTPICK_HOLD_FALLBACK=1` picks anyway when every host is held; it is set only for main-chain union launches [lines
  159-161], [STAGE89/union-check.sh:10-13], [STAGE89/union-chain.sh:189].
- Host reads: one ssh per host per call (`timeout 40`, one retry), reading each slot's lock file, the file count of
  its `remote-target-l6/debug/deps`, and the load [lines 126-135].
- The tracked picker has no load hold at all; the hold and pace exist only in the live file and are named in the
  runbook — confirmed (sub-read), [BT/rr/slotpick.sh], [RUN:72-80].
- Live sample: the ledger (trimmed to its last 600 lines at each pick, [line 264]) spanned 5.4 minutes at 23:09Z and
  held 11 picks and 564 `HOLD` lines, the last reading `HOLD: PACE: worker_a(1 start(s) in the last 20s; load5 39.53 +
  6 pick(s) x 10 = 99.53 over hold 90) worker_b(load5 42.19 + 5 pick(s) x 10 = 92.19 over hold 90)` — confirmed,
  [live: `awk` over `RR/slotpick-recent.txt`]. Both hosts were then at a 5-minute load near 40 on 96 cores, with 92
  launcher units waiting.

**RAM-disk PostgreSQL ("rampg").**
- Data in `/dev/shm/l6-rampg`, at `127.0.0.12:5432`, `max_connections = 3000`, `fsync = off`; `/dev/shm` is 93 GB; it
  does not survive a reboot — confirmed (sub-read), [HBH:74,151-175]. The tracked set-up script disagrees with the
  document on `shared_buffers` (16 GB in the script, `1 GB, not 16 GB ... PostgreSQL crashed twice` in the document)
  [BT/rr/setup-rampg.sh:22], [HBH:158,177] (sub-read).
- Rows default to the RAM instance and fall back to the disk instance `127.0.0.2` when the guard's `HOLD` or `AVOID`
  flag exists or `pg_isready` fails (`RAMPG-OFF (<reason>)`) — confirmed, [RR/slotj-q.sh:4].
- At most `L6_CAP_N` = 3 rows per host use the RAM instance "fresh" at once (flock on `/tmp/l6-rampg-fresh.<i>` on the
  host), waiting without a timer; sizing: `3 x ~16 GB in flight … + ~10 GB base = ~61 GB of the 93 GB /dev/shm (66%)`;
  raising it to 6 crashed the instance — confirmed, [RR/l6cap.sh:4-9,17-23].
- The host guard's AVOID flag is mirrored to the fleet box every 30 s and makes the picker avoid that host for
  database rows only — confirmed, [RR/rampg-avoid-sync.sh:2-4], [RR/slotpick.sh:48-51].

**Documented measurements (sub-read; dates as stated; none re-measured).**
- 1 Dec, before the slot expansion: `Hosts 84% and 92% idle over six hours; 8 slots; a job ran a median 4 minutes and
  waited a median 16; about 4 merges an hour while open changes grew from 140 to 202 in a day` [HBH:317-318].
- Full API suite: `8,992 tests under nextest, 17,288 s (4.8 h) one at a time ... At 80 slots on the in-memory
  PostgreSQL: 954 s` [HBH:321-323].
- Cold build of every API test binary at 48 jobs: `1,015 s and 733 GB by default ... about 965 s and 383 GB with CI's
  flags` [HBH:346-347].
- 3 Dec plan: `36.3 slots busy on average`; by kind: lanes' own rows 36 %, cover rows 27 %, vector suites 15 %,
  tests-lane 15 %, unions 5 %, release proofs 2 %; `The median minute has 40.5 busy slots` — confirmed as quotes,
  [/var/tmp/l8-train-plan/PLAN.md, section 0].

### Inferences
- With a new worktree per row and one target per slot, cargo sees every workspace file as newer than the last build
  and rebuilds the workspace crates on every row; the kept-worktree measurement (88 crates rebuilt per row against 1)
  is direct evidence of the cost.
- The pick charge (10 per pick within 300 s) against a hold of 90 caps a host at about (90 − load5) / 10 starts per
  five minutes: about 5 at load 40, however many slots are empty. In the live sample the hosts were at 44 % of the
  hold and 98 % of picker calls were refused.
- The ledger trim interacts with the 300 s charge window: HOLD lines go to the same 600-line ledger, which at the
  observed 105 HOLD lines a minute spans 5.4 minutes. At a higher polling rate, picks younger than 300 s would be
  trimmed away and the charge would under-count (hypothesis from [RR/slotpick.sh:62,264] and the live counts; not
  seen happening).
- The 3 Dec plan describes slots as full round the clock; the 6 Dec sample shows hosts at load 40 with 92 launchers
  held by pacing. The binding constraint has moved from slot count to the admission rule (two single-moment samples;
  not a trend).

### Gaps
- Nothing was read on the hosts (no ssh allowed): real slot directories, RAM, and the RAM PostgreSQL configuration in
  force are from documents and the fleet-box scripts.
- `scripts/test-lane.sh` and `scripts/local-gates.tsv` were not read.

## 6. How do the main-branch and integration-branch trains differ, and how does release cutting interact?

### Takeaway
The two trains share the signer, slots, picker and union machinery. They differ in runner behaviour (main: continuous,
tries every line, parks a stopped line; integration: one merge per run, strict order, halts on any stop), batching
(integration on, main off), and tip protection (main: foreign-tip guard; integration: post-merge tip union). Release
cutting is not a mode of the train: it is done with hand-placed hold files, priority-list entries, protected rows and
temporary edits to caps.

### Cited Findings
- The runner differences are listed in section 3, "The integration branch" — confirmed there.
- Releases are cut from main's tip, and main can be frozen with `HOLD-MAIN`: a released hold file reads `CODE FREEZE
  until the cut-33 claim (XO 3 Dec 13:0xZ: "Main stays frozen for code until the claim")` — confirmed,
  [RR/HOLD-MAIN.released-claim33].
- A "claim" is itself a PR on the release pointer files; the priority list carries the sequencing in prose: `the ONE
  main merge allowed before the release-35 claim`, `release 35 CLAIM PR (release/NEXT + release/versions.tsv only …)`,
  `rides 34 only if it merges before the claim` — confirmed, [RR/PRIO-PRS.txt, first data lines].
- From claim registration to cut-host teardown nothing may be installed: `REFUSE: a release claim is open ... nothing
  is installed from claim registration to cut-host teardown` (file `/var/tmp/build-train/claims.json` must be `[]`) —
  confirmed (sub-read), [BT/services/install.sh:18,39].
- Tag rule: `A tag goes on a commit a green train built exactly ... the merge commit's tree equals the train's union
  tree` — confirmed (sub-read), [SD:.claude/skills/BuildTrain/FreezeAndRunnerChanges.md:6-9].
- The release itself is built elsewhere: `A release is built on a fresh machine made for that one cut and removed
  afterwards ... It has no database, it powers itself off by a fixed deadline` (defaults `m7i.4xlarge`, 200 GB,
  power-off cap 600 minutes) — confirmed (sub-read), [SD:Documentation/Development/Build-Host-EC2-Train.md:208-212],
  [SD:scripts/train-host-ec2.sh:66,71,90].
- Before a cut the heavy GitHub lanes are dispatched by hand on the cut commit: `a hand dispatch on the cut commit is
  the normal step before a release cut` — confirmed (sub-read), [SD:.github/workflows/ci.yml:31].
- Release proof rows get the `prio` queue tier by tag (`cut<N>`, `l9uniontip`, `tip-proof`) and cut pre-proofs go to
  heavy slots — confirmed, [RR/slot_tier.py:5], [RR/slotdefault.sh:9]. A started release pre-proof may not be stopped
  (`RR/pp-protect.txt`) — confirmed, [RR/ec2-stop-started.sh:6-7].
- Release-specific caps are edited into the scripts and reverted by hand: the main in-flight cap's comment records `6
  until the cut-33 set has merged, then back to 3` and `(cut-36 window): 6 so change-revision-f3b5a76d0 (rider) runs beside the five` —
  confirmed, [STAGE89/union-chain.sh:58].
- `launch-missing.sh` skips every PR not in the priority list while `/tmp/lane_six/rule3-hold` exists (`rule 3: no non-35
  rows before the cut`; absent now) — confirmed, [STAGE89/launch-missing.sh:14].
- Guest caps were set to 0 in a release window (`0 in a release window`) — confirmed, [RR/GUEST-CAPS:1].
- A class-ordered picker (class 1 = release rows and merge-gating unions, 2 = release members, 3 = "one thing", 4 = PRs
  updated in the last 36 h, 5 = the rest) is installed behind `RR/PICKER-ORDERED`; its trial started 21:34:50Z and
  auto-reverted at 21:46:05Z on 5 Dec (`load5 over 96: worker_b load5 96.37`) — confirmed, [RR/slotpick.sh:66-73],
  [RR/CHANGES.md:969-971].
- A yield rule was in force during cut 33: a release member's row queued 10 minutes behind a long non-member holder
  first cancels non-member waiters ahead of it, then the holder is stopped and relaunched — confirmed as a quote,
  [/var/tmp/l8-train-plan/PLAN.md, section B, "Rules in force"]. Whether it is still in force was not checked.

### Inferences
- Release work competes with ordinary changes for the same 43 slots and the same pacing. The levers are the queue
  tier, manual queue order, holds and hand-edited caps; there is no reserved capacity.

### Gaps
- The cut tooling (claim registration, the release proof loop, the cut driver) was outside the paths read.
  `STAGE89/AFTER-CUT-33.md` was read by the delegated reader only for one defect (timestamped void lines).

## 7. Batching (up to four PRs per combined check): implemented, trialled or planned?

### Takeaway
On the integration branch batching has been live since 2 to 3 Dec: batches of up to four, bisect on a red. On main it
is implemented and unit-tested but switched off. The code went into the live scripts at 18:41Z on 5 Dec behind the flag
file `RR/MAIN-BATCH-ON`, which does not exist; main's chain log contains no batch launch or credit. The operator's
decision (5 Dec 21:39 AEDT) requires a trial showing the same verdicts as singles before switch-on, and no record of
such a trial exists.

### Cited Findings
- Integration default: `BN=${UNION_BATCH_N:-4} … [ "$BN" -gt 4 ] && BN=4` — confirmed, [STAGE89/union-chain.sh:72]. One
  union runs on the tree of the first N not-yet-passed members; on PASS each prefix tree is credited `PASS-BATCH <tag>
  of <tail tree>`; a red is bisected, front half first — confirmed, [STAGE89/union-chain.sh:66-71,247-262].
- First use: `The integration branch moved to batches of up to 4 PRs with one combined check: the first batch landed
  with the tested tree 3 minutes after its pass, 6 merges in that hour` (2 Dec) — confirmed (sub-read), [HBH:359-360].
- Integration record: `UN/chain.log` has launches labelled `batch of 1` × 81, `batch of 2` × 36, `batch of 3` × 9,
  `batch of 4` × 23, with 24 `CREDIT` lines and 0 `bisect` lines — confirmed, [live: `grep -oE 'batch of [0-9]+' | sort
  | uniq -c`; `grep -c ' CREDIT #'`; `grep -c bisect`].
- Main is forced to singles unless the flag exists: `if [ "$BRN" = main ]; then BN=0; if [ -e
  "${UNION_MAIN_BATCH_FLAG:-$RR/MAIN-BATCH-ON}" ]; then BN=${UNION_MAIN_BATCH_N:-4}` — confirmed,
  [STAGE89/union-chain.sh:77-78]. The flag file is absent — confirmed, [live: `ls RR/MAIN-BATCH-ON` → no such file].
- Main-specific rules already in the code — confirmed:
  - a batch union plans the union of every member's own plan, so `no check is lighter than the singles`
    [STAGE89/union-chain.sh:73-76], [STAGE89/union-check.sh:20-27];
  - a red main batch `splits back to SINGLES` (no bisect) [STAGE89/union-chain.sh:257-260];
  - a member is credited only from a batch whose recorded plan covered it (`UN/batch-covers.txt`)
    [STAGE89/union-chain.sh:235-246];
  - a "route B" member always gets its own single [STAGE89/union-chain.sh:217-227];
  - before the first prefix of a batch lands, every later member must pass the cheap item checks
    (`batch-preflight.sh`), else the batch is revoked [RR/automerge.sh:95-107];
  - a main tip that stays an untested batch prefix for 2,700 s writes `HOLD-MAIN` [STAGE89/union-chain.sh:88-102];
  - a batch union counts as one row against the in-flight cap [STAGE89/union-chain.sh:194-196].
- Install record: `L6 K0 step 4 (XO approved plan, flag OFF): swapped union-chain.sh … union-check.sh … automerge.sh …
  batch-preflight.sh …; suites on .new: chain-k0 148/148, chain 104/104, preflight 15/15, automerge-k0 10/10, foreign
  4/4. rr/MAIN-BATCH-ON absent (singles). Step 5: 1 h watch of chain-main.log.` — confirmed, [RR/CHANGES.md:949].
- No main batch has run: `UN/chain-main.log` has 174 `LAUNCH` lines and 0 lines matching `BATCH tree|CREDIT |BATCH-`;
  no `UN/batch-*` state file exists — confirmed, [live: `grep -c`; `ls UN/batch-*` → none].
- The operator's decision and conditions: `at most four, a red splits to singles, every check as heavy as before, a
  test, and a trial showing the same verdicts as singles before switch-on`; the controller gives the switch-on GO
  after reading the trial — confirmed as a quote, [memory note `train-batching-up-to-four.md`].
- Earlier plan (3 Dec): start main at N=2, read a day, then 4. Why main was singles: main's runner had `voided every
  queued union at each merge (24 launches, 4 merges, 14 discarded)` before the chain was ported — confirmed as quotes,
  [/var/tmp/l8-train-plan/PLAN.md, section B].
- Nothing about main batching is in the tracked repo — confirmed (sub-read), [reader's Gaps list].

### Inferences
- With 3 main unions in flight and N = 4, up to 12 queued main changes could be under test at once after switch-on,
  against 3 today.
- The integration record has no red batch (24 credits, no bisect), so the cost of a red batch is still unmeasured; the
  3 Dec plan said the same [PLAN.md section B, row B3].
- "Trialled" applies only to the test suites on copies (148 + 104 + 15 + 10 + 4 checks). No live or shadow trial on
  main's real queue is recorded.

### Gaps
- The plan document for main batching ("K0") was not found; the change log names it only as `XO approved plan`.
- Whether a dry run (`union-chain.sh --dry` with the flag set) has been compared with the singles' verdicts is unknown.

## 8. What does the "model-run manager (amrun)" do, with what allow-list, cadence and model, and what state is it in?

### Takeaway
The lead conflates two things. `amrun.sh` is not a model: it is a twelve-line bash wrapper that re-arms the integration
(chat) branch's merge loop ("am" = automerge). The model-in-the-loop "train manager" is Program D's Amendment H (steps
D-8 to D-11), which exists only as a written design: an Opus session with an allow-list of queue commands. **No
model-run manager and no train watchdog exist on disk**, as code, unit, log or state file.

### Cited Findings
- `amrun.sh` in full — confirmed, [STAGE89/amrun.sh:1-12]: takes `flock -n` on `/tmp/l9-amrun.lock`; while the integration
  queue has a line, runs `automerge-loop-l9.sh`; logs `loop rc=<n> :: <last AUTOMERGED|STOP|REFUSE|TREE lines>` to
  `STAGE89/amrun.log`; on rc 2 writes `STAGE89/AMRUN-STOPPED`; exits on any non-zero rc; logs `queue empty` at the end. Its
  header: `re-arm automerge-loop-l9.sh after each merge; stop on STOP/TREE-DIFF (2) or cap; log merges to amrun.log`.
- It is started by the signer timer each round when the queue has a line, `AMRUN-STOPPED` is absent, and `pgrep -f
  'bash /var/tmp/lane-nine/amrun.sh'` finds nothing — confirmed, [STAGE89/autosign-timer.sh:16-18]. That probe can match
  unrelated shell text; the log records `started amrun.sh (L9 by hand on XO GO: the timer's pgrep would have matched
  L9's watcher shell text)` — confirmed, [STAGE89/autosign-timer.log:289344].
- State at 10:1x AEDT 6 Dec — confirmed, [live]:
  - no `amrun.sh` process (`pgrep -af`);
  - `amrun.log` last written 09:45:27 AEDT with `22:45:27Z loop rc=5` (the 115-minute cap, after refusing `change-revision-fe01f8b82 chain
    order: change-revision-99c1dd072 must merge first` every 2 minutes);
  - the integration queue has 2 lines, so the signer's next round should start it again;
  - `AMRUN-STOPPED` is absent; the last cleared copy `AMRUN-STOPPED.cleared-20261205T194918Z` holds `2026-12-05T16:56:41Z
    loop rc=2: … STOP change-revision-bd0bd6289 merge step: … fixes_#85210` (a closing keyword in a PR body);
  - totals in `amrun.log` (137 lines): 11 lines with `AUTOMERGED`, 6 with `rc=5`, 1 with `rc=2`.
- While `AMRUN-STOPPED` existed the signer logged `runner STOPPED … NOT restarting until a human removes …` once a
  round, 13 times; the stop lasted from 16:56:41Z to 19:49:18Z on 5 Dec with no other alert — confirmed,
  [STAGE89/autosign-timer.log, `grep -c 'runner STOPPED'` = 13; lines 284909-288206].
- The model manager as designed — confirmed, [MP:147-152,159-160]:
  - model and form: `a train manager, an Opus session (claude-opus-5-5) as its own service, independent of the harness
    and of any crew session, on a short cycle and on a watchdog flag`;
  - D-8 inputs and decisions: reads queues, slot locks, row logs, signer rounds, load and watchdog flags; decides
    scheduling and triage;
  - D-9 allow-list: `move/cancel/requeue a WAITING row, reorder a queue or PRIO-PRS, restart a dead train service,
    place a hold and lift its own. NEVER: sign, merge, change the bar/signer/a train script, touch a RUNNING row,
    start/stop/terminate a machine, lift a hold placed by` anyone else; run as `claude -p` in an empty directory with
    `--strict-mcp-config` and only the hands tool;
  - D-10: the train runs unchanged with the manager off; one decision log; one switch file;
  - D-11: a shadow day, then the measured monthly cost to the operator, then hands;
  - order: `after D-2..D-5`.
- Cadence: nothing more specific than `on a short cycle and on a watchdog flag` [MP:147].
- Nothing is built — confirmed (negative):
  - `find /var/tmp -maxdepth 3` for names containing `watchdog`, `train-manager`, `trainmgr` or `model-run` returns
    only the harness's own memory-watchdog file [live];
  - `ls RR STAGE89 | grep -i -E 'model|mrm|manager|opus|watchdog|qmgr'` returns nothing relevant [live];
  - `git ls-tree -r --name-only origin/main | grep -i -E 'watchdog|train[-_]manager|model[-_]run'` returns no train
    watchdog or manager [live];
  - `systemctl --user list-unit-files | grep -i -E 'watchdog|manager|train'` lists only the nine disabled `train-*`
    units [live].

### Inferences
- The manager depends on D-4 (cut-over, not started beyond installing files) and D-5 (watchdog, not started), so it
  cannot arrive before those.
- The 5 Dec stop (2 h 53 min without an integration merge, found by a person reading a log) is the kind of failure the
  watchdog and manager are meant to catch. Today detection depends on a person or the observer session reading
  `STAGE89/AMRUN-STOPPED`.

### Gaps
- A D-8 design draft could exist in a lane's private directory deeper than the three levels of `/var/tmp` searched.

## 9. Single points of failure and coupling that can be proven from the code

### Takeaway
The control plane is one machine, one GitHub login and API quota, one ssh key and agent, and a set of unsupervised
loops whose deliberate stops raise no alert. Three of them still live in the agent harness's cgroup. Correctness relies
on duplicated hard-coded maps, on in-place edits of running code, and on polling over ssh and the GitHub API at a high
rate; every read failure is turned into delay.

### Cited Findings
1. **Harness coupling.** The signer timer, the union prune loop and the build ssh agent run in
   `nostromo-stack-…scope` — confirmed, [live: `ps` cgroup]. A stack crash on 4 Dec gave `no main merge for about 8 h`
   [RR/PROGRAM-D-INVENTORY.md:9].
2. **A reboot loses the loops.** Every running train unit's `FragmentPath` is under `/run/user/1000/systemd/transient/`
   — confirmed, [live: `systemctl --user show … -p FragmentPath`]; three have `Restart=no`.
3. **Silent deliberate stops.** Main-loop exit 2 (TREE-DIFF) or 7 (foreign tip) ends the unit with exit 0 and no
   restart — confirmed, [live: unit `ExecStart`], [RR/automerge-loop2.sh:13,23]. Integration `AMRUN-STOPPED` blocks
   every integration merge until a person deletes a file — confirmed, [STAGE89/autosign-timer.sh:16]. The slot mover exits
   6 on a lost move [RR/slot-mover.py:762]. No watchdog exists (section 2).
4. **State under `/tmp`.** The launcher helpers every lane launcher sources (`/tmp/lane_six/lp.sh`,
   `/tmp/lane_six/queue-X-l1-rows-run.sh`), every lane launcher script, the main loop's output file, the locks
   `/tmp/l9-amrun.lock`, `/tmp/l9-autosign-timer.lock` and `/tmp/l6-arm_worker-par-i{1,2}.{a-d}`, the switch
   `/tmp/lane_six/rule3-hold`, and per-PR sim files — confirmed, [LANE_SIX/postcut-rows-343.sh:24], [STAGE89/amrun.sh:3],
   [STAGE89/autosign-timer.sh:7], [RR/arm-par.sh:4], [STAGE89/launch-missing.sh:14], [RR/automerge.sh:54]. The change log calls
   `/tmp` a tmpfs (`XO MINOR: /tmp is tmpfs`) and a durable copy with a restore unit was added on 5 Dec
   [RR/CHANGES.md, entry 2026-12-05T19:12:21Z]; but `df -T /tmp` shows ext4 on the root disk today — confirmed, [live:
   `df -T /tmp /tmp/lane_six`]. The two sources conflict; whether `/tmp` is emptied at boot was not established.
5. **GitHub API dependence, one shared quota.**
   - Per main round and queue line: 1 call in `qprune-merged.sh` [RR/qprune-merged.sh:8]; in `automerge.sh` 1 view + 1
     per chain-order parent + 1 check rollup [RR/automerge.sh:22,35,52]; the signer re-check; in `merge-pinned.sh` 1
     view + the merge + 1 view [RR/merge-pinned.sh:9,41-42].
   - Per chain run: `gh pr list --state open --limit 1000`, failing closed if the list is empty or reaches 1,000
     [STAGE89/union-chain.sh:114,120].
   - Per signer round: about 170 `gh pr view` calls, although the list call already fetched the same data
     [S:1889,2028] (sub-read).
   - Per mover round: one head read per cover or gate row, cached 60 s [RR/slot-mover.py:286-294].
   - Per lane launch: a head read before and after the pick [RR/lane_six-durable/lp.sh:12].
   - Autocover: one open-PR list per pass with `--limit 400` [RR/autocover.sh:59].
   - Quota remaining at 10:1x AEDT: core 3,672, graphql 4,228 [live: `gh api rate_limit`].
   - A lost reply reads as a failed merge: on 3 Dec GitHub merged a PR and answered 502, leaving `STOP` and no
     `AUTOMERGED` line, so the tip guard read the tip as foreign (the observer's note; not re-verified) [memory note
     `train-optimise-not-stabilise.md`].
6. **ssh in the hot path.** Every picker call opens one ssh per host [RR/slotpick.sh:132-135]; launchers call it every
   30 s (92 launcher units active; about 105 refused calls a minute in the ledger sample). `union-status.sh` on a
   PENDING tree, `union-dead.sh`, `union-started.sh`, `poll-detached.sh`, `ec2-cancel-queued.sh`, the mover's
   `poll_states` and `rampg-avoid-sync.sh` each open an ssh per call — confirmed, each file. All use one key through
   one agent socket [RR/ssh-interim.sh:6].
7. **ssh inside read loops.** A cancel helper's ssh once consumed the rest of the queue from stdin and `cut the main
   chain to ONE member that round`; the fix is `exec </dev/null` and `</dev/null` on helpers — confirmed,
   [STAGE89/union-chain.sh:14,122-123], [STAGE89/union-check.sh:7], [STAGE89/union-prune.sh:9,20]. The main loop reads its queue on
   fd 3 [RR/automerge-loop2.sh:19-20,45].
8. **No single-instance lock on the main merge loop or the mover today** — confirmed,
   [RR/PROGRAM-D-INVENTORY.md:24-25], [live: `RR/loop-locks` empty].
9. **Duplicated hard-coded maps and addresses.** The slot→host map in seven files; host IPs in `ssh-interim.sh:3`,
   `poll-detached.sh:4`, `ec2-cancel-queued.sh`, `hostselchain-par.sh:7`; the fleet login in `launch-missing.sh:19`;
   an earlier build host's address was not an Elastic IP and its env file now fails closed
   [/var/tmp/build-train/ec2/env.sh:3-8] — confirmed.
10. **Mover and chain conflict.** A moved union row was relaunched by the chain as a second copy, so the mover never
    moves a union row: `l9union row: never moved (XO 3 Dec, duplicate-union guard)` — confirmed,
    [RR/slot-mover.py:358-359]. A union's slot is therefore fixed at launch.
11. **Queue-order sensitivity.** A no-union merge out of turn `voids the chained unions of every line AHEAD of it`
    (fixed by the "turn" rule) — confirmed, [RR/automerge.sh:69-72]; a member that becomes eligible ahead of in-flight
    members makes the pruner stop their unions, so new lines are placed behind the last in-flight one by hand
    [RR/CHANGES.md:258].
12. **Row launching inside the signer loop** blocks signing for up to 8 × 180 s a round — confirmed,
    [STAGE89/autosign-timer.sh:15], [STAGE89/launch-missing.sh:13,23].
13. **A process-name probe decides whether the integration runner is alive** (`pgrep -f`), with one recorded false
    match — confirmed, [STAGE89/autosign-timer.sh:17], [STAGE89/autosign-timer.log:289344].
14. **Signer failure modes** (sub-read): the per-PR loop has no exception guard, so one bad PR would abort the pass
    [S:1904-2069]; verdicts and the cache are written only at the end, so an abort or the 1,500 s timeout loses the
    round's output and `launch-missing.sh` then reads a round with no reasons [S:2071,2089]; an ssh, GitHub or fetch
    failure becomes a refusal that withdraws queued heads [S:1925,2028-2029,1933,2039]; the timer's lock descriptor is
    inherited by launcher children.
15. **Picker ledger.** A 600-line file shared by pick records and log lines (section 5).
16. **In-place edits of running code.** The signer was replaced at 20:49:59Z and 22:42:07Z on 5 Dec and again at 09:42
    AEDT on 6 Dec while its timer ran — confirmed, [RR/CHANGES.md, entries of those times], [live: `stat`]. The picker
    was swapped six times on 5 Dec, twice with an automatic revert [RR/CHANGES.md:951-975].
17. **Untested tree on the tip with batches.** A landed prefix is an untested tree until the batch tail lands; a
    45-minute stall writes `HOLD-INTEGRATION` — confirmed, [STAGE89/union-chain.sh:79-87].
18. **The fleet box is shared with the agents.** Its load average at 10:09 AEDT was 26.7 on 12 cores — confirmed,
    [live: `uptime`]; every control loop and every `git merge-tree`, anchor check and page regeneration of the
    pre-merge sim runs there [RR/premerge-sim.sh:30-32].
19. **Rows survive a fleet-box outage but are orphaned.** Rows run detached on the host (`setsid -f nohup`)
    [RR/detached-rr.py:65-67]; the build hosts `schedule nothing themselves` (the observer's note), so finished rows
    wait until the loops return.

### Inferences
- The dominant coupling is temporal: a chain of independent polls (60 s, 60 s, 23 to 40 min, 120 s, 60 s) with no
  event passed between them. A stage that stops is noticed only because the next stage goes quiet.
- The fail-closed choices are consistent (unreadable → refuse). That protects correctness and converts every transient
  GitHub or ssh error into delay: a chain run that cannot read the open-PR list writes no chain and its marker does
  not advance [STAGE89/union-chain.sh:120], [STAGE89/union-prune-loop.sh, `marker not advanced`].

### Gaps
- GitHub secondary rate limits and the true calls-per-hour of the whole train were not measured.

## 10. Every tunable found (name, current value, file)

### Takeaway
There are over a hundred tunables, almost all as shell-variable defaults inside the live scripts or as one-line flag
files in `RR/`. None is in a single configuration file, and several were changed and reverted within hours on 5 Dec.

### Cited Findings
Confirmed at the cited line unless marked "(sub)" = sub-read.

**Merge loops**

| Name | Value now | Where | Meaning |
|---|---|---|---|
| round sleep (main) | 60 s | [RR/automerge-loop2.sh:47] | pause between rounds |
| loop cap (main) | 6,900 s | [RR/automerge-loop2.sh:8] | exit 5; the unit restarts it |
| `AML_WAIT_MAX` | 5,400 s | [RR/automerge-loop2.sh:40], [RR/automerge-loop-l9.sh:29] | a waiting refusal becomes a chain skip |
| `AML_WAIT_MAX_CHAIN` | 14,400 s | same lines | the same, for a pending union |
| chain-skip lifetime | 900 s | [STAGE89/union-chain.sh:142] | a refused member is left out of the chain |
| signer re-check timeout | 300 s | [RR/automerge.sh:42-43] | before the merge |
| `L9_REASK_SECS` | 20 s × 3 | [RR/automerge.sh:123-124] | re-ask on `mergeable UNKNOWN` |
| `AML_SLEEP` (integration) | 120 s | [RR/automerge-loop-l9.sh:35] | round sleep |
| `AML_SECS` (integration) | 6,900 s | [RR/automerge-loop-l9.sh:6] | loop cap |
| queue-prune gh timeout | 30 s | [RR/qprune-merged.sh:8] | per line |
| tip guard `ls-remote` timeout | 60 s | [RR/main-tip-guard.sh:16] | – |

**Signer**

| Name | Value now | Where | Meaning |
|---|---|---|---|
| round period | 600 s, minimum sleep 60 s | [STAGE89/autosign-timer.sh:19] | nominal |
| signer pass timeout | 1,500 s | [STAGE89/autosign-timer.sh:12] | – |
| PR list limit | 200 per base (timer); 400 (signer) | [STAGE89/autosign-timer.sh:10]; [S:1889] (sub) | – |
| launch-missing cap / timeout | 8 per round / 180 s each | [STAGE89/autosign-timer.sh:15], [STAGE89/launch-missing.sh:9,23] | – |
| subprocess and ssh-collect timeout | 200 s | [S:44] (sub) | – |
| `SKIP_MAXAGE` | 1,800 s | [S:1760] (sub) | skip-cache age limit |
| `HOLD_SKIP_DAYS` | 7 | [S:1760] (sub) | old held PRs not graded |
| `T_CODE_EXT` | 8 extensions | [S:1219] (sub) | what counts as code |
| `CWT_FIX_PRS` | `(15195, 15212, 15146)` | [S:278] (sub) | union deferral precondition |
| `GATE_SUCCESS_MAP` / `SELFTEST_STRICT` | 27 / 25 entries | [S:178-233,396-448] (sub) | exact pass lines |
| doc-links timeout | 600 s | [S:1080] (sub) | per docs PR |
| fetch retry | one, after 5 s | [S:1794] (sub) | – |
| printed reasons / notes per PR | 8 / 4 | [S:2091-2092] (sub) | also what launch-missing sees |
| arm baseline | `HA/l6-15029-res-worker_b.json` | [S:23] (sub) | excuses identical failures |
| `PER_PR_EXCLUDE` | two cluster-mode labels | [RR/gated-rows.py:65] (sub) | never required per PR |
| `NOT_ARM` | 4 scripts | [RR/gaterow-need.py:10] | gates needing their own row on main |
| `HEAVY` CI checks | 3 name patterns | [RR/ci-grade.py:24] | unfinished ones are dropped |

**Union chain, check, prune**

| Name | Value now | Where | Meaning |
|---|---|---|---|
| prune loop sleep | 120 s | [STAGE89/union-prune-loop.sh, last line] | – |
| chain / prune run timeout | 900 s each | [STAGE89/union-prune-loop.sh] | – |
| stuck: PENDING age | 30 min, re-check at most every 10 min | [STAGE89/union-prune-loop.sh, `stuck()`] | forces a chain run |
| `UNION_CHAIN_MAX` | 10 | [STAGE89/union-chain.sh:24] | members per chain |
| `UNION_MAIN_INFLIGHT` | 3 | [STAGE89/union-chain.sh:58] | live main unions |
| `UNION_CHAIN_LAUNCH_MAX` | 3 (integration); the in-flight cap (main) | [STAGE89/union-chain.sh:60] | launches per run |
| `UNION_BATCH_N` | 4 (integration) | [STAGE89/union-chain.sh:72] | batch size |
| `UNION_MAIN_BATCH_N` | 4, inert (flag absent) | [STAGE89/union-chain.sh:77-78] | main batch size |
| `UNION_BATCH_STALL_S` | 2,700 s | [STAGE89/union-chain.sh:85,100] | untested-prefix hold |
| `UNION_DEADCHK_S` | 1,800 s | [STAGE89/union-chain.sh:163] | dead check after |
| `UNION_PENDCAP_S` | 5,520 s | [STAGE89/union-chain.sh:170] | run cap since start |
| `UNION_DEAD_QUIET_S` | 600 s | [STAGE89/union-dead.sh:11] | log quiet = dead |
| in-flight window | 720 min | [STAGE89/union-chain.sh:63] | status-file age counted as live |
| `UNION_PEAK_G` / `UNION_MARGIN_G` | 5 / 10 G | [STAGE89/union-check.sh:72] | free space for a whole-workspace union on a light slot |
| `UNION_SHM_FLOOR` | 101 (disabled) | [STAGE89/union-check.sh:122] | `/dev/shm` wait |
| `UNION_GH_TIMEOUT` | 20 s | [STAGE89/union-check.sh:108] | – |
| union host-read timeout | 40 s | [STAGE89/union-check.sh:75] | – |
| prune: cancelled-but-started sweep | 180 min | [STAGE89/union-prune.sh:48] | – |
| prune: chain lock wait | 900 s | [STAGE89/union-prune.sh:14] | – |
| `UNION_CWT_PRS` | `15195 15212` | [STAGE89/union-check.sh:105] | PRs that switch the step on |

**Picker and launchers**

| Name | Value now | Where | Meaning |
|---|---|---|---|
| `RR/LOAD-HOLD` | 90 | [RR/slotpick.sh:153] | 5-minute load hold |
| `SLOTPICK_JOB_MIN` | 15 min | [RR/slotpick.sh:63] | score per queued job |
| `SLOTPICK_COLD_MIN` / `_WORKER_B` | 0 / 0 | [RR/slotpick.sh:63,65] | cold-target penalty |
| `SLOTPICK_HOT_LOAD_X10` / `SLOTPICK_HOT_IOWAIT` | 13 (1.3 × cores) / 20 % | [RR/slotpick.sh:142] | hot host |
| `SLOTPICK_HOT_MIN` | 600 min | [RR/slotpick.sh:232] | penalty for a database row on a hot host |
| `SLOTPICK_HOST_GAP_S` | 120 s | [RR/slotpick.sh:195] | gap between starts on a host |
| `SLOTPICK_HOST_GAP_LOW_S` | 20 s | [RR/slotpick.sh:198] | gap when the load is low |
| `SLOTPICK_GAP_FLOOR_LOAD` | 48 | [RR/slotpick.sh:198] | "low" threshold (60 tried and reverted on 5 Dec) |
| `SLOTPICK_CHARGE_S` / `SLOTPICK_PICK_CHARGE` | 300 s / 10 | [RR/slotpick.sh:195] | load added per recent pick |
| `SLOTPICK_STALE_MIN` | 45 min | [RR/slotpick.sh:245] | skip long holders |
| recent-pick window | 90 s | [RR/slotpick.sh:229] | counts as a waiter |
| `SLOTPICK_LOCK_WAIT` | 90 s | [RR/slotpick.sh:185] | ledger lock |
| host read | 40 s, 2 tries | [RR/slotpick.sh:133-135] | – |
| ledger length | 600 lines | [RR/slotpick.sh:264] | – |
| `RR/TL-CAP` | 5 (window 300 min) | [RR/slotpick.sh:132,174] | tests-lane rows per host |
| heavy / heavy-OK slot lists | `g a c 0 1 n b d 2c 2g h i p x` / `j k q r s y z e f` | [RR/slotpick.sh:32,37] | – |
| ordered picker: age-up 10,800 s; waiter stale 120 s; class-4 cache 1,800 s | inert (flag absent) | [RR/slotpick.sh:77-79] | – |
| `SLOTPICK_HOLD_SLEEP_S` | 60 s | [RR/slotdefault.sh:25] | re-pick interval |
| `SLOTPICK_HOLD_WAIT_S` | 14,400 s (0 for unions and covers' first try) | [RR/slotdefault.sh:23], [STAGE89/union-check.sh:122] | give-up |
| launcher pick loop | 480 × 30 s | [RR/lane_six-durable/lp.sh:8,13] | – |
| `LP_YIELD_S` | 30 s; horizon 20 min | [RR/lane_six-durable/lp.sh:9] | launchers yield to covers |
| `LPG_FRESH_S` / `LPG_OPEN_S` / `LPG_TICK_S` / `LPG_DROP_MIN` | 120 s / 180 s / 5 s / 20 min | [RR/yield-governor.sh:12-13] | cover window / open window |
| `AUTOCOVER_WAIT_S` | 14,400 s | [RR/autocover.sh:49] | a cover waits for a slot |
| autocover pass timeout / sleep | 600 s / 60 s | [RR/autocover-loop.sh:4] | – |
| gates per row | at most 9 | [LANE_SIX/postcut-rows-343.sh:4] | ssh argument limit 131,072 bytes |

**Slot mover**

| Name | Value now | Where | Meaning |
|---|---|---|---|
| `QUEUED_MIN_S` / `PERIOD_S` / `CAP_S` / `MAX_AGE_S` | 120 / 60 / 6,900 / 21,600 s | [RR/slot-mover.py:16] | may move after / round / exit 5 / ignore older |
| `REPEAT_MOVE_S` | 1,800 s | [RR/slot-mover.py:326] | anti-churn |
| `HOT_MIN_S` | 30 s | [RR/slot-mover.py:327] | move sooner off a held host |
| `PRIO_MAX_MOVES` | 3, log-only unless `RR/PRIO-MOVE-LIVE` | [RR/slot-mover.py:401-402] | priority moves |
| head cache / gh timeout | 60 s / 20 s | [RR/slot-mover.py:287-290] | – |

**Rows on the host**

| Name | Value now | Where | Meaning |
|---|---|---|---|
| `BUILD_TRAIN_REMOTE_RUN_TIMEOUT` | 21,600 s; 43,200 for long gate rows | [SD:scripts/build_train.py:14915], [RR/queue-X-gaterow.sh:32] | per-row timeout |
| `BUILD_TRAIN_JOBS` | 16 or 12 per slot (repo default 2) | [RR/slotj-q.sh:2], [SD:scripts/build_train.py:130] | cargo jobs |
| `RUSTC_SEM_N` / `RUSTC_SEM_MIN_GB` | 48 / 24 | [BT/rr/rustc-sem.sh:7] (sub) | rustc per host / memory floor |
| `SAMPLECI_TEST_LANES` / `SAMPLECI_TEST_LANE_WAIT` | 10-33 / 1,800 s | [RR/slotj-q.sh:4] | test-lane pool |
| `RUST_TEST_THREADS` | 1 | [RR/slotj-q.sh:4] | – |
| `L6_NX_SLOTS` | 12 | [BT/rr/queue-X-gated-nx.sh:24] (sub) | nextest slots for feature-gated rows |
| `FSL_LANE_BANDS` | 4 | [RR/slotj-q.sh:4] | – |
| `L6_NEED` / `L6_CAP` | 45 G / 175 G (80 / 260 for nextest rows (sub)) | [RR/slotj-q.sh:4] | free-space need / target cap |
| `L6_SHM_FLOOR` | 85 %, wait up to 1,800 s | [RR/slotj-q.sh:4] | – |
| `CHECK_TESTS_LANE_BATCH` | 100 if host free ≥ 200 G | [RR/slotj-q.sh:4] | – |
| `CARGO_INCREMENTAL` | 0 | [RR/slotj-q.sh:4] | – |
| `L6_CAP_N` | 3 | [RR/l6cap.sh:4,17] | RAM PostgreSQL concurrent fresh users |
| RAM PostgreSQL `max_connections` | 3,000 (disk fallback 300) | [HBH:157,178] (sub) | – |
| `BVM_TICK` / stale heartbeat | 10 s / 5 min | [SD:scripts/build-vm-queue.sh:19,78] (sub) | slot queue |
| `LC_BAND_WAIT_SECS` | 7,200 s | [SD:scripts/ci-isolated-test-runner.sh:584] (sub) | band claim wait |
| arm locks per host | 4 + 1 guest | [RR/arm-par.sh:5], [RR/guest-intake.py:20-22] | parallel arms |
| `L6_ARM_PAR` | 4 | [BT/arm_worker/l6-docsgate-exec-par.py:9] (sub) | gates in parallel per arm |
| arm ssh cap / gate timeout / long gate | 7,200 / 900 / 2,700 s | [HA/hostselchain-par.sh:35]; (sub) [BT/arm_worker/l6-docsgate-exec-par.py:88,28] | – |
| arm start load | under 90 | [LANE_SIX/arm-first-seq-noc.sh:9] | – |
| `STOP_GRACE` | 180 s | [RR/ec2-stop-started.sh, comment at line 13] | wait after TERM |

**Guest path, sync, services, GitHub**

| Name | Value now | Where | Meaning |
|---|---|---|---|
| `GUEST-CAPS` | `inflight 1`, `rows 2` | [RR/GUEST-CAPS] | – |
| `GUEST_INTAKE_GRACE_S` | 1,200 s | [RR/guest-intake.py:24] | – |
| intake loop | `timeout 900`, `sleep 120` | [live: unit `l6-guest-intake`] | – |
| verdict timer | 5 min, `RuntimeMaxSec=4min 40s` | [live: unit `l9-ca2-verdict`] | – |
| rampg sync | 30 s, read timeout 60 s | [RR/rampg-avoid-sync.sh:9,16] | – |
| `TRAIN_STOP_WAIT_S` | 600 default; per unit 300 to 1,560 | [RR/one-copy.sh:15], [UNITS/train-*.service] | graceful stop (units not in use) |
| heavy CI schedule | `0 0,12 * * *` | [SD:.github/workflows/ci.yml:33] (sub) | twice-daily full lanes |

### Inferences
- Several tunables encode the same quantity in different places: the load hold of 90 is in `RR/LOAD-HOLD` and also
  hard-coded in `arm-first-seq-noc.sh:9`; the 115-minute cap is in three loops. Changing one does not change the
  others.
- Two tunables are mis-sized against measured behaviour: `SKIP_MAXAGE` (1,800 s) against a 23 to 40 minute signer
  round, and the launch-missing timeout (180 s) against a picker that holds for longer than that.

### Gaps
- Tunables of the older runner and train2 (`BUILD_TRAIN_SCOPE`, `BUILD_TRAIN_FAST_PATH`, `TRAIN2_MEMBER_CAP` and
  others in `PilotProcess.md` and `OwnerRun.md`) are not listed because those runners are not the live path.
- Host-side values (`slot-redis.sh` ports, the RAM PostgreSQL configuration actually in force) were not read on the
  hosts.

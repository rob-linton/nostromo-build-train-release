# The disk janitor

Written 12 Dec 2026 (UTC). State on that day: **built and tested, not installed**. Code: `train/bin/disk_janitor.py`.
Units: `train/units/train-disk-janitor.service` and `.timer`. Tests: `train/tests/test_disk_janitor.py`,
`train/tests/disk-janitor-mutants.py`. Proposed alert: `train/patches/janitor-silent/`.

## History, in three lines

- Until 12 Dec 2026 the only cleaner of a build host's whole disk was a hand-started loop on the fleet box
  (`/tmp/lane_six/l6-reclaim-loop.sh`, calling `l6-reclaim-idle.sh` on the host every 120 s).
- It died when the fleet box rebooted at 11:24Z on 11 Dec 2026 and nothing started it again; worker_b then lost about
  2,760 GB of free space in 25 hours. Every other cleaner is a row emptying its own target at its own start.
- The operator, 12 Dec 2026: [private quotation omitted] The old loop cleaned one of each slot's two targets, only
  on idle slots, only over 40 GB, and skipped the pass whenever load1 was over 80 (394 of its 931 worker_b passes in
  its log on 12 Dec). It never looked at the offload keys, the arm worktrees or the host's temp folders.

## The baseline: the census of 13 Dec 2026 (about 13:48Z on 12 Dec; read by the coordinator, not by the janitor)

worker_b, disk 7,935 GB, 5,425 GB used (68%).

| What | Measured | Scope that covers it |
|---|---|---|
| Slot targets `remote-target-l6` | 2,531 GB over 30 slots, before that night's hand cleaning of five (71 to 143 GB each as a rule; one at 563 GB after a whole-suite API build) | `budget` |
| Slot targets `remote-target-guest` | 516 GB over 32 slots (15 to 28 GB each); the old loop never looked at them | `budget` |
| `~/offload/<key>/` | 1,836 GB in 309 keys | `offload` |
| `~/gatearm/` | 533 GB: 467 `wt-<PR>-par` worktrees (525 GB, median 1.14 GB), `wt-offslot-*`, `wt-l9-embedwarm`, `wt-l7urs-par`, and `target-sampleci-embed` (8 GB) | `gatearm` (the target: `budget`) |
| A leftover `remote-target-l6.reclaim-<stamp>` | 171 GB | `reclaim` |
| `~/rampg-evidence` | 93 GB, one capture from 1 Dec | `owners` (listed) |
| `~/review_lane` (raw 21 GB, lab-deb 18 GB, l1-lk 5 GB, logs) | 56 GB | `owners` (listed); logs never |
| Slot `remote-wt` | 30 GB (kept worktrees since 13:41:55Z on 12 Dec: one a target a slot, about 1.1 GB each). On 26 Dec 2026: 591 GiB, 508 row worktrees, 449 of them of ended rows (377 of the 527 rows stopped in 20 h left theirs) | kept: never; orphans: `worktrees` |
| Slot `remote-clone` | 30 GB | never |
| `/tmp` | 207,087 entries; at least 61 GB in the first 25,451 measured; 15,000 to 25,000 new a day since the boot of 1 Dec | `tmp` |
| `/var/tmp` | 1,148 entries, 9 GB | `tmp` |
| Older lane families and `ucheck-*` | under 10 GB together | `owners` (listed) |

## Scopes: each kind of deleting is switched on by itself

The reviewer's ruling of 13 Dec 2026. A scope that is off plans nothing and deletes nothing.

| Scope | What | Shipped |
|---|---|---|
| `reclaim` | leftovers a cleaner renamed aside and never finished deleting | **on** |
| `offload` | dead offload keys | **on** |
| `gatearm` | dead check-arm worktrees | **on** |
| `worktrees` | orphan row worktrees of idle slots | off; **on in the live conf since 26 Dec 2026, 21:28 AEDT (A313)** |
| `owners` | stale families and evidence folders: listed; one goes only when the allow file names it | off |
| `budget` | warm targets of idle slots, over 50% of the disk used | off |
| `tmp` | dead entries of the host's `/tmp` and `/var/tmp` | off |

- A pass takes the scopes that are on in that order. **The first deleting run is `reclaim`, `offload`, `gatearm`,
  in that order, and nothing else.**
- The timer's scopes are the `scopes` line of `~/train-v3/disk-janitor.conf` (for example
  `scopes = reclaim offload gatearm budget`); with no such line, the shipped three. `--scope a,b,c` or `--scope all`
  on the command line overrides it for that run. A word that is no scope is refused.
- The dry list has one list a scope, and says for each scope that is off how many paths it left unplanned.
- **`budget` is ON since 24 Dec 2026 16:18:05Z** (A253; settings `~/train-v3/disk-janitor.conf`: load ceiling 240, 30 min pick guard), and
  `l6-reclaim-loop.service` is stopped and disabled. Where this document says the old loop runs, that was before then.
- **Guest folders go after 24 h without a write since 25 Dec 2026 07:55 AEDT** (A257, settings revision-72cf1f52d, `guest_idle_h = 24`): only in an idle
  slot, only over 50% used, and then before every other warm target. The age is read again on the host just before the rename; an age that
  cannot be read keeps the folder. The code knows the setting, an older one does not: on the way back the settings go first.
- **`budget` replaces `l6-reclaim-loop`.** Enable it and stop that loop the same day: never two cleaners.

## One owner: never two cleaners of the same thing

The old loop (`l6-reclaim-loop.service`; lane 6 restarted it as that unit on 12 Dec 2026) cleans slot targets and
nothing else. The `budget` scope is what replaces it.

- **With `budget` off** (the shipped three scopes) the janitor and the old loop do not meet: no shipped scope
  touches a slot target. A leftover the old loop is deleting at that moment is named by its `rm` and is left to it.
- **With `budget` on**, an apply pass that has something to do and finds `l6-reclaim-loop.service` active, or a
  process named `l6-reclaim-loop`, `l6-reclaim-idle`, `i2-idle-clean` or `diskpass` here or on the host, touches
  nothing and records a failed pass ("another cleaner is running"). Stop that loop the day `budget` is enabled
  (lane 6 stops its own unit: `systemctl --user disable --now l6-reclaim-loop.service`). Never two cleaners.

## What a pass does

One pass per run, on the fleet box. The timer starts one every 10 minutes.

1. **Names in use** (only with scope `tmp`). On the fleet box: the `/tmp/<name>` and `/var/tmp/<name>` that the
   train's scripts name or build.
2. **Inventory.** One read-only bash script goes to the host over the train's own ssh route (`trainlib.ssh_host`,
   which runs `rr/ssh-interim.sh <host>` with the script on stdin, as `train-evlog` does). It prints JSON lines: free
   and total bytes, every top-level folder of `/home/builder`, every slot's lock (read twice, once each side of the
   `/proc` scan), the processes that name each folder (cwd, command line, `CARGO_TARGET_DIR`, open files), targets,
   worktrees, leftovers, offload keys, arm worktrees, the folders to ask an owner about, and sizes for the scopes
   that are on. It writes nothing on the host. `python3 train/bin/disk_janitor.py --print-inventory-script` prints it.
3. **References.** On the fleet box: which live script names each folder, key and arm worktree; what the HOLD files
   name; the store's queued and running rows; the picker's picks of the last 10 minutes; the offload locks; the
   check arms that are live.
4. **Plan.** `plan(inventory, config, references)`, a pure function, returns the ordered list of actions.
5. **Apply** (only with `--apply`). A second script holds only the planned actions. Each action is checked again on
   the host immediately before it acts. The text sent is kept in `~/train-v3/disk-janitor-last-apply.sh`.

A stopped host (`/var/tmp/lane-nine/HOST-STOPPED-<host>`) is not reached.

**Where "a live script" is looked for** (principle 1; never a `*.bak*` copy): `/var/tmp/example-lane/rr/*.sh` and
`*.py` (the slot scripts are there), `/tmp/lane_six/*.sh`, `/var/tmp/lane-nine/*.sh` and `*.py`,
`/var/tmp/example-lane/arm_worker/*.sh` and `*.py`, the user units in `~/.config/systemd/user/`, and this checkout's
`train/` code. If one of those folders cannot be read, nothing is called "unnamed" that pass: no offload key, no arm
worktree, no family and no temp entry goes, and the pass is a failed pass on record.

## The rule of each scope

### `reclaim`: leftovers

`<name>.reclaim-<YYYYMMDDTHHMMSSZ>` at the top of `/home/builder`, of a slot folder, of `~/offload` or of
`~/gatearm`: a cleaner renamed a folder aside and its delete never finished. Every pass, even inside a busy slot
(nothing can use a folder that was renamed aside). Not while a process names it: a delete may be running.
`rm -rf --one-file-system` at idle I/O priority.

### `offload`: dead offload keys

`scripts/buildtrain/offload/offload.sh` (product repo, read at `origin/main` on 12 Dec 2026) names a key
`<lane>-<first 8 of sha1 of the lane's worktree path>` and writes `~/offload/<key>/{wt,target,tmp,out}`. Each new
worktree of a lane makes a new key with its own cargo target, and nothing removes it. A run that comes back to a
removed key makes it again (`mkdir -p`, `git worktree add`) and builds cold.

A key goes, oldest first, when **all** hold:

- no process has it as cwd or as `CARGO_TARGET_DIR`, names it in its command line, or holds a file open in it.
  offload.sh's own ssh and rsync name a key without the home folder (`~/offload/<key>/wt`, `offload/<key>/wt/`), so
  a command line that says `offload/<key>` counts;
- no live script names the key (the folders above);
- nothing was written to the key folder or its four children for over 24 h;
- it is not protected: an exact key or a prefix ending in `*`, in `~/train-v3/disk-janitor-protect.txt` or in
  `offload_protect` in the policy. **Shipped: `offload_protect = l3*`**: lane 3's keys stay until lane 3 answers;
- no run holds the key's lock. offload.sh holds an exclusive `flock` on `/tmp/offload-<key>.lock` **on the fleet
  box** from before its push until it exits. An apply pass **takes** the lock of every key it will remove and holds
  it until the pass is over, so a lane that starts an offload of that key meanwhile waits ("another offload run of
  <key> is active") instead of meeting a half-removed key.

How: `wt` through `git worktree remove --force` on its clone when its `.git` is a file naming one, else it goes with
the key; the key is renamed aside and deleted. `refs/offload/<key>` in `~/sample_project` is left as it is. The four
offload slot locks on the host (`~/locks/offload-<n>.lock`) are not per key and are not read: their holder has its
cwd in the key's `wt`, which the scan sees.

### `gatearm`: dead check-arm worktrees

`~/gatearm/wt-<PR>-par` is a git worktree of `~/sample_project`, one a PR ever armed. The arm's own end removes it only
since 9 Dec 2026 and only on a normal end. An entry goes, oldest first, when **all** hold:

- no process has its cwd inside, names it, or holds a file open inside;
- its folder was last changed over 4 h ago (24 h until 24 Dec 2026; the observer, 23:09 AEDT);
- no arm unit for its PR is active on the fleet box (a read-only `systemctl --user list-units 'l6-guestarm-*'
  'l6-aa-*' 'l6-arm-*'`; the PR is the first number in the unit's name). If the units cannot be listed, or an active
  one has no PR in its name, no arm worktree goes;
- no marker `rr/guest-state/armed-<PR>-*` is under 600 s old;
- no live script names it outright, and it is not in the protect file or a HOLD file.

How: `git worktree remove --force` on the clone its `.git` file names (that is `~/sample_project`), never `rm`; then one
`git worktree prune` a clone a pass, after every removal. An entry git does not know as a worktree is left for a
hand look. `wt-offslot-*`, `wt-l9-embedwarm` and `wt-l7urs-par` follow the same rule without the PR tests: on 12 Dec
2026 no live script names `wt-l9-embedwarm` or `wt-l7urs-par`, so they go when a day old and unused. Put a name in
the protect file to keep it. `target-sampleci-embed` is a cargo target: it is the `budget` scope's.

### `worktrees`: orphan row worktrees

`review_lane-<slot>/remote-wt/<sha40>-<unixtime>`: older than the row limit plus 10 minutes (21,600 + 600 s, by its
name's time and its folder's time, whichever is newer); no process inside; no queued or running row at its commit;
no release row at its commit in 30 days; its slot idle. Through `git worktree remove --force` on the clone its
`.git` file names. Never `rm`.

**Kept worktrees** (`remote-wt/kept-<hash>`, with `.built` and `.lock` beside them; live on all 32 slots since
13:41:55Z on 12 Dec 2026) are their own family: counted in the dry list (count, and GB for idle slots), **never
removed**. When a slot's target is wiped its kept tree stays in place; the runner re-makes or reuses it by its own
`.built` rule. A kept tree whose slot folder is itself a dead family goes with that family, by the family's rule.

### `owners`: listed, never removed unasked

- **Stale families**: any other top-level folder that no live script names, no process names, and that has had no
  file activity to depth 3 for 7 days. Listed under "NEEDS OWNER CONFIRMATION" with a size. One goes only when its
  name is in `~/train-v3/disk-janitor-allow.txt`: its worktrees through git first, then renamed aside and deleted.
  The older families (`nostromo-l1..l5-<slot>`, `nostromo-<slot>`, `train-<slot>`, `ucheck-*`) fall out of that same
  test: the janitor holds no list of names to delete.
- **Folders with no reader in the code** (`ask_owner` in the policy: `rampg-evidence`, `review_lane/raw`,
  `review_lane/lab-deb`, `review_lane/l1-lk`, `review_lane/*.ec2b1-snapshot`): always listed with a size, and with
  "IN USE" when a process names one. `rampg-evidence`, a top-level folder, goes by the family rule when the allow
  file names it. The ones inside `~/review_lane` are only listed: the allow file does not reach inside the row logs'
  folder.

### `budget`: warm targets

The operator, 13 Dec 2026: [private quotation omitted]; on 26 Dec 2026: [private quotation omitted], set in `disk-janitor.conf` (start 65, stop at 60; A312). The table shows the defaults. One budget over the whole disk, as shares of the file
system's size **as the host reads it** (`df`: size, and the space a non-root writer can still use), not as fixed GB.

| Line | Disk used | On a 7,935 GB disk | What happens |
|---|---|---|---|
| Start | over 50% | under 3,968 GB free | Warm targets start to go |
| Restore | 45% | 4,364 GB free | Cleaning goes on to here, so one pass does not undo the next |
| Urgent | 85% | under 1,190 GB free | A delete goes ahead whatever the load. About where the `DISK` alert opens by level |
| The rows' own guard, and kept mode's own stop | 90% | about 800 GB free | An emergency brake, not the floor (`watchdog.py`, `DISK_GUARD_GB`) |

- Candidates: **both** `remote-target-l6` and `remote-target-guest` of every idle slot, and a cargo target in a
  worktree folder (`~/gatearm/target-sampleci-embed`) that no process names.
- **The longest-idle slot first.** Wiping a target makes that slot's kept worktree rebuild every shape once on its
  next row, so the slot least likely to be picked next is the cheapest to cool. A slot's last use is the newest of
  its lock file's time (the queue rewrites it at every start and end), its kept trees' `.built` marks (a row touches
  one at its end) and its targets' own times. Within a slot, the target least recently built into goes first.
- Everything the other scopes will free that pass counts toward the restore line first.
- The plan projects from measured sizes. The host does not trust the projection: it reads free space and size before
  every target and skips the rest once the disk is back at the restore line.
- Renamed aside (atomic), then deleted at idle I/O priority.

**A slot is idle when all of these hold:**

- its lock file `~/locks/BUILD-VM-IN-USE-<SLOT>.lock` exists, is readable and shows no `HOLDER` or `WAITING` line,
  on two reads with the `/proc` scan between them;
- no live **REUSE-HOLD** names one of its targets. Lane 6's form (installed 13:19Z on 12 Dec 2026,
  `rr/lintcut/gates34-sched.sh`, `g34_reusehold`): `~/review_lane/raw/reuse-hold/<main row tag>.hold`, one line
  `target=<a slot's target> tag=<row tag> written=<epoch> ttl=<s> cap=<written + 12 h>`. Live, as lane 6's own
  reclaim helper reads it: before the cap, and the row's log has no `DETACHED-END` yet, or its end plus the ttl
  (45 minutes) is still ahead, or there is no row log and written plus the ttl is still ahead. No hold lives past
  12 h after it was written, whatever its cap field says. **A hold file or hold folder that cannot be read, or a file
  that does not parse, holds every slot** (fail closed; lane 6's helper counts a malformed one as none) until the
  file itself is 12 h old. The janitor never removes a hold file;
- no process has the slot folder, or anything under it, as its cwd, in its command line or in `CARGO_TARGET_DIR`;
- the store's row list is under 10 minutes old and has no queued or running row on the slot;
- the picker's ledger (`rr/slotpick-recent.txt`) is readable and has no pick of the slot in the last 600 s.

The first three are read on the host and read **again on the host just before each action**, from a fresh read of
`/proc` for every action. The last two are known only on the fleet box, at plan time. For a target the host also
takes the target's own build lock (`<target>.buildlock`, `flock -n`) for the rename, and reads the slot lock once
more after the rename: if a row took the slot in that instant and has not made a new target, the target is put back.

**A row's share.** `--row-check <slot>` measures one slot's two targets and prints one line,
`JANITOR-ROW-SHARE slot=<s> used_gb=<n> share_gb=<n> verdict=OK|OVER|UNKNOWN`, with exit status 0, 3 or 4. The share
is 45% of the disk, less 500 GB for everything that is not a target, over the slots: about 96 GB on a 7,935 GB disk
with 32 slots. It ends no row. No launcher calls it yet: it is there for one to read.

What "under 50%" costs, on the baseline: 5,425 GB used is 68%, so about 1,850 GB must go to reach 45%. Dead offload
keys are at most 1,836 GB of that (less lane 3's, which are protected) and dead arm worktrees up to 525 GB, so the
three shipped scopes alone may bring the disk under the line once. After that the targets decide: 32 slots at 71 to
143 GB and 15 to 28 GB each hold about 3,050 GB, 38% of the disk, by themselves. With `budget` on, the janitor will
keep taking the longest-idle slots' targets, and those slots then build cold.

### `tmp`: dead temp entries

Top-level entries of `/tmp` and `/var/tmp` that the host user owns. An entry goes, oldest first, 20,000 a folder a
pass at most, when **all** hold:

- it was last changed over 24 h ago;
- no process has it, or anything under it, as cwd (`/proc/*/cwd`) or as an open file (`/proc/*/fd`); no unix
  socket is bound in it (`/proc/net/unix`); it is not, and does not hold, a mount (`/proc/mounts`);
- it is not a socket or a fifo, and not a regular file with `lock` in its name (slot locks live for days);
- its name is not on the keep list (`tmp_keep`: `l6-rampg*`, `l6-arm_worker-*`, `l6cap*`, `l6-rampg-fresh.*`, `eic-*`,
  `systemd-private-*`, `ssh-*`);
- no live script, HOLD file or protect-file line names it outright (`/tmp/test-lanes`, `/var/tmp/build-train`,
  `/tmp/lane_six`), and its name does not start with the fixed part of a name a script builds (`/tmp/l6-arm_worker-guest-$h`,
  `/tmp/l6-rampg-fresh.$$`, `mktemp /tmp/offload-pg.XXXXXX`). On 12 Dec 2026 that grep found 316 names and 149
  such starts;
- its name has no space or other odd character and no leading dot.

An apply pass reads only the folder itself: one `find -maxdepth 1` (one `lstat` an entry) and one read of `/proc`.
**Dry mode also measures** the dead entries of the next batch (`du`, 200 names a call, idle priority, inside the
measuring budget) and prints the 30 largest first. Every entry removed is written by name to
`~/train-v3/disk-janitor-tmp-removed.log`. `/dev/shm` is never a temp folder,
whatever the config says; nor are `/`, `/dev`, `/proc`, `/sys`, `/run`, `/home`.

## What it never deletes

- Anything in a slot that is not idle, and anything a process names.
- A `kept-*` worktree and its `.built` and `.lock` files. Any slot worktree whose name is not `<sha40>-<unixtime>`.
- A worktree at the commit of a release row (`rc*`, `cut*`, `pre-*`, `*pp`) launched in the last 30 days, and any
  path under `/home/builder` with `cut` or `release` in its name.
- A folder that looks like a worktree but that git does not know (no `.git` file naming a clone).
- An offload key written in the last 24 h, or an arm worktree in the last 4 h, one a process names, one a live script names.
- Any path named in a HOLD file in force (`/var/tmp/example-lane/rr/HOLD-*`, less the released, lifted and backup
  copies), any folder above such a path, and any path in `~/train-v3/disk-janitor-protect.txt`. Protect beats allow.
- `~/locks`, `~/review_lane` (the row logs the signer reads: this version deletes no log of any age), `~/train-v3`,
  `~/sample_project`, `~/offload` and `~/gatearm` as wholes, every dot-folder, every plain file at the top level of the
  home folder, a slot's `remote-clone` and its build-lock files, and any symlink under the home folder.
- `/dev/shm`.

## Pacing

The reviewer's ruling of 13 Dec 2026, after the first hand `--apply` was skipped for load (load1 100.79 against 80)
with the disk at 73% used. Load is not I/O.

1. **Load.** `reclaim`, `offload` and `gatearm` act at **any** load: neither the whole pass nor one of their actions
   is held by the load ceiling. The ceiling of 80 stays for the `budget` scope and for all measuring (`du`); the
   `worktrees`, `owners` and `tmp` scopes keep it too, as they had it. Past the urgent line (85% used) a `budget`
   delete goes ahead whatever the load, and its JSON line then carries `"override": "DISK-OVERRIDE", "used_pct",
   "load1", "ceiling"`; the pass record counts them (`overrides`). The marker concerns the `budget` scope only.
2. **The I/O scheduler.** Every delete runs under `ionice -c3 nice -n19`, but `ionice -c3` slows a delete only under
   the `bfq` scheduler; on `none` or `mq-deadline` (usual on NVMe) it does nothing. The acting script reads
   `/sys/block/<disk>/queue/scheduler` for the disk under the host root (a partition such as `nvme0n1p1` is resolved
   to `nvme0n1`) and puts the active scheduler and `"ionice_effective": true|false` in the pass record and in the
   first log line of the pass.
3. **The IO-BRAKE.** Before **each** action of any scope the host reads `/proc/pressure/io`, the line `some`, value
   `avg10`. Over 30 (`io_brake_avg10`): one `IO-BRAKE` line in the log (the value, the action's index), a 60 s sleep
   (`io_brake_sleep_s`), and another read. A brake that has not cleared in 600 s (`io_brake_max_s`), or by the time
   the pass's own 540 s are up (so, as shipped, after nine waits), **ends the pass cleanly**: what was done stays done, the rest is recorded as waiting, the result is "ended on IO-BRAKE". If the
   pressure file cannot be read there is no brake, the head of the pass says so once, and the load ceiling then holds
   for **every** action of that pass, the three scopes included (fail closed). The pass record counts `io_brakes` and
   `io_braked_s`.

Also:

- **Sizes are measured cheaply**: `du -sx` on candidates of the scopes that are on, one at a time, with a 120 s
  limit, never on a slot in use, never over the load ceiling, and for 120 s a pass at most. A size not measured in
  time reads "?"; the path is still taken in its turn.
- **One pass acts for 540 s at most** and then stops starting actions; the rest wait for the next pass, 200 actions a
  pass at most (`max_actions`; `--max-actions N` on the command line for one run). A delete cut short leaves a
  `.reclaim-<stamp>` folder, which goes first next time.
- **The summary line** an apply pass prints: free space before and after (GB, and GiB as `df -BG` shows them),
  actions done by scope, the GB freed by the before/after difference, `io_brakes`, the scheduler, elapsed seconds.
- **Units.** Sizes are printed in GB of 10^9 bytes, as the store and the watchdog count; `df -BG` shows GiB (2^30),
  so the disk df calls 7,935G reads 8,519.5 GB here. The dry head says both once. The policy keys on percentages.

## Policy and files

The policy is the `DEFAULTS` block at the top of `disk_janitor.py`. `~/train-v3/disk-janitor.conf` overrides it, one
`key = value` a line. A key the block does not have, or a value of the wrong kind, is ignored and printed.

| File (in `~/train-v3/`) | What it is |
|---|---|
| `disk-janitor.conf` | Policy overrides: `scopes`, `start_used_pct`, `restore_used_pct`, `urgent_used_pct`, `load_max`, `offload_protect`, `offload_idle_h`, `gatearm_idle_h`, `stale_days`, `tmp_idle_h`, `tmp_batch`, `tmp_keep`, `ask_owner`, ... |
| `disk-janitor-allow.txt` | Stale families their owner has confirmed, one name or path a line |
| `disk-janitor-protect.txt` | Never to touch, one a line: a path or pattern (absolute, `~/...`, or below `/home/builder`), an offload key or key prefix ending in `*`, `/tmp/<name>` for a temp entry |
| `DISK-JANITOR-OFF` | Present: an apply pass does nothing. It still runs and still writes its pass file |
| `disk-janitor.jsonl` | The first line of a pass is its head (scopes, disk, I/O scheduler, `ionice_effective`, free space, `io_avg10`); one line per `IO-BRAKE`; then one JSON line per action: `path`, `bytes` (or `count` for a temp batch), `reason`, `evidence` (as planned and as read on the host), `result`, `ts` (UTC), free space before and after |
| `disk-janitor-tmp-removed.log` | Every temp entry removed, by name, with host and UTC time |
| `disk-janitor.last` | The dead-man file: written by every apply pass, whatever it did |
| `disk-janitor-last-apply.sh` | The last acting script sent to a host |

An apply pass also makes `/tmp/offload-<key>.lock` on the fleet box for each key it removes, as offload.sh would.
Events in the store: `janitor.pass` (every apply pass) and `janitor.act` (every action).

## Reading the dry list

```
python3 train/bin/disk_janitor.py --dry --host worker_b --verbose --measure-budget 900
```

Dry is the default. It sends only the read-only inventory script, opens the store read-only and writes nothing, on
the host or on the fleet box. With no `--scope` it lists the scopes the policy has on; `--scope all` lists every one.

- **The head**: the share of the disk used, which scopes are on and off, the budget's two lines, how many slots are
  idle now, whether the store's rows and the picker's ledger were read, how many files the reference grep read, and
  which check arms are live. "NOT USABLE", "LEDGER NOT READ", "NOT COMPLETE" or "UNITS NOT LISTED" means nothing that
  depends on that input is listed.
- **SCOPE <name>**: one list a scope, in the order a pass takes them. Each action has its size (a temp batch its
  count), its reason and its liveness evidence. Under `owners`, "NEEDS OWNER CONFIRMATION" lists what only an owner
  can release; a line with "CAVEAT: <file>:<line> builds names of this shape" means no script names the folder, but
  that line builds names like it: read the line before allowing the folder.
- **TOTAL**, then one line for each scope that is off, the kept worktrees' count, and the row share.
- **LEFT ALONE** (`--verbose`): every candidate that stays, with the reason.

`--measure-budget 900` gives `du` 900 s instead of 120 (309 offload keys and 467 arm worktrees need it).
`--all-sizes` measures every idle target even under 50% used. `--json` prints the inventory, references and plan.

## Install

Not installed on 12 Dec 2026. The reviewer's order (13 Dec 2026), at a minute the observer names (`CLAUDE.md`,
"Changing the live train"):

1. **Merge** the branch, then **pull** the installed checkout: `git -C ~/src/build-train pull --rebase`.
2. **ONE `--apply` by hand**, reading the JSON log as it goes. It runs the scopes the policy has on: `reclaim`,
   `offload`, `gatearm`.

```
python3 -B ~/src/build-train/train/bin/disk_janitor.py --apply --host worker_b --verbose --max-actions 50
tail -n 60 ~/train-v3/disk-janitor.jsonl
```

3. **Read back free space**: `cat ~/train-v3/disk-janitor.last` (free bytes after the pass), against the host page.
4. Check linger, which every unit of the train relies on to start at boot without a login:
   `loginctl show-user $USER -p Linger` must print `Linger=yes`.
5. Copy the two unit files, **enable the timer**, and **read back** the timer list:

```
install -m 0644 ~/src/build-train/train/units/train-disk-janitor.service ~/src/build-train/train/units/train-disk-janitor.timer ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now train-disk-janitor.timer
systemctl --user list-timers train-disk-janitor.timer --no-pager
```

6. **The old reclaim loop (`l6-reclaim-loop.service`) keeps running** until the `budget` scope is live, and
   retires the same day: never two cleaners of the same thing ("One owner", above).

**After a reboot it comes back by itself.** The timer is `WantedBy=timers.target`, so once enabled the user manager
starts it at every boot (linger on). It is `Persistent=true`, so a pass missed while the box was down runs at once.
The service is a oneshot that only the timer starts. `test_disk_janitor.py` fails if any of those is missing.
`systemd-analyze --user verify` passes on copies of the two files (12 Dec 2026, without installing them).

Look: `journalctl --user -u train-disk-janitor.service -n 30 --no-pager`, `cat ~/train-v3/disk-janitor.last`,
`tail ~/train-v3/disk-janitor.jsonl`.

## Stop it

- `touch ~/train-v3/DISK-JANITOR-OFF`: the next pass does nothing. Remove the file to go on.
- Or `systemctl --user disable --now train-disk-janitor.timer`.

Either way no cleaner is then running. Say so to the observer.

## Seeing a silent stop: the dead-man file

Every apply pass writes `~/train-v3/disk-janitor.last` (`t`, `ok_t`, and each host's free bytes, scopes, result and
action count) and emits `janitor.pass`: a pass that did nothing, a pass skipped for load, a pass that found the off
switch, and a pass that failed. `ok_t` moves only when the pass read its host and all its inputs. A failed pass also
ends with exit status 1, so the unit shows failed.

`train/patches/janitor-silent/` proposes the watchdog rule `JANITOR-SILENT`: a warning when the last pass, or the
last good pass, is over 30 minutes old. It is a patch file, not applied.

## Not built, and limits, on 12 Dec 2026

- **The host was not reached while this was built.** The layout comes from a listing and a census; the scripts were
  run only against a temp folder on the fleet box (bash 5.3, uutils coreutils, bfs, GNU awk, GNU xargs). They use
  `df --output`, `du -sx -B1`, `stat -c`, `find -printf`, `find -user -mmin`, `ls -l`, `grep -azH`, `sort`, `sed`,
  `awk`, `xargs -d`, `flock`, `timeout`, `nice`, `ionice` and git. The first dry pass is their first run on the host.
- **REUSE-HOLD** is read in lane 6's form from its writer (`g34_reusehold`) and from the reclaim helper lane 6
  installed (`/tmp/lane_six/apislot-inst.5ysb/l6-reclaim-idle.sh`, sha256 revision-e067dbc37). No real hold file was seen.
- **`tmp`: the top 30 by size are of the entries measured**, which is the next batch (20,000 at most) as far as the
  measuring budget reaches, not of all 207,087. Give it `--measure-budget`.
- **`~/review_lane/raw/<tag>/*.out` over 14 days old** are not pruned (asked for; not built). `raw` is listed.
- A folder to ask an owner about that sits inside `~/review_lane` cannot be removed by the janitor, allowed or not.
- A process of another user is read only as far as `/proc` allows. The old script had the same limit.
- An offload run started from a machine other than the fleet box does not hold the lock here. It is seen by its
  processes on the host once it has started there, not in the seconds before.
- An arm that starts in the five seconds between the host's read of `/proc` and the removal of its PR's day-old
  worktree is not seen on the host; the arm unit and the armed marker, read on the fleet box at plan time, are what
  cover an arm that is starting.
- File activity in a family is read to depth 3 (folder times). A reference a script builds from parts is seen only
  as `/<prefix>` followed by a variable, a glob or the end of a string. On 12 Dec 2026 `/tmp/lane_six/fetch-idle.sh` line
  3 globs `/example/review/nostromo-*/remote-clone`, so every `nostromo-*` family is listed with that caveat.
- "The release-cut worktree" has no fixed path on record. It is covered by three rules: only `<sha40>-<unixtime>`
  names are ever removed from a slot, a release row's commit protects its worktree for 30 days, and a name with
  `cut` or `release` in it is never touched. Put its path in the protect file if it lives elsewhere.
- A HOLD file protects what it names as a path or a folder name. A HOLD on a PR number does not by itself protect a
  worktree at that PR's head.
- Row logs are not pruned.

## Our own crates first (`strip_own`, A296, 26 Dec 2026; the code's default is off, ON in the live conf since 16:14 AEDT)

Why: the budget scope emptied 258 slot folders in 24 hours, and the next two server rows in an emptied slot took about 10 minutes longer (40 and 42
against 31, median of 122, 90 and 816 rows). A row builds our own crates again in any case (each worktree is new, and cargo goes by file times); what the
emptying really cost was the outside crates. On three folders read on 26 December our own crates were 70 to 73% of the space (59 of 82 GB on the largest).

With `strip_own = 1` in `disk-janitor.conf`:

- An idle slot's `remote-target-*` first gets the action `strip-target`: the units whose first source file is not in cargo's registry or a git checkout go,
  with their fingerprints and the finished programs; the outside crates stay. The log line has `own_units`, `kept_units`, `moved` and `locked_ms`.
- A folder is emptied whole (`clean-target`, as before) only when no unstripped idle one is left and the disk is still over the line, or past
  `urgent_used_pct`. The guest targets and the folders of worktree containers are emptied whole as before. The lines (50% and 45%) are the same.
- Nothing is moved while the slot's build lock or cargo's own `.cargo-lock` is held, or when a row took the slot while the units were read. A pass cut short
  leaves `<target>.own.reclaim-<stamp>`, which the next pass deletes, and a folder in which cargo builds what is missing.
- `.janitor-stripped` in the folder says it was done; a later build makes it void by its time.

It makes no test green: the outside crates it keeps are the ones the next row in that slot uses today when nobody empties the folder.
Test: `train/tests/test_janitor_strip.py` (a real cargo build, about 6 s). Undo: take the line out of the conf.

The brake (the observer, 26 Dec 2026 14:35 AEDT): `strip_own` back to 0 at once if a row after a strip differs from its twin at the same commit, if
`locked_ms` goes over 5000, or if a pass overruns its time budget twice running. Counted with `python3 train/bin/measure/slot_empties.py`, which gives whole
emptyings and strips apart; no alert, page or scorecard line reads the janitor's actions by name.

The first pass with it on (26 Dec 2026, 16:23 to 16:25 AEDT): four idle folders, 34.8 GB, the lock held 0.12 to 0.72 s, no folder emptied whole and no running row's folder touched. The proof before it: a row of eight steps, all green, in the folder stripped by hand (`l9cw-revision-f61b97945-4s`). Not proved yet: that rows after a strip are quicker than after a whole emptying (`slot_empties.py 24`, about 27 Dec 15:30 AEDT).

# Build train: setup from scratch

Written 9 Dec 2026 from the files in this repository and in the product repository `ExampleOrg/sample_project`. It says how to
stand up a build train for the ExampleOrg product from an empty AWS account: one fleet box that runs the control scripts,
and two build hosts that run the test rows.

**Read this first.** Nobody has built a train from this guide (**GAP G24**). The train that runs today grew in place.
Its v3 part (`train/`) installs from this repository with two scripts. Its older part (the launchers, the picker, the
check arm, the signer, the merge loops, the union chain) runs from folders under `/var/tmp` on the fleet box. This
repository records those folders in `live/` but holds no script that puts them back. Every place where a script or a
value is missing is marked with a line that starts **GAP** and a number. All gaps are collected in the table at the
end. Where a statement could not be checked against a file it says "not verified".

How to read the commands: each command was found in a file, and the file is named in brackets after it. "This repo"
means `ExampleOrg/build-train`. "Product repo" means `ExampleOrg/sample_project`. Words in angle brackets are placeholders, listed
in the next section. `live/lane-fleet/MOVE-<account>.md` is the account-move plan: the one file in `live/lane-fleet/`
whose name starts `MOVE-` (its name carries an account id, which this guide does not print). It was accepted on
2 Dec 2026; no file records that it was carried out.

People and roles named here: the operator owns every AWS write and every ruling. The XO is the fleet's controller
session, which names the minute for each live change. Lane 6 owns the launchers, the picker file and the check arm.
Lane 9 owns the signer, the merge loops and the union chain. The build-train session owns `train/` and optimises the
train: it builds, measures and tests changes. The observer session manages the train's operations and decides when
and in what order a change goes live (the operator, 9 Dec 2026).

## Before you start (decisions and access)

### Decisions to make first

| # | Decision | What the files say |
|---|---|---|
| D1 | Which AWS account | Never the management account: the host-making script refuses it (product repo: `Documentation/Development/Build-Host-EC2-Train.md`, "What every such host keeps"). Every AWS write needs the operator's standing order or a fresh GO. Describe calls do not (product repo: `.claude/skills/BuildTrain/HotBuildHosts.md`, [private quotation omitted], step 1) |
| D2 | How many hosts | Two. A third build machine is never created or started: the operator's standing ruling. `live/lane-fleet/bh.sh` and `live/rr/ssh-interim.sh` refuse the name `worker_c` outright |
| D3 | Host names and slot ids | Keep the short names `worker_a` and `worker_b` and today's slot ids. They are written into the picker (`live/rr/slotpick.sh`, function `host_of`), the state store (`train/lib/trainlib.py`, `HOSTS`), the start and stop scripts (`live/lane-fleet/interim-start.sh`, `interim-stop.sh`) and the row reader (`live/rr/poll-detached.sh`). New names mean editing all of them |
| D4 | Fleet box user and paths | Keep the user `developer` with uid 1000, home `/home/developer`, and the folder names in the appendix. The unit files in `train/services/` name `/home/developer`, `/run/user/1000` and `/var/tmp/example-lane/rr` in full. The v3 units in `train/units/` expect this repo at `~/src/build-train` (`%h/src/build-train`) |
| D5 | Image route or stock route for the hosts | Image: launch from the fleet's own image (Part 1, route A). Stock: Ubuntu 24.04 plus the bootstrap script (route B). Route B has more gaps |
| D6 | Disk size per host | The launch scripts default to 3,000 GiB (`VOL_GIB`). The account-move plan launches with `VOL_GIB=8192` "to match today's disks" (`live/lane-fleet/MOVE-<account>.md`, step 4). Today each root file system reads 7,935 GiB |
| D7 | Whether this box records into `live/` | `train-drift.timer` runs `train/bin/snapshot.py --commit --push` every 10 minutes. It makes `live/` equal to this box's folders and removes files that are not on this box. On a second installation that pushes to the same branch it would overwrite the record of the first. Decide the branch or leave the timer off |
| D8 | Target branches | The signer and the state store read `main` and `integration/ExampleOrg-agents` (`live/lane-nine/autosign-timer.sh`; `train/lib/trainlib.py`, `BRANCHES`) |

Rulings in force that a new train starts with (do not change them without the operator): a host is stopped and never
terminated by an agent, and nothing runs on a build host outside a slot row.

The pacing limits are not the operator's rulings any more. A new train starts on load hold 90 (`rr/LOAD-HOLD`) and
whole-suite cap 5 a host (`rr/TL-CAP`), the values the train ran on until 8 Dec 2026. Today's live values are 90
and 6. On 9 Dec 2026 at 10:37 AEDT the operator said pacing is decided from throughput ([private quotation omitted]). Since then the pacing limits (the load hold, the whole-suite
cap, the charges, the start gap) are set by the observer session with the build-train session from throughput
measurements, each change with a backup, a CHANGES line and a brake. On 9 Dec 2026 a host carried about 14 or 15
rows of the usual mix at the load hold of 90: size expectations from that, not from the slot count.

### Access you need

- **AWS:** a CLI profile for the build account that may run instances, create a security group, import a key pair,
  allocate an Elastic IP and read console output; and read access to the SSM parameters under `/nottracked/`.
- **GitHub:** a login for `gh` and `git` on the fleet box. Read access to `ExampleOrg/sample_project` and to this repo is
  enough to install and to watch. **GAP G23:** a merge needs more. The merge loops run `gh pr merge` on the product
  repo (`live/rr/merge-pinned.sh`, `live/rr/merge-int-l9.sh`), and the drift recorder pushes to this repo
  (`train/bin/snapshot.py`). Who grants that is an access decision, not a file.
- **GAP G7:** every host-access script fetches the ssh key with
  `$/nonexistent/review/credential-helper-disabled` (`live/lane-fleet/bh.sh`, `build-agent-up.sh`,
  `live/rr/ssh-interim.sh`). That tool is in a third repository. You need that checkout at that path, or a tool at
  that path with the same call (`get <parameter name> --out -`).

### Placeholders

| Placeholder | Meaning |
|---|---|
| `<AWS_PROFILE>` | CLI profile of the build account |
| `<AWS_ACCOUNT>` | its account id (read back to confirm the profile) |
| `<SUBNET_ID>` | the subnet the hosts launch in |
| `<BUILD_AMI>` | image id: the fleet's image (route A) or a stock Ubuntu 24.04 image (route B) |
| `<FLEET_BOX_EGRESS_CIDR>` | the fleet box's public address as a /32: the only source the hosts admit on port 22 |
| `<HOST1_INSTANCE_ID>`, `<HOST2_INSTANCE_ID>` | printed by the launch script |
| `<HOST1_ADDR>`, `<HOST2_ADDR>` | each host's public address (an Elastic IP) |
| `<EIP_ALLOC>` | an Elastic IP allocation id |
| `<SSM_KEY_NAME>` | SSM parameter name of the hosts' ssh private key. The scripts carry `/nottracked/example-observer/ssh-nostromo-build-node_c-revision-9623fdd39.txt` |
| `<UID>` | uid of `developer` on the fleet box (1000 in every unit file) |
| `<PR>`, `<HEAD40>` | a change number in the product repo and its 40-character head commit |

### Checks before any write

```
aws sts get-caller-identity --profile <AWS_PROFILE> --query Account --output text
aws service-quotas get-service-quota --service-code ec2 --quota-code L-revision-15dd37fd0 --region ap-southeast-2 --profile <AWS_PROFILE> --query Quota.Value
curl -s https://service.invalid/reference
```
(all three: `live/lane-fleet/MOVE-<account>.md`, "Pre-flight")

- The first must print `<AWS_ACCOUNT>`.
- The second must print 192 or more: two hosts of 96 vCPU. The same file records that a new account starts at 5 and
  that the raise took a support case.
- The third prints `<FLEET_BOX_EGRESS_CIDR>` without the `/32`. Run it on the fleet box.
- The gp3 storage quota must hold two volumes of the size chosen in D6 (same file, "Facts").

## Part 1: the build hosts

Since 15 Dec 2026 worker_b runs as a c7i.12xlarge (48 vCPU; the Captain's halving, with slots 16 and LOAD-HOLD 45). What a finished host is, as read on 9 Dec 2026: a c7i.24xlarge (96 vCPU, 185 GB) in ap-southeast-2 with Name tag
`worker-1` or `-2`; Ubuntu 24.04; one gp3 root volume; login `builder`, key only; Rust 1.94;
PostgreSQL 16 and Redis 7 on loopback; 22 slots on worker_a and 24 on worker_b.

The order below is the fleet's own bring-up order (`live/lane-fleet/BRINGUP.md`). Do Part 2 as far as [private quotation omitted] first: the host steps are run from the fleet box through `bh.sh`.

### 1.1 Instance and disk

Both launch scripts set: instance type c7i.24xlarge, one gp3 root volume at 40,000 IOPS and 2,000 MB/s with
`DeleteOnTermination=false`, IMDSv2 required, shutdown behaviour "stop", a public address, and the tags
`CreatedBy=NOSTROMO-L9` and `Name` (`live/lane-fleet/launch.sh`, `live/lane-fleet/interim.sh`). `launch.sh` also sets
`Encrypted=true`, imports the public half of the ssh key as key pair `nostromo-build-fleet`, and creates security
group `nostromo-build-fleet` with one rule: port 22 from the fleet box.

```
bash /var/tmp/lane-fleet/launch.sh <AWS_PROFILE> --prep-only <SUBNET_ID> <name>
VOL_GIB=8192 bash /var/tmp/lane-fleet/launch.sh <AWS_PROFILE> <BUILD_AMI> <SUBNET_ID> worker-1
```
(first line: `live/lane-fleet/launch.sh`, its `--prep-only` branch, which takes the image's place in the arguments;
second line: `live/lane-fleet/MOVE-<account>.md`, step 4, with the Name tag changed to today's)

The first line launches no instance, but it does write: on its first run in an account it imports the key pair and
creates the security group, then prints `PREP key=… sg=… vpc=…`. It is an AWS write and needs the operator's GO.

- **Edit before the first run:** the security-group rule in `live/lane-fleet/launch.sh` carries today's fleet-box
  address. Put `<FLEET_BOX_EGRESS_CIDR>` there. The product repo's copy (`scripts/buildtrain/fleet/launch.sh`) reads
  it from `BT_DEVBOX_EGRESS_CIDR` in `~/.config/buildtrain.env`, but that copy was not run after it was ported
  (product repo: `scripts/buildtrain/MANIFEST.md`, line 5): not verified.
- Do not use `interim.sh` in a new account: it checks for one fixed account id and names a fixed subnet and security
  group.
- `launch.sh` prints `LAUNCHED <name> <instance id> <UTC time>`. Record the id as `<HOST1_INSTANCE_ID>`.
- The first boot of a host launched from the image can take about 25 minutes before sshd answers
  (`live/lane-fleet/BRINGUP.md`, step 2).
- **GAP G8:** no script creates the hosts' ssh key and stores it in SSM. `launch.sh` reads an existing parameter. The
  per-ship host script does create and store a key (product repo: `scripts/train-host-ec2.sh`, `launch --go`), under
  its own parameter names.
- **GAP G19:** how the two live volumes reached their present size is not recorded. For a new host set `VOL_GIB` at
  launch.

A fixed address for each host, so a stop and start does not change it:

```
aws ec2 allocate-address --profile <AWS_PROFILE> --region ap-southeast-2 --domain vpc --tag-specifications 'ResourceType=elastic-ip,Tags=[{Key=Name,Value=worker-1},{Key=CreatedBy,Value=NOSTROMO-L9}]' --query '[AllocationId,PublicIp]' --output text
aws ec2 associate-address --profile <AWS_PROFILE> --region ap-southeast-2 --instance-id <HOST1_INSTANCE_ID> --allocation-id <EIP_ALLOC>
```
(`live/lane-fleet/MOVE-<account>.md`, steps 3 and 4, with the Name tag that `interim-start.sh` looks up)

`interim-start.sh` finds the address by the tag `Name=worker-<N>` and associates it only while the
instance is stopped. Associating to a running host swaps its address and drops live ssh
(`live/lane-fleet/interim-start.sh`, stage 1).

### 1.2 Image or packages

**Route A: the fleet's image.** The two live hosts were launched from a private image, a snapshot of an earlier
build host, so they carry its packages, toolchain and `builder` login (product repo:
`.claude/skills/BuildTrain/HotBuildHosts.md`, "The hosts, and how to re-read their state"). The image names and ids
are in that file and in `live/lane-fleet/MOVE-<account>.md`. **GAP G9a:** whether a new account may launch that image
is not verified, and no script rebuilds the image.

**Route B: stock Ubuntu 24.04.** Run the bootstrap script on the host, in two phases:

```
sudo bash ec2-build-host-bootstrap.sh root [PGPW_FILE]
bash ec2-build-host-bootstrap.sh builder
```
(product repo: `scripts/ec2-build-host-bootstrap.sh`, header)

- The root phase installs the build packages, PostgreSQL 16 and Redis with 64 databases on loopback, creates the
  login `builder` (key only, with the same key as the stock image's `ubuntu` login), and writes the boot rule for the
  lock files.
- The builder phase needs the seed clone `~/sample_project` first: it reads the Rust version from the clone's
  `rust-toolchain.toml`. It installs rustup, that toolchain, `cargo-deny` 0.19.7, the upstream `mdbook`, and Flutter
  at the version the product's CI names, and checks each.
- Then install `cargo-nextest` at the version `backend/.config/nextest.toml` requires (HotBuildHosts.md, "Set up from
  scratch", step 2). On 9 Dec 2026 that line reads 0.9.149.
- **GAP G9b:** the bootstrap makes a host with one lock in `/tmp`, to the older one-build-at-a-time design. These
  parts of a slot host are in no script: the seed clone command for these hosts, the second disk-backed PostgreSQL
  under `/example/review/l6-pg2` (`prep-host.sh` and `pg2.sh` only start a data folder that already exists), Node at
  `~/opt/node-v24.22.3` (`gatearm-tools.sh` links to it), and the 74 Playwright system packages (their list is a file
  on the fleet box, named in `live/lane-fleet/BRINGUP.md`).
- **GAP G9c:** the bootstrap removes any sudo grant from `builder` ([private quotation omitted]), yet `prep-host.sh`,
  `gatearm-tools.sh`, `audit.sh`, `warm.sh` and `train/host/sshd-maxstartups.sh` call `sudo` as `builder`. How
  `builder` holds sudo on the two live hosts is not recorded. On a route B host, run those root steps through the
  image's first login, or have the operator decide.

A third recipe exists: `scripts/train-host-ec2.sh` (product repo) launches, pins and proves a hardened host. It was
written for a smaller one-lock host. Whether it makes a working slot host is not verified.

### 1.3 Pin the host key, then audit

```
until bash /var/tmp/lane-fleet/bh.sh worker_a pin <AWS_PROFILE> <HOST1_INSTANCE_ID>; do sleep 60; done
bash /var/tmp/lane-fleet/bh.sh worker_a run 'bash -s' < /var/tmp/lane-fleet/audit.sh
```
(`live/lane-fleet/MOVE-<account>.md`, step 5)

- `pin` reads the host's revision-9623fdd39 key from the EC2 console output, writes `/var/tmp/lane-fleet/worker_a/known_hosts`
  and `/var/tmp/lane-fleet/worker_a/ip`, and requires `ssh-keyscan` to agree. It must print `PIN worker_a ip=…` and
  `KEYSCAN MATCH` (`live/lane-fleet/bh.sh`). Never accept a key on first use.
- `audit.sh` is read only. It lists everything on the host that could start by itself: crontabs, timers, enabled
  units, linger, and credentials by name. Anything beyond a stock system is disabled and recorded
  (`live/lane-fleet/BRINGUP.md`, step 4).

### 1.4 The builder login, slots and locks

```
bash /var/tmp/lane-fleet/bh.sh worker_a run 'bash -s -- worker-1 h i j k p q r s x y z a b c d e f g 1b 1c 1d 1e' < /var/tmp/lane-fleet/prep-host.sh
bash /var/tmp/lane-fleet/bh.sh worker_b run 'bash -s -- worker-2 l m n o t u v w 2 3 4 5 6 7 8 9 0 1 2b 2c 2d 2e 2f 2g' < /var/tmp/lane-fleet/prep-host.sh
```
(`live/lane-fleet/MOVE-<account>.md`, step 5 and "Host B")

What `prep-host.sh` does (`live/lane-fleet/prep-host.sh`): sets the hostname; installs the Flutter desktop, OCR and
nginx packages (nginx's service stays disabled); downloads Prometheus 2.53.2 and Alertmanager 0.27.0 against pinned
sha256 values; renames any queue state left in the image aside; creates one empty lock file
`/example/review/locks/BUILD-VM-IN-USE-<X>.lock` (mode 666) and one root `/example/review/review_lane-<x>/remote-wt` per
slot id given; moves warm targets from the image into the new slots; starts the second PostgreSQL on `127.0.0.2`.

- A slot is the lock file plus the root `/example/review/review_lane-<x>/` holding `remote-clone`, `remote-wt` and
  `remote-target-l6`. The clone is made on first use from the host's `~/sample_project`
  (product repo: `.claude/skills/BuildTrain/RemoteMode.md`, "Own VM dirs").
- The slot ids above are the 22 and 24 that the picker knows (`live/rr/slotpick.sh`, `host_of`).
- Size slots by disk, not by cores: budget from a real `du -sh` of a warm target (HotBuildHosts.md, "Set up from
  scratch", step 4).

Then the seed clone's refs and each slot clone's main:

```
bash /var/tmp/lane-fleet/bh.sh worker_a run 'R=~/sample_project; git -C $R symbolic-ref refs/heads/main refs/remotes/origin/main'
bash /var/tmp/lane-fleet/push-refs.sh worker_a $(git -C /example/review/src/sample_project6 rev-parse origin/main) movecheck
bash /var/tmp/lane-fleet/bh.sh worker_a run 'for c in ~/review_lane*/remote-clone; do git -C $c fetch -q origin +refs/heads/main:refs/remotes/origin/main; done'
```
(`live/lane-fleet/MOVE-<account>.md`, step 5)

### 1.5 PostgreSQL and Redis for tests

Three PostgreSQL instances and one shared Redis, as read on each live host (HotBuildHosts.md, "The hosts"):

| Instance | Address | Notes |
|---|---|---|
| packaged PostgreSQL 16 | `127.0.0.1:5432` | `max_connections` 1000, disk backed |
| second disk-backed instance, run as `builder` | `127.0.0.2:5432`, data in `/example/review/l6-pg2/data` | the fallback when the in-memory one is off; started by `prep-host.sh` or `pg2.sh` |
| in-memory instance | `127.0.0.12:5432`, data in `/dev/shm/l6-rampg` | syncing off; what slot rows use by default (`live/rr/slot1b-q.sh`: `SAMPLECI_TEST_PG_HOST`) |
| Redis 7 | `127.0.0.1:6379` | 64 databases, loopback only; the test lanes' shared server |

- The in-memory instance does not survive a reboot. It is made again by `~/review_lane/tools/setup-rampg.sh` on the
  host, which `interim-start.sh` runs at every start (stage 4). The tracked copy is
  `scripts/buildtrain/rr/setup-rampg.sh` in the product repo.
- **GAP G11:** that tracked copy sets `shared_buffers = 16GB`. HotBuildHosts.md ("The in-memory test PostgreSQL")
  says 1 GB, because at 16 GB a host's `/dev/shm` filled and PostgreSQL crashed twice on 2 Dec 2026. Use 1 GB. The
  copy on the live hosts was not read for this guide.
- **GAP G10:** `rampg-guard.sh` watches the in-memory instance on each host (it drops left-over lane databases and
  raises an AVOID flag when memory is tight). `interim-start.sh` starts it as `rampg-guard.sh 40 2 127.0.0.12`
  (stage 5). The script is in neither repository. It lives on the hosts in `~/review_lane/tools/`.
- Rows that use the in-memory instance are capped at 3 a host (`live/rr/l6cap.sh`). Raising the cap to 6 crashed a
  host the same day.
- Each slot also starts a Redis of its own on its own port, on demand (next section).

### 1.6 Rust toolchain and tools

- Rust comes from the product repo's `rust-toolchain.toml` through rustup (bootstrap, builder phase).
- The check arm's tools, after `prep-host.sh`:

```
cat ~/.local/bin/promtool | bh.sh <h> run 'cat > /tmp/promtool'; bh.sh <h> run 'bash -s' < gatearm-tools.sh
```
(`live/lane-fleet/BRINGUP.md`, step 6)

  It installs shellcheck 0.11.0 and promtool against pinned sha256 values, ripgrep and gitleaks, and links
  `redis-sentinel`, `node`, `npm` and `npx` into `/usr/local/bin`. Its last line prints every version: read it.
  The first half of the line sends the fleet box's own `~/.local/bin/promtool` to the host, so that file must exist
  on the fleet box first.
- Copy the arm's own files to the host's `/var/tmp`: `arm_worker/nocargo/cargo` to `/var/tmp/l6-nocargo/cargo`, and
  `arm_worker/l6-docsgate-sel.py`, `l6-docsgate-exec.py` and `l6-docsgate-exec-par.py` to `/var/tmp/` (product repo:
  `scripts/buildtrain/fleet/BRINGUP.md`, step 6). Each arm run ships only the `-par` executor again.
- Two more sections of `live/lane-fleet/BRINGUP.md` apply to every new or rebuilt host: "Arm-check host packages"
  (haproxy installed and disabled, the Playwright libraries, one warm build of the embed gate target) and "Azurite
  harness" (a user-space stand-in that one gated row needs; without it that row fails by design).
  **GAP G4:** the Azurite master copies are in `/var/tmp/lane_six/azr/` on the fleet box, which this repo does not record.

### 1.7 The per-slot band and the compile cap

Copy two helpers to `/example/review/locks/` on each host: `slot-redis.sh` and `rustc-sem.sh` (HotBuildHosts.md, "One
band per slot"; both are in `live/rr/` and in the product repo's `scripts/buildtrain/rr/`).

Every slot row then starts with (HotBuildHosts.md, same section):

```
bash /example/review/locks/slot-redis.sh <port>
export RUSTC_WRAPPER=/example/review/locks/rustc-sem.sh \
  NOSTROMO_CARGO_LOCK=/example/review/locks/cargo-<id>.lock BUILD_TRAIN_PENDING=/example/review/locks/pending-<id> \
  FSL_LANE_LOCK=/example/review/locks/fsl-<id>.lock LC_DB_PREFIX=sample_project_ci_<id> REDIS_URL=redis://localhost:<port>
```

- `rustc-sem.sh` is the host-wide compile cap: at most 48 `rustc` a host across all slots, and none started while
  free memory is under 24 GB. Running tests is never held (`live/rr/rustc-sem.sh`).
- `slot-redis.sh` starts the slot's own Redis with 64 databases and AOF on (`live/rr/slot-redis.sh`).
- Slot rows build with debug info off and symbols stripped through the cargo profile variables, with `RUSTFLAGS`
  unset. Never export `RUSTFLAGS` for this (HotBuildHosts.md, "Build flags and disk").

### 1.8 Disk guard

Three layers, all read from files:

- **In every slot row:** the row prints `DISK-AT-START`, empties its own target when the target is over its cap
  (175 GB) or the host has under 45 GB free, and aborts with `DISK-ABORT` if 45 GB is still not free
  (`live/rr/slot1b-q.sh`, `L6_NEED` and `L6_CAP`).
- **In the runner:** the per-host environment files set `BUILD_TRAIN_MIN_FREE_GB=30` and
  `BUILD_TRAIN_VM_DISK_CLEAN_PCT=90` (product repo: `scripts/buildtrain/ec2/env-worker_a.sh`). A row that the runner's
  guard cannot get under its threshold ends with code 93, which is [private quotation omitted], not red (RemoteMode.md).
- **On the status page:** the watchdog raises `DISK <host>` by the time left to the row guard's line (90% used, about
  800 GB free) at the last hour's rate: a warning under 180 minutes or within 400 GB of the line, a page under 60
  minutes or within 100 GB (`train/bin/watchdog.py`, `rule_disk`; live since 00:06:08Z on 9 Dec 2026. Before, it
  warned under 300 GB free).

The rule that protects the disk most is not a script: nothing runs on a build host outside a slot row. A whole-suite
build started outside a slot filled a disk at about 100 GB a minute.

### 1.9 The ssh server's connection limit, and warm-up

- The train opens about 160 new ssh connections a minute to each host. The default limit drops them. On each host:
  `train/host/sshd-maxstartups.sh apply` (it needs passwordless sudo there; `status` prints the limit and the drops
  in the last hour; `undo` removes it).
- On a host launched from an image: `bh.sh <h> run 'bash -s' < warm.sh` (`live/lane-fleet/BRINGUP.md`, step 7). It
  reads the hot paths at low priority so their disk blocks load first.

### 1.10 Verify a host before any row

Run each through `bash /var/tmp/lane-fleet/bh.sh <host> run '<cmd>'`.

| Check | Command (source) | Expect |
|---|---|---|
| reachable, pinned | `echo SSH-OK` (`live/lane-fleet/interim-start.sh`, stage 3b) | `SSH-OK` |
| slots | `ls -d /example/review/review_lane-*/` (HotBuildHosts.md, "The hosts") | 22 on worker_a, 24 on worker_b |
| locks | `for f in ~/locks/BUILD-VM-IN-USE-*.lock; do echo "$f holder=$(grep -c '^HOLDER' "$f") waiting=$(grep -c '^WAITING' "$f")"; done` (HotBuildHosts.md, "Measuring") | one line a slot, all 0 |
| disk | `df -BG /` (HotBuildHosts.md, "The hosts") | the size chosen in D6 |
| PostgreSQL | `ss -ltnp \| grep postgres` (HotBuildHosts.md, "The in-memory test PostgreSQL") | listeners on `127.0.0.1`, `127.0.0.2` and `127.0.0.12` |
| in-memory PostgreSQL | `/usr/lib/postgresql/16/bin/pg_isready -h 127.0.0.12 -p 5432 -t 10` (`live/lane-fleet/interim-start.sh`) | accepting |
| second PostgreSQL | `psql -h 127.0.0.2 -d postgres -Atc 'show max_connections'` (`live/lane-fleet/pg2.sh`) | a number |
| Redis | `redis-cli PING` and `redis-cli config get databases` (`scripts/ec2-build-host-bootstrap.sh`) | `PONG`, 64 |
| idle | `sar -u 5 1` (HotBuildHosts.md, "Measuring") | last column near 100 |
| tools | the last line of `gatearm-tools.sh` | every version printed |

From the fleet box: `bash /var/tmp/example-lane/rr/hostsar.sh` prints load and arm counts for both hosts and writes
nothing on them (`live/rr/hostsar.sh`). It carries both host addresses in its text: see G6.

Prove the host before it carries a merge: one row both ways at the same head (old database against in-memory),
identical result lines (HotBuildHosts.md, "Set up from scratch", step 7). `BRINGUP.md` step 8 names the fleet's own
canary row. **GAP G17:** its command is not recorded.

## Part 2: the fleet box

### 2.1 User, linger and tools

- One Linux user, `developer`, runs everything as systemd user units with linger on. Check:
  `loginctl show-user developer` must read `Linger=yes` (`live/rr/PROGRAM-D-INVENTORY.md`). A unit file without
  linger dies with the login session. `bash train/bin/install-v3.sh --status` prints the linger value on its last
  line.
- Needed on the path, as the scripts call them: `bash`, `python3` (standard library only for v3), `git`, `gh`, `aws`,
  `ssh`, `ssh-agent`, `ssh-add`, `ssh-keyscan`, `flock`, `timeout`, `curl`.
- `live/lane-nine/aws-v2-install.sh` installs the AWS CLI after checking its signature.
- **GAP G18:** no file holds the commands that create the user, turn linger on, log `gh` in or configure the AWS
  profile. They are ordinary system steps and are done by hand.

### 2.2 Folders

| Folder | What | Restored from |
|---|---|---|
| `/var/tmp/example-lane/rr` | launchers, autocover, the picker, slot files, merge loop for main, host helpers, every control file | `live/rr/` |
| `/var/tmp/example-lane/arm_worker` | the check arm's fleet-box side and its results | `live/arm_worker/` |
| `/var/tmp/lane-nine` | the signer, the integration merge runner, the union chain | `live/lane-nine/` |
| `/var/tmp/lane-fleet` | host access (`bh.sh`), the ssh agent script, launch, start and stop of hosts | `live/lane-fleet/` |
| `/var/tmp/build-train` | first-generation train state; `claims.json`; `ec2/` with the per-host environment files and pin file | `live/build-train-gen1/` (top level only) |
| `/tmp/lane_six` | lane 6's launcher scripts and helpers | `live/lane_six/` |
| `~/.config/systemd/user` | unit files | `train/services/install.sh` and `train/bin/install-v3.sh` write them |
| `~/train-v3` | v3's state | made by the v3 services on first start |

**GAP G1:** there is no restore script. `train/bin/snapshot.py` copies one way, from the live folders into `live/`.
Putting `live/` back is done by hand, file by file, keeping the executable bits.

**GAP G2:** `snapshot.py` records only the top level of each folder (plus `lane-nine/ca2`). Sub-folders are not in this
repo. The ones a working train needs: `rr/autoarm/` (the pass that arms every open head), `rr/lane_six-durable/` (the
copy that refills `/tmp/lane_six` after a reboot, because `/tmp` is memory backed: unit `l6-lane_six-restore`), `rr/stage-c/`
(the guest intake's installer), `/var/tmp/example-lane/rampg/` and `/var/tmp/build-train/ec2/`.

**GAP G3:** `snapshot.py` records only names on its allow-list. Not recorded, and not listed in `live/SKIPPED.txt`
either: the row text snippets `rr/l6-memwait.snip` and `rr/l6-gateev.snip` (every slot file reads the first one);
the class files `rr/class-release.txt`, `class-members.txt` and `class-onething.txt`; `rr/FLEET-LOGINS` (the box's
own GitHub login, one a line, read by `live/rr/guest_gate.py`); ruling files such as `required-rows.txt` and
`hold-exempt.txt`; and every pacing and rule file except `LOAD-HOLD` and `TL-CAP` (`PICK-CHARGE-BY-KIND`,
`PICK-GAP`, `PICK-LOAD-WEIGHT`, `SCHED-V3-*`, `WHOLECRATE-*`). A full list of what the scripts read has not been
made.

**GAP G6:** the recorded scripts carry this installation's values in their text. About 25 scripts under `live/rr`,
`live/arm_worker`, `live/lane-nine` and `live/lane-fleet` carry a host address. `interim-start.sh` and `interim-stop.sh`
carry both instance ids. `live/lane-fleet/repoint-ip.sh <old-ip> <new-ip> <tag> [--apply]` rewrites an address in its
own list of files (dry run by default) and `interim-start.sh` does the same after a start that changed the address.
On every build host, install `train/host/tmp-janitor.sh` as the train user's cron job (`17,47 * * * * ~/tmp-janitor.sh --apply`), executable (`install -m 755`; cron runs it directly, and on 15 Dec 2026 a reinstall through `base64 -d >` dropped the bit and two cron passes failed silently until the hourly check caught it)
and stop the boot from emptying /tmp (`/etc/tmpfiles.d/tmp.conf`: `d /tmp 1777 root root -`): on 15 Dec 2026 an unbounded /tmp
held worker_b's boot for over an hour. Give each build host an Elastic IP when it is made (worker_b has 198.51.100.14 since 15 Dec 2026): its address then
survives a stop, start or resize, and the repoint is needed only once, at the attach. Attach it between signer rounds,
with the host in `rr/SLOTPICK-AVOID` and the repoint staged and dry-run first (15 Dec: a 1 min 59 s window).
Search every restored folder for the old addresses and ids before the first run. The product repo's
`scripts/buildtrain/` copies read one file, `~/.config/buildtrain.env`, instead (template:
`scripts/buildtrain/buildtrain.env.example`), but they are a port of 1 Dec 2026, were not run after it, and lack the
signer, the union chain, autocover and the slot mover.

### 2.3 Checkouts

| Path | Repository | Used by |
|---|---|---|
| `/example/review/src/build-train` | this repo, `main` | every v3 unit (`train/units/*.service`); `install-engine.sh` |
| `/example/review/src/sample_project6` | product repo | lane 6's scripts: the row launcher runs `scripts/build_train.py` from it (`live/rr/detached-rr.py`); autocover; `push-refs.sh`; the main merge loop |
| `/example/review/src/sample_project` | product repo | lane 9's scripts: the signer and the union chain (`live/lane-nine/autosign-l9.py`, `union-chain.sh`); v3's default product clone (`train/lib/trainlib.py`) |
| `/example/review/src/example-observer` | the harness repo | `/nonexistent/review/credential-helper-disabled` only (G7) |

Two product checkouts are needed because the two lanes' scripts each name their own.

### 2.4 GitHub login for `gh`

Log `gh` in as the box's login and check it can read the product repo with the signer's own call:

```
gh pr list -R ExampleOrg/sample_project --state open --base main --limit 200 --json number,isDraft
```
(`live/lane-nine/autosign-timer.sh`)

The v3 units do not clear their environment, on purpose: they need the user's `gh` login and git credentials
(`train/units/train-evlog.service`, comment). The loop units do clear it (`env -i` with an allow-list) and reach
`gh` through `HOME`.

### 2.5 Secrets from SSM, by name

- Secrets live only in SSM under `/nottracked/`. No key, password or host key is in either repository.
- The one secret the train needs is the hosts' ssh private key, `<SSM_KEY_NAME>`. It is piped from SSM into
  `ssh-add` and never printed or written to disk (`live/lane-fleet/build-agent-up.sh`).
- `~/.config/buildtrain.env` holds parameter names only (product repo: `scripts/buildtrain/buildtrain.env.example`).
- `bash train/services/install.sh --check` fails on any unit file or running unit whose environment carries a name
  containing `TOKEN`, `SECRET`, `CLAUDE_` or `OBSERVER_`.

### 2.6 Host keys and the ssh agent

```
bash /var/tmp/lane-fleet/build-agent-up.sh
bash /var/tmp/lane-fleet/bh.sh <host> pin <AWS_PROFILE> <instance-id>
bash /var/tmp/lane-fleet/bh.sh <host> run '<remote command>'
```
(`live/lane-fleet/build-agent-up.sh`; `live/lane-fleet/bh.sh`, usage line)

- `build-agent-up.sh` starts one shared agent at `/run/user/<UID>/nostromo-build.agent`, loads the key from SSM by
  pipe, and prints `STARTED <socket>` or `UP <socket>`. It is safe to run twice.
- `bh.sh run` uses that agent, `StrictHostKeyChecking=yes` and the pin file `/var/tmp/lane-fleet/<host>/known_hosts`.
- Lane 6's scripts use a second pin file, `/var/tmp/build-train/ec2/known_hosts-interim`, through
  `live/rr/ssh-interim.sh <worker_a|worker_b>` (stdin is the script to run on the host). v3 reaches the hosts through
  that script (`train/lib/trainlib.py`, `ssh_host`). The recorded `ssh-interim.sh` carries both host addresses in its
  text: until they are changed to `<HOST1_ADDR>` and `<HOST2_ADDR>` (G6), the event recorder reads no host.
  **GAP G13:** nothing writes that file on a new box. Its lines
  have the form that `bh.sh pin` writes (address, key type, key). Also not in any repository, by design: the pool
  file `/var/tmp/build-train/ec2/pool.tsv` that the per-host environment files point at (columns are in the header
  of the product repo's `scripts/build-vm-pool.tsv`).
- The per-host environment files `env-worker_a.sh` and `env-worker_b.sh` go in `/var/tmp/build-train/ec2/`: every
  slot file sources one (`live/rr/slot1b-q.sh`, line 2). Their tracked copies are in the product repo's
  `scripts/buildtrain/ec2/` and read `~/.config/buildtrain.env`.

Verify Part 2:

| Check | Command (source) | Expect |
|---|---|---|
| agent holds the key | `SSH_AUTH_SOCK=/nonexistent/review/disabled-agent<UID>/nostromo-build.agent ssh-add -l` (`live/lane-fleet/bh.sh`) | one key listed |
| each host by `bh.sh` | `bash /var/tmp/lane-fleet/bh.sh <host> run 'echo SSH-OK'` | `SSH-OK` |
| a pin file by itself | `bash /var/tmp/lane-fleet/kh-probe.sh <known_hosts file> <ip>` (`live/lane-fleet/kh-probe.sh`) | exit 0 |
| both hosts by lane 6's route | `bash /var/tmp/example-lane/rr/hostsar.sh` | two blocks, `nproc=96` |
| product repo readable | the `gh pr list` line above | a JSON list |

## Part 3: the train's own loops

What each loop is, its script, its unit, and its proof of a round. The unit files are in `train/services/` (the same
bytes as `live/units/`). "Proof" is from `docs/CUTOVER.md` where that file names one, and otherwise from what the
script itself writes.

| Loop | Script | Unit | Proof of a round |
|---|---|---|---|
| shared ssh agent | `lane-fleet/build-agent-up.sh` | `train-build-agent` | `ssh-add -l` on the socket lists the key |
| in-memory database flag sync | `rr/rampg-avoid-sync.sh` (every 30 s) | `train-rampg-avoid-sync` | `rr/SLOTPICK-AVOID-DB.d/` or `rr/rampg-avoid-sync.log` |
| the picker | `rr/slotpick.sh` | none: every launcher calls it | a line in `rr/slotpick-recent.txt` (the ledger) |
| launchers | numbered scripts `/tmp/lane_six/postcut-rows-<N>.sh`, each sourcing `/tmp/lane_six/lp.sh` | none: lane 6 runs each as a transient unit | `rr/launch/<tag>.json`, one a row |
| the check arm | `rr/arm-par.sh` then `arm_worker/hostselchain-par.sh`, which runs `arm_worker/remote-arm-par.sh` on the host | none; `train-autoarm.timer` arms open heads every 5 minutes (see G2) | `arm_worker/run-<PR>-par.log` |
| autocover | `rr/autocover-loop.sh` runs `rr/autocover.sh` once a minute | `train-autocover` | `rr/autocover.log` |
| slot mover | `rr/slot-mover.py` (every 2 minutes) | `train-slot-mover` | the unit's journal |
| guest intake | `rr/guest-intake-loop.sh` runs `rr/guest-intake.py` | `train-guest-intake` | `rr/guest-state/open.json` |
| union chain | `lane-nine/union-prune-loop.sh` runs `union-prune.sh` and `union-chain.sh` | `train-union-prune` | `lane-nine/union/prune-loop.log` |
| the signer | `lane-nine/autosign-timer.sh` runs `autosign-l9.py --sign --queue` every 10 minutes, then `launch-missing.sh 8` | `train-signer` | a round line in `lane-nine/autosign-timer.log` |
| integration merge runner | `lane-nine/amrun.sh` runs `rr/automerge-loop-l9.sh` | `train-merge-int` | `lane-nine/amrun.log` |
| main merge loop | `rr/automerge-loop2.sh` runs `rr/automerge.sh <PR> <head40> main` | `train-merge-main` | a GUARD line each round in `rr/main-tip-guard.log` |

How a change moves through them: its head is armed (the check arm runs the script checks on a host); autocover
launches cover rows for the checks the arm could not run; lane launchers launch the test rows; each launch asks the
picker for a slot; the signer grades every open change once a round and, when all of rows, tests, gated rows, arm
and CI hold, writes the receipt `gated-ok/<head40>` and adds the change to a merge queue; the merge loop for that
branch merges it. The union chain checks the merged result of the queue ahead of the merge.

**GAP G16:** how a lane writes a launcher is lane 6's working practice, not a tracked tool.
`live/lane_six/newhead-rows.py` builds a new launcher from two older ones, so a first launcher must already exist. The
recorded ones are `live/lane_six/postcut-rows-*.sh`.

**GAP G22:** the auto-arm unit and timer (`train-autoarm`) are not in `train/services/`. They are recorded in
`live/units/` on `main` from 9 Dec 2026, and the script they run is in `rr/autoarm/`, which is not recorded (G2).
Without them each head is armed by hand (3.5).

### 3.1 State to seed before any loop starts

No script does these. **GAP G5.**

- `/var/tmp/build-train/claims.json` must exist and hold `[]`. `train/services/install.sh` refuses every change while
  the file is missing or holds anything else.
- `rr/main-tips-verified.txt` must hold at least one line: a 40-character commit of `main` that a person has
  verified. With the file empty, `rr/main-tip-guard.sh` prints `GUARD COULD-NOT-LOOK: no verified tip recorded` and
  the main merge loop holds every round.
- The arm baseline `arm_worker/l6-15029-res-worker_b.json`: the arm grader and the signer compare every arm result with
  it (`live/rr/arm-par.sh`; `live/lane-nine/autosign-l9.py`, `BASEARM`). It is a result file, not recorded here, and how
  a new one is made is not written down.
- The union control ledger `lane-nine/union/controls.tsv` starts empty; `live/lane-nine/union-ctl.sh record` fills it from
  a control row on each branch's bare tip.
- `rr/FLEET-LOGINS`, `rr/GUESTS` and `rr/GUEST-CAPS` (the last two are recorded in `live/rr/`).
- The control files with their starting values: `rr/LOAD-HOLD` holds `90`; `rr/TL-CAP` holds `5`. Those are the
  values the train ran on until 8 Dec 2026; today's live values are `90` and `6`. Both files are recorded in
  `live/rr/`, where they hold the live train's values of the minute they were recorded, not the starting ones.
  Start with `rr/SLOTPICK-AVOID`, `rr/SLOTPICK-AVOID-DB` and `rr/SLOT-EXCLUSIVE` empty on a new box: the
  recorded copies carry entries for the third host, which no longer exists. A host named in `SLOTPICK-AVOID` takes
  no row, and a slot named in `SLOT-EXCLUSIVE` is offered to no caller.
- `rr/PICKER-ORDERED` (present in `live/rr/`): the picker's ordered classes are on while it exists.

### 3.2 Slot files

One `rr/slot<id>-q.sh` a slot. Each names its host's environment file, its lock, its root, its Redis port and its
database prefix. Either restore the recorded files for today's 46 slot ids from `live/rr/` (leave out `slot3a-q.sh`
to `slot3x-q.sh`: they are the third host's), or render them:

```
mkslot.sh <id: 1 or 2 chars of [a-z0-9]> <worker_a|worker_b> [--jobs N] [--pg HOST] [--full-debug] [--out DIR]
```
(product repo: `scripts/buildtrain/rr/mkslot.sh`; it needs `~/.config/buildtrain.env`)

**GAP G12:** whether the product repo's template renders the same text as today's live slot files was not compared:
not verified.

### 3.3 Install the unit files

```
bash train/services/install.sh
bash train/services/install.sh --check
```
(`train/services/install.sh`, header)

The first copies `one-copy.sh` and `guest-intake-loop.sh` into `rr/` and the nine loop units into
`~/.config/systemd/user/`, and reloads systemd. It starts nothing. The second must end `CHECK OK`. For each loop it
prints whether the file matches, enabled and active, restarts, the lock holder, and any copy running outside the
unit.

### 3.4 Start order

**No file records a cold-start order.** The order below is read from the unit files (every loop unit has
`After=` and `Wants=train-build-agent.service`) and from the order in `docs/CUTOVER.md`. It is not verified on a
new box.

1. `train-build-agent`: every other loop reaches the hosts through its socket.
2. `train-rampg-avoid-sync`.
3. `train-autocover`, `train-slot-mover`.
4. `train-union-prune`.
5. `train-signer`, then `train-merge-int`.
6. `train-merge-main`.
7. `train-guest-intake`, last, and only when outside authors are to be admitted.

For each loop:

```
bash train/services/install.sh --guard <loop>
bash train/services/install.sh --enable <loop>
bash train/services/install.sh --check
```
(`train/services/install.sh`, header)

- `--guard` applies to `merge-main`, `autocover`, `rampg-avoid-sync` and `slot-mover`. It adds the one-copy line to
  the loop's script so a second start by hand is refused with code 75. `--enable` refuses a loop whose script has no
  guard, and refuses while a copy runs outside the unit.
- **GAP G14:** `--enable signer` and `--enable merge-int` refuse today. They require `autosign-timer.sh` to start the
  merge runner with `systemctl --user start train-merge-int`; the recorded script (line 18) still starts it with
  `setsid nohup`. Until lane 9's edit lands, the signer is started the old way,
  `cd /var/tmp/lane-nine && bash ./autosign-timer.sh` (`train/services/install.sh`, `OLD` table), and dies with the
  session that started it.
- A loop that stops on purpose does not restart: merge-main on exit 2 (tree difference) or 7 (a commit on main that
  the loop did not merge), slot-mover on 6, merge-int on 2. A person reads why before starting it again
  (`docs/RUNBOOK.md`, "The loops").
- Undo one: `bash train/services/install.sh --rollback <loop>`.

After each start, read back at once and after 3 minutes: unit enabled and active, 0 restarts, the lock held by a
live pid, no copy outside the unit, and the loop's proof of a round newer than the start (`docs/CUTOVER.md`).

### 3.5 See that the picker and the arm work, before any merge

- The picker's candidate list: run `rr/slotpick.sh` with `SLOTPICK_V3_LIST=1` in its environment. It prints the
  slots it would consider and stops before any host is read or anything is written (`docs/CALLERS.md`, "The rule
  now"; `live/rr/slotpick.sh`, line 120). On a new box the list should be the 46 slot ids, one a line, less the
  slots of any host in an avoid file and any slot in `rr/SLOT-EXCLUSIVE`.
- Lane 6's picker suite against the installed file: `bash rr/test-slotpick.sh <DIR holding slotpick.sh and
  slotdefault.sh>` (`docs/RUNBOOK.md`, "Tests").
- One arm by hand: `arm-par.sh <worker_a|worker_b> PR HEAD40` (`live/rr/arm-par.sh`, usage). Its log
  `arm_worker/run-<PR>-par.log` must hold `ARM <PR> head=<first 8 of the head> … host=…` and end
  `HOST-CHAIN-DONE`.
- The signer, read only: `autosign-l9.py [--sign] [--queue] [--json] <PR>...` without `--sign` and `--queue` grades
  and writes nothing (`live/lane-nine/autosign-l9.py`, docstring).

## Part 4: v3

v3 is the part of the train that lives in this repo's `train/` folder: a state store, a status page, a reaper, the
scheduler engine and its guard, and the watches on the pacing rules. It reads the loops of Part 3. Only the reaper
and the engine act on the train, and each starts switched off.

### 4.1 Install the units

```
bash train/bin/install-v3.sh
bash train/bin/install-v3.sh --enable <name>
bash train/bin/install-v3.sh --status
```
(`train/bin/install-v3.sh`, header)

The first copies thirteen unit files and starts nothing. `--enable` takes exactly one name. Undo one:
`systemctl --user disable --now <unit>` (same header).

| Order | Name | What it does | Needs |
|---|---|---|---|
| 1 | `train-evlog` | every minute: rows from both hosts, open changes from GitHub, merge logs, signer rounds, queues, holds, loops | the ssh agent socket; `rr/ssh-interim.sh`; the `gh` login. It ships `train/host/rowscan.py` to each host's `~/train-v3/` itself |
| 2 | `train-watchdog` | every minute: rewrites `~/train-v3/STATUS.md`; alerts only, never acts | the store that `train-evlog` writes |
| 3 | `train-reaper` | ends rows nobody can use; dry unless told otherwise | the socket; `rr/ec2-cancel-queued.sh` and `rr/ec2-stop-started.sh` |
| 4 | `train-sched-guard` | sets the engine aside if it stalls or overloads a host; does nothing while `rr/SCHED-V3-ON` is absent | starts after `train-evlog` |
| 5 | `train-drift` | its timer records live edits into `live/` every 10 minutes and pushes | decision D7; git credentials |
| 6 | `train-load-sampler` | every 30 s reads each build host's load and CPU pressure into `~/train-v3/load-spikes.log`; changes nothing on the hosts; one sampler at a time (a lock) | the ssh agent socket; lane 9's `bh.sh`. Enable it BEFORE any pacing watch: the charge watch and the rule watches judge their bars from its log |
| later | `train-charge-watch`, `train-floor-watch`, `train-caphead-watch`, `train-next-watch` | each undoes one pacing rule if it misbehaves; each waits armed while its rule file is absent | enable before the rule it watches goes on |
| any time | `train-live-page`, then `train-live-serve` | the build servers' live page for a person: the first rewrites `~/train-v3/live.html` every 5 s, the second serves that one file at `https://service.invalid/reference` | the store that `train-evlog` writes; the `gh` login. Before enabling the second, set its `--bind` address and port in `train/units/train-live-serve.service` to an address only the intended readers can reach (the page has no login); write the next release's number into `~/train-v3/NEXT-RELEASE` (`docs/LIVE-PAGE.md`) |

### 4.2 The state store and the status page

- State folder: `~/train-v3` (`TRAIN_V3_STATE` points it elsewhere, for trials). The store is `~/train-v3/state.db`;
  events also go to `~/train-v3/events/YYYY-MM-DD.jsonl` (`train/lib/trainlib.py`).
- The one page to read is `~/train-v3/STATUS.md`. If the time on its second line is over 3 minutes old, the watchdog
  is down (`docs/RUNBOOK.md`).
- Verify: the page lists every loop of Part 3 as UP, both hosts as reachable with load, rows and free disk, and both
  merge queues. `python3 train/bin/v3ctl.py reaper-list 6` and `python3 train/bin/census.py 24` answer from the store
  (`docs/RUNBOOK.md`, "Views").
- The page for a person is `https://service.invalid/reference` (`docs/LIVE-PAGE.md`); nothing on the train reads it.
- Never try an uninstalled branch against the live store. Copy it first:
  `cp -a ~/train-v3/state.db /tmp/<scratch>/state.db`, then
  `TRAIN_V3_STATE=/tmp/<scratch> python3 <branch>/train/bin/<program>.py --once --dry-run` (`docs/RUNBOOK.md`,
  "Running a train program by hand").

### 4.3 The reaper starts in dry mode

- Mode file `~/train-v3/REAPER-MODE`: `dry` (the default when the file is absent), `queued`, `all`. No restart is
  needed. In `dry` it decides and records, and ends nothing.
- Read what it would end before changing the mode: `python3 train/bin/v3ctl.py reaper-list 6`.
- Back to dry: `echo dry > ~/train-v3/REAPER-MODE`. Off entirely: `touch ~/train-v3/REAPER-OFF`
  (`docs/RUNBOOK.md`).
- `~/train-v3/REAPER-NEVER` lists rows the reaper must leave alone (`tag:<regex>`, `sha:<prefix>` or `pr:<number>`),
  one a line (product repo: `.claude/skills/BuildTrain/Scheduler.md`).
- On the live train the mode is `all`. A new train moves there one step at a time, on the operator's or the XO's
  word.

### 4.4 The scheduler engine: install inert, shadow, parity evidence, switch on

The picker of Part 3 (`rr/slotpick.sh`, bash) decides every row start until the engine is switched on. The recorded
picker already carries the hand-over lines. With no flag file beside it those lines do two file tests and nothing
else. A new train starts on the bash picker and stays there until the conditions below are met by real traffic.

**Step 1: install the engine, inert.**

```
bash train/sched/install-engine.sh --check
bash train/sched/install-engine.sh --install '<reason>'
```
(`train/sched/install-engine.sh`, header; `docs/RUNBOOK.md`, "The scheduler")

`--install` copies the committed `train/sched/pick.py` to the pinned place `~/train-v3/sched/pick.py`, writes
`~/train-v3/sched/PINNED` (sha256, commit, time) and one line in `rr/CHANGES.md`. It refuses an uncommitted
`pick.py`. The live picker never runs the working tree.

**Step 2: the guard.** `bash train/bin/install-v3.sh --enable train-sched-guard`. `~/train-v3/SCHED-GUARD-OFF` must
not exist: with it the guard reports and never acts, and the switch-on refuses.

**Step 3: parity evidence, offline.** These are tests and a read-only census (`docs/RUNBOOK.md`, "Tests"). They
start no row and change no rule file.

```
python3 train/sched/tests/test_decide.py
bash train/sched/tests/handover-test.sh
python3 train/bin/callers.py
bash train/sched/tests/callers-test.sh <the live picker file>
python3 train/sched/tests/diff-test.py --n 200 --seed <n> --bash <picker file>
MUT_PAR=1 bash train/sched/tests/mutation-check.sh
```

- `callers.py` lists every way the live scripts call the picker. `callers-test.sh` must show every form accepted.
  Run both again on the day of any switch-on: launchers are written daily.
- `diff-test.py` runs the bash picker and the engine on the same random scenarios. One run at a time on the fleet
  box.
- **GAP G4:** `train/sched/tests/run-parity.sh` takes its reference picker from
  `/var/tmp/lane_six/stage-union0/slotpick.sh.new` by default, a folder this repo does not record. Set `REF` to a
  recorded picker file.
- **GAP G21:** `docs/SCHEDULER.md` (line 393) names `parity-summary.sh`. No file of that name is in this repo.

**Step 4: shadow on the live train.**

```
bash train/sched/shadow.sh on [N] '<who gave the minute>'
python3 train/bin/v3ctl.py shadow 6
```
(`train/sched/shadow.sh`, header; `docs/RUNBOOK.md`, "Views")

With `rr/SCHED-V3-SHADOW` present, the bash picker decides every call, and one call in N is also put to the engine,
which writes nothing. The pair is logged in `~/train-v3/sched-shadow.jsonl`. The view must print
`SWITCH-ON CONDITION (shadow part): MET`. That needs, counted from the install of the pair of files in use: two
hours; 300 compared calls; a compared call in the last five minutes; a pick, a union call and a refusal at the
whole-suite cap among them; and no difference of any class (`docs/SCHEDULER.md`, "What the shadow compares").
During the window no picker control file is edited: an edit restarts the two hours (`docs/SCHEDULER.md`, run sheet,
step 3).

**Step 5: switch on.**

```
bash train/sched/install-engine.sh --switch-on '<who gave the GO, when>'
```
(`docs/SCHEDULER.md`, "Switching on, and off")

It refuses unless all of these hold (`train/sched/install-engine.sh`): the pinned engine is the committed one; the
live picker carries the current hand-over lines and names the pinned path; `rr/SCHED-V3-TESTMODE` does not exist;
`train-sched-guard` is active and `SCHED-GUARD-OFF` is absent; `rr/PICK-GAP` does not exist; the flag is not already
there; and the shadow view says MET. One item may be waived, the load-hold comparison, and only when it is the single
item missing: add `--shadow-not-met-ok` as the third argument. The flag `rr/SCHED-V3-ON` holds the engine's sha256.
A bare `touch` does not switch it on.

The minute is the XO's, on the operator's authority. One change at a time, with a line in `rr/CHANGES.md`.

**Step 6: read back.** The first lines of `~/train-v3/STATUS.md` say which engine decides. Each decision is one line
in `~/train-v3/sched-decisions.jsonl`.

**Off.** By hand: `rm rr/SCHED-V3-ON`, or `bash train/sched/install-engine.sh --switch-off`. Nothing is restarted;
the next call is answered by the bash picker. By itself: the hand-over lines set the flag aside on any engine fault
(`SCHED-V3-ON.tripped-<UTC>`, reason in `rr/sched-v3-fallback.log`), and the guard sets it aside on a stall or a host
above its 96 cores. After a trip, read the reason before putting the flag back
(`mv rr/SCHED-V3-ON.tripped-... rr/SCHED-V3-ON`, `docs/RUNBOOK.md`).

**Replacing the engine later:** `--install` refuses while the engine decides. Use
`bash train/sched/install-engine.sh --swap-equal '<who read the diff, who gave the minute>'`, which runs its own
300-scenario comparison first, or switch off, install, shadow and switch on again. Back one version:
`--rollback '<reason>'`.

### 4.5 The pacing rules, after the engine is on

Each rule is one file in `rr/`, written only by its tool in `train/sched/`. Each tool has `status` and writes one
`CHANGES` line on every other form. The floor, the next-rows rule and the confined head go on only from `observe`
(`train/sched/head.sh`, `floor.sh`, `place.sh`, `next.sh`, `caphead.sh`, headers). The asking-head rule, the floor
and the host choice act only while the engine decides; with `rr/SCHED-V3-ON` absent their files are read by the
shadow alone. The charge file is also read by the bash picker.

| Rule | File | Tool | In force on 9 Dec 2026 | Watch unit |
|---|---|---|---|---|
| asking head | `rr/SCHED-V3-HEAD` | `head.sh observe '<who>'`, then `head.sh on '<who>' [asking <n>]` | on | none of its own |
| class floor | `rr/SCHED-V3-FLOOR` | `floor.sh observe '<who>'`, then `floor.sh on '<who>'` | on | `train-floor-watch` |
| load-aware host choice | `rr/SCHED-V3-PLACE` | `place.sh observe '<who>'` | out since 00:19:30Z on 9 Dec 2026: the engine set its own file aside (a host's 5-minute load passed the file's revert level) and it is left out on the observer's word. Measured and not taken: acting, it would have held 27% of starts over a day and 61% in the refill hour of 8 Dec. The file and `place.sh` remain for a later re-measure | none |
| fast poll for the next rows | `rr/SCHED-V3-NEXT` | `next.sh observe '<who>'` | not on | `train-next-watch` |
| 1-minute start rule | `rr/SCHED-V3-LOAD1` | none on main | built on branch `start-load1` on 9 Dec 2026; not in the pinned engine; the rule file does not exist. With the rule on, a host takes a start when its 1-minute load plus the charges of its recent starts is at or under the hold; the 5-minute load over the hold still shuts a host. Design: `docs/LOAD1-RULE.md` (on that branch) | none on main |
| confined head | `rr/SCHED-V3-CAPHEAD` | `caphead.sh observe '<who>'`; on only with the asking-head rule on | file absent on 8 Dec 2026 (`docs/SCHEDULER.md`, state table) | `train-caphead-watch` |
| charge by kind | `rr/PICK-CHARGE-BY-KIND` | `train/sched/charges/charge-at-v4.sh <HH:MM:SS UTC> '<who gave the minute>'` | in; charges 6, 7 and 10 | `train-charge-watch` |

- Start a rule's watch before the rule goes on. A watch started from a session's shell dies with the session
  (`train/units/train-charge-watch.service`, comment).
- **GAP G15:** the charge table in force is not a file in this repo. The nearest is
  `train/sched/charges/PICK-CHARGE-BY-KIND.v3a-20261207`, which differs from it on two lines (a charge of 4 where the
  live file has 6). `charge-at-v4.sh` checks its source against a fixed sha256 and size, so it will not put in an
  edited table without `CHARGE_SRC`, `CHARGE_WANT` and `CHARGE_SIZE` set.

## Part 5: first rows and first merge

A smoke test in two halves. Neither has been run on a new installation: not verified.

### 5.1 One row on one slot

A gate row runs named check scripts on a slot with real cargo. Usage: `<head40> <tagprefix> "<gate scripts>"`
(`live/rr/queue-X-gaterow.sh`). Run it from `rr/` with the head of `main` and one docs check, for example
`Documentation/verification/check-anchors.py`, the check the signer's docs rule reads. With no slot given it asks
the picker.

Read, in order:

| Stage | Read | Expect |
|---|---|---|
| the pick | the newest line of `rr/slotpick-recent.txt` | the slot given |
| the launch | `rr/launch/<tag>.json` and `rr/<tag>.launch.out` | a `DETACHED-LAUNCH` line |
| the row | `poll-detached.sh <tag> [lines]` (`live/rr/poll-detached.sh`) | `REMOTE-RUN START`, then one `== rc=0 <label>` a step, then `STEPS-RED=0 of <m>` or the red steps by name, then `DETACHED-END rc=0` |
| the store | `~/train-v3/STATUS.md`, "Build hosts" | the host shows one row running, then none |

Judge the row by its steps, not by the launcher's end code (product repo: `.claude/skills/BuildTrain/Scheduler.md`,
"Reading a row's result"). To cancel a row that is still queued: `ec2-cancel-queued.sh <tag>`
(`live/rr/ec2-cancel-queued.sh`); it never touches a started row.

### 5.2 One docs-only change through to a merge

Open a change against `main` in the product repo that touches only files under `docs/` ending `.md`. The signer's
docs rule (`live/lane-nine/autosign-l9.py`, the comment above `DOCS_RE`) signs such a head when: every changed path is
on its docs list; the arm's `check-anchors` is rc 0 at that head; the doc-links check finds no more broken links
than `main` has; the merge tree can be computed; and CI is green. A change of `docs/**.md` alone needs no union.

| Stage | What does it | Read to confirm |
|---|---|---|
| 1. the change is seen | the signer's round | `lane-nine/autosign-timer.log`: a line `== <time> round <n> ready: …` that lists the number |
| 2. the head is armed | the auto-arm pass, or by hand `arm-par.sh <host> PR HEAD40` (3.5) | `arm_worker/run-<PR>-par.log`: `ARM <PR> head=<h8>`; result file `arm_worker/l6-<PR>-res-<host>-par.json` |
| 3. doc links | `precheck-doclinks.sh <pr:sha>...` (`live/rr/precheck-doclinks.sh`), read by the signer | a line ending `ok` for the change |
| 4. CI | the product repo's own GitHub checks, graded by `rr/ci-grade.py` | GREEN |
| 5. signed | the next signer round | the receipt file `/var/tmp/example-lane/gated-ok/<HEAD40>`; one line for the change in `rr/automerge-queue.txt`; any refusal and its reason (lines starting `D:`, `A:`, `C:`) in `autosign-timer.log` |
| 6. merged | the main merge loop: `automerge.sh` checks holds, head, chain order, receipt, CI and a merge simulation, then `merge-pinned.sh` | `rr/automerge.log`: `AUTOMERGED <PR> <head8> -> <sha>`; the line leaves the queue and goes to `rr/automerge-merged.txt` |
| 7. the tip is the loop's own | `rr/main-tip-guard.sh`, next round | `rr/main-tip-guard.log`: `GUARD OK <tip8> own merge` |
| 8. the page agrees | watchdog | `~/train-v3/STATUS.md`, "Last 5 merges into main" |

If stage 6 does not happen, read these first: `rr/HOLD-ALL` and `rr/HOLD-MAIN` (each stops the whole queue); a hold
label on the change; `rr/chain-order.txt`; and `rr/main-tip-guard.log` (an empty `main-tips-verified.txt` holds every
round: section 3.1). Reorder a queue only with `qedit.py <queue> front <PR>` (`live/lane-nine/qedit.py`), never by
editing the file.

### What "done" looks like

- Both hosts pass every line of the table in 1.10.
- `bash train/services/install.sh --check` ends `CHECK OK` and `bash train/bin/install-v3.sh --status` shows each
  enabled unit active, its file the same as the repo, and linger `yes`.
- `~/train-v3/STATUS.md` is under 3 minutes old, shows every loop UP, both hosts reachable, and no page alert.
- One gate row ended `DETACHED-END rc=0` with green steps (5.1).
- One docs-only change went from open to `AUTOMERGED` with no hand step after the arm (5.2).
- The reaper is in `dry` and its list has been read. The engine is installed and inert, or switched on through the
  sequence in 4.4. Which one is written in `rr/CHANGES.md`.
- Every gap you met is written down with what you did about it.

## Part 6: day two

- `docs/RUNBOOK.md`: what v3 runs, the views, the reaper, the scheduler's switches, stopping a host, the tests.
- `train/services/OBSERVER-RUNBOOK.md`: restart a service, a waiting row, priority and queue order, stopping an empty
  machine.
- `docs/CUTOVER.md`: moving a loop from a hand-started process to its unit.
- `docs/SCHEDULER.md`: the engine's design, every switch-on condition, and the record of each pacing step.
- Skills in this repo's `.claude/skills/`: `build-train-operate` (running it), `build-train-scheduler` (the engine
  and the pacing rules), `build-train-diagnose` (when rows or merges stop).
- Product repo, `.claude/skills/BuildTrain/`: `Scheduler.md` (the lane's summary of all of the above),
  `HotBuildHosts.md` (what keeps a host busy), `RemoteMode.md` (how a row runs on a host).

Starting and stopping a host, from the fleet box, each with a dry run first:

```
bash /var/tmp/lane-fleet/interim-start.sh <worker_a|worker_b> --dry-run
bash /var/tmp/lane-fleet/interim-stop.sh <worker_a|worker_b> --dry-run
```
(`live/lane-fleet/interim-start.sh`, header; `docs/RUNBOOK.md`, "Stopping a build host")

`interim-start.sh` starts the instance, waits for sshd, moves the pin if the address changed, makes the in-memory
PostgreSQL and its guard, runs the host checks, and only then takes the host out of `rr/SLOTPICK-AVOID`.
`interim-stop.sh` marks the host avoided, waits for its rows, and stops the instance. It never terminates.

**GAP G20:** both scripts carry the two instance ids in their text and call `aws` with the default profile. On a new
installation the ids must be changed (G6), and the default profile must be the build account, or `ISTART_AWS` and
`ISTOP_AWS` must name the `aws` command to use (both scripts' headers list them as test seams: not verified for
this use).

## What this guide could not verify (gaps)

| # | What is missing | Where it lives today |
|---|---|---|
| G1 | A script that restores `live/` into the live folders. `snapshot.py` copies one way only | nowhere; done by hand |
| G2 | Sub-folders of the live folders: `rr/autoarm/` (the auto-arm pass that `train-autoarm` runs), `rr/lane_six-durable/` (refills `/tmp/lane_six` after a reboot), `rr/stage-c/`, `/var/tmp/example-lane/rampg/`, `/var/tmp/build-train/ec2/` | fleet box only, under `/var/tmp/example-lane/` and `/var/tmp/build-train/` |
| G3 | Files outside `snapshot.py`'s allow-list, which `live/SKIPPED.txt` does not list either: `rr/l6-memwait.snip`, `rr/l6-gateev.snip`, `rr/class-*.txt`, `rr/FLEET-LOGINS`, ruling files such as `required-rows.txt` and `hold-exempt.txt`, and the pacing and rule files `PICK-CHARGE-BY-KIND`, `PICK-GAP`, `PICK-LOAD-WEIGHT`, `SCHED-V3-*`, `WHOLECRATE-*`. No full census of what the scripts read exists | fleet box, `/var/tmp/example-lane/rr/` |
| G4 | `/var/tmp/lane_six` (not `/tmp/lane_six`): the reference picker for `run-parity.sh`, a picker suite, the Azurite master copies | fleet box, `/var/tmp/lane_six/` |
| G5 | State seeds: `claims.json` holding `[]`, one verified commit in `rr/main-tips-verified.txt`, the arm baseline `arm_worker/l6-15029-res-worker_b.json` and how to make a new one, the union control ledger, the receipt folder | fleet box; no script |
| G6 | One place for per-installation values. Host addresses are in about 25 recorded scripts; instance ids in `interim-start.sh` and `interim-stop.sh`; an account id, subnet and security group in `interim.sh`; the fleet box's address in `launch.sh`; uid 1000 and `/home/developer` in every loop unit | in the text of the scripts; the product repo's `scripts/buildtrain/` port reads `~/.config/buildtrain.env` but was never run after porting and is behind the live copies |
| G7 | `/nonexistent/review/credential-helper-disabled`, called by every host-access script at a fixed path | a third repository, `example-observer/bin/` |
| G8 | Creating the hosts' ssh key and storing it in SSM | no script for these hosts; `scripts/train-host-ec2.sh launch --go` (product repo) does it for per-ship hosts |
| G9 | Building a slot host from a stock image: (a) the fleet image may not be launchable from a new account and nothing rebuilds it; (b) the seed clone step, the second PostgreSQL's first creation, Node under `~/opt`, the Playwright package list; (c) how `builder` holds sudo, which the bootstrap removes and five host scripts use | (a) the old account; (b) on the live hosts and in a file on the fleet box named in `live/lane-fleet/BRINGUP.md`; (c) not recorded |
| G10 | `rampg-guard.sh`, the watch on each host's in-memory PostgreSQL, started by `interim-start.sh` | on the hosts, `~/review_lane/tools/`; its tests on the fleet box under `/var/tmp/example-lane/rampg/` |
| G11 | A tracked `setup-rampg.sh` with the setting that is safe. The product repo's copy says `shared_buffers = 16GB`; the skill says 1 GB after two crashes | the copy in use is on the hosts, `~/review_lane/tools/setup-rampg.sh` (not read) |
| G12 | Proof that `mkslot.sh` and its template render today's slot files | not compared |
| G13 | The pin file `known_hosts-interim` and the pool file `pool.tsv` under `/var/tmp/build-train/ec2/`; nothing writes them on a new box | fleet box; kept out of both repositories by design |
| G14 | A cold-start order for the loops, and a signer that can run as a unit: `install.sh --enable signer` refuses until `autosign-timer.sh` starts the merge runner by unit | the order is in no file; the edit is lane 9's, staged, not live |
| G15 | The charge table in force | fleet box, `rr/PICK-CHARGE-BY-KIND`; the repo's `PICK-CHARGE-BY-KIND.v3a-20261207` differs on two lines |
| G16 | How a lane writes a launcher. `live/lane_six/newhead-rows.py` builds a new one from two older launchers, so a first launcher must already exist | lane 6's practice; recorded launchers are in `live/lane_six/postcut-rows-*.sh` |
| G17 | The canary row that proves a new host (`BRINGUP.md`, step 8, names it without its command) | lane 6 |
| G18 | The commands that create the fleet box user, turn linger on, log `gh` in and set the AWS profile | in no file |
| G19 | How the two live root volumes were grown from the scripts' 3,000 GiB default | not recorded; the move plan launches new hosts with `VOL_GIB=8192` |
| G20 | A start-and-stop script that takes the account and instance ids as arguments | `interim-start.sh` and `interim-stop.sh` carry both ids and use the default profile; `ISTART_AWS` and `ISTOP_AWS` replace the `aws` command |
| G21 | `parity-summary.sh`, named in `docs/SCHEDULER.md` | not in this repo |
| G22 | The `train-autoarm` unit and timer in `train/services/`; they are recorded only in `live/units/` on `main`, and their header says the tracked copy is to go into the product repo | fleet box, `~/.config/systemd/user/` |
| G23 | Write access: a merge needs it on the product repo, the drift recorder on this repo | an access decision, not a file |
| G24 | A run of this guide from start to finish | never done |

## Appendix: file and folder map

### Fleet box (user `developer`)

| Path | Holds |
|---|---|
| `/example/review/src/build-train` | this repo on `main`; v3 runs from it |
| `/example/review/src/sample_project6`, `/example/review/src/sample_project` | the two product checkouts (2.3) |
| `~/.config/systemd/user/` | unit files: `train-*` loops, `train-*` v3, lane units `l6-*` |
| `~/.config/buildtrain.env` | per-installation values for the product repo's `scripts/buildtrain/` copies; names only, no secrets |
| `/run/user/<UID>/nostromo-build.agent` | the shared ssh agent's socket |
| `/var/tmp/example-lane/rr/` | lane 6: `slotpick.sh`, `slotdefault.sh`, `slot<id>-q.sh`, `detached-rr.py`, `queue-X-*.sh`, `autocover*.sh`, `slot-mover.py`, `automerge*.sh`, `main-tip-guard.sh`, `merge-pinned.sh`, `guest-intake*`, `ssh-interim.sh`, `poll-detached.sh`, `ec2-cancel-queued.sh`, `ec2-stop-started.sh`, `hostsar.sh`, `one-copy.sh` |
| `rr/CHANGES.md` | one line for every change to a live file |
| `rr/LOAD-HOLD`, `rr/TL-CAP`, `rr/PICK-*`, `rr/SCHED-V3-*`, `rr/class-*.txt`, `rr/SLOTPICK-AVOID*`, `rr/SLOT-EXCLUSIVE`, `rr/PICKER-ORDERED` | pacing, rule, class and host control files |
| `rr/HOLD-ALL`, `rr/HOLD-MAIN`, `rr/HOLD-INTEGRATION`, `rr/chain-order.txt` | what holds a queue |
| `rr/automerge-queue.txt`, `rr/automerge-queue-int.txt`, `rr/automerge.log`, `rr/automerge-merged.txt`, `rr/main-tips-verified.txt` | merge queues and their record |
| `rr/slotpick-recent.txt`, `rr/slotpick-waiters.tsv` | the picker's ledger and waiter list |
| `rr/launch/`, `rr/loop-locks/`, `rr/loop-logs/`, `rr/guest-state/` | launch records, one-copy locks, unit output, guest intake state |
| `/var/tmp/example-lane/arm_worker/` | `hostselchain-par.sh`, `remote-arm-par.sh`, arm logs `run-<PR>-par.log`, results `l6-<PR>-res-<host>-par.json` |
| `/var/tmp/example-lane/gated-ok/` | the signer's receipts, one file a signed head |
| `/var/tmp/lane-nine/` | lane 9: `autosign-timer.sh`, `autosign-l9.py`, `launch-missing.sh`, `amrun.sh`, `qedit.py`, `union-*.sh`, `autosign-timer.log`, `union/` |
| `/var/tmp/lane-fleet/` | `bh.sh`, `build-agent-up.sh`, `launch.sh`, `prep-host.sh`, `audit.sh`, `gatearm-tools.sh`, `warm.sh`, `push-refs.sh`, `interim-start.sh`, `interim-stop.sh`, `repoint-ip.sh`, `BRINGUP.md`; one folder a host with `ip` and `known_hosts` |
| `/var/tmp/build-train/` | `claims.json`; `ec2/env-worker_a.sh`, `env-worker_b.sh`, `known_hosts-interim`, `pool.tsv` |
| `/tmp/lane_six/` | lane 6's launchers (`postcut-rows-<N>.sh`), `lp.sh`, placers; memory backed, refilled at boot |
| `~/train-v3/` | `state.db`, `events/`, `STATUS.md`, `ALERTS.jsonl`, `live.html`, `sched/pick.py` with `PINNED` and `pick.py.prev`, `sched-decisions.jsonl`, `sched-shadow.jsonl`, `REAPER-MODE`, `REAPER-NEVER`, `cutover/` |

### Build host (login `builder`)

| Path | Holds |
|---|---|
| `/example/review/sample_project` | the seed clone; the check arm's refs (`refs/l9/pr-<name>`) are pushed here |
| `/example/review/review_lane-<x>/` | one slot: `remote-clone`, `remote-wt`, `remote-target-l6` |
| `/example/review/review_lane/detached/` | every row's log `<tag>.log`, ending `DETACHED-END rc=<n>` |
| `/example/review/review_lane/raw/rampg/` | the in-memory PostgreSQL's `AVOID` and `HOLD` flags |
| `/example/review/review_lane/tools/` | `setup-rampg.sh`, `rampg-guard.sh` |
| `/example/review/locks/` | `BUILD-VM-IN-USE-<X>.lock` a slot; `rustc-sem.sh` and its token folder `rustc-sem/`; `slot-redis.sh` and one `redis-<port>/` a slot; `cargo-<id>.lock`, `pending-<id>`, `fsl-<id>.lock` |
| `/example/review/l6-pg2/` | the second disk-backed PostgreSQL (`127.0.0.2`) |
| `/dev/shm/l6-rampg/` | the in-memory PostgreSQL (`127.0.0.12`) |
| `/example/review/gatearm/` | the check arm's worktrees `wt-<PR>-par` and its warm target |
| `/var/tmp/l6-docsgate-sel.py`, `/var/tmp/l6-docsgate-exec.py`, `/var/tmp/l6-docsgate-exec-par.py`, `/var/tmp/l6-nocargo/cargo` | the check arm's selector, executors and the stub that stops a check from building Rust |
| `/var/tmp/opsb/tools/` | Prometheus and Alertmanager for the monitoring checks |
| `~/opt/` | Node, and the Azurite stand-in |
| `~/train-v3/` | `rowscan.py` and its state, written by the event recorder; remove with `rm -r ~/train-v3` on the host |
| `/etc/ssh/sshd_config.d/50-train-maxstartups.conf` | the raised connection limit |

- node_d buildnode_a, the scheduled loop (15 Dec 2026): `sudo loginctl enable-linger builder`, then once as builder in a main clone, `bash scripts/kmip-test-server/start.sh fetch` (the pinned Cosmian KMS package; the loop's `start` never downloads). Then `train/node_d/host-parity.sh` as builder (16 Dec 2026): promtool 2.53.2 and a redis-sentinel link in `~/opt/bin` (first on the loop's PATH), Azurite 3.37.0 and a fresh loopback test CA under `~/opt`, and L6's two harness files from worker_b's `~/opt/azurite-standin`. With sudo, also chrony and PostgreSQL `max_connections` 1000, as worker_b has; without them the config-safety battery, the Azurite row, the sentinel failover and api_cluster report NO DATA, not green.
- node_d buildnode_a after a reboot (read back 16 Dec 2026 after the Captain's host reboot, 16:27Z): VM 9300 starts with the host; the loop restarts by itself through fsched-sync within 5 min (unless `~/train-v3/FSCHED-PAUSED`); PostgreSQL and chrony come up enabled; a pending `ALTER SYSTEM` restart is applied. `/tmp` is on the root fs. Ubuntu's default `D /tmp 1777 root root 30d` (`/usr/lib/tmpfiles.d/tmp.conf`) emptied it at that boot; since 16 Dec 16:52Z buildnode_a carries worker_b's override, `/etc/tmpfiles.d/tmp.conf` = `d /tmp 1777 root root -` (observer for the Captain: one rule on both train machines; the janitor cleans, never a boot). On a new build host write that file with the janitor. The loop keeps nothing durable in `/tmp`: after the wipe it recreated its fixed names (sample_project-test, sample_storage-state-tests, the *-test-builder dirs) by itself. The pass in flight is lost (a pass does not resume); the loop starts the other branch at its tip. The loop has no disk floor: free space was 261 G at main's start (15 Dec 07:48Z) and 109 G after it, with main's warm tree at 198 G.

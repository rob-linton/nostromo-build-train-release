# The Ubuntu 26.04 build machine

State, 16 Dec 2026 02:46Z: **scripts written, machine not started.** The optimiser leads. The launch waits for the Captain's own
yes in the optimiser's session, because AWS is read-only for agents.

**Why.** The appliance moves to Ubuntu 26.04 with PostgreSQL 18 before the release candidate of about 9 January. Release 43 stays
on 24.04 with PostgreSQL 16. The order, as the observer and the XO relayed it (16 Dec, 02:34:30Z): [private quotation omitted].

## The machine

| | worker_b today | nostromo-build-2604 |
|---|---|---|
| Size | c7i.12xlarge, 48 cores, 92 GB | the same |
| System | 24.04.5, PostgreSQL 16, Redis 7.0 | 26.04, PostgreSQL 18.7, Redis 8.0 |
| Disk | 8 TB, 2.6 TB used | 4 TB, the same speed, encrypted |
| Access | ssh only | the same security group and key, no AWS role |
| `builder` | has passwordless sudo | no sudo: no test row uses it |
| List price | about $67 a day plus $36 disk | about $67 a day plus $23 disk |

## Bringing it up (`train/host/build-2604/`)

1. `bash launch.sh` checks everything, prints the launch and the price, and asks AWS for a dry run. It starts nothing. `--go` starts the machine.
2. `bash bring.sh <instance-id>` pins the host key from the console, sends the product's source by git push, and runs `setup.sh`.
3. `setup.sh check` prints one `CHECK` line for each part and fails if any is wrong. Every script can be run again safely.

Every download is pinned: rustup, cargo-nextest, cargo-deny, Node and promtool by checksum, Flutter by commit. Still unpinned: the engine files that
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

## What differs on 26.04

- `ls`, `date`, `mkdir` and `sudo` are Rust rewrites. Lock with `flock`, never with `mkdir`.
- PostgreSQL 18 turns data checksums on. Ubuntu 26.04 has no PostgreSQL 16, and we don't add the site that does.
- There is no `python3.12`; it is 3.14.
- `sudo -E` is ignored with only a warning; name the variable with `sudo --preserve-env=NAME` (lane 11).
- PostgreSQL's JIT is a separate package, `postgresql-18-jit`. `setup.sh` does not name it, so the API tests run without it unless it is added.
- A script that writes to `/etc/postgresql/16` does nothing on 18 and says nothing (lane 11: point-in-time backup was silently off that way).
- Already on 26.04: node_a (main's tip checks, PostgreSQL 18.7), and every GitHub full run of 16 Dec before revision-be163dbe5. On GitHub the API tests
  used PostgreSQL 16 in a container, so they are not yet proven on 18.

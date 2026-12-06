# Build train: observer runbook (Program D, D-6)

This file is for the observer, who may manage the train queue (Captain, 4 Dec 12:18 AEDT, MASTER_PLAN §1D). Each section
gives the exact commands and then what not to do.

All paths are on the fleet box (node_c, user developer).
- The train's own files are in `/var/tmp/example-lane/rr` (written as `rr/` below) and `/var/tmp/lane-nine`.
- Every change is logged as one line in `rr/CHANGES.md`: what was done, why, and the backup made.

Before acting, read two things. A lane, the XO or the Captain may have just done the opposite on purpose, and you never
undo an action logged in the last hour without asking its author.
- the tail of `rr/CHANGES.md`;
- the output of `bash <any sample_project clone at main>/scripts/buildtrain/services/install.sh --check`.

## 1. See what runs

```
bash scripts/buildtrain/services/install.sh --check      # per loop: unit state, restarts, lock holder, copies outside the unit
systemctl --user list-units 'train-*'                     # the train's services
tail -n 20 /var/tmp/example-lane/rr/loop-logs/train-<loop>.out
```
Loops: build-agent, merge-main, slot-mover, autocover, rampg-avoid-sync, guest-intake, signer, merge-int, union-prune.

## 2. Restart a train service

```
systemctl --user restart train-<loop>.service    # the loop finishes its current round first (one-copy.sh), then restarts
systemctl --user status train-<loop>.service --no-pager | head -n 12
```
These loops stop on purpose for a person to read the reason. They do NOT restart by themselves:
- merge-main exit 2: TREE-DIFF, a merged tree differs from its simulation;
- merge-main exit 7: FOREIGN-TIP, main moved by something other than this loop;
- slot-mover exit 6: MOVE-LOST relay;
- merge-int exit 2: AMRUN-STOPPED, with the file `/var/tmp/lane-nine/AMRUN-STOPPED` present.

Read the reason line in the unit's `.out` log and in `rr/automerge.log` or `amrun.log` FIRST. Restart only once the cause
is understood and logged. For merge-int, the AMRUN-STOPPED file must be removed by L9 or the XO, not by you.

**Do not:**
- start a loop by hand (`bash automerge-loop2.sh`) beside its service. Once the loop is under its service, a hand start is
  refused (rc 75, LOOP-ALREADY-RUNNING): `install.sh --enable` switches a loop over only when its script carries the guard or
  its own lock. A loop not yet switched over has no such protection, so do not try.
- `systemctl stop` the `nostromo-stack-*.scope` (it holds the broker, the terminals and the crew).
- kill a loop by name or pattern (`pkill -f`).
- edit a unit in `~/.config/systemd/user/`. Change the repo copy and run `install.sh`.
- change anything while a release claim is open (`/var/tmp/build-train/claims.json` not `[]`).

## 3. A WAITING row (queued on a build machine, not started)

Is it still waiting?
```
cd /var/tmp/example-lane/rr && bash poll-detached.sh <tag> 40 | grep -E 'REMOTE-RUN START|DETACHED-END|NOT-RUN'   # nothing = waiting
```

**Cancel it.** It is stamped NOT-RUN with the reason, which never counts as red.
```
L6_CANCEL_REASON=observer-<why> bash ec2-cancel-queued.sh <tag>
```

**Move it to another slot.** The new copy launches first, and the old one is cancelled only after `DETACHED-LAUNCH rc=0`.
```
bash move-queued.sh <newslot> <oldtag> <head40> '<the row's launch command using $H>'
```

**Requeue a cancelled row.**
- A cover row (one gate at a head): `bash queue-X-coversplit.sh <PR> <head40> "<gate script path>"`.
- Anything else: the lane that owns the row relaunches it (its tag prefix names the lane).

**Do not:**
- cancel or kill a STARTED row (`REMOTE-RUN START` present). `ec2-cancel-queued.sh` refuses it, and `ec2-stop-started.sh` is the XO's tool.
- reuse a cancelled tag. A requeue gets a fresh tag.
- launch with `SLOTPICK_HOLD_FALLBACK=1` onto a machine with load5 at or over 90.

## 4. Priority and queue order

**Priority.** A row of a listed PR skips the start gap; LOAD-HOLD still applies.
- The row's tag or launch arguments must carry the PR number (e.g. `l2cbh15566`, not `l2cbh`). Priority is found only
  from a PR number in the launch hint, so without it the row waits under the start gap like any other.
- A launcher that prints "slotpick HOLD (every host over rr/LOAD-HOLD)" may really be waiting on the start gap (PACE).
  Read the cause in `rr/slotpick-recent.txt` (`HOLD: PACE` or `LOAD-HOLD`) before acting on it.
```
cp -p rr/PRIO-PRS.txt rr/PRIO-PRS.txt.bak-<why>
# edit rr/PRIO-PRS.txt: one PR per line, "<PR> <who, date: why>", in priority order
grep -oE '^[0-9]+' rr/PRIO-PRS.txt | tr '\n' ' '                                  # read it back
```

**Merge queue order.** Use only qedit.py. It takes the queue lock and checks that the set of lines is unchanged.
```
python3 /var/tmp/lane-nine/qedit.py /var/tmp/example-lane/rr/automerge-queue.txt show
python3 /var/tmp/lane-nine/qedit.py /var/tmp/example-lane/rr/automerge-queue.txt front <PR>
python3 /var/tmp/lane-nine/qedit.py /var/tmp/example-lane/rr/automerge-queue.txt after <PR> <anchor PR>
```
The integration queue is `rr/automerge-queue-int.txt`, with the same commands.

**Do not:**
- edit a queue file with an editor, `sed -i` or `>`.
- append or drop a queue line by hand. Lines are written by the signer, and leave on merge or withdrawal.
- remove `train-hold` from a PR. That is the merge lane's one-per-merge lift: `rr/lift.sh <PR> <after>`.

## 5. The observer's own hold

The per-PR hold that stops a merge is the `hold` label. `automerge.sh` refuses any PR with a `hold` or `train-hold`
label. Use `hold` for the observer's own hold, so it never mixes with the merge lane's `train-hold`.

**Hold one PR**, then log it in `rr/CHANGES.md` with the reason.
```
gh pr edit <PR> -R ExampleOrg/sample_project --add-label hold
```

**Lift it**, only a `hold` that you placed.
```
gh pr edit <PR> -R ExampleOrg/sample_project --remove-label hold
```

An `rr/HOLD-<PR>.txt` file is NOT a merge hold. It only makes the signer skip a PR older than 7 days (a speed rule).

**Do not:**
- create or remove `rr/HOLD-ALL`, `rr/HOLD-MAIN` or `rr/HOLD-INTEGRATION`. They hold every merge, and are the XO's and release owner's.
- remove a `hold` or `train-hold` label that someone else placed.
- remove `hold` from a guest (Program C) PR. There it is the author's own way to keep a change out.

## 6. Stop an empty build machine

Allowed only under the watchdog's rule (Captain 12:33, MASTER_PLAN §1D Amendment I):
- the machine reads empty twice, minutes apart: no running and no waiting row in its lock text and process list;
- no release claim is open;
- it is not held quiet on purpose (`rr/SLOTPICK-AVOID` or a pause file);
- the other machine stays up while any lane works or any row waits.

```
bash /var/tmp/lane-fleet/interim-stop.sh worker_a --dry-run   # changes nothing: prints the live rows and each stage
# ... a few minutes later, the same dry run again. Both must show NO live row. Then:
bash /var/tmp/lane-fleet/interim-stop.sh worker_a             # AVOID the host, (no rows to wait for), ec2 stop, read back
```
`interim-stop.sh` first puts the host in `rr/SLOTPICK-AVOID`, so no new row lands. If it ever prints that it is
waiting for live rows, a row started after your dry run: press Ctrl-C at once. At its cap it would stop those rows,
which the observer must never do. Starting a machine again is the XO's job (`interim-start.sh`).

**Do not:**
- terminate or start a machine.
- run it without the two dry runs, or with `--cap-min`.
- touch nostromo-build-node_c (stopped, never touched).
- stop a machine with a row in flight.
- stop the last running machine while any lane works.

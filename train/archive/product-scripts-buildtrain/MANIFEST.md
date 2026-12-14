# build-train tooling manifest (draft, tweaking continues)

Ported from files that lived only under /var/tmp on the fleet box (1 Dec 2026), so the build-train can be rebuilt from the repo.
Copies were edited: hard-coded paths and host addresses now come from one env file (`buildtrain.env.example` -> `~/.config/buildtrain.env`, or `$BT_ENV`).
Scripts find their siblings relative to their own directory. The scripts were not run during the port (only `bash -n` / `py_compile`).

Format: repo path | source path | source sha256 (first 12) | purpose

New in the repo (no source file):

- scripts/buildtrain/buildtrain.env.example | - | - | documented template of every BT_* variable (no secrets)
- scripts/buildtrain/btenv.py | - | - | loads the env file for the python tools
- scripts/buildtrain/services/one-copy.sh | - | - | Program D: one copy per loop (flock -n on a fixed file, -o so children never keep it; second copy rc 75) and a stop that waits for the loop to be between rounds; runner (unit ExecStart) or sourced guard
- scripts/buildtrain/services/train-*.service | - | - | Program D: one systemd user unit per train loop (build-agent, merge-main, slot-mover, autocover, rampg-avoid-sync, guest-intake, signer, merge-int, union-prune), running the LIVE /var/tmp scripts with an env -i allow-list
- scripts/buildtrain/services/guest-intake-loop.sh | - | - | Program D: the Program C guest-intake loop (was the transient l6-guest-intake bash -c loop)
- scripts/buildtrain/services/install.sh | - | - | Program D: idempotent installer (--check, --enable <loop>, --guard <loop>, --rollback <loop>); refuses while a release claim is open
- scripts/buildtrain/services/test-services.sh | - | - | test: one copy, orphan grandchild, exit codes, graceful stop, install idempotence/claim refusal/env check/guard/rollback, units parse (temp dirs only)
- scripts/buildtrain/services/OBSERVER-RUNBOOK.md | - | - | Program D D-6: the observer's commands for services, waiting rows, priority and queue order, its own hold, stopping an empty machine
- scripts/buildtrain/rr/mkslot.sh | - | - | renders slot<id>-q.sh (id 1-2 chars of [a-z0-9]) from slot-q.template.sh for a given id and host; lean (cargo-profile debug-off + STRIP, RUSTFLAGS unset) by default, --full-debug opts out (2 Dec XO disk ruling)
- scripts/buildtrain/rr/slot-redis.sh | /var/tmp/example-lane/rr/slot-redis.sh | - | starts a build slot's own redis-server on its port (idempotent, flock-guarded); the per-slot band
- scripts/buildtrain/rr/rustc-sem.sh | /var/tmp/example-lane/rr/rustc-sem.sh | - | RUSTC_WRAPPER: at most RUSTC_SEM_N (48) rustc per host across slots, none under RUSTC_SEM_MIN_GB (24) free
- scripts/buildtrain/rr/test-mkslot.sh | - | - | test: mkslot renders lean by default, --lean is the same, --full-debug opts out, never exports RUSTFLAGS
- scripts/buildtrain/rr/test-grade-arm.sh | - | - | test: grade-arm.py counts cargo-blocked, NOT-RUN, no-free-lane and could-not-look (even same-tail) rows as bad; rc 0, N/A and a same-tail red stay out

Ported files:

- scripts/buildtrain/ec2/env-worker_a.sh | /var/tmp/build-train/ec2/env-worker_a.sh | bf4958e453b7 | env for building on that interim host (sourced by the slot files)
- scripts/buildtrain/ec2/env-worker_b.sh | /var/tmp/build-train/ec2/env-worker_b.sh | 7dd3ca8e8292 | env for building on that interim host (sourced by the slot files)
- scripts/buildtrain/ec2/env.sh | /var/tmp/build-train/ec2/env.sh | fa09dd97ee10 | drained ec2-buildnode_a env: fails closed (return 64)
- scripts/buildtrain/fleet/BRINGUP.md | /var/tmp/lane-fleet/BRINGUP.md | caacb615da7e | fleet host bring-up order
- scripts/buildtrain/fleet/bh.sh | /var/tmp/lane-fleet/bh.sh | 57ed8de60800 | reach a fleet build host as builder, host key pinned from the EC2 console
- scripts/buildtrain/fleet/launch.sh | /var/tmp/lane-fleet/launch.sh | 7ccf1512487e | launch one c7i.24xlarge build host in a confirmed AWS account
- scripts/buildtrain/fleet/prep-host.sh | /var/tmp/lane-fleet/prep-host.sh | b4d05f10cc88 | runs ON a new interim clone: hostname, slots, locks, l6-pg2 on 127.0.0.2
- scripts/buildtrain/fleet/push-refs.sh | /var/tmp/lane-fleet/push-refs.sh | ff1e76eb4b43 | push a PR head + current main/integration to a fleet host's clone
- scripts/buildtrain/arm_worker/hostselchain-par.sh | /var/tmp/example-lane/arm_worker/hostselchain-par.sh | 3a58290138fe | run the parallel select arm on a build host
- scripts/buildtrain/arm_worker/hostselchain.sh | /var/tmp/example-lane/arm_worker/hostselchain.sh | 87230301e6c1 | run the serial select arm on a build host
- scripts/buildtrain/arm_worker/l6-docsgate-exec-par.py | /var/tmp/l6-docsgate-exec-par.py | cb4babe61e3d | runs ON the build host: parallel gate executor (keeps a failing gate's logs in <res>.logs/; host-wide lock per shared-resource gate)
- scripts/buildtrain/arm_worker/test-exec-par-keeplogs.sh | /var/tmp/example-lane/arm_worker/test-exec-par-keeplogs.sh | 6ada16278c3d | test: a failing gate leaves its log behind, a passing gate keeps nothing
- scripts/buildtrain/arm_worker/l6-docsgate-exec.py | /var/tmp/l6-docsgate-exec.py | 74955c0523d4 | runs ON the build host: serial gate executor (cargo blocked by PATH stub)
- scripts/buildtrain/arm_worker/remote-arm-par.sh | /var/tmp/example-lane/arm_worker/remote-arm-par.sh | 6674a3628928 | runs ON the build host: parallel gate arm for one PR
- scripts/buildtrain/arm_worker/remote-arm.sh | /var/tmp/example-lane/arm_worker/remote-arm.sh | 0524d55c103f | runs ON the build host: serial gate arm for one PR
- scripts/buildtrain/offload/OFFLOAD-README.md | /var/tmp/lane-nine/OFFLOAD-README.md | be3b3f30ca2c | offload tooling readme
- scripts/buildtrain/offload/cmp-arm.py | /var/tmp/lane-nine/cmp-arm.py | 595d7a40e386 | compare a parallel arm result JSON with the serial arm
- scripts/buildtrain/offload/offload-flutter.sh | /var/tmp/lane-nine/offload-flutter.sh | aac9700fd364 | Flutter pub get / analyze / test on a build host
- scripts/buildtrain/offload/offload-gates.sh | /var/tmp/lane-nine/offload-gates.sh | 9979d2ae457a | run.sh-shaped gate runner through offload.sh (fails back to local)
- scripts/buildtrain/offload/offload-l3.sh | /var/tmp/lane-nine/offload-l3.sh | 8534214ea2e3 | L3's run.sh drop-in running the gate list through offload.sh
- scripts/buildtrain/offload/offload.sh | /var/tmp/lane-nine/offload.sh | 3537e8423707 | run a lane's local command on a build host (push HEAD + overlay, nice 19)
- scripts/buildtrain/rr/arm-par.sh | /var/tmp/example-lane/rr/arm-par.sh | 8b58ca98c872 | one parallel host arm outside a waiter, then grade it
- scripts/buildtrain/rr/automerge-loop.sh | /var/tmp/example-lane/rr/automerge-loop.sh | 6db719d09d29 | retry automerge.sh over automerge-queue.txt until one merge
- scripts/buildtrain/rr/automerge.sh | /var/tmp/example-lane/rr/automerge.sh | ca08deda9d09 | auto-merge one PR on full green with the hand-merge steps
- scripts/buildtrain/rr/ci-grade.py | /var/tmp/example-lane/rr/ci-grade.py | b1cea1e275b0 | grade a PR's checks (latest per check): PENDING/GREEN/RED (dependency of wait-gen3, automerge)
- scripts/buildtrain/rr/detached-rr.py | /var/tmp/example-lane/rr/detached-rr.py | cc1cc0bb7ac4 | run build_train.py remote-run DETACHED on the build host
- scripts/buildtrain/rr/dryq.sh | /var/tmp/example-lane/rr/dryq.sh | c0941c3ec76f | dry-expand a slot queue script safely (refuses if a real launch could happen)
- scripts/buildtrain/rr/ec2-cancel-queued.sh | /var/tmp/example-lane/rr/ec2-cancel-queued.sh | d63f4f5a4605 | TERM one still-queued row waiter (never a started job)
- scripts/buildtrain/rr/gated-cmd-for-tag.py | /var/tmp/example-lane/rr/gated-cmd-for-tag.py | 5613a85cbe4c | rebuild the launch command of a queued gated row tag from wcmd/
- scripts/buildtrain/rr/gated-rows.py | /var/tmp/example-lane/rr/gated-rows.py | 81fd3bfc57f7 | which feature-gated rows (gated-rows.tsv) a change needs
- scripts/buildtrain/rr/gated-rows.tsv | /var/tmp/example-lane/rr/gated-rows.tsv | d731dab0fd17 | table of feature-gated test rows read by gated-rows.py
- scripts/buildtrain/rr/grade-arm.py | /var/tmp/example-lane/rr/grade-arm.py | 84d43a02a99b | grade host-arm result JSON against a baseline JSON; a cargo-blocked, never-run or could-not-look (even same-tail) row is bad (re-synced 2 Dec)
- scripts/buildtrain/rr/hostsar.sh | /var/tmp/example-lane/rr/hostsar.sh | 6f8165ff57ab | read-only sar/run-queue snapshot of both interim hosts
- scripts/buildtrain/rr/merge-int.sh | /var/tmp/example-lane/rr/merge-int.sh | f8345122877c | squash merges onto integration/ExampleOrg-agents, same bar
- scripts/buildtrain/rr/merge-pinned.sh | /var/tmp/example-lane/rr/merge-pinned.sh | 4acac41d2cff | hand squash merge of one PR to main under the full bar
- scripts/buildtrain/rr/merge_bar.py | /var/tmp/example-lane/rr/merge_bar.py | 41bdb5139475 | merge bar PR facts for merge-int.sh / merge-pinned.sh (has --self-test) (dependency)
- scripts/buildtrain/rr/move-queued.sh | /var/tmp/example-lane/rr/move-queued.sh | 42f87bf884ca | move one still-queued slot job to another slot
- scripts/buildtrain/rr/poll-detached.sh | /var/tmp/example-lane/rr/poll-detached.sh | 7f9eeb00a580 | read-only tail of a detached row log on its build host
- scripts/buildtrain/rr/premerge-sim.sh | /var/tmp/example-lane/rr/premerge-sim.sh | f86c65ecbcc7 | simulate the merge: merge-tree, check-anchors, regen, gated rows
- scripts/buildtrain/rr/queue-X-gated-nx.sh | /var/tmp/example-lane/rr/queue-X-gated-nx.sh | dd1f55d8181f | queue the gated rows under nextest-lanes (current gated path)
- scripts/buildtrain/rr/queue-X-gated-serial.sh | /var/tmp/example-lane/rr/queue-X-gated-serial.sh | 233c47b1b607 | queue the gated rows with serial cargo test (old path)
- scripts/buildtrain/rr/queue-X-gated.sh | /var/tmp/example-lane/rr/queue-X-gated.sh | bb1e89ca949f | queue the feature-gated rows (now via the nextest variant)
- scripts/buildtrain/rr/row-cmd-for-tag.sh | /var/tmp/example-lane/rr/row-cmd-for-tag.sh | 2e357b630590 | rebuild the launch command of a queued non-gated row tag from wcmd/
- scripts/buildtrain/rr/setup-rampg.sh | /var/tmp/example-lane/rampg/setup-rampg.sh | 85e0a51fd701 | RAM fsync-off PostgreSQL 16 on 127.0.0.12 for slot test rows (runs ON a build host)
- scripts/buildtrain/rr/slot-q.template.sh | /var/tmp/example-lane/rr/slott-q.sh | 7e5912fa0e2f | template of the 32 slot<x>-q.sh queue helpers (q() launcher for one slot)
- scripts/buildtrain/rr/slotdefault.sh | /var/tmp/example-lane/rr/slotdefault.sh | 78c1dda6a750 | sourced by every queue-X file: an unset L6_SLOT goes through slotpick.sh (heavy rows to the heavy list); no pick = no launch
- scripts/buildtrain/rr/slotpick.sh | /var/tmp/example-lane/rr/slotpick.sh | 056227033b93 | print the slot letter with the shortest queue (read-only; a missing lock file = empty slot; retried read + WARN; scores to the ledger; no fixed-letter fallback)
- scripts/buildtrain/rr/test-slotpick.sh | /var/tmp/example-lane/rr/test-slotpick.sh | 68ce21f59193 | slotpick + slotdefault against a stub host reader (missing lock file, failed read, unset L6_SLOT)
- scripts/buildtrain/rr/wait-gen3.sh | /var/tmp/example-lane/rr/wait-gen3.sh | 2425366c1792 | launch rows at push, cancel queued rows on CI red / head move, run the host arm
- scripts/buildtrain/rr/watch-green.sh | /var/tmp/example-lane/rr/watch-green.sh | 6c5dc3906aa9 | self-grading watcher over finished detached row tags

- scripts/buildtrain/arm_worker/l6-docsgate-sel.py | /var/tmp/l6-docsgate-sel.py | fa262fcfdc17 | runs ON the build host: lists the gates train2 selects for a PR
- scripts/buildtrain/arm_worker/nocargo/cargo | /var/tmp/l6-nocargo/cargo | 56d2b12955b1 | runs ON the build host: PATH stub so no check gate builds Rust (exit 97)
`build_train.py` (already in the repo's scripts/); `ec2/pool.tsv` and `known_hosts*` are state, deliberately not ported.
- scripts/buildtrain/fleet/interim.sh | /var/tmp/lane-fleet/interim.sh | 25f2443517ed | launch one interim build host (c7i.24xlarge, gp3 40000/2000 with a 16000/1000 fallback) in the build account
- scripts/buildtrain/fleet/audit.sh | /var/tmp/lane-fleet/audit.sh | e61757f3bef4 | runs ON a new host: read-only list of anything self-starting (cron, timers, units, linger, credentials by name)
- scripts/buildtrain/fleet/gatearm-tools.sh | /var/tmp/lane-fleet/gatearm-tools.sh | af941b232e6f | runs ON a new host: the check arm's tools (shellcheck 0.11.0 and promtool pinned by sha256, ripgrep, gitleaks, sentinel and node symlinks)
- scripts/buildtrain/fleet/warm.sh | /var/tmp/lane-fleet/warm.sh | 4498a2913a4b | runs ON a new host: low-priority read of the hot paths so their EBS blocks hydrate first
- scripts/buildtrain/rr/stack-carry.sh | /var/tmp/example-lane/rr/stack-carry.sh | 95fd53618d46 | automerge.sh step 8: a stacked child's own code patch-id must be unchanged on the new tip (L9 live gate)
- scripts/buildtrain/rr/test-stack-carry.sh | /var/tmp/example-lane/rr/test-stack-carry.sh | 23e859f7ce1a | test: carries on a squash-merged parent and an unrelated change; refuses moved context; docs-only carries

# cpu-weight: row scopes at half CPU share while they compile (staged 23 Dec 2026 AEDT)

**This README is the one order. `docs/CPU-WEIGHT-RULE.md` holds the why and the measurement and points here.**

The Captain, 23 Dec 2026 about 10:30 AEDT (22 Dec about 23:16Z): throttle the CPU hogs "(not all the way), just say by
50%"; "yes write it up and get it implemented"; "you already have root on interum2"; "ask the observer to
check-your-plan". The observer's check (an independent reviewer, 22 Dec about 23:5xZ): safe switched off; this version
carries its required changes (H1 clippy-driver, M1 rows only and restore only what it lowered, M2 builtin reads, M3
rustc-sem waiters, M4 WARN and the proof on the real kernel, H2 the interleaved trial, H3 step (f), the octal switch,
ConditionPathExists, change-only logging).

**This rule alone merges nothing extra.** It moves CPU from compiles to tests in a burst. The throughput step is (f).

| File | Goes to (worker_b) |
|---|---|
| `cpu-weight.sh` | `/home/builduser/locks/cpu-weight.sh` (recorded by host-mirror: `worker_b ... /home/builduser/locks *.sh`) |
| `train-cpu-weight.service` | `/etc/systemd/system/train-cpu-weight.service` (root; not mirrored: this copy is its record) |
| `test-cpu-weight.sh` | stays here: `bash test-cpu-weight.sh [script]`, 41 checks; 10 planted faults each caught |

What it touches: only login scopes that hold a row wrapper (`.../review_lane*/detached/<tag>.sh`). The merge check
(`rust-overlap.sh` runs over ssh, no wrapper), samplers, picker reads and anything else are never written. Exempt
rows (crit rows, cut builds: the observer, never lowered) are listed by tag regex in
`/home/builduser/locks/CPU-WEIGHT-EXEMPT`; **the switch does nothing unless that file exists**. Off, the script writes
nothing except to put back a scope it lowered (`/run/cpu-weight.lowered`). Root runs a script builder can edit;
builder already has passwordless sudo, so nothing new is granted. If sccache is ever widened on worker_b, every rustc
would run in the server's one scope and this rule would not see it.

## The observer's minute (22 Dec 2026 about 23:5xZ, after reading v2 on disk: 41 ok)

- **Install** (switch and exempt file absent): as soon as L6 reports bring-up items 1 to 10 green and the XO has been
  told the optimiser is about to touch the host. Then the read-back, the readings and the both-ways proof; leave the
  switch absent; send the observer the read-back. The `once` output with the switch absent must show rows above 0 on a
  live row, or the wrapper match is wrong and the trial would be a silent no-op.
- **Trial** (`50 alternate 1200`), not before all of: (i) one hour after the first row on the new machine; (ii) picker
  waiters under 10 at two readings 5 min apart, or two hours after the first row, whichever is first; (iii) the exempt
  file written with L6's patterns (through the XO, never guessed); (iv) the XO told the start minute, from `date`. Then
  start it and tell the observer the minute.
- **During it:** on a load red, `RUST-OVERLAP-OFF` appearing, or waiters over 10 for 5 min in an on block: remove the
  switch and tell the observer and the XO at once. No slot or hold change from anyone for the three hours.
- **After:** the decision in machine-hours to the observer with the TSV path; keep, drop, or step (f) (the observer
  rules; the Captain hears the number).

## Order

(a) **Install switched off**, at the observer's minute (after the r7i.12xlarge bring-up is green and the drain's
backlog has gone through). Tell L6 first; L6 records both sha256 in `rr/CHANGES`. Read back first:
`cat /sys/fs/cgroup/user.slice/user-1001.slice/cgroup.subtree_control` (has cpu), `id -u builder` (1001),
`ps -eo comm= | sort | uniq -c | sort -rn | head -30` during a clippy row and an API build (the names in
`COMPILE_RE`), `pgrep -a sccache` (none). Then copy both files, `sudo systemctl daemon-reload`,
`sudo systemctl enable --now train-cpu-weight.service`, read its first journal lines and `cpu-weight.log` (START, then
`SWITCH start -> off`). Both files are new, so there is no .bak.
**Proof on the real kernel, both ways:** `printf '^l6crit\n' > ~/locks/CPU-WEIGHT-EXEMPT; echo 50 > ~/locks/CPU-WEIGHT`;
in a fresh ssh session `mkdir -p ~/review_lane/detached && cp /bin/sleep /tmp/rustc && printf 'sleep 60\n' >
~/review_lane/detached/cwproof-00000000-x.sh && (bash ~/review_lane/detached/cwproof-00000000-x.sh & /tmp/rustc 40)`;
its scope reads 50 within 10 s, 100 within 10 s after /tmp/rustc ends; a second fresh session stays 100; then
`rm ~/locks/CPU-WEIGHT`, the proof files and `/tmp/rustc`. Also `sudo systemctl daemon-reload` while a scope is lowered:
read whether systemd rewrites it (the loop repairs it within 5 s either way; record which).
(b) **Baseline from the record:** step durations by family on 48 cores, 15-20 Dec (state.db), for the "usual time".
(c) **The trial, interleaved:** `echo '50 alternate 1200' > ~/locks/CPU-WEIGHT` (on in even 20-minute blocks of the
epoch, off in odd ones) for at least three hours and at least 20 contended minutes per arm (host cpu some avg10 over
10 in `cpu-weight.tsv`); extend if short. The TSV gives per minute: state, rows, compiling, lowered, rustc-sem
waiters, host cpu pressure, cpu.pressure on the lowered side and the protected side. Step outcomes come from state.db.
(d) **Brake, live:** a load red (a test red that re-runs green at the same head) inside an on block, or rustc-sem
waiters over 10 for 5 minutes in an on block: `rm ~/locks/CPU-WEIGHT` (every lowered scope back to 100 within 5 s).
(e) **Decide** on machine-hours: test steps timed out, over their usual time, or re-run, on versus off, against the
compile-step hours added. If the off blocks show no test step hurt, the rule is dropped and the unit removed. Record
in `docs/STATE-2026-12-12.md` and `docs/CHANGE-TRACKER.md`.
(f) **If tests are protected with it on:** the next trial is more slots or a higher load hold on the 48-core machine
with it on, measured in merges per machine-hour. Pacing changes only on that measurement, through the XO; the
observer rules.

**Undo:** `rm ~/locks/CPU-WEIGHT`; `sudo systemctl disable --now train-cpu-weight.service` (its stop puts back what it
lowered); remove both files.

**Correction (the observer and the reviewer, 22 Dec about 23:5xZ):** an earlier note here said `After=multi-user.target`
with `WantedBy=multi-user.target` was an ordering cycle at boot. It is not: `systemd-analyze verify` on systemd 259
reports no cycle for that pair. The line was not needed and stays out.

**The waiter brake, as ruled by the observer (23 Dec 2026 about 00:08Z):** compare rustc-sem waiters per COMPILING row in
an on block against the previous off block's median of the same ratio; trip (remove `~/locks/CPU-WEIGHT`) on 1.5 times
that for five minutes. Raw waiters move with the slot fill and with rustc-sem N, which are not the weight. Held altogether
for the half hour from about 00:08Z while L6 steps N 24 to 36 to 48 (the observer's direction: 36 now, 48 after ten
minutes if cores stay idle while compiles queue, back to 24 on CPU pressure over about 40% for five minutes or on timeouts).
The load-red brake and RUST-OVERLAP-OFF stay as written. Analysis takes on and off from the TSV's state column, minute
by minute: 1200-second blocks do not repeat on the hour.

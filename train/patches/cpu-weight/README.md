# cpu-weight: compiles at half CPU share while CPU is short (staged 23 Dec 2026)

The Captain, 23 Dec 2026 about 10:30 AEDT: throttle the CPU hogs "(not all the way), just say by 50%"; "yes write it up
and get it implemented"; "you already have root on worker_b". Design and measurement: `docs/CPU-WEIGHT-RULE.md`.

| File | Goes to (worker_b) |
|---|---|
| `cpu-weight.sh` | `/home/builduser/locks/cpu-weight.sh` (recorded by host-mirror: `worker_b ... /home/builduser/locks *.sh`) |
| `train-cpu-weight.service` | `/etc/systemd/system/train-cpu-weight.service` (root; not recorded by the mirror: this copy is its record) |
| `test-cpu-weight.sh` | stays here: `bash test-cpu-weight.sh [script]`, 17 checks; two planted faults caught (4 and 8 FAILs) |

**Fixed 23 Dec 23:4xZ (the observer): the unit had `After=multi-user.target` with `WantedBy=multi-user.target`, an ordering cycle at boot; the After= line is gone.**

**Install, at the observer's minute, after the r7i.12xlarge bring-up:** `.bak` of nothing (both files are new); copy both,
`sudo systemctl daemon-reload && sudo systemctl enable --now train-cpu-weight.service`, read its first journal lines and
`cpu-weight.log` (one `SWITCH -> off` line). The switch file is ABSENT at install: the loop does nothing but hold every
scope at 100. CHANGES line in `rr/CHANGES` with both sha256.

**Trial:** `echo 50 > /home/builduser/locks/CPU-WEIGHT` for one hour after a baseline hour on 48 cores. Measure both hours:
test steps over their usual time or timed out while rows wanted more than 48 cores (the observer's number), median row
time by family, merges per hour, load reds. **Brake:** a load red, or median compile-row time up by more than the
test-row time saved: `rm /home/builduser/locks/CPU-WEIGHT` (every scope back to 100 within 5 s).
**Undo:** `sudo systemctl disable --now train-cpu-weight.service` (its stop puts every scope back to 100), remove both files.

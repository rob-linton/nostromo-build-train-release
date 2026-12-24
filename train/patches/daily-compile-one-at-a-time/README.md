# A259: the daily compile job runs one compiler at a time (25 Dec 2026)

**State: trial GREEN 25 Dec 09:30 AEDT: 2 of 2 steps, 136 min, lowest free 407 MB, highest swap 5,647 of 11,263 MB, lowest disk 17 GB** (GitHub run 51659579898, `rest compile` alone). LIVE since 25 Dec 09:34 AEDT (lane 6, build-train f2bbfe6c, run.sh 46b51d7e -> 8f438169),
as one file with A262. Goes on top of A256 and A255 v3.

**Why.** On 25 Dec at 07:00 AEDT `rest compile` of the daily run lost its machine: 126 MB free, all 11,263 MB of swap used. Two compilers of
3.4 to 4.4 GB ran at once on a 7 GB machine, in `check-integration-targets-compile`. It has filled the swap or nearly so on every
run since 20 Dec (lowest free 256 to 305 MB).

**What.** One word in `run.sh`: `compile` joins the jobs that run one compiler at a time, as the API tests and clippy do.

**Cost.** Not known until the trial ends. The job took 1 h 10 to 2 h 20 from 20 to 23 Dec, against a limit of 5 h 55.

**Others.** On 23 Dec no other job of the daily run filled the swap; `rest package` came nearest, 8,604 of 11,263 MB.

**Check.** `daily-no-lost-step/test-no-lost-step.sh`: 54 of 54 with this `run.sh` beside A255 v3's files; the repo's 22 tests pass.

**Install.** After A255 v3, while `train-fullrun-daily-main.service` is inactive: `run.sh` to `train/github-full-run/runner/`. **Undo:** revert the commit.

**The observer's condition, 25 Dec 2026 08:38 AEDT.** In force when its trial is green: every step of the job ran and passed, the machine was not lost, the job took under
300 minutes. After A255 v3, never without it. Lane 6 installs on the optimiser's word and reads back run.sh c4dc0209, groups.tsv c22be7d5, rest.yml 3f7d156e, steps.main.txt 2c45f881.

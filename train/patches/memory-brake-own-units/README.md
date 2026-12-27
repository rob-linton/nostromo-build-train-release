# A325: a kill in the memory test's own unit is said, not counted

State: LIVE since 27 Dec 2026 15:56 AEDT (the observer's yes 15:56 AEDT to patch sha256 3d0c8abb9fa7fe51).

**Why.** The memory test (`sampleci-over-memory-*.service`, a user unit on the build machine) fills its own memory until the kernel ends it.
`MEMORY-BRAKE oom` counted that as a kill of the train and told lane 6 to take slots back. On 27 Dec 2026 it fired falsely at 09:33 and at 15:31 AEDT.

**What.** `watchdog.py`: when the kill counter rose in the last hour, the watchdog reads the build machine's journal (one read, 0.9 s; none when
nothing rose) and leaves out at most one kill for each unit `sampleci-over-memory-*` that ended by a memory kill inside the same sample gap. It says so
on the page: `MEMORY-BRAKE own-test`, a note, "3 kills in the memory test's own units, not counted". Everything else counts as before: another
unit, a second kill in the same gap, a journal that could not be read.

**On the record.** Since the machine's start the counter rose four times (27 Dec 09:33, 09:34, 09:38 and 15:31 AEDT); each has its
`sampleci-over-memory-` unit in the journal, at most 20 s before the sample. On the live record, read before 15:54, the old rule warns, the new one notes.

**Tests.** `python3 train/tests/test_watchdog.py`: 136 passed with the patch; the new cases are in `l4_memory_brake`.

**Install.** `git apply train/patches/memory-brake-own-units/watchdog.patch`, push, pull, then `systemctl --user restart train-watchdog` (it keeps the code it started
with) and read its first journal lines. Undo: `git apply -R`, push, pull, the same restart.

**Two limits, taken by the observer.** (1) The rule trusts a unit's name: anything that runs as the build user could carry it. That is enough here,
because the brake is advice to lane 6 and a killed row ends red by itself; it is no reason to let another rule rest on a name. (2) The machine's
name (`worker_b`) stands in the call as in the alert: when the machine changes, both change.

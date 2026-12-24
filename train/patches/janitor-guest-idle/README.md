# A257: the janitor cleans a guest folder that has had no write for 24 hours (25 Dec 2026)

**State: LIVE since 25 Dec 2026 07:55 AEDT** (lane 6, 09edffcf). 151 of 151 planted faults caught; the whole test in the installed checkout: 478 PASS, FAILS 0.

**Why.** On 25 Dec four `remote-target-guest` folders (slots o, 2k, 5, 9) held 183 GiB with no write for 33 h or more. The settings
of A253 kept every guest folder, whatever its age.

**What.** A new setting, `guest_idle_h`. A slot's `remote-target-guest` goes only when nothing was written in it for that many
hours, its slot is idle, and more than 50% of the disk is used; it then goes before any other warm folder. 0, the default, is the
old behaviour. The time is the newest of the folder's top level, its `.fingerprint` and its `deps` folders, read at the plan and
again on the host just before the rename. A time that cannot be read keeps the folder.

**INSTALL ORDER MATTERS.** The settings file no longer says "never" for guest folders, and the janitor of today does not know
`guest_idle_h`: with the new settings and the old code, a guest folder of any idle slot could go. So:
1. `~/train-v3/DISK-JANITOR-OFF` written, and no pass running;
2. `disk_janitor.py` to `train/bin/`, `test_disk_janitor.py` and `disk-janitor-mutants.py` to `train/tests/`, one commit, the
   installed checkout pulled, its sha read;
3. then `disk-janitor.conf` to `~/train-v3/`, its sha read;
4. `python3 -B train/tests/test_disk_janitor.py` whole in the installed checkout (about 6 min): `FAILS 0`, or undo;
5. `DISK-JANITOR-OFF` removed.
**Undo:** the same with the stop file first, the settings back before the code.

**Checks**
- `test_disk_janitor.py`: 11 new checks (written 23 h ago stays; 25 h goes; a slot with a lock holder, a process, a fresh pick or a
  running row keeps it whatever its age; dated again on the host). The whole file passes.
- `disk-janitor-mutants.py`: 151 planted faults, six of them new. Two older ones (`budget-most-recently-used-first`,
  `budget-by-the-target-alone-not-the-slot`) look for lines this change moved, so their text is updated. Lane 6 gets this patch
  only when all 151 are caught (the observer, 25 Dec 2026 06:35 AEDT).
- `test-guest-conf.py`: the settings, read by the janitor beside it.

**Not known:** how long a compile takes in a folder that was cleaned. The one-off clean of the four gives that figure.

# rustc-sem.sh: wait on a place, do not poll (A291, LIVE since 08:40:22 AEDT 26 Dec 2026)

Live file: `/home/builduser/locks/rustc-sem.sh` on the build machine, owner lane 6. d6e96225 -> bfba4f9e.

- **Why.** 08:35 AEDT: 108 compiles waited for one of the 64 places; each try started a process per place. 6,274 new processes a second, 16% system time, 1% idle.
- **Change.** One look at `/proc/locks` for a free place, then a sleep in the kernel on one place for one to two seconds. The number of places (64), the memory
  floor, `rustc-sem.first`, the version-probe pass and the oom score stay as they were.
- **Measured** on the fleet box, 100 waiters on 64 taken places for 10 s (`many.sh`): 69 s of processor time before (6.9 processors), 5.1 s after (0.5).
- **Test.** `bash test.sh rustc-sem.sh` in a scratch folder (`RUSTC_SEM_BASE`), never the live locks. Both files keep every promise in it; the gain is only in `many.sh`.
- **Install.** `cp` to a new name beside it, `bash -n`, then `mv` over the live name. **Never write into the live file**: about 100 waiting shells are reading it.
  Old and new waiters use the same place files, so both can run side by side.
- **Undo.** `mv` the backup back the same way.
- **After it.** New processes a second, system share, and rows ended an hour, before against after.

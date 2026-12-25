# slotpick-lock-reread (A267): a live row's slot is no longer handed to a second row

For `rr/slotpick.sh` (lane 6), built on the live file 385d171e. One command line changes, inside the picker's read of the slots.

**The fault.** Lane 6, 25 Dec 2026: slot `t` held l6one19685-22c8813e from 02:16:37Z; at 02:20:39Z auto-one's pick chose `t` again for l6one19690-fabf290e. That row waited 24 minutes with 35 slots free,
until lane 6 stopped it by hand. The picker's own line at that pick reads `t=0/13462`: it counted nobody in the slot.

**The cause.** Since 22 Dec 13:42Z the picker checks `/proc/locks` for a live holder and reads the slot as free when the entry is missing (this cleared the dead holders of that day). The kernel hands that
list out in several reads, and an entry can be missed when other locks change in between. One look is then enough to call a live holder dead.
- Measured: a lock held by one process before and after was missing in the read between, once in 269,998 checks on a quiet minute (25 Dec, 02:54Z).
- In the picker's records (auto-one's launches only): before the check, 9,633 reads of a slot in use and no unexplained miss (43 were the three dead holders lane 6 cleared by hand). Since: 30,874 reads,
  9 misses, on nine different slots. 6 of the 9 were then picked, because an empty slot wins.
- Not proven for slot `t` itself: nothing recorded the kernel's list at that second. No other path to a count of 0 was found (the queue tool rewrites its text in place, never empty).

**The change.** A holder is dead only when three looks, 0.1 s apart, all miss it. A dead holder costs 0.2 s a read; a live one costs nothing more.

Check: `bash test-slotpick-lock-reread.sh slotpick.sh` (5 pass; the live file fails d and e). Lane 6's `test-slotpick-dead-holder.sh` still passes. Undo: the `.bak`.

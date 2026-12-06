# Patch: re-read the PR head after waiting for a slot (stale launches)

> **Status, 6 Dec 03:40Z: only the `slotdefault.sh` hunk is to be applied.** The `queue-X-coversplit.sh` and
> `autocover.sh` hunks are SUPERSEDED by lane 6's own change to the live coversplit (b14dea8c -> 3d94bb77, 03:33Z: it
> reads the PR head before each gate and every 60 s while a gate row waits, and frees the per-PR lock) and have been
> moved to `superseded/`. Do not apply them. The slotdefault hunk ships inert (no caller exports `L6_HEADCHECK` yet);
> lane 6 keeps it for two cases its poll does not cover: a merged or closed PR (the pull ref does not move on a
> merge) and the up-to-60 s window between its last poll and the launch. Opting coversplit in is lane 6's follow-up.

Finding (v3 reaper dry run, 6 Dec): rows START on a head the change left long before. `cover15853g8372-be9690e9-j`
started about 00:59Z; #85853 had been at 97978af5 since before 00:32Z. Cause: autocover's `cover_finish` waits up to
4 hours per gate for a slot inside `slotdefault.sh`'s HOLD loop and then launches the head it was given.

Three files, each a patched copy beside its `.orig` (the live file as read) and a `.diff`:

| File | Change | Live sha256 (first 12) the patch was made against |
|---|---|---|
| `slotdefault.sh` | on the got-a-slot path, if the caller exported `L6_HEADCHECK="<PR> <head40>"`: re-read the PR; moved, merged or closed prints `HEAD-MOVED-NOT-LAUNCHED #PR <old8> -> <new8>` and exits 6 with nothing queued; unreadable prints `HEAD-UNREAD` and launches | 5200ab851941 |
| `queue-X-coversplit.sh` | exports `L6_HEADCHECK` for each gate row (off with `COVERSPLIT_HEADCHECK=0`), passes the token on and stops at the first one | 3ad5a9c25759 |
| `autocover.sh` | `cover_finish` reads the token, drops the held marker and logs `HEAD-MOVED` (no retry; the new head's arm gets its own covers) | a012403c0631 |

Placement and the families that stay off are lane 6's (6 Dec): the check is opt-in, so rawrow/rq proof rows, gated rows
at a base commit, union, sim, cut and lab rows and chatfull are untouched. A pinned `L6_SLOT` (a mover relaunch) skips
it. One known cost: the pick was already written to the picker's ledger, so a refused launch still charges one pick.

Test: `bash test-headcheck.sh` (stub picker, stub PR read, no launch): 10 cases.
Not covered: `queue-X-armcover.sh` (lane 6 to extend the same way), and a row that waits in the remote slot queue
after launch (the reaper covers that).

# auto-one.sh: one caller at a time per change (24 Dec 2026)

**State: LIVE** since about 02:41Z 24 Dec 2026 (lane 6, through the XO; the observer reviews after). Backup and undo:
`auto-one.sh.bak-l6-20261224T024106Z` beside the live file.

**Defect.** `one()` checks the placed marker (`launch/.autoone-<PR>-<h8>`) first and writes it only after the signer's dry read. A hand
call (`auto-one.sh <PR> <head> <base>`: `rs-one.sh`, the restack and place scripts in `/tmp/lane_six`) and a sweep that meet at the same
change both see no marker, and both place its row. Measured from `state.db`: 24 pairs of rows with the same name and commit running at
once, from 23 Dec 03:49Z to 24 Dec 01:39Z; the second rows used 6.65 row-hours (6.13 of them on 23 Dec, 0.9% of 672 slot-hours).
None in the 5 days before.

**Change.** A lock per change around the old function (now `one_`). The second caller logs `ONE-BUSY` and leaves; the first is placing
the row, and the next sweep looks again. The lock is closed for everything `one_` starts, so a row that waits hours never holds it. A
dry read takes no lock. A lock file that cannot be opened means no lock, as before. A draft fill that meets a busy change gets the
filler's usual 30-minute skip stamp. Off: `AUTOONE_ONELOCK=0`.

**If a holder dies** (killed, crash, reboot) the kernel drops the lock with the process; the file left behind means nothing, and the next
call places the row (in the fixture, a holder killed with SIGKILL part-way). A holder that HANGS keeps the change busy until it ends;
a sweep hung there would already have stopped every change, as before. Not changed by this patch: a caller that dies between writing the
placed marker and starting the row leaves a marker with no row, which the re-look (600 s) has to pick up.

**Files.** Built on live sha256 03cee177eacbeb48; patched e97a28c6072c6e32. `fixture.sh <file>`: the live file fails 2 of 5 (it
places 2 rows), the patched file passes 12. The fixture puts a stand-in in place of the slow function; it does not run a real sweep.

**Verify after:** no two `l6one<PR>-<h8>` rows with the same name running at once, and `ONE-BUSY` lines in `rr/auto-one.log`.

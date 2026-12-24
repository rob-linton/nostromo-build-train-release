# reap-current-guard: a row over 30 minutes old at a current head is not stopped by hand

24 Dec 2026, the optimiser; the observer's ruling (21:43 AEDT), the XO's ask through lane 6. Lane 6 installs `reap-pgid.sh.after` as
`rr/reap-pgid.sh` (base c851a4ef).

At 10:01:27Z on 24 Dec seventeen rows were stopped together, 10.2 row-hours. At least ten were at heads still current 40 minutes later.

- Refused (exit 1, `REFUSE`): the tag's head is in `rr/pr-heads.tsv` and the row has run over 30 minutes (`REAP_CURRENT_MIN`), or its age cannot be read.
- On purpose: `REAP_CURRENT_OK="<why>"`; the reason is printed.
- Not asked: a new-head word that ends in another head's 8 hex digits, `merged`, `closed` (the reaper's words), a queued row.
- Heads list missing or over 10 minutes old: the stop goes on with a `NOTE`.
- The part that runs on the build machine is byte-identical.

Test: `bash fixture.sh` (15 passed); on the old script it fails 8. Undo: the `.bak` copy back.

The other stop tools have no such check. `ec2-cancel-queued.sh` stops only queued rows, so no work is lost. `ec2-stop-started.sh` stamped none of the
353 rows stopped in the 48 h to 10:49Z on 24 Dec (all carry `stop=reaper-pgid`); by hand its last uses in `rr/CHANGES` are 17 Dec, each refused.
The observer read the patch and said yes, 21:49 AEDT 24 Dec.

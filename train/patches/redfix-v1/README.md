# redfix-v1: the red-fix start order (14 Dec 2026)

The Captain, in the optimiser session at about 12:56Z on 14 Dec 2026: "yes, send lane 6 the redfix spec with the 3-row cap".

- `redfix-v1.diff` (sha256 2f9f344d95e711cd) turns `rr/slotpick.sh` ac46940b into d0eeff8de43f9a6b. The full file is staged at
  `/var/tmp/bt-narrow-stage/redfix-v1/slotpick.sh`.
- A caller is class 1 only when its launch is flagged (`SLOTPICK_CRIT=1`), its hint's `#<PR>` heads a `rr/crit-prs.txt` line
  with `crit=redfix` and a future `until=<epoch>`, and fewer than `SLOTPICK_RFIX_CAP` (3) picks for that PR carried `RFIX` in
  the last `SLOTPICK_RFIX_WIN` (7200) s. The pick line reads `CRIT RFIX <slot>`. Order only: no gate reads it.
- `fixture-redfix.sh [slotpick-file]` uses lane 6's `test-narrow-crit.sh` harness (temp dirs, a stub `bh.sh`, nothing
  launched). On the staged file 16/16; ac46940b fails R1 R1b R5b R5c R5d; the narrow v2 (14a892dd) fails 10.
- Lane 6 installs it after restoring ac46940b at the 13:00Z read. The undo is to restore the `.bak`.

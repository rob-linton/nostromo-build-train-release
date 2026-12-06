# One-copy guard lines for lane 6's four loops (service cut-over, 6 Dec 2026)

Each loop's live script gets the one-copy guard before its unit `train-<loop>` is enabled, so that a hand start beside the
running unit is refused (rc 75). These are the lines `train/services/install.sh --guard <loop>` writes (lane 6's own tool,
taken over at 81ce8afd); they are staged here as whole files and diffs so the owning lane can review and install them by
its own rule (backup, `.new`, `mv`, sha read-back, CHANGES line).

| Loop | Live script (sha256 when staged) | Staged file | Added |
|---|---|---|---|
| rampg-avoid-sync | `rr/rampg-avoid-sync.sh` c10f35ea619d | `rampg-avoid-sync.sh.new` feb7115cbbe0 | 1 line after the `#!` line |
| autocover | `rr/autocover-loop.sh` 847a874628a2 | `autocover-loop.sh.new` 69a62ccaa7f4 | 1 line after the `#!` line |
| slot-mover | `rr/slot-mover.py` 358064fe8105 | `slot-mover.py.new` 2c91e4a1debf | 2 lines after the first `import` |
| merge-main | `rr/automerge-loop2.sh` bfaa2beb985c | `automerge-loop2.sh.new` e7a68477b24a | 1 line after the `#!` line |

A running copy is not affected by the edit (the file is replaced by rename; a running shell or interpreter keeps the old
one). The guard is read at the next start. If a live script has changed since these were staged, regenerate: the sha in
the table must equal the live file's before the staged file is used.

Order agreed with lane 6 and the XO: rampg-avoid-sync, autocover, slot-mover, merge-main last; one at a time, at least
35 minutes apart, each at a minute the XO gives, each by `train/bin/cutover-at.sh <HH:MM> <loop>`.

# precheck-doclinks.sh keeps the count of a tree (A289, staged 26 Dec 2026)

`rr/precheck-doclinks.sh` (lane 6's) unpacked the whole product tree twice for each docs-only change in each signer round: once for main, once for main with the
change. A tree's count cannot change, and the checker is part of the tree, so the count is now kept by the tree's id in `/var/tmp/l2sim-doclinks-cache` for a day.
A half-unpacked tree gives no number (it gave a wrong one before) and nothing but a plain number is kept.

- `precheck-doclinks.diff`: 1b7d4a5c -> e8888922. Whole file staged at `/var/tmp/bt-narrow-stage/doclinks-cache/new.sh`.
- `test.sh <script>`: seven checks; the new file passes, the old one fails "the second call unpacks nothing".
- Two real changes, 26 Dec 07:52 AEDT: old 50 s; new 58 s on an empty store, 3 s after; the same lines each time. The 3 s hold while main stands
  still; when main moved, main is counted once a round and each change again: about 40% saved (an estimate).
- The signer keys its grades on this file's stat, so one round after the swap grades every change again.
- Undo: put the `.bak` back; the store can stay.

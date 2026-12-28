# The guide's timing file left out on the build machine (A341): a record, nothing reads or runs this folder

- **LIVE since 28 December 2026**, on the observer's yes of 13:12 AEDT to exactly these sums. The folder: the observer's yes of 22:48 AEDT.
- `pairwatch.diff` made `train/bin/pairwatch.py` bdf2aecefdc2043a70a4ca94fdf7c7d36455c872db57c7ab6155ce50b3a2383f into a971fbab78777b0797124342b55cd64c0c11a1841dd9e1383246fefa80682d36, installed 22:48 AEDT by the optimiser. Undo: `git revert` of 130fd9adc, or `patch -R` with the diff, then push.
- `named-cover.diff` made `rr/named-cover.py` 2f7adcaec56ff00e25e2d1acd0f938e509cab12962c6469abeaaa5a85ddfdd48 into bda39dbaa570b17e0ade432ed810ae7d2d1777b113c5817f98c819c7016ac0e7, installed 22:48:54 AEDT by lane 6. Undo: its backup `rr/named-cover.py.bak-fdcc94b3-28dec`.
- What it does: `pr_2026_12_04_s1325_guide_timing_tests` is placed by neither script; each writes a line that says so. Main's daily run has the file (API shard 3).
- No rule, gate or check comes with it. Why and the cover: row A341 of `docs/CHANGE-TRACKER.md`.
- Its test, `test_a_file_that_measures_time_is_left_out_and_said`, stands in `train/tests/test_pairwatch.py` since 22:52 AEDT.

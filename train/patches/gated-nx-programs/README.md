# A whole-crate nextest row shows which test programs ran

State on 18 Dec 2026: **staged, not installed** (L6 owns the file; the observer reads it first; with or before the signer's TRAIN2-TESTS half).

A gated row that runs a whole crate under nextest keeps the last 12 lines of its log, so the signer cannot see which test files ran. With
its TRAIN2-TESTS refusal in, a PR that lists such a file would be stuck: auto-one skips the file (a green whole-crate step covers it) and
the signer sees no test of it. L9's dry run on the last 200 merged PRs: 10 listed tests on 4 rows (`sampleci-mcp[mcp-server]`, `sampleci-agent[pg]`).

The change: after the tail, print the first PASS line of each test program (`gated-nx-progs.sed`, applied to the slot's `q()` by
`queue-X-gated-nx.sh`). L9's collector already reads that line. For `sampleci-mcp` that is at most 119 lines a row. A plain cargo step prints
nothing more. No test, command, label or return code changes.

`bash fixture.sh <queue-X-gated-nx.sh> <gated-nx-progs.sed>`: 6 passed; 2 fail on the live file (bd57a2c2). It launches nothing.

Install: `gated-nx-progs.sed` into `rr/` first, then the script (b9e1260c), with a `.bak` and a `rr/CHANGES` line. Undo: the `.bak`.

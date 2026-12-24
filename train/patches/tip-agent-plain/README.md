# A254: main's hourly check builds sampleci-agent alone (LIVE since 24 Dec 2026 17:50:54Z)

**What.** One step in lane 9's `tipcheck/run2.sh` (node_a), main only, once per main tip: `cargo check --locked -p sampleci-agent`. It never runs on a change and holds no merge.

**Why.** Every other step builds `sampleci-agent` beside crates that switch its features on. #89475 left it not compiling alone (E0432, `crate::engine`), as the package build
compiles it, and no train step saw it. #89501 cured it at 13:46Z on 24 Dec.

**Whose word.** The observer, 25 Dec 03:31 AEDT: yes, with a red and a green fixture, once per tip, never holding the queue. The observer reads the diff; lane 9 installs.

**Measured on the build machine (24 Dec), not on node_a:** exit 101 in 16 s at 018386ea (the red); exit 0 in 15 s from an emptied folder and 3 s again at 248797a9 (the green).

**Files.** `run2.sh` cc3f8efa is the live e62548b4 plus five lines. `test-tip-agent-alone.sh <run2.sh>`: 6 of 6 here; the live file fails it. A249b's test still passes, 10 of 10.

**Install (lane 9), between two passes:** check the live file is still e62548b4, keep a `.bak`, copy, run both tests on the installed file, one CHANGES line.
**Undo:** put the `.bak` back.

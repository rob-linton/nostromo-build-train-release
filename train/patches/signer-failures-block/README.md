# signer-failures-block: INHERITED names a red step's failures from cargo's closing "failures:" block too

For lane 9 (`/var/tmp/lane-nine/autosign-l9.py` is lane 9's file), through the XO. Optimiser, 20 Dec 2026, on the observer's P2
`signer-misses-names-with-nocapture` (harness-backlog, 18 Dec; L9 BACKLOG.md 2026-12-18T01:48:22Z) under the Captain's
"create an unfreeze to fix all the P1's and P2's" (20 Dec).

- The defect: the INHERITED emitter in COLLECT reads failing names only from `test X ... FAILED` and `---- X stdout ----`.
  With `--nocapture`, tracing lines land on the `test X ... ` line and no stdout blocks print, so a red base step reads
  "N failed but 0 named" and INHERITED credits nothing (#87487 blocked 18 Dec 12:50 AEDT).
- The fix (awk, 5 lines): after a `failures:` line, an indented bare name (`^    [A-Za-z0-9_:]+$`) is a failing test (kind F,
  the same kind as before; names are a set, so plain output that prints both forms counts each once). A `---- X stdout ----`
  line or the `test result:` line ends the block, so an indented word inside a stdout block is never a name.
- Live file at staging: sha256 in LIVE-SHA (copy: autosign-l9.py.live). Patched: autosign-l9.py; diff: autosign-l9.diff.
- Test: `python3 fixture.py autosign-l9.py.live` passes 3 of 4 and fails the nocapture case ("binary api_05: 2 failed but 0 named",
  the 18 Dec message); `python3 fixture.py autosign-l9.py` passes 4 of 4. The fixture takes the awk and inh_items() out of the
  file and runs nothing else, plus `bash -n` on the whole COLLECT script.
- v2 (20 Dec, L9's review of v1 6da5c1e6): v1 had an apostrophe in an awk comment inside COLLECT's single-quoted awk
  argument, so COLLECT failed `bash -n` ("syntax error near unexpected token `{'") and would have failed every collect. v2
  rewords both comments with no apostrophe, adds the `bash -n` case (v1 fails it), and sets GRADE_VERSION to
  '2026-12-20.failblock+sec:' (the old value kept on the next line as a comment) because verdicts change. L9: renumber it
  to your scheme if you prefer.
- No build work, no re-runs: it changes how an existing log is read.
- Install (L9): check the live sha still equals LIVE-SHA (else re-apply the diff on the live file and re-run the fixture), .bak,
  copy, `python3 -m py_compile`, `python3 fixture.py /var/tmp/lane-nine/autosign-l9.py`, a CHANGES.md line. Undo: restore the .bak.

# sweep-default-features (A271): the chat reads sweep without its feature list

State: live since 25 Dec 2026 18:38:59 AEDT (lane 6, on `rr/auto-one.sh` 81edcdfe1082e577). New file: ee060c8f438c6215.

The edge `T:edge-chat-reads-level-sweep` lost its 13-feature `--features` list. The file and its harness have no feature gate, and its own header
gives the command without features. It then tests the code as shipped, and A270 lets it use the row's own sample_project-api build.

Measured on main 85f6cdac: the same 31 tests, by name, with the list (optob-85f6cdac-2e) and without it (optnw-85f6cdac-2s). In a row beside the
API-named step (optnx-85f6cdac-2m) its build took 31 s. Repeat builds of this step cost 8.8 row-hours in the 24 h before.

Check: `bash test-sweep-default-features.sh <auto-one.sh>` (4 ok; the file before fails one). Undo: the `.bak`. Off: `AUTOONE_CHATREADS=0`.

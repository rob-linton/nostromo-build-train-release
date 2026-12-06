# The whole-crate run waits until a commit is otherwise ready (phase 1 of docs/TEST-SCOPE-B.md)

Nothing in this folder is installed. Three parts, three owners:

| Part | Owner | State |
|---|---|---|
| `whole_crate_view(pr, head40)` in the signer: the signer's own answer with the full test-suite requirement left out (the dict is specified in `wholecrate-due.py`'s header) | lane 9 | briefed by the XO; starts after the release 37 cut |
| `wholecrate-due.py`: turns that answer into exit 0 DUE / 1 NOT-DUE / 2 COULD-NOT-LOOK, and with `--record` writes both definitions ("ready" and "early") to `~/train-v3/wholecrate-record.jsonl`, one line per change of answer | this repo | written; `python3 train/tests/test_wholecrate_due.py` (12 tests); goes to `rr/` when lane 6's part does |
| `tlhold_filter` in `rr/tlhold-int.sh`: drop `scripts/check-tests-lane.sh` from a commit's cover list unless the script above exits 0; keep the held marker; the switch file `rr/WHOLECRATE-WHEN-READY` (absent, `record`, `on`) | lane 6 | briefed by the XO; starts after the release 37 cut |

Exit 2 (could not look) must be treated by the caller as "do not launch, ask again next pass", never as DUE, and it is
logged: a signer that cannot be asked for an hour is an alert, not a silent hold (the watchdog line is this repo's).

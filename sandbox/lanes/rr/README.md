# Merge facts and check admission

These excerpts take in-memory snapshots. They never fetch a change, launch a check, or merge. Run the synthetic tests from the release root with `python3 -I -B train/tests/test_admission.py`.

`merge_bar.facts` preserves the compact report of head, draft flag, change state, retained check count, unsuccessful checks, hold labels and closing phrases. A zero count by itself says nothing about readiness. The original formatting uses spaces and pipes without escaping every possible input. Closing phrases are textual matches across the title, body and every commit because a squash message can include any of them. The URL pattern uses a reserved example domain.

A cancellation counts unless a non-cancelled run exists in the same workflow for the same check. This review version groups runs by the pair of names. Names containing a slash can otherwise make unrelated checks look identical. Callers can set `output_context` to exclude the evaluator’s own bare status, `deferred` to a compiled pattern for unfinished background checks and `hold_labels` to a collection of labels. All three settings are empty by default. Completed background failures still count.

`train/lib/guests.py` preserves the result classifier and freshness rule. A build restriction can coexist with a passing result. A blocked numeric failure takes precedence over a known baseline failure. The log marker is synthetic. A reported revision prefix overrides timestamps, with no minimum prefix length here. Without a usable revision pair, only a strictly newer result counts as current when the commit time is known.

`train/bin/optional_looks.py` retains the comparison order and returns a category and names in place of the original display strings. A missing baseline leaves failures unattributed.

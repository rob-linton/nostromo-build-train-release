# fullrun.py: retry the cost check's `gh api` reads on HTTP 5xx

Staged, NOT live. It was installed at aa887516 (19:0xZ 22 Dec 2026), then reverted the same hour: a train script change goes to the observer to read before use, and the observer has put it in the Captain's batch (XO, 23 Dec 2026 ~06:05 AEDT).

Why: at 05:19 AEDT 23 Dec one HTTP 502 among ~100 job reads made `check_limit` refuse, so the daily main `tests` half pushed nothing.
Change: `gh_api()` retries a `gh api` call up to 3 times, 20 s apart, only on a 5xx or a timeout. A 4xx returns at once.
Fixture: `train/tests/test_github_full_run.py` class `GhRetry` (3 tests; they fail without `gh_api`). With the change, 25/25 pass.
Apply: `git cherry-pick aa887516` once the Captain says GO.

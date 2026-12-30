# History and release scope

The captured source runs from 6 to 30 December 2026. There are 5,563 source revisions across 81 branch tips, including 5,508 revisions on the original default branch and 230 merges. Each source commit has one corresponding review commit with the same ordered parents, author time, committer time and time zone offsets. The other 80 branch tips are archived under neutral `history/branch-*` tags. They are references for studying the graph.

Commit messages summarize the affected areas. Authors and contributors use public aliases or pseudonyms. Original free-form messages, branch names, private addresses, signatures and commit IDs were not copied. A separate preparation commit records the earlier offline review at its original date. The current merge integrates the full application with that walkthrough and the expanded reproduction guide.

## What survived

Of the source revisions, 3,109 change the retained tree relative to the first parent. Another 2,454 preserve the date and parentage with no visible tree change. Of the latter, 2,424 changed only the operational directory. File filtering and neutral substitutions can leave historical trees incomplete.

The application comparison counts `.py`, `.sh` and `.c` files in `train/` and `lanes/`, excluding `train/patches/`. All 385 paths have a sanitised counterpart. This includes 153 implementation and support files, 120 test files, 105 measurement files and seven archive files. All 747 revisions touching this group have a visible change in the rewritten graph. Names and settings can differ from those used on the original machines.

| Area | Treatment |
| --- | --- |
| [Application](../train/) and [lanes](../lanes/) | Retain the decision logic, execution paths, collectors, build machinery, guardrails and tests. Keep configuration examples empty where they would otherwise disclose deployment settings. |
| [Operational tree](../live/README.md) | Retain 1,355 reusable scripts, controllers, checks, services and timers at the captured tip. Exclude generated per-job commands, scratch files and machine or job records. |
| [Patch archive](../train/patches/) | Retain 498 of 560 files. Remove captures, one-off outputs, opaque payloads, private job tables and obsolete checksums. |
| [Research](README.md) | Retain the technical overview, papers, citations, notes, tables, scripts and figures. Omit unredacted PDF exports, private operator instructions and identifying quotations. |
| [Offline examples](../sandbox/README.md) | Use separate fixtures and a virtual clock. The comparison helpers in this directory include a correction for workflow names containing a slash. The historical helpers retain their original behavior. |

The source tree uses ordinary file modes to prevent accidental direct execution. Code and service definitions can still be run explicitly. Several historical scripts refer to external projects or removed data. One original shell variant, `live/lane_six/opn-run.sh`, has an unmatched final branch. The review tip disables it and comments the orphaned line. The original structure remains in the corresponding historical revisions.

To study changes by path, use the following commands from the checkout.

```sh
git log --all --full-history -- train/sched/pick.py
git log --all --full-history -- train/bin/measure/
git log --all --full-history -- docs/whitepaper-2026-12-28/
```

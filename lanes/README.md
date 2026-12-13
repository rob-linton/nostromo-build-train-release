# lanes/: the merge path's source

The operator, 13 Dec 2026: "not all of the build train is under source control ... fix it". The full plan is in
`docs/SOURCE-CONTROL.md` (part C2 and C3).

- `manifest.tsv`: each merge-path file, its live path, its owner lane and that lane's change log.
- `rr/`, `lane_six/`, `lane-nine/`: the files, imported as they ran on 13 Dec 2026 ~12:25Z (all 26 SAME at import).
- `sync.py status`: read-only, repo copy against live file. DRIFT means an in-place edit not taken into the repo, or a
  repo change not yet installed. It never stops a merge.
- `sync.py import <file>`: take the live file into the repo (adopting a file, or taking an in-place edit); then commit.
- `sync.py install <file> [--apply]`: put the committed and PUSHED copy live (observer 13 Dec: a commit on no remote branch is refused unless `--unpushed-ok`, logged UNPUSHED), with a `.bak-lanes-<UTC>`, a sha read-back, a line
  in the owner's change log and the install record `~/train-v3/lanes-installed.tsv`. It refuses an uncommitted copy, a
  failed `bash -n` or Python parse, and a live file edited in place since the last install.
- `tests/test_sync.py`: run it before changing `sync.py`.

How a lane works once it adopts a file: edit it in a build-train worktree, run its fixture, push to `main` (the observer
reads a train-script change), pull the installed checkout, then `lanes/sync.py install <file> --apply` from it.
`live/` stays the recorder's history of what actually ran.

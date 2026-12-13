# syncguard: rr/merge-int-l9.sh never squashes a sync branch

Installed 14 Dec 2026 (22:03Z guard, 22:1xZ comment); L6 found the #86447 title slip; observer OK 09:02/09:03 AEDT; XO yes.

- A head branch `PR/l1-sync-*` that does not qualify for `--merge` (title `merge: main <sha> into integration/ExampleOrg-agents`
  AND that sha in the head's history AND on origin/main), or a PR whose title/branch cannot be read (one gh call), STOPs
  with exit 15 instead of squashing. automerge-l9.sh treats any rc without a DONE line as a STOP.
- Known, not covered: a non-sync branch with the sync title and main's sha in its history still lands with `--merge`.

Fixture: `bash fixture.sh <path-to-merge-int-l9.sh>` runs that file's own method block (from `how=--squash` to
`method $how`) with `fx/bin/gh` and `fx/bin/git` stubbed. 7 cases; the installed file passes 7/7, the pre-guard file 2/7.

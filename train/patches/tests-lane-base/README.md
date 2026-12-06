# check-tests-lane.sh: measure a change against its own base branch (draft for lane 5)

Why. The operator ruled on 5 Dec 2026 that a change is tested on what it changed, and on 6 Dec that the only full run
on the train is the pre-release cut. `scripts/check-tests-lane.sh` measures "what changed" from
merge-base(HEAD, origin/main), fixed in the script, and widens to the whole backend when `backend/Cargo.toml` or
`backend/Cargo.lock` is in that diff. A change that targets `integration/ExampleOrg-agents` (or a `PR/*` branch stacked on
it) carries that whole branch's difference from main, manifest included. From the kept step logs of 24 hours (163 runs):
base main 52 runs, 6 whole backend; base not main 90 runs, 77 whole backend, about 105 minutes each against about 42.
Detail: `docs/CENSUS.md`.

What the draft does (the observer's five points, 6 Dec):

1. The base branch name reaches the script by environment only: `CHECK_TESTS_LANE_BASE=<GitHub baseRefName>`, set by
   the train's launcher (lane 6). Unset or empty is `origin/main`, with the same messages as before.
2. Accepted: `main`, `integration/<name>`, `PR/<name>`, resolved as `refs/remotes/origin/<name>` only (never a sha, a
   local branch, HEAD, a tag, or a name with `..`, spaces or `//`). Refused with exit 2 (could not look): any other
   name; a ref that does not resolve; and, when the variable is set, a base ref that already contains HEAD (the old
   comment's safety case: a base that empties the committed scope).
3. Printed, for the receipt and the signer (lane 9): the existing `diff base ...` line, now naming the base ref, and one
   fixed line: `CHECK-TESTS-LANE-BASE branch=<name> ref=origin/<name> ref_sha=<40> merge_base=<40> head=<40> source=<CHECK_TESTS_LANE_BASE|default>`.
4. The script does not fetch; the launcher must have `origin/<name>` on the build host (today remote-run ships main).
   A stale base ref widens the scope, never narrows it.

Not in this draft, by the observer's ruling: the manifest and lock widening (a separate follow-on change), and any
change to what the signer credits (lane 9; no narrowed run is credited before the signer checks the printed base).

Files.

| File | What |
|---|---|
| `check-tests-lane-base.diff` | the change, cut against main's blob `31cf2ace` (55 lines added, 9 removed at first cut; see the diff) |
| `check-tests-lane.sh.new-on-main-31cf2ace` | main's script with the change |
| `check-tests-lane.sh.new-on-integration-41a7788c` | the integration branch's script with the same diff applied (it applies cleanly; the two blobs differ only in the RUST_TEST_THREADS lines) |
| `test-check-tests-lane-base.diff` | new arms for `scripts/test-check-tests-lane.sh`, cut against main's blob `4d873e64` |
| `test-check-tests-lane.sh.new-on-main-4d873e64` | the self-test with the new arms |

How it was checked (build-train session, 6 Dec, in a scratch directory holding the script and the helper files it
copies; nothing in the product repo was touched):

- new test on the new script: 104 arms pass; 1 fails, "G040 census on the real tree", which needs the real repository
  tree and fails the same way for the unmodified test on the unmodified script in that scratch directory. **It must be
  run in the real tree by the owning lane.**
- new test on the OLD script: 79 pass, 26 fail: the 25 new arms that the old script cannot meet, plus the one above.
- the unmodified test on the new script: 73 pass and the same one above: no existing arm changes.

The new arms: a docs-only change on an integration branch is the whole backend from main (the defect, shown) and
nothing to run from its own base; a change to one crate plans exactly that crate; the two printed lines; `PR/<name>`;
a stale base widens; twelve refused names; an unresolvable ref; a local branch of the same name; a base containing HEAD
(both `--plan` and a real run; also with the variable set to `main`); and the unset default with origin/main at HEAD,
unchanged.

Proof still owed before any narrowed run is credited (the observer's point 5): `--plan` under the old and the new base
for the 90 non-main runs of the census day, side by side.

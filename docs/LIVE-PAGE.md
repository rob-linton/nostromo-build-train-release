# The build servers' live page

A page of both build hosts, the queue and the open changes, rewritten every five seconds. It is for a person to
read; nothing on the train reads it and it changes nothing on the train. The page the train's operators act on is
still `~/train-v3/STATUS.md` (the watchdog's).

**Where:** `https://service.invalid/reference` from the office network or the VPN (plain http, no login), or the file
`~/train-v3/live.html` on the fleet box. As text: `python3 train/bin/live.py --once`.

## What runs it

| Unit | Program | What it does |
|---|---|---|
| `train-live-page` | `train/bin/live.py --html ~/train-v3/live.html --every 5 --hours 24` | Rewrites the page every 5 s. Reads the store (`~/train-v3/state.db`, read-only), the picker's files in `rr/` (waiter list, decision log, `class-release.txt`, pacing files) and ONE paginated GitHub listing of the open changes every ten minutes (`gh api`; cached in `~/train-v3/pr-meta.json`). The unit restarts it when its 24 hours end. |
| `train-live-serve` | `train/bin/live_serve.py --bind 192.0.2.169 --port 8480 --file ~/train-v3/live.html` | Serves that ONE file at `/` and `/live.html`, GET and HEAD only. Every other path is 404 and every other method 405: no folder listing, no other file of the state folder. It is bound to the fleet box's office-network address, not to every interface. |

Install and start, one at a time (`train/bin/install-v3.sh`):

```
bash train/bin/install-v3.sh --enable train-live-page
bash train/bin/install-v3.sh --enable train-live-serve
systemctl --user status train-live-page train-live-serve
curl -s -o /dev/null -w '%{http_code}\n' https://service.invalid/reference          # 200
curl -s -o /dev/null -w '%{http_code}\n' https://service.invalid/reference  # 404
```

On another box change the address and port in `train/units/train-live-serve.service` first. The page carries change
titles and descriptions and has no login: bind it only to an address that the people who may read it can reach.

## What is on it

1. **Changes** (top card). Merged and opened in the last hour and the last 24 hours; the average merged an hour over
   12 hours; an hour-by-hour strip of merged against opened for 12 hours (local time); how many changes are open and
   the difference from a day ago; the oldest open change that targets main and is not a draft. Then every open change
   counted ONCE by where it stands, and the same total split by kind and by target branch.
2. **How to read this page.** Folds away (click its title); the choice is kept in the browser.
3. **One card for each build host:** load now and over five minutes, cores in use, slots in use, what is holding the
   next start, and a tile for each slot with the change it is testing.
4. **Waiting for a slot,** by priority and wait. **Last hour.** **Open changes: what each group means.**

Pointing at a slot tile or a waiting change shows a note that stays until the pointer leaves, and the page does not
update underneath it ("updates paused while you read"). The note says: the change in plain words; what it is for
(the "In plain English" paragraph of its description when it has one, otherwise its first sentences); the release it
is aimed at; its kind; and the run on that slot.

## How a change's kind and release are worked out

From the change's TITLE and from the BRANCH ITS STACK ENDS ON (a change stacked on another change's branch is followed
down to the bottom). A wrongly titled change is wrongly coloured; the page's legend says so. The rule is one function,
`kind_of` in `train/bin/live.py`, in this order:

| Chip | Kind | When |
|---|---|---|
| tooling | Build train or test tooling | The title names it: `build-train`, `buildtrain`, `tests-lane`, `check-tests-lane`, `autocover` anywhere; `train`, `ci`, `gate`, `signer` in the prefix or scope; or the prefix is `build`, `ci` or `check` |
| plan | Part of the master plan | The title carries a plan step (`S14.15`, `[A20, B17]`), or the stack ends on `integration/ExampleOrg-agents` |
| fix NN | Bug fix for the next release | The prefix is `fix` and the stack ends on `main` |
| other | Anything else | Documentation, a dependency update, a feature with no plan step, and so on, said in words |

**Release:** a stack that ends on `main` is "the next release, NN"; a change or row named in `rr/class-release.txt`
is "release NN: in the release being cut" and carries the `release NN` tag; a stack that ends on the agents branch
reaches a release when that branch merges to main. A stack that ends on a branch no open change owns is "not known".

**The release number NN** is the first number in `~/train-v3/NEXT-RELEASE` (one line; write the next number there at
each cut). Without that file: the number most often following "rides " in `rr/class-release.txt`; without that, the
label is plain "release".

## Where each open change stands

Each open change is in exactly ONE group, the first that fits, in this order (`GROUPS` and `status_of`):

| Group | Meaning |
|---|---|
| held on purpose | it carries a hold label, or the signer has marked it held |
| signed, waiting to merge | every check passed and it is in a merge queue |
| being tested now | a test run for it is on a build slot |
| waiting for a build slot | a test run for it has been asked for and none is running yet |
| draft | its author has not marked it ready, and nothing is running for it |
| tests failed: waiting for its author | the newest run of at least one check on its current commit ended red (a deliberate "prove it fails" run counts) |
| signed, but it clashes with its target | every check passed, but GitHub says it no longer merges cleanly |
| waiting on another change | stacked on another change's branch, or the merge order names a change that must go first |
| nothing running and nothing asked for | the rest |

## Changing the page

It is display only, so it does not wait for a minute from the observer; tell the observer what changed.

1. Side branch in a worktree; never edit the installed checkout.
2. `python3 train/tests/test_live.py` and `python3 train/tests/test_live_serve.py` (no network, no live store).
3. Build a preview without touching the live page, and LOOK at it in a browser:
   `TRAIN_V3_CACHE=/tmp/<scratch> python3 train/bin/live.py --html /tmp/<scratch>/live.html --rounds 1`
4. Merge to main, `git pull --rebase` in the installed checkout, then `systemctl --user restart train-live-page`
   (and `train-live-serve` only if `live_serve.py` or its unit changed). Read the page back.

Text from GitHub (titles, descriptions, branch names) is other people's: every piece is escaped before it reaches
the page, the page has one script of its own, and the server sends a content policy that lets the browser load
nothing from elsewhere. The tests hold a hostile title and description to prove it.

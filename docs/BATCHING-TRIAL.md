# Batching main's combined check: what the trial found

For the Captain. Sunday 6 December 2026. One page.

## The short answer

**Do not switch batching on for main.** The trial you asked for on 5 December found a fault that would have let changes
merge with less testing than they get today. It was found before main was switched on, so main was never exposed. The
chat branch had batching on and was exposed from 11:33 until merges on that branch were held at 15:47 AEDT, about four
and a quarter hours; it is now back on single checks and the gap is being closed (below).

**Standing condition (XO, 10 Dec 2026, the observer agreeing):** Do not create rr/MAIN-BATCH-ON (union-chain.sh:79-80 turns on main batching) until main's batch path order-checks each later batch member's new migrations against main's tip plus the earlier members (int has batch-migration-check.sh; main's PASS-BATCH path does not yet). XO 10 Dec, after L9 found main had no migration-order check. The single-merge check is in rr/automerge.sh (mainmig, revision-2a4a016e7). A replay found three past main merges (25-27 Nov) that landed out of migration order; sqlx 0.8.6 applies them cleanly on upgrade, so this is a hygiene rule, not an upgrade break.

## What batching is

Before a signed change merges, the train builds the tree the merge would produce and runs a combined check on it. Today
that is one check per change. Batching runs one check for up to four queued changes; if it passes, all four may merge; if
it fails, the batch is split and each change is checked alone. Your terms on 5 December: up to four, a red splits to
singles, no check lighter than today's, and a trial before switch-on.

## What the trial found (eight findings; six from the trial's tests, two from the review of the first fix)

1. **A batch checked only its last change.** The check decides what to compile and test from the files that changed. For a
   batch it was handed the tree just before the *last* member, so it planned for that one change and then credited all
   four. On the chat branch today, the first batch of four ran a single chat test file for 101 seconds and compiled no
   backend code, although one member (change-revision-47ffd0f7f) changes a backend test file; the third batch had the same shape (change-revision-67128fffc, a
   backend test file, no crate compiled). Three changes (change-revision-b9cb7af56, change-revision-76ba45f10, change-revision-d9e255b3d) merged to the chat branch on such
   credits between 15:32 and 15:42 AEDT. Nothing reached main.
2. **If a batch's row dies and cannot be relaunched, a single check of the last change can be credited to the earlier
   ones.** Same harm as 1, by a rarer path. With lane 9's fix for finding 1 this reaches the chat branch as well as main,
   because the record of what a batch covered is kept by tree, not by the row that ran (the observer's read of that
   fix, 17:17 AEDT). It cannot happen while batching is off.
3. **A safeguard that only writes a log line.** When a batch is launched without its members' plans the code says [private quotation omitted], and then credits it.
4. **The stall guard stops main and nothing restarts it.** If a batch check hangs for 45 minutes the train holds every
   merge to main until a person removes a file, and it can do this for a change that was in fact tested.
5. **The fall-back to single checks covers only one kind of launch failure.** A launch that fails any other way is retried
   as a batch for ever, until finding 4 stops main.
6. Minor: one kind of change could be left waiting for ever if it ever held a batch credit. How it would get there is not
   shown.
7. **The same fault as 1 by another route, on the chat branch only.** When a chat-branch batch goes red the train tries the
   front half of the batch first; that half-batch row is again handed the tree before its *last* member, plans only that
   one change, and on a pass credits the members before it. Found by the observer on 6 December while reading lane 9's
   fix for finding 1; ruled major by the XO. Main never takes this route (a red main batch goes straight to single
   checks). Fix ordered: a red chat-branch batch splits to single checks, as on main.

Why earlier testing missed it: every batch in the replay of 69 real rows was green, and the existing tests check that the
right changes are credited, not what the batch row was told to run. The change that narrowed the check's file set was
reviewed by the observer on the morning of 6 December, and that review did not check what a batch hands the check (the
observer's own statement).

8. Low, and only while batching is on: on the chat branch a batch's credits were not tied to a record of which check
   covered them (main has that record), so a change of state between launch and credit could credit a member from a
   check that never planned it. Found by lane 9 while reviewing its own fix, which closes it.

## What has been done

- Batching is off on the chat branch and stays off on main (directed by the observer at 16:34 AEDT; relayed and ruled by
  the XO at 16:37).
- The unused credits are dropped, and one combined check over everything that merged to the chat branch on a batch credit
  was run to restore the bar: **it passed at 17:02 AEDT** (row `l9unionrestore925`, 89 seconds). It covered the whole
  span from the tree before the first such merge to the branch tip: 13 changed files, all in the chat app, and it ran all
  five chat test files in that span (each batch row had run one). The four changes that merged in that span (change-revision-b9cb7af56,
  change-revision-76ba45f10, change-revision-d9e255b3d, change-revision-5f335104e) change only chat files, so no backend code went unchecked. So what merged was sound; the fault
  is that the train did not know that when it merged them.
- Lane 9, which owns the script, has the fix for finding 1 (hand the check the tree before the *first* member) and
  findings 2 to 5.

## Where the fixes stand (20:37 AEDT, after lane 9's first fix went live at 19:16)

Batching is still off on both branches. Lane 9's fix is in the live script, and this session ran the trial's tests against
a copy of it (78 checks now: two were added for findings 2 and 8):

- **Fixed, by these tests: findings 1, 7 and 8.** A batch is now handed the tree before its *first* member; a red batch on
  the chat branch splits to single checks; chat-branch credits need a record of what the batch covered.
- **Still open: findings 2, 3, 4, 5 and 6** (six tests fail, each tied to one of them). Finding 2 now shows on the chat
  branch as well as main, by the route the observer predicted: a red batch is split, the last change is later re-run
  alone on the same tree and passes, and an earlier change whose own check was cleared is credited from that lone run,
  which in the test planned nothing at all.
- None of the open paths can run while batching is off. No real batch has run on the fixed script.

## What must pass before batching is offered to you again

- Findings 1 to 5 and 7 fixed, finding 2 on **both** branches (main and chat), and the trial's tests (78 checks; 6 fail on the live scripts today, each tied to a finding) passing on the live
  scripts: 77 of 78, the one left being tied to the minor finding 6 (ruled minor by the XO), or all 78 if it is fixed
  with the others.
- A real red seeded in a member that is *not* the last one, on the real chain: the batch must go red, split, and refuse
  the right change.
- Real batch rows beside the single checks they replace, every verdict equal.

## What batching is worth, so the wait is in proportion

On the chat branch each combined check runs for about two minutes but waited 18 to 58 minutes for a slot today; a batch
of four saves three of those waits. From tonight combined checks go to the front of the queue (the XO's ruling), which
removes most of that wait without batching. On main a combined check runs about 50 minutes, so a batch of four would
save about two and a half hours of machine time per four changes and shorten the queue behind them: worth having, but
only once the checks above pass.

Who checked what: the fault in finding 1, the three batch rows' launch records, the credits and the three merges were read
by this session, the XO and the observer independently. The 18 to 58 minute waits and the 50 minute main check are this
session's figures from the event store and have not been checked by anyone else.

Sources: `train/patches/main-batch-trial/README.md` (each finding with file and line, and what the tests do and do not
prove), `train/bin/v3ctl.py batches` (the timings), the chain log and the three batch rows' launch records.

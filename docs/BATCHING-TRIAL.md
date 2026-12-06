# Batching main's combined check: what the trial found

For the Captain. Sunday 6 December 2026. One page.

## The short answer

**Do not switch batching on for main.** The trial you asked for on 5 December found a fault that would have let changes
merge with less testing than they get today. It was found before main was switched on, so main was never exposed. The
chat branch had batching on and was exposed for about three hours today; it is now back on single checks and the gap is
being closed (below).

## What batching is

Before a signed change merges, the train builds the tree the merge would produce and runs a combined check on it. Today
that is one check per change. Batching runs one check for up to four queued changes; if it passes, all four may merge; if
it fails, the batch is split and each change is checked alone. Your terms on 5 December: up to four, a red splits to
singles, no check lighter than today's, and a trial before switch-on.

## What the trial found

1. **A batch checked only its last change.** The check decides what to compile and test from the files that changed. For a
   batch it was handed the tree just before the *last* member, so it planned for that one change and then credited all
   four. On the chat branch today, the first batch of four ran a single chat test file for 101 seconds and compiled no
   backend code, although one member changed a backend test. Three changes (change-revision-b9cb7af56, change-revision-76ba45f10, change-revision-d9e255b3d) merged to the chat
   branch on such credits between 15:32 and 15:42 AEDT. Nothing reached main.
2. **If a batch's row dies and cannot be relaunched, a single check of the last change can be credited to the earlier
   ones.** Same harm as 1, by a rarer path.
3. **A safeguard that only writes a log line.** When a batch is launched without its members' plans the code says "this
   batch must not be credited", and then credits it.
4. **The stall guard stops main and nothing restarts it.** If a batch check hangs for 45 minutes the train holds every
   merge to main until a person removes a file, and it can do this for a change that was in fact tested.
5. **The fall-back to single checks covers only one kind of launch failure.** A launch that fails any other way is retried
   as a batch for ever, until finding 4 stops main.
6. Minor: one kind of change could be left waiting for ever if it ever held a batch credit. How it would get there is not
   shown.

Why earlier testing missed it: every batch in the replay of 69 real rows was green, and the existing tests check that the
right changes are credited, not what the batch row was told to run.

## What has been done

- Batching is off on the chat branch and stays off on main (the XO's ruling, 16:34 AEDT; the observer directs the same).
- The unused credits are dropped, and one combined check is being run over everything that merged to the chat branch on a
  batch credit, to restore the bar.
- Lane 9, which owns the script, has the fix for finding 1 (hand the check the tree before the *first* member) and
  findings 2 to 5.

## What must pass before batching is offered to you again

- Findings 1 to 5 fixed, and the trial's tests (64 checks, 8 failing today, each tied to a finding) all passing on the
  live scripts.
- A real red seeded in a member that is *not* the last one, on the real chain: the batch must go red, split, and refuse
  the right change.
- Real batch rows beside the single checks they replace, every verdict equal.

## What batching is worth, so the wait is in proportion

On the chat branch each combined check runs for about two minutes but waited 18 to 58 minutes for a slot today; a batch
of four saves three of those waits. From tonight combined checks go to the front of the queue (the XO's ruling), which
removes most of that wait without batching. On main a combined check runs about 50 minutes, so a batch of four would
save about two and a half hours of machine time per four changes and shorten the queue behind them: worth having, but
only once the checks above pass.

Sources: `train/patches/main-batch-trial/README.md` (each finding with file and line, and what the tests do and do not
prove), `train/bin/v3ctl.py batches` (the timings), the chain log and the three batch rows' launch records.

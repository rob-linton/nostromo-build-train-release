# The asking head: a waiter that cannot start does not stop the waiters behind it

Design for the observer's read, 6 Dec 2026. Nothing is built. It is a rule of the v3 engine behind its own file, like
the load-aware host choice; with the file absent every answer is the bash picker's.

## The measured loss

The ordered picker lets only the HEAD of its waiter list start a row (`rr/slotpick.sh` line 279: every other caller is
answered WAIT). The head is the best-ranked line in the list, whether or not that row can start.

- 6 Dec 11:49:41 to 11:51:40Z (picker's ledger): the head was `l1tl15926 change-revision-45d51a80e`, a full test-suite row, refused at the
  cap on such rows (`rr/TL-CAP` 5, both hosts 5 of 5). Nothing started for those two minutes with about 140 launches
  behind it. Lane 6's own window agrees (178 s, 168 WAIT lines, no ordered start).
- Event store, 12 hours to 11:53Z, 664 one-minute samples (a proxy: the store did not record who the head was): a full
  test-suite row was refused at the cap in 263 minutes; in 126 of them nothing started (47%, against 30% of all minutes).
- The same shape with a sleeping head: a launcher that yields to the cover loop (`lp.sh` pick(), line 9) stays listed for
  up to 120 s without asking, and while it is the head nothing behind it starts; then any caller prunes it and it comes
  back at the end of its class (lane 6's finding; 41 of 130 waiters had lost their place at 11:52Z).

## The rule

File `rr/SCHED-V3-HEAD` (absent = the bash picker's rule exactly). Lines `name value`, `#` comments: `mode observe|on`
(default observe), `asking <seconds>` (default 90).

For the call of waiter B, the engine walks the list in rank order (class, then enqueue time, as today) and passes over a
better-ranked waiter A only when one of these is true:

1. **A is not asking**: the picker last saw A more than `asking` seconds ago. Launchers poll every 30 or 60 seconds and
   a call can take tens of seconds, so 90 is one full slow poll with margin; a waiter that polls on time is never passed
   over for this reason.
2. **A cannot start for a reason of its own**: A is a full test-suite row and every host is at the cap for such rows.
   "A is a full test-suite row" is known from A's own last call (the engine records each caller's kind, with the time,
   in its own side file `~/train-v3/sched-head.tsv`; the waiter file's format is not changed, so the bash picker can take
   over at any call). The cap state is the one B's own call has just read from the hosts.

B may go on to the pacing, hold and slot steps when every better-ranked waiter was passed over. Everything after that
is unchanged: B is still subject to the load hold, the pace, the cap and the slot scoring. A passed-over waiter keeps
its line and its enqueue time, so the moment it asks and can start it is the head again.

Not passed over, ever: a head held by something that applies to everyone (the pace, the load hold, a pause). Then
nobody could start and order must hold, as today.

Could not look: if the side file cannot be read or written, or a waiter's kind is not on record, that waiter is treated
as able to start (not passed over for reason 2). Missing data never lets a caller jump.

`mode observe`: the engine answers as the bash picker does and each log line carries what the rule would have done (the
head, the effective head, who was passed over and why, whether this call would have gone on). That is how the gain is
measured on live calls before it is switched on.

## What it does not do

- It does not keep a pruned waiter's enqueue time (requirement 1, the remembered place: its own rule, after this one).
- It does not change the cap, the pace or the classes.
- It does not let a lower class start ahead of a higher class that is asking and able to start.

## Risks, and how each is tested

| Risk | Test (pure decision tests, then through the real interface, then the differential) |
|---|---|
| A slow but live head is jumped | head seen 60 s ago, `asking 90`: the waiter behind is answered WAIT |
| A capped head blocks | a capped full test-suite head and a class-5 gate row behind it: the gate row starts; when a host drops under the cap the test-suite row is the head and starts next |
| Two capped rows in a row | both are passed over in the same call; the third waiter starts (the observer's case) |
| A yielding head blocks | head last seen 100 s ago, not capped: passed over; when it asks again it is the head (the observer's case) |
| A head held for everyone is jumped | head held by the pace or the load hold: the waiter behind is answered WAIT (the control) |
| The jumper escapes the limits | the waiter that goes on is itself refused at the cap, the pace and the hold as any head is |
| Class order is lost | among asking, startable waiters the order is exactly today's |
| Missing data lets a caller jump | side file unreadable, or no kind on record for the head: WAIT, as today |
| Observe mode changes an answer | the differential with the file in observe mode: equal to the live picker in every scenario |
| The file absent is not parity | the full parity evidence re-run with the file absent |
| The rule's tests cannot fail | planted faults in each clause, each caught |

A seeded live check before switch-on: in observe mode for an hour, the count of calls the rule would have let through,
and for each such minute whether a slot and pacing room existed (so the count is starts gained, not calls).

## Size, as far as it is measured

Upper bound from the proxy: 126 of 664 minutes with a cap refusal and no start. What share of those minutes had pacing
room and a free slot is not known until observe mode records it; the gain is in starts per minute and waiting time, not
in slot-hours.

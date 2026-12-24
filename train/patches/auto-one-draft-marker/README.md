# auto-one.sh: a row refused as a draft is not "placed" (24 Dec 2026)

**State: STAGED** for lane 6 (its own find, 24 Dec). A PR-hour cut: installed first, the observer reviews after.

**Defect.** `one_()` writes the placed marker before the launcher runs. On a draft that already had its one row the launcher answers
`REFUSE-DRAFT` and starts nothing, but the marker stays. When the draft is made ready at the same head, the sweep reads "placed" and
nothing comes until a re-look: #89330 lost 16 minutes, #89356 eight (lane 6). In the 24 h to 05:20Z 24 Dec, 17 heads were refused
as drafts and 8 of them got a row later at the same head.

**Change.** In the sweep, which only looks at PRs that are not drafts, `draft_unmark` drops the marker and the re-look stamp when the
head's launch output ends in a `REFUSE-DRAFT` line with no `DETACHED-LAUNCH` after it and no launcher of that look still waits for a slot.
The head is then placed as a first look; the carry reader skips what already ran. Once per refusal. Off: `AUTOONE_DRAFTMARK=0`.

**Files.** Built on live sha256 e97a28c6072c6e32 (the per-change lock is in it); patched 429a8bf9de2e0ada. `fixture.sh <file>`: the live
file fails 4 of 11, the patched file passes 11; the lock's own fixture still passes 12. The fixture runs the marker test on made-up
folders, not a real sweep.

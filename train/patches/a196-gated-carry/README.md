# A196: auto-one counts a gated-only row already placed at the head (L6's find, 18 Dec 2026)

**Owner:** lane 6 (`rr/auto-one.sh`). Staged by the optimiser; L6 installs (speed rule, observer reads after).

## The fault (measured)
`cv9` (the carry read) took `L6_GATED_ONLY` only when a launch record's `env` was a dict. Every launch record stores
`env` as one shell string (11,170 of 11,170 in the 7 days to 18 Dec 2026), so a gated-only row at the head was never
counted, and `gated()` placed the same gated row again. 24 h to about 22:10Z 17 Dec: 75 gated-only launches, 6 head+label
pairs launched more than once, 7 extra launches, 60 run-minutes. Example: #87461 `gated87461g` (L6 by hand 21:46:40Z) and
`gated87461gd992` (auto-one's A193 placement 21:49:10Z), same label and head, both green.

## The change
Read `L6_GATED_ONLY` from the string form too (shlex), strip a hand row's `^T:\(label\)$` brackets, and print
`LAB <label>` for a queued or running record, or for an ended record where that label ran green (the same rule as a
`T:` step's label). `LAB` feeds `lab`, which `gated()`'s `have_lab` reads, so the row is noted "carried" and not placed.
An alternation regex (`^T:(a|b)$`) prints one unmatched label: no carry, the old behaviour.

## Shas (sha256, first 16)
- live `auto-one.sh` at staging: 1df0a2f653e4c065 (A193's)
- staged `auto-one.sh`: 5f995c8a2480ac52
- `a196.diff`: 94a5ce8a580bfa6e

## Check
`bash fixture.sh <auto-one.sh>`: the real #87461 records. 3 of 4 fail on the live file, 0 fail on the staged one.
A193's fixture (`../a193-fg-first/fixture.sh`) still passes on the staged file.
Undo: the `.bak` L6 takes at install.

# A198: a gated label placed for the signer's live FEATURE-GATE refusal is kept out of the cut strip (18 Dec 2026)

**State 23:2xZ 17 Dec: HELD, not installed.** L9's signer FG-KEEP (autosign-l9.py 0b5221d3ca31b456) answers the same case on the signer side.

**Owner:** lane 6 (`rr/auto-one.sh`). Staged by the optimiser; L6 installs (speed rule). The observer agreed in principle at
11:16 AEDT 18 Dec, narrow: only a label placed for a LIVE FEATURE-GATE reason at that head, said in the log.

## The fault (measured)
#87467 786c9119: the signer refused for FEATURE-GATE, and auto-one's FEATURE-GATE block planned `T:sample_project-api[embedded-frontend]`
as the row's one step. The cut rule `@gated-rows-labels keep-if-gated:@label` (rr/moved-to-cut.txt) then stripped it:
`gates34.py says 17467 786c9119 sample_project-api[embedded-frontend]` = no (the signer's `--gated-decide`: DROP), and the real
strip gave rc 3, which is STRIP-EMPTY-PREDICTED, so nothing was placed for 40 min until L6 placed it by hand. A197 re-places the
label after the strip but strips it again. 48 h: 4 heads AUTOONE-UNPLACEABLE with a FEATURE-GATE reason (#87066, #87094,
#87423, #87467).

## The change
`gated()` records a label placed with the reason exactly `FEATURE-GATE` (the signer's live fgmissing row, not A193's prediction).
The per-head strip list (the existing SAC file, passed as `L6_SAC_LIST` to the prediction and to the row) writes the
`@gated-rows-labels` line as one `^T:<label>$ keep-if-gated:<label>` line per gated-rows.tsv label, those labels left out.
Every other variant keeps the cut rule. auto-one.log gets `NOTE ... FEATURE-GATE-NOSTRIP (A198): T:<label> kept out of the cut
strip at this head`. Off: `AUTOONE_FG_NOSTRIP=0`.

## Shas (sha256, first 16)
- live `auto-one.sh` at staging: 7e2f10f3e841d8c2 (A197's)
- staged `auto-one.sh`: 34a1108f10bdc4a6
- `a198.diff`: 082d85c041d6aa69

## Check
`bash fixture.sh <auto-one.sh>` (on the fleet box; the real strip, log /dev/null, gates34 read-only): 4 of 7 fail on the
live file, 0 fail on the staged one. A193's and A196's fixtures still pass on the staged file.

## Open: which rule is right (to the XO for L9)
#87467 changes no code under `embedded-frontend`. Its new sample_project-api test file has no cfg at all. The refusal cites
unchanged gated files (spa_entry_redirect, pr_1941) that compiled empty in other steps. FGATE-AT-CUT (gates34) follows the
Captain's 12 Dec cut, and its DROP is right for this change. FEATURE-GATE asks for whole-crate feature coverage. When L9
narrows FEATURE-GATE to the features the change's own gated files need, A198 goes inert.

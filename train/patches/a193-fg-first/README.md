# A193: the FEATURE-GATE row at a head's first launch

Optimiser, 18 Dec 2026, asked for by the observer and the XO (07:53 AEDT). For lane 6, which owns both files. The staged
files are in `/var/tmp/bt-narrow-stage/a193-fg-first/`; `SHAS` lists their sha256 and the live files they were built on.

## Why

In the 24 h to 20:52Z 17 Dec, the signer refused 38 ready heads on 31 PRs with `FEATURE-GATE-MISSING`. That is about one
merged head in five. The wait from the first to the last round that cited it had a median of 8.5 min and a total of 406 min.
The launcher already credits the signer's own lookup (`featgate-rows.py --missing`), but only after a refusal, because the
signer writes `feature-gate-missing.json` only once a row has run a test of the crate without the features its gated files
need (its "near" refusal).

## The change

- `featgate-rows.py --from-head BASE --planned FILE`: works from the head alone, before any row runs. It takes the change's
  files (`git diff` from the merge-base with BASE) and calls the signer's own `t_units`, `t_head_inputs`, `fg_crate` and
  `fg_missing`. The crate info is filled the way the signer fills it: fold groups, test paths and item gates.
  - It names a crate only when a planned test step tests its package AND no planned step passes the signer's `fg_why` for it.
  - Otherwise it prints `FG-NONE` and no row is added. Labels come from the same `pick()` as `--missing`.
- `auto-one.sh` (v9_plan, after the existing FEATURE-GATE block): when the signer has no fgmissing row for the head and says
  `T: unit ...: no green step at this head ran a test of it`, it passes the planned test steps to `--from-head origin/<base>`
  and places the label it returns through the existing `gated()`. To switch it off, set `AUTOONE_FG_FIRST=0`.
- Nothing changes in the signer, its rules or the merge bar.

## Evidence

- `fixture.sh <auto-one.sh>` (with `stub-featgate.sh`) runs v9_plan with a stub grade. All 7 checks pass on the staged
  file; 3 fail on the live one. The cases:
  - case 1: the first launch places the gated row;
  - case 2: a change that touches no gated file gets no extra row (the observer's case);
  - case 3: the off switch works;
  - case 4: when the signer already names the head, the existing path runs;
  - case 5: with no untested-unit reason, nothing is called.
- `replay.py` covers every ready head the signer judged in the 24 h to 20:52Z 17 Dec, 258 heads, using the steps of the
  first test row actually launched at each head. Results are in `replay-24h-to-20261217T2052Z.tsv`.
  - On 20 of the 38 refused heads, it names in advance the row the later refusal asked for.
  - On 18 it names nothing. These are mostly sampleci-agent[pg] and sampleci-mcp[mcp-server] heads, where the first row did not
    test that crate at all, so a later row did. Those heads are no worse off than today.
  - On #87330 (two heads) it names sample_project-api[embedded-frontend] where the refusal asked for arrow-flight[engine].
  - On 4 of the 220 heads the signer did not refuse for this reason, it would add one gated row: #87345 78fb68c7, #87410
    75cfacd9, #87446 830315a9, #87447 914c600b.
- `featgate-rows.py --self-test`: 13 of 13 pass, with the staged copy sitting beside the live `gated-rows.py`.

## Install (lane 6)

1. Check the live files still match `SHAS`.
2. Keep `.bak` copies of both files.
3. Copy in both staged files.
4. Run `bash -n auto-one.sh`, `featgate-rows.py --self-test` and `fixture.sh rr/auto-one.sh`.
5. Add an `rr/CHANGES` line.

To undo, put the `.bak` copies back, or set `AUTOONE_FG_FIRST=0` in auto-one's environment.

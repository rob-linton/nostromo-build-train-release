# gates34.py: keep the package-manifest gate for a change that edits the manifest

For lane 6 (`rr/gates34.py`). Built on the live file 78b8180c. Proposed by the optimiser, 25 Dec 2026 00:45 AEDT.

**The fault.** `check-sampleci-package-manifest.sh` moved to the daily run, except for a change that edits the gate's own files. The
signer counts `deploy/sampleci/package-manifest.tsv` as one of them (`PKG_MANIFEST_KEEP` in `autosign-l9.py`). The launcher counts only
the script itself, logs `GATESC-SCHEDULED skip`, and places nothing. The signer then refuses with "A: arm CB ... needs a green gate row".

**Seen 24 Dec 2026** (corrected 25 Dec 00:58 AEDT; the first version said nothing ran until 13:20Z, which was wrong). Lane 6 placed the
gate by hand within minutes, so the gap itself cost little wait. What cost the time: the gate takes 71 to 111 min, and the hand rows
(`l6bq-2e04e504-7`, `l6bn-a33813d0-2x`, green at 13:11Z) went through the plain row launcher, whose log has no `GATEEV` lines, so the
signer could not count them. Both were run again from 13:20Z through `queue-X-gaterow.sh`. With this patch the launcher places the
gate itself, in the form the signer reads.

**The change.** Five lines in `suite_paths()`: the same three patterns the signer uses. The signer does not change.

**Test.** `bash test-gates34-manifest.sh <gates34.py>`, read-only, on the real heads: live file 2 of 4, patched file 4 of 4.

**Undo.** Put `gates34.py.before-78b8180c` back.

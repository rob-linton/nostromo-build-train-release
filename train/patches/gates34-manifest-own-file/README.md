# gates34.py: keep the package-manifest gate for a change that edits the manifest

For lane 6 (`rr/gates34.py`). Built on the live file 78b8180c. Proposed by the optimiser, 25 Dec 2026 00:45 AEDT.

**The fault.** `check-sampleci-package-manifest.sh` moved to the daily run, except for a change that edits the gate's own files. The
signer counts `deploy/sampleci/package-manifest.tsv` as one of them (`PKG_MANIFEST_KEEP` in `autosign-l9.py`). The launcher counts only
the script itself, logs `GATESC-SCHEDULED skip`, and places nothing. The signer then refuses with "A: arm CB ... needs a green gate row".

**Seen 24 Dec 2026.** #89464 refused from 12:03Z and #89157 from 09:12Z (two heads), until lane 6 placed rows by hand at 13:20Z.

**The change.** Five lines in `suite_paths()`: the same three patterns the signer uses. The signer does not change.

**Test.** `bash test-gates34-manifest.sh <gates34.py>`, read-only, on the real heads: live file 2 of 4, patched file 4 of 4.

**Undo.** Put `gates34.py.before-78b8180c` back.

#!/bin/bash
# test-signer-docs.sh: the docs-only signing path in autosign-l9.py (XO 2 Dec ruling (a)): docs_only() + docs_reasons().
# XO's three cases: a docs-only head signs; the same head plus one non-docs file is refused; a docs-only head with a red
# anchors check is refused. Plus: #83784's real file list (deploy/sampleci/debian/control) is not docs-only; red doc-links,
# a not-TREE-EQ head with no union PASS, and a missing regenerate row on a verification .md are refused. Exit 0 = PASS.
# SIGNER=<path> overrides the module under test (mutant runs).
set -u
python3 -I - "${SIGNER:-/var/tmp/lane-nine/autosign-l9.py}" <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location('a', sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
bad = 0
def ok(name, cond):
    global bad; print(('PASS ' if cond else 'FAIL ') + name); bad += not cond
DOCS = ['docs/admin-manual/src/security/inference.md', 'Documentation/NIST-800-53/compliance-matrix.md', '.claude/skills/BuildTrain/LaneGuide.md']
ARM = {m.ANCHORS_KEY: 0}
DL = 'DOCLINKS #1 cc61c6f5 broken=45 (main 45) ok'
T = 'a' * 40
def signs(files, arm=ARM, dl=DL, ht=T, mt=T, us=''):
    return m.docs_only(files) and m.docs_reasons(files, arm, dl, ht, mt, us) == []
ok('XO 1: docs-only head, anchors 0, doc-links ok, TREE-EQ -> signs', signs(DOCS))
ok('XO 2: same head + one non-docs file -> not docs-only (refused on the docs path)', not m.docs_only(DOCS + ['backend/crates/x/src/lib.rs']))
ok('XO 3: docs-only head, check-anchors red -> refused', not signs(DOCS, arm={m.ANCHORS_KEY: 1}))
ok('check-anchors missing from the arm -> refused', not signs(DOCS, arm={}))
r13784 = ['Documentation/NIST-800-53/compliance-matrix.md', 'deploy/sampleci/debian/control', 'docs/admin-manual/src/architecture/cryptography.md']
ok('#83784 shape (deploy/sampleci/debian/control) -> not docs-only', not m.docs_only(r13784))
for f in ['scripts/x.md', 'chat/README.md', 'docs/book.toml', 'docs/theme/x.js', 'Documentation/x.py', 'frontend/assets/i18n/en.json']:
    ok(f'strict allowlist: {f} is not docs', not m.docs_only([f]))
ok('empty change set is not docs-only', not m.docs_only([]))
ok('doc-links RED -> refused', not signs(DOCS, dl='DOCLINKS #1 cc61c6f5 broken=46 (main 45) RED'))
ok('doc-links could not look -> refused', not signs(DOCS, dl='DOCLINKS #1 cc61c6f5 COULD-NOT-LOOK'))
ok('doc-links skip (no docs/ or Documentation/ files) -> ok', signs(['.claude/skills/X/SKILL.md'], dl='DOCLINKS #1 cc61c6f5 skip (no docs)'))
ok('not TREE-EQ, union NONE -> refused', not signs(DOCS, ht='b' * 40, us='NONE'))
ok('not TREE-EQ, union PENDING -> refused', not signs(DOCS, ht='b' * 40, us='PENDING tag'))
ok('not TREE-EQ, union PASS -> signs', signs(DOCS, ht='b' * 40, us='PASS l9union-x'))
ok('merge tree not computable -> refused', not signs(DOCS, mt=''))
V = DOCS + ['Documentation/verification/07-execution-status.md']
ok('verification .md without a regenerate row -> refused', not signs(V))
ok('verification .md with regenerate rc 0 -> signs', signs(V, arm={m.ANCHORS_KEY: 0, m.REGEN_KEY: 0}))
ok('docs_drop: drops no-job-log and zero-tests, keeps arm/CI/docs reasons', m.docs_drop(['R: no job log at this head', 'T: zero tests reported at this head', 'A: arm bad x', 'C: CI RED', 'D: doc-links not ok']) == ['A: arm bad x', 'C: CI RED', 'D: doc-links not ok'])
ok('docs_drop: a red row reason is NOT dropped', m.docs_drop(['R: T:x newest rc=101']) == ['R: T:x newest rc=101'])
sys.exit(1 if bad else 0)
PY
r=$?; [ $r = 0 ] && echo TEST-SIGNER-DOCS PASS || echo TEST-SIGNER-DOCS FAIL; exit $r

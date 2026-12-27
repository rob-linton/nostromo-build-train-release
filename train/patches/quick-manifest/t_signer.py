"""The signer's draft: pkg_quick with cut3_kept and mtc_filter, taken from signer-draft.py by name (the file itself is not run)."""
import ast, os, re, fnmatch
S = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'signer-draft.py')).read(); T = ast.parse(S)
want = {'PKG_LIST','PKG_QUICK','pkg_quick','PKG_MANIFEST','PKG_MANIFEST_KEEP','CUT3_GATES','CUT3_OWN','VEC_SUITE','BIN_TARGET','BIN_TARGET_KEEP','mtc_keep_globs','cut3_kept','mtc_rules','mtc_filter','_MTC_RE','MTC_NOTE'}
ns = {'os': os, 're': re, 'fnmatch': fnmatch, 'RR': '/var/tmp/example-lane/rr'}
for n in T.body:
    names = {n.name} if isinstance(n, ast.FunctionDef) else {t.id for t in getattr(n, 'targets', []) if isinstance(t, ast.Name)}
    if names & want: exec(compile(ast.Module([n], []), 'signer-draft', 'exec'), ns)
G, L = ns['PKG_MANIFEST'], ns['PKG_LIST']; NEED = f'A: arm bad {G} rc=NOT-RUN (x)'
rules = ns['mtc_rules'](open('/var/tmp/example-lane/rr/moved-to-cut.txt').read()); bad = n = 0
def grade(files, rc, txt='', why=None):
    why = [NEED] if why is None else why; asked = []
    f, l, notes = ns['pkg_quick'](why, files, lambda: (asked.append(1), (rc, txt))[1])
    kept = ns['cut3_kept'](1, f, None, '')[G]; w, _ = ns['mtc_filter'](why, rules, f, 1, '', lambda x: False)
    return kept is None and w == [], l, len(asked)
M = 'QUICK-LIST MISSING deploy/sampleci/n.service: the build script copies it; add its row\nQUICK-LIST RED x'
for what, got, exp in (
    ('list edited, quick form clean: the two-hour check leaves', grade([L, 'a'], 0), (True, [], 1)),
    ('list edited, a file missing: stays, and the file is named', grade([L, 'a'], 1, M), (False, ['A: ' + M.split('\n')[0]], 1)),
    ('list edited, no answer: stays', grade([L], 2), (False, [], 1)),
    ('red without a named file: stays', grade([L], 1, ''), (False, [], 1)),
    ("the check's own script edited too: stays, whatever the quick form says", grade([L, G], 0), (False, [], 1)),
    ('list not edited: not asked, as today', grade(['a'], 1, M), (True, [], 0)),
    ('the check is green at this head: not asked', grade([L], 1, M, why=[])[1:], ([], 0)),
    ('files unreadable: stays', grade(None, 0), (False, [], 0))):
    n += 1; bad += got != exp; print('ok  ' if got == exp else f'FAIL {got} {exp}', what)
print(f'SIGNER DRAFT {n} cases, {bad} wrong')

#!/usr/bin/env python3
"""three-checks-need.py <git-dir> <base> <head>  |  --files (newline list on stdin)  |  --self-test

L9 9 Dec (observer ruling P=A, delegated, via XO ~00:26Z): the ONE predicate that decides whether a change needs the three
checks (check-integration-targets-compile, check-consumer-workspaces-compile, check-consumer-workspaces-test) in a union on
its landing tree. The signer (autosign-l9.py: which changes get DEFERRED-TO-UNION receipt lines) and the union planner
(union-check.sh: which unions plan the three) both call this file, so they cannot drift.

Rule (P=A): every change that is not docs-only needs them. Docs-only = at least one changed file and EVERY changed file on
DOCS_RE, the signer's docs-only allowlist (autosign-l9.py DOCS_RE; the self-test asserts the two regexes are identical).
Files come from `git diff --name-only --no-renames <base> <head>` (a rename INTO a docs path lists its old code path too).

Output, one line, exit 0:  THREE-NEED files=<n> first=<path>   |   THREE-NONE docs-only files=<n>   |   THREE-NONE empty
Fail closed: anything unreadable prints THREE-NEED could-not-read (<why>) and exits 0, so the three are planned/required.
Usage error: exit 2.
"""
import re, subprocess, sys

DOCS_RE = re.compile(r'^(?:docs/.+\.(?:md|png|svg|jpg)|Documentation/.+\.(?:md|html|png|svg|jpg|css)|\.claude/(?:skills|rules)/.+\.md|[^/]+\.md)$')
SIGNER = '/var/tmp/lane-nine/autosign-l9.py'


def verdict(files):
    files = [f for f in files if f.strip()]
    if not files:
        return 'THREE-NONE empty'
    code = [f for f in files if not DOCS_RE.match(f)]
    if code:
        return f'THREE-NEED files={len(files)} first={code[0]}'
    return f'THREE-NONE docs-only files={len(files)}'


def from_git(gd, base, head):
    for x in (base, head):
        if not re.fullmatch(r'[0-9a-f]{40}', x):
            return f'THREE-NEED could-not-read (not a 40-hex sha: {x[:50]!r})'
    try:
        r = subprocess.run(['git', '-C', gd, 'diff', '--name-only', '--no-renames', base, head],
                           capture_output=True, text=True, timeout=120)
    except Exception as e:   # noqa: BLE001 (fail closed on anything)
        return f'THREE-NEED could-not-read ({type(e).__name__})'
    if r.returncode != 0:
        return f'THREE-NEED could-not-read (git diff rc={r.returncode}: {r.stderr.strip()[:80]})'
    return verdict(r.stdout.splitlines())


def self_test():
    bad = 0
    def ok(name, cond):
        nonlocal bad
        print(('PASS ' if cond else 'FAIL ') + name); bad |= (not cond)
    cases = [
        ([], 'THREE-NONE empty'),
        (['docs/admin-manual/src/x.md'], 'THREE-NONE docs-only'),
        (['README.md', 'Documentation/verification/site/public/a.html', '.claude/skills/X/SKILL.md'], 'THREE-NONE docs-only'),
        (['backend/crates/sample_project-api/src/lib.rs'], 'THREE-NEED'),
        (['chat/lib/main.dart'], 'THREE-NEED'),                       # Dart-only (c3 class)
        (['frontend/lib/x.dart', 'docs/a.md'], 'THREE-NEED'),
        (['scripts/check-integration-targets-compile.sh'], 'THREE-NEED'),   # the checks' own inputs
        (['.github/workflows/ci.yml'], 'THREE-NEED'),
        (['scripts/frontend-api-route-parity-allowlist.json'], 'THREE-NEED'),
        (['docs/tools/test_customer_scrub.py'], 'THREE-NEED'),       # code under docs/ is not docs-only
        (['.claude/skills/X/helper.sh'], 'THREE-NEED'),
        (['Documentation/x.py'], 'THREE-NEED'),
        (['tools/sampleci-ner-sidecar/src/main.rs'], 'THREE-NEED'),
    ]
    for files, want in cases:
        ok(f'{files[:2]} -> {want}', verdict(files).startswith(want))
    ok('fail closed: short sha -> NEED', from_git('/nonexistent', 'abc', 'def').startswith('THREE-NEED could-not-read'))
    ok('fail closed: unreadable repo -> NEED', from_git('/nonexistent', '0' * 40, '1' * 40).startswith('THREE-NEED could-not-read'))
    try:
        src = open(SIGNER).read()
        m = re.search(r"^DOCS_RE = re\.compile\(r'(.*)'\)$", src, re.M)
        ok('DOCS_RE identical to the signer\'s', bool(m) and m.group(1) == DOCS_RE.pattern)
    except OSError:
        ok('DOCS_RE identical to the signer\'s (signer readable)', False)
    print('SELF-TEST ' + ('FAIL' if bad else 'PASS'))
    return 1 if bad else 0


# L9 9 Dec (the Captain's order via XO: drop the three checks per change): while THREE-OFF exists (union-check.sh passes its
# own $U/THREE-OFF; default the live union folder's), every verdict is THREE-NONE off: the signer defers nothing and no union
# plans the three. rm the file = exactly as before. The self-test is unchanged (it never reads the switch).
OFF = __import__('os').environ.get('THREE_OFF_FILE', '/var/tmp/lane-nine/union/THREE-OFF')


def main(a):
    if a == ['--self-test']:
        return self_test()
    if a == ['--files']:
        files = sys.stdin.read().splitlines()
        print('THREE-NONE off (%s)' % OFF if __import__('os').path.exists(OFF) else verdict(files)); return 0
    if len(a) == 3:
        print('THREE-NONE off (%s)' % OFF if __import__('os').path.exists(OFF) else from_git(*a)); return 0
    print(__doc__.strip().splitlines()[0], file=sys.stderr); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

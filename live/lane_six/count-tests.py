#!/usr/bin/env python3
"""count-tests.py <sha> <path>: count real test attributes (#[test], #[tokio::test(...)], #[sqlx::test]) in a Rust file at
<sha>, skipping // and /* */ comments and string literals (raw strings too). Prints the count and, with -v, each line.
L6 12 Dec: replaces the plain grep that counted a "// SAFETY: ... #[tokio::test] ..." comment (#85228) and fixture
string literals (#86058 bar 18 on a 6-test file, s13_14 bar 11 on 4)."""
import re, subprocess, sys
import os
v = '-v' in sys.argv; a = [x for x in sys.argv[1:] if x != '-v']
# repo: -C <dir> > $COUNT_TESTS_REPO > the git repo of the cwd > sample_project6 (L5 13 Dec: worktree paths)
repo = None
if '-C' in a: k = a.index('-C'); repo = a[k+1]; del a[k:k+2]
repo = repo or os.environ.get('COUNT_TESTS_REPO') or (subprocess.run(['git','rev-parse','--show-toplevel'],capture_output=True,text=True).stdout.strip() or '/home/reviewer/src/sample_project6')
src = subprocess.run(['git', '-C', repo, 'show', (f'{a[0]}:{a[1]}' if len(a) > 1 else a[0])], capture_output=True, text=True, check=True).stdout
out = []; i = 0; n = len(src)
while i < n:  # blank comments and literal contents, keep newlines
    c = src[i]
    if src.startswith('//', i):
        j = src.find('\n', i); j = n if j < 0 else j; out.append(' ' * (j - i)); i = j
    elif src.startswith('/*', i):
        d = 1; j = i + 2
        while j < n and d:
            if src.startswith('/*', j): d += 1; j += 2
            elif src.startswith('*/', j): d -= 1; j += 2
            else: j += 1
        out.append(re.sub(r'[^\n]', ' ', src[i:j])); i = j
    elif re.match(r'b?r#*"', src[i:i+8]):
        m = re.match(r'b?r(#*)"', src[i:]); h = m.group(1); end = src.find('"' + h, i + m.end())
        end = n if end < 0 else end + 1 + len(h); out.append(re.sub(r'[^\n]', ' ', src[i:end])); i = end
    elif c == '"' or (c == 'b' and src.startswith('b"', i)):
        j = i + (2 if c == 'b' else 1)
        while j < n and src[j] != '"': j += 2 if src[j] == '\\' else 1
        out.append(re.sub(r'[^\n]', ' ', src[i:j+1])); i = j + 1
    elif c == "'" and re.match(r"'(\\.|[^\\'])'", src[i:i+4]):
        m = re.match(r"'(\\.|[^\\'])'", src[i:]); out.append(' ' * m.end()); i += m.end()
    else:
        out.append(c); i += 1
clean = ''.join(out).split('\n')
hits = [k + 1 for k, l in enumerate(clean) if re.match(r'^\s*#\[(tokio::|sqlx::|actix_rt::|serial_test::)?test\b', l)]
if v:
    for k in hits: print(k, src.split('\n')[k-1].strip()[:100])
print(len(hits))

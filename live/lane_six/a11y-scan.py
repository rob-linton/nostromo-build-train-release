#!/usr/bin/env python3
"""a11y-scan.py <repo> <rev>: approximate the two #9776 frontend ratchets at <rev> (git archive, read-only).
Prints UNNAMED-AD <file:line> and DOUBLED <file:line> keys, then counts. Strings are blanked before bracket
matching, comments stripped; an approximation of dart_code_only.dart, good enough to diff two revisions."""
import re, subprocess, sys, tarfile, io

repo, rev = sys.argv[1], sys.argv[2]
tb = subprocess.run(['git', '-C', repo, 'archive', rev, 'frontend/lib'], capture_output=True, check=True).stdout


def code_only(s):
    out, i, n = [], 0, len(s)
    while i < n:
        if s.startswith('//', i):
            while i < n and s[i] != '\n':
                out.append(' '); i += 1
            continue
        if s.startswith('/*', i):
            d = 0
            while i < n:
                if s.startswith('/*', i): d += 1; out.append('  '); i += 2; continue
                if s.startswith('*/', i): d -= 1; out.append('  '); i += 2
                if d == 0: break
                if i < n: out.append('\n' if s[i] == '\n' else ' '); i += 1
            continue
        m = re.match(r"r?('''|\"\"\"|'|\")", s[i:])
        if m:
            q = m.group(1); raw = m.group(0).startswith('r'); out.append(m.group(0)); i += len(m.group(0))
            while i < n and not s.startswith(q, i):
                if not raw and s[i] == '\\': out.append('  '); i += 2; continue
                out.append('\n' if s[i] == '\n' else ' '); i += 1
            out.append(q); i += len(q); continue
        out.append(s[i]); i += 1
    return ''.join(out)


def match(code, k):
    lvl = 0
    for j in range(k, len(code)):
        c = code[j]
        if c in '([{': lvl += 1
        elif c in ')]}':
            lvl -= 1
            if lvl == 0: return j
    return -1


def top_args(body):
    args, lvl, cur = [], 0, []
    for c in body:
        if c in '([{': lvl += 1
        elif c in ')]}': lvl -= 1
        if c == ',' and lvl == 0: args.append(''.join(cur)); cur = []; continue
        cur.append(c)
    if ''.join(cur).strip(): args.append(''.join(cur))
    return args


ad = re.compile(r'(?<![\w.])AlertDialog(\.adaptive)?\(')
sem = re.compile(r'(?<![\w.])Semantics(\.fromProperties)?\(')
norm = lambda x: re.sub(r'\s+', '', x)
ua, dd = [], []
with tarfile.open(fileobj=io.BytesIO(tb)) as t:
    for mem in t.getmembers():
        if not mem.name.endswith('.dart'): continue
        raw = t.extractfile(mem).read().decode('utf-8', 'replace')
        code = code_only(raw)
        for m in ad.finditer(code):
            close = match(code, m.end() - 1)
            body = code[m.end():close] if close > 0 else ''
            if not any(re.match(r'semanticLabel\s*:', a.strip()) for a in top_args(body)):
                ua.append(f'{mem.name}:{code[:m.start()].count(chr(10)) + 1}')
        for m in sem.finditer(code):
            close = match(code, m.end() - 1)
            if close < 0: continue
            # use the raw text for label/child values (strings blanked in code), same span
            body = raw[m.end():close]
            label = child = None
            for a in top_args(body):
                s = a.strip()
                if s.startswith('label:'): label = s[6:].strip()
                if s.startswith('child:'): child = s[6:].strip()
            if label is None or child is None: continue
            tm = re.match(r'^Text\((.*)\)$', child, re.S)
            if not tm: continue
            ta = top_args(tm.group(1))
            if ta and norm(label) and norm(label) == norm(ta[0].strip()):
                dd.append(f'{mem.name}:{code[:m.start()].count(chr(10)) + 1}')
for x in ua: print('UNNAMED-AD', x)
for x in dd: print('DOUBLED', x)
print(f'COUNT unnamed={len(ua)} doubled={len(dd)} rev={rev[:8]}')

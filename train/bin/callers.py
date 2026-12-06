#!/usr/bin/env python3
"""callers.py: every line in the live script folders that calls the slot picker (rr/slotpick.sh), grouped by call form:
the environment it sets, how it names the picker, and the arguments it gives. Read-only. Backups, tests, logs and staged
copies are left out. Written 6 Dec 2026 after the hand-over lines were found to accept the engine's slot only from a call's
arguments while nearly every caller gives none: the list is what train/sched/tests/callers-test.sh must cover.
The call inside rr/slotdefault.sh (lines 16 and 26, a path with a command substitution) is not matched as a call line; the
scripts that SOURCE slotdefault.sh are listed instead, with every SLOTPICK_* setting any caller sets (lane 6's check of the
first census, 7 Dec: 13 sourcing scripts outside queue-X-* and the settings that restrict slots were missing)."""
import os, re, sys, collections
ROOTS = ['/var/tmp/example-lane/rr', '/var/tmp/lane_six', '/tmp/lane_six', '/var/tmp/lane-fleet', '/var/tmp/lane-nine', '/var/tmp/example-lane/arm_worker', '/var/tmp/lane-nine/after-cut']
SKIP = re.compile(r'(\.bak|\.orig|\.new$|\.old$|\.log$|\.out$|\.md$|\.txt$|\.diff$|\.json$|\.tsv$|\.jsonl$|/test-|test-slotpick|/tests/|__pycache__|\.pyc$|\.tmp$|\.patch$|/stage-|\.revert|\.prev|\.gz$)')
CALL = re.compile(r'slotpick\.sh')
fam = lambda p: re.sub(r'[0-9a-f]{8,40}', '<sha>', re.sub(r'\d+', 'N', os.path.basename(p)))
forms = collections.defaultdict(list)
nfiles = 0
for root in ROOTS:
    if not os.path.isdir(root): continue
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in ('launch', 'detached', '__pycache__', '.git') and not d.startswith('stage-')]
        if dp.count(os.sep) - root.count(os.sep) > 2: dn[:] = []
        for f in fn:
            p = os.path.join(dp, f)
            if SKIP.search(p) or not (f.endswith('.sh') or f.endswith('.py')): continue
            try:
                if os.path.getsize(p) > 2_000_000: continue
                txt = open(p, errors='replace').read()
            except OSError: continue
            if 'slotpick.sh' not in txt: continue
            nfiles += 1
            for i, line in enumerate(txt.split('\n'), 1):
                if 'slotpick.sh' not in line: continue
                st = line.strip()
                if st.startswith('#'): continue
                code = st.split(' # ')[0]
                # an invocation: bash/sh ... slotpick.sh, or a subprocess list naming it
                for m in re.finditer(r'((?:[A-Z_0-9]+=(?:"[^"]*"|\$\{?[A-Za-z_0-9:\-]*\}?|[^ ]*) +)*)(?:timeout [^ ]+ +)?bash +("?[^ ";|&)]*slotpick\.sh"?)([^;|&)]*)', code):
                    envp, path, rest = m.group(1).strip(), m.group(2), m.group(3).strip()
                    key = ('shell', re.sub(r'\s+', ' ', envp), path, re.sub(r'\s+', ' ', rest))
                    forms[key].append((p, i))
                for m in re.finditer(r'\[\s*"bash",\s*f?"[^"]*slotpick\.sh"[^\]]*\]', code):
                    forms[('python', '', m.group(0), '')].append((p, i))
print('files read that name slotpick.sh (scripts only; backups, tests, logs and staged copies left out): %d' % nfiles)

# ---- what the first census missed (lane 6's check, 7 Dec) -------------------------------------------------------------
# 1. every script that SOURCES rr/slotdefault.sh (the picker is then called from slotdefault.sh lines 16 and 26)
src = collections.defaultdict(list)
env_use = collections.defaultdict(lambda: collections.defaultdict(list))
ENV = re.compile(r'\b(SLOTPICK_[A-Z0-9_]+)=')
for root in ROOTS:
    if not os.path.isdir(root): continue
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in ('launch', 'detached', '__pycache__', '.git') and not d.startswith('stage-')]
        if dp.count(os.sep) - root.count(os.sep) > 2: dn[:] = []
        for f in fn:
            p = os.path.join(dp, f)
            if SKIP.search(p) or not (f.endswith('.sh') or f.endswith('.py')): continue
            try:
                if os.path.getsize(p) > 2_000_000: continue
                txt = open(p, errors='replace').read()
            except OSError: continue
            if 'SLOTPICK_' not in txt and 'slotdefault.sh' not in txt: continue
            for i, line in enumerate(txt.split('\n'), 1):
                st = line.strip()
                if st.startswith('#'): continue
                if re.search(r'(^|[;&|]\s*)(\.|source)\s+\S*slotdefault\.sh', st):
                    src[re.sub(r'[0-9a-f]{7,40}', '<sha>', re.sub(r'\d+', 'N', f)) if f.startswith('queue-X-') else f].append((p, i))
                for name in ENV.findall(st.split(' # ')[0]):
                    env_use[name][p].append(i)
qx = sum(len(v) for k, v in src.items() if k.startswith('queue-X-'))
other = {k: v for k, v in src.items() if not k.startswith('queue-X-')}
print('\n== scripts that source rr/slotdefault.sh (the picker is called from its lines 16 and 26, with no slot letters) ==')
print('   rr/queue-X-*.sh: %d source lines' % qx)
print('   OUTSIDE the queue-X pattern: %d script(s):' % len(other))
for k, v in sorted(other.items()): print('      %s:%d' % v[0])
print('\n== SLOTPICK_* settings that callers set (name=value before a command, or exported), by name ==')
print('   read by the picker itself unless noted; SLOTPICK_HOLD_WAIT_S and SLOTPICK_HOLD_SLEEP_S are read by slotdefault.sh')
for name, files in sorted(env_use.items(), key=lambda x: -len(x[1])):
    ex = sorted(files.items())[0]
    print('   %-28s %4d file(s)   e.g. %s:%d' % (name, len(files), ex[0], ex[1][0]))
for key, where in sorted(forms.items(), key=lambda x: -len(x[1])):
    fams = collections.Counter((os.path.dirname(p), fam(p)) for p, _ in where)
    print('\n%4d call line(s) in %d file(s): ENV [%s] CALL [bash %s %s]' % (len(where), len({p for p, _ in where}), key[1], key[2], key[3]) if key[0] == 'shell' else '\n%4d call line(s): PYTHON %s' % (len(where), key[2]))
    for (d, f), n in fams.most_common(6): print('        %4d x %s/%s' % (n, d, f))
    print('        e.g. %s:%d' % where[0])

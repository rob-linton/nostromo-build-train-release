#!/usr/bin/env python3
"""A273b (the observer's yes 25 Dec 22:07 AEDT): a slot's build folder is emptied at a row's start over 60 GB while under 1,200 GB is free, over 30 GB
under 800; over 1,200 as before (120, or 175 at 50% used and less). L6_CAP still overrides. Usage: apply.py <folder of slot*-q.sh> [--write]
--write keeps a backup beside each file (.bak-l6-A273b) and renames the new file into place."""
import glob, os, shutil, subprocess, sys
OLD = r'''-gt 50 ] && l6c=120; }; echo DISK-AT-START'''
NEW = r'''-gt 50 ] && l6c=120; [ \"\${l6a:-9999}\" -lt 1200 ] && l6c=60; [ \"\${l6a:-9999}\" -lt 800 ] && l6c=30; :; }; echo DISK-AT-START'''
files = sorted(glob.glob(sys.argv[1] + '/slot*-q.sh')); bad = skip = 0; plan = []
for f in files:
    s = open(f).read()
    if 'l6c=${L6_CAP' not in s: skip += 1; continue            # no cap in this file (the slot3* files of the machine deleted on 24 Dec)
    if s.count(OLD) != 1: bad += 1; print('NOT CHANGED, text found', s.count(OLD), 'times:', f); continue
    plan.append((f, s.replace(OLD, NEW)))
print(len(files), 'files,', len(plan), 'to change,', bad, 'not matching,', skip, 'without a cap')
if bad or '--write' not in sys.argv: sys.exit(1 if bad else 0)
for f, s in plan:
    t = f + '.new-A273b'; open(t, 'w').write(s); shutil.copymode(f, t)      # one file is read-only
    if subprocess.run(['bash', '-n', t]).returncode: sys.exit('SYNTAX ' + t)
for f, s in plan: shutil.copy2(f, f + '.bak-l6-A273b'); os.replace(f + '.new-A273b', f)
print('written', len(plan))

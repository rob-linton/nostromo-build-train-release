#!/usr/bin/env python3
"""tlname-mutants.py: plants faults in the named-rows rule of a scratch copy of the engine; test_tlname.py must go red
for each. Exit 0 when every planted fault is caught."""
import os, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); SCHED = os.path.dirname(HERE)
src = open(os.path.join(SCHED, 'pick.py')).read()
NAME = "    TLNAME = (not TLKIND) and (not TSMARK) and bool(re.match(r'^(?:l[0-9][a-z0-9]*tl[a-z]?|l[0-9]tls[0-9]{4,6}[a-z]?)$', (hint.split() or [''])[0]))\n"
M = {
    'a-hinted-row-is-also-named': (NAME, NAME.replace("(not TLKIND) and ", "")),
    'a-marked-row-is-named': (NAME, NAME.replace("(not TSMARK) and ", "")),
    'every-lane-row-is-named': (NAME, NAME.replace("(?:l[0-9][a-z0-9]*tl[a-z]?|", "(?:l[0-9][a-z0-9]*|")),
    'no-lane-prefix-needed': (NAME, NAME.replace("(?:l[0-9][a-z0-9]*tl[a-z]?|", "(?:[a-z0-9]*tl[a-z]?|")),
    'two-letters-after-tl': (NAME, NAME.replace("*tl[a-z]?|", "*tl[a-z]{0,2}|")),
    'a-digit-after-tl': (NAME, NAME.replace("*tl[a-z]?|", "*tl[a-z0-9]?|")),
    'scoped-names-do-not-count': (NAME, NAME.replace("|l[0-9]tls[0-9]{4,6}[a-z]?)", ")")),
    'scoped-names-with-any-digits': (NAME, NAME.replace("tls[0-9]{4,6}[a-z]?)", "tls[0-9]*[a-z]?)")),
    'the-word-anywhere': ("    TSMARK = bool(re.search(r'(^|[ \\t\\n\\r\\f\\v])tlscope=none([ \\t\\n\\r\\f\\v]|$)', hint))\n", "    TSMARK = 'tlscope=none' in hint\n"),
    'asks-in-observe': ("    TNON = TNC is not None and TNC['mode'] == 'on'\n", "    TNON = TNC is not None\n"),
    'never-asks': ("    TNON = TNC is not None and TNC['mode'] == 'on'\n", "    TNON = False\n"),
    'asks-without-the-file': ("    TLASK = TLKIND or (TNON and TLNAME)", "    TLASK = TLKIND or TLNAME"),
    'hinted-rows-no-longer-ask': ("    TLASK = TLKIND or (TNON and TLNAME)", "    TLASK = (TNON and TLNAME)"),
    'records-nothing': ("    if TNC is not None:\n        d.info['tlname']", "    if False:\n        d.info['tlname']"),
    'at-cap-misses-exactly-the-cap': ("(h not in TLC or int(TLC[h]) >= int(TLCAP))) if TLNAME else []}", "(h not in TLC or int(TLC[h]) > int(TLCAP))) if TLNAME else []}"),
    'default-mode-on': ("whether the caller is such a named row and which of its hosts are at the cap).\"\"\"\n    if text is None:\n        return None\n    p = {'mode': 'observe'}\n",
                        "whether the caller is such a named row and which of its hosts are at the cap).\"\"\"\n    if text is None:\n        return None\n    p = {'mode': 'on'}\n"),
    'absent-file-is-observe': ("whether the caller is such a named row and which of its hosts are at the cap).\"\"\"\n    if text is None:\n        return None\n",
                               "whether the caller is such a named row and which of its hosts are at the cap).\"\"\"\n    if text is None:\n        text = ''\n"),
}
T = tempfile.mkdtemp(); shutil.copytree(SCHED, os.path.join(T, 'sched'), ignore=shutil.ignore_patterns('__pycache__')); caught = planted = 0
for name, (a, b) in M.items():
    if src.count(a) != 1:
        print('MUTANT %s: NOT PLANTED (the line occurs %d times)' % (name, src.count(a))); continue
    planted += 1
    open(os.path.join(T, 'sched', 'pick.py'), 'w').write(src.replace(a, b))
    r = subprocess.run([sys.executable, '-B', os.path.join(T, 'sched', 'tests', 'test_tlname.py')], capture_output=True, text=True, timeout=300)
    red = r.returncode != 0
    caught += red
    if not red: print('MUTANT %s: MISSED' % name)
shutil.rmtree(T)
print('tlname mutants: %d of %d planted, %d caught' % (planted, len(M), caught))
sys.exit(0 if planted == len(M) == caught else 1)

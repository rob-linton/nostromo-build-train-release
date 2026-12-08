#!/usr/bin/env python3
"""caphead-mutants.py: can the confined head's tests fail? Each mutant is a copy of pick.py with ONE line of the rule
changed; test_caphead.py must fail on it. Runs in a temp dir; nothing live is touched. Exit 0 = every mutant caught."""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = open(os.path.join(HERE, '..', 'pick.py')).read()
CHC = "    CHC = caphead_params(lk.caphead) if (ORD and HDC is not None) else None\n"
CAPPED = "        ch_capped = [h for h in ch_open if int(TLCAP) > 0 and h in TLC and is_digits(str(TLC[h])) and int(TLC[h]) >= int(TLCAP)]\n"
CONF = "        ch_conf = bool(ch_open) and len(ch_capped) == len(ch_open) and not TLKIND and not cap_full\n"
EFF = "        ch_eff, ch_passed = (head_effective(O['ranked'], O['byid'], OID, now, HDC['asking'], True) if ch_conf else (None, []))\n"
GO = "        cap_go = ch_conf and ch_eff == OID and not ord_is_head() and not head_go\n"
ON = "    cap_on = cap_go and CHC['mode'] == 'on' and HDC['mode'] == 'on'\n"
TEST = "    if ORD and not ord_is_head() and not (head_go and HDC['mode'] == 'on') and not floor_on and not cap_on:   # bash:279\n"
SAY = "    if cap_on and not floor_on:\n"
DEF = "    p = {'mode': 'observe'}\n    for line in text.split('\\n'):\n        f = line.split('#', 1)[0].split()\n        if len(f) >= 2 and f[0] == 'mode' and f[1] in ('observe', 'on'):\n"
MUTANTS = {
    'observe-decides': (ON, "    cap_on = cap_go and HDC['mode'] == 'on'\n"),
    'on-does-nothing': (ON, "    cap_on = False\n"),
    'acts-while-the-head-rule-only-observes': (ON, "    cap_on = cap_go and CHC['mode'] == 'on'\n"),
    'the-caller-still-waits': (TEST, TEST.replace(' and not cap_on', '')),
    'read-without-the-head-file': (CHC, "    CHC = caphead_params(lk.caphead) if ORD else None\n"),
    'one-capped-host-is-enough': (CONF, CONF.replace('len(ch_capped) == len(ch_open)', 'len(ch_capped) >= 1')),
    'no-capped-host-needed': (CONF, CONF.replace(' and len(ch_capped) == len(ch_open)', '')),
    'cap-boundary-over-not-at': (CAPPED, CAPPED.replace('>= int(TLCAP)]', '> int(TLCAP)]')),
    'cap-one-lower': (CAPPED, CAPPED.replace('>= int(TLCAP)]', '>= int(TLCAP) - 1]')),
    'an-unread-count-is-at-the-cap': (CAPPED, CAPPED.replace("h in TLC and is_digits(str(TLC[h])) and int(TLC[h]) >= int(TLCAP)", "(h not in TLC or int(TLC[h]) >= int(TLCAP))")),
    'no-cap-file-still-caps': (CAPPED, CAPPED.replace('int(TLCAP) > 0 and ', '')),
    'any-row-goes-not-the-best-ordinary-one': (GO, GO.replace(' and ch_eff == OID', '')),
    'the-head-itself-counted': (GO, GO.replace(' and not ord_is_head()', '')),
    'a-head-rule-start-counted': (GO, GO.replace(' and not head_go', '')),
    'full-test-suite-rows-not-passed': (EFF, EFF.replace("HDC['asking'], True)", "HDC['asking'], False)")),
    'asking-ignored': (EFF, EFF.replace("HDC['asking'], True)", "0, True)")),
    'asking-never-expires': (EFF, EFF.replace("HDC['asking'], True)", "10 ** 9, True)")),
    'line-said-on-a-floor-start': (SAY, "    if cap_on:\n"),
    'line-never-said': (SAY, "    if False:\n"),
    'default-mode-on': (DEF, DEF.replace("{'mode': 'observe'}", "{'mode': 'on'}")),
    'mode-word-not-checked': (DEF, DEF.replace("f[1] in ('observe', 'on')", "True")),
    'comment-read-as-setting': (DEF, DEF.replace("line.split('#', 1)[0].split()", "line.replace('#', ' ').split()")),
}


def main():
    bad = 0
    for name, (old, new) in MUTANTS.items():
        if SRC.count(old) != 1:
            print('MUTANT %s: NOT PLANTED (the line occurs %d times)' % (name, SRC.count(old)))
            bad += 1
            continue
        d = tempfile.mkdtemp(prefix='caphead-mut-')
        try:
            os.makedirs(os.path.join(d, 'tests'))
            open(os.path.join(d, 'pick.py'), 'w').write(SRC.replace(old, new))
            for f in ('test_caphead.py', 'test_decide.py'):
                shutil.copy(os.path.join(HERE, f), os.path.join(d, 'tests', f))
            r = subprocess.run([sys.executable, '-B', os.path.join(d, 'tests', 'test_caphead.py')], capture_output=True, text=True, timeout=120)
            if r.returncode == 0:
                print('MUTANT %s: MISSED' % name)
                bad += 1
        finally:
            shutil.rmtree(d, ignore_errors=True)
    print('caphead mutants: %d planted, %d caught' % (len(MUTANTS), len(MUTANTS) - bad))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())

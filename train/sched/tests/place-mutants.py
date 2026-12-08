#!/usr/bin/env python3
"""place-mutants.py: can the placement rule's tests fail? Each mutant is a copy of pick.py with ONE line of the rule
changed; test_place.py must fail on it. Runs in a temp dir; nothing live is touched. Exit 0 = every mutant caught."""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = open(os.path.join(HERE, '..', 'pick.py')).read()
MUTANTS = {
    'load1-ignored': ("    pl = max(load5 if load1 is None else load1, load5) + charged\n", "    pl = load5 + charged\n"),
    'this-pick-not-counted': ("    if pl + my_charge > plc['target']:\n", "    if pl > plc['target']:\n"),
    'target-boundary': ("    if pl + my_charge > plc['target']:\n", "    if pl + my_charge >= plc['target']:\n"),
    'spacing-boundary': ("    recent = len([a for a in start_ages if a < plc['mingap']])\n", "    recent = len([a for a in start_ages if a <= plc['mingap']])\n"),
    'no-wait-for-lighter': ("                    if o != g and not WHY[o] and o in PLH and PLH[o]['pl'] - PLH[g]['pl'] > PLC['margin']:\n", "                    if False:\n"),
    'gap-still-asked': ("                    why = pwhy\n", "                    why = (why + '; ' if why and pwhy else why) + pwhy\n"),
    'no-prefer-lighter': ("            busier = live[0] if a - b > PLC['margin'] else (live[1] if b - a > PLC['margin'] else None)\n", "            busier = None\n"),
    'prefer-busier': ("                other = live[1] if busier == live[0] else live[0]\n", "                other = busier; busier = live[1] if other == live[0] else live[0]\n"),
    'revert-boundary': ("            if h in L5 and float(L5[h]) > PLC['revert']:\n", "            if h in L5 and float(L5[h]) >= PLC['revert']:\n"),
    'no-revert': ("            if h in L5 and float(L5[h]) > PLC['revert']:\n", "            if False:\n"),
    # mode redirect (8 Dec): the picker's own choice, moved only to a host the picker had open, into a slot no worse
    'redirect-observe-acts': ("                if PLC['mode'] == 'redirect':\n                    d.say('PLACE-REDIRECT", "                if True:\n                    d.say('PLACE-REDIRECT"),
    'redirect-never-acts': ("                if PLC['mode'] == 'redirect':\n                    d.say('PLACE-REDIRECT", "                if False:\n                    d.say('PLACE-REDIRECT"),
    'redirect-ignores-the-margin': ("            if oth == frm or frm not in PLH or oth not in PLH or not PLH[frm]['pl'] - PLH[oth]['pl'] > PLC['margin']:\n", "            if oth == frm or frm not in PLH or oth not in PLH or not PLH[frm]['pl'] - PLH[oth]['pl'] > 0:\n"),
    'redirect-margin-boundary': ("            if oth == frm or frm not in PLH or oth not in PLH or not PLH[frm]['pl'] - PLH[oth]['pl'] > PLC['margin']:\n", "            if oth == frm or frm not in PLH or oth not in PLH or not PLH[frm]['pl'] - PLH[oth]['pl'] >= PLC['margin']:\n"),
    'redirect-to-the-busier': ("            if oth == frm or frm not in PLH or oth not in PLH or not PLH[frm]['pl'] - PLH[oth]['pl'] > PLC['margin']:\n", "            if oth == frm or frm not in PLH or oth not in PLH or not PLH[oth]['pl'] - PLH[frm]['pl'] > PLC['margin']:\n"),
    'redirect-takes-a-worse-slot': ("            if alt and altn - lt(alt) <= bestn - lt(best):\n", "            if alt:\n"),
    'redirect-needs-a-strictly-better-slot': ("            if alt and altn - lt(alt) <= bestn - lt(best):\n", "            if alt and altn - lt(alt) < bestn - lt(best):\n"),
    'redirect-keeps-the-pickers-load-term': ("            if alt and altn - lt(alt) <= bestn - lt(best):\n", "            if alt and altn <= bestn:\n"),
    'redirect-crosses-the-start-gap': ("            if only is not None and place_slot_host(x) != only:\n                continue\n", "            if only is not None and place_slot_host(x) != only:\n                continue\n            if only is not None:\n                return x, 0\n"),
    'redirect-uses-any-slot-of-the-host': ("            if x not in N:\n                continue\n            if only is not None and place_slot_host(x) != only:\n", "            if x not in N and only is None:\n                continue\n            if only is not None and place_slot_host(x) != only:\n"),
    'redirect-charges-the-pickers-slot': ("                    best, bestn = alt, altn\n", "                    bestn = altn\n"),
    'redirect-mode-not-read': ("        if k == 'mode' and f[1] in ('observe', 'on', 'redirect'):\n", "        if k == 'mode' and f[1] in ('observe', 'on'):\n"),
    'redirect-runs-the-rule-as-built': ("    PLON = PLC is not None and PLC['mode'] == 'on'\n", "    PLON = PLC is not None and PLC['mode'] in ('on', 'redirect')\n"),
    'redirect-not-recorded-in-observe': ("    if PLC is not None and PLC['mode'] in ('observe', 'redirect'):\n", "    if PLC is not None and PLC['mode'] in ('redirect',):\n"),
    'open-hosts-not-recorded': ("        d.info['place']['open'] = live       #", "        pass       #"),
    'observe-decides': ("    PLON = PLC is not None and PLC['mode'] == 'on'\n", "    PLON = PLC is not None\n"),
    'hold-dropped': ("                ov = float(L5[h]) + act > float(LH)\n", "                ov = False\n"),
    'default-mode-on': ("    p = {'mode': 'observe', 'target': 80.0,", "    p = {'mode': 'on', 'target': 80.0,"),
    'ended-rows-charged': ("                        if held is None or k < held or now - ti < PLACE_GRACE:\n", "                        if True:\n"),
    'running-rows-not-charged': ("                        if held is None or k < held or now - ti < PLACE_GRACE:\n", "                        if held is None or now - ti < PLACE_GRACE:\n"),
    'no-grace': ("                        if held is None or k < held or now - ti < PLACE_GRACE:\n", "                        if held is None or k < held:\n"),
    'grace-boundary': ("                        if held is None or k < held or now - ti < PLACE_GRACE:\n", "                        if held is None or k < held or now - ti <= PLACE_GRACE:\n"),
    'unread-slot-free': ("                        if held is None or k < held or now - ti < PLACE_GRACE:\n", "                        if (held is not None and k < held) or now - ti < PLACE_GRACE:\n"),
    'oldest-pick-charged-first': ("                    for k, (ti, cv) in enumerate(sorted(per_slot[x], reverse=True)):\n", "                    for k, (ti, cv) in enumerate(sorted(per_slot[x])):\n"),
    'flat-charge-for-all': ("per_slot.setdefault(x, []).append((ti, awk_num(awk_v(c)) if CBKON else float(PCHG)))", "per_slot.setdefault(x, []).append((ti, float(PCHG)))"),
    'would-ignores-the-wait': ("                if o != g and ph[o].get('cand') and ph[o]['pl'] - ph[g]['pl'] > plc['margin']:\n", "                if False:\n"),
    'would-prefers-busier': ("    return live[1] if a - b > plc['margin'] else (live[0] if b - a > plc['margin'] else 'either')\n", "    return live[0] if a - b > plc['margin'] else (live[1] if b - a > plc['margin'] else 'either')\n"),
    'would-never-either': ("    return live[1] if a - b > plc['margin'] else (live[0] if b - a > plc['margin'] else 'either')\n", "    return live[1] if a - b > 0 else live[0]\n"),
    'rule-asks-host_of': ("                    if place_slot_host(x) != h or ti is None:\n", "                    if host_of(x) != h or ti is None:\n"),
    'target-above-hold-allowed': ("    lim = {'target': (40.0, 90.0),", "    lim = {'target': (40.0, 200.0),"),
}


def main():
    d = tempfile.mkdtemp(prefix='place-mut.')
    os.makedirs(os.path.join(d, 'tests'))
    for f in ('test_place.py', 'test_decide.py'):
        shutil.copy(os.path.join(HERE, f), os.path.join(d, 'tests', f))
    missed = 0
    for name, (a, b) in MUTANTS.items():
        if SRC.count(a) != 1:
            print('MUTANT %s: the text to change was not found once (update this check)' % name)
            missed += 1
            continue
        open(os.path.join(d, 'pick.py'), 'w').write(SRC.replace(a, b))
        r = subprocess.run([sys.executable, '-B', os.path.join(d, 'tests', 'test_place.py')], capture_output=True, text=True)
        ok = r.returncode != 0 and 'FAILED' in r.stderr
        missed += not ok
        print('MUTANT %s: %s' % (name, 'caught (%s)' % r.stderr.strip().splitlines()[-1] if ok else 'NOT CAUGHT'))
    shutil.rmtree(d, ignore_errors=True)
    print('PLACE-MUTANTS %s (%d of %d caught)' % ('PASS' if not missed else 'FAIL', len(MUTANTS) - missed, len(MUTANTS)))
    return 1 if missed else 0


if __name__ == '__main__':
    sys.exit(main())

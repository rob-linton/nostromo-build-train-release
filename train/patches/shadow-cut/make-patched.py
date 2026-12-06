#!/usr/bin/env python3
"""make-patched.py <picker file> <out file>: the bash picker with the two-line hand-off of the ledger lines it cuts.
For lane 6 (its file), proposed for after the release 37 cut. Refuses unless each anchor is found exactly once.

What it adds, and only on a call the shadow sampled (_v3sh set): before the picker cuts its ledger to 600 lines it
writes the lines it is about to cut to <ledger>.v3cut.<pid>; the shadow function passes that path as
SCHED_V3_BASH_CUT. The engine reads the file once and removes it. Nothing else changes: with no shadow flag file, or on
a call that was not sampled, not one byte of behaviour differs."""
import sys

CUT = 'tail -n 600 "$LED" > "$LED.tmp" 2>/dev/null && mv "$LED.tmp" "$LED"\n'
CUT_NEW = ('[ -n "${_v3sh:-}" ] && { head -n -600 "$LED" > "$LED.v3cut.$$" 2>/dev/null; [ -s "$LED.v3cut.$$" ] || rm -f "$LED.v3cut.$$"; }   '
           '# v3: the lines about to be cut, for the shadow (it runs after this cut)\n' + CUT)
EXP = 'SCHED_V3_BASH_HEADW="${OHEADW:-}"\n'
EXP_NEW = 'SCHED_V3_BASH_HEADW="${OHEADW:-}" SCHED_V3_BASH_CUT="$([ -e "${LED:-/nonexistent}.v3cut.$$" ] && echo "$LED.v3cut.$$")"\n'


def main(src, out):
    s = open(src).read()
    for a in (CUT, EXP):
        if s.count(a) != 1:
            print('REFUSE: anchor found %d times, wanted once: %r' % (s.count(a), a[:60]))
            return 1
    open(out, 'w').write(s.replace(CUT, CUT_NEW).replace(EXP, EXP_NEW))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1], sys.argv[2]))

#!/usr/bin/env python3
"""wc_fallbacks.py [hours]: fallback starts of the whole-crate run under rr/WHOLECRATE-WHEN-READY = on, by KIND (XO, 7 Dec
2026): "three failed looks in a row" apart from "24 hours after the first not-yet answer". Read-only.
Sources: the cover loop's log rr/autocover.log (lines WC-FALLBACK ... n=<k> failed looks / WC-FALLBACK ... held <s>s /
WC-EXPIRED-FALLBACK) and the placer's journal, unit l6-tlplace (WC-FALLBACK ... <k> failed looks / ... held <s>s).
A gate-row guard, once installed, logs the same words into the row's own log and is not read here yet.
Also counted: SKIP-NOTDUE, SKIP-NOTDUE-AFTER-PICK and SKIP-LOOKFAIL lines of the placer, and TL-NOTDUE lines."""
import collections
import os
import re
import subprocess
import sys
import time

RR = os.environ.get('TRAIN_RR', '/var/tmp/example-lane/rr')


def kind(line):
    if 'WC-EXPIRED-FALLBACK' in line or re.search(r'WC-FALLBACK.*held [0-9]+s', line):
        return 'fallback: 24 h after the first not-yet'
    if re.search(r'WC-FALLBACK.*failed looks', line):
        return 'fallback: three failed looks in a row'
    if 'WC-FALLBACK' in line:
        return 'fallback: kind not readable from the line'
    for w in ('SKIP-NOTDUE-AFTER-PICK', 'SKIP-NOTDUE', 'SKIP-LOOKFAIL', 'TL-NOTDUE', 'WC-LAUNCHED'):
        if w in line:
            return w
    return None


def read(cover_text, placer_text):
    """Pure. -> {source: Counter of kinds}, [the fallback lines]."""
    out, lines = {}, []
    for src, text in (('cover loop', cover_text), ('placer', placer_text)):
        c = collections.Counter()
        for ln in text.split('\n'):
            k = kind(ln)
            if k:
                c[k] += 1
                if k.startswith('fallback'):
                    lines.append('%s: %s' % (src, ln.strip()[:200]))
        out[src] = c
    return out, lines


def main():
    hours = float(sys.argv[1]) if len(sys.argv) > 1 else 24.0
    try:
        cover = open(os.path.join(RR, 'autocover.log'), errors='replace').read()[-4_000_000:]
    except OSError:
        cover = ''
    p = subprocess.run(['journalctl', '--user', '-u', 'l6-tlplace', '--since', '-%d min' % int(hours * 60), '--no-pager', '-o', 'cat'],
                       capture_output=True, text=True)
    out, lines = read(cover, p.stdout)
    print('fallback starts and holds, read %s (placer: last %g h of its journal; cover loop: the tail of its log, undated lines included)' % (time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), hours))
    for src, c in out.items():
        print('  %-10s %s' % (src, dict(c) or 'none'))
    for ln in lines[-12:]:
        print('   ', ln)
    return 0


if __name__ == '__main__':
    sys.exit(main())

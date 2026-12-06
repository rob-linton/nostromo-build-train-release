#!/usr/bin/env python3
"""missing-covers.py <plan.tsv>: plan lines "PR<TAB>head40<TAB>gate gate ...". Prints the same format with only the gates that
have no launch record rr/launch/cover<PR>g<md5(gate)[:4]>-<h8>-*.json (queue-X-coversplit.sh's tag)."""
import sys, hashlib, glob, os
L = '/var/tmp/example-lane/rr/launch'
for line in open(sys.argv[1]):
    if not line.strip(): continue
    p, h, gs = line.rstrip('\n').split('\t')
    miss = [g for g in gs.split() if not glob.glob(f'{L}/cover{p}g{hashlib.md5(g.encode()).hexdigest()[:4]}-{h[:8]}-*.json')]
    if miss: print(f'{p}\t{h}\t{" ".join(miss)}')

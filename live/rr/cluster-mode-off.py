#!/usr/bin/env python3
"""cluster-mode-off.py [gated-rows.py]: exit 0 and print CLUSTER-MODE-OFF when the Captain's single-server ruling is in
force, read from ONE source: rr/gated-rows.py's PER_PR_EXCLUDE holds 'sample_project-api[cluster-mode]' (the feature the
node-fingerprint test is built with). Parsed exactly as the signer's per_pr_exclude() does (ast.literal_eval of the
PER_PR_EXCLUDE line). Exit 1 (cluster-mode treated as ON, the step stays) on anything else: the label absent, the file
missing or unreadable, the line missing or malformed. Observer 08:39 / XO 5 Dec, after-cut item 2.
"""
import ast, os, sys

LABEL = 'sample_project-api[cluster-mode]'

def cluster_mode_off(path):
    try:
        with open(path) as fh:
            for line in fh:
                if line.startswith('PER_PR_EXCLUDE ='):
                    v = ast.literal_eval(line.split('=', 1)[1].strip())
                    return isinstance(v, (set, frozenset, list, tuple)) and LABEL in v
    except Exception:
        return False
    return False

if __name__ == '__main__':
    p = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gated-rows.py')
    if cluster_mode_off(p):
        print('CLUSTER-MODE-OFF (%s holds %s in PER_PR_EXCLUDE)' % (p, LABEL)); sys.exit(0)
    print('CLUSTER-MODE-ON-OR-UNKNOWN (%s)' % p); sys.exit(1)

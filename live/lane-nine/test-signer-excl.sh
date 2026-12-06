#!/bin/bash
# test-signer-excl.sh: XO 2 Dec ruling (1a). A step whose label is in gated-rows.py PER_PR_EXCLUDE (cluster-mode, single-server
# ruling) never refuses and is reported R-IGNORED; any other label still refuses on red; an unreadable list ignores nothing.
set -u; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; mkdir -p $T/rr
printf "x = 1\nPER_PR_EXCLUDE = {'cluster-crates[cluster-mode]', 'sample_project-api[cluster-mode]'}\n" > $T/rr/gated-rows.py
python3 -I - /var/tmp/lane-nine/autosign-l9.py "$T" <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location('a', sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
T = sys.argv[2]; m.RR = T + '/rr'; bad = 0
def ok(n, c):
    global bad; print(('PASS ' if c else 'FAIL ') + n); bad += not c
def L(**logs):
    d = {f: dict(host='worker_a', mtime=i + 1, start=1, end=e, steps=list(st), passed=5, notrun=[]) for i, (f, (e, st)) in enumerate(logs.items())}
    d['ok-aaaaaaaa-z.log'] = dict(host='worker_a', mtime=0, start=1, end='DETACHED-END rc=0', steps=[('T:lib', 0)], passed=10, notrun=[]); return d
why, _ = m.rows_verdict(L(**{'g-aaaaaaaa-j.log': ('DETACHED-END rc=101', [('T:sample_project-api[cluster-mode]', 101), ('T:sampleci-agent[runner]', 0)])}))
ok('a cluster-mode red alone does not refuse', why == [])
ok('...and it is reported R-IGNORED with its rc and log', any('R-IGNORED' in x and 'sample_project-api[cluster-mode] rc=101' in x and 'g-aaaaaaaa-j.log' in x for x in m.LAST_IGN))
why, _ = m.rows_verdict(L(**{'c-aaaaaaaa-k.log': ('DETACHED-END rc=100', [('T:cluster-crates[cluster-mode]', 100)])}))
ok('a job with ONLY an ignored red step (ended rc 100) does not refuse', why == [])
why, _ = m.rows_verdict(L(**{'g-aaaaaaaa-j.log': ('DETACHED-END rc=101', [('T:sample_project-api[cluster-mode]', 101), ('T:sample_project-storage[fault-injection]', 101)])}))
ok('a non-excluded red next to it still refuses', any('sample_project-storage[fault-injection] newest rc=101' in x for x in why))
why, _ = m.rows_verdict(L(**{'r-aaaaaaaa-8.log': ('DETACHED-END rc=101', [('T:api[cluster-mode]', 101)])}))
ok('a label NOT on the list (T:api[cluster-mode]) still refuses (narrow)', any('T:api[cluster-mode] newest rc=101' in x for x in why))
open(T + '/rr/gated-rows.py', 'w').write('PER_PR_EXCLUDE = garbage(\n')
why, _ = m.rows_verdict(L(**{'g-aaaaaaaa-j.log': ('DETACHED-END rc=101', [('T:sample_project-api[cluster-mode]', 101)])}))
ok('an unreadable exclude list ignores nothing (fail closed)', any('sample_project-api[cluster-mode] newest rc=101' in x for x in why))
why, _ = m.rows_verdict(L(**{'g-aaaaaaaa-j.log': ('DETACHED-END rc=101', [('T:sample_project-api[cluster-mode]', 101), ('T:sampleci-agent[runner]', 1)])}))
ok('an ignored red does not excuse a red non-excluded step in the same job', any('sampleci-agent[runner] newest rc=1' in x for x in why))
open(T + '/rr/gated-rows.py', 'w').write("PER_PR_EXCLUDE = {'cluster-crates[cluster-mode]', 'sample_project-api[cluster-mode]'}\n")
why, _ = m.rows_verdict(L(**{'d-aaaaaaaa-j.log': ('DETACHED-END rc=101', [('T:cluster-crates[cluster-mode-doc]', 101)])}))
ok('XO: the derived doctest half of an excluded label (cluster-crates[cluster-mode-doc]) is ignored', why == [] and any('cluster-crates[cluster-mode-doc] rc=101' in x for x in m.LAST_IGN))
why, _ = m.rows_verdict(L(**{'d-aaaaaaaa-j.log': ('DETACHED-END rc=101', [('T:sampleci-nas[test-fakes-doc]', 101)])}))
ok('XO: a non-excluded crate -doc red (sampleci-nas[test-fakes-doc]) still refuses', any('sampleci-nas[test-fakes-doc] newest rc=101' in x for x in why))
why, _ = m.rows_verdict(L(**{'d-aaaaaaaa-j.log': ('DETACHED-END rc=101', [('T:cluster-crates[cluster-mode]-doc', 101)])}))
ok('XO: no pattern: a differently-formed -doc name still refuses', any('newest rc=101' in x for x in why))
sys.exit(1 if bad else 0)
PY
rc=$?; [ $rc = 0 ] && echo TEST-SIGNER-EXCL PASS || echo TEST-SIGNER-EXCL FAIL; exit $rc

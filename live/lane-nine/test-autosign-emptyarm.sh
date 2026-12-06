#!/bin/bash
# test-autosign-emptyarm.sh: autosign-l9.py must REFUSE cleanly ("arm NOT-RUN (empty result)") on an empty, missing,
# empty-list or garbled arm result file, never crash; and must still read a well-formed one. Exit 0 = PASS.
set -u; D=$(mktemp -d); trap 'rm -rf "$D"' EXIT; S=/var/tmp/lane-nine/autosign-l9.py
: > "$D/empty.json"; echo '[]' > "$D/list.json"; echo '{}' > "$D/obj.json"; echo '[{"key":' > "$D/trunc.json"
echo '[{"key":"scripts/x.sh","rc":0,"tail":"ok"}]' > "$D/good.json"
python3 -I - "$S" "$D" <<'PY'
import importlib.util, sys, os
spec = importlib.util.spec_from_file_location('autosign', sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
D = sys.argv[2]; bad = 0
for f in ('empty.json', 'list.json', 'obj.json', 'trunc.json', 'missing.json'):
    r = m.load_arm(os.path.join(D, f)); ok = r is None; bad += not ok; print(('PASS' if ok else 'FAIL'), f, '-> NOT-RUN' if ok else r)
r = m.load_arm(os.path.join(D, 'good.json')); ok = r == [{'key': 'scripts/x.sh', 'rc': 0, 'tail': 'ok'}]; bad += not ok
print(('PASS' if ok else 'FAIL'), 'good.json -> rows read')
sys.exit(1 if bad else 0)
PY
rc=$?; grep -q "A: arm NOT-RUN (empty result)" "$S" || { echo "FAIL refuse reason text missing"; rc=1; }
[ $rc = 0 ] && echo "TEST-AUTOSIGN-EMPTYARM PASS" || echo "TEST-AUTOSIGN-EMPTYARM FAIL"; exit $rc

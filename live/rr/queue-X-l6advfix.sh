#!/bin/bash
. /var/tmp/example-lane/rr/slotdefault.sh  # unset L6_SLOT -> slotpick.sh
# L6 4 Dec (XO 21:51, observer OK 21:49 with conditions): BEFORE/AFTER proof of the arm advisory-step fix on a real tree.
# Both steps run the arm executor itself on this slot's worktree with a one-gate selection (scripts/check-lockfile-only-
# advisories.py): BEFORE = the live executor (cargo stub /var/tmp/l6-nocargo first on PATH, as in every arm), AFTER = the
# staged fix (real cargo-audit, advisory DB fetched once, --db + --no-fetch, raw cargo-audit output kept). Each step prints
# the gate's result line, its tail, the DB commit and the advisory IDs in every raw cargo-audit JSON, and keeps the raw files
# in ~/review_lane/raw/gate-logs/<tag>-<step>/. Usage: queue-X-l6advfix.sh <head40> <label>
(
set -u; cd /var/tmp/example-lane/rr
H=${1:?sha}; LB=${2:?label}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
BO=$(gzip -9c /tmp/lane_six/l6-docsgate-exec-par.py.orig | base64 -w0); BN=$(gzip -9c /tmp/lane_six/l6-docsgate-exec-par.py.new | base64 -w0)
SEL='{"gates":[{"key":"scripts/check-lockfile-only-advisories.py","script":"scripts/check-lockfile-only-advisories.py","args":[]}]}'
step() { # $1 label, $2 payload
  echo "T:$1|( d=\$(mktemp -d); echo $2 | base64 -d | gunzip > \$d/x.py; echo '$SEL' > \$d/sel.json; echo LOAD-START \$(cut -d' ' -f1-3 /proc/loadavg); L6_ARM_PAR=1 python3 \$d/x.py \$(cd .. && pwd) \$d/sel.json \$d/res.json; python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); g=r[0]; print(\"ADVFIX-RESULT rc=%s rc_raw=%s cargo_blocked=%s\" % (g[\"rc\"], g.get(\"rc_raw\"), g[\"cargo_blocked\"])); print(g[\"tail\"][-1200:])' \$d/res.json; for f in \$d/res.json.logs/advisory-raw/*.out; do [ -e \"\$f\" ] || { echo ADVFIX-RAW none; break; }; echo ADVFIX-RAW \$(cat \${f%.out}.args); python3 -c 'import json,sys; a=json.load(open(sys.argv[1])); v=a.get(\"vulnerabilities\",{}); print(\"ADVFIX-RAW-IDS found=%s count=%s ids=%s\" % (v.get(\"found\"), v.get(\"count\"), sorted(x[\"advisory\"][\"id\"] for x in v.get(\"list\",[]))))' \"\$f\" 2>&1 | tail -n 1; done; git -C \$d/res.json.logs/advisory-db log -1 --format='ADVFIX-DB %H %cs' 2>/dev/null || echo ADVFIX-DB none; k=\$HOME/review_lane/raw/gate-logs/l6advfix-$LB-${H:0:8}-$1; mkdir -p \$k; cp -r \$d/res.json \$d/res.json.logs/advisory-raw \$k/ 2>/dev/null; echo ADVFIX-KEPT \$k; rm -rf \$d; echo LOAD-END \$(cut -d' ' -f1-3 /proc/loadavg) )"
}
( . ./slot${L6_SLOT}-q.sh; P="$P|ADVFIX|VERDICT|FINDING|IGNORED|ADVISORY-DB|advisory DB|^== |GATE rc=|SUMMARY|L6-CARGO-BLOCKED|LOAD-"
eval "$(declare -f q | sed 's/head -n 40/head -n 200/; s/tail -n 8/tail -n 40/')"
q l6advfix${LB}-${H:0:8}-${L6_SLOT} $H "$(step before "$BO")" "$(step after "$BN")"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|Error'
)

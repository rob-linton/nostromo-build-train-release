#!/bin/bash
# Fixture: bash test-codeql-parts.sh [buildcheck.sh]. A small checkout, a stand-in for the codeql program, no network. One part per "job": each has its own HOME.
P=$(cd "$(dirname "$0")" && pwd); SH=${1:-$P/buildcheck.sh}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; ok=0; bad=0
chk() { if [ "$2" = "$3" ]; then ok=$((ok+1)); echo "ok   $1"; else bad=$((bad+1)); echo "FAIL $1: got '$2', want '$3'"; fi; }
G=$T/repo; mkdir -p $G/backend/crates/{a,b,c}/src $G/.github/{workflows,codeql}; cd $G || exit 2; git init -q .; touch backend/Cargo.toml; for x in a b c; do echo "fn x(){}" > backend/crates/$x/src/lib.rs; done
printf 'env:\n  CODEQL_CHUNKS: "3"\n  CODEQL_SPLIT: "a"\n' > .github/workflows/codeql.yml; echo 'name: t' > .github/codeql/codeql-config.yml
cat > .github/codeql/codeql-chunk-plan.py <<'X'
import json, sys
n = int(sys.argv[sys.argv.index('--chunks') + 1])
print(json.dumps({'include': [{'id': i + 1, 'paths': 'backend/crates/' + 'abcdef'[i]} for i in range(n)]}))
X
git add -A; git -c user.name=t -c user.email=t@t commit -qm t; H=$(git rev-parse HEAD); mkdir -p $T/lib $T/opt/codeql-2.27.6/codeql; cp "$SH" $T/lib/buildcheck.sh; printf '# rule\tpath\tcount\nrust/old\tbackend/crates/a/src/lib.rs\t1\n' > $T/lib/codeql-baseline.tsv
cat > $T/opt/codeql-2.27.6/codeql/codeql <<'X'
#!/usr/bin/env python3
# create writes the source list, analyze writes one result file; WHAT_<id> = rules found in that part, SLEEP_<id>=1 = the job dies in that part
import json, os, re, sys, zipfile
a = sys.argv[1:]; db = a[2]; i = re.search(r'db-rust-(\d+)', db)[1]; open(os.environ['CALLS'], 'a').write(a[1] + i + ' ')
if a[1] == 'create':
    os.makedirs(db); z = zipfile.ZipFile(db + '/src.zip', 'w'); r = [x for x in a if x.startswith('--source-root=')][0].split('=', 1)[1]
    z.writestr(r.strip('/') + '/backend/crates/' + 'abc'[int(i) - 1] + '/src/lib.rs', ''); z.close()
else:
    out = [x for x in a if x.startswith('--output=')][0].split('=', 1)[1]
    if os.environ.get('DIE_' + i): open(out, 'w').write('{"runs": ['); os.kill(os.getppid(), 9)
    found = os.environ.get('WHAT_' + i, '').split()
    rules = [{'id': r, 'properties': {'security-severity': '8.0'}} for r in ['rust/old', 'rust/new']]
    res = [{'ruleId': r, 'locations': [{'physicalLocation': {'artifactLocation': {'uri': 'backend/crates/' + 'abc'[int(i) - 1] + '/src/lib.rs'}, 'region': {'startLine': 1}}}]} for r in found]
    json.dump({'runs': [{'automationDetails': {'id': f'/language:rust/chunk-{i}/'}, 'tool': {'driver': {'rules': rules}}, 'results': res}]}, open(out, 'w'))
X
chmod +x $T/opt/codeql-2.27.6/codeql/codeql; export BUILDCHECK_OPT=$T/opt CALLS=$T/calls
run() { # run <job name> <step> [VAR=value...]: the step in a machine of its own; prints rc and the verdict line
  local j=$1 s=$2; shift 2; mkdir -p $T/$j/raw/a; echo $T/$j/raw/a > "$T/$j/raw/${H:0:8}.current"; env BUILDCHECK_RAW=$T/$j/raw "$@" bash $T/lib/buildcheck.sh $s > $T/$j/log 2>&1; echo "rc=$? $(grep -oE '^BUILDCHECK-VERDICT step=\S+ verdict=\S+' $T/$j/log | tail -1)"; }
part() { local d=$1 i=$2; shift 2; run j$d$i codeqlpart BUILDCHECK_CODEQL_PART=$i "$@"; mkdir -p $T/parts$d/rest-security-rust-$i-attempt-1/codeql; cp $T/j$d$i/raw/a/codeql/{*.sarif,*.tsv} $T/parts$d/rest-security-rust-$i-attempt-1/codeql/ 2>/dev/null; }
join() { run v$1 codeql BUILDCHECK_CODEQL_JOIN=$T/parts$1; }
PASS="rc=0 BUILDCHECK-VERDICT step=codeql verdict=PASS"; FAIL="rc=1 BUILDCHECK-VERDICT step=codeql verdict=FAIL"; missing() { grep -oE 'part-[0-9]-missing' $T/v$1/log | sort -u | tr '\n' ' '; }
W=(WHAT_1=rust/old)
chk "a part says PASS for itself only, and says it is not graded" "$(part A 1 "${W[@]}") $(grep -c 'NOT GRADED' $T/jA1/log)" "rc=0 BUILDCHECK-VERDICT step=codeqlpart verdict=PASS 1"
part A 2 >/dev/null; part A 3 >/dev/null; : > $CALLS; chk "all three there, nothing new: PASS" "$(join A)" "$PASS"; chk "the join scans nothing itself" "$(cat $CALLS)" ""
chk "the same answer as one job doing all three" "$(run one codeql "${W[@]}")|$(cmp $T/one/raw/a/codeql/high-critical-rust.tsv $T/vA/raw/a/codeql/high-critical-rust.tsv && echo same)" "$PASS|same"
cp -r $T/partsA $T/partsB; rm -r $T/partsB/*rust-2*; chk "a part that never reported: FAIL, by name" "$(join B) $(missing B)" "$FAIL part-2-missing "
part C 1 >/dev/null; part C 3 >/dev/null; r=$(part C 2 DIE_2=1); chk "a part cut off in the middle leaves no verdict" "$r" "rc=137 "; chk "  and the join: FAIL, by name" "$(join C) $(missing C)" "$FAIL part-2-missing "
mkdir -p $T/partsD; chk "no part at all: FAIL" "$(join D) $(missing D)" "$FAIL part-1-missing part-2-missing part-3-missing "; chk "no folder at all: FAIL" "$(join nofolder)" "$FAIL"
cp -r $T/partsA $T/partsE; f=$(ls $T/partsE/*3*/codeql/part-3.tsv); sed -i "s/^$H/0000000000000000000000000000000000000000/" $f; chk "a part of another commit: FAIL" "$(join E) $(missing E)" "$FAIL part-3-missing "
cp -r $T/partsA $T/partsF; echo ' ' >> $(ls $T/partsF/*1*/codeql/rust-1.sarif); chk "a result file changed after the scan: FAIL" "$(join F) $(missing F)" "$FAIL part-1-missing "
cp -r $T/partsA $T/partsG; awk -F'\t' -v OFS='\t' '{$4=0; print}' $f | sed "s/^0*\t/$H\t/" > /dev/null; g=$(ls $T/partsG/*2*/codeql/part-2.tsv); awk -F'\t' -v OFS='\t' '{$4=0; print}' $g > $T/x && cp $T/x $g; chk "a part that read no source file: FAIL" "$(join G)" "$FAIL"
cp -r $T/partsA $T/partsI; mv $T/partsI/rest-security-rust-2-attempt-1 $T/partsI/x; rm $T/partsI/x/codeql/part-2.tsv; cp -r $T/partsA/rest-security-rust-2-attempt-1 $T/partsI/rest-security-rust-2-attempt-2; chk "a part run again: its good attempt counts" "$(join I)" "$PASS"
part K 1 "${W[@]}" >/dev/null; part K 2 >/dev/null; part K 3 WHAT_3=rust/new >/dev/null; chk "a new high result in one part: FAIL, blocks the cut" "$(join K) $(grep -c 'NEW-BLOCK high rust/new backend/crates/c/src/lib.rs:1' $T/vK/log)" "$FAIL 1"
part L 1 "WHAT_1=rust/old rust/old" >/dev/null; part L 2 >/dev/null; part L 3 >/dev/null; chk "one more than the known count in one file: FAIL" "$(join L)" "$FAIL"
chk "a part number outside the plan: FAIL" "$(run z codeqlpart BUILDCHECK_CODEQL_PART=4)" "rc=2 BUILDCHECK-VERDICT step=codeqlpart verdict=FAIL"; chk "codeqlpart with no number: FAIL" "$(run z codeqlpart)" "rc=2 BUILDCHECK-VERDICT step=codeqlpart verdict=FAIL"; chk "the verdict step refuses to be a part" "$(run z codeql BUILDCHECK_CODEQL_PART=1)" "rc=2 BUILDCHECK-VERDICT step=codeql verdict=FAIL"
sed -i 's/CHUNKS: "3"/CHUNKS: "4"/' .github/workflows/codeql.yml; git -c user.name=t -c user.email=t@t commit -qam t; H=$(git rev-parse HEAD); for i in 1 2 3; do part M $i >/dev/null; done; chk "the product plans a fourth part: FAIL until it has a job" "$(join M) $(missing M)" "$FAIL part-4-missing "
echo "$ok ok, $bad failed"; [ $bad = 0 ]

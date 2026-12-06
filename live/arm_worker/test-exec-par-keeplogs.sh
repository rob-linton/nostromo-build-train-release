#!/bin/bash
# L6 1 Dec: test that l6-docsgate-exec-par.py keeps a FAILING gate's TMPDIR log (error lines + last 200 lines) and keeps
# nothing for a passing gate. Usage: test-exec-par-keeplogs.sh [executor path] (default /var/tmp/l6-docsgate-exec-par.py)
set -u; X=${1:-/var/tmp/l6-docsgate-exec-par.py}; W=$(mktemp -d /tmp/l6-keeplogs-test.XXXX); fails=0
ok(){ echo "  ok   $1"; }; no(){ echo "  FAIL $1"; fails=$((fails+1)); }
mkdir -p $W/wt/scripts
cat > $W/wt/scripts/fail-gate.sh <<'G'
L=$(mktemp); for i in $(seq 1 300); do echo "build line $i" >> $L; done
echo "error[E0425]: cannot find value \`nope\` in this scope" >> $L; echo "LASTLINE-MARK" >> $L
echo "gate: cargo failed; log: $L"; exit 101
G
cat > $W/wt/scripts/pass-gate.sh <<'G'
L=$(mktemp); echo "all good" > $L; echo "gate passed"; exit 0
G
cat > $W/wt/scripts/fail-nolog-gate.sh <<'G'
echo "failed without writing a log"; exit 1
G
cat > $W/wt/scripts/fail-binary-gate.sh <<'G'
printf 'a\0b\0error[E9999] hidden in binary\n' > $(mktemp); exit 2
G
python3 -c "import json; json.dump({'gates':[{'key':'scripts/'+n,'script':'scripts/'+n,'args':[]} for n in ['fail-gate.sh','pass-gate.sh','fail-nolog-gate.sh','fail-binary-gate.sh']]}, open('$W/sel.json','w'))"
before=$(ls -d /tmp/l6arm-* 2>/dev/null | wc -l)
python3 $X $W/wt $W/sel.json $W/res.json > $W/exec.out 2>&1; echo "executor rc=$?"
python3 - $W <<'P' || fails=$((fails+1))
import json, os, sys
W = sys.argv[1]; r = {x["key"]: x for x in json.load(open(W + "/res.json"))}; bad = 0
def chk(c, m):
    global bad; print(("  ok   " if c else "  FAIL ") + m); bad += (not c)
f = r["scripts/fail-gate.sh"]; p = r["scripts/pass-gate.sh"]; n = r["scripts/fail-nolog-gate.sh"]; b = r["scripts/fail-binary-gate.sh"]
chk(f["rc"] == 101, "failing gate keeps rc 101")
chk(bool(f.get("log_file")) and os.path.isfile(f["log_file"]), "failing gate: log_file exists on disk")
t = open(f["log_file"]).read() if f.get("log_file") else ""
chk("error[E0425]: cannot find value" in t, "failing gate: the error[ line is kept")
chk("LASTLINE-MARK" in t and "build line 103\n" in t, "failing gate: the last 200 lines are kept (line 103 of 302 is the first)")
chk("build line 102\n" not in t.split("--- last 200 lines:")[-1], "failing gate: only the last 200 lines (line 102 absent from the tail)")
chk("error[E0425]" in f.get("log_excerpt", ""), "failing gate: log_excerpt in the result json carries the error line")
chk(f["log_file"].startswith(W + "/res.json.logs/"), "log lands in <out>.logs/")
chk(p["rc"] == 0 and "log_file" not in p and "log_excerpt" not in p, "passing gate: nothing kept, no new keys (rc 0 unchanged)")
chk(not os.path.exists(W + "/res.json.logs/scripts_pass-gate.sh.log"), "passing gate: no log file written")
chk(n["rc"] == 1 and "log_file" not in n, "failing gate with no log: no log_file, still graded rc 1")
chk(b["rc"] == 2 and "log_file" not in b, "binary-only log is skipped (no NUL text kept)")
sys.exit(1 if bad else 0)
P
after=$(ls -d /tmp/l6arm-* 2>/dev/null | wc -l); [ "$after" -le "$before" ] && ok "private TMPDIRs still removed ($before -> $after)" || no "TMPDIR left behind ($before -> $after)"
rm -rf $W; [ $fails = 0 ] && echo "KEEPLOGS-TEST PASS" || { echo "KEEPLOGS-TEST FAIL ($fails)"; exit 1; }

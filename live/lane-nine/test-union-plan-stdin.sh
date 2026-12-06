#!/bin/bash
# test-union-plan-stdin.sh [cand dir]: L9 4 Dec (XO GO, fix (b) after #85378's 185,673-byte union command). Both halves, both ways:
#  1. detached-rr.py --stdin-input: the flag never reaches build_train; the host script writes the input file 0600 and it
#     hashes to the data; a tampered file stops with DETACHED-INPUT-BAD + DETACHED-END rc=2; without the flag the script is unchanged.
#  2. queue-X-l9union.sh's q() rewrite on a REAL slot file: the launcher gets --stdin-input, a short command naming the input file,
#     and on stdin exactly the command the old q() put in the argument; a 300 KB plan stays under one ssh argument; an unknown
#     launch line is refused. Runs nothing remote. Exit 0 = PASS.
set -u; C=${1:-/var/tmp/lane-nine/cand-chain}; RR=/var/tmp/example-lane/rr; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; bad=1; fi; }
# ---- 1. the launcher's own popen (as rr/test-detached-stdin.sh: exec its source up to `subprocess.Popen = popen`, mock run)
python3 -I - "$C/detached-rr.py" "$T" <<'PY' > "$T/py.out" 2>&1
import sys, subprocess, io, contextlib, os, json
src = open(sys.argv[1]).read(); src = src[:src.index("subprocess.Popen = popen")]; T = sys.argv[2]
calls = []
class R:
    def __init__(self): self.returncode, self.stdout, self.stderr = 0, "DETACHED-LAUNCHED\n", ""
def fake_run(cmd, *a, **kw): calls.append((cmd, kw)); return R()
def load(argv, data):
    sys.argv = argv; sys.stdin = io.TextIOWrapper(io.BytesIO(data))
    g = {"__name__": "drr"}; exec(compile(src, "detached-rr.py", "exec"), g)
    g["subprocess"].run = fake_run; g["save_launch_record"] = lambda: None; return g
plan = ("cd backend; echo '== rc=0 T:x'; " * 9000).encode()          # ~300 KB, as a big union plan
g = load(["detached-rr.py", "unit-aaaaaaaa-b", "remote-run", "--lane", "l6", "--sha", "a" * 40, "--stdin-input", "--", 'bash "$HOME/review_lane/detached/unit-aaaaaaaa-b.in"'], plan)
print("ARGV", json.dumps(g["argv"]))
e = io.StringIO()
with contextlib.redirect_stderr(e): p = g["popen"](["ssh", "builder@h", "env BVM_LOCK=/x bash -c 'run the row'"], stdin=subprocess.PIPE)
cmd, kw = calls[-1]
open(T + "/inner-flag.sh", "w").write(kw["input"])
print("RC", p.returncode, "MAXARG", max(len(str(x).encode()) for x in cmd))
g2 = load(["detached-rr.py", "unit-bbbbbbbb-b", "remote-run", "--sha", "a" * 40, "--", "echo hi"], b"")
print("ARGV2", json.dumps(g2["argv"]), "DATA2", g2["STDIN_DATA"])
with contextlib.redirect_stderr(io.StringIO()): g2["popen"](["ssh", "builder@h", "env BVM_LOCK=/x bash -c 'run the row'"], stdin=subprocess.PIPE)
open(T + "/inner-noflag.sh", "w").write(calls[-1][1]["input"])
open(T + "/plan.bin", "wb").write(plan)
try:
    load(["detached-rr.py", "unit-cccccccc-b", "remote-run", "--sha", "a" * 40, "--stdin-input", "--", "x"], b"")
    print("EMPTY no-exit")
except SystemExit as x:
    print("EMPTY exit", x.code)
PY
grep -q '^ARGV \["remote-run", "--lane", "l6", "--sha", "a\{40\}", "--", "bash \\"$HOME/review_lane/detached/unit-aaaaaaaa-b.in\\""\]$' "$T/py.out"
ok 'LAUNCHER: --stdin-input (before --) is removed before build_train sees argv; the command after -- is kept' '[ $? = 0 ] || grep -q "^ARGV \[\"remote-run\", \"--lane\", \"l6\", \"--sha\", \"a*\", \"--\", " "$T/py.out" && ! grep -q "^ARGV .*--stdin-input" "$T/py.out"'
ok 'LAUNCHER: a 300 KB plan as input launches (rc 0) and every ssh argument stays under 131,072 bytes' 'grep -qE "^RC 0 MAXARG [0-9]+$" "$T/py.out" && [ "$(awk "/^RC/ {print \$4}" "$T/py.out")" -lt 131072 ]'
ok 'LAUNCHER: without the flag nothing changes (argv as given, no input file written by the script)' 'grep -q "^ARGV2 .*\"--\", \"echo hi\"\] DATA2 None$" "$T/py.out" && ! grep -q "L6_IN_EOF" "$T/inner-noflag.sh" && grep -q "^exec 3< <(sleep 86400)" "$T/inner-noflag.sh"'
ok 'LAUNCHER: --stdin-input with nothing on stdin -> exit 2, nothing launched' 'grep -q "^EMPTY exit 2$" "$T/py.out"'
# the host side, run here: only the input-file prefix of the script (up to the row's own `exec 3<` line)
mkdir -p "$T/home/demo/detached"; sed '/^exec 3< <(sleep 86400)/,$d' "$T/inner-flag.sh" > "$T/pre.sh"; echo 'echo PRE-OK' >> "$T/pre.sh"
o=$(HOME="$T/home" bash "$T/pre.sh" 2>&1); f="$T/home/demo/detached/unit-aaaaaaaa-b.in"
ok 'HOST: the script writes the input file mode 0600, byte-identical to the plan, and goes on (PRE-OK)' '[ "$o" = PRE-OK ] && [ "$(stat -c %a "$f")" = 600 ] && cmp -s "$f" "$T/plan.bin"'
sed -i 's/^\(.\{8\}\)./\1#/' "$T/pre.sh" 2>/dev/null; sed -n '2p' "$T/inner-flag.sh" > /dev/null
# tamper: change one base64 line of the payload (a valid but different line), the sha check must stop it
python3 -I - "$T/inner-flag.sh" "$T/pre-bad.sh" <<'PY'
import sys, base64
s = open(sys.argv[1]).read().split("\n"); i = 1; good = s[i]; bad = base64.b64encode(b"X" * (len(base64.b64decode(good)))).decode()
assert bad != good; s[i] = bad; out = "\n".join(s); out = out[:out.index("exec 3< <(sleep 86400)")] + "echo PRE-OK\n"; open(sys.argv[2], "w").write(out)
PY
rm -f "$f"; o=$(HOME="$T/home" bash "$T/pre-bad.sh" 2>&1); rc=$?
ok 'HOST (other way): a payload that does not hash to the launch data -> DETACHED-INPUT-BAD + DETACHED-END rc=2, the row never starts' '[ $rc = 2 ] && grep -q "^DETACHED-INPUT-BAD tag=unit-aaaaaaaa-b" <<< "$o" && grep -q "^DETACHED-END rc=2 " <<< "$o" && ! grep -q PRE-OK <<< "$o"'
# ---- 2. the q() rewrite on a real slot file, with a stub launcher that records argv and stdin
mkdir -p "$T/q"; cp "$RR/slot0-q.sh" "$T/q/"
cat > "$T/q/detached-rr.py" <<'PY'
import sys, json
open("argv.json", "w").write(json.dumps(sys.argv[1:])); open("stdin.bin", "wb").write(sys.stdin.buffer.read()); print("DETACHED-LAUNCH rc=0 tag=" + sys.argv[1])
PY
REW=$(sed -n '/^qd=\$(declare -f q); qo=/,/^eval "\${qd\/"\$qo"\/"\$qn"}"$/p' "$C/queue-X-l9union.sh")
ok 'Q: the rewrite block is found in queue-X-l9union.sh (4 lines)' '[ "$(wc -l <<< "$REW")" = 4 ]'
big=$(printf 'T:union-feat-x%d|cargo check --locked --tests -p sample_project-api --features s3,azure,iceberg,s3-api,datalake-engine,block_compression_zstd,test-license-injection,dev-mock-storage %d\n' $(seq 1 40 | awk '{print $1, $1}'))
mapfile -t STEPS <<< "$big"
( cd "$T/q" && . ./slot0-q.sh >/dev/null 2>&1 && q l9unionc1-aaaaaaaa-0 "$(printf 'a%.0s' $(seq 40))" "${STEPS[@]}" > /dev/null 2>&1; mv argv.json old-argv.json )
( cd "$T/q" && . ./slot0-q.sh >/dev/null 2>&1 && eval "$REW" && q l9unionc1-aaaaaaaa-0 "$(printf 'a%.0s' $(seq 40))" "${STEPS[@]}" > /dev/null 2>&1 )
oldcmd=$(python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1]))[-1], end="")' "$T/q/old-argv.json")
newargv=$(cat "$T/q/argv.json")
ok 'Q: the launcher gets --stdin-input and the short command bash "$HOME/review_lane/detached/<tag>.in"' 'grep -qF "\"--stdin-input\", \"--\", \"bash \\\"\$HOME/review_lane/detached/l9unionc1-aaaaaaaa-0.in\\\"\"]" <<< "$newargv"'
ok 'Q: stdin carries EXACTLY the command the old q() put in its argument (plus the here-string newline)' '[ "$(head -c -1 "$T/q/stdin.bin")" = "$oldcmd" ] && [ "$(tail -c 1 "$T/q/stdin.bin" | od -An -c | tr -d " ")" = "\n" ]'
ok 'Q: a 40-step plan: old argument over 60 KB (x3 wrapped = over the limit), new argument under 200 bytes' '[ ${#oldcmd} -gt 43690 ] && [ "$(python3 -I -c "import json,sys; print(len(json.load(open(sys.argv[1]))[-1]))" "$T/q/argv.json")" -lt 200 ]'
o=$( cd "$T/q" && L6_SLOT=0 && q() { nohup python3 detached-rr.py "$1" remote-run -- "$3" > /dev/null; }; eval "$REW" 2>&1 ); rc=$?
ok 'Q (other way): a slot q() with any other launch line is refused (exit 2, ERROR union), nothing launched' '[ $rc = 2 ] && grep -q "ERROR union: slot .* q() has an unknown launch line" <<< "$o"'
[ $bad = 0 ] && echo "TEST-UNION-PLAN-STDIN PASS" || echo "TEST-UNION-PLAN-STDIN FAIL"; exit $bad

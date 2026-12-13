#!/bin/bash
# fixture: merge-loop hold skip. Runs a copy of the loop (RR/UD redirected to a temp dir, every helper stubbed, gh and sleep
# shimmed) for a few rounds per scenario and counts automerge.sh polls. usage: fixture.sh <loop copy> [helper .py]
LOOP=${1:?loop copy}; PY=${2:-}; [ -n "$PY" ] && PY=$(readlink -f "$PY"); pass=0; fail=0
T=$(mktemp -d); trap 'rm -rf $T' EXIT; R=$T/rr; U=$T/union; B=$T/bin; mkdir -p $R $U $B
sed "s#^RR=/var/tmp/example-lane/rr;#RR=$R;#" "$LOOP" > $T/loop.sh; grep -q "^RR=$R;" $T/loop.sh || { echo "FAIL could not redirect RR"; exit 1; }
sed -i "s#/var/tmp/lane-nine/qedit.py#$B/qedit.py#g" $T/loop.sh
[ -n "$PY" ] && cp "$PY" $R/merge-hold-skip.py
printf '#!/bin/bash\necho GUARD-OK\n' > $R/main-tip-guard.sh; printf '#!/bin/bash\n:\n' > $R/qprune-merged.sh
printf 'import sys\n' > $B/qedit.py
# automerge.sh stub: one poll line per call; refuses with the hold label while $T/held-<PR> exists, else "not its turn"
cat > $R/automerge.sh <<EOS
#!/bin/bash
echo "POLL \$1" >> $T/polls
if [ -e $T/held-\$1 ]; then echo "x REFUSE #\$1 hold label train-hold"; else echo "x REFUSE #\$1 not its turn"; fi
EOS
# gh shim: pr list -> labels json built from held-* files; api graphql -> states from $T/state-<n>
cat > $B/gh <<EOS
#!/bin/bash
case "\$1 \$2" in
  "pr list") printf '['; s=""; for p in 16460 16500; do if [ -e $T/held-\$p ]; then printf '%s{"number":%s,"labels":[{"name":"train-hold"}]}' "\$s" \$p; else printf '%s{"number":%s,"labels":[]}' "\$s" \$p; fi; s=,; done; echo ']';;
  "api graphql") printf '{"data":{"repository":{'; s=""; for f in $T/state-*; do [ -e "\$f" ] || continue; n=\${f##*-}; printf '%s"p%s":{"state":"%s"}' "\$s" \$n "\$(cat \$f)"; s=,; done; echo '}}}';;
  *) exit 1;;
esac
EOS
# sleep shim: ends the loop after ROUNDS rounds
printf '#!/bin/bash\nc=$(( $(cat %s/rounds 2>/dev/null || echo 0) + 1 )); echo $c > %s/rounds; [ $c -ge ${ROUNDS:-3} ] && kill -TERM $PPID; exit 0\n' $T $T > $B/sleep
chmod +x $B/gh $B/sleep $R/*.sh
run() { rm -f $T/polls $T/rounds; ROUNDS=$1 PATH=$B:$PATH UNION_DIR=$U timeout 60 bash $T/loop.sh > $T/out 2>&1; grep -c "^POLL $2\$" $T/polls 2>/dev/null || echo 0; }
ck() { if [ "$2" = "$3" ]; then pass=$((pass+1)); echo "ok   $1 (polls=$2)"; else fail=$((fail+1)); echo "FAIL $1 (polls=$2 want $3)"; fi; }
echo "16460 94e6fdd731bf5c4280817cba9ed70d5281f2cceb main" > $R/automerge-queue.txt
printf 'HOLD #86460\nRelease event: W1 #86058 merged on main\n' > $R/HOLD-16460.txt; echo OPEN > $T/state-16058; touch $T/held-16460
ck "(a) held PR, 3 rounds: polled once, then skipped" "$(run 3 16460)" 1
ck "(a2) still held, nothing changed, 3 more rounds: not polled" "$(run 3 16460)" 0
grep -c 'REFUSE #86460 hold label' $T/out >/dev/null; r=$(grep -c 'REFUSE #86460' $T/out); ck "(a3) no refusal line while skipped" "$r" 0
echo MERGED > $T/state-16058
ck "(c) release PR #86058 merges: polled again once, then skipped" "$(run 3 16460)" 1
echo "Release event: W1 #86058 merged on main (edited)" >> $R/HOLD-16460.txt
ck "(c2) hold file changes: polled again once" "$(run 2 16460)" 1
touch $T/held-16460; mv $B/gh $B/gh.ok; printf '#!/bin/bash\nexit 1\n' > $B/gh; chmod +x $B/gh
ck "(f) gh unreadable: nothing skipped, polled every round" "$(run 3 16460)" 3
mv $B/gh.ok $B/gh
rm $T/held-16460
ck "(b) label removed: polled every round" "$(run 3 16460)" 3
echo "16500 $(printf 'a%.0s' {1..40}) main" > $R/automerge-queue.txt
ck "(d) unheld PR: polled every round" "$(run 3 16500)" 3
# v2 (observer 14 Dec 08:33 AEDT): fail open on a crashed round, stale snapshot, release dedupe
echo "16460 94e6fdd731bf5c4280817cba9ed70d5281f2cceb main" > $R/automerge-queue.txt; touch $T/held-16460; echo OPEN > $T/state-16058
run 2 16460 >/dev/null   # record the hold refusal so a skip would apply
mv $B/gh $B/gh.ok; printf '#!/bin/bash\nexec /usr/bin/sleep 5\n' > $B/gh; chmod +x $B/gh
rm -f $T/polls $T/rounds; ROUNDS=3 MHS_GH_TIMEOUT=1 PATH=$B:$PATH UNION_DIR=$U timeout 90 bash $T/loop.sh > $T/out 2>&1 || true
g=$(grep -c "^POLL 16460\$" $T/polls 2>/dev/null || echo 0); ck "(g) gh times out (TimeoutExpired): round fails open, polled every round" "$g" 3
n=$(grep -c "ROUND-NOSNAP TimeoutExpired" $T/out 2>/dev/null || echo 0); ck "(g2) ROUND-NOSNAP TimeoutExpired line each round" "$n" 3
mv $B/gh.ok $B/gh
if [ -n "$PY" ]; then
  S=$T/h; mkdir -p $S; printf '16460\tFP\n' > $S/merge-hold-snapshot.tsv; printf '16460\tFP\tx\n' > $S/merge-hold-skip.tsv
  a=$(MHS_RR=$S python3 "$PY" check 16460); ck "(h0) fresh matching snapshot: SKIP" "$a" SKIP
  touch -d '-300 seconds' $S/merge-hold-snapshot.tsv
  a=$(MHS_RR=$S python3 "$PY" check 16460); ck "(h) snapshot older than 180 s: RUN" "$a" RUN
  printf 'HOLD\nRelease event: after #84993 merges (fold #84993) and #86058\n' > $S/HOLD-16379.txt
  a=$(cd $S && MHS_RR=$S python3 -c "import importlib.util,sys;sys.argv=['x','none'];spec=importlib.util.spec_from_file_location('m','$PY');m=importlib.util.module_from_spec(spec)
try:
    spec.loader.exec_module(m)
except SystemExit: pass
print(','.join(m.release_prs('16379')[1]))" 2>/dev/null | tail -1); ck "(i) release PRs deduped" "$a" "14993,16058"
fi
if bash -n "$LOOP"; then pass=$((pass+1)); echo "ok   (e) bash -n"; else fail=$((fail+1)); echo "FAIL (e) bash -n"; fi
echo "PASS=$pass FAIL=$fail"; [ $fail = 0 ]

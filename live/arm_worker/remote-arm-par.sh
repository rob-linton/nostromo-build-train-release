#!/bin/bash
# PARALLEL exec variant (L6 1 Dec, XO lever 6). runs ON the build host (stdin script): remote-arm.sh <name> <merge-base40>. Uses ~/sample_project refs pushed by L9 push-refs.sh.
set -u; n=$1
rm -f /tmp/l6-$n-res-par.json   # L6 12 Dec (observer YES 10:23): before anything can fail, so no early exit leaves an older arm's result for hostselchain-par.sh:36 to copy
MB=$2; VR=${3:-}; cd ~/sample_project || exit 2; mkdir -p ~/gatearm
W=~/gatearm/wt-$n-par
if [ -d $W ]; then git -C $W checkout -q -f --detach refs/l9/pr-$n && git -C $W clean -fdq; else git worktree add -q --detach $W refs/l9/pr-$n; fi || { echo "ARM-FAIL worktree"; exit 3; }
echo "ARM $n head=$(git -C $W rev-parse --short=8 HEAD) base=${MB:0:8} host=$(hostname) $(date -u +%TZ)"
# Build-train optimiser 12 Dec (observer-approved plan): L6_ARM_BASEREF (set by hostselchain-par.sh from push-refs.sh's
# "MERGE-BASE <sha> base=<ref>" line, env only, so this arm's argv and the ARM-WT-KEPT match below are unchanged) is the selector's
# optional 3rd arg: it reads scripts/local-gates.tsv from that base tip when the tip has #86274's narrowed triggers and the PR
# leaves the tsv alone. Unset: 2 args, as before. The arm prints exactly ONE "NARROW-BASE-TSV base=<tip10>|head reason=..." line.
[[ "${L6_ARM_BASEREF:-}" =~ ^origin/[A-Za-z0-9._/-]+$ && "${L6_ARM_BASEREF:-}" != *..* ]] || L6_ARM_BASEREF=   # anything else: no base ref (2 args, today)
python3 /var/tmp/l6-docsgate-sel.py $W $MB ${L6_ARM_BASEREF:-} > /tmp/l6-$n-sel0.json || { echo "NARROW-BASE-TSV base=head reason=select-failed"; echo "ARM-FAIL select"; exit 4; }
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d.get("narrow_base_tsv") or ("NARROW-BASE-TSV base=head reason=" + ("selector-without-base-tsv" if sys.argv[2] else "no-base-ref")))' /tmp/l6-$n-sel0.json "${L6_ARM_BASEREF:-}" 2>/dev/null || echo "NARROW-BASE-TSV base=head reason=selection-unreadable"
# L6 12 Dec (Captain #3/#4 via optimiser: GATES34) v2, Part D (Captain standing order via the optimiser): with L6_ARM_G34=1 (hostselchain-par.sh sets it while the dev
# box has rr/GATES34-SCHEDULED; unset = this block selects exactly as before) the arm drops the always-run gates that now run on
# the schedule (config-safety battery, non-vacuity floors, secrets-off-argv s13y, vector UX acceptance) unless the PR edits that
# gate's own files (the script and every repo path its text names, read in the worktree; git diff <merge-base>..HEAD), and drops
# check-anchors entirely (a duplicate of premerge-sim's anchors on the merge result; never appended). Path-triggered gates stay.
# Lines: "GATES34-SCHEDULED skip <script> #<PR> (arm)", "GATES34-KEPT <script> #<PR> (arm: edits its own files)", and
# "ARM-EMPTY #<PR> head=<head40>" when no gate is left, so the signer can read the arm as satisfied instead of waiting.
python3 - "$n" "$VR" "$W" "$MB" <<'PY'
import json,sys
n=sys.argv[1]
d=json.load(open(f'/tmp/l6-{n}-sel0.json'))
skip=('check-chat-tests','check-required-contexts-are-produced')
vr=sys.argv[2] if len(sys.argv)>2 else ''
if vr: skip=skip+('check-vector-security-suites.sh',); print('vec suite: graded by slot-l row', vr)
g=[x for x in d['gates'] if not any(s in x['key'] for s in skip)]
a='Documentation/verification/check-anchors.py'
import os, re, subprocess
if os.environ.get('L6_ARM_G34') != '1':
    if not any(x['key']==a for x in g): g.append({'key':a,'script':a,'args':[],'why':'L6 add','skipped':None,'not_applicable':None})
else:
    W, MB = sys.argv[3], sys.argv[4]
    OFF = ('scripts/config-safety-battery.sh', 'scripts/check-gate-nonvacuity-floors.sh', 'scripts/test-secrets-off-argv-s13y.sh', 'scripts/check-vector-ux-acceptance.py')
    r = subprocess.run(['git', '-C', W, 'diff', '--name-only', MB, 'HEAD'], capture_output=True, text=True)
    files = set(r.stdout.split()) if r.returncode == 0 else None
    def own(sc):
        try: t = open(os.path.join(W, sc), errors='replace').read()
        except OSError: t = ''
        return {sc} | (set(re.findall(r'(?:scripts|Documentation|deploy|docs|\.claude|chat|frontend|backend|tools|reports)/[A-Za-z0-9_./-]+\.[A-Za-z0-9]+', t)) - {'scripts/local-gates.tsv', 'scripts/test-lane.sh'})
    # L6 15 Dec (XO 23:1xZ, Captain 12 Dec 'generate them at the cut'): check-chat-design-citations is a line-number citation check like
    # check-anchors; it runs at the cut (gates34-sched.sh G34_ND) and stays per PR only when the PR edits chat/design/ or the checker itself.
    CITE = 'scripts/check-chat-design-citations.py'
    def cite_own(f): return f.startswith('chat/design/') or f.startswith('scripts/check-chat-design-citations') or f.startswith('scripts/test-check-chat-design-citations')
    g2 = []
    for x in g:
        sc = x.get('script') or x['key'].split()[0]
        if sc == a: print(f'GATES34-SCHEDULED skip {sc} #{n} (arm: premerge-sim checks the anchors on the merge result)'); continue
        if sc == CITE:
            if files is None: print(f'GATES34-KEPT {sc} #{n} (arm: changed files unreadable)'); g2.append(x); continue
            if any(cite_own(f) for f in files): print(f'GATES34-KEPT {sc} #{n} (arm: edits chat/design/ or the checker)'); g2.append(x); continue
            print(f'GATES34-SCHEDULED skip {sc} #{n} (arm: line-number citations run at the cut)'); continue
        if sc in OFF:
            if files is None: print(f'GATES34-KEPT {sc} #{n} (arm: changed files unreadable)'); g2.append(x); continue
            if files & own(sc): print(f'GATES34-KEPT {sc} #{n} (arm: edits its own files)'); g2.append(x); continue
            print(f'GATES34-SCHEDULED skip {sc} #{n} (arm)'); continue
        g2.append(x)
    g = g2
    if not g:
        # v3 (L6 for L9's signer): the FULL head; the run log line reads "<PR> ARM-EMPTY #<PR> head=<40-hex>" (hostselchain-par.sh
        # prefixes every arm line with "<PR> "). The arm still prints ARM / ARM-DONE and writes its res json ([] from the exec,
        # before hostselchain-par.sh appends L9's check-migration-order row on the dev box).
        h = subprocess.run(['git', '-C', W, 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
        print(f'ARM-EMPTY #{n} head={h}')
d['gates']=g; json.dump(d,open(f'/tmp/l6-{n}-sel.json','w'))
print('SELECTED', len(g), 'of', len(d['gates'])+0)
PY
# Interim (observer 10:1x; XO): the arm's runner gates (cvwc Redis dbs 32-35, FSL 48+) get a PRIVATE Redis, as each slot q()
# does with slot-redis.sh: without REDIS_URL they defaulted to 6379, beside slot test lanes 32/33 and offload lanes 48/49.
# One of 8 ports 7480-7487 per concurrent arm on this host (held by flock for the arm; 24 h max 3, all-time max 6).
while :; do for k in 0 1 2 3 4 5 6 7; do exec 7>/tmp/l6-arm-redis-$k.lock; flock -n 7 && break 2; exec 7>&-; done; sleep 15; done
# Build-train optimiser 12 Dec 03:4xZ: the daemonised redis-server inherited fd 7 (this lock) and nothing shut it down, so every arm left
# its port lock held for ever; by 23:54Z 11 Dec all 8 were held by orphan redis-servers and every worker_b arm waited (measured: fuser).
# Now the lock holder owns port $AP: it shuts down any redis left there, starts its own with fd 7 closed, and shuts it down on exit.
AP=$((7480 + k)); redis-cli -p $AP shutdown nosave >/dev/null 2>&1; bash /home/builduser/locks/slot-redis.sh $AP 7>&- >/dev/null 2>&1
trap 'redis-cli -p $AP shutdown nosave >/dev/null 2>&1' EXIT
redis-cli -p $AP ping >/dev/null 2>&1 || { echo "ARM-FAIL private redis $AP did not start"
  # every selected gate reads rc ARM-FAIL (L9 12 Dec: NOT-RUN rows can be excused by A-COVERED/A-UNION/A-TL-NOT-REQUIRED and sign; ARM-FAIL is a refuse no gate row covers): the arm re-runs, never a green
  python3 -c 'import json,sys; s=json.load(open(sys.argv[1])); json.dump([{"key":g["key"],"rc":"ARM-FAIL","secs":0,"cargo_blocked":0,"tail":"NOT RUN: ARM-FAIL private redis "+sys.argv[3]+" did not start; re-run the arm"} for g in s["gates"]],open(sys.argv[2],"w"),indent=1)' /tmp/l6-$n-sel.json /tmp/l6-$n-res-par.json $AP
  exit 5; }
export REDIS_URL=redis://localhost:$AP; echo "ARM-REDIS $n port=$AP"
export NOSTROMO_CARGO_LOCK=/tmp/l6-arm-$n-cargo.lock  # L6 1 Dec: cargo is stubbed in the arm; a private lock stops the vec suite waiting 900 s on the host lock a slot-l vec row holds
# L6 15 Dec (L9, #86676): the PR number and the merge-base go to the executor so check-preview-manual-hold.sh runs as --pr <n> --pr-base <MB>
# (its own PR range; without --pr a PR head has no "(#N)" commit yet and the gate says NO DATA).
t0=$(date +%s); L6_ARM_PR=$n L6_ARM_MB=$MB python3 /var/tmp/l6-docsgate-exec-par.py $W /tmp/l6-$n-sel.json /tmp/l6-$n-res-par.json > /tmp/l6-$n-exec-par.log 2>&1
echo "ARM-DONE $n secs=$(( $(date +%s)-t0 ))"; grep -E "GATE rc=|SUMMARY" /tmp/l6-$n-exec-par.log
# L6 9 Dec (XO/observer DISK order): the arm removes its own worktree when it ends. Results live in /tmp/l6-$n-*.json/log, not in
# $W, and the next arm of this PR re-adds the worktree (line 5). Only this arm's own $W; a failure to remove is logged, never fatal.
# A second arm of the same PR (a moved head) may share $W on this host: then keep it (the last one to end removes it).
# A305, 26 Dec (optimiser): the count above saw this arm's own $( ) copy too, so it was never under 2 and no arm removed its folder (3,938 KEPT lines,
# 149 folders, about 180 GB). Each arm has its own session (its ssh login), so another arm = the same change in another session.
_me=$(ps -o sess= -p $$ | tr -d ' ')
if [ -z "$_me" ] || [ "$(ps -eo sess=,args= | awk -v me="$_me" -v n="$n" '$1 != me && $2 == "bash" && $3 == "-s" && $4 == "--" && $5 == n && length($6) == 40 && $6 ~ /^[0-9a-f]+$/ { s[$1] } END { print length(s) }')" != 0 ]; then echo "ARM-WT-KEPT $n (another arm of #$n runs here)"; exit 0; fi
cd ~/sample_project && { git worktree remove --force "$W" 2>/dev/null || rm -rf --one-file-system "$W"; git worktree prune 2>/dev/null; }
[ -e "$W" ] && echo "ARM-WT-KEPT $n (remove failed)" || echo "ARM-WT-REMOVED $n"

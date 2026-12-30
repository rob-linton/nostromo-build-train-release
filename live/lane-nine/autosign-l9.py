#!/usr/bin/env python3
"""autosign-l9.py (L9, 2 Dec, XO 00:54 + 01:0x rules): grade an integration PR at its CURRENT head, strictly, and
optionally sign it (write rr/../gated-ok/<head40>) and queue it (rr/automerge-queue-int.txt).

  autosign-l9.py [--sign] [--queue] [--json] <PR>...      (read-only without --sign/--queue)

SIGN only when ALL hold; anything else REFUSE (it stays with the lane / hand grading):
 R rows   at least one job log at the head (both interims, ~/review_lane/detached/*-<h8>-*.log); none still running;
          every step label's NEWEST result at the head (by log mtime) is rc 0; a job that ended non-zero is excused
          only if (a) every one of its steps has a newer rc-0 result, or (b) it ran NO step and another job with the
          same tag stem at this head ended rc 0 (a moved/cancelled copy). Otherwise it is NOT-RUN/RED -> refuse.
 T tests  the newest-green jobs reported >0 passed tests in total (a zero-test head refuses).
 G gated  every label gated-rows.py names (merge-base..head) has a newest rc-0 step "T:<label>" at the head.
 A arm    a arm_worker run log says "ARM <PR> head=<h8>" (this head); grade-arm.py on its result lists nothing NEW-bad
          except the STANDING host-blind set below (each matched on script, rc AND its own tail text).
 C ci     ci-grade.py GREEN.
 Never grades by DETACHED-END rc alone or by a FAILED grep. CARRY / INHERITED are NOT automatic here (hand, with
 evidence): a refuse names the reason so the lane or L9 can apply them.
"""
import json, os, re, subprocess, sys, time, collections, hashlib, calendar, signal, tomllib

if __name__ == "__main__" and os.environ.get("NOSTROMO_BUILD_TRAIN_LIVE_OPT_IN") != "1":
    print("This command is part of the historical build system. "
          "Use sandbox/WALKTHROUGH.md for the offline example.", file=sys.stderr)
    raise SystemExit(78)

RR = '/var/tmp/example-lane/rr'; HA = '/var/tmp/example-lane/arm_worker'; OK = '/var/tmp/example-lane/gated-ok'
G = '/home/reviewer/src/sample_project'; BH = '/var/tmp/lane-fleet/bh.sh'; REPO = 'ExampleOrg/sample_project'
TARGET = 'integration/ExampleOrg-agents'; BASEARM = HA + '/l6-15029-res-worker_b.json'
# XO 03:25 (signer on a timer for BOTH targets; bar unchanged: one arm baseline for both): a signed head queues by its base.
import importlib.util as _ilu
_qs = _ilu.spec_from_file_location('qedit', os.environ.get('L9_QEDIT', '/var/tmp/lane-nine/qedit.py')); QEDIT = _ilu.module_from_spec(_qs); _qs.loader.exec_module(QEDIT)
QUEUES = {'integration/ExampleOrg-agents': 'automerge-queue-int.txt', 'main': 'automerge-queue.txt'}
HOSTFIX = 1796136300  # 2026-12-01T14:45:00Z: haproxy + gate_env + cfn lock live on both interims
# host-blind arm checks lanes grade CLEAN by hand (XO: L7 diagnoses, L9 fixes on the hosts). Matched exactly.
# XO ruling 2 Dec 09:3x: a script whose tools are now on the arm hosts LEAVES the standing list, and its NO DATA is NOT-RUN
# (accepted only beside a passing covering row at the same head: arm_notrun_covered, L6 rule (a)). Measured on the last 40 arm
# logs: check-sampleci-embed-tests 22 rc0, test-monitoring-vector-targets 24 rc0 (promtool/amtool in /var/tmp/opsb/tools since
# 21:02Z), check-cfn-template-tests 25 rc0, check-routing-eval-evidence 51 rc0. All four left; the list is empty.
STANDING = []

def load_arm(path):
    """An arm result's rows, or None when the file is missing, empty, unreadable or holds no gate rows (= arm NOT-RUN)."""
    try:
        with open(path) as fh: d = json.load(fh)
    except (OSError, ValueError): return None
    if not isinstance(d, list) or not d or not all(isinstance(x, dict) and 'key' in x and 'rc' in x for x in d): return None
    return d

def sh(cmd, inp=None, t=200):
    try: r = subprocess.run(cmd, input=inp, capture_output=True, text=True, timeout=t, shell=isinstance(cmd, str))
    except subprocess.TimeoutExpired: return 124, ''   # a slow host read = no data = a refuse for those heads, never a crashed round
    return r.returncode, r.stdout

COLLECT = r'''set -u; cd ~/review_lane/detached 2>/dev/null || exit 0
for s in %s; do for f in *-"$s"-*.log; do [ -e "$f" ] || continue
  e=$(tail -n 3 "$f" | grep -o 'DETACHED-END rc=[0-9]*' | tail -n 1); st=$(grep -c 'REMOTE-RUN START' "$f"); grep -q 'disk still at or over 90%% after emptying' "$f" && e="DETACHED-END NOTRUN-DISK"; [ -n "$e" ] && grep -qs 'No space left on device' "$f" $(grep -oE 'RAW=[^ ]+' "$f" | cut -d= -f2) && { la=$(grep -hoE 'case T:[^ ]+ in ' "${f%%.log}.sh" "${f%%.log}.in" 2>/dev/null | sed 's/^case //; s/ in $//' | sort -u); rl=$(grep -E '^== rc=[0-9]+ T:' "$f" | sed 's/ *$//'); ra=$(printf '%%s\n' "$rl" | grep -oE 'T:[^ ]+$' | sort); rb=$(printf '%%s\n' "$rl" | grep -vE '^== rc=0 T:[^ ]+$'); [ "$e" = "DETACHED-END rc=0" ] && [ -n "$la" ] && [ -n "$rl" ] && [ "$ra" = "$la" ] && [ -z "$rb" ] || e="DETACHED-END NOTRUN-ENOSPC"; } 
  echo "@@R $f $(stat -c %%Y "$f") $st ${e:-RUNNING}"
  hd=$(grep -m1 -oE '^REMOTE-RUN START .* head=[0-9a-f]{40}' "$f" | grep -oE 'head=[0-9a-f]{40}' | tail -n 1 | cut -c6-); [ -n "$hd" ] && echo "@@HD $f $hd"   # L9 10 Dec NOT-ARM (observer (a)): the row's own head40
  if grep -qE '^== rc=[0-9]+ T:api-full *$' "$f"; then i="${f%%.log}.in"; [ -r "$i" ] || i="${f%%.log}.sh"; if [ -r "$i" ]; then awk -v F="$f" 'BEGIN { RS="\001" } { n=split($0, seg, /echo "== rc=\$r T:/); for (k=2; k<=n; k++) if (seg[k] ~ /^api-full"/ && seg[k-1] ~ /not \((\(binary\(=|test\(=)/) { print "@@STX " F " 1"; exit } }' "$i"; else echo "@@STX $f ?"; fi; fi   # L9 13 Dec SERIAL-TAIL guard (XO; observer): T:api-full built with the serial-tail exclusion (1), read from the row's .in (else its .sh), or neither readable (?)
  awk -v F="$f" 'function refl(l) { return (l ~ /too many clients/ || (l ~ /[Cc]onnection refused/ && l ~ /127\.0\.0\.(1|2|12)(:5432|"?, port 5432)([^0-9]|$)/)) }
    function an(l,  nm) { gsub(/\033\[[0-9;]*[A-Za-z]/, "", l)
      if (l ~ /^---- .* stdout ----$/) { nm=l; sub(/^---- /, "", nm); sub(/ stdout ----$/, "", nm); cur=nm; fl[nm]=1; msg=0; return }
      if (l ~ /^failures:$/ || l ~ /^test result:/ || l ~ /^ *Running / || l ~ /^error: test failed/) { cur=""; msg=0 }
      if (l ~ /^test [^ ]+ \.\.\. FAILED$/) { nm=l; sub(/^test /, "", nm); sub(/ \.\.\. FAILED$/, "", nm); fl[nm]=1; return }
      if (cur != "") { if (l ~ /panicked at/) { pc[cur]++; if (pc[cur] > 1) bad[cur]=1; if (refl(l)) ok[cur]=1; msg=1; return }
        if (msg && l != "") { if (refl(l) && l !~ /[Aa]ssertion/) ok[cur]=1; else bad[cur]=1; msg=0; return }
        if (l ~ /[Aa]ssertion|^ *left:|^ *right:|panicked/) bad[cur]=1; return }
      if (l ~ /\(NO DATA, the command did not run\)/) { nd=1; return }   # XO 01:0xZ: the test-lane NO DATA marker: the command never ran
      if (refl(l)) { srf=1; return } if (l ~ /pool timed out while waiting for an open connection/) return   # neutral: counts only beside a refusal (srf)
      if (l ~ /^test [^ ]+ \.\.\. ok$|^test result:|^failures:$|^    [A-Za-z0-9_:]+$|^error: test failed, to rerun|^error: [0-9]+ targets? failed|^Caused by:|^ *`-p |exit status: 101\)/) return
      if (l ~ /panicked at|[Aa]ssertion|error\[E|could not compile|signal: [0-9]|SIG(SEGV|ABRT|KILL|BUS)|--- FAIL|FAIL[: ]|FAILED|^not ok |Some tests failed|exit status: [0-9]+|^Error:|^ERROR|^FATAL|^fatal:|^error:/) oth=1 }
    function rst(  k) { for (k in fl) delete fl[k]; for (k in ok) delete ok[k]; for (k in bad) delete bad[k]; for (k in pc) delete pc[k]; cur=""; msg=0; srf=0; oth=0; nd=0; raw="" }
    function db(  k, n) { if (oth) return 0; n=0; for (k in fl) { n++; if (!(k in ok) || (k in bad)) return 0 } if (n > 0) return 1; return (srf || nd) }
    BEGIN{ rst() } /^== rc=[0-9]+ /{ if (raw != "") { r=raw; rst(); while ((getline l < r) > 0) an(l); close(r) } print "@@S " F " " $0 (db() ? " @@DBNOTRUN" : ""); rst(); next }
    { if (match($0, /RAW=\/[^ ;]+/)) { rp=substr($0, RSTART+4, RLENGTH-4); if ((getline rpl < rp) >= 0) { close(rp); raw=rp } }; an($0) }' "$f"
  awk -v F="$f" 'function an(l,  nm) { if (l ~ /^---- .* stdout ----$/) { nm=l; sub(/^---- /, "", nm); sub(/ stdout ----$/, "", nm); cur=nm; fl[nm]=1; return }
      if (l ~ /^failures:$/) { cur=""; return } if (cur != "" && l ~ /engine_unreachable/) eu[cur]=1
      if (cur != "" && l ~ /panicked at crates\/sampleci-inference\/tests\/pr_cbr_pr4_level_routing\.rs:/) st[cur]=1; if (cur != "" && l ~ /failed: routed: .*engine_unreachable/) rt[cur]=1
      if (cur != "" && l ~ /x-sampleci-inference-level-raised/) hd[cur]=1; if (cur != "" && l ~ /classifier_unavailable/) cu[cur]=1
      if (cur != "" && l ~ /[Bb]udget (was )?exceeded|exceeded (its|the) [0-9]+ ?ms budget|budget_exceeded/) bx[cur]=1
      if (l ~ /^test [^ ]+ \.\.\. FAILED$/) { nm=l; sub(/^test /, "", nm); sub(/ \.\.\. FAILED$/, "", nm); fl[nm]=1 }
      if (l ~ /process didn.t exit successfully.*signal|SIGSEGV|SIGABRT|SIGKILL/) sig=1 }
    function rst(  k) { for (k in fl) delete fl[k]; for (k in eu) delete eu[k]; for (k in hd) delete hd[k]; for (k in cu) delete cu[k]; for (k in bx) delete bx[k]; for (k in st) delete st[k]; for (k in rt) delete rt[k]; cur=""; sig=0; raw="" }
    function ef(  k, n) { n=0; if (sig) return 0; for (k in fl) { n++; if (k ~ /^d17_/) { if (!((k in hd) && (k in cu) && (k in bx))) return 0 } else if (!((k in eu) && (k in st) && (k in rt))) return 0 } return n > 0 }
    BEGIN{ rst() } /^== rc=[0-9]+ /{ if (raw != "") { r=raw; rst(); while ((getline l < r) > 0) an(l); close(r) } if ($0 ~ /^== rc=[1-9][0-9]* T:sampleci-inference/ && ef()) print "@@EF " F " " $3; rst(); next }
    { if (match($0, /RAW=\/[^ ;]+/)) { rp=substr($0, RSTART+4, RLENGTH-4); if ((getline rpl < rp) >= 0) { close(rp); raw=rp } }; an($0) }' "$f"
  awk -v F="$f" 'function rs(  k) { for (k in fl) delete fl[k]; for (k in ex) delete ex[k]; for (k in bd) delete bd[k]; for (k in tr) delete tr[k]; cur=""; sig=0; ctl=0; ser=0; raw="" }
    function an(l,  nm) { gsub(/\033\[[0-9;]*[A-Za-z]/, "", l)
      if (l ~ /cargo test/ && l ~ /tools\/sampleci-ctl\/Cargo\.toml/) { ctl=1; if (l ~ /--test-threads[= ]1( |$)/) ser=1 }
      if (l ~ /^---- .* stdout ----$/) { nm=l; sub(/^---- /, "", nm); sub(/ stdout ----$/, "", nm); cur=nm; fl[nm]=1; return }
      if (l ~ /^failures:$/ || l ~ /^test result:/) cur=""; if (l ~ /^test result: /) tr[l]++
      if (l ~ /^test [^ ]+ \.\.\. FAILED$/) { nm=l; sub(/^test /, "", nm); sub(/ \.\.\. FAILED$/, "", nm); fl[nm]=1; return }
      if (cur != "" && index(l, "Text file busy (os error 26)")) ex[cur]=1
      if (cur != "" && l ~ /^ *left:|^ *right:|[Aa]ssertion/) bd[cur]=1
      if (l ~ /process didn.t exit successfully.*signal|SIGSEGV|SIGABRT|SIGKILL|error\[E|could not compile/) sig=1 }
    function out(lab,  k, n, ok, t, fa, x) { n=0; ok=(sig ? 0 : 1); for (k in fl) { n++; if (!(k in ex) || (k in bd)) ok=0 }
      t=0; fa=0; for (k in tr) { if (match(k, /[0-9]+ passed/)) { x=substr(k, RSTART, RLENGTH); t+=x+0 } if (match(k, /[0-9]+ failed/)) { x=substr(k, RSTART, RLENGTH); t+=x+0; fa+=x+0 } }
      print "@@TT " F " " lab " tot=" t " failed=" fa " etx=" ((ok && n > 0 && fa > 0) ? 1 : 0) " ctl=" ctl " ser=" ser }
    BEGIN{ rs() } /^== rc=[0-9]+ /{ if (raw != "") { r=raw; rs(); while ((getline l < r) > 0) an(l); close(r) } out($3); rs(); next }
    { if (match($0, /RAW=\/[^ ;]+/)) { rp=substr($0, RSTART+4, RLENGTH-4); if ((getline rpl < rp) >= 0) { close(rp); raw=rp } }; an($0) }' "$f"   # XO 3 Dec ETXTBSY-PAIRED interim: per-step distinct test-result counts, ETXTBSY-only failures, sampleci-ctl / serial command
  awk -v F="$f" '/^test result:/{ n=$4+0; if ($3=="ok.") p+=n } /All tests passed!/{ if (match($0, /\+[0-9]+/)) p+=substr($0, RSTART+1, RLENGTH-1)+0 } /^ *Summary \[[^]]*\] [0-9]+ tests? run: [0-9]+ passed/{ n=$0; sub(/^.* tests? run: /, "", n); p+=n+0 } /^=* *[0-9]+ passed( in |, [0-9]+ (skipped|deselected|warnings?|xfailed|xpassed))/ && !/failed|error/{ n=$0; sub(/^=* */, "", n); p+=n+0 } /^ *[0-9]+ passed \([0-9.]+(ms|s|m|h)\) *$/{ n=$0; sub(/^ */, "", n); pw+=n+0 } /^ *[0-9]+ (failed|flaky|interrupted)( |$)/{ pwbad=1 } /(^|[^0-9])[0-9]+\/[0-9]+ [a-z]+ passed/ && !/FAIL|NO-DATA|SKIP|UNHEALTHY|failed/{ if (match($0, /[0-9]+\/[0-9]+ [a-z]+ passed/)) { split(substr($0, RSTART, RLENGTH), a, /[\/ ]/); if (a[1] == a[2] && a[1] > 0) p+=a[1] } } /checks=[0-9]+ failed=0([^0-9]|$)/ && !/FAIL|NO-DATA|SKIP|UNHEALTHY/{ if (match($0, /checks=[0-9]+/)) { n=substr($0, RSTART+7, RLENGTH-7)+0; if (n > 0) p+=n } } END{ if (!pwbad) p+=pw; print "@@T " F " " p+0}' "$f"
  awk -v F="$f" 'function an(l,  k, n) { gsub(/\033\[[0-9;]*[A-Za-z]/, "", l)
      if (l ~ /^ *Running [^(]+ \(/) { k=l; sub(/^ *Running /, "", k); sub(/ \(.*$/, "", k); gsub(/ /, "_", k); cur=k; ks[k]=1; return }
      if (l ~ /^(check-bin-target-tests|check-vector-security-suites): nothing in scope/) { nis=1; return }   # build-train optimiser 12 Dec (Captain: narrow tests): the explicit empty-scope line of a narrow gate
      if (l ~ /^RED-SHOWN$/) { rsh=1; return }   # XO 2 Dec (#85425): the red-once proof line of the step, exact
      if (l ~ /^MUTANT-KILLED M[0-9]+ rc=[1-9][0-9]* \([1-9][0-9]*\/[1-9][0-9]* killers red\)$/) { mk=l; sub(/^.*\(/, "", mk); sub(/ killers red\)$/, "", mk); split(mk, mka, "/"); if (mka[1] == mka[2]) rsh=1; return }   # L9 13 Dec MUTK (L7 #86319): the exact killed-mutant line of a step, ALL killers red (k/k), counts as its red-once proof; still needs a FAILED. 0 passed; N failed line (rf)
      if (l ~ /test result: FAILED\. 0 passed; [0-9]+ failed/) { n=l; sub(/^.*test result: FAILED\. 0 passed; /, "", n); rf+=n+0 }
      if (l ~ /test result: [A-Za-z]+\. [0-9]+ passed/) { n=l; sub(/^.*test result: [A-Za-z]+\. /, "", n); n=n+0; c[cur]+=n; ks[cur]=1; tot+=n; return }   # also a step that echoes its own summary (PROBE ... test result: ok. 1 passed)
      if (l ~ /^test [^ ]+ \.\.\. ok$/) { c[cur]++; ks[cur]=1; tot++; return }
      if (l ~ /^==> bin-target tests: [0-9]+ passed, 0 failed/) { n=l; sub(/^==> bin-target tests: /, "", n); n=n+0; tot+=n; return }   # L6 2 Dec (#85241, L9): check-bin-target-tests prints its own total, not the cargo lines
      if (l ~ /^ +[A-Za-z0-9_]+ +ok +passed=[0-9]+ failed=0( |$)/) { n=l; sub(/^.* passed=/, "", n); n=n+0; tot+=n; return }   # L6 2 Dec (#85216, L9): check-vector-security-suites prints its own per-suite rows
      if (l ~ /^ *Summary \[[^]]*\] [0-9]+ tests? run: [0-9]+ passed/) { n=l; sub(/^.* tests? run: /, "", n); n=n+0; nx+=n; tot+=n; return }
      if (l ~ /^ *PASS \[/) { nx++; tot++ } }
    function rst(  k) { for (k in c) delete c[k]; for (k in ks) delete ks[k]; cur="?"; tot=0; nx=0; raw=""; rsh=0; rf=0; nis=0 }
    function out(lab,  k, o) { o="@@V " F " " lab " tot=" tot " nx=" nx " rs=" (rsh ? rf : 0) " nis=" nis; for (k in ks) o=o " " k "=" (c[k]+0); print o }
    BEGIN{ rst() } /^== rc=[0-9]+ /{ if (raw != "") { r=raw; rst(); while ((getline l < r) > 0) an(l); close(r) } out($3); rst(); next }
    { if (match($0, /RAW=\/[^ ;]+/)) { rp=substr($0, RSTART+4, RLENGTH-4); if ((getline rpl < rp) >= 0) { close(rp); raw=rp } }; an($0) }' "$f"
  awk -v F="$f" 'function an(l,  n) { gsub(/\033\[[0-9;]*[A-Za-z]/, "", l); sub(/\r$/, "", l)
      if (l ~ /^RCC-CONTEXTS-SHIPPED fetched=[^ ]+ \[/) { if (!(l in ss)) { ss[l]=1; sh++; if (ok == 0) pre++; j=substr(l, index(l, "[") + 1); c=gsub(/"/, "", j); sn=(c %% 2 ? -2 : c / 2) } return }
      if (l ~ /^OK: all [0-9]+ required context\(s\) are produced/ && !(l in so)) { so[l]=1; n=l; sub(/^OK: all /, "", n); n=n+0; ok++; on=n } }
    function rst(  k) { for (k in ss) delete ss[k]; for (k in so) delete so[k]; sh=0; pre=0; ok=0; on=0; sn=-1; raw="" }
    BEGIN{ rst() } /^== rc=[0-9]+ /{ if (raw != "") { r=raw; rst(); while ((getline l < r) > 0) an(l); close(r) } if (sh || ok) print "@@RC " F " " $3 " shipped=" sh " shipped_before_ok=" pre " ok=" ok " n=" on " sn=" sn; rst(); next }
    { if (match($0, /RAW=\/[^ ;]+/)) { rp=substr($0, RSTART+4, RLENGTH-4); if ((getline rpl < rp) >= 0) { close(rp); raw=rp } }; an($0) }' "$f"   # XO 6 Dec rcc per-gate credit: per step, the launcher's RCC-CONTEXTS-SHIPPED line(s) and the gate's "OK: all N required context(s) are produced" line(s), each DISTINCT line counted once (review HIGH-1: a gate-row step prints its output twice, tail + grep -A6), and sn = the shipped list's entry count
  awk -v F="$f" 'function an(l) { gsub(/\033\[[0-9;]*[A-Za-z]/, "", l); sub(/\r$/, "", l); sub(/^ +/, "", l)
      if (l ~ /^current digests: prompt=[0-9a-f]+ tools=[0-9a-f]+ cases=[0-9a-f]+ requests=[0-9a-f]+ \(n=[0-9]+\)$/ && !(l in sd)) { sd[l]=1; nd++; last=l } }
    function rst(  k) { for (k in sd) delete sd[k]; nd=0; last=""; raw="" }
    BEGIN{ rst() } /^== rc=[0-9]+ /{ if (raw != "") { r=raw; rst(); while ((getline l < r) > 0) an(l); close(r) } if (nd) print "@@RD " F " " $3 " nd=" nd " " last; rst(); next }
    { if (match($0, /RAW=\/[^ ;]+/)) { rp=substr($0, RSTART+4, RLENGTH-4); if ((getline rpl < rp) >= 0) { close(rp); raw=rp } }; an($0) }' "$f"   # XO 6 Dec routing-eval target-branch evidence: per step, the gate's own "current digests:" line(s) (distinct count + the last)
  awk -v F="$f" 'function an(l) { gsub(/\033\[[0-9;]*[A-Za-z]/, "", l); sub(/\r$/, "", l); sub(/^ +/, "", l)
      if (l ~ /^base digests at [0-9a-f]+: prompt=[0-9a-f]+ tools=[0-9a-f]+ cases=[0-9a-f]+ requests=[0-9a-f]+ \(n=[0-9]+\)$/ && !(l in sd)) { sd[l]=1; nd++; last=l } }
    function rst(  k) { for (k in sd) delete sd[k]; nd=0; last=""; raw="" }
    BEGIN{ rst() } /^== rc=[0-9]+ /{ if (raw != "") { r=raw; rst(); while ((getline l < r) > 0) an(l); close(r) } if (nd) print "@@RB " F " " $3 " nd=" nd " " last; rst(); next }
    { if (match($0, /RAW=\/[^ ;]+/)) { rp=substr($0, RSTART+4, RLENGTH-4); if ((getline rpl < rp) >= 0) { close(rp); raw=rp } }; an($0) }' "$f"   # Captain GO 23 Dec (routing-eval own diff): per step, the T:routing-eval-base-digests step's "base digests at <merge-base>:" line(s) (distinct count + the last)
  awk -v F="$f" 'NR==FNR { if ($0 ~ /^== rc=/) p1++; else if ($0 ~ /^GATE-CMD T:[^ ]+ [^ ]+/) { g=$0; sub(/^GATE-CMD /, "", g); split(g, ga, " "); gx[p1 SUBSEP ga[2]]=gx[p1 SUBSEP ga[2]] "\001" g; if (ga[1] ~ /\+self-test$/ && (g == ga[1] " " ga[2] " --self-test" || g == ga[1] " " ga[2] " --selftest" || g == ga[1] " " ga[2] " self-test" || g == ga[1] " " ga[2] " selftest")) stc[p1 SUBSEP ga[2]]=1 }; next } /GATEEV-VERDICT script=/{ l=$0; sub(/^.*GATEEV-VERDICT /, "", l); sc=l; sub(/^script=/, "", sc); sub(/ .*$/, "", sc); s0=sc; if ((p2 SUBSEP s0) in stc) { sc=s0 "+--self-test"; sub(/^script=[^ ]+/, "script=" sc, l) }; if (!(l in seen)) { seen[l]=1; print "@@G " F " " l; print "@@GF " F " " sc " " prev; lz=prev; if (lz ~ /^\[test-lane\] lane [0-9]+ torn down /) { sub(/^\[test-lane\] lane /, "", lz); sub(/ .*$/, "", lz); if (prev == "[test-lane] lane " lz " torn down (dropped sample_project_test_l" lz ", flushed redis db " lz ")") print "@@GL " F " " sc " " prv2 }; vq=0; for (k=0; k<rn && k<30; k++) if (rg[k] !~ /^test [^ ]+ \.\.\. ok$/ && tolower(rg[k]) ~ /skip|partial|not-run|not run|(^|[^0-9])0 tests|running 0([^0-9]|$)|executed=0([^0-9]|$)|executed_tests=0([^0-9]|$)|no-op|nothing to|verdict=fail|verdict=partial/) vq++; print "@@GV " F " " sc " vac=" vq " tail=" tb " rn=" rn; for (k in ct) print "@@GC " F " " sc " " k; n=split(gx[p2 SUBSEP s0], gl, "\001"); for (i=2; i<=n; i++) print "@@GX " F " " sc " " gl[i]; for (i=0; i<ngb; i++) print "@@GB " F " " sc " " gb[i] }; ngb=0; next } /^== rc=/{ for (k in ct) delete ct[k]; p2++; tb=0; rn=0; ngb=0 } /^-- tail$/{ tb=1; rn=0 } /^GATE-CMD T:[^ ]+ [^ ]+/{ next } /^ *CANNOT-TELL(: |.+ [0-9]+ workspace\(s\) ran a test)/{ c=$0; sub(/^ +/, "", c); ct[c]=1 } /^ *test [^ ]+ \.\.\. CANNOT-TELL: /{ c=$0; sub(/^.* \.\.\. CANNOT-TELL: /, "CANNOT-TELL: ", c); ct[c]=1 } /^GATEEV-BAD /{ b=$0; sub(/^GATEEV-BAD /, "", b); gb[ngb++]=b; next } /^GATEEV-STRICT script=/{ g=$0; sub(/^.*GATEEV-STRICT /, "", g); s2=g; sub(/^script=/, "", s2); sub(/ .*$/, "", s2); if ((p2 SUBSEP s2) in stc) sub(/^script=[^ ]+/, "script=" s2 "+--self-test", g); print "@@GS " F " " g; next } !/^GATEEV-BAD / && !/^check-tests-lane: restored [^ ]+ \(a test rewrote this tracked file during the run\)$/ && !/^KEEP-TMP dir=[^ ]+ kept=[0-9]+ rc=[0-9]+$/{ prv2=prev; prev=$0; if (tb && $0 != "-- tail") { rg[rn %% 30]=$0; rn++ } }' "$f" "$f"   # XO 2 Dec gate-row evidence rule (L6 2 Dec: also the inline 'test X ... CANNOT-TELL: ' form, normalised); @@GF = the step's final output line (exact success map; XO 3 Dec, #85291: check-tests-lane.sh's trailing 'restored <path> (a test rewrote this tracked file during the run)' lines are skipped, CHANGES #385; XO 4 Dec GO (#85194): a keep-tmp row's trailing 'KEEP-TMP dir=<d> kept=<n> rc=<n>' bookkeeping line is skipped too); @@GC = its CANNOT-TELL: lines (route B)
  # L9 27 Dec PIN3: "@@PL <log> <script> n=<different L6-GITLEAKS-BIN / L6-CLOUD-CLI lines of the step> ok=<1: the whole pinned line stands before that step's PASS line>"
  awk -v F="$f" -v A="L6-GITLEAKS-BIN path=/home/builduser/bin/gitleaks version=8.30.1 sha256=0000000000000000000000000000000000000000000000000000000000000000 match" -v B="L6-CLOUD-CLI folder=/home/builduser/opt/cloud-cli-aws2.31.35-az2.90.0 sha256=0000000000000000000000000000000000000000000000000000000000000000 match" '/^L6-(GITLEAKS-BIN|CLOUD-CLI)/{ if (!($0 in s)) { s[$0]=1; n++ } h=$0; next }
    /^SECRETS-GATE-TEST VERDICT=PASS /{ if (h == A) oa=1 } /^deploy-lane-refusal-test \((cfn|azure)\): PASS$/{ if (h == B) ob=1 } /^GATEEV-VERDICT script=/{ g=$2; sub(/^script=/, "", g) }
    /^== rc=[0-9]+ /{ if (g == "scripts/test-secrets-gate.sh") print "@@PL " F " " g " n=" n+0 " ok=" oa+0; else if (g ~ /^deploy\/(cloudformation|azure)\/tests\/deploy-lane-refusal-test\.sh$/) print "@@PL " F " " g " n=" n+0 " ok=" ob+0; for (k in s) delete s[k]; n=0; h=""; oa=0; ob=0; g="" }' "$f"
  # L9 27 Dec DLR: "@@RL <log> <script> n=<kept logs of this run> rl=<fewest distinct REAL CLI ok lines>". The row shows a 30-line tail, so the
  # count comes from the whole kept output. GATE-LOG-KEPT names no row number and both scripts share one label: a kept log counts
  # only when it ends on this script its own PASS line and holds as many ok lines as the verdict line says (a run without the real program holds fewer).
  grep -hoE '^GATEEV-VERDICT script=deploy/(azure|cloudformation)/tests/deploy-lane-refusal-test\.sh rc=0 src=repo checks=[0-9]+ ' "$f" | sort -u | while read -r _ dls _ _ dlc; do
    dls=${dls#script=}; dlc=${dlc#checks=}; case "$dls" in deploy/azure/*) dlw=azure;; *) dlw=cfn;; esac; dln=0; dlm=-1
    dlp=$(grep -hE '^GATE-LOG-KEPT [^ ]+-deploy-lane-refusal-test( STEPSECS=[0-9]+)?$' "$f" | cut -d' ' -f2 | sort -u)
    # case (f), 27 Dec: the name is tag + head + test + clock time, so an older run of the same head can stand under it. Written inside this
    # very run only: not before its end minus its seconds, not after its end (REMOTE-RUN END utc= secs=; without that line nothing counts).
    dle=$(grep -hE '^REMOTE-RUN END rc=[0-9]+ secs=[0-9]+ utc=[0-9TZ:-]+ ' "$f" | tail -n 1); dls1=${dle#* secs=}; dls1=${dls1%%%% *}; dlu=${dle#* utc=}; dlu=${dlu%%%% *}; dlu=$(date -u -d "$dlu" +%%s 2>/dev/null)
    [ -n "$dle" ] && [ -n "$dlu" ] && [ -n "$dlp" ] && [ "$(printf '%%s\n' "$dlp" | grep -c .)" = 1 ] && for dlf in "$dlp"-[0-9][0-9][0-9][0-9][0-9][0-9].log; do
      dlt=$(stat -c %%Y "$dlf" 2>/dev/null) && [ "$dlt" -ge $((dlu-dls1-1)) ] && [ "$dlt" -le $((dlu+1)) ] || continue
      [ -r "$dlf" ] && [ "$(tail -n 1 "$dlf")" = "deploy-lane-refusal-test ($dlw): PASS" ] && [ "$(grep -cE '^[[:space:]]*(ok|PASS)[[:space:]]' "$dlf")" = "$dlc" ] || continue
      dlk=$(grep -E '^  ok   REAL CLI: ' "$dlf" | sort -u | grep -c .); dln=$((dln+1)); { [ "$dlm" = -1 ] || [ "$dlk" -lt "$dlm" ]; } && dlm=$dlk; done
    echo "@@RL $f $dls n=$dln rl=$dlm"; done
  awk -v F="$f" 'function an(l,  b, n, k, g, gs, q, r2, m, i, a) { gsub(/\033\[[0-9;]*[A-Za-z]/, "", l)
      if (l ~ /^ *Doc-tests /) { cur=""; fcur=""; return }
      if (l ~ /^=== fold stem [A-Za-z0-9_]+ [A-Za-z0-9_]+ ===$/) { split(l, fa, " "); if (fst != "") fpois=1; fst=fa[4]; fpg=fa[5]; cur=""; fcur=""; return }   # L9 12 Dec FOLD (api test fold): the stem the next Running run belongs to
      if (l ~ /^ *Running [^(]*\(.*\/deps\/[^)]+\)/) { b=l; sub(/^.*\/deps\//, "", b); sub(/\).*$/, "", b); sub(/-[0-9a-f]+$/, "", b); cur=b; fcur=""; if (fst != "") { if (b == fpg && !fpois) fcur=fst; fst="" } return }
      if (l ~ /^test result: (ok|FAILED)\. [0-9]+ passed/) { n=l; sub(/^test result: [A-Za-z]+\. /, "", n); n=n+0; if (n > 0 && cur != "") { ub[cur]+=n; if (fcur != "") ub["FOLD:" fcur]+=n } return }
      if (l ~ /^ *PASS \[ *[0-9.]+s\] /) { k=l; sub(/^ *PASS \[ *[0-9.]+s\] /, "", k); sub(/^\( *[0-9]+\/ *[0-9]+\) /, "", k); t=k; sub(/ .*$/, "", k); ub["NX:" k]++; g=nxs(k, t); if (g != "") nxp[g]++; return }
      if (l ~ /^ *(TRY [0-9]+ )?[A-Z][A-Z-]* +\[ *[0-9.]+s\] / && l !~ /^ *SKIP /) { k=l; sub(/^ *(TRY [0-9]+ )?[A-Z][A-Z-]* +\[ *[0-9.]+s\] /, "", k); sub(/^\( *[0-9]+\/ *[0-9]+\) /, "", k); t=k; sub(/ .*$/, "", k); g=nxs(k, t); if (g != "") nxf[g]=1; return }   # L9 14 Dec NXFOLD: any other nextest status (FAIL, TRY n ..., SIGSEGV, TIMEOUT, LEAK...) of a fold test voids its stem
      if (l ~ /^ +[A-Za-z0-9_]+ +ok +passed=[1-9][0-9]* failed=0( |$)/) { split(l, a, " "); n=a[3]; sub(/^passed=/, "", n); ub[a[1]]+=n+0; return }
      if (l ~ /^RESULT [^ ]+ rc=[0-9]+ passed=[1-9]/) { split(l, a, " "); n=a[4]; sub(/^passed=/, "", n); ub[a[2]]+=n+0; return }
      if (l ~ /^FULL-SURFACE VERDICT=/ && l ~ / groups=/) { g=l; sub(/^.* groups=/, "", g); sub(/ .*$/, "", g); m=split(g, gs, ";"); for (i=1; i<=m; i++) { if (split(gs[i], q, ":") == 2 && split(q[2], r2, "/") == 2 && r2[1]+0 > 0) ub["CR:" q[1]]+=r2[1]+0 } return }
      if (l ~ /^Ran [0-9]+ tests? in /) { if (l in pys) { pyn=0; return }; pys[l]=1; n=l; sub(/^Ran /, "", n); pyn=n+0; return }   # L6 2 Dec (XO): a step prints its output twice (cat + tail): count each run once

      if (l ~ /^OK( \(|$)/ && pyn > 0) { ub["PY"]+=pyn; pyn=0; return }
      if (l ~ /^FAILED \(/) { pyn=0; return }
      if (l ~ /^=+ [0-9]+ passed/ && l !~ /failed|error/) { if (l in pys) return; pys[l]=1; n=l; sub(/^=+ /, "", n); if (n+0 > 0) ub["PY"]+=n+0; return }
      if (l ~ /^CHAT-TESTS VERDICT=PASS .* passed=[1-9][0-9]* failed=0/) { n=l; sub(/^.* passed=/, "", n); ub["FLCHAT"]+=n+0; return }
      if (l ~ /^MOCK-ROW: PASS$/) { ub["MOCK"]++; return }   # L6 2 Dec: L1 chat-mock row (node --check, asset refs, chromium load or drive.js)
      if (l ~ /All tests passed!/) { ub["FL"]++; return } }
    function nxs(k, t,  s) { if (k !~ /^sample_project-api::api_([0-9]+|(cluster|tli)_[0-9]+|frontend|harness|hooks|topology)$/) return ""; sub(/^[^ ]+ /, "", t); sub(/ .*$/, "", t); if (!match(t, /^[A-Za-z0-9_]+::/)) return ""; s=substr(t, 1, RLENGTH-2); return (s ~ /^api_([0-9]+|(cluster|tli)_[0-9]+|frontend|harness|hooks|topology)$/) ? "" : s }   # L9 14 Dec NXTLI (.61, XO 15:3x AEDT): a fold program is ONLY a groups.tsv target shape (api_NN, api_tli_N, api_cluster_N, api_frontend, api_harness, api_hooks, api_topology on main 14 Dec); any other name (api_tlix, api_cluster_) is no fold program and a new prefix fails closed until listed here and in FOLD_PROG_RE. L9 14 Dec NXFOLD (L6 nextest recipe; observer conditions; FOLD:<stem> only says the tests of that file RAN: the step must still be green by its rc, so a row killed part-way is never credited as passed): a nextest id "sample_project-api::api_NN <stem>::<test>" of a fold program (FOLD_PROG_RE) names its file stem (one #[path] mod <stem> per file)
    function out(lab,  k) { for (k in nxp) if (!(k in nxf)) { ub["FOLD:" k]+=nxp[k]; ub["NXFOLD:" k]+=nxp[k] }; for (k in nxp) delete nxp[k]; for (k in nxf) delete nxf[k]; for (k in ub) print "@@UB " F " " lab " " k " " ub[k]; for (k in ub) delete ub[k]; for (k in pys) delete pys[k]; cur=""; pyn=0; raw=""; fst=""; fpg=""; fcur=""; fpois=0 }
    BEGIN { cur=""; pyn=0; raw="" }
    function ucf(  t, lb, seg, ps, u, pp) { t=hb; while (match(t, /case T:[^ ]+ in /)) { lb=substr(t, RSTART+5, RLENGTH-9); seg=substr(t, 1, RSTART-1); t=substr(t, RSTART+RLENGTH); ps=""; u=seg; while (match(u, /(tools|packages)\/[A-Za-z0-9_.-]+|keyservice\/((cli|admin)([\/ )&;]|$)|Cargo\.toml|crates\/[A-Za-z0-9_.-]+)|(chat|frontend|backend)([\/ )&;]|$)/)) { pp=substr(u, RSTART, RLENGTH); sub(/[ )&;]$/, "/", pp); if (pp ~ /^(chat|frontend|backend)$/) pp=pp "/"; ps=ps " " pp; u=substr(u, RSTART+RLENGTH) } if (seg ~ /(^|[ (;&\/])keyservice([ )&;]|$)/) ps=ps " keyservice/"; print "@@UC " F " " lb ps } hb=""; ucd=1 }
    !ucd && /^== rc=[0-9]+ / { ucf() }
    !ucd { hb=hb " " $0 }
    END { if (!ucd) ucf() }
    /^== rc=[0-9]+ / { if (raw != "") { r=raw; while ((getline x < r) > 0) an(x); close(r) } out($3); next }
    { if (match($0, /RAW=\/[^ ;]+/)) { rp=substr($0, RSTART+4, RLENGTH-4); if ((getline rpl < rp) >= 0) { close(rp); raw=rp } }; an($0) }' "$f"
  awk -v F="$f" '/^== rc=[0-9]+ /{ exit } { hb=hb " " $0; hs=hs "\036" $0 } END { t=hb; tb=1; acc=""; while (match(t, /case T:[^ ]+ in /)) { lb=substr(t, RSTART+5, RLENGTH-9); seg=substr(t, 1, RSTART-1); sb=tb; tb=tb+RSTART+RLENGTH-1; t=substr(t, RSTART+RLENGTH); acc=acc seg; n=0; c=""; w=0; u=seg; ub=sb
      while (match(u, /cargo clippy/)) { pre=substr(u, 1, RSTART-1); rest=substr(u, RSTART); ra=ub+RSTART-1; ub=ub+RSTART+11; u=substr(u, RSTART+12); n++; s=index(rest, ";"); x=(s ? substr(rest, 1, s-1) : rest); aft=(s ? substr(rest, s+1) : ""); w=1
        pw=((pre ~ /(; |&& |then |do )$/) ? 1 : ((pre ~ /(; |&& |then |do )\( $/) ? 2 : 0)); if (!pw) w=0; gsub(/ [0-9]*>&[0-9]+/, "", x); gsub(/ [0-9]*>>? *[^ ;|&<>]+/, "", x); sub(/ && echo [A-Za-z0-9_.:=-]+( [A-Za-z0-9_.:=-]+)* *$/, "", x); if (pw == 2) { if (x ~ /^[^()]* \)$/ && !index(substr(hs, ra - 2, 2 + (s ? s - 1 : length(rest))), "\036")) sub(/ \)$/, "", x); else w=0 } if (x ~ /[|&<>`]/ || aft !~ /^ *r=\$\?/) w=0; c=x }
      k=acc; sub(/cd backend;/, "", k); if (n) print "@@CL " F " " lb " " n " " ((k ~ /(^|[^A-Za-z0-9_.\/-])(cd|pushd)([ \t";]|$)/) ? 1 : 0) " " w " " c } }' "$f"   # L9 6 Dec (L3 report #85887; GO pending): a clippy call may also be the ONLY command of a subshell "( cargo clippy ... ) > f 2>&1; r=$?" opened right after ; && then do (its rc is clippy's), with no line break anywhere from "(" to the ";" after ")" (observer 17:29; hs = the header joined with \036, same offsets as hb). XO 5 Dec clippy rule: each step's cargo clippy call(s) from the row's own launch header; w=1 only when the call sits at a command position and its rc is the step's (redirections only, then "; r=$?"); cd=1 when any cd/pushd other than the launcher's first "cd backend;" precedes it
  awk -v F="$f" 'function an(l) { gsub(/\r/, "", l); if (l ~ /^SYNC-MIGRATION-ORDER SCRIPT blob=[0-9a-f]+$/) { b=l; sub(/^SYNC-MIGRATION-ORDER SCRIPT blob=/, "", b) } else if (l ~ /^SYNC-MIGRATION-ORDER VERDICT=/) v=l; else if (l ~ /^DATA-CHANGING: /) dcl=l; else if (l ~ /^\[[A-Za-z0-9_-]+\] /) { if (!(l in sst)) { sst[l]=1; nst++; if (l ~ /^\[[A-Za-z0-9_-]+\] [A-Za-z-]+: the sync head.s migrations do not apply on top of the tip/) a2s++ } } else if (match(l, /migration [0-9]+ was previously applied but has been modified/)) { mv=substr(l, RSTART+10); sub(/ .*/, "", mv); if (!(mv in smv)) { smv[mv]=1; mods=mods (mods == "" ? "" : ",") mv } } }
    /^== rc=[0-9]+ / { if (raw != "") { r=raw; while ((getline x < r) > 0) an(x); close(r) } if (v != "") { if (dcl != "") print "@@SMOD " F " " $3 " " dcl; print "@@SMO " F " " $2 " " $3 " blob=" (b == "" ? "-" : b) " " v; print "@@SMOX " F " " $3 " nst=" (nst+0) " a2=" (a2s+0) " mods=" (mods == "" ? "-" : mods) }; v=""; b=""; dcl=""; raw=""; delete sst; delete smv; nst=0; a2s=0; mods=""; next }
    { if (match($0, /RAW=\/[^ ;]+/)) { rp=substr($0, RSTART+4, RLENGTH-4); if ((getline rpl < rp) >= 0) { close(rp); raw=rp } }; an($0) }' "$f"   # XO 6 Dec SMO layer: L3's sync migration-order verdict + script blob, per step
  awk -v F="$f" '/^== rc=[0-9]+ / || /^LOAD-START / || /^-- tail$/{ exit } { hb=hb " " $0 } END { t=hb; gsub(/[ \t]+/, " ", t); s=t; xf=(t ~ /export -f|declare -[a-z]*f[a-z]*x|declare -[a-z]*x[a-z]*f/)
      gsub(/unset( [A-Za-z_][A-Za-z0-9_]*)+ *;/, " ", t); gsub(/(^|[ ;(])SAMPLECI_TEST_PG_HOST=(127\.0\.0\.(2|12)|\$\{L6_PG_HOST:-127\.0\.0\.12\})([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])NOSTROMO_CARGO_LOCK=(\$l6T\.buildlock|\/home\/builder\/locks\/cargo-[0-9a-z]+\.lock)([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])RUSTC_WRAPPER=\/home\/builder\/locks\/rustc-sem\.sh([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])CARGO_INCREMENTAL=0([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])CARGO_PROFILE_(DEV|TEST)_DEBUG=0([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])CARGO_PROFILE_(DEV|TEST)_STRIP=symbols([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])RUST_TEST_THREADS=1([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])SAMPLECI_TEST_LANES=10-33([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])SAMPLECI_TEST_LANE_WAIT=1800([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])L6_RAMPG_OFF=1([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])PUB_CACHE=\/var\/tmp\/builder-check-chat-tests-pub-cache([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])l6T=\$\{CARGO_TARGET_DIR:-\}([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])\[ "\$SAMPLECI_TEST_PG_HOST" = 127\.0\.0\.12 \]([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])BUILD-LOCK-FILE=\$NOSTROMO_CARGO_LOCK([ ;)]|$)/, " ", t);gsub(/(^|[ ;(])SAMPLECI_TEST_PG_HOST=(127\.0\.0\.(2|12)|\$\{L6_PG_HOST:-127\.0\.0\.12\})([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])NOSTROMO_CARGO_LOCK=(\$l6T\.buildlock|\/home\/builder\/locks\/cargo-[0-9a-z]+\.lock)([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])RUSTC_WRAPPER=\/home\/builder\/locks\/rustc-sem\.sh([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])CARGO_INCREMENTAL=0([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])CARGO_PROFILE_(DEV|TEST)_DEBUG=0([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])CARGO_PROFILE_(DEV|TEST)_STRIP=symbols([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])RUST_TEST_THREADS=1([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])SAMPLECI_TEST_LANES=10-33([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])SAMPLECI_TEST_LANE_WAIT=1800([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])L6_RAMPG_OFF=1([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])PUB_CACHE=\/var\/tmp\/builder-check-chat-tests-pub-cache([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])l6T=\$\{CARGO_TARGET_DIR:-\}([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])\[ "\$SAMPLECI_TEST_PG_HOST" = 127\.0\.0\.12 \]([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])BUILD-LOCK-FILE=\$NOSTROMO_CARGO_LOCK([ ;)]|$)/, " ", t);gsub(/(^|[ ;(])SAMPLECI_TEST_PG_HOST=(127\.0\.0\.(2|12)|\$\{L6_PG_HOST:-127\.0\.0\.12\})([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])NOSTROMO_CARGO_LOCK=(\$l6T\.buildlock|\/home\/builder\/locks\/cargo-[0-9a-z]+\.lock)([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])RUSTC_WRAPPER=\/home\/builder\/locks\/rustc-sem\.sh([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])CARGO_INCREMENTAL=0([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])CARGO_PROFILE_(DEV|TEST)_DEBUG=0([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])CARGO_PROFILE_(DEV|TEST)_STRIP=symbols([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])RUST_TEST_THREADS=1([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])SAMPLECI_TEST_LANES=10-33([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])SAMPLECI_TEST_LANE_WAIT=1800([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])L6_RAMPG_OFF=1([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])PUB_CACHE=\/var\/tmp\/builder-check-chat-tests-pub-cache([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])l6T=\$\{CARGO_TARGET_DIR:-\}([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])\[ "\$SAMPLECI_TEST_PG_HOST" = 127\.0\.0\.12 \]([ ;)]|$)/, " ", t); gsub(/(^|[ ;(])BUILD-LOCK-FILE=\$NOSTROMO_CARGO_LOCK([ ;)]|$)/, " ", t);
      gsub(/ PATH=\/home\/builder\/bin:\/usr\/local\/sbin:\/usr\/local\/bin:\/usr\/sbin:\/usr\/bin:\/sbin:\/bin bash \.\.\/scripts\/test-secrets-gate\.sh > \$o 2>&1; r=\$\?; /, " ", t)
      gsub(/ PATH=\/usr\/local\/sbin:\/usr\/local\/bin:\/usr\/sbin:\/usr\/bin:\/sbin:\/bin:\/home\/builder\/opt\/cloud-cli-aws2\.31\.35-az2\.90\.0\/bin bash \.\.\/deploy\/cloudformation\/tests\/deploy-lane-refusal-test\.sh > \$o 2>&1; r=\$\?; /, " ", t)
      gsub(/ PATH=\/usr\/local\/sbin:\/usr\/local\/bin:\/usr\/sbin:\/usr\/bin:\/sbin:\/bin:\/home\/builder\/opt\/cloud-cli-aws2\.31\.35-az2\.90\.0\/bin bash \.\.\/deploy\/azure\/tests\/deploy-lane-refusal-test\.sh > \$o 2>&1; r=\$\?; /, " ", t)   # L9 27 Dec PIN3: the three pinned commands name PATH themselves (GATE_CMD_V2); PATH= anywhere else in the header still refuses
      n=split(t, ws, /[^A-Za-z0-9_]+/); o=(xf ? " BASH_FUNC_EXPORTED" : ""); for (i=1; i<=n; i++) if (ws[i] ~ /^[A-Z_][A-Z0-9_]*$/ && !(ws[i] in w)) { w[ws[i]]=1; o=o " " ws[i] }; print "@@GW " F o
      m=" > $o 2>&1; r=$?; cat $o; G="; while ((i=index(s, "o=$(mktemp); ")) > 0) { s=substr(s, i+13); j=index(s, m); if (!j) continue; inv=substr(s, 1, j-1); if (inv ~ /^echo GATE-(CMD |ENV=)/) continue; g=substr(s, j+length(m)); sub(/;.*$/, "", g); print "@@GI " F " " g " " inv } }' "$f"   # observer 12:07 (gate-map v3): the row header's upper-case words (launcher standard text and unset statements stripped) + each gate step's own command
  awk -v F="$f" 'BEGIN { q=sprintf("%%c", 39); P0="l6m=0; l6a(){"; C="l6m=0; l6a(){ local m s; m=$(awk " q "\"" q "\"" q "/^MemAvailable:/{print int($2/1048576)}" q "\"" q "\"" q " ${L6_MEMINFO:-/proc/meminfo} 2>/dev/null); [ -n \"$m\" ] || return 0; s=${L6_SHMFREE_G:-$(df --output=avail -BG /dev/shm 2>/dev/null | tail -n 1 | tr -dc 0-9)}; s=${s:-0}; [ \"$s\" -gt ${L6_SHM_RESERVE_G:-32} ] && s=${L6_SHM_RESERVE_G:-32}; echo $((m - s)); }; while [ \"$(l6a)\" -lt ${L6_MEM_FLOOR_G:-20} ] 2>/dev/null && [ $l6m -lt ${L6_MEM_CAP:-1800} ]; do sleep ${L6_MEM_SLEEP:-15}; l6m=$((l6m+${L6_MEM_SLEEP:-15})); done; if [ $l6m -ge ${L6_MEM_CAP:-1800} ] && [ \"$(l6a)\" -lt ${L6_MEM_FLOOR_G:-20} ] 2>/dev/null; then echo \"MEM-WAIT-CAP ${l6m}s avail=$(l6a)G floor=${L6_MEM_FLOOR_G:-20}G: proceeding\"; elif [ $l6m -gt 0 ]; then echo \"MEM-WAIT ${l6m}s avail=$(l6a)G floor=${L6_MEM_FLOOR_G:-20}G\"; fi; (cd .. && bash scripts/build-lakekeeper.sh --arch x86_64 && bash scripts/check-lakekeeper-fips-binary.sh dist/lakekeeper-bin-x86_64) > /tmp/l6o.$$ 2>&1; r=$? grep -E " q "\"" q "\"" q "^RAMPG-CAP" q "\"" q "\"" q " /tmp/l6o.$$; grep -E " q "\"" q "\"" q "^ *Running |^ *Doc-tests |^test result" q "\"" q "\"" q " /tmp/l6o.$$; case T:lk-build in T:*) echo " q "\"" q "\"" q "-- tail" q "\"" q "\"" q "; tail -n 40 /tmp/l6o.$$;; esac; grep -E -A4 " q "\"" q "\"" q "^---- |FAILED|panicked|^error|test-lane\\] ERROR|left:|right:|^warning|^ *--> |^ *Running |^ *Doc-tests |^test result|panicked|FAILED|^warning|^error|^ *--> |^E2E-|passed|failed" q "\"" q "\"" q " /tmp/l6o.$$ | head -n 400; rm -f /tmp/l6o.$$; echo \"== rc=$r T:lk-build\""; C2="l6m=0; l6a(){ local m s; m=$(awk " q "\"" q "\"" q "/^MemAvailable:/{print int($2/1048576)}" q "\"" q "\"" q " ${L6_MEMINFO:-/proc/meminfo} 2>/dev/null); [ -n \"$m\" ] || return 0; s=${L6_SHMFREE_G:-$(df --output=avail -BG /dev/shm 2>/dev/null | tail -n 1 | tr -dc 0-9)}; s=${s:-0}; [ \"$s\" -gt ${L6_SHM_RESERVE_G:-32} ] && s=${L6_SHM_RESERVE_G:-32}; echo $((m - s)); }; while [ \"$(l6a)\" -lt ${L6_MEM_FLOOR_G:-20} ] 2>/dev/null && [ $l6m -lt ${L6_MEM_CAP:-1800} ]; do sleep ${L6_MEM_SLEEP:-15}; l6m=$((l6m+${L6_MEM_SLEEP:-15})); done; if [ $l6m -ge ${L6_MEM_CAP:-1800} ] && [ \"$(l6a)\" -lt ${L6_MEM_FLOOR_G:-20} ] 2>/dev/null; then echo \"MEM-WAIT-CAP ${l6m}s avail=$(l6a)G floor=${L6_MEM_FLOOR_G:-20}G: proceeding\"; elif [ $l6m -gt 0 ]; then echo \"MEM-WAIT ${l6m}s avail=$(l6a)G floor=${L6_MEM_FLOOR_G:-20}G\"; fi; (cd .. && bash scripts/build-lakekeeper.sh --arch x86_64 && bash scripts/check-lakekeeper-fips-binary.sh dist/lakekeeper-bin-x86_64) > /tmp/l6o.$$ 2>&1; r=$? grep -E " q "\"" q "\"" q "^RAMPG-CAP" q "\"" q "\"" q " /tmp/l6o.$$; grep -E -A6 " q "\"" q "\"" q "^error" q "\"" q "\"" q " /tmp/l6o.$$ | head -n 30; grep -E " q "\"" q "\"" q "^ *Running |^ *Doc-tests |^test result" q "\"" q "\"" q " /tmp/l6o.$$; case T:lk-build in T:*) echo " q "\"" q "\"" q "-- tail" q "\"" q "\"" q "; tail -n 40 /tmp/l6o.$$;; esac; grep -E -A4 " q "\"" q "\"" q "^---- |FAILED|panicked|^error|test-lane\\] ERROR|left:|right:|^warning|^ *--> |^ *Running |^ *Doc-tests |^test result|panicked|FAILED|^warning|^error|^ *--> |^E2E-|passed|failed" q "\"" q "\"" q " /tmp/l6o.$$ | head -n 400; if [ \"$r\" != 0 ] && grep -qE " q "\"" q "\"" q "panicked at|test result: FAILED|^error: test failed|^ *(FAIL|SIGABRT|SIGSEGV|TIMEOUT) +\\[" q "\"" q "\"" q " /tmp/l6o.$$; then mkdir -p $HOME/review_lane/raw/gate-logs; fdk=$HOME/review_lane/raw/gate-logs/TAG-fd-T_lk-build-$(date -u +%%H%%M%%S)-$$.log; { grep -E " q "\"" q "\"" q "\\[test-lane\\]" q "\"" q "\"" q " /tmp/l6o.$$ | tail -n 200; grep -E -B3 -A15 " q "\"" q "\"" q "panicked at|^---- .* std(out|err) ----|^failures:|assertion|^ *(left|right):" q "\"" q "\"" q " /tmp/l6o.$$ | tail -n 800; } > $fdk 2>/dev/null; echo \"FD-KEPT $fdk\"; fi; rm -f /tmp/l6o.$$; echo \"== rc=$r T:lk-build\"" }
    /^==> Lakekeeper binary ready: / { rd++ }
    /Cached binary OK/ { ch++ }
    /^LAKEKEEPER-FIPS-BINARY VERDICT=/ { if ($0 ~ /^LAKEKEEPER-FIPS-BINARY VERDICT=PASS subject=dist\/lakekeeper-bin-x86_64 symbols=[1-9][0-9]* findings=0 fips_symbols=[1-9][0-9]*$/) sp++; else if ($0 !~ /^LAKEKEEPER-FIPS-BINARY VERDICT=PASS /) sn++ }
    !d { hb=hb " " $0 }
    /^== rc=[0-9]+ / { if (!d) { d=1; t=hb; gsub(/[ \t]+/, " ", t); sub(/raw\/gate-logs\/[A-Za-z0-9_.-]+-fd-T_lk-build-/, "raw/gate-logs/TAG-fd-T_lk-build-", t); k=index(t, "case T:lk-build in"); ok=0
        p=index(t, P0); if (k > 0 && p > 0 && index(substr(t, k + 1), "case T:lk-build in") == 0 && (substr(t, p, length(C)) == C || (substr(t, p, length(C2)) == C2 && (C=C2) != "")) && (substr(t, p + length(C), 1) == q || substr(t, p + length(C), 1) == ";")) { h=substr(t, 1, p - 1); n1=sub(/cd backend; /, "", h); gsub(q, " ", h)
          ok=(n1 == 1 && index(t, "case T:") == p + index(C, "case T:") - 1 && h !~ /(^|[^A-Za-z0-9_.\/-])(cd|pushd|popd|alias|unalias|function|enable|source|exec|eval|trap|shopt|set|hash|builtin|command)([ \t";(]|$)/ && h !~ /[A-Za-z0-9_.:-]+ *\( *\)/ && h !~ /(^|[ ;(])\. /) } }
      if ($3 == "T:lk-build") print "@@LK " F " " ok " " sp+0 " " sn+0 " " substr($2, 4) " " rd+0 " " ch+0; sp=0; sn=0; rd=0; ch=0 }' "$f"   # r37 item 4 (XO 6 Dec): the lk-build step's pinned command + its dist PASS line; L9 25 Dec LKPIN: the launcher text of 24 Dec too (C2: the error lines, the kept failure detail)
  awk -v F="$f" '/^(DENY|AUDIT)-OK [A-Za-z0-9_.\/-]+$/ { k[++n]=$0 } /^== rc=[0-9]+ / { for (i=1; i<=n; i++) print "@@DL " F " " $3 " " k[i]; n=0 }' "$f"   # XO 9 Dec lockfile proof (#86108)
  awk -v F="$f" '/^DEPADV (file=[A-Za-z0-9_.\/-]+ head=[0-9]+ base=[0-9]+ new=[0-9]+|verdict=[A-Z]+ lockfiles=[0-9]+ .*)$/ { k[++n]=$0 } /^== rc=[0-9]+ / { for (i=1; i<=n; i++) print "@@DA " F " " $3 " " k[i]; n=0 }' "$f"   # L9 12 Dec DEPADV: the dependency-advisory step's own lines, bound to its label
  awk -v F="$f" 'function an(l) { gsub(/\033\[[0-9;]*[A-Za-z]/, "", l); gsub(/\r/, "", l); sub(/^ +/, "", l)
      if (l ~ /^GATE-CMD T:schema-equality( |$)/) { gcn++; gc=l; sub(/^GATE-CMD /, "", gc) } else if (l ~ /^SCHEMA-EQ VERDICT=/) { sen++; sv=l } }
    function rst() { gcn=0; sen=0; gc=""; sv=""; raw="" }
    BEGIN { rst() } /^== rc=[0-9]+ /{ if (raw != "") { r=raw; rst(); while ((getline l < r) > 0) an(l); close(r) } if ($3 == "T:schema-equality") print "@@SE " F " " substr($2, 4) " gcn=" gcn " sen=" sen "\t" gc "\t" sv; rst(); next }
    { if (match($0, /RAW=\/[^ ;]+/)) { rp=substr($0, RSTART+4, RLENGTH-4); if ((getline rpl < rp) >= 0) { close(rp); raw=rp } }; an($0) }' "$f"   # L9 10 Dec RENAME-CREDIT row (2), rowsr form: per step, the GATE-CMD T:schema-equality and SCHEMA-EQ VERDICT= line counts + the last of each (TAB-separated)
  # @@PK-BEGIN L9 11 Dec (XO minute, main-inherited pr_1703 red): the exact single-violation shape of a red check-tests-lane
  # step, read here from the log and its KEPT gate log; judged only by pk_shape_ok (python). One line per log, never a verdict.
  if grep -qE '^GATEEV-VERDICT script=scripts/check-tests-lane\.sh rc=[1-9]' "$f"; then
    pkb=$(grep '^GATEEV-BAD ' "$f" | sed -E 's/^GATEEV-BAD +//')
    pko=$(printf '%%s\n' "$pkb" | grep -cvE '^$|^(test result: FAILED\. [0-9]+ passed; 1 failed; .*|\[FAIL rc=101 n=1\] pr_1703_followup_parked_library_query_audit \(slot [0-9]+\)|test parked_at_is_null_filter_covers_every_library_query \.\.\. FAILED|integration\(sample_project-api\): FAILED)$')
    pkhb=0; printf '%%s\n' "$pkb" | grep -qE '^\[FAIL rc=101 n=1\] pr_1703_followup_parked_library_query_audit \(slot [0-9]+\)$' && pkhb=1
    pkht=0; printf '%%s\n' "$pkb" | grep -qxF 'test parked_at_is_null_filter_covers_every_library_query ... FAILED' && pkht=1
    pkp=$(grep -m1 -E '^GATE-LOG-KEPT [^ ]+( STEPSECS=[0-9]+)?$' "$f" | cut -d' ' -f2); pkm=$(stat -c %%Y "$f"); pkg=""; pkn=0
    if [ -n "$pkp" ]; then for pkc in "$pkp"-[0-9][0-9][0-9][0-9][0-9][0-9].log; do [ -e "$pkc" ] || continue; pkcm=$(stat -c %%Y "$pkc")
      if [ "$pkcm" -le "$pkm" ] && [ $((pkm - pkcm)) -le 900 ]; then pkn=$((pkn + 1)); pkg="$pkc"; fi; done; fi
    pkgk=0; pknf=-1; pkn1=-; pkfo=0; pkvn=-1; pkaa=0; pkce=-1; pkfb=-1; pkft=-1; pknx=-1
    if [ "$pkn" = 1 ]; then pkgk=1
      pknf=$(sed -nE 's/^ *test (.+) \.\.\. FAILED$/\1/p' "$pkg" | sort -u | wc -l)
      [ "$pknf" = 1 ] && pkn1=$(sed -nE 's/^ *test (.+) \.\.\. FAILED$/\1/p' "$pkg" | sort -u | head -n 1 | tr ' ' '_')
      grep -qF 'Found 1 library query site(s) without `parked_at IS NULL`' "$pkg" && pkfo=1
      pkvl=$(grep -E '\.rs:[0-9]+: missing `parked_at IS NULL`' "$pkg"); pkvn=$(printf '%%s\n' "$pkvl" | grep -c .)
      [ "$pkvn" = 1 ] && case "$pkvl" in *'/backend/crates/sample_storage-api/src/access_audit.rs:121: missing `parked_at IS NULL` within 12 lines:') pkaa=1;; esac
      pkce=$(grep -cE 'error\[E|could not compile|signal: [0-9]|SIGSEGV|SIGABRT' "$pkg")
      pkfb=$(grep -E '\[4/4\] executed=' "$pkg" | grep -oE 'failed-binaries=[0-9]+' | cut -d= -f2 | awk '{ s += $1 } END { print s + 0 }')
      pkft=$(grep -E '\[4/4\] executed=' "$pkg" | grep -oE 'failed-tests=[0-9]+' | cut -d= -f2 | awk '{ s += $1 } END { print s + 0 }')
      pknx=$(grep -E '^ *Summary \[' "$pkg" | grep -cE '(^|[^0-9])[1-9][0-9]* failed')
    fi
    tlp=$(printf '%%s\n' "$pkb" | sed -nE 's/^\[FAIL rc=[0-9]+ n=([0-9]+)\] ([A-Za-z0-9_]+) \(slot [0-9]+\)$/\2:\1/p' | sort -u | tr '\n' ',' | sed 's/,$//'); tlnl=$(printf '%%s\n' "$pkb" | grep -c '^\[FAIL ')   # @@TLF L9 12 Dec (Captain order; XO+observer reconciled ruling)
    tlkp=$(grep -m1 -E '^GATE-LOG-KEPT [^ ]+( STEPSECS=[0-9]+)?$' "$f" | cut -d' ' -f2); tlg=""; tln=0; tlgk=0; tlce=-1; tlfb=-1; tlft=-1   # own discovery: rows now add STEPSECS= (the @@PK one is unchanged)
    if [ -n "$tlkp" ]; then for tlc in "$tlkp"-[0-9][0-9][0-9][0-9][0-9][0-9].log; do [ -e "$tlc" ] || continue; tlcm=$(stat -c %%Y "$tlc")
      if [ "$tlcm" -le "$pkm" ] && [ $((pkm - tlcm)) -le 900 ]; then tln=$((tln + 1)); tlg="$tlc"; fi; done; fi
    if [ "$tln" = 1 ]; then tlgk=1; tlce=$(grep -cE 'error\[E|could not compile|signal: [0-9]|SIGSEGV|SIGABRT' "$tlg")
      tlfb=$(grep -E '\[4/4\] executed=' "$tlg" | grep -oE 'failed-binaries=[0-9]+' | cut -d= -f2 | awk '{ s += $1 } END { print s + 0 }')
      tlft=$(grep -E '\[4/4\] executed=' "$tlg" | grep -oE 'failed-tests=[0-9]+' | cut -d= -f2 | awk '{ s += $1 } END { print s + 0 }'); fi
    echo "@@TLF $f progs=${tlp:--} nfl=$tlnl gk=$tlgk cerr=$tlce fb=$tlfb ft=$tlft"
    echo "@@PK $f bad_other=$pko has_bin=$pkhb has_test=$pkht gk=$pkgk nf=$pknf name1=$pkn1 found1=$pkfo viol=$pkvn aa121=$pkaa cerr=$pkce fb=$pkfb ft=$pkft nxf=$pknx"
  fi
  # @@PK-END
  grep -E '^GATE-ENV=clean T:[^ ]+$' "$f" | sort -u | while read -r _ gel; do echo "@@GEC $f $gel"; done   # L9 12 Dec HERMETIC (observer ruling (4)): the GATE-ENV=clean label of a hermetic gate row
  awk -v F="$f" 'function em(k, v) { if (n < 1500) b[++n]=k " " v; else ov=1 }
    function an(l,  x) { gsub(/\033\[[0-9;]*[A-Za-z]/, "", l); sub(/\r$/, "", l)
      if (l ~ /^-- tail$/) { em("K", "-"); return }
      if (l ~ /^ *Summary \[ *[0-9.]+s\] /) { x=l; sub(/^ *Summary \[ *[0-9.]+s\] +/, "", x); sub(/ +$/, "", x); em("M", x); nx=1; return }   # NXREAD: a nextest run and its counts
      if (l ~ /^ *FAIL \[ *[0-9.]+s\] /) { x=l; sub(/^ *FAIL \[ *[0-9.]+s\] +/, "", x); sub(/^\( *[0-9]+\/[0-9]+\) +/, "", x); em("N", x); nx=1; return }
      if (l ~ /^ *(FAIL|TIMEOUT|SIG[A-Z0-9]+|ABORT|LEAK|LEAK-FAIL|FLAKY|TERMINATING|TRY [0-9]+ [A-Z-]+)( \+ LEAK)? +\[/) { em("E", "nextest status: " substr(l, 1, 140)); nx=1; return }
      if (l ~ /^ *off is not main: [0-9]+ failure\(s\):$/) { x=l; sub(/^ *off is not main: /, "", x); em("P", x+0); tw=x+0; return }
      if (tw > 0) { x=l; sub(/^ +/, "", x); if (x ~ /^\//) { em("Q", x); tw--; return } tw=0 }
      if (l ~ /^ *Running /) { x=l; if (x ~ /\/deps\/[^)]+\)/) { sub(/^.*\/deps\//, "", x); sub(/\).*$/, "", x); sub(/-[0-9a-f]+$/, "", x); em("R", x) } return }
      if (l ~ /^ *Doc-tests /) { em("R", "doctest"); return }
      if (l ~ /^test .+ \.\.\. FAILED$/) { x=l; sub(/^test /, "", x); sub(/ \.\.\. FAILED$/, "", x); em("F", x); return }
      if (l ~ /^---- .+ stdout ----$/) { fb=0; x=l; sub(/^---- /, "", x); sub(/ stdout ----$/, "", x); em("S", x); return }
      if (l ~ /^failures:$/) { fb=1; return }   # optimiser 20 Dec, P2 signer-misses-names-with-nocapture: the cargo summary block
      if (fb && l ~ /^    [A-Za-z0-9_:]+$/) { x=l; sub(/^ +/, "", x); em("F", x); return }   # names every failure, also under --nocapture
      if (l ~ /^test result: FAILED\. [0-9]+ passed; [0-9]+ failed/) { fb=0; x=l; sub(/^test result: FAILED\. [0-9]+ passed; /, "", x); em("T", x+0); return }
      if (l ~ /^--- [A-Za-z0-9_]+::[^ ]+ \(stdout\)/) { x=l; sub(/^--- /, "", x); sub(/ \(stdout\).*$/, "", x); em("V", x); return }
      if (l ~ /^ *FAILED [A-Za-z0-9_]+: [0-9]+ failed$/) { x=l; sub(/^ *FAILED /, "", x); em("W", x); return }
      if (l ~ /^GATEEV-BAD /) { x=l; sub(/^GATEEV-BAD +/, "", x); em("B", x); return }
      if (l ~ /^GATEEV-VERDICT script=/) { x=l; sub(/^GATEEV-VERDICT /, "", x); em("G", x); return }
      if (l ~ /^ *`-p [^`]+`$/) { x=l; sub(/^ *`/, "", x); sub(/`$/, "", x); em("X", x); return }
      if (l ~ /^error\[E[0-9]+\]|^error: could not compile|\(signal: [0-9]+|^thread .main. panicked|panicked while panicking|^error: (no test target|package ID specification|failed to run|failed to compile)|^Killed$|^memory allocation of [0-9]+ bytes failed/) { em("E", substr(l, 1, 160)); return } }
    BEGIN { n=0; ov=0; raw=""; fb=0; nx=0; tw=0 }
    /^== rc=[0-9]+ / { if (raw != "") { r=raw; n=0; ov=0; fb=0; nx=0; tw=0; while ((getline y < r) > 0) an(y); close(r); if (nx) em("Z", "raw") } if ($2 != "rc=0") { for (i=1; i<=n; i++) print "@@FI " F " " $3 " " b[i]; if (ov) print "@@FI " F " " $3 " O -" } n=0; ov=0; raw=""; nx=0; tw=0; next }
    { if (match($0, /RAW=\/[^ ;]+/)) { rp=substr($0, RSTART+4, RLENGTH-4); if ((getline rpl < rp) >= 0) { close(rp); raw=rp } }; an($0) }' "$f"   # L9 12 Dec INHERITED (Captain #1): a red step's failing test names, gate bad lines and crash markers
  awk -v F="$f" 'function em(k, v) { if ((k, v) in sn) return; sn[k, v]=1; if (n < 200) b[++n]=k " " v }
    function an(l,  x) { gsub(/\033\[[0-9;]*[A-Za-z]/, "", l); sub(/\r$/, "", l)
      if (l ~ /^ *Running (unittests )?[^ ]+\.rs \(/) { x=l; sub(/^ *Running (unittests )?/, "", x); sub(/ \(.*$/, "", x); cr=x; return }
      if (l ~ /^ *Doc-tests /) { cr="doctest"; return }
      if (l ~ /^ *(FAIL|TIMEOUT|SIGSEGV|SIGABRT|SIGKILL) \[ *[0-9.]+s\] /) { x=l; sub(/^ *[A-Z]+ \[ *[0-9.]+s\] /, "", x); sub(/^\([0-9]+\/[0-9]+\) /, "", x); if (x ~ /^[A-Za-z0-9_.-]+(::[^ ]+)? [^ ]+$/) em("N", x); return }
      if (l ~ /^test .+ \.\.\. FAILED$/) { if (cr != "") em("C", cr); return }
      if (l ~ /to rerun pass `-p [A-Za-z0-9_.-]+ (--test [A-Za-z0-9_.-]+|--lib)`/) { x=l; sub(/^.*to rerun pass `-p /, "", x); sub(/`.*$/, "", x); sub(/ --test /, " ", x); sub(/ --lib$/, " lib", x); em("P", x); return }
      if (l ~ /panicked at [^ ]*\/tests\/[^ :]+\.rs:/) { x=l; sub(/^.*panicked at /, "", x); sub(/:.*$/, "", x); em("A", x); return }
      if (l ~ /^Failing tests:$/) { ft=1; return }
      if (l ~ /_test\.dart/ && (ft || l ~ / \[E\]$/)) { if (match(l, /((chat|frontend|packages\/[A-Za-z0-9_]+)\/)?test\/[^ :]*_test\.dart/)) em("D", substr(l, RSTART, RLENGTH)); return }
      if (ft && l !~ /^  /) ft=0 }
    BEGIN { n=0; raw=""; cr=""; ft=0 }
    /^== rc=[0-9]+ / { if (raw != "") { r=raw; n=0; split("", sn); cr=""; ft=0; while ((getline y < r) > 0) an(y); close(r) } if ($2 != "rc=0") { for (i=1; i<=n; i++) print "@@RFL " F " " $3 " " b[i] } n=0; split("", sn); raw=""; cr=""; ft=0; next }
    { if (match($0, /RAW=\/[^ ;]+/)) { rp=substr($0, RSTART+4, RLENGTH-4); if ((getline rpl < rp) >= 0) { close(rp); raw=rp } }; an($0) }' "$f"   # L6 24 Dec RED-FILES (observer train move (2)): a red step's failing test files; INFO ONLY, read by redline_line() in emit(), never by grading
  awk -v F="$f" 'function rst() { nb=0; ns=0; nsb=0; nfl=0; nxo=0; nxb=0; split("", bm) }
    BEGIN { rst() }
    { l=$0; gsub(/\033\[[0-9;]*[A-Za-z]/, "", l); sub(/\r$/, "", l) }
    /^== rc=[0-9]+ / { if (nb) { print "@@BM " F " " $3 " sum=" ns " sumbad=" nsb " fail=" nfl " nxok=" nxo " nxbad=" nxb; for (k in bm) print "@@BMM " F " " $3 " " k } rst(); next }
    l ~ /^BAR-MISS \[[^]]+\] want [0-9]+ PASS got [0-9]+$/ { w=l; sub(/^.*\] want /, "", w); sub(/ PASS got .*$/, "", w); g=l; sub(/^.* PASS got /, "", g); m=l; sub(/^BAR-MISS \[/, "", m); sub(/\] want [0-9]+ PASS got [0-9]+$/, "", m); bm[w " " g " " m]=1; nb=1; next }
    l ~ /^ *Summary \[[^]]*\] [0-9]+ tests? run: / { ns++; x=l; sub(/^ *Summary \[[^]]*\] /, "", x); r=x+0; sub(/^[0-9]+ tests? run: /, "", x); if (x !~ /^[0-9]+ passed(, [0-9]+ skipped)?$/ || x+0 != r) nsb++; next }
    l ~ /^nextest-lanes: cargo nextest exit=[0-9]+ / { if (l ~ /exit=0 /) nxo++; else nxb++; next }
    l ~ /^ *(FAIL|SIGSEGV|SIGABRT|SIGKILL|TIMEOUT|LEAK|LEAK-FAIL) +\[|^test result: FAILED|^error: test failed/ { nfl++ }' "$f"   # .95 L9 17 Dec KMS-BAR (observer YES): a red step whose BAR-MISS lines kms_bar_decision may credit
done; done; exit 0'''

COLLECT_FAIL = []   # review HIGH: a host whose job logs could not be read (rc != 0 / timeout) makes EVERY head refuse

# XO 2 Dec GO (gate-row evidence rule, #83784: a row of script gates prints no cargo 'test result' line, so the empty-run
# guard refused real work). A T:<gate> step counts as tested ONLY when ALL hold: (1) rc 0; (2) its LAST verdict line is the
# gate's OWN PASS line, anchored at line start: "<NAME>: PASS" with NAME matching that script, or "VERDICT=PASS" or
# "RESULT: PASS"; (3) at least one check line (counted toward the total); (4) NO line anywhere in its output says FAIL,
# FAILED, NO-DATA, NO DATA, SKIP, SKIPPED, HARNESS UNHEALTHY or COULD-NOT-LOOK (bad=0, counted on the host over the FULL
# output by l6-gateev.snip); (5) the script is the repo's own at that head, tracked and unmodified (src=repo).
GATEEV_RE = re.compile(r'^script=(\S+) rc=(\d+) src=(\S+) checks=(\d+) bad=(\d+) last=(.*)$')

def parse_gateev(line):
    m = GATEEV_RE.match(line.strip())
    return dict(script=m.group(1), rc=int(m.group(2)), src=m.group(3), checks=int(m.group(4)), bad=int(m.group(5)), last=m.group(6).strip()) if m else None

def _gate_stem(script):
    st = os.path.basename(script).lower(); st = re.sub(r'\.(sh|py)$', '', st).replace('_', '-')
    core = re.sub(r'^(test|check)-', '', st); core = re.sub(r'-tests?$', '', core)
    return {st, core, re.sub(r'^(test|check)-', '', st)}

# XO 2 Dec rulings (b) + 23:5xZ: an EXACT per-gate success map for the gates a cover row runs whose green line is not one of
# the three generic forms. For a mapped gate the map alone decides: rc 0, src=repo, bad=0 (rules 1, 4, 5 above) AND the step's
# FINAL output line (collector @@GF; ANSI colour stripped) full-matches the gate's own line; a count the line carries must be
# >= 1 (a '0 checked' / 'passed=0' line is a vacuous green and refuses); fail/failed counts must be 0. Each line is the
# script's own echo on main (file:line in the comment); [live] = also seen in a real row.
def _n(m, g='n'): return int(m.group(g))
def _n1(m):   # #85194 '<stem>: PASS' carries no count: the script prints PASS only when its count is >= 1 (XO ruling (a), 2 Dec)
    return int(m.group('n')) if m.group('n') is not None else 1
GATE_SUCCESS_MAP = {
    'scripts/check-bin-target-tests.sh': (r'OK: every bin-target test passed\.|check-bin-target-tests: PASS', lambda m: 1),                        # :265
    'scripts/check-integration-targets-compile.sh': (r'OK: every integration target type-checks\.|check-integration-targets-compile: PASS', lambda m: 1),     # :575
    'scripts/check-consumer-workspaces-compile.sh': (r'consumer workspaces OK \u2014 (?P<n>[0-9]+) backend-consuming workspace\(s\) compile|check-consumer-workspaces-compile: PASS', _n1),  # :144
    'scripts/check-consumer-workspaces-test.sh': (r'consumer workspaces: (?P<n>[0-9]+) checked, all tests ran and passed|check-consumer-workspaces-test: PASS', _n1),  # :432
    'scripts/check-tests-lane.sh': (r'check-tests-lane: overall exit=0|check-tests-lane: PASS', lambda m: 1),                                 # :531
    # XO 2 Dec (#84943, S14.15): the comparator's own PASS (check-retrieval-eval.py:513 on main and integration), printed only after
    # the fixtures, comparator self-test, Tier H floor and baseline comparison all pass. Never the 'reason=baseline-written' PASS (:499,
    # it compares nothing) and never PENDING / UNKNOWN (exit 0 / 2 tokens). [live] cover14943g7699-5a92d2fb-h: 'cells=20'.
    'scripts/check-retrieval-eval.sh': (r'RETRIEVAL-EVAL VERDICT=PASS cells=(?P<n>[0-9]+)', _n),
    # XO 2 Dec (#84954, S14.18): each script's own verdict print. API-CATALOGUE: build-api-catalogue.py:258 (--check) and :314
    # (--self-test); PASS only with missing_ops=0 unparsed=0 stale=0, never NO-DATA (exit 2). ROUTE-PARITY:
    # check-frontend-api-route-parity.py:823 (gate) and :965 (--selftest); the gate PASS needs unmatched=0 unparsed=0 stale=0.
    # [live] arm l6-14954-res-worker_b-par: routes=908 skill_ops=32; self-test arms=10; parity calls=655 unmatched=0; selftest_arms=16.
    'scripts/build-api-catalogue.py': (r'API-CATALOGUE VERDICT=PASS routes=(?P<n>[0-9]+) skills=[0-9]+ skill_ops=[0-9]+ missing_ops=0 unparsed=0 stale=0'
                                       r'|API-CATALOGUE SELF-TEST VERDICT=PASS arms=(?P<a>[0-9]+)', lambda m: int(m.group('n') or m.group('a'))),
    'scripts/check-frontend-api-route-parity.py': (r'ROUTE-PARITY VERDICT=PASS calls=(?P<n>[0-9]+) routes=[0-9]+ matched=[0-9]+ allowlisted=[0-9]+ unmatched=0 unparsed=0 stale=0'
                                                   r'|ROUTE-PARITY VERDICT=PASS selftest_arms=(?P<a>[0-9]+) failed=0', lambda m: int(m.group('n') or m.group('a'))),
    # L9 5 Dec (L5 #85746): the reader table's own one-line verdicts (--check: problems=0; --selftest: failed=0).
    # L9 22 Dec (#88687; the Captain's GO, 00:38 AEDT 23 Dec 2026, relayed by the observer): unresolved=N, not 0. The checker itself FAILs an unresolved reader
    # with no table row of its own, so VERDICT=PASS problems=0 already covers every unresolved one; =0 misread the checker.
    'scripts/check-tests-lane-readers.py': (r'TL-READERS VERDICT=PASS readers=(?P<n>[0-9]+) unresolved=[0-9]+ paths=[0-9]+ rows=[0-9]+ problems=0'
                                            r'|TL-READERS VERDICT=PASS selftest_arms=(?P<a>[0-9]+) failed=0', lambda m: int(m.group('n') or m.group('a'))),
    # L9 5 Dec (L5 #85746): the gate-trigger check's plain-run verdict (not_triggered=0). Its --self-test prints planted
    # FAIL / COULD NOT LOOK arms, so a row runs the plain mode only.
    'scripts/check-gate-trigger-coverage.py': (r'GATE-TRIGGER-COVERAGE rows=(?P<n>[0-9]+) paths=[0-9]+ not_triggered=0', _n),
    # L9 5 Dec (L4 #85754): the arm self-test's own verdict (test-sampleci-appliance-arm.sh:257), PASS only with arms >= floor.
    # L9 5 Dec (L4 #85762): or, from #85762 on, its last line "test-sampleci-appliance-arm: PASS" (printed only for V=PASS).
    'scripts/test-sampleci-appliance-arm.sh': (r'VERDICT=PASS arms=(?P<n>[0-9]+) floor=(?P<f>[0-9]+)|test-sampleci-appliance-arm: PASS',
                                           lambda m: 1 if m.group('n') is None else (_n(m) if int(m.group('n')) >= int(m.group('f')) else 0)),
    # L9 5 Dec (L4 #85760): the day-1 leader suite's own last line (test-sampleci-day1-leader.sh:374), credited only when all ran passed.
    # L9 5 Dec (L4 #85762): or, from #85762 on, its last line "test-sampleci-day1-leader: PASS" (printed only with 0 fails).
    'scripts/test-sampleci-day1-leader.sh': (r'test-sampleci-day1-leader: (?P<n>[0-9]+)/(?P<t>[0-9]+) passed|test-sampleci-day1-leader: PASS',
                                         lambda m: 1 if m.group('n') is None else (_n(m) if m.group('n') == m.group('t') else 0)),
    'scripts/check-share-cap-guard.sh': (r'SHARE-CAP-GUARD VERDICT=PASS passed=(?P<n>[0-9]+) failed=0', _n),
    # L9 13 Dec VMQ (observer direction via XO, hole 1): scripts/test-build-vm-queue.sh moved to _SMAP_V2 below (a bare run's line credited the --mutants key)
    'scripts/check-api-only-build.sh': (r'OK: the api-only path \(startup\.sh --no-iceberg\) still compiles\.', lambda m: 1),  # :26 [live]
    'scripts/check-cfn-template-tests.sh': (r'CFN-TESTS VERDICT=PASS found=(?P<f>[0-9]+) pass=(?P<n>[0-9]+) fail=0 skip=0 floor=[0-9]+',
                                            lambda m: _n(m) if m.group('f') == m.group('n') else 0),                    # [live]
    'scripts/governance-safety-battery.sh': (r'\u2705 GOVERNANCE BATTERY GREEN \u2014 all (?P<n>[0-9]+) runnable gates prove BOTH HALVES\.', _n),  # :511
    'scripts/check-vector-wire-conformance.sh': (r'VECTOR-WIRE-CONFORMANCE VERDICT=PASS', lambda m: 1),                # :128
    'scripts/test-build-sampleci-package-args.sh': (r'== (?P<n>[0-9]+)/(?P<t>[0-9]+) passed, 0 failed ==',
                                                lambda m: _n(m) if m.group('n') == m.group('t') else 0),                # :419
    'scripts/test-build-sampleci-package-target-dir.sh': (r'PKG TARGET-DIR PASS', lambda m: 1),                            # last line
    'scripts/test-vectordrop-memory-dropin.sh': (r'test-vectordrop-memory-dropin: ALL PASS', lambda m: 1),             # :146
    'scripts/test-sampleci-memory-dropin.sh': (r'test-sampleci-memory-dropin: ALL PASS', lambda m: 1),                         # :211
    'scripts/check-no-system-openssl.sh': (r'check-no-system-openssl: PASS: no \S+ in the normal graph of (?P<n>[0-9]+) workspace\(s\) \(.*\); .* present', _n),  # :91
    'scripts/test-sampleci-console.sh': (r'VERDICT=PASS tests=(?P<n>[0-9]+)', _n),                                        # :29
    'scripts/buildtrain/rr/test-stack-carry.sh': (r'TEST-STACK-CARRY PASS', lambda m: 1),                              # [live]
    # L6 2 Dec (L9 ask, #85231): the grader's own all-clear (scripts/vector-security-suites.py:530), printed only with no
    # finding and right before its return 0. It carries no count, so the gate is in GATE_RUNS_TESTS: the step's per-suite
    # "<suite>  ok  passed=N failed=0" rows (collector @@V) must sum to >= 1. [live] vssq14987-43ffc1ff-o, vss15231-c54049af-e
    'scripts/check-vector-security-suites.sh': (r'every run row ran, passed, kept its ignored count and reported its named proofs', lambda m: 1),
    # L6 2 Dec (XO): the lane's own verdict line (full-surface-classification-lane.sh:84). Credited only with debug:pass,
    # failed_targets=[], executed_tests >= 1 and no vacuous-target anywhere on the line (a "FLOOR FAIL vacuous-target" line
    # elsewhere in the step is a FAIL word, so bad > 0 refuses before this map is read). [live] gatefsc15187d-ca72fd6f-o
    'scripts/check-full-surface-classification.sh': (r'(?!.*vacuous-target)FULL-SURFACE VERDICT=(?:PASS|PARTIAL) arms=debug:pass,release:(?:pass|skipped) .*\bexecuted_tests=(?P<n>[0-9]+) failed_targets=\[\] .*', _n),
    # .73 L9 15 Dec (XO minute 04:3x AEDT; observer 04:31 shape): a security gate (rr/security-gates.txt:132). Its own success-only last line
    # (#86713 1bb59a25: printed only after the floor (MIN_TESTS = 30) and wasSuccessful both pass; a failed run prints a FAIL line and exits 1)
    'scripts/test-demo-procurement-seed.py': (r'test-demo-procurement-seed: PASS tests=(?P<n>[0-9]+) floor=30', lambda m: int(m.group('n')) if int(m.group('n')) >= 30 else 0),
    # .73 L9 15 Dec (XO minute pending; observer): TEST-MINT: PASS names its own gate under another word, so the generic stem form refuses it
    # (head 7ae70dd4 :133 and main :124: printed only when fail = 0 and pass >= floor (15 head, 12 main); else TEST-MINT: FAIL, exit 1)
    'scripts/test-license-mint-verify.sh': (r'TEST-MINT: PASS', lambda m: 1),
    # .76 L9 15 Dec EC2SEND-MAP (#86668 92292a7b; observer YES 05:4x AEDT on the shape + XO minute): two security gates on the
    # licence-host deploy sender. The wrapper (rr/security-gates.txt, added with this entry) runs binary, web and docs always, counts a
    # SKIP as a failure, exits 1 on any failure, and prints this exact last line only when all three pass (test-deploy-ec2-send.sh :36).
    'keyservice/scripts/test-deploy-ec2-send.sh': (r'test-deploy-ec2-send: PASS binary web docs', lambda m: 3),
    # The binary test (listed at security-gates.txt:35) prints its success-only line only when fail is 0 (:102-103 at 92292a7b);
    # it has 12 check() arms, so fewer than 12 counted is a run that lost arms: 0.
    'keyservice/scripts/test-deploy-ec2-send-binary.sh': (r'test-deploy-ec2-send-binary: PASS (?P<n>[0-9]+) arms', lambda m: int(m.group('n')) if int(m.group('n')) >= 12 else 0),
    # .77 L9 15 Dec SHARDMAP (#86765 int red-fix 1641cb93): a security gate (rr/security-gates.txt:130). Its own success-only last line
    # (test-ci-shard-assign.py :237 at 1641cb93: printed only when fails is empty; FAIL prints VERDICT=FAIL and exits 1, NO-DATA exits 2).
    # Only the full form with arm E (the self-proof mutants, run only on the real assigner) credits; arms=A,B,C,D (--assigner given) is 0.
    'scripts/test-ci-shard-assign.py': (r'CI-SHARD-ASSIGN-TEST VERDICT=PASS arms=A,B,C,D,E$', lambda m: 5),
}

# XO 6 Dec GO (L4 #85764 finding; comprehensive form) + observer 11:17: one entry per gate whose green row ends on its own
# exact success line but credited 0 (census after-cut/gatemap/census.json over 497 open heads). Each entry was EARNED at main
# 81ce8afd (after-cut/gatemap/read-1..4.md): the line is printed only when every check passed AND cannot be printed when
# nothing ran; file:line of the echo beside it. Count: the line's own (?P<n>) count where it carries one (>= 1 enforced by
# gate_evidence), else 1. OUT (unread, stays refused) is listed in after-cut/gatemap/OUT.txt. The new entries also need the
# GATEEV-STRICT count (sbad) present and 0. ADDITIVE ONLY: gate_evidence (wrapped below) first grades exactly as before; only a
# step it credits 0 is then tried against its exact line here, so nothing graded today can change (no REFUSE flips by construction).
# observer 12:07 / ruling 12:13 (gate-map v3; census gatemap/env-1..4.tsv at main 4e9f7a0b): names that can change a V2 gate's
# verdict (an entry ending in * is a prefix), the exact command form where the bare one is not enough, and the gates moved OUT
GATE_ENV_DENY_GLOBAL = ["BASH_ENV", "ENV", "SHELLOPTS", "BASHOPTS", "BASH_FUNC_*", "PYTHONPATH", "PYTHONHOME", "PYTHONUSERBASE", "PYTHONSTARTUP", "PYTHONINSPECT", "GIT_*", "LD_PRELOAD", "LD_LIBRARY_PATH", "PATH", "OPENSSL_CONF", "OPENSSL_MODULES"]
GATE_ENV_DENY_V2 = {
"scripts/buildtrain/rr/test-slotpick.sh": [
"L6_GATED_MODE",
"SLOTPICK_HEAVY",
"SLOTPICK_HEAVY_SLOTS",
"SLOTPICK_JOB_MIN"
],
"scripts/check-bench-vector-tests.sh": [
"CARGO_*",
"RUST*",
"RUSTC",
"RUSTFLAGS",
"RUSTDOCFLAGS",
"NOSTROMO_CARGO_LOCK"
],
"scripts/check-canary-baseline-arm.sh": [
"CARGO_*",
"RUST*",
"RUSTC",
"RUSTFLAGS",
"RUSTDOCFLAGS",
"NOSTROMO_CARGO_LOCK"
],
"scripts/check-chat-tests.py": [
"CHAT_TESTS_FLUTTER",
"FLUTTER_*",
"DART_*",
"PUB_*"
],
"scripts/check-config-db-settings.sh": [
"CONFIG_DB_SETTINGS_*"
],
"scripts/check-gv0-classify.sh": [
"GV0_*",
"SAMPLECI_TEST_PG_HOST",
"SAMPLECI_TEST_REDIS",
"SAMPLECI_TEST_LANE_MIGRATOR",
"SAMPLECI_TEST_LANE_EMPTY_DB",
"L6_PG_HOST",
"CARGO_*",
"RUST*",
"RUSTC",
"RUSTFLAGS",
"RUSTDOCFLAGS",
"NOSTROMO_CARGO_LOCK"
],
"scripts/check-mdbook-builds.sh": [
"MDBOOK",
"MDBOOK_*"
],
"scripts/check-migration-safety.py": [
"MIGRATION_SAFETY_*"
],
"scripts/check-migrations-immutable.sh": [
"MIGRATION_IMMUTABLE_BASE_REF",
"MIGRATION_IMMUTABLE_ALLOW_RENAME",
"MIGRATION_IMMUTABLE_*"
],
"scripts/check-ner-sidecar-fips-graph.sh": [
"SAMPLECI_ORT_PINS",
"CARGO_*",
"RUST*",
"RUSTC",
"RUSTFLAGS",
"RUSTDOCFLAGS",
"NOSTROMO_CARGO_LOCK"
],
"scripts/check-routing-eval-evidence.sh": [
"ROUTING_EVAL_*",
"FLUTTER_*",
"DART_*",
"PUB_*"
],
"scripts/check-spill-cipher-tests.sh": [
"CARGO_*",
"RUST*",
"RUSTC",
"RUSTFLAGS",
"RUSTDOCFLAGS",
"NOSTROMO_CARGO_LOCK"
],
"scripts/check-telemetry-redaction.py": [
"SAMPLECI_TELEMETRY_GATE_CRATE_ROOTS",
"SAMPLECI_TELEMETRY_*"
],
"scripts/check-vector-security-suite-manifest.py": [
"VSSM_*"
],
"scripts/test-build-update-iso.sh": [
"ISO_WRITER",
"CARGO_*",
"RUST*",
"RUSTC",
"RUSTFLAGS",
"RUSTDOCFLAGS",
"NOSTROMO_CARGO_LOCK"
],
"scripts/test-pipe-grep-sweep.sh": [
"PIPE_GREP_*"
]
}
GATE_CMD_V2 = {
"scripts/audit-event-coverage.sh": "env -C \\.\\. bash scripts/audit-event-coverage\\.sh",
"scripts/check-as-built-html.py": "env -C \\.\\. python3 scripts/check-as-built-html\\.py",
"scripts/check-chat-design-citations.py": "env -C \\.\\. python3 scripts/check-chat-design-citations\\.py chat/design/model-output-render-contract\\.md chat/design/CURRENT-ARCHITECTURE\\.md",
"scripts/check-embed-budget-parity.sh": "env -C \\.\\. bash scripts/check-embed-budget-parity\\.sh",
"scripts/check-sampleci-embed-loopback-only.sh": "env -C \\.\\. bash scripts/check-sampleci-embed-loopback-only\\.sh",
"scripts/check-vector-ocr-doc-claims.sh": "env -C \\.\\. bash scripts/check-vector-ocr-doc-claims\\.sh",
"scripts/collate-doc-fragments.py": "env -C \\.\\. python3 scripts/collate-doc-fragments\\.py --check",
"scripts/test-build-update-iso.sh": "env SAMPLECI_CTL_TEST_BIN=\\$\\(cargo test --locked --manifest-path \\.\\./tools/sampleci-ctl/Cargo\\.toml --no-run 2>&1 \\| sed -n (?P<q>'|'\\\"'\\\"')s/\\^ \\*Executable unittests src\\\\/main\\.rs \\(\\\\\\(\\.\\*\\\\\\)\\)\\$/\\\\1/p(?P=q) \\| tail -n 1\\) bash \\.\\./scripts/test-build-update-iso\\.sh"
}
GATE_OUT_V3 = {
"scripts/config-safety-battery.sh": "OUT (env census): passes its whole environment to 13 sub-gates; verify-post-deploy-readiness.sh alone reads ~25 names (:1518-1542) and the set moves with every sub-gate, and CONFIG_DEFAULTS_* / CONFIG_DB_SETTINGS_* reach its real-repo GREEN runs (:622, :650) before its own exports (:635, :658): no fixed name list protects it",
"scripts/test-secrets-off-argv-s13y.sh": "OUT (env census): each arm runs a real repo script with the row environment plus its own exports (:267-1012); any name an arm does not set (GOVERN_ONLY, SAMPLECI_*, ADMIN_*, SAMPLECI_ADMIN_TOKEN, ...) reaches the script under test: open-ended"
}
GATE_SUCCESS_MAP_V2 = {
    'scripts/check-as-built-html.py': ('TOTAL: 0 finding\\(s\\)', lambda m: 1),   # scripts/check-as-built-html.py:229
    'scripts/check-chat-design-citations.py': ('CHECK_CHAT_DESIGN_CITATIONS VERDICT=PASS docs=[1-9][0-9]* citations=(?P<n>[1-9][0-9]*) broken=0', _n),   # scripts/check-chat-design-citations.py:203
    'scripts/check-config-key-registry.sh': ('OK: every production env config key is documented\\.', lambda m: 1),   # scripts/check-config-key-registry.sh:709
    'scripts/check-gv0-classify.sh': ('GV0-CLASSIFY VERDICT=PASS binaries=(?P<n>[1-9][0-9]*) min_binaries=[1-9][0-9]* crate=sample_project-classify', _n),   # scripts/check-gv0-classify.sh:135
    'scripts/check-mdbook-builds.sh': ('MDBOOK-BUILDS VERDICT=PASS books=(?P<n>[0-9]+)', _n),   # scripts/check-mdbook-builds.sh:49
    'scripts/check-model-cap-parity.sh': ("MODEL-CAP-PARITY: OK — registry == route; the route reads the one budget source; weights caps \\(and the pack script's\\) == the engine's; the LLM container caps agree; the docs show the same values", lambda m: 1),   # scripts/check-model-cap-parity.sh:275
    'scripts/check-nist-evidence-labels.py': ('OK: identifiers are unique and nothing new was hand-allocated\\.', lambda m: 1),   # scripts/check-nist-evidence-labels.py:196
    'scripts/check-routing-eval-evidence.sh': ('ROUTING-EVAL-EVIDENCE VERDICT=PASS rc=0 evidence=[A-Za-z0-9._-]+\\.json model=[^ ]+ accuracy=[01]\\.[0-9]{4} floor=[0-9]+(?:\\.[0-9]+)? correct=[0-9]+/(?P<n>[1-9][0-9]*) governance_violations=0 governance_preserve_failures=0', _n),   # scripts/check-routing-eval-evidence.sh:43
    'scripts/check-timeout-probe-safety.sh': ('OK: no empty-unsafe timeout-probe usage \\((?P<n>[0-9]+) shell scripts scanned\\)', _n),   # scripts/check-timeout-probe-safety.sh:245
    'scripts/config-safety-battery.sh': ('✅ CONFIG-SAFETY BATTERY GREEN — all (?P<n>[0-9]+) gates prove BOTH HALVES\\.', _n),   # scripts/config-safety-battery.sh:596
    'scripts/test-build-sampleci-appliance-core-deb.sh': ('VERDICT=PASS  \\((?P<n>[0-9]+) arms\\)', _n),   # scripts/test-build-sampleci-appliance-core-deb.sh:242
    'scripts/test-packages-not-release-bound.sh': ('VERDICT=PASS', lambda m: 1),   # scripts/test-packages-not-release-bound.sh:61
    'scripts/test-postinst-metrics-token.sh': ('RESULT: PASS', lambda m: 1),   # scripts/test-postinst-metrics-token.sh:252
    'scripts/test-secrets-off-argv-s13y.sh': ('test-secrets-off-argv-s13y: (?P<n>[1-9][0-9]*) passed, 0 failed', _n),   # scripts/test-secrets-off-argv-s13y.sh:1019
    'scripts/audit-event-coverage.sh': ('PASS: Coverage [0-9]+% meets threshold 80%', lambda m: 1),   # scripts/audit-event-coverage.sh:101
    'scripts/check-chat-quality-bar.py': ('CHECK_CHAT_QUALITY_BAR VERDICT=PASS items=(?P<n>[0-9]+) problems=0', _n),   # scripts/check-chat-quality-bar.py:178
    'scripts/check-deb-tar-parity.sh': ('DEB-TAR-PARITY: PASS \\(static\\) — (?P<n>[0-9]+) deb units \\+ [0-9]+ deb tools all reach the tarball \\([0-9]+ via REQUIRED_\\* loops, 0 allowlisted\\)', _n),   # scripts/check-deb-tar-parity.sh:196
    'scripts/check-sampleci-embed-loopback-only.sh': ('check-sampleci-embed-loopback-only: OK \\(no nginx config references port 9010 — (?P<n>[0-9]+) config\\(s\\) examined\\)', _n),   # scripts/check-sampleci-embed-loopback-only.sh:128
    'scripts/check-migration-safety.py': ('MIGRATION-SAFETY VERDICT=PASS parsed=[0-9]+ baseline=[0-9]+ checked=(?P<n>[1-9][0-9]*) violations=0 exempt=[0-9]+', _n),   # scripts/check-migration-safety.py:960
    'scripts/check-no-sql-feature-flip.sh': ('SQL-FEATURE-FLIP VERDICT=PASS scanned=(?P<n>[0-9]+) hits=0 allowlisted=0', _n),   # scripts/check-no-sql-feature-flip.sh:113
    'scripts/check-vector-ocr-doc-claims.sh': ('VECTOR-OCR-DOC-CLAIMS VERDICT=PASS', lambda m: 1),   # scripts/check-vector-ocr-doc-claims.sh:150
    'scripts/p4-mdbook-summary-validator.sh': ('ALL PASS — every mdbook is 1:1 between SUMMARY \\+ on-disk\\.', lambda m: 1),   # scripts/p4-mdbook-summary-validator.sh:266
    'scripts/test-build-update-iso.sh': ('test-build-update-iso: (?P<n>[5-9][0-9]|[1-9][0-9]{2,}) passed, 0 failed', _n),   # scripts/test-build-update-iso.sh:297
    'scripts/test-pipe-grep-sweep.sh': ('PASS', lambda m: 1),   # scripts/test-pipe-grep-sweep.sh:84
    'scripts/test-redis-auth.sh': ('TEST-REDIS-AUTH PASS', lambda m: 1),   # scripts/test-redis-auth.sh:277
    'deploy/test-connection-egress-classify.sh': ('CLASSIFY-TESTS PASS n=(?P<n>[1-9][0-9]*)', _n),   # deploy/test-connection-egress-classify.sh last line (L4 #85440 12 Dec; fail form 'CLASSIFY-TESTS FAIL bad=N n=N' never matches)
    'scripts/buildtrain/rr/test-slotpick.sh': ('TEST-SLOTPICK PASS', lambda m: 1),   # scripts/buildtrain/rr/test-slotpick.sh:48
    'scripts/check-bench-vector-tests.sh': ('check-bench-vector-tests: PASS: every test binary ran and passed \\(floor 4 binaries\\)\\.', lambda m: 1),   # scripts/check-bench-vector-tests.sh:95
    'scripts/check-chat-tests.py': ('CHAT-TESTS VERDICT=PASS files=(?P<files>[0-9]+)/(?P=files) passed=(?P<n>[0-9]+) failed=0 skipped=(?P<skipped>[0-9]+)', _n),   # scripts/check-chat-tests.py:56
    'scripts/check-config-db-settings.sh': ('OK: every curated security-critical DB setting is present in code AND documented\\.', lambda m: 1),   # scripts/check-config-db-settings.sh:170
    'scripts/check-embed-budget-parity.sh': ('EMBED-BUDGET-PARITY: OK — engine DEFAULT_MAX_TOTAL_MODEL_BYTES=(?P<total>[0-9]+), DEFAULT_MAX_MODEL_BYTES=(?P<model>[0-9]+); (?P<n>[0-9]+) API-side \\.rs files, deploy/sampleci/sampleci-embed\\.env and 3 model-pack scripts agree', _n),   # scripts/check-embed-budget-parity.sh:188
    'scripts/check-harness-env-overrides.py': ('OK: all (?P<n>[0-9]+) harness overrides are declared, (?P<permissive>[0-9]+) of them MORE PERMISSIVE than shipped\\. Declaring is not approving — it is so the next author knows which defaults their tests cannot see\\.', _n),   # scripts/check-harness-env-overrides.py:268
    'scripts/check-nas-key-hygiene.py': ('NAS KEY-HYGIENE GATE: PASS \\(no key-escape / key-in-log / override-comment on smb/ — (?P<n>[0-9]+) file\\(s\\) scanned\\)', _n),   # scripts/check-nas-key-hygiene.py:244
    'scripts/check-node-identity-readers.py': ('OK: no file started reaching for the ambiguous node identity\\.', lambda m: 1),   # scripts/check-node-identity-readers.py:155
    'scripts/check-spill-cipher-tests.sh': ('SPILL-CIPHER VERDICT=PASS', lambda m: 1),   # scripts/check-spill-cipher-tests.sh:166
    'scripts/check-vector-security-suite-manifest.py': ('RESULT: ok', lambda m: 1),   # scripts/check-vector-security-suite-manifest.py:566
    'scripts/test-admin-manual-firewall-claims.sh': ('OK: no doc credits the provisioner with a firewall it does not install', lambda m: 1),   # scripts/test-admin-manual-firewall-claims.sh:88
    'scripts/test-sampleci-unit-waits-for-first-start.sh': ('TEST-SAMPLECI-UNIT-WAITS PASS \\((?P<n>[0-9]+) checks\\)', _n),   # scripts/test-sampleci-unit-waits-for-first-start.sh:58
    'scripts/test-pipefail-negated-grep.sh': ('RESULT PASS scanned=(?P<n>[0-9]+) rev=worktree', _n),   # scripts/test-pipefail-negated-grep.sh:147
    'scripts/test-regen-bake-snakeoil-postinst.sh': ('VERDICT=PASS', lambda m: 1),   # scripts/test-regen-bake-snakeoil-postinst.sh:198
    'deploy/tests/test-pseudonym-key-wiring.sh': ('PASS', lambda m: 1),   # deploy/tests/test-pseudonym-key-wiring.sh:64
    'scripts/check-argv-secret-expansions.py': ('ARGV-SECRETS VERDICT=PASS files=[0-9]+ expansions=(?P<n>[0-9]+) findings=0', _n),   # scripts/check-argv-secret-expansions.py:202
    'scripts/check-canary-baseline-arm.sh': ('PASS: the masking-OFF baseline found the canaries \\((?P<n>[0-9]+) tests\\) — the §33 falsification arm is live', _n),   # scripts/check-canary-baseline-arm.sh:47
    'scripts/check-fips-claim-wording.sh': ('OK: (?P<n>[0-9]+) files scanned \\(served \\.rs: sampleci-mcp [0-9]+, included [0-9]+, manifest [0-9]+, password-policy [0-9]+, runtime [0-9]+, sample_project-api [0-9]+\\), no FIPS certified/validated/compliant, #4816, end-to-end encryption, NIST-compliance claim or 800-63-4 draft citation; [0-9]+ ALLOW entries matched; approved phrase present in [0-9]+ strings', _n),   # scripts/check-fips-claim-wording.sh:692
    'scripts/check-loopback-port-uniqueness.sh': ('PORT-UNIQUENESS VERDICT=PASS services=(?P<n>[89]|[1-9][0-9]+) ports=[0-9]+ pairings=[0-9]+', _n),   # scripts/check-loopback-port-uniqueness.sh:185
    'scripts/check-migrations-immutable.sh': ('MIGRATIONS-IMMUTABLE VERDICT=PASS', lambda m: 1),   # scripts/check-migrations-immutable.sh:217
    'scripts/check-ner-sidecar-fips-graph.sh': ('NER-SIDECAR-FIPS VERDICT=PASS mode=full targets=(?P<n>[0-9]+) findings=0 deny_exit=0 ring=0 rustls=0 ureq=0 edges=normal,build pins=ok gline=present fips=present', _n),   # scripts/check-ner-sidecar-fips-graph.sh:43
    'scripts/check-python-version-floor.py': ('OK: every gate script parses on python 3\\.7\\.', lambda m: 1),   # scripts/check-python-version-floor.py:411
    'scripts/check-telemetry-redaction.py': ('TELEMETRY REDACTION GATE: PASS \\(no forbidden token on any emission site — (?P<n>[0-9]+) \\.rs file\\(s\\) across 2 root\\(s\\)\\)', _n),   # scripts/check-telemetry-redaction.py:219
    'scripts/collate-doc-fragments.py': ('DOC-FRAGMENTS VERDICT=PASS docs=3 pending=[0-9]+', lambda m: 1),   # scripts/collate-doc-fragments.py:250
    'scripts/test-admin-manual-ExampleOrg-text.sh': ('ALL PASS', lambda m: 1),   # scripts/test-admin-manual-ExampleOrg-text.sh:67
    'scripts/test-portal-credential-secret.sh': ('ALL PASS', lambda m: 1),   # scripts/test-portal-credential-secret.sh:69
    'scripts/check-preview-manual-hold.sh': ('PREVIEW-MANUAL-HOLD PASS', lambda m: 1),   # scripts/check-preview-manual-hold.sh:135 at 2f63ae9f (#85863; n<1 exits 2 NO DATA at :132; any bad page exits 1 FAIL at :134; reads no env)
    'scripts/test-check-preview-manual-hold.sh': ('test-check-preview-manual-hold: (?P<n>1[6-9]|[2-9][0-9]|[1-9][0-9]{2,}) passed, 0 failed', _n),   # scripts/test-check-preview-manual-hold.sh:71 at 2f63ae9f (#85863; exit 0 only when fails=0 and pass>=16 (:72); reads no env)
}
for _g in GATE_OUT_V3: GATE_SUCCESS_MAP_V2.pop(_g)   # observer 12:07: OUT (reason in GATE_OUT_V3)
# L9 10 Dec (sweep-gates/GAPS.md + proposals.py, staged in stage-smap): observer YES (delegated; not the Captain's words), via XO:
#   "the 2 ruled entries, the 27 SELFTEST_STRICT lines, and only the V2 entries whose line carries a real count. Each needs rc=0
#   AND count > 0, a GATE_ENV_DENY_V2 review, and fixtures both ways (the FAIL line, rc≠0 and '0 checked' never credit). After the
#   cut: the count-less entries, the trailer fix and the 15 script changes."
# V2 below: each line carries a count the script measures (a zero count refuses in the wrapper: n < 1), each credited the REAL
# latest green row in the sweep (verified.json). Ruled entry (a) is check-no-ignore-allowlist.sh ("all 0 row(s)" refuses). Ruled
# entry (b), check-test-migration-runner.py, is NOT here: its line carries no case count and no GATEEV field counts its "  [PASS]"
# lines (checks 0, tests 0), so ">= 1 case" is not expressible without a script change (cases=N) or a collector change.
# Deny lists: the env census of each script at 0a6af258 (stage-smap/DENY-REVIEW.md). Fixture: stage-smap/test-smap.sh.
_SMAP_V2 = {
    '.claude/hooks/skillgate-test.sh': ('=== skillgate self-test: (?P<n>[0-9]+) passed, 0 failed ===', _n),   # .claude/hooks/skillgate-test.sh:540 at 0a6af258
    'deploy/test-units-systemd255.sh': ('test-units-systemd255\\.sh: (?P<n>[0-9]+) units checked with systemd 255 \\([^)]*\\), 0 refused or warned about', _n),   # deploy/test-units-systemd255.sh:22,116 at 0a6af258
    'scripts/brand/check-manual-assets.py': ('check-manual-assets: (?P<n>[0-9]+) references checked, 0 broken: OK', _n),   # scripts/brand/check-manual-assets.py:455,459 at 0a6af258
    'scripts/check-classification-doc-claims.py': ('CLASSIFICATION-DOC-CLAIMS VERDICT=PASS checked=(?P<n>[0-9]+) failed=0 baselined=[0-9]+ stale_baseline=[0-9]+ disarmed=0 arms=\\S+ selftest=PASS ratchet=checked sha_check=on', _n),   # scripts/check-classification-doc-claims.py:36,1145 at 0a6af258
    'scripts/check-config-dir-posture.sh': ('PASS: all (?P<n>[0-9]+) guarded config directories are non-world-traversable\\.', _n),   # scripts/check-config-dir-posture.sh:112 at 0a6af258
    'scripts/check-e2e-test-aid-not-in-release.sh': ('E2E-AID-RELEASE VERDICT=PASS checks=(?P<n>[0-9]+) failed=0', _n),   # scripts/check-e2e-test-aid-not-in-release.sh:13,66 at 0a6af258
    'scripts/check-sampleci-embed-no-mmap.sh': ('check-sampleci-embed-no-mmap: OK \\(no mmap symbols, no crypto — (?P<n>[0-9]+) \\.rs file\\(s\\) in src/ \\+ tests/ \\+ Cargo\\.toml scanned in tools/sampleci-embed; vendor/ and target/ out of scope\\)', _n),   # scripts/check-sampleci-embed-no-mmap.sh:171 at 0a6af258
    'scripts/check-install-config-keys.sh': ('OK: all (?P<n>[0-9]+) security-critical install/bootstrap keys are documented in INSTALL-KEYS\\.md\\.', _n),   # scripts/check-install-config-keys.sh:190 at 0a6af258
    'scripts/check-mcp-contract-doc-sync.py': ('mcp-contract doc-sync: contract=\\S+/backend/crates/sampleci-mcp/src/contract\\.rs \\((?P<n>[0-9]+) tools\\) doc=\\S+/Documentation/PLANS/mcp-server/MCP-CONTRACT\\.md \\((?P<d>[0-9]+) rows\\) — OK \\(tool set, required/optional sets, enum values, hints, coarse perms and sources all agree; [0-9]+ allowlisted Source presentation\\(s\\): [^)]*\\)', lambda m: _n(m) if _n(m) == _n(m, 'd') else 0),   # scripts/check-mcp-contract-doc-sync.py:604 at 0a6af258
    'scripts/check-metric-cardinality.py': ('METRIC CARDINALITY GATE: PASS \\(no high-cardinality id on any metric label — (?P<n>[0-9]+) \\.rs file\\(s\\) across (?P<r>[0-9]+) root\\(s\\)\\)', lambda m: _n(m) if _n(m, 'r') >= 1 else 0),   # scripts/check-metric-cardinality.py:138 at 0a6af258
    'scripts/check-no-ignore-allowlist.sh': ('PASS: all (?P<n>[0-9]+) row\\(s\\) of scripts/lane-ignored-tests\\.tsv name an existing, allowlisted, still-#\\[ignore\\]d binary\\.', _n),   # scripts/check-no-ignore-allowlist.sh:269 at 0a6af258
    'scripts/check-reference-front-routes.sh': ('FRONT-ROUTES VERDICT=PASS files=(?P<n>[0-9]+)', _n),   # scripts/check-reference-front-routes.sh:49,158,160 at 0a6af258
    'scripts/check-vector-c4-manifest-expectation.sh': ('check-vector-c4-manifest-expectation: OK \\((?P<n>[0-9]+) per-RPC §2 expectation\\(s\\) agree with the manifest\\)\\.', _n),   # scripts/check-vector-c4-manifest-expectation.sh:159 at 0a6af258
    'scripts/gen-vector-wire-reference.py': ('gen-vector-wire-reference: OK — (?P<n>[0-9]+) page\\(s\\) match the dispositions manifest', _n),   # scripts/gen-vector-wire-reference.py:366 at 0a6af258
    'scripts/nightly/private-redis.sh': ('PRIVATE-REDIS-SELFTEST VERDICT=PASS cases=(?P<n>[0-9]+) failed=0', _n),   # scripts/nightly/private-redis.sh:193,195,205+5 at 0a6af258
    'scripts/nightly/remote-lane.sh': ('REMOTE-LANE-SELFTEST VERDICT=PASS cases=(?P<n>[0-9]+) failed=0', _n),   # scripts/nightly/remote-lane.sh:225,363,364+1 at 0a6af258
    'scripts/release-ledger.sh': ('PASS: ledger ok \\((?P<n>[0-9]+) row\\(s\\), last [0-9]+, NEXT [0-9]+\\)', _n),   # scripts/release-ledger.sh:127 at 0a6af258
    'scripts/test-build-vm-queue.sh': (r'mutants: all caught', lambda m: 1),   # L9 13 Dec VMQ (XO, hole 1): ONLY the --mutants run's last line (:53, after the arms pass and all four mutants are caught); a bare run ends 'N passed, 0 failed' and is refused
    'scripts/ExampleOrg-io-feature-battery.sh': ('SELF-TEST: PASS \\((?P<n>[0-9]+) arms, 0 failures\\) — the battery can go red\\.', _n),   # scripts/ExampleOrg-io-feature-battery.sh:1771 at 0a6af258
    'scripts/test-bake-addon-staging.sh': ('(?P<n>[0-9]+) passed, 0 failed', _n),   # scripts/test-bake-addon-staging.sh:245 at 0a6af258
    'scripts/test-bake-capkill.sh': ('(?P<n>[0-9]+) passed, 0 failed', _n),   # scripts/test-bake-capkill.sh:121 at 0a6af258
    'scripts/test-bake-ner-licence.sh': ('(?P<n>[0-9]+) passed, 0 failed', _n),   # scripts/test-bake-ner-licence.sh:119 at 0a6af258
    'scripts/test-bake-release-set.sh': ('RESULT: (?P<n>[0-9]+) passed, 0 failed', _n),   # scripts/test-bake-release-set.sh:124 at 0a6af258
    'scripts/test-bootstrap-lakekeeper-catalog-key.sh': ('RESULT: (?P<n>[0-9]+)/(?P<t>[0-9]+) passed', lambda m: _n(m) if _n(m) == _n(m, 't') else 0),   # scripts/test-bootstrap-lakekeeper-catalog-key.sh:151 at 0a6af258
    'scripts/test-bootstrap-lakekeeper-library-description.sh': ('BOOTSTRAP-LIBRARY-DESCRIPTION VERDICT=PASS checks=(?P<n>[0-9]+)', _n),   # scripts/test-bootstrap-lakekeeper-library-description.sh:52,53 at 0a6af258
    'scripts/test-build-deployments-ExampleOrg-release.sh': ('TEST-BD-EXAMPLEORG: (?P<n>[0-9]+) passed, 0 failed', _n),   # scripts/test-build-deployments-ExampleOrg-release.sh:77,147 at 0a6af258
    'scripts/test-build-sampleci-package-chat-stamp.sh': ('chat-stamp: (?P<n>[0-9]+)/(?P<t>[0-9]+) PASS', lambda m: _n(m) if _n(m) == _n(m, 't') else 0),   # scripts/test-build-sampleci-package-chat-stamp.sh:47,263,264 at 0a6af258
    'scripts/test-build-sampleci-package-ExampleOrg-release.sh': ('TEST-EXAMPLEORG-RELEASE: (?P<n>[0-9]+) passed, 0 failed', _n),   # scripts/test-build-sampleci-package-ExampleOrg-release.sh:62,106 at 0a6af258
    'scripts/test-build-nocloud-iso-site-options.sh': ('VERDICT=PASS arms=(?P<n>[0-9]+) floor=(?P<f>[0-9]+)', lambda m: _n(m) if _n(m) >= _n(m, 'f') >= 1 else 0),   # scripts/test-build-nocloud-iso-site-options.sh:14,20,153 at 0a6af258
    'scripts/test-check-no-source-in-release.sh': ('test-check-no-source-in-release: (?P<n>[0-9]+) passed, 0 failed', _n),   # scripts/test-check-no-source-in-release.sh:105 at 0a6af258
    'scripts/test-cluster-software.sh': ('PASS: (?P<n>[0-9]+) checks \\(single node has no cluster software; cluster node has all of it; members never stripped\\)', _n),   # scripts/test-cluster-software.sh:437 at 0a6af258
    'scripts/test-deploy-set-no-internal-refs.sh': ('DEPLOY-SET-NO-INTERNAL-REFS VERDICT=PASS files=(?P<n>[0-9]+)', _n),   # scripts/test-deploy-set-no-internal-refs.sh:163,164 at 0a6af258
    'scripts/test-dev-iceberg-overlap-400.sh': ('(?P<n>[0-9]+) passed, 0 failed', _n),   # scripts/test-dev-iceberg-overlap-400.sh:45 at 0a6af258
    'scripts/test-first-boot-cloudinit-wait.sh': ('VERDICT=PASS arms=(?P<n>[0-9]+) floor=(?P<f>[0-9]+)', lambda m: _n(m) if _n(m) >= _n(m, 'f') >= 1 else 0),   # scripts/test-first-boot-cloudinit-wait.sh:11,17,76 at 0a6af258
    'scripts/test-first-boot-public-endpoints.sh': ('VERDICT=PASS arms=(?P<n>[0-9]+) floor=(?P<f>[0-9]+)', lambda m: _n(m) if _n(m) >= _n(m, 'f') >= 1 else 0),   # scripts/test-first-boot-public-endpoints.sh:17,28,140 at 0a6af258
    'scripts/test-front-private-paths.py': ('FRONT-PRIVATE-PATHS VERDICT=PASS fronts=(?P<f>[0-9]+) arms=(?P<n>[0-9]+) failed=0', lambda m: _n(m) if _n(m, 'f') >= 1 else 0),   # scripts/test-front-private-paths.py:26,393,396 at 0a6af258
    'scripts/test-sampleci-name-apply.sh': ('VERDICT=PASS \\((?P<n>[0-9]+)/(?P<t>[0-9]+)\\)', lambda m: _n(m) if _n(m) == _n(m, 't') else 0),   # scripts/test-sampleci-name-apply.sh:18,24,199 at 0a6af258
    'scripts/test-image-root-lock.sh': ('VERDICT=PASS arms=(?P<n>[0-9]+) floor=(?P<f>[0-9]+)', lambda m: _n(m) if _n(m) >= _n(m, 'f') >= 1 else 0),   # scripts/test-image-root-lock.sh:157 at 0a6af258
    'scripts/test-nginx-frontdoor-log-redaction.sh': ('NGINX-LOG-REDACTION VERDICT=PASS confs=(?P<c>[0-9]+) checks=(?P<n>[0-9]+)', lambda m: _n(m) if _n(m, 'c') >= 1 else 0),   # scripts/test-nginx-frontdoor-log-redaction.sh:256,257 at 0a6af258
    'scripts/test-postinst-catalog-account-adopt.sh': ('test-postinst-catalog-account-adopt: (?P<n>[0-9]+)/(?P<t>[0-9]+) passed', lambda m: _n(m) if _n(m) == _n(m, 't') else 0),   # scripts/test-postinst-catalog-account-adopt.sh:113 at 0a6af258
    'scripts/test-wal-archive-conf.sh': (r'^wal-archive-conf: (?P<n>[1-9][0-9]*)/(?P=n) passed, 0 failed$', lambda m: _n(m) if _n(m) >= 10 else 0),   # .99 L9 17 Dec #87048 (observer YES): its own PASS descriptions name skip/nothing to (A6, A8), so GATE-INVERT's vacuity screen can never pass it; 10 = its arms at d424c3eb
    'scripts/test-provision-appliance.sh': ('VERDICT=PASS arms=(?P<n>[0-9]+) floor=(?P<f>[0-9]+)', lambda m: _n(m) if _n(m) >= _n(m, 'f') >= 1 else 0),   # scripts/test-provision-appliance.sh:18,26,354 at 0a6af258
    'scripts/test-provision-keeps-release-set.sh': ('RESULT: (?P<n>[0-9]+) passed, 0 failed', _n),   # scripts/test-provision-keeps-release-set.sh:190 at 0a6af258
}
_SMAP_CMD_V2 = {
    'scripts/brand/check-manual-assets.py': 'env -C \\.\\. python3 scripts/brand/check-manual-assets\\.py --build',
    'scripts/gen-vector-wire-reference.py': 'env -C \\.\\. python3 scripts/gen-vector-wire-reference\\.py --check',
    'scripts/nightly/private-redis.sh': 'bash (?:\\.\\./)?scripts/nightly/private-redis\\.sh selftest',
    'scripts/nightly/remote-lane.sh': 'bash (?:\\.\\./)?scripts/nightly/remote-lane\\.sh --self-test',
    'scripts/release-ledger.sh': 'env -C \\.\\. bash scripts/release-ledger\\.sh check',
    'scripts/test-build-vm-queue.sh': 'env -C \\.\\. bash scripts/test-build-vm-queue\\.sh --mutants',   # L9 13 Dec VMQ: the exact --mutants command, the local-gates.tsv args
    'scripts/ExampleOrg-io-feature-battery.sh': 'bash (?:\\.\\./)?scripts/ExampleOrg-io-feature-battery\\.sh --self-test',
}
_SMAP_DENY_V2 = {
    '.claude/hooks/skillgate-test.sh': ["SG_*", "SKILLGATE_*", "NOSTROMO_SKILLGATE", "NOSTROMO_PILOT", "NOSTROMO_PILOT_MARKER", "NOSTROMO_BUILD_TRAIN_ONLY*", "BUILD_TRAIN_DIR", "GH_TOKEN", "GITHUB_TOKEN", "GH_CONFIG_DIR"],
    'deploy/test-units-systemd255.sh': ["SAMPLECI_SYSTEMD255_CACHE", "XDG_CACHE_HOME"],
    'scripts/brand/check-manual-assets.py': ["MDBOOK", "MDBOOK_*"],
    'scripts/check-classification-doc-claims.py': [],
    'scripts/check-config-dir-posture.sh': ["HELPER"],
    'scripts/check-e2e-test-aid-not-in-release.sh': ["CHECK_PROFILE", "CARGO_TARGET_DIR"],
    'scripts/check-sampleci-embed-no-mmap.sh': [],
    'scripts/check-install-config-keys.sh': [],
    'scripts/check-mcp-contract-doc-sync.py': [],
    'scripts/check-metric-cardinality.py': ["SAMPLECI_TELEMETRY_GATE_CRATE_ROOTS", "SAMPLECI_TELEMETRY_*"],
    'scripts/check-no-ignore-allowlist.sh': ["LANE_IGNORED_TSV", "WORKSPACE_TOML"],
    'scripts/check-reference-front-routes.sh': [],
    'scripts/check-vector-c4-manifest-expectation.sh': ["SAMPLECI_VC4_*"],
    'scripts/gen-vector-wire-reference.py': [],
    'scripts/nightly/private-redis.sh': ["PRIVATE_REDIS_*"],
    'scripts/nightly/remote-lane.sh': ["REMOTE_LANE_*", "STUB_*", "FSL_REDIS_SLOT_BASE", "FSL_SLOTS", "FSL_TRIM_DEBUG_BEFORE_RELEASE", "PRIVATE_REDIS_*", "SAMPLECI_GATE_ALLOW_SKIP", "SAMPLECI_TEST_REDIS", "DATABASE_URL"],
    'scripts/release-ledger.sh': ["RELEASE_LEDGER_DIR"],
    'scripts/test-build-vm-queue.sh': ["TEST_BVM_*"],   # L9 13 Dec VMQ: TEST_BVM_PROG redirects the program under test (:13); TEST_BVM_QUIET/TMP ride along
    'scripts/ExampleOrg-io-feature-battery.sh': ["SAMPLECI_FEATURES_SETTLE_SECS", "SAMPLECI_VECTOR_TEXT_WAIT_SECS"],
    'scripts/test-bake-addon-staging.sh': ["SAMPLECI_*", "BAKE_*", "OCR_*", "LLM_*", "GWCIDR", "GW_BOXKEY_FILES", "EXAMPLEORG_GW_ETC", "EGRESS_APT_D", "DEB_PATH"],
    'scripts/test-bake-capkill.sh': ["SAMPLECI_*", "SHOW_NO_KILL", "SHOW_REPLACED", "DROPIN_DIR", "BAKE_*", "EXAMPLEORG_GW_ETC", "EGRESS_APT_D"],
    'scripts/test-bake-ner-licence.sh': ["SAMPLECI_*", "NER_*", "BAKE_*", "EXAMPLEORG_GW_ETC", "EGRESS_APT_D"],
    'scripts/test-bake-release-set.sh': ["SAMPLECI_*", "DEB_NAME", "BAKE_*", "EXAMPLEORG_GW_ETC", "EGRESS_APT_D"],
    'scripts/test-bootstrap-lakekeeper-catalog-key.sh': ["BOOTSTRAP_SCRIPT", "SAMPLECI_*", "LAKEKEEPER_*", "WAREHOUSE_CREDENTIAL_WRITTEN", "EXISTING_KEYS", "S3_REGION", "SAMPLE_STORAGE_S3_ENDPOINT"],
    'scripts/test-bootstrap-lakekeeper-library-description.sh': ["LAKEKEEPER_*", "SAMPLECI_*"],
    'scripts/test-build-deployments-ExampleOrg-release.sh': ["EXAMPLEORG_*", "RELEASE_LEDGER_DIR", "RELEASE_JSON", "SAMPLECI_*"],
    'scripts/test-build-sampleci-package-chat-stamp.sh': ["STEP1C_PROFILE", "STUB_*", "CHAT_*"],
    'scripts/test-build-sampleci-package-ExampleOrg-release.sh': ["EXAMPLEORG_*", "RELEASE_LEDGER_DIR", "SAMPLECI_*"],
    'scripts/test-build-nocloud-iso-site-options.sh': ["NOCLOUD_TEST_ROOT", "SAMPLECI_*", "HOSTNAME_OPT", "INSTANCE_ID_OPT", "SELF_DESTRUCT_HOURS"],
    'scripts/test-check-no-source-in-release.sh': ["BAKE_*", "SAMPLECI_*", "EXAMPLEORG_GW_ETC", "EGRESS_APT_D"],
    'scripts/test-cluster-software.sh': ["SAMPLECI_*", "STUB_*", "LK_PREV_VER"],
    'scripts/test-deploy-set-no-internal-refs.sh': [],
    'scripts/test-dev-iceberg-overlap-400.sh': [],
    'scripts/test-first-boot-cloudinit-wait.sh': ["CIWAIT_TEST_ROOT", "SAMPLECI_*"],
    'scripts/test-first-boot-public-endpoints.sh': ["EP_TEST_ROOT", "SAMPLECI_*"],
    'scripts/test-front-private-paths.py': ["FRONT_TEST_ROOT"],
    'scripts/test-sampleci-name-apply.sh': ["NAME_APPLY_HELPER", "NGINX_T_FAIL", "SAMPLECI_*"],
    'scripts/test-image-root-lock.sh': ["ROOT_LOCK_TEST_ROOT", "GETENT_UBUNTU", "SSHD_RUNDIR", "SAMPLECI_*"],
    'scripts/test-nginx-frontdoor-log-redaction.sh': ["NGINX_REFERENCE_CONF_DIR", "NGINX_IMAGE_FRONTDOOR_CONF"],
    'scripts/test-postinst-catalog-account-adopt.sh': ["POSTINST", "SAMPLECI_*"],
    'scripts/test-wal-archive-conf.sh': ["SAMPLECI_*"],   # .99: reads no env with defaults; builds its stubs under $W
    'scripts/test-provision-appliance.sh': ["SAMPLECI_*", "_SAMPLECI_*", "GW_FW", "GW_SSHD_ACT", "GWCONF", "APT_CONFIG", "DEB_PATH", "_ADDON_PRIVATE", "VD_*", "MF_*", "ST_*"],
    'scripts/test-provision-keeps-release-set.sh': ["SAMPLECI_*", "FAKE_PKGS", "DEB_PATH", "BAKE_*", "EXAMPLEORG_GW_ETC", "EGRESS_APT_D"],
}
assert not set(_SMAP_V2) & (set(GATE_SUCCESS_MAP_V2) | set(GATE_OUT_V3)), 'smap: a new V2 entry is already mapped or OUT'
assert set(_SMAP_V2) == set(_SMAP_DENY_V2) and set(_SMAP_CMD_V2) <= set(_SMAP_V2), 'smap: every new V2 entry has a deny review; pins only for new entries'
assert not set(_SMAP_DENY_V2) & set(GATE_ENV_DENY_V2) and not set(_SMAP_CMD_V2) & set(GATE_CMD_V2), 'smap: a deny list or pin already exists'
GATE_SUCCESS_MAP_V2.update(_SMAP_V2); GATE_CMD_V2.update(_SMAP_CMD_V2); GATE_ENV_DENY_V2.update(_SMAP_DENY_V2)
# L9 12 Dec (XO: a map entry, not a one-off; observer YES <placeholder> (delegated; not the Captain's words), via XO): the
# test-lane claim race test (#86290). Its last line (:231) is printf '== %d passed, %d failed, %d no data ==' after every arm;
# :232 exits 1 on any FAIL, :233 exits 2 on any NO DATA, :234 exit 0. The entry requires 0 failed AND 0 no data, and at least the
# 9 checks of the green l6gw16290-35542a58-j (C1-C8 + the stand-ins line); fewer counts 0. Bad=0 on that row, so the V2 path
# applies (bare command only: --script/--rounds/--runs refuse). Denied header words: C8_ROUNDS (:196; 0 makes C8 vacuous) and
# SAMPLECI_TEST_LANE* (test-lane.sh reads them; the test sets its own per run).
_RACE = 'scripts/test-lane-claim-race-test.sh'
assert _RACE not in GATE_SUCCESS_MAP_V2 and _RACE not in GATE_SUCCESS_MAP, 'race: already mapped'
GATE_SUCCESS_MAP_V2[_RACE] = (r'^== (?P<n>[1-9][0-9]*) passed, 0 failed, 0 no data ==$', lambda m: _n(m) if _n(m) >= 9 else 0)
GATE_ENV_DENY_V2[_RACE] = ['C8_ROUNDS', 'SAMPLECI_TEST_LANE*']
# L9 12 Dec (XO 16:2xZ: #86290 refused although 4 green rows ran it; install-first ruling, fixture pos+neg): the test-lane
# empty-DB test, the race test's sibling. Without an entry it fell to GATE-INVERT, whose vacuity screen hit its own PASS case
# "E7 SAMPLECI_TEST_LANE_EMPTY_DB=1 skips the migrator (0 tables)" (SKIP, 0 tables). Its last line (:175 at 47beae52) is printf
# '== %d passed, %d failed, %d no data ==' after E1-E7; :176 exits 1 on any FAIL, :177 exits 2 on any NO DATA (E3/E4 are NO DATA
# when PostgreSQL is unreachable). The entry needs 0 failed AND 0 no data AND at least the 7 checks. Denied header words:
# TEST_LANE_SCRIPT (:36 swaps the script under test) and SAMPLECI_TEST_LANE_EMPTY_DB (the switch E3/E7 set per run themselves).
_EMPTYDB = 'scripts/test-lane-empty-db-test.sh'
assert _EMPTYDB not in GATE_SUCCESS_MAP_V2 and _EMPTYDB not in GATE_SUCCESS_MAP, 'emptydb: already mapped'
GATE_SUCCESS_MAP_V2[_EMPTYDB] = (r'^== (?P<n>[1-9][0-9]*) passed, 0 failed, 0 no data ==$', lambda m: _n(m) if _n(m) >= 7 else 0)
GATE_ENV_DENY_V2[_EMPTYDB] = ['TEST_LANE_SCRIPT', 'SAMPLECI_TEST_LANE_EMPTY_DB']
# L9 12 Dec (#86247; observer YES <placeholder> (delegated; not the Captain's words), via XO): the verification-site build check.
# rr/script-serves.txt maps build.py and regenerate.sh to it (T:regenerate). Its only success line (regenerate.sh :76 at 43eed2aa)
# is printed after every check passed: build.py exit 0 (:61-63), a page count reported and index.html written (:66-70), and
# reported == pages == sources (find's own count, floor > 0; :71-74), then the script ends (exit 0 by set -e). Every failure path
# exits 1 or 2 with BUILD BROKEN / BUILD INCOMPLETE / COULD NOT LOOK. The entry requires pages == sources (backreference) and
# at least 1; the step must be exactly `bash Documentation/verification/site/regenerate.sh --check` (the scratch-dir check mode;
# without --check the script builds into the tree and prints "Done.", which never matches).
_REGEN = 'Documentation/verification/site/regenerate.sh'
assert _REGEN not in GATE_SUCCESS_MAP_V2 and _REGEN not in GATE_SUCCESS_MAP, 'regen: already mapped'
GATE_SUCCESS_MAP_V2[_REGEN] = (r'^VERIFICATION-SITE VERDICT=PASS pages=(?P<n>[1-9][0-9]*) sources=(?P=n)$', _n)
GATE_CMD_V2[_REGEN] = r'(?:env -C \.\. )?bash (?:\.\./)?Documentation/verification/site/regenerate\.sh --check'
# L9 12 Dec (#86260; observer ruling (3) (delegated; not the Captain's words), via XO): test-packages-apt's own verdict
# "VERDICT=PASS arms=N floor=F" credits N only when N >= F (fewer arms than its floor counts 0). Bare command only (V2 path).
_PKAPT = 'scripts/test-packages-apt.sh'
assert _PKAPT not in GATE_SUCCESS_MAP_V2 and _PKAPT not in GATE_SUCCESS_MAP, 'pkapt: already mapped'
GATE_SUCCESS_MAP_V2[_PKAPT] = (r'^VERDICT=PASS arms=(?P<n>[1-9][0-9]*) floor=(?P<f>[0-9]+)$', lambda m: _n(m) if _n(m) >= int(m.group('f')) else 0)
# L9 16 Dec (#86949, and #86952 stacked on it): the install feature-units test. Without an entry it fell to GATE-INVERT, whose
# vacuity screen hit two of its own PASS lines ("I fresh, sampleci.service not running", "R systemd not running"). Its only success
# line (scripts/test-postinst-feature-units.sh, last block at 6f313c44) is printed when fails == 0, then exit 0; every arm and
# every mutant that does not hold calls fail(), a missing helper fails, a missing postinst / build prints NO-DATA and exits 2.
# Bare command only (V2 path). Denied header words: the helper's two seams, which the test sets per case itself.
_FUNITS = 'scripts/test-postinst-feature-units.sh'
assert _FUNITS not in GATE_SUCCESS_MAP_V2 and _FUNITS not in GATE_SUCCESS_MAP, 'funits: already mapped'
GATE_SUCCESS_MAP_V2[_FUNITS] = (r'^FEATURE-UNITS VERDICT=PASS$', lambda m: 1)
# L9 16 Dec (#87135; observer YES on condition: PASS unreachable with a check skipped): the licence-refresh unit test is a
# security gate (rr/security-gates.txt :163), so GATE-INVERT will not credit it. At 90c90f96 its only success line is printed
# when fail == 0, the sudo-rs arm ran and checks == 6, then exit 0; FAIL exits 1, classic sudo NOT-EXERCISED exits 3, a failed
# probe or a short count COULD-NOT-LOOK exits 2, each on its own last line. Bare command only (V2 path).
_LRUNIT = 'scripts/test-licence-refresh-unit-sudo.sh'
assert _LRUNIT not in GATE_SUCCESS_MAP_V2 and _LRUNIT not in GATE_SUCCESS_MAP, 'lrunit: already mapped'
GATE_SUCCESS_MAP_V2[_LRUNIT] = (r'^LICENCE-REFRESH-UNIT PASS checks=6$', lambda m: 6)
GATE_ENV_DENY_V2[_FUNITS] = ['SAMPLECI_AGENTS_JSON', 'SAMPLECI_SYSTEMD_RUNDIR']
# L9 21 Dec (#88236 43894842; XO word 15:2xZ, observer 02:23 AEDT 22 Dec via XO (delegated; not the Captain words), conditions:
# THAT script only, the WHOLE line exactly, rc 0 still required): a security gate (rr/security-gates.txt), so GATE-INVERT will
# not credit it, and its success line ALL PASS is no rule known verdict (v1: last verdict line is not its own PASS (none)).
# At 43894842 :178 prints ALL PASS only when fail=0, :179 exits 1 otherwise, every COULD NOT LOOK path exits 2. The v2 path keeps
# rc 0, bad 0, sbad 0, src=repo and the bare command; the outermost layer below also needs >= PGPWSUDO_MIN_CHECKS PASS lines
# (its 7 arms at 43894842; XO: checks > 0). Fixture: stage-pgpw/t.py (real l6zn/cover rows + negatives).
_PGPWSUDO = 'scripts/test-no-secret-through-sudo-pg-password.sh'
assert _PGPWSUDO not in GATE_SUCCESS_MAP_V2 and _PGPWSUDO not in GATE_SUCCESS_MAP, 'pgpwsudo: already mapped'
GATE_SUCCESS_MAP_V2[_PGPWSUDO] = (r'^ALL PASS$', lambda m: 1)
PGPWSUDO_MIN_CHECKS = 7
# L9 21 Dec #88247 (observer 03:41 AEDT 22 Dec via XO, delegated; not the Captain words): two more whole-line entries, one script
# each, rc 0 / bad 0 / sbad 0 / src=repo / bare command kept by the v2 path. (1) test-runuser-clears-env.sh ends on its VERDICT=PASS line only
# when fail=0 (exit 1 otherwise, 2 = could not look); the outermost layer below also needs >= RSENV_MIN_CHECKS PASS lines (its 21
# arms at 0175b86b). (2) deploy/test-sampleci-iceberg-reconcile.sh: its exact final line with its 33 cases pinned (it exits 2 below
# 33). Observer 03:49: from 46925eb8 its last line is VERDICT=PASS checks=N failed=0 (N >= 21, and the collector count >= 21). Both: exactly ONE step command line (two identical commands refuse). Fixture: stage-rsenv/t.py.
_RSENV = 'scripts/test-runuser-clears-env.sh'
RSENV_MIN_CHECKS = 21
_ICEREC = 'deploy/test-sampleci-iceberg-reconcile.sh'
for _g in (_RSENV, _ICEREC): assert _g not in GATE_SUCCESS_MAP_V2 and _g not in GATE_SUCCESS_MAP, 'rsenv: already mapped'
GATE_SUCCESS_MAP_V2[_RSENV] = (r'^VERDICT=PASS checks=(?P<n>[1-9][0-9]*) failed=0$', lambda m: _n(m) if _n(m) >= RSENV_MIN_CHECKS else 0)
# L9 24 Dec #89133 (observer standing floor-pin ruling 16 Dec: a floor going UP): the script holds 42 cases at e8685c54 (RAN must be 42,
# :215, else exit 2 with another last line); 33 stays for main until #89133 lands. run and pass must be the same number, 0 failed.
GATE_SUCCESS_MAP_V2[_ICEREC] = (r'^cases run=(?P<n>33|42) pass=(?P=n) fail=0$', lambda m: int(m.group('n')))

# L9 26 Dec #90643 (observer YES <via XO>; delegated, not the Captain's words): check-sampleci-llm-addon.sh is a security gate, so GATE-INVERT
# will not credit it. At 9acfd760 its last line is VERDICT=PASS only when no arm failed (exit 1 with FAIL otherwise, 2 with NO-DATA for a
# missing tool or too few arms). Its 37 arms without the optional P9 are all unconditional, so fewer than 37 means one did not run. Main's
# older script holds fewer and stays uncredited, as before. rc 0 / bad 0 / sbad 0 / src=repo / bare command by the v2 path, one step
# command by the layer below. Denied header words: the seams of the script, of its stand-ins and of the switch. Fixture: stage-llmadd/t.py.
_LLMADD = 'scripts/check-sampleci-llm-addon.sh'
LLMADD_MIN_ARMS = 37
assert _LLMADD not in GATE_SUCCESS_MAP_V2 and _LLMADD not in GATE_SUCCESS_MAP and _LLMADD not in GATE_ENV_DENY_V2, 'llmadd: already mapped'
GATE_SUCCESS_MAP_V2[_LLMADD] = (r'^SAMPLECI-LLM-ADDON VERDICT=PASS arms=(?P<n>[1-9][0-9]*)$', lambda m: _n(m) if _n(m) >= LLMADD_MIN_ARMS else 0)
GATE_ENV_DENY_V2[_LLMADD] = ['SAMPLECI_LLM_*', 'SYSTEMCTL', 'NO_START', 'NO_SOCKET', 'INF_ACTIVE', 'LLM_ACTIVE', 'AGAIN', 'STATE', 'DIED', 'HEALTH']   # not WAIT: every row header holds that word, and it only sets how many seconds the switch waits

# L9 27 Dec DLR (observer 04:01 and 04:01:43 AEDT via XO; delegated, not the Captain's words): the two deploy-lane-refusal tests, whose own
# end line is "deploy-lane-refusal-test (cfn): PASS" / "(azure): PASS". That line also ends a run whose real aws / az was missing, so it
# credits only together with the test's "  ok   REAL CLI: " lines (the layer at _gate_evidence_v7). Being mapped here also takes both
# out of GATE-INVERT, which would have credited a skip worded without a flagged word. rc 0 / bad 0 / sbad 0 / src=repo / bare command by
# the v2 path. Denied header words: the tests' own seams. Fixture: stage-dlr/t.py.
_DLR = {'deploy/cloudformation/tests/deploy-lane-refusal-test.sh': 'cfn', 'deploy/azure/tests/deploy-lane-refusal-test.sh': 'azure'}
DLR_MIN_REAL = 2   # distinct "  ok   REAL CLI: " lines a full run prints (both scripts on main f5413d70); BASELINE is another line
for g_ in _DLR:
    assert g_ not in GATE_SUCCESS_MAP_V2 and g_ not in GATE_SUCCESS_MAP and g_ not in GATE_ENV_DENY_V2, 'dlr: already mapped'
    GATE_SUCCESS_MAP_V2[g_] = (r'^deploy-lane-refusal-test \(%s\): PASS$' % _DLR[g_], lambda m: 1)
    GATE_ENV_DENY_V2[g_] = ['SAMPLECI_EVX_HOOK', 'REAL_AWS', 'REAL_AZ', 'STUB_*', 'TD_CONFIRM']

# L9 27 Dec PIN3 (observer 11:01:21, 11:13:45, 11:16:32 and 11:19:29 AEDT via XO / optimiser; delegated, not the Captain's words): three gates run a
# pinned program the build machine does not have, so their one command names PATH. Each credits only for that whole command, both ends
# anchored (the bare one no longer does), and only with the launcher's own whole line about the program's bytes before the PASS line (the
# layer at _gate_evidence_v8). scripts/test-secrets-gate.sh (#90827) is a security gate and gets its own PASS line here: its 26 arms are
# the floor, and blocked + allowed must be arms. rc 0 / bad 0 / sbad 0 / src=repo by the v2 path. Fixture: stage-pin3/t.py.
_SECGATE = 'scripts/test-secrets-gate.sh'
SECGATE_MIN_ARMS = 26
_PIN3 = {_SECGATE: 'PATH=/home/builduser/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin bash ../scripts/test-secrets-gate.sh',
         'deploy/cloudformation/tests/deploy-lane-refusal-test.sh': 'PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/home/builduser/opt/cloud-cli-aws2.31.35-az2.90.0/bin bash ../deploy/cloudformation/tests/deploy-lane-refusal-test.sh',
         'deploy/azure/tests/deploy-lane-refusal-test.sh': 'PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/home/builduser/opt/cloud-cli-aws2.31.35-az2.90.0/bin bash ../deploy/azure/tests/deploy-lane-refusal-test.sh'}
assert _SECGATE not in GATE_SUCCESS_MAP_V2 and _SECGATE not in GATE_SUCCESS_MAP and _SECGATE not in GATE_ENV_DENY_V2 and not set(_PIN3) & set(GATE_CMD_V2), 'pin3: already mapped'
assert set(_PIN3) == {_SECGATE} | set(_DLR), 'pin3: the three scripts'
GATE_SUCCESS_MAP_V2[_SECGATE] = (r'^SECRETS-GATE-TEST VERDICT=PASS arms=(?P<n>[1-9][0-9]*) blocked=(?P<b>[1-9][0-9]*) allowed=(?P<a>[1-9][0-9]*) failures=0$',
                                 lambda m: _n(m) if _n(m) >= SECGATE_MIN_ARMS and int(m.group('b')) + int(m.group('a')) == _n(m) else 0)
GATE_ENV_DENY_V2[_SECGATE] = ['GITLEAKS_*', 'SECRET_SCAN_*', 'TMPDIR']   # gitleaks' own settings and the scan script's two switches
GATE_CMD_V2.update({g_: re.escape(c_) for g_, c_ in _PIN3.items()})

# XO 00:0xZ: a mapped gate that EXECUTES tests but whose green line carries no count must also show >= 1 executed test in the
# same step (the collector's @@V count of that step's 'test result: ok. N passed' / nextest 'Summary ... N passed' lines);
# a run that found or ran zero tests refuses. Compile, guard and fixed-case self-test gates stay bare-verdict.
# Build-train optimiser 12 Dec 2026 (Captain: "Prefer narrow tests ... We are running the full test twice a day anyway"): the
# narrow bin-target and vector gates run only what a change touches. A run whose scope is empty prints
# '<stem>: nothing in scope ...' (collector nis=1), exits 0 and ends on its normal PASS line; that step is credited with 0
# executed tests. Only these two gates; rc 0, src=repo and bad=0 still apply (checked before the success map).
NARROW_NIS_GATES = {'scripts/check-bin-target-tests.sh', 'scripts/check-vector-security-suites.sh'}
GATE_RUNS_TESTS = {'scripts/check-tests-lane.sh', 'scripts/check-bin-target-tests.sh', 'scripts/check-vector-wire-conformance.sh',
                   'scripts/check-vector-security-suites.sh'}

# XO 3 Dec 00:2xZ: after #85194, a scoped check-tests-lane with nothing in scope ends on 'check-tests-lane: NOTHING-TO-RUN
# scope=...' (non-zero exit), never PASS. It covers the gate ONLY when the signer's OWN diff of the PR head against its
# merge-base touches no backend scope (ev['backend_touched'] is False, from backend_scope_touched()); touched, or not
# computable (None), refuses: a scope bug or no data.
NOTHING_RE = re.compile(r'check-tests-lane: NOTHING-TO-RUN scope=.*')
MAIN_NOTHING_FINAL = 'workspaces and Playwright are separate lanes.)'   # main's check-tests-lane.sh :556, its only line with this text

# XO 6 Dec (a) + observer 07:10: "backend code" for the nothing-to-run credit also covers any Cargo.toml / Cargo.lock, build
# scripts, .cargo config / toolchain files, proto and schema sources, and every script or table the tests lane itself runs.
LANE_SCRIPT_PREFIXES = ('scripts/check-tests-lane', 'scripts/test-lane', 'scripts/ci-isolated-test-runner', 'scripts/lane-',
                        'scripts/test-feature-policy', 'scripts/check-test-lane-coverage', 'scripts/check-no-ignore-allowlist',
                        'scripts/lib/')
SCHEMA_EXT = ('.sql', '.proto', '.fbs', '.capnp', '.avsc', '.thrift', '.graphql', '.gql')

def backend_scope_touched(files):
    """Independent of check-tests-lane.sh's scope_from_files: True when any changed path could put a backend crate in scope or
    change what the lane runs: anything under backend/ except Markdown; any Cargo.toml / Cargo.lock / build.rs anywhere; any
    .cargo/ or rust-toolchain file; proto / schema sources (SCHEMA_EXT, or a proto/ / schema(s)/ folder); the lane's own
    scripts and tables (LANE_SCRIPT_PREFIXES). Broader than the script on purpose (refusing is the safe side)."""
    def hit(f):
        b = f.rsplit('/', 1)[-1]; parts = f.split('/')
        if f.startswith(LK_UNIT + '/'): return False   # r37 item 3 (XO 6 Dec): no Cargo.toml, no in-repo workspace; its own gate is lk-build (item 4)
        return ((f.startswith('backend/') and not f.endswith('.md')) or b in ('Cargo.toml', 'Cargo.lock', 'build.rs')
                or '.cargo' in parts[:-1] or b.startswith('rust-toolchain') or f.endswith(SCHEMA_EXT)
                or any(d in ('proto', 'schema', 'schemas') for d in parts[:-1]) or f.startswith(LANE_SCRIPT_PREFIXES))
    return any(hit(f) for f in files)

# XO 14:01 AEDT 8 Dec (observer's order, delegated; not the Captain's words): the round's backend read for the nothing-to-run
# credit diffs with --no-renames, so a file renamed OUT of backend/ counts as touching backend (git's default rename detection
# listed only the new path). The own-tests T rule keeps its own file list (dfl2) unchanged.
def backend_touched_read(G_, mb_, H, sh_fn=None):
    """True / False from backend_scope_touched() over the --no-renames file list (a rename lists its old and its new path);
    None when the diff cannot be read or anything raises (refuse)."""
    try:
        r_, fl = (sh_fn or sh)(['git', '-C', G_, '-c', 'diff.ignoreSubmodules=none', 'diff', '--name-only', '--no-renames', mb_, H])
        return backend_scope_touched([x for x in fl.splitlines() if x.strip()]) if r_ == 0 else None
    except Exception:
        return None

# L9 9 Dec (XO, #86108): a change whose changed files are ALL Cargo.lock, none of them backend/Cargo.lock (the workspace lock
# the tests lane builds), gets the check-tests-lane NOTHING-TO-RUN credit although backend_scope_touched() counts every
# Cargo.lock: a nested lock (backend/fuzz is its own workspace; backend/vendor/* are excluded members) feeds no lane build.
# The readers guard applies NARROWED (only rows whose glob names Cargo.lock count: readers_ntr_block(lock_only=True)), and
# every lock still needs its unit credit (lockfile rule or a backend test). None = refuse.
def lock_only_read(G_, mb_, H, sh_fn=None):
    try:
        r_, fl = (sh_fn or sh)(['git', '-C', G_, '-c', 'diff.ignoreSubmodules=none', 'diff', '--name-only', '--no-renames', mb_, H])
        fs = [x for x in fl.splitlines() if x.strip()]
        return (bool(fs) and all(f.rsplit('/', 1)[-1] == 'Cargo.lock' for f in fs)) if r_ == 0 else None   # optimiser 12 Dec: backend/Cargo.lock included (narrow lane)
    except Exception:
        return None

# XO / observer ruling 3 Dec (the Captain's, 11:28), route B, for check-consumer-workspaces-test ONLY: a head row whose rc 2 is
# EXACTLY the euid-0 CANNOT-TELL of render_dir_group_writable_chmods_dir_0770 (sampleci-ctl self-skips as non-root) is deferred to
# the union ("DEFERRED-TO-UNION: check-consumer-workspaces-test") when #85195 (the fix) is an ancestor of the PR's base. The
# merge loop (rr/automerge.sh + rr/union-cwt-check.sh) then refuses unless that PR's union log shows
# "== rc=0 T:check-consumer-workspaces-test". Any other rc or text stays a head failure. Never for other gates.
CWT_KEY = 'scripts/check-consumer-workspaces-test.sh'
# L9 9 Dec (observer ruling P=A, delegated, via XO ~00:26Z): the three checks are no longer required per head. Every change
# that is not docs-only gets them exactly once, in a union on its landing tree: the receipt carries one "DEFERRED-TO-UNION:
# <check>" line each (the shared predicate three-checks-need.py, which union-check.sh also reads), and the merge step on BOTH
# branches (union-defer-gate.sh) needs "== rc=0 T:<check>" in that PR's own union log. An arm step of theirs that did not run
# (NOT-RUN / CB / no number) is no refusal; a per-head result that really ran red still refuses (it is evidence).
THREE_KEYS = ('scripts/check-integration-targets-compile.sh', 'scripts/check-consumer-workspaces-compile.sh', CWT_KEY)
THREE_PRED = '/var/tmp/lane-nine/three-checks-need.py'
def three_defer_lines(pred_line):
    """Pure. The receipt notes for one change from the predicate's one line: three DEFERRED-TO-UNION lines unless the line is
    exactly a THREE-NONE verdict (anything else, unreadable included, defers: fail closed)."""
    pl = (pred_line or '').strip()
    if pl.startswith('THREE-NONE'):
        return [f'THREE-CHECKS: none deferred ({pl}): docs-only, no union check of the three (observer P=A)']
    return [f'DEFERRED-TO-UNION: {os.path.basename(k)[:-3]} (observer P=A, 9 Dec; {pl or "predicate printed nothing"}): '
            f'the merge step needs "== rc=0 T:{os.path.basename(k)[:-3]}" in this PR\'s own union log' for k in THREE_KEYS]
CWT_FIX_PR = 15195
# XO ruling 2 Dec 06:0xZ: #85212 carries the same fix as its own commit (a squash will not carry that SHA), so the fix is in
# base when EITHER PR is MERGED and its merge commit is an ancestor of the base. Fixture rr/test-route-b.sh cases 5-7.
# XO 6 Dec GO (L4): integration got the same fix earlier as 35928ed4 (#85146, 2 Dec, merged into integration/ExampleOrg-agents),
# found through the same merge-commit lookup.
CWT_FIX_PRS = (15195, 15212, 15146)
CWT_FIX_NAME = ' or '.join('#%d' % n for n in CWT_FIX_PRS)
CWT_FINAL = 'this into a real verdict.'
CWT_SUMMARY = 'CANNOT-TELL \u2014 1 workspace(s) ran a test whose PRECONDITION WAS ABSENT: tools/sampleci-ctl'
CWT_TEST = 'CANNOT-TELL: render_dir_group_writable_chmods_dir_0770 requires euid 0 '
DEFER_MARK = 'DEFERRED-TO-UNION: check-consumer-workspaces-test'

def cwt_euid0_only(ev):
    """Pure. True only for the exact euid-0 CANNOT-TELL shape: rc 2, src=repo, bad=0, final line CWT_FINAL, and exactly two
    CANNOT-TELL lines: CWT_SUMMARY verbatim and one test line starting CWT_TEST."""
    if not ev or ev.get('script') != CWT_KEY or ev.get('rc') != 2 or ev.get('src') != 'repo' or ev.get('bad', 1) != 0:
        return False
    fin = re.sub(r'\x1b\[[0-9;]*[A-Za-z]', '', ev.get('final', '')).strip()
    ct = set(ev.get('ct') or ())
    tests = [c for c in ct if c.startswith('CANNOT-TELL: ')]
    return fin == CWT_FINAL and CWT_SUMMARY in ct and len(ct) == 2 and len(tests) == 1 and tests[0].startswith(CWT_TEST)

# XO 6 Dec GO (L5 #85810; observer 07:10 + XO 07:2x): check-routing-eval-evidence NO-DATA rc=2 "no evidence matches current
# digests" at THIS head is credited only by evidence already on the PR's TARGET branch tip, and only when ALL hold: (1) the PR
# changes neither the gate script nor chat/test/routing_eval/** (byte-identical to the target tip), so the digests in the
# row are the target's own code run over the head tree; (2) the row's step printed exactly one "current digests:" line
# (the gate's 12-hex prefixes; never PR text, never a file the PR adds); (3) target-tip evidence files whose FULL digests
# start with all four prefixes exist and agree on one full digest set; (4) the TARGET tip's own grader (the gate's first
# <<'PY' block, its MIN_FLOOR) run over the target tip's evidence with those full digests and the row's n prints PASS 0
# (verdict PASS, accuracy >= floor >= 0.80, no governance / PRESERVE failure: the gate's own conditions); (5) the sim merged
# tree holds the same blob of every matching file. The receipt names the target commit read. Anything else refuses.
REVAL_KEY = 'scripts/check-routing-eval-evidence.sh'
REVAL_LAB = 'T:check-routing-eval-evidence'
REVAL_NODATA_RE = re.compile(r'ROUTING-EVAL-EVIDENCE VERDICT=NO-DATA rc=2 reason=no-evidence-matches-current-digests( |$)')
REVAL_PATHS = ('scripts/check-routing-eval-evidence.sh', 'chat/test/routing_eval')
REVAL_DIR = 'chat/reports/routing-eval'
REVAL_KEYS = (('prompt', 'prompt_sha256'), ('tools', 'tools_sha256'), ('cases', 'cases_sha256'), ('requests', 'requests_sha256'))

# Captain's GO 23 Dec (observer /blockers 16:37, relayed by the XO): the routing-eval gate refuses only a change whose OWN diff
# moves one of the four digests (system prompt, tool definitions, cases, request shape); no other change is refused for missing
# target-tip evidence (main's run after such a merge and the daily run are information only). The head row's "current digests:"
# line (rd) is compared with a T:routing-eval-base-digests step AT THIS HEAD, which runs the MERGE-BASE's own gate (git archive of
# <mb>: its script, chat/ and packages/, never the head's code) and prints exactly one "base digests at <mb40>: ..." line. Credit
# when ALL hold: (1) exactly one such distinct line per base step, every base step names <mb> = merge-base(target tip, head) and
# they agree; (2) the PR's own diff <mb>..head leaves the gate script and chat/test/routing_eval/** alone (so both lines come from
# the same gate and digest test); (3) all four 12-hex prefixes and n are equal. Otherwise today's target-evidence logic decides,
# and its refusal says why this arm did not credit. Fixture: test-signer-reval-own.sh.
RBASE_LAB = 'T:routing-eval-base-digests'
REVAL_ARM_RE = re.compile(r'A: arm bad scripts/check-routing-eval-evidence\.sh rc=NOT-RUN \([^()]*\)')   # dropped ONLY on an own-diff credit (any other rc stays)

def reval_own_diff(G_, tip, H, rd, logs, sh_fn):
    """(True, receipt) or (None, ' [own-diff arm: why]') to append to the target-evidence refusal."""
    mrc, mb = sh_fn(['git', '-C', G_, 'merge-base', tip, H]); mb = mb.strip()
    if mrc != 0 or not re.fullmatch(r'[0-9a-f]{40}', mb): return None, ' [own-diff arm: the merge-base could not be read]'
    bs = [b for b in (((v or {}).get('rb') or {}).get(RBASE_LAB) for v in logs.values()) if b]
    if not bs: return None, f' [own-diff arm: no {RBASE_LAB} step at this head (merge-base {mb[:12]})]'
    if any(b['nd'] != 1 for b in bs): return None, ' [own-diff arm: a base step printed more than one distinct base digest line]'
    if any(b['mb'] != mb for b in bs): return None, f' [own-diff arm: a base step read another commit, not merge-base {mb[:12]}]'
    if len({tuple(b[k] for k in ('prompt', 'tools', 'cases', 'requests', 'n')) for b in bs}) != 1: return None, ' [own-diff arm: the base steps disagree]'
    b = bs[0]
    drc, dd = sh_fn(['git', '-C', G_, 'diff', '--name-only', mb, H, '--', *REVAL_PATHS])
    if drc != 0: return None, ' [own-diff arm: the gate / chat/test/routing_eval diff could not be read]'
    if dd.strip(): return None, ' [own-diff arm: the change edits the gate or its digest test: ' + ' '.join(dd.split()[:3]) + ']'
    moved = [s_ for s_, _ in REVAL_KEYS if b[s_] != rd[s_]] + (['n'] if b['n'] != rd['n'] else [])
    if moved: return None, f' [own-diff arm: the change itself moves {",".join(moved)} vs merge-base {mb[:12]}, so it needs its own passing evidence]'
    return True, (f'ROUTING-EVAL-OWN-DIFF: the change moves no routing-eval digest: head {" ".join(rd[s_] for s_, _ in REVAL_KEYS)} n={rd["n"]} '
                  f'== merge-base {mb} (its own gate, {RBASE_LAB}); gate + chat/test/routing_eval unchanged in the change '
                  f'(Captain GO 23 Dec: only a change whose own diff moves a digest needs its own evidence)')

def reval_credit(G_, base_ref, H, logs, d, fetched, sh_fn=None):
    """(True, receipt) or (False, 'R: ...' refusal). d = (label, rc, log) parked by rows_verdict. Fixture:
    test-signer-reval.sh (a scratch repo)."""
    import tempfile, shutil
    sh_fn = sh_fn or sh; lab, rc, f = d; no = lambda w: (False, f'R: {lab} newest rc={rc} ({f}): routing-eval NO-DATA not credited by target-branch evidence: {w}')
    if not fetched: return no('the PR or its target could not be fetched')
    ev = ((logs.get(f) or {}).get('gateev') or {}).get(REVAL_KEY) or {}
    if ev.get('src') != 'repo': return no(f'not the repo script at this head (src={ev.get("src")})')
    rd = ((logs.get(f) or {}).get('rd') or {}).get(lab)
    if not rd or rd['nd'] != 1: return no('the step has no single "current digests:" line (%s)' % ('none' if not rd else f'{rd["nd"]} distinct'))
    trc, tip = sh_fn(['git', '-C', G_, 'rev-parse', base_ref]); tip = tip.strip()
    if trc != 0 or not re.fullmatch(r'[0-9a-f]{40}', tip): return no('the target tip could not be read')
    own_ok, own_txt = reval_own_diff(G_, tip, H, rd, logs, sh_fn)   # Captain GO 23 Dec: the change's own diff decides
    if own_ok: return True, own_txt
    _no0 = no; no = lambda w: _no0(w + own_txt)
    drc, dd = sh_fn(['git', '-C', G_, 'diff', '--name-only', tip, H, '--', *REVAL_PATHS])
    if drc != 0: return no('the gate script / chat/test/routing_eval diff could not be read')
    if dd.strip(): return no('the PR changes the gate or its digest test vs the target tip: ' + ' '.join(dd.split()[:3]))
    lrc, ls_ = sh_fn(['git', '-C', G_, 'ls-tree', '--name-only', f'{tip}:{REVAL_DIR}'])
    if lrc != 0: return no(f'no {REVAL_DIR} on the target tip {tip[:12]}')
    evs = {}
    for n_ in [x for x in ls_.split() if x.endswith('.json')]:
        crc, txt = sh_fn(['git', '-C', G_, 'show', f'{tip}:{REVAL_DIR}/{n_}'])
        if crc != 0: return no(f'target evidence {n_} unreadable')
        evs[n_] = txt
    match, fulls = [], set()
    for n_, txt in sorted(evs.items()):
        try: dg = json.loads(txt).get('digests') or {}
        except (ValueError, AttributeError): continue
        if all(isinstance(dg.get(k), str) and re.fullmatch(r'[0-9a-f]{64}', dg[k]) and dg[k].startswith(rd[s_]) for s_, k in REVAL_KEYS):
            match.append(n_); fulls.add(tuple(dg[k] for _, k in REVAL_KEYS))
    if not match: return no(f'no evidence on the target tip {tip[:12]} matches the head digests ' + ' '.join(rd[s_] for s_, _ in REVAL_KEYS))
    if len(fulls) != 1: return no('the matching target evidence disagrees on the full digests')
    src_rc, gate = sh_fn(['git', '-C', G_, 'show', f'{tip}:{REVAL_KEY}'])
    if src_rc != 0: return no('the target tip gate script could not be read')
    gl = gate.split('\n'); i0 = next((i for i, l in enumerate(gl) if "<<'PY'" in l), None)
    i1 = next((i for i in range(i0 + 1, len(gl)) if gl[i] == 'PY'), None) if i0 is not None else None
    fm = re.search(r'^MIN_FLOOR="([0-9.]+)"', gate, re.M)
    if i1 is None or not fm: return no('the target tip grader could not be read')
    T_ = tempfile.mkdtemp(prefix='l9-reval-')
    try:
        os.makedirs(T_ + '/ev')
        for n_, txt in evs.items(): open(f'{T_}/ev/{n_}', 'w').write(txt)
        json.dump({'digests': dict(zip((k for _, k in REVAL_KEYS), next(iter(fulls)))), 'cases': rd['n']}, open(T_ + '/digest.json', 'w'))
        grc, gout = sh_fn(['python3', '-I', '-', T_ + '/digest.json', T_ + '/ev', fm.group(1)], inp='\n'.join(gl[i0 + 1:i1]) + '\n')
    finally: shutil.rmtree(T_, ignore_errors=True)
    last = (gout.strip().splitlines() or [''])[-1]
    if grc != 0 or not last.startswith('PASS 0 '): return no(f'the target grader says: {last[:120] or "nothing (rc %d)" % grc}')
    mrc, mt = sh_fn(['git', '-C', G_, 'merge-tree', '--write-tree', base_ref, H]); mt = (mt.splitlines() or [''])[0].strip()
    if mrc != 0 or not re.fullmatch(r'[0-9a-f]{40}', mt): return no('the merged tree could not be computed')
    for n_ in match:
        a_ = sh_fn(['git', '-C', G_, 'rev-parse', f'{tip}:{REVAL_DIR}/{n_}'])[1].strip(); b_ = sh_fn(['git', '-C', G_, 'rev-parse', f'{mt}:{REVAL_DIR}/{n_}'])[1].strip()
        if not a_ or a_ != b_: return no(f'the merged tree {mt[:8]} does not hold the target blob of {n_}')
    return True, (f'ROUTING-EVAL-TARGET: {lab} NO-DATA rc=2 ({f}) credited by target-branch evidence {", ".join(match)} read from '
                  f'{tip} (head digests {" ".join(rd[s_] for s_, _ in REVAL_KEYS)} n={rd["n"]}; gate + chat/test/routing_eval unchanged '
                  f'vs target; target grader: {last[:90]}; same blob in merged tree {mt[:8]})')

def cwt_defer_decision(deferc, fix_in_base):
    """Pure. deferc = rows_verdict's parked (label, rc, log) list (non-empty). ('defer', receipt line) when #85195 is in the
    base, else ('refuse', reason). The receipt line starts with DEFER_MARK, which rr/automerge.sh reads."""
    lab, rc, f = deferc[0]
    if fix_in_base:
        return 'defer', (f'{DEFER_MARK} head row {f} rc={rc} is the euid-0 CANNOT-TELL only; {CWT_FIX_NAME} is in the base; '
                         f'the merge loop needs "== rc=0 {lab}" in this PR\'s union log')
    return 'refuse', (f'R: {lab} rc={rc} ({f}) is the euid-0 CANNOT-TELL, but {CWT_FIX_NAME} is not an ancestor of the base '
                      f'(or the base could not be fetched): a head failure until it is (route B)')

_CWT_FIX_MC = {}   # cache per process: {pr: merge commit or ''}
def _cwt_merge_commit(n):
    if n not in _CWT_FIX_MC:
        r, o = sh(['gh', 'pr', 'view', str(n), '--repo', REPO, '--json', 'state,mergeCommit', '-q', 'select(.state=="MERGED") | .mergeCommit.oid'])
        _CWT_FIX_MC[n] = o.strip() if r == 0 and re.fullmatch(r'[0-9a-f]{40}', o.strip()) else ''
    return _CWT_FIX_MC[n]

def cwt_fix_in_base(base_ref, mc=None, lookup=None):
    """True when the merge commit of ANY PR in CWT_FIX_PRS (#85195 or #85212) is an ancestor of base_ref. mc (one commit) or
    lookup (pr -> merge commit or '') injectable (fixture). Not merged / unknown = not that PR; none = False."""
    mcs = [mc] if mc is not None else [(lookup or _cwt_merge_commit)(n) for n in CWT_FIX_PRS]
    for c in mcs:
        if c and sh(['git', '-C', G, 'merge-base', '--is-ancestor', c, base_ref])[0] == 0:
            return True
    return False

# L9 11 Dec, XO minute (main-red MAJOR; delegated; not the Captain's words), via XO, on the observer's YES: #84133 (822a859d)
# put a LEFT JOIN libraries in sample_storage-api/src/access_audit.rs:121 that the pr_1703 parked-library audit test flags, so main
# itself reds that ONE test and every check-tests-lane run on a base at or after 822a859d reds with it until the fix (#86234,
# a test-only allowlist entry) is in the base. A newest red T:check-tests-lane step is credited ONLY when ALL hold:
# (1) shape (COLLECT @@PK, pk_shape_ok): every GATEEV-BAD line is one of the four lines of that single failure; the step's KEPT
#     gate log (exactly one candidate, mtime at or before the log and within 900 s) names exactly one failing test, that one,
#     one violation line, access_audit.rs:121, "Found 1 library query site(s)", no compile/signal error, and the
#     failed-binaries / failed-tests sums are exactly 1 / 1 with no nextest summary failure;
# (2) per PR (pk_inherit_decision): 822a859d is an ancestor of the head; at the head both scanned files are main 73859083's
#     pre-fix blobs (so the fix is not in it and the PR changed neither input); the head was fetched; #86234's state reads,
#     and the rule has not expired (48 h after #86234 merges; a failed read refuses).
# Credit drops the R: line and ONLY the arm's "A: arm bad scripts/check-tests-lane.sh rc=NOT-RUN (...)"; nothing else is
# credited from the red step. Fixture: /var/tmp/lane-nine/pk-inherit/test-pk-inherit.sh.
PK_BREAK = 'fec7fc42b6db6695c33b3ddffc1f95426d626381'
PK_TEST_PATH = 'backend/crates/sample_project-api/tests/pr_1703_followup_parked_library_query_audit.rs'
PK_TEST_BLOB = 'f4daf54093b7dad8c8ed860f0f98ca4025c417b1'   # main 73859083 (pre-fix)
PK_SITE_PATH = 'backend/crates/sample_storage-api/src/access_audit.rs'
PK_SITE_BLOB = 'b106ffa76f1ab38dfb7f1878fdf04594e36702e3'   # main 73859083
PK_TEST_NAME = 'parked_at_is_null_filter_covers_every_library_query'
PK_FIX_PR = 16234
PK_EXPIRE_SECS = 48 * 3600
PK_ARM_RE = re.compile(r'A: arm bad scripts/check-tests-lane\.sh rc=NOT-RUN \([^()]*\)')
PK_SHAPE = dict(bad_other='0', has_bin='1', has_test='1', gk='1', nf='1', name1=PK_TEST_NAME, found1='1', viol='1', aa121='1',
                cerr='0', fb='1', ft='1', nxf='0')

# L9 12 Dec, CAPTAIN ORDER ("one whole-test run per release cut") + the XO/observer reconciled ruling (01:1x AEDT): an already-run
# RED tests-lane row is evidence PER FAILED TEST, not a whole-crate bar. Its failed programs come from its GATEEV "[FAIL rc n=K]
# <program>" lines, reconciled (fail closed) against the gate log's own totals: [FAIL] lines == failed-binaries, sum K ==
# failed-tests, 0 compile errors, exactly one kept gate log. Each failed program is credited ONLY by a green, non-vacuous named
# step at this head whose command runs `--test <program>`. The class printed per program -- (a) the change's own test file;
# (c) on main at MAIN_FULL_RUN (main's newest full run, GREEN: its log names only failing programs) or not on main (int-only,
# fail closed) -- is information only: it never credits. (b) main-inherited goes only through the pk credit (pk_inherit_decision).
TLF_ON = True
MAIN_FULL_RUN = ('dc1c2cae3f3598bbfe1ca20f4858c74576f94d4b', 'crall-88e76227-h', 'GREEN 2026-12-11T10:30:16Z')

def tlf_decision(d_, logs, newest, p, H):
    """(credited, text, info lines) for one parked red tests-lane step d_ = (label, rc, log)."""
    lab, rc, f = d_
    t = logs.get(f, {}).get('tlf') or {}
    base_r = f'R: {lab} newest rc={rc} ({f})'
    def ii(k):
        try: return int(t.get(k, '-1'))
        except (TypeError, ValueError): return -1
    progs = []
    for x in (t.get('progs') or '').split(','):
        m_ = re.fullmatch(r'([A-Za-z0-9_]+):([0-9]+)', x)
        if m_: progs.append((m_.group(1), int(m_.group(2))))
    nfl, gk, cerr, fb, ft = ii('nfl'), ii('gk'), ii('cerr'), ii('fb'), ii('ft'); sn = sum(n for _, n in progs)
    if not progs or gk != 1 or cerr != 0 or nfl != len(progs) or fb != len(progs) or ft != sn:
        return False, base_r + f' [TLF: not judged per program, fail closed: programs={len(progs)} [FAIL]-lines={nfl} kept-gate-log={gk} compile-errors={cerr} failed-binaries={fb} failed-tests={ft} sum-n={sn}]', []
    chs = mains = None
    try:
        r1, mbo = sh(['git', '-C', G, 'merge-base', f'refs/l9s/base-{p}', H]); mbo = mbo.strip()
        if r1 == 0 and re.fullmatch(r'[0-9a-f]{40}', mbo):
            r2, ch = sh(['git', '-C', G, 'diff', '--name-only', mbo, H]); chs = set(ch.split()) if r2 == 0 else None
        r3, ms = sh(['git', '-C', G, 'ls-tree', '-r', '--name-only', MAIN_FULL_RUN[0], 'backend']); mains = set(ms.split()) if r3 == 0 else None
    except Exception: pass
    def has(paths, prog): return None if paths is None else any(re.search(r'(^|/)tests/' + re.escape(prog) + r'(\.rs|/main\.rs)$', x) for x in paths)
    lines, missing = [], []
    for prog, n in progs:
        own, onm = has(chs, prog), has(mains, prog)
        cls = '(?) changed files unreadable' if own is None else '(a) the change\'s own test file' if own else \
            (f'(c) main GREEN at {MAIN_FULL_RUN[0][:8]} ({MAIN_FULL_RUN[1]} {MAIN_FULL_RUN[2]})' if onm else '(c) not on main (int-only; fail closed)' if onm is False else '(c?) main tree unreadable')
        cred = None
        for labnode_b, (rc2_, g, _) in sorted(newest.items()):
            if rc2_ != 0 or labnode_b == lab: continue
            try:
                cmd = step_cmd(g, labnode_b)
                if not cmd: continue
                _n, _m, targets = named_tests(cmd)
                nxn = 0
                if prog not in (targets or ()):
                    nxn, nxu = nx_credit(prog, None, cmd, (logs[g].get('ub') or {}).get(labnode_b))   # L9 14 Dec NXNAMED: an -E step
                    if not nxn: continue
                if vacuous(cmd, logs[g].get('tc', {}).get(labnode_b)): continue
            except Exception: continue
            cred = f'{labnode_b} in {g}' + (f' (nextest -E {nxu[0]} {nxu[1]}: {nxn} ran)' if nxn else ''); break
        lines.append(f'TLF: {prog} n={n} {cls}: ' + (f'green named row {cred}' if cred else 'NO green named row at this head'))
        if not cred: missing.append(prog)
    if missing:
        return False, base_r + ' [TLF: needs a green named row (cargo test --test <program>) at this head for: ' + ' '.join(missing) + ']', lines
    return True, f'A-TL-NOT-REQUIRED: red {lab} ({f}) credited per failed program (Captain order 12 Dec; XO+observer reconciled ruling): each failed program has a green named row at this head', lines

def pk_shape_ok(d):
    """Pure. True only when every PK_SHAPE field is present with exactly its value; anything missing or else is False."""
    return isinstance(d, dict) and all(d.get(k) == v for k, v in PK_SHAPE.items())

_PK_FIX_ST = {}   # cache per process: {pr: (state, mergedAt) or None}
def _pk_fix_state(n):
    if n not in _PK_FIX_ST:
        r, o = sh(['gh', 'pr', 'view', str(n), '--repo', REPO, '--json', 'state,mergedAt', '-q', '.state + " " + (.mergedAt // "")'])
        w = o.split() if r == 0 else []
        _PK_FIX_ST[n] = (w[0], w[1] if len(w) > 1 else '') if w and w[0] in ('OPEN', 'MERGED', 'CLOSED') else None
    return _PK_FIX_ST[n]

def pk_inherit_decision(deferpk, H, fetched, now=None, anc=None, blob=None, lookup=None):
    """(True, 'MAIN-INHERITED-RED: ...' note) or (False, 'R: ...' refusal). anc(commit, head) -> bool, blob(head, path) -> 40-hex
    or '', lookup(pr) -> (state, mergedAt) or None, now (epoch) injectable (fixture). Fail closed on every unknown."""
    lab, rc, f = deferpk[0]
    no = lambda w: (False, f'R: {lab} newest rc={rc} ({f}): main-inherited red not credited: {w}')
    if not fetched: return no('the head could not be fetched')
    anc = anc or (lambda c, h: sh(['git', '-C', G, 'merge-base', '--is-ancestor', c, h])[0] == 0)
    blob = blob or (lambda h, p_: (lambda r: r[1].strip() if r[0] == 0 else '')(sh(['git', '-C', G, 'rev-parse', f'{h}:{p_}'])))
    if not anc(PK_BREAK, H): return no(f'#84133 {PK_BREAK[:8]} is not an ancestor of the head')
    if blob(H, PK_TEST_PATH) != PK_TEST_BLOB: return no(f'the head\'s {os.path.basename(PK_TEST_PATH)} is not main 73859083\'s pre-fix blob')
    if blob(H, PK_SITE_PATH) != PK_SITE_BLOB: return no('the head\'s sample_storage-api/src/access_audit.rs is not main 73859083\'s blob')
    st = (lookup or _pk_fix_state)(PK_FIX_PR)
    if not st: return no(f'#{PK_FIX_PR} state could not be read (fail closed)')
    now = time.time() if now is None else now
    if st[0] == 'MERGED':
        try: t0 = calendar.timegm(time.strptime(st[1], '%Y-%m-%dT%H:%M:%SZ'))
        except (ValueError, TypeError): return no(f'#{PK_FIX_PR} mergedAt unreadable ({st[1]!r})')
        if now > t0 + PK_EXPIRE_SECS: return no(f'expired: #{PK_FIX_PR} merged {st[1]}, the rule ended 48 h later')
        exp = 'expires ' + time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime(t0 + PK_EXPIRE_SECS))
    else: exp = f'expires 48 h after #{PK_FIX_PR} merges (now {st[0]})'
    return True, (f'MAIN-INHERITED-RED: {lab} rc={rc} ({f}) is exactly ONE failing test, {PK_TEST_NAME} '
                  f'(pr_1703 parked-library audit) on sample_storage-api/src/access_audit.rs:121 from #84133 {PK_BREAK[:8]}; the other '
                  f'binaries green; both scanned files are main 73859083\'s pre-fix blobs; XO minute 11 Dec + observer YES; {exp}')

# XO 3 Dec GO (#85209, L9's shape): two self-test gates whose own passing "  ok " case lines name NO DATA / SKIP (they test
# those paths), so the generic bad-word count can never be 0. For THESE TWO ONLY: rc 0, the repo script, the exact final
# line, and bad counted ONLY from lines starting "  FAIL " / "  NO DATA " (GATEEV-STRICT sbad, which must be present and 0).
# test-build-lock keeps no pass counter (its line is "all  arms hold" with an empty word when no arm is N/A). Every other
# gate keeps the rule below. Fixture rr/test-signer-selftest-map.sh.
SELFTEST_STRICT = {
    # XO GO (B) 5 Dec (#85808, L5 red-proof): the red-proof prints the battery's expected RED lines, so the generic count reads them
    # as bad; its OWN failures print "  FAIL " (sbad) and its last line is "== N/N passed, 0 failed ==" (both N equal, N >= 1).
    'scripts/test-ExampleOrg-io-feature-battery-redproof.sh': r'== (?P<n>[1-9][0-9]*)/(?P=n) passed, 0 failed ==',
    'scripts/test-lakekeeper-pin-fires.sh': r'LAKEKEEPER PIN-FIRE TEST PASSED',
    # XO GO 6 Dec (L6/L5 #85810, l5lh15810-90425981-s): its passing case line "ok:   a FAILED heal left the working credential intact"
    # names FAILED, so the generic count reads bad=1; its own failures print "  FAIL " (sbad) and its last line is exactly this.
    'scripts/test-lakekeeper-warehouse-heal.sh': r'TEST-LAKEKEEPER-WAREHOUSE-HEAL: PASS',
    # same class (L6 6 Dec, l5gs15810-90425981-y): passing lines "ok   <crate> SKIP_MIGRATIONS=true ..." name SKIP (bad=3, sbad=0); its
    # last line (:743) is "systemd unit lint: T-F/T passed, F failed": credit only for N/N passed, 0 failed, N >= 1.
    'deploy/test-systemd-units.sh': r'systemd unit lint: (?P<n>[1-9][0-9]*)/(?P=n) passed, 0 failed',
    'scripts/check-lockfile-only-advisories.py': r'LOCKONLY-ADVISORIES VERDICT=PASS locks=[1-9][0-9]* findings=0( .*)?',
    'scripts/check-lakekeeper-fips-graph.sh': r'LAKEKEEPER-FIPS-GRAPH VERDICT=PASS targets=[1-9][0-9]* findings=0( .*)?',
    'deploy/ExampleOrg-demo/test-build-deploy-chat-web.sh': r'TEST-BUILD-DEPLOY-CHAT-WEB VERDICT=PASS arms=[1-9][0-9]* failed=0',
    'scripts/check-web-font-fallback.py': r'check-web-font-fallback SELF-TEST VERDICT=PASS cases=[1-9][0-9]* failed=0',
    'scripts/test-build-train.sh': r'TEST-BUILD-TRAIN VERDICT=PASS',
    # XO GO 6 Dec 07:5xZ + observer 18:53 (L6 read of live e764196f): four gates whose green rows the generic rule cannot credit.
    # Each is the script's own FULL final line; credit only rc 0, src=repo, GATEEV-STRICT sbad 0, and a count >= 1 with "0 failed"
    # where the line has one. Test: after-cut/nasdeb/test-signer-nasmap.sh.
    'scripts/test-build-sampleci-nas-deb.sh': r'VERDICT=PASS  \((?P<n>[1-9][0-9]*) arms\)',   # :671 (blob 94feb9fe), #85810
    'scripts/test-check-nas-appliance-image.sh': r'test-check-nas-appliance-image: [1-9][0-9]* passed, 0 failed',   # :143, #85733
    'scripts/test-bake-nas-provision.sh': r'test-bake-nas-provision: [1-9][0-9]* passed, 0 failed',   # :302, #85733
    # :66 (blob 1f819a3a), #85893: printed only when fail is 0 and pass >= 34 (the line itself carries no count)
    'scripts/test-g025-script-licence-wiring.sh': r'TEST-G025-WIRING: PASS',
    # r37 item 1 (XO 6 Dec, #85899): :65 (blob e7899a4b) prints it only when FAILN is 0 and N >= FLOOR (:64-65)
    'scripts/test-dev-iceberg-stack-admin-password.sh': r'VERDICT=PASS arms=[1-9][0-9]* floor=[1-9][0-9]*',
    # XO GO 6 Dec + observer 20:15 (#85788, R37 must-ship): :406-407 (blob 2b20b129 at 28139001) prints PASS only when FAILN is 0 and
    # N >= FLOOR, and exits 2 with VERDICT=NO-DATA when it cannot look. Its PASSING arm names contain FAIL (FBI-SETUP-CODE-FAIL,
    # I3-CLEAR-FAIL, FBI-GW-POLICY-FAIL-STOPS), so the generic bad count cannot read it. The pattern does NOT pin the floor
    # value (47 at 28139001): a reviewer reads any FLOOR change in a later PR. Test: after-cut/fsc/test-signer-fsc.sh.
    'scripts/test-first-start-console.sh': r'VERDICT=PASS arms=[1-9][0-9]* floor=[1-9][0-9]*',
    # L9 11 Dec (#85669 14663cb4, observer YES + XO minute): its own verdict (:194-196: PASS only with FAILN=0 and N >= FLOOR).
    # The lenient count read the PASSING arm named "BAKE-QUIET-FAIL: ..." as bad=1, so a green row was never credited.
    'scripts/test-quiet-console.sh': r'VERDICT=PASS arms=[1-9][0-9]* floor=[1-9][0-9]*',
    # XO GO 6 Dec (#85788; L6 traced the refusal: "last verdict line is not its own PASS (none)"): :311-312 (blob 756816cb at 28139001)
    # print "ALL PASS (T tests)" and exit 0 only when F is 0, else "F/T FAILED" and exit 1; T and F change only in eq/like (:26-33),
    # none of whose 91 calls runs in a subshell or pipe. Its failure lines are "  FAIL <label>" (sbad). NOT pinned: the test count
    # (no floor; a section that errors before its asserts drops them silently, set -uo pipefail without -e) and the wizard it sources.
    'deploy/test-sampleci-cluster-deploy.sh': r'ALL PASS \([1-9][0-9]* tests\)',
    # L9 5 Dec (XO, MAJOR, DoD-C1 #85667 guest): its summary line carries "FAIL=0" (the generic bad pattern) and its passing
    # lines are "PASS:" (the generic counter wants "PASS "), so only the strict path can read it: sbad 0 + this exact line.
    'scripts/test-warm-build-provision-only.sh': r'== RESULT: PASS=[1-9][0-9]* FAIL=0 NODATA=0 ==',
    'scripts/test-build-lock.sh': r'test-build-lock: all ( |applicable )arms hold',
    # L6 3 Dec (#85229, L8): day1 can only be proven by its self-test on a build host (the gaterow builds sample_project-model-cli
    # and passes SAMPLECI_MODEL_CLI); its arms print could-not-look lines by design, so only the exact 10/10 line credits it.
    'scripts/check-day1-model-pack.sh': r'DAY1-PACK SELF-TEST VERDICT=PASS arms=10/10',
    # L6 2 Dec (#85240, L4): test-grade-arm's own PASS lines name the NO DATA / could-not-look cases it proves bad, so only its
    # exact final line credits it.
    'scripts/buildtrain/rr/test-grade-arm.sh': r'TEST-GRADE-ARM PASS',
    'scripts/buildtrain/rr/test-mkslot.sh': r'TEST-MKSLOT PASS',   # L6 2 Dec (#85259): the slot template self-test's own last line
    # L6 2 Dec (#85187, L5): the lane self-test's own [PASS] lines name the FAIL verdicts it proves, so only its exact final line credits it.
    'scripts/full-surface-classification-lane.sh': r'LANE-SELFTEST VERDICT=PASS cases=[1-9][0-9]* failed=0 e2e=[0-9]+',
    # L6 2 Dec (XO 10:2xZ, #85246): the isolated-runner self-test's passing "  ok " lines name the COULD NOT LOOK (2) cases it
    # proves (C4, D1, O2, O3, missing floor), so only its exact final line credits it; its own NO DATA exits 2 (rc refuses).
    'scripts/test-ci-isolated-test-runner.sh': r'SELF-TEST PASS \([1-9][0-9]* arms\)',
    # L9 3 Dec (XO GO ~22:3xZ, #84954, L3): its two planted-RED proof lines are passing "ok  RED ..." lines that carry the
    # literal VERDICT=FAIL of the gate they prove red, so the generic bad count can never be 0; only its exact final line credits it.
    'scripts/test-api-catalogue-cwd.sh': r'API-CATALOGUE-CWD VERDICT=PASS',
    # L9 3 Dec (XO GO ~23:4xZ, #85230, L8): its success line is "SELF-TEST PASS (N arms)", which the generic rule never reads as
    # its own PASS ("last verdict line is not its own PASS (none)"); the same shape as the isolated-runner entry above.
    'scripts/test-check-tests-lane.sh': r'SELF-TEST PASS \([1-9][0-9]* arms\)',
    # L9 10 Dec (observer YES 09:1xZ, XO minute; #86192, L2): "SELF-TEST PASS (N arms)", the test-check-tests-lane.sh case above.
    'scripts/test-check-chat-tests.sh': r'SELF-TEST PASS \([1-9][0-9]* arms\)',
    # L9 13 Dec (XO minute ~23:5xZ YES + observer YES, the #86192 precedent; #86374, L2): check-vector-live-tiers-selftest.sh
    # :329 prints "SELF-TEST PASS (N arms)" only when fails=0 (:330 FAIL otherwise); its passing arms name NO DATA/skip cases on purpose.
    'scripts/check-vector-live-tiers-selftest.sh': r'SELF-TEST PASS \([1-9][0-9]* arms\)',
    # L9 10 Dec (XO minute + observer YES, #85654/#85747 LOST twice at the same heads): three gates whose success line no rule read
    # (_gate_evidence_v1 :1077 'last verdict line is not its own PASS (none)'); proof on the real l6g* logs: batch-ge/test-ge-strict.py.
    # test-release-ledger.sh :119-120 (blob 47cf67c2) prints this line always, exits 1 unless FAILS=0 and PASSES>=30 (MIN below).
    'scripts/test-release-ledger.sh': r'test-release-ledger: [1-9][0-9]* passed, 0 failed',
    # test-deploy-ec2.sh (blob 2cee3837) has no verdict line (exit $fail): its LAST CHECK line, fail-closed (a new last check refuses); MIN 30.
    'keyservice/scripts/test-deploy-ec2.sh': r'PASS X LK-2 active, public file missing -> refused',
    # test-licence-host-ec2.sh (blob 600e5b1d) -> licence-host-ec2.py --self-test :227; its 20 ok() checks print nothing: countless, credits 1.
    'keyservice/scripts/test-licence-host-ec2.sh': r'LICENCE-HOST-EC2 SELF-TEST PASS \(0 checks failed\)',
    # L9 10 Dec (XO minute + observer YES, #86099, L3 d27ef4ef): check-test-migration-runner.py's counted lines (its arms print
    # '  [PASS] <label>', which GATEEV does not count: checks 0). cases= is its arm count (13 at d27ef4ef; its own test
    # test-check-test-migration-runner.py proves cases= equals the arms and the [PASS] lines). Floor 13: a run that lost arms refuses.
    'scripts/check-test-migration-runner.py': r'TEST-MIGRATION-RUNNER VERDICT=PASS cases=(1[3-9]|[2-9][0-9]|[1-9][0-9]{2,}) failed=0 problems=0',
    'scripts/check-test-migration-runner.py+--self-test': r'TEST-MIGRATION-RUNNER SELF-TEST VERDICT=PASS cases=(1[3-9]|[2-9][0-9]|[1-9][0-9]{2,}) failed=0',
    # L9 10 Dec (XO ruling 4 owner fix + observer YES, #84942, L4 2d10c1ba): sync-chat-catalogue-mirror.py's counted last lines. keys floor
    # 1300 (1360 at 2d10c1ba; L4's headroom for legitimate removals; an emptied catalogue refuses); entries == keys*4 is the script's own check
    # (the fullmatch cannot test it); cases floor 26 (its self-test count at 2d10c1ba).
    'scripts/sync-chat-catalogue-mirror.py': r'SYNC-CHAT-CATALOGUE-MIRROR VERDICT=PASS keys=(1[3-9][0-9]{2}|[2-9][0-9]{3}|[1-9][0-9]{4,}) locales=4 entries=[1-9][0-9]* drift=0 problems=0',
    'scripts/sync-chat-catalogue-mirror.py+--self-test': r'SYNC-CHAT-CATALOGUE-MIRROR SELF-TEST VERDICT=PASS cases=(2[6-9]|[3-9][0-9]|[1-9][0-9]{2,}) failed=0',
    # L9 5 Dec (L7 #85753): its "  ok   … COULD-NOT-LOOK (2), never a pass" check names a bad word, so the generic rule can never
    # credit it; its failures print "  FAIL " (sbad) and its last line is the count.
    'scripts/release/test-release-scripts.sh': r'test-release-scripts: 0 failed',
    # L9 4 Dec (XO GO ~00:2xZ, #85566 C-B, L2): these scripts carry their self-test built in (--self-test), with no test-*.sh file;
    # each serves itself (rr/script-serves.txt) and only its exact final success line credits it (the shape of the entries above).
    'scripts/ship-train-only.sh': r'SELF-TEST PASSED \([1-9][0-9]* arms\)',
    'scripts/ship-merge.sh': r'SELF-TEST PASSED \([1-9][0-9]* arms\)',
    'scripts/skillgate-hook-selftest.sh': r'SKILLGATE-HOOK-SELFTEST rc=0',
    'scripts/train-fix.sh': r'TRAIN-FIX SELF-TEST PASS',
    'scripts/train-verdict-notice.sh': r'SELF-TEST PASSED \([1-9][0-9]* arms\)',
    # L9 5 Dec (observer 15:34/15:46; before its rows run, the PR untouched): config-safety-battery's in-script --self-test ends on a
    # line with no counts, so it cannot meet SELFTEST_FORM. Keyed "+--self-test": it grades ONLY a row that ran --self-test; the
    # battery's plain (12-gate) row has no key here and grades exactly as before.
    'scripts/config-safety-battery.sh+--self-test': r'\u2705 SELF-TEST GREEN \u2014 battery classifiers \+ verdict math discriminate \(no false-green\)\.',
    # L9 6 Dec (XO GO + observer GO 15:30, L3 #85878): check-issue-citations' --self-test ends on a line with no counts (:473-474), so
    # it cannot meet SELFTEST_FORM. Keyed "+--self-test": it grades ONLY a row whose one launcher line is exactly "<script> --self-test"
    # (selftest_run), never the live check (plain key, no entry here); fullmatch, so SELF-TEST FAILED or a cut line never credits.
    # L9 13 Dec CTBG-STRICT (#86374 8be4b5c3, Captain's API test fold; XO ask 03:3xZ): ci-test-baseline-grade.py --self-test ends on
    # "SELF-TEST PASS" (no count; printed only when all 13 check() cases pass, else "SELF-TEST FAIL" and exit 1: :268-269 at 8be4b5c3).
    # Its PASSING case lines name FAILED ("  ok   a coloured FAILED not in the baseline -> fail ..."), so the generic count reads bad=4
    # on a green run; its own failures print "  FAIL " (sbad). Keyed "+--self-test" (selftest_run: one exact launcher line); floor 13 below.
    'scripts/ci-test-baseline-grade.py+--self-test': r'SELF-TEST PASS',
    # .75 L9 15 Dec G065-STRICT (observer YES 05:30 AEDT + XO minute): g065-t3-value-level-both-halves.sh --self-test ends on
    # "SELFTEST passed=$pass failed=$fail" (:693 at main blob ec73ea43) and returns 0 only when fail is 0 AND pass >= 52 (:694); its passing
    # arms print nothing, so checks=0 and a SELFTEST_STRICT_MIN floor would refuse every green run. The floor of 52 is IN the pattern
    # (52-59, 60-99, or 3+ digits not starting 0) and must equal the script floor at :694: if that floor moves, change both together.
    'scripts/g065-t3-value-level-both-halves.sh+--self-test': r'SELFTEST passed=(?:5[2-9]|[6-9][0-9]|[1-9][0-9]{2,}) failed=0',
    'scripts/check-issue-citations.py+--self-test': r'SELF-TEST PASSED \u2014 the predicate flags live residuals, ignores historical prose, scopes to present-tense surfaces, and the floor catches a dried-up scan',
    # L9 8 Dec (after-tag text; the observer's 05:09/05:10 one-off for #85846 0f4b7082 is the bridge): verify-post-deploy-readiness'
    # --self-test ends on a line with no counts ("\u2705 SELF-TEST GREEN ...", printed only with exit 0: :1513 at 0f4b7082; the
    # failure line :1514 exits 2), so it cannot meet SELFTEST_FORM. Its passing case lines name FAILED / GAP (e.g. "ok   coverage:
    # iceberg adv + leg1 FAILED -> no gap"), so the generic count reads bad=60 on a green run; its own failures print "  FAIL "
    # (sbad). Keyed "+--self-test": it grades ONLY a row whose one launcher line is exactly "<script> --self-test" (selftest_run);
    # the script's plain live-deploy run has no key here and grades exactly as before (:744). Not in STRICT_PINNED.
    # L9 25 Dec KCR (#89568, L7; XO order 24 Dec 21:2xZ; the observer via XO to clear): key-copy-reach.py --self-test ends on this line only when
    # every case held (:self_test at 2528ba58: "KEY-COPY-REACH SELF-TEST FAIL" and rc 1 otherwise). Its failures print "FAIL <case>" with no
    # leading blanks (sbad cannot see them), so SELFTEST_FLAGGED_OK below reads the flagged lines too; floor 33 = its "ok   " lines there.
    'scripts/release/key-copy-reach.py+--self-test': r'KEY-COPY-REACH SELF-TEST PASS',
    'scripts/verify-post-deploy-readiness.sh+--self-test': r'\u2705 SELF-TEST GREEN \u2014 verdict logic discriminates \(no false-green, no false-red\)\.',
    # #85194 (observer YES 13:36 AEDT 8 Dec (delegated; not the Captain's words), via XO): its passing lines "  PASS  <stem>: ... => FAIL"
    # and "... FAIL signal=TERM ..." name the bad word (bad=18 on the real green at 43377e0e), so the generic count can never be 0; its real
    # failures print "  FAIL " (sbad) and its last line is exactly this (:164). Also needs SELFTEST_STRICT_MIN checks (below).
    'scripts/test-gate-verdict-lines.sh': r'TEST-GATE-VERDICT-LINES: PASS',
    # XO GO (a) 9 Dec (L3 ports #85953 / #85951; observer first). Their PASSING arm names carry the bad words ("PASS  SKIP-peer",
    # "PASS  JN-SKIP-MIGRATIONS", "PASS  BAKE-NFS-RPCBIND-MASK-FAIL", "PASS  BAKE-HOOK-FAIL"), so the generic count can never be 0.
    # Each prints its PASS line only when its fail counter is 0 AND its counted arms reach its literal floor, else VERDICT=FAIL exit 1
    # (NO-DATA exits 2). Their failed arms print "FAIL  <arm>" (no leading spaces, so sbad cannot see them; the postinst one prints
    # "  FAIL "): here rc 0 plus this exact line is the guard. The floor value is pinned (a PR that lowers it no longer matches); the
    # arm count is held by SELFTEST_STRICT_MIN below; the overrides that redirect what each one tests are in STRICT_PINNED.
    # :95-98 (blob 9b4fbb30 at b77fceaf): FLOOR=12 :25, 13 straight-line arms.
    'scripts/test-node-provision.sh': r'VERDICT=PASS arms=[1-9][0-9]* floor=12',
    # :102-105 (blob c06bc8c2 at b77fceaf): FLOOR=17 :26, 19 arms. The bringup and join gates are 5-line wrappers that exec this file.
    'scripts/test-cluster-mode-local-host-bind.sh': r'VERDICT=PASS arms=[1-9][0-9]* floor=17',
    'scripts/test-cluster-mode-local-bringup.sh': r'VERDICT=PASS arms=[1-9][0-9]* floor=17',
    'scripts/test-cluster-mode-local-join.sh': r'VERDICT=PASS arms=[1-9][0-9]* floor=17',
    # :472-474 (blob eab3a3ee at 3081e667): FLOOR=60 :38, 64 arms. test-bake-provision is a 5-line wrapper that execs this file.
    'scripts/test-appliance-image-vmware.sh': r'VERDICT=PASS arms=[1-9][0-9]* floor=6[147]',   # .103 L9 17 Dec #87173: FLOOR 64->67 (3 dracut arms) in the same PR (main 64, head 67)   # .102 L9 17 Dec #87165: its FLOOR moves 61->64 in the same PR (main 61, head 64); was 6[01]   # L9 10 Dec (observer YES + XO minute): #85669 moves its own floor to 61 (the floor moves in the same PR); MIN 64 unchanged
    'scripts/test-packer-nas-image.sh': r'test-packer-nas-image: PASS',   # L9 10 Dec (observer YES + XO minute, #85669 14663cb4): its last line (:220, printed only with 0 FAIL and >= its own floor); arm count via SELFTEST_STRICT_MIN
    'scripts/test-bake-provision.sh': r'VERDICT=PASS arms=[1-9][0-9]* floor=6[147]',   # .103 L9 17 Dec #87173: follows its target's floor (64 on main, 67 after #87173)   # .102 L9 17 Dec #87165: follows its target's floor (61 on main, 64 after #87165); was 6[01]   # .94 L9 16 Dec (#87084; observer YES 15:3xZ): the wrapper execs test-appliance-image-vmware.sh, whose floor #85669 moved to 61 (its pin took 6[01] then; this one was left at 60, so the wrapper never credited)
    # :121-123 (blob 3a7fdfcf at 3081e667): "VERDICT=PASS arms=$n" only when fail = 0 AND n >= 14 (the floor is literal in the test
    # and not printed); else "VERDICT=FAIL arms=$n" exit 1; its NO DATA (:24) exits 2. Its failures print "  FAIL " (:29, sbad).
    'scripts/test-postinst-rpcbind-mask.sh': r'VERDICT=PASS arms=[1-9][0-9]*',
    # L9 9 Dec (#85953 at ae4d6606, observer first): two more of its gates, green on l3s15953b and still refused.
    # :184-186 (blob f64fda38 at ae4d6606): FLOOR=40 :39, 44 arms; same shape as the ports above ("FAIL  <arm>", no sbad).
    'scripts/test-rest-bind-single-node.sh': r'VERDICT=PASS arms=[1-9][0-9]* floor=40',
    # :1002 (blob e2293dae at ae4d6606): this line only when fail = 0; its failures print "  FAIL " (:61, sbad). Its PASSING arms
    # name SAMPLECI_SKIP_PG ("ok   B9 SAMPLECI_SKIP_PG=1: ..."), which the generic count reads as SKIP (bad=2 on the green row).
    'scripts/test-provision-config-preserve.sh': r'test-provision-config-preserve: PASS',
}
# L9 10 Dec (same observer YES as _SMAP_V2 above, via XO): the 27 self-test lines of the sweep (GAPS.md [ST]). Keyed "<script>+--self-test":
# each grades ONLY a row whose one launcher line is exactly "GATE-CMD <label> <script> --self-test" (selftest_run), with rc 0, the repo
# script, GATEEV-STRICT sbad present and 0, and this exact final line (fullmatch). Where the line carries a count it must be >= 1 in
# the pattern. Countless ones credit max(checks, 1): a per-gate minimum (SELFTEST_STRICT_MIN) keys the plain script name and is
# not added here (after the cut). None of the plain keys is in STRICT_PINNED (that route refuses a self-test run).
_SMAP_ST = {
    'deploy/packer/scripts/write-image-manifest.sh+--self-test': 'SELF-TEST PASS — manifest records the full bake package set \\+ normalizes etcd; the mismatch arm proves the accuracy check can fail\\.',   # deploy/packer/scripts/write-image-manifest.sh:322 at 0a6af258
    'scripts/build-api-catalogue.py+--self-test': 'API-CATALOGUE SELF-TEST VERDICT=PASS arms=[1-9][0-9]*',   # scripts/build-api-catalogue.py
    'scripts/check-bin-target-tests.sh+--self-test': 'SELF-TEST OK',   # scripts/check-bin-target-tests.sh:416 at 0a6af258
    'scripts/check-catalog-backup-not-shipped.sh+--self-test': 'SELF-TEST PASS \\([1-9][0-9]* arms\\)',   # scripts/check-catalog-backup-not-shipped.sh:117 at 0a6af258
    'scripts/check-chat-appliance-bundle.sh+--self-test': 'self-test: ([1-9][0-9]*)/\\1 PASS',   # scripts/check-chat-appliance-bundle.sh:280,281 at 0a6af258
    'scripts/check-config-key-registry.sh+--self-test': '✅ SELF-TEST GREEN — SRC_CONST \\+ SRC_MACRO \\+ SRC_LIT \\+ SRC_MULTILINE \\+ SRC_WRAPPER \\+ SRC_CONST_ARRAY \\+ SRC_CONST_INDIRECT each fail loud on an undocumented key\\.',   # scripts/check-config-key-registry.sh:249 at 0a6af258
    'scripts/check-eval-licence.sh+--self-test': 'SELF-TEST PASS: [1-9][0-9]* arms \\(baseline, 60-day boundary both sides, claims, signature, kid key set, could-not-look\\)',   # scripts/check-eval-licence.sh:186 at 0a6af258
    'scripts/check-gate-trigger-coverage.py+--self-test': 'SELF-TEST PASS arms=[1-9][0-9]* failed=0',   # scripts/check-gate-trigger-coverage.py:143,159,165+2 at 0a6af258
    'scripts/check-integration-targets-compile.sh+--self-test': 'SELF-TEST OK',   # scripts/check-integration-targets-compile.sh:816 at 0a6af258
    'scripts/check-model-pack-asset-size.sh+--self-test': 'SELF-TEST PASS: baseline, at-cap, LLM, reranker, >cap embed/clip bundle, route-parity, LLM-headroom, unknown-kind, mixed, override and empty arms all fired\\.',   # scripts/check-model-pack-asset-size.sh:170 at 0a6af258
    'scripts/check-no-model-weights-in-package.sh+--self-test': 'SELF-TEST PASS \\([1-9][0-9]* arms\\)',   # scripts/check-no-model-weights-in-package.sh:277 at 0a6af258
    'scripts/check-package-ships-day1-provisioner.sh+--self-test': 'SELF-TEST PASS \\([1-9][0-9]* arms\\)',   # scripts/check-package-ships-day1-provisioner.sh:254 at 0a6af258
    'scripts/check-tests-lane.sh+--self-test': 'SELF-TEST PASS \\([1-9][0-9]* arms\\)',   # scripts/check-tests-lane.sh:139 at 0a6af258
    'scripts/check-tool-destructive-list.py+--self-test': 'TOOL-DESTRUCTIVE-LIST self-test PASS cases=[1-9][0-9]* bad=0',   # scripts/check-tool-destructive-list.py
    'scripts/check-vector-ratelimit-inventory.sh+--self-test': 'check-vector-ratelimit-inventory --self-test: PASS \\([1-9][0-9]* arms\\)',   # scripts/check-vector-ratelimit-inventory.sh:327 at 0a6af258
    'scripts/check-vector-ux-acceptance.py+--self-test': 'VECTOR-UX-ACCEPTANCE VERDICT=PASS failed=\\[\\] checked=\\[[^]]+\\] phase_b=CLOSED',   # scripts/check-vector-ux-acceptance.py:1017,1035 at 0a6af258
    'scripts/classification-bench/gen-calibration-corpus.py+--self-test': 'SELF-TEST: PASS',   # scripts/classification-bench/gen-calibration-corpus.py
    'scripts/classification-bench/reconcile-registry.py+--self-test': 'SELF-TEST: PASS — [1-9][0-9]* cases, 0 red',   # scripts/classification-bench/reconcile-registry.py:208 at 0a6af258
    'scripts/classification-bench/run-calibration.sh+--self-test': 'CALIBRATION: oracle guards PASS \\(golden currency \\+ registry reconciliation\\)',   # scripts/classification-bench/run-calibration.sh:81 at 0a6af258
    'scripts/nightly/redis-ready-pool.py+--self-test': 'POOL-PROBE-SELFTEST VERDICT=PASS cases=[1-9][0-9]* failed=0',   # scripts/nightly/redis-ready-pool.py:355,358,360 at 0a6af258
    'scripts/pilot-merge-gate.sh+--self-test': 'PILOT-GATE SELF-TEST PASSED \\([1-9][0-9]* arms\\)',   # scripts/pilot-merge-gate.sh:480 at 0a6af258
    'scripts/required-gates.py+--self-test': 'SELF-TEST PASSED \\([1-9][0-9]* arms\\)',   # scripts/required-gates.py:468 at 0a6af258
    'scripts/smoke-boot-sampleci-image.sh+--self-test': 'SELF-TEST PASS — the OOM guard fires at the boundary, --run gates the boot, and the health oracle can register failure\\.',   # scripts/smoke-boot-sampleci-image.sh:151 at 0a6af258
    'scripts/ExampleOrg-io-feature-battery.sh+--self-test': 'SELF-TEST: PASS \\([1-9][0-9]* arms, 0 failures\\) — the battery can go red\\.',   # scripts/ExampleOrg-io-feature-battery.sh:1771 at 0a6af258
    'scripts/test-sampleci-agent-package-dark.sh+--self-test': 'E4-SELFTEST ok=([1-9][0-9]*) wrong=0 \\(expected ok=\\1 wrong=0\\)',   # scripts/test-sampleci-agent-package-dark.sh
    # L9 16 Dec #86949 (L3, agents-runtime XO MAJOR): the E4 gate renamed (dark -> runtime-on); same self-test line (:284 at 1c8c2688). The old key stays until the old path is gone from every open PR.
    'scripts/test-sampleci-agent-package-runtime-on.sh+--self-test': 'E4-SELFTEST ok=([1-9][0-9]*) wrong=0 \\(expected ok=\\1 wrong=0\\)',   # scripts/test-sampleci-agent-package-runtime-on.sh
    'scripts/train-host-ec2.sh+--self-test': 'TRAIN-HOST SELF-TEST VERDICT=PASS arms=[1-9][0-9]*',   # scripts/train-host-ec2.sh:2199,2200 at 0a6af258
    'scripts/train2-daemon.py+--self-test': 'TRAIN2-DAEMON VERDICT=PASS self-test',   # scripts/train2-daemon.py:107,6139,6140+6 at 0a6af258
}
assert len(_SMAP_ST) == 28 and all(k.endswith('+--self-test') for k in _SMAP_ST) and not set(_SMAP_ST) & set(SELFTEST_STRICT), 'smap: 28 self-test keys (27 + the renamed E4 runtime-on key, .88)'
SELFTEST_STRICT.update(_SMAP_ST)
# Observer YES 13:36 AEDT 8 Dec (delegated; not the Captain's words), via XO: a per-gate MINIMUM of counted check lines (GATEEV checks =
# the step's "  ok "/"  PASS " lines), applied in the strict path after the final-line match, for a gate whose final line carries no
# count. Every other strict entry keeps today's rule (no minimum). test-gate-verdict-lines: 26 = its arm calls at 43377e0e (#85194):
# 23 top-level arm/sigarm calls + 2 mutant arms + the --list-workspaces check, each printing one "  PASS  " line (real green: checks=26).
# Recount them (grep -cE '^ *(arm|sigarm) "' + the list check) whenever that script's arms change.
SELFTEST_STRICT_MIN = {'scripts/test-gate-verdict-lines.sh': 26,
                       'scripts/release/key-copy-reach.py+--self-test': 33,   # L9 25 Dec KCR: its ok lines at #89568 2528ba58 (52 at cfee4d79)
                       'scripts/ci-test-baseline-grade.py+--self-test': 13,   # L9 13 Dec CTBG-STRICT (keyed like its strict line; the self-test branch reads this key first): its 13 check() calls at #86374 8be4b5c3 (grep -c '^ *check("')
                       'scripts/check-vector-live-tiers-selftest.sh': 44,   # L9 13 Dec VLT-STRICT (XO+observer YES): 44 arms at #86374 8be4b5c3; a gutted self-test refuses
                       # XO GO (a) 9 Dec: each one's arm count at its PR head (checks = its counted PASS lines on the green rows)
                       'scripts/test-node-provision.sh': 13, 'scripts/test-cluster-mode-local-host-bind.sh': 19,
                       'scripts/test-cluster-mode-local-bringup.sh': 19, 'scripts/test-cluster-mode-local-join.sh': 19,
                       'scripts/test-appliance-image-vmware.sh': 64, 'scripts/test-bake-provision.sh': 64,
                       'scripts/test-postinst-rpcbind-mask.sh': 14,
                       # L9 9 Dec (#85953 ae4d6606, green l3s15953b): checks=44 and checks=95
                       'scripts/test-rest-bind-single-node.sh': 44, 'scripts/test-provision-config-preserve.sh': 95,
                       # L9 10 Dec (#85747 / #85654): the ledger's own floor (:120); deploy-ec2's 30 ok calls
                       'scripts/test-release-ledger.sh': 30, 'keyservice/scripts/test-deploy-ec2.sh': 30,
                       # L9 10 Dec (observer YES + XO minute): main's 22-check copy; raise to 24 once #85669 is on main and no open triggering head carries 22 (L9 owns)
                       'scripts/test-packer-nas-image.sh': 22,
                       # L9 11 Dec (observer YES + XO minute, #85669 l8qc15669b-14663cb4-n): arms=11 floor=11, on main since #82798
                       'scripts/test-quiet-console.sh': 11}
assert set(SELFTEST_STRICT_MIN) <= set(SELFTEST_STRICT), 'SELFTEST_STRICT_MIN names a gate outside the strict map'

def strict_min_why(ev, g_):
    """Pure. None when g_ has no minimum or the step counted at least that many check lines; else the refusal."""
    mn = SELFTEST_STRICT_MIN.get(g_)
    if mn is None or (ev.get('checks') or 0) >= mn: return None
    return 'strict minimum: %d check line(s) counted for %s, needs at least %d (its arm count; a run that lost arms)' % (ev.get('checks') or 0, os.path.basename(g_), mn)

# Review HIGH-1 (L9 6 Dec): the strict branch reads neither the step command nor the row header, and these four gates have their own
# redirect hooks (nas-deb --builder :69, image NAS_CHECK_SCRIPT :22, bake NAS_BAKE_SCRIPT :31), so for them the step must be the bare
# gate command and the row header must name no GLOBAL deny word and none of the gate's own overrides (env census of each script).
STRICT_PINNED = {
    'scripts/test-build-sampleci-nas-deb.sh': ['GETENT_RC', 'SAMPLECI_NAS_RC', 'RUN_RC', 'SDRUN_RC'],
    'scripts/test-check-nas-appliance-image.sh': ['NAS_CHECK_SCRIPT', 'KFP'],
    'scripts/test-bake-nas-provision.sh': ['NAS_BAKE_SCRIPT', 'BAKE_NOW', 'DPKG_FAIL', 'UPKEY'],
    'scripts/test-g025-script-licence-wiring.sh': [],
    'scripts/test-dev-iceberg-stack-admin-password.sh': ['SAMPLECI_DEV_ADMIN_PASSWORD'],   # r37 item 1 (SUT fixed at :25)
    # census of the script at 28139001 (L9 6 Dec, observer 20:15): read and never set (FIRST_START_TEST_ROOT re-roots the tree under test),
    # then every word set only in some arms and read with a default elsewhere; all kept (none proven arm-only)
    'scripts/test-first-start-console.sh': ['FIRST_START_TEST_ROOT', 'BG_RC', 'FS_FAILED_RC', 'FS_STATE', 'IP_ADDR', 'IP_FAILS', 'SAMPLECICTL_RC',
                                            'SAMPLECI_GENERIC', 'SAMPLECI_KMS_PASSPHRASE', 'SAMPLECI_WEBAUTHN_RP_ID', 'SEED', 'SOVCTL_RC', 'FIRST_START_SRC',
                                            '_SAMPLECI_GENERIC_SHOW_ONCE', 'NEW_STEPS', 'NOCODE'],
    # census of the script at 28139001 (L9 6 Dec): the enroll stub's default RCC_STUB_RC (and the RCC_STUB_ARGV it writes), and the words read
    # only in its quoted probe code or grep text (ALB_SG_ID, CURRENT_PHASE_LABEL, PHASE_TIMINGS); the rest are bash built-ins or loop vars
    'deploy/test-sampleci-cluster-deploy.sh': ['RCC_STUB_RC', 'RCC_STUB_ARGV', 'ALB_SG_ID', 'CURRENT_PHASE_LABEL', 'PHASE_TIMINGS'],
    # XO GO (a) 9 Dec (L3 ports): each script's env words that swap the file under test or a stub's verdict (census of the blobs above)
    'scripts/test-node-provision.sh': ['NP_FILE'],
    'scripts/test-cluster-mode-local-host-bind.sh': ['BRINGUP_FILE', 'JOIN_FILE'],
    'scripts/test-cluster-mode-local-bringup.sh': ['BRINGUP_FILE', 'JOIN_FILE'],
    'scripts/test-cluster-mode-local-join.sh': ['BRINGUP_FILE', 'JOIN_FILE'],
    'scripts/test-appliance-image-vmware.sh': ['APPLIANCE_TEST_ROOT', 'MASK_FAIL', 'MASK_NOOP', 'KMETA', 'DPKG_STATUS', 'HAVE_VERB', 'HOOK_OK', 'SAMPLECI_BAKE_ONLY', 'T_DRACUT_BIN'],   # .103 #87173: T_DRACUT_BIN swaps the dracut stub
    'scripts/test-bake-provision.sh': ['APPLIANCE_TEST_ROOT', 'MASK_FAIL', 'MASK_NOOP', 'KMETA', 'DPKG_STATUS', 'HAVE_VERB', 'HOOK_OK', 'SAMPLECI_BAKE_ONLY', 'T_DRACUT_BIN'],   # .103 #87173: T_DRACUT_BIN swaps the dracut stub
    'scripts/test-postinst-rpcbind-mask.sh': ['SAMPLECI_POSTINST_PATH'],
    # L9 9 Dec: rest-bind reads RB_TEST_ROOT (:29, the tree under test); provision-config-preserve reads its stubs' T_* switches
    # (:219-597, e.g. T_STOP_AFTER_INSTALL ends the stub early), TMPDIR (:57) and the I_PORT / H_PORT probes (:739, :867)
    'scripts/test-rest-bind-single-node.sh': ['RB_TEST_ROOT'],
    'scripts/test-provision-config-preserve.sh': ['T_*', 'TMPDIR', 'I_PORT', 'H_PORT'],
}
assert set(STRICT_PINNED) <= set(SELFTEST_STRICT), 'STRICT_PINNED names a gate outside the strict map'
# .80 L9 15 Dec (#86776; observer 15:48 AEDT condition; .79 put it in gate-map v2, which needs the generic bad count 0, and the real row
# l6kd16776-33fdc039-t has bad=3 from three PASSING "  ok " arm lines naming SKIP / FAIL / NO DATA, sbad=0): the strict path, the
# feature-battery red-proof's precedent. Its own last line (:689 at 33fdc039) is "== $((T-F))/$T passed, $F failed ==": credit only
# N equal to T (backref) with "0 failed"; a skipped case, a failure or no line is not green. Its own failures print "  FAIL " (sbad).
# Pinned (bare command only) with its env inputs denied; floor 140 = its arm count at 33fdc039 (a run that lost arms refuses).
# Fixture: stage-16776b/test-16776-strict.sh.
# .96 L9 17 Dec #87145 (observer YES): check-vector-rag-provisioner-selftest.sh prints passing arm descriptions that name "FAILED"
# records (bad=113 on cover17145one-fe65901f-m, sbad=0), so the strict path. Its last line (:3850 at fe65901f) is
# "HN VERDICT=<v> arms_run=<ran> floor=<len ARMS> pass=<ran-failed> fail=<failed>": credit only PASS with arms_run, floor and pass
# all equal (a full run, every arm passed) and that count at least 333 (its arms at fe65901f); fewer arms, a subset run, one
# failure or the --selftest-llm-pack line ("HN LLM-PACK ...") is no credit. Pinned (bare command); PROVISIONER picks the script
# under test and HN_* are the arms' own stub knobs, so a header naming them refuses.
_HNV = 'scripts/check-vector-rag-provisioner-selftest.sh'
assert _HNV not in SELFTEST_STRICT and _HNV not in STRICT_PINNED and _HNV not in SELFTEST_STRICT_MIN and _HNV not in GATE_SUCCESS_MAP_V2, 'hnv: already mapped'
SELFTEST_STRICT[_HNV] = r'HN VERDICT=PASS arms_run=(?P<n>33[3-9]|3[4-9][0-9]|[4-9][0-9]{2}|[1-9][0-9]{3,}) floor=(?P=n) pass=(?P=n) fail=0'
STRICT_PINNED[_HNV] = ['PROVISIONER', 'HN_*', 'SAMPLECI_*', 'LOCK_HOLDER', 'LAKEKEEPER_ROUTER_URL', 'PGPASSFILE']
# .97 L9 17 Dec #87145 (observer YES, a security gate: the conditions are the ruling): test-provision-vector-rag-lock.sh's last line
# (:179 at fe65901f) is "LOCK-TEST VERDICT=PASS" with no count; its 12 check() calls each print "  PASS  " / "  FAIL  " (sbad).
# Credit only the whole line, rc 0, sbad 0, checks >= 12; LOCK_TEST_ALLOW_SKIP=1 prints VERDICT=SKIPPED with exit 0 (never this
# line) and is denied with PROVISIONER (the script under test) in the header. Fixture: sigcopy/t-lk97.py.
_LK = 'scripts/test-provision-vector-rag-lock.sh'
assert _LK not in SELFTEST_STRICT and _LK not in STRICT_PINNED and _LK not in SELFTEST_STRICT_MIN and _LK not in GATE_SUCCESS_MAP_V2, 'lk: already mapped'
SELFTEST_STRICT[_LK] = r'LOCK-TEST VERDICT=PASS'
SELFTEST_STRICT_MIN[_LK] = 12
STRICT_PINNED[_LK] = ['LOCK_TEST_*', 'PROVISIONER']
# .100 L9 17 Dec #87136 (observer YES pending): the gateway release-gates harness. Its passing arm "a FAIL record -> 1" names FAIL, so the
# lenient reader counts bad=1 on a clean 65/65 run; strict: sbad 0, the exact summary line, N>=65 (the count at d20c1555), env pinned.
_GWRG = 'deploy/test-ExampleOrg-gateway-release-gates.sh'
SELFTEST_STRICT[_GWRG] = r'gateway release-gates harness: (?P<n>6[5-9]|[7-9][0-9]|[1-9][0-9]{2,})/(?P=n) passed, 0 failed'
SELFTEST_STRICT_MIN[_GWRG] = 65
STRICT_PINNED[_GWRG] = ['GW_*', 'STUB_SKIP', 'PRE_*_REF', 'REAL_DEB']
# .101 L9 17 Dec #87158 (observer YES pending): the OCR add-on install-log test. Its passing arm L3 says "install FAILED" (the
# provision goes on without OCR), so the lenient reader counts bad=1 on a clean 4/4 run; strict: sbad 0 ("  FAIL " lines), the exact
# summary line, N>=4 (the count at 8f9db412), env pinned (PROVISIONER is its alternate-provisioner knob).
_PAIL = 'scripts/test-provision-addon-install-log.sh'
assert _PAIL not in SELFTEST_STRICT and _PAIL not in STRICT_PINNED and _PAIL not in SELFTEST_STRICT_MIN, 'pail: already mapped'
SELFTEST_STRICT[_PAIL] = r'provision-addon-install-log: (?P<n>[4-9]|[1-9][0-9]+)/(?P=n) passed, 0 failed'
SELFTEST_STRICT_MIN[_PAIL] = 4
STRICT_PINNED[_PAIL] = ['PROVISIONER', 'STUB_MODE', 'SAMPLECI_ADDON_INSTALL_LOG']
# .105 L9 17 Dec #87159 (standing strict-line ruling): the provision fetch-retry test. Its passing arm "the saved file is the full
# body (4073 bytes), not a partial one" names PARTIAL, so GATE-INVERT's vacuity screen refuses a clean 8/8 run; strict: sbad 0, the exact
# verdict line (checks counts every ok and FAIL arm, failed=0, so passed == total), N>=8 (the arm count at 8b107b26), curl's proxy env
# denied (the script and its extracted sampleci_fetch read no env of their own; curl reads these).
_PFR = 'scripts/test-provision-fetch-retry.sh'
assert _PFR not in SELFTEST_STRICT and _PFR not in STRICT_PINNED and _PFR not in SELFTEST_STRICT_MIN, 'pfr: already mapped'
SELFTEST_STRICT[_PFR] = r'PROVISION-FETCH-RETRY VERDICT=PASS checks=(?P<n>[8-9]|[1-9][0-9]+) failed=0'
SELFTEST_STRICT_MIN[_PFR] = 8
STRICT_PINNED[_PFR] = ['http_proxy', 'HTTP_PROXY', 'https_proxy', 'HTTPS_PROXY', 'ALL_PROXY', 'all_proxy', 'CURL_HOME']
_KD = 'scripts/test-run-ExampleOrg-io-battery.sh'
assert _KD not in SELFTEST_STRICT and _KD not in STRICT_PINNED and _KD not in SELFTEST_STRICT_MIN, 'kd: already mapped'
SELFTEST_STRICT[_KD] = r'== (?P<n>[1-9][0-9]*)/(?P=n) passed, 0 failed =='
STRICT_PINNED[_KD] = ['FAKE_ARC_*', 'SC_LEGS', 'EXAMPLEORGIO_*', 'SSM_SECRETS_TOOL', 'SAMPLECI_ICEBERG_URL']
SELFTEST_STRICT_MIN[_KD] = 140
# L9 12 Dec (XO route (a) for #86274; observer YES <placeholder> (delegated; not the Captain's words), via XO): the three
# vector-security-suites harness tests. Their PASSING arm names carry the bad words ("RED on the ... mutant", "FAILED", "BUILD-FAILED"),
# so the generic count is never 0 (bad=1/2/1 on the green l6gw16274-640bfb23-k) and the V2 map (bad 0) cannot credit them: the strict
# self-test map can (rc 0, src=repo, GATEEV-STRICT sbad 0, the exact final line, the check floor, the pinned bare command). Each line
# prints ONLY when fails=0 and is followed by exit 0 (each fail() does fails=$((fails + 1))), at 640bfb23:
#   failure-log :176 'if [ "$fails" -eq 0 ]; then echo "PASS: every arm holds"; exit 0; fi'  (fail() :55; else :177 "FAIL: N arm(s) failed"; exit 1)
#   scope       :165 the same line                                                          (fail() :50; else :166 the same FAIL; exit 1)
#   lock        :256 'echo "test-check-vector-security-suites-lock: all $( [ "$nas" -eq 0 ] || echo applicable) arms hold"; exit 0'
#               (fail() :63; else :257 "...: N arm(s) FAILED"; exit 1); with nas=0 the line has two spaces ("all  arms hold").
# Floors = the checks counted on that green row (failure-log 10 / scope 13 / lock 17). Pinned words: what the scripts or their stubs read (STUB_FAIL,
# STUB_MODE, REC, BUILD_LOCK_HOLD_STATE, VECTOR_SECURITY_KEEP_TEST_BINARIES): a row header naming one refuses.
_ST_VSS = {
    'scripts/test-check-vector-security-suites-failure-log.sh': r'^PASS: every arm holds$',
    'scripts/test-check-vector-security-suites-scope.sh': r'^PASS: every arm holds$',
    'scripts/test-check-vector-security-suites-lock.sh': r'^test-check-vector-security-suites-lock: all (?:applicable)? arms hold$',
}
assert not set(_ST_VSS) & (set(SELFTEST_STRICT) | set(GATE_SUCCESS_MAP) | set(GATE_SUCCESS_MAP_V2)), 'vss: already mapped'
SELFTEST_STRICT.update(_ST_VSS)
SELFTEST_STRICT_MIN.update({'scripts/test-check-vector-security-suites-failure-log.sh': 10,
                            'scripts/test-check-vector-security-suites-scope.sh': 13,
                            'scripts/test-check-vector-security-suites-lock.sh': 17})
STRICT_PINNED.update({k: ['STUB_*', 'REC', 'BUILD_LOCK_HOLD_STATE', 'VECTOR_SECURITY_*'] for k in _ST_VSS})
# .82 L9 15 Dec (#86739; observer 17:30 AEDT: stage it, fixture from the real row, back to the observer before install). The
# --self-test of scripts/check-no-system-openssl.sh ends on the bare line "SELF-TEST PASS" (:160 at e6b8ad04, printed only when
# ok=1, then return 0; else :161 "SELF-TEST FAIL", return 1), so it cannot meet SELFTEST_FORM. Its 8 arms (:151-158) each print
# "  ok  <arm> -> exit <rc> (<phrase>)" on a pass (checks) and "SELF-TEST FAIL [<arm>]: ..." on a failure (ok=0, so no PASS line).
# Keyed "+--self-test" only: credited only by a self-test run whose one launcher line is "<script> --self-test" (selftest_run);
# the script takes no other self-test spelling (:166-168, exit 64). Each arm sets CHECK_NO_OPENSSL_ROOT / _WORKSPACES itself (:144).
# Floor 8 = its arm count at e6b8ad04 (real row l6ns16739-e6b8ad04-9: checks=8 bad=0 sbad=0 rc 0). The plain gate key is unchanged.
_NSO = 'scripts/check-no-system-openssl.sh+--self-test'
assert _NSO not in SELFTEST_STRICT and _NSO not in SELFTEST_STRICT_MIN, 'nso: already mapped'
SELFTEST_STRICT[_NSO] = r'SELF-TEST PASS'
SELFTEST_STRICT_MIN[_NSO] = 8

# .83 L9 15 Dec #86866 (observer YES 20:15 + 20:26 AEDT, delegated: the self-serve line, and "SELF-TEST PASS with failed=0 and a case
# count at or above a floor, say 70"): scripts/nas-cert-harness/windows-smb-matrix/backend/backend-diff.py --self-test (argparse,
# :1061 at f82fc6aa) ends on "SELF-TEST PASS|FAIL cases=N failed=F" (:1047), so it cannot meet SELFTEST_FORM and was never credited
# (l1be16866-f82fc6aa-f5: checks 96, bad 0, sbad 0, rc 0, final "SELF-TEST PASS cases=79 failed=0"). The floor of 70 is IN the pattern
# (70-99, or 3+ digits not starting 0), a little under the 79 cases at f82fc6aa, so added cases never trip it and deleting most do.
# Keyed "+--self-test" only (selftest_run: one exact launcher line). The plain gate key is unchanged.
_BDF = 'scripts/nas-cert-harness/windows-smb-matrix/backend/backend-diff.py+--self-test'
assert _BDF not in SELFTEST_STRICT and _BDF not in SELFTEST_STRICT_MIN, 'bdf: already mapped'
SELFTEST_STRICT[_BDF] = r'SELF-TEST PASS cases=(?:[7-9][0-9]|[1-9][0-9]{2,}) failed=0'

# .84 L9 15 Dec #86869 (observer 21:48 AEDT, delegated: "its pattern should carry the mutant count the same way this one carries the
# case count"): scripts/nas-cert-harness/windows-smb-matrix/selftest-eh.sh serves itself and parity-diff.py (rr/script-serves.txt :69-70).
# Its last line must be "EH-SELFTEST PASS mutants_red=N of=T" (L7's final-line change): every mutant graded red (N == T, a
# back-reference) and at least 9 of them (the 9 at c918f52f), so a mutant dropped, surviving or crashing cannot sign. Keyed
# "+--self-test" only (selftest_run: one exact launcher line). The plain gate key is unchanged.
_EHS = 'scripts/nas-cert-harness/windows-smb-matrix/selftest-eh.sh+--self-test'
assert _EHS not in SELFTEST_STRICT and _EHS not in SELFTEST_STRICT_MIN, 'ehs: already mapped'
SELFTEST_STRICT[_EHS] = r'EH-SELFTEST PASS mutants_red=(?P<n>9|[1-9][0-9]+) of=(?P=n)'
# .84 (same PR): scripts/nas-cert-harness/windows-smb-matrix/backend/selftest.sh serves itself (rr/script-serves.txt :59) and ends on
# "BACKEND-SELFTEST PASS|FAIL" (:77 at 68f2446e), never the SELFTEST_FORM, so its self-test run could not be credited. Countless, as the
# sweep's 'SELF-TEST OK' lines: PASS needs fail=0, which needs backend-diff.py --self-test rc 0 and selftest-eh.sh rc 0 (each graded by
# its own floored entry above), the end-to-end barrier rows and the empty-name hold. Keyed "+--self-test" only.
_BST = 'scripts/nas-cert-harness/windows-smb-matrix/backend/selftest.sh+--self-test'
assert _BST not in SELFTEST_STRICT and _BST not in SELFTEST_STRICT_MIN, 'bst: already mapped'
SELFTEST_STRICT[_BST] = r'BACKEND-SELFTEST PASS'

# L9 5 Dec (XO GO + observer 15:34/15:46, one rule for every author). A row step whose launcher prints exactly one
# "GATE-CMD T:<stem>+self-test <script> --self-test" line is a SELF-TEST RUN: the collector files its GATEEV under the key
# "<script>+--self-test" (never the plain key), and it is credited ONLY by selftest_row_covered() (the scripts-only rule's
# in-script --self-test selection, or a self-serve line), never by an arm NOT-RUN/CB cover, a claimed gate, an OWN-T or a
# served target (all read the plain key). It grades by its SELFTEST_STRICT line (key "<script>+--self-test", else "<script>"),
# else by the ONE form "<script basename> --self-test: passed=<N> failed=0" with N >= 1; always rc 0, src repo, sbad 0.
SELFTEST_SUFFIX = '+--self-test'
SELFTEST_ARG_SPELLINGS = ('--self-test', '--selftest', 'self-test', 'selftest')   # L9 13 Dec STV: local-gates.tsv uses all four for a script's own self-test
# XO 6 Dec GO (L6 proposal, gaterow 994c0193 ships the live required contexts): the rcc gate prints no ok/PASS lines (checks=0)
# and its last line is its 'Examined ...' summary, so it credits only on: rc 0, src=repo, bad=0, exactly ONE launcher line
# "RCC-CONTEXTS-SHIPPED fetched=<ts> [...]" (the list read from the live branch protection at launch) BEFORE exactly one
# "OK: all N required context(s) are produced" line with N >= 1, all in the same step (collector @@RC). rc 2 never credits.
RCC_GATE = 'scripts/check-required-contexts-are-produced.py'
SELFTEST_FORM = re.compile(r'(?P<name>[A-Za-z0-9._-]+) --self-test: passed=(?P<p>[0-9]+) failed=(?P<f>[0-9]+)')
SELFTEST_FORM_TXT = '"<script basename> --self-test: passed=<N> failed=0" (N >= 1)'

def selftest_label(f):
    """The self-test row's own step label, distinct from the plain gate row's T:<stem> (both can stand at one head)."""
    return 'T:' + gate_row_label(f) + '+self-test'

SELFTEST_FLAGGED_OK = ('scripts/release/key-copy-reach.py+--self-test',)   # L9 25 Dec KCR: every line of the run that holds a bad word (GATEEV-BAD) was read whole and is an ok line, else no credit
def flagged_not_ok(ev):
    """Pure. None when each flagged line was read and has ok/PASS as its first word (status_pass_line); else the refusal."""
    b, gb = ev.get('bad'), ev.get('gb') or []
    if not isinstance(b, int) or b > STATUS_STRICT_CAP or len(gb) != b: return '%s flagged line(s), %d read' % (b, len(gb))
    x = [l for l in gb if not status_pass_line(l)]
    return 'a line that is no ok line: ' + x[0].strip()[:60] if x else None

def selftest_run(ev):
    """Pure. True only for a GATEEV filed under "<script>+--self-test" whose step printed exactly ONE launcher line, and that
    line is "GATE-CMD <selftest_label> <script> --self-test"."""
    k = ev['script']
    if not k.endswith(SELFTEST_SUFFIX): return False
    f = k[:-len(SELFTEST_SUFFIX)]; g = ev.get('gcmd') or []
    return len(g) == 1 and g[0][:2] == (selftest_label(f), f) and g[0][2] in SELFTEST_ARG_SPELLINGS   # L9 13 Dec GC2: the four self-test spellings (STV labels)

def gate_evidence(ev):
    """Pure (fixture-tested). Returns (counted_checks, reason): counted_checks > 0 only when rules (1)-(5) all hold."""
    gc = ev.get('gcmd') or []
    if len(gc) > 1: return 0, '%d GATE-CMD lines for %s in one step (one launcher line per step; a gate cannot print its own)' % (len(gc), ev['script'])
    if ev['script'].endswith(SELFTEST_SUFFIX):
        f = ev['script'][:-len(SELFTEST_SUFFIX)]
        if not selftest_run(ev): return 0, 'a --self-test run without exactly one launcher line "GATE-CMD %s %s --self-test"' % (selftest_label(f), f)
        # fsc review HIGH-1 (L9 6 Dec): a STRICT_PINNED gate is credited only by its bare, pinned gate run. Its self-test evidence carries no
        # step command (@@GI attaches to the plain key only), so strict_pin_check cannot read it: never credit that route.
        if f in STRICT_PINNED: return 0, 'strict pin: %s is credited only by its bare gate row (T:%s), never by a --self-test run' % (f, gate_row_label(f))
        if ev['rc'] != 0: return 0, 'rc %d' % ev['rc']
        if ev['src'] != 'repo': return 0, 'not the repo script at this head (src=%s)' % ev['src']
        if ev.get('sbad') is None: return 0, 'no GATEEV-STRICT line: re-run it'
        if ev['sbad'] > 0: return 0, '%d "  FAIL "/"  NO DATA " line(s)' % ev['sbad']
        fin = re.sub(r'\x1b\[[0-9;]*[A-Za-z]', '', ev.get('final', '')).replace('\r', '').strip()
        pat = SELFTEST_STRICT.get(ev['script']) or SELFTEST_STRICT.get(f)
        if pat:
            if not re.fullmatch(pat, fin): return 0, 'final line is not the exact self-test line of %s (%s)' % (os.path.basename(f), fin[:90] or 'none')
            mw = strict_min_why(ev, ev['script']) if ev['script'] in SELFTEST_STRICT_MIN else strict_min_why(ev, f)   # L9 13 Dec CTBG-STRICT: a "+--self-test" floor key first
            if mw: return 0, mw
            fw = flagged_not_ok(ev) if ev['script'] in SELFTEST_FLAGGED_OK else None   # L9 25 Dec KCR
            if fw: return 0, fw
            return max(ev.get('checks') or 0, 1), 'ok (self-test run, strict map)'
        m = SELFTEST_FORM.fullmatch(fin)
        if not m or m.group('name') != os.path.basename(f):
            return 0, 'final line is not the self-test form %s (%s)' % (SELFTEST_FORM_TXT, fin[:90] or 'none')
        if int(m.group('f')) != 0: return 0, 'self-test final line counts %s failure(s)' % m.group('f')
        if int(m.group('p')) < 1: return 0, 'self-test final line counts zero passes'
        return int(m.group('p')), 'ok (self-test form)'
    if gc and gc[0][:2] != ('T:' + gate_row_label(ev['script']), ev['script']):
        return 0, 'GATE-CMD %s %s is not this row step (T:%s %s)' % (gc[0][0], gc[0][1], gate_row_label(ev['script']), ev['script'])
    if ev['script'] in SELFTEST_STRICT:
        if ev['rc'] != 0: return 0, 'rc %d' % ev['rc']
        if ev['src'] != 'repo': return 0, 'not the repo script at this head (src=%s)' % ev['src']
        if ev.get('sbad') is None: return 0, 'no GATEEV-STRICT line (a gate row from before 3 Dec 03:2xZ: re-run it)'
        if ev['sbad'] > 0: return 0, '%d "  FAIL "/"  NO DATA " line(s)' % ev['sbad']
        fin = re.sub(r'\x1b\[[0-9;]*[A-Za-z]', '', ev.get('final', '')).replace('\r', '').strip()
        if not re.fullmatch(SELFTEST_STRICT[ev['script']], fin):
            return 0, 'final line is not the exact success line of %s (%s)' % (os.path.basename(ev['script']), fin[:90] or 'none')
        mw = strict_min_why(ev, ev['script'])
        if mw: return 0, mw
        if ev['script'] in STRICT_PINNED:   # review HIGH-1
            pw = strict_pin_check(ev)
            if pw: return 0, pw
        return max(ev.get('checks') or 0, 1), 'ok (self-test strict map)'
    if ev['script'] == 'scripts/check-tests-lane.sh':
        fin = re.sub(r'\x1b\[[0-9;]*[A-Za-z]', '', ev.get('final', '')).replace('\r', '').strip()
        # XO 6 Dec ruling (a) (L1 #85706) + observer 07:10: main's CURRENT wording (check-tests-lane.sh :554-556, exit 0, before
        # #85194's NOTHING-TO-RUN form lands) counts the same way, and only so: rc 0, the repo script, no bad line, its exact
        # final line, and the signer's OWN diff of the head against its merge-base touches no backend code (above). The
        # script's word alone never credits.
        if fin == MAIN_NOTHING_FINAL:
            if ev['rc'] != 0: return 0, 'rc %d' % ev['rc']
            if ev['src'] != 'repo': return 0, 'not the repo script at this head (src=%s)' % ev['src']
            if ev['bad'] > 0: return 0, '%d FAIL/NO DATA/SKIP/HARNESS/COULD-NOT-LOOK line(s)' % ev['bad']
            bt = ev.get('backend_touched')
            if bt is False and ev.get('readers_block', NTR_READERS_UNREAD) is not None: return 0, 'main "nothing to run", but the readers guard withholds: %s' % ev.get('readers_block', NTR_READERS_UNREAD)
            if bt is False: return 1, 'ok (main "nothing to run"; the PR head touches no backend code by an independent diff)'
            return 0, ('main "nothing to run" but the PR touches backend code: a scope bug' if bt else 'main "nothing to run" and the PR file list could not be read')
        if NOTHING_RE.fullmatch(fin):
            if ev['src'] != 'repo': return 0, 'not the repo script at this head (src=%s)' % ev['src']
            if ev['bad'] > 0: return 0, '%d FAIL/NO DATA/SKIP/HARNESS/COULD-NOT-LOOK line(s)' % ev['bad']
            bt = ev.get('backend_touched')
            if bt is False and ev.get('readers_block', NTR_READERS_UNREAD) is not None: return 0, 'NOTHING-TO-RUN, but the readers guard withholds: %s' % ev.get('readers_block', NTR_READERS_UNREAD)
            if bt is False: return 1, 'ok (NOTHING-TO-RUN; the PR head touches no backend scope by an independent diff)'
            if bt and ev.get('lock_only') is True:   # L9 9 Dec (XO, #86108): lock_only_read() above
                rb = ev.get('readers_block', NTR_READERS_UNREAD)
                return (1, 'ok (NOTHING-TO-RUN; a lockfile-only change, backend/Cargo.lock untouched)') if rb is None else (0, 'NOTHING-TO-RUN (lockfile-only), but the readers guard withholds: %s' % rb)
            return 0, ('NOTHING-TO-RUN but the PR touches backend scope: a scope bug' if bt else 'NOTHING-TO-RUN and the PR file list could not be read')
    if ev['rc'] != 0: return 0, 'rc %d' % ev['rc']
    if ev['src'] != 'repo': return 0, 'not the repo script at this head (src=%s)' % ev['src']
    if ev['bad'] > 0: return 0, '%d FAIL/NO DATA/SKIP/HARNESS/COULD-NOT-LOOK line(s)' % ev['bad']
    if ev['script'] == RCC_GATE:   # XO 6 Dec GO (L6 proposal): the same proof the per-head rcc one-off takes
        r = ev.get('rcc')
        if not r: return 0, 'no "OK: all N required context(s) are produced" line and no RCC-CONTEXTS-SHIPPED line in the step'
        if r['shipped'] != 1 or r['shipped_before_ok'] != 1:
            return 0, ('no RCC-CONTEXTS-SHIPPED line in the step (the contexts were not read from the live protection at launch)' if r['shipped'] == 0
                       else '%d RCC-CONTEXTS-SHIPPED lines, %d before the OK line (exactly one, before it)' % (r['shipped'], r['shipped_before_ok']))
        if r['ok'] != 1: return 0, '%d "OK: all N required context(s) are produced" lines (exactly one)' % r['ok']
        if r['n'] < 1: return 0, 'OK line counts %d required context(s) (N >= 1)' % r['n']
        if r.get('sn') != r['n']: return 0, 'OK line counts %d context(s) but the shipped list has %s (review MED-1: the gate must use the shipped list)' % (r['n'], r.get('sn'))
        return r['n'], 'ok (rcc shipped contexts: all %d produced)' % r['n']
    spec = GATE_SUCCESS_MAP.get(ev['script'])
    if spec:
        fin = re.sub(r'\x1b\[[0-9;]*[A-Za-z]', '', ev.get('final', '')).replace('\r', '').strip()
        m = re.fullmatch(spec[0], fin)
        if not m: return 0, 'final line is not the exact success line of %s (%s)' % (os.path.basename(ev['script']), fin[:90] or 'none')
        n = spec[1](m)
        if n < 1: return 0, 'success line carries a zero or mismatched count (%s)' % fin[:90]
        if ev['script'] in GATE_RUNS_TESTS:
            t = ev.get('tests') or 0
            if t < 1 and ev.get('nis') == 1 and ev['script'] in NARROW_NIS_GATES:
                return 1, 'ok (narrow: nothing in scope for this change; the twice-daily full run covers it)'
            if t < 1: return 0, 'no executed test counted in the step (%s test result/Summary lines)' % ('no' if ev.get('tests') is None else '0-pass')
            n = t
        return n, 'ok (exact map)'
    last = ev['last']
    m = None if last in ('VERDICT=PASS', 'RESULT: PASS') else re.fullmatch(r'([A-Za-z0-9][A-Za-z0-9_-]*): PASS', last)
    if m:
        nm = m.group(1).lower().replace('_', '-')
        if nm not in _gate_stem(ev['script']) and re.sub(r'-tests?$', '', nm) not in _gate_stem(ev['script']):
            return 0, 'PASS line names another gate (%s)' % m.group(1)
    elif last not in ('VERDICT=PASS', 'RESULT: PASS'):
        return 0, 'last verdict line is not its own PASS (%s)' % (last or 'none')
    if ev['checks'] < 1: return 0, 'no check line'
    return ev['checks'], 'ok'

# L9 27 Dec LANE-END (observer via XO 12:31:55 AEDT; delegated, not the Captain's words). A gate script that starts itself again
# inside a test lane (test-sampleci-memory-dropin.sh) ends on scripts/test-lane.sh's own closing line, one line AFTER its success line.
# That line is passed over ONLY when: it is the very last line, whole and exact, the same number three times (the collector prints
# @@GL only for that exact text; the back-reference here reads it again); the line right before it full-matches THIS gate's own
# success line in GATE_SUCCESS_MAP (the V2 map, the strict paths and every gate without an entry: unchanged); and the
# GATEEV-STRICT line is there with sbad 0 (this map asks for bad 0 only; the new way asks for both). One such line. Anything else
# between or after (a FAIL, a warning, a second lane line, "could not drop") refuses as before.
LANE_END_RE = re.compile(r'\[test-lane\] lane ([0-9]+) torn down \(dropped sample_project_test_l\1, flushed redis db \1\)')
_gate_evidence_v0 = gate_evidence
def gate_evidence(ev):
    spec, before = GATE_SUCCESS_MAP.get(ev.get('script')), ev.get('lane_before')
    if spec and before and ev.get('sbad') == 0 and LANE_END_RE.fullmatch(ev.get('final') or '') and re.fullmatch(spec[0], before):
        ev = dict(ev, final=before)
    return _gate_evidence_v0(ev)

_gate_evidence_v1 = gate_evidence
def gate_evidence(ev):
    """XO 6 Dec gate-map v2 (additive): exactly the v1 grade; only a step v1 credits 0 for a GATE_SUCCESS_MAP_V2 gate is tried
    against its exact success line under v1's rules (1) rc 0, (4) bad 0, (5) src=repo, one launcher line naming this step, plus
    the strict count (sbad present and 0). Pure (fixture: after-cut/gatemap/test-signer-gatemap.sh)."""
    c, w = _gate_evidence_v1(ev)
    spec = GATE_SUCCESS_MAP_V2.get(ev.get('script'))
    if c > 0 or not spec: return c, w
    gc = ev.get('gcmd') or []
    if len(gc) > 1 or (gc and gc[0][:2] != ('T:' + gate_row_label(ev['script']), ev['script'])): return c, w
    if ev.get('rc') != 0 or ev.get('src') != 'repo' or ev.get('bad', 1) > 0: return c, w
    if ev.get('sbad') is None: return 0, 'no GATEEV-STRICT line (a gate row from before 3 Dec 03:2xZ: re-run it)'
    if ev['sbad'] > 0: return 0, '%d "  FAIL "/"  NO DATA " line(s)' % ev['sbad']
    fin = re.sub(r'\x1b\[[0-9;]*[A-Za-z]', '', ev.get('final', '') or '').replace('\r', '').strip()
    m = re.fullmatch(spec[0], fin)
    if not m: return c, w
    n = spec[1](m)
    if n < 1: return 0, 'success line carries a zero count (%s)' % fin[:90]
    g_ = ev['script']; inv = ev.get('gi') or []
    if not inv: return 0, 'gate-map v2: the step command for %s is not readable in the row header (re-run it through the gate-row launcher)' % g_
    canon = re.compile(GATE_CMD_V2.get(g_) or (r'(?:env -C \.\. )?(?:bash|python3) (?:\.\./)?' + re.escape(g_)))
    odd = [x for x in inv if not canon.fullmatch(x.strip())]
    if odd: return 0, 'gate-map v2: the step runs %s as "%s": only %s credits' % (g_, odd[0][:90], 'its pinned command' if g_ in GATE_CMD_V2 else 'the bare gate command (no prefix, no argument)')
    if ev.get('gw') is None: return 0, 'gate-map v2: the row header words were not read'
    hit = sorted(w_ for w_ in ev['gw'] if gate_env_denied(g_, w_))
    if hit: return 0, 'gate-map v2: the row header names %s, which can change the verdict of %s: refuse' % (','.join(hit[:6]), g_)
    return n, 'ok (gate-map v2: its exact success line, its pinned command, no override named)'

def strict_pin_check(ev):
    """Pure (review HIGH-1). None when the STRICT_PINNED gate's step is its bare command and the row header names no denied word."""
    g_ = ev['script']; inv = ev.get('gi') or []
    if not inv: return 'strict pin: the step command for %s is not readable in the row header (re-run it through the gate-row launcher)' % g_
    canon = re.compile(r'(?:env -C \.\. )?(?:bash|python3) (?:\.\./)?' + re.escape(g_))
    odd = [x for x in inv if not canon.fullmatch(x.strip())]
    if odd: return 'strict pin: the step runs %s as "%s": only the bare gate command (no prefix, no argument) credits' % (g_, odd[0][:90])
    if ev.get('gw') is None: return 'strict pin: the row header words were not read'
    deny = GATE_ENV_DENY_GLOBAL + STRICT_PINNED[g_]
    hit = sorted(w_ for w_ in ev['gw'] if w_ == 'BASH_FUNC_EXPORTED' or any((d_.endswith('*') and w_.startswith(d_[:-1])) or w_ == d_ for d_ in deny))
    if hit: return 'strict pin: the row header names %s, which can change the verdict of %s: refuse' % (','.join(hit[:6]), g_)
    return None

def gate_env_denied(g_, w_):
    """Pure. True when header word w_ is in the GLOBAL list or the gate's own list (an entry ending in * is a prefix)."""
    for d_ in GATE_ENV_DENY_GLOBAL + GATE_ENV_DENY_V2.get(g_, []):
        if (d_.endswith('*') and w_.startswith(d_[:-1])) or w_ == d_: return True
    return w_ == 'BASH_FUNC_EXPORTED'
assert not set(GATE_SUCCESS_MAP_V2) & (set(GATE_SUCCESS_MAP) | set(SELFTEST_STRICT) | {RCC_GATE, 'scripts/check-tests-lane.sh'}), 'gate-map v2 overlaps a special path'

# L9 12 Dec GATE-INVERT (observer ruling for the Captain (delegated; not the Captain's words), via XO; on the Captain's 08:09Z
# order (d), retire hand-kept lists). An ORDINARY gate whose step was refused only for want of a positive PASS line
# ('last verdict line is not its own PASS' / 'no check line') credits when ALL hold: (a) GATEEV shows the repo's own script at
# this head, rc 0, bad 0 (v1 reaches these reasons only after rc 0, src=repo and bad 0 passed); (b) the step ran exactly its
# bare command (one readable @@GI line, the canonical `bash|python3 [../]<gate>`; no denied header word) and printed an end line;
# (c) the vacuity screen (@@GV: the gate's last 30 lines after the launcher's "-- tail" marker) found none of SKIP, SKIPPED,
# PARTIAL, NOT-RUN, NOT RUN, "0 tests", "running 0", executed=0, executed_tests=0, no-op, "nothing to", VERDICT=FAIL,
# VERDICT=PARTIAL (case-insensitive). NEVER credited this way: a security gate (rr/security-gates.txt, or a path naming
# secret/leak/zero-leak/fail-closed/redact; a missing, unreadable or empty file makes EVERY gate a security gate: fail closed);
# a gate in GATE_INVERT_DENY (a known vacuous-green mode, with its reason) or GATE_OUT_V3; any gate with a positive entry
# (GATE_SUCCESS_MAP / _V2 / SELFTEST_STRICT / STRICT_PINNED / GATE_RUNS_TESTS / rcc / check-tests-lane: its exact line, with
# its floor, still decides); a --self-test run (passed=N failed=0 stays).
SECURITY_GATES_FILE = RR + '/security-gates.txt'
SEC_NAME_WORDS = ('secret', 'leak', 'zero-leak', 'fail-closed', 'redact')
GATE_INVERT_DENY = {}   # '<gate path>': '<its known vacuous-green mode>'; one line per gate, each with its reason
INVERT_ELIGIBLE = ('last verdict line is not its own PASS', 'no check line')
VACUITY_TXT = 'SKIP/SKIPPED/PARTIAL/NOT-RUN/NOT RUN/0 tests/running 0/executed=0/executed_tests=0/no-op/nothing to/VERDICT=FAIL/VERDICT=PARTIAL'

def load_security_gates(path=None):
    """(frozenset or None, sha16). None = fail closed (every gate is a security gate): missing, unreadable, undecodable or empty."""
    try:
        with open(path or SECURITY_GATES_FILE, 'rb') as fh: raw = fh.read()
    except OSError: return None, 'missing'
    sha = hashlib.sha256(raw).hexdigest()[:16]
    try: s = frozenset(l.strip() for l in raw.decode('utf-8').splitlines() if l.strip() and not l.lstrip().startswith('#'))
    except UnicodeDecodeError: return None, sha
    return (s or None), sha
SECURITY_GATES, SECURITY_GATES_SHA = load_security_gates()

def is_security_gate(g, sec):
    """Pure. sec None = fail closed (True)."""
    if sec is None: return True
    return g in sec or any(w in g.lower() for w in SEC_NAME_WORDS)

# L9 12 Dec HERMETIC (observer ruling (4) (delegated; not the Captain's words), via XO): a security gate whose green depends on the
# row environment (GATE_OUT_V3 env census) credits ONLY from a hermetic row: a "GATE-ENV=clean T:<label>" line in the log, exactly
# ONE step command equal to the pinned `env -i <fixed exports> bash ../<gate>` (env -i: nothing else in the row header reaches it,
# so header words are not read), rc 0, src=repo, bad 0, GATEEV-STRICT sbad present and 0, its exact success line with N >= 1, and a
# clean vacuity screen. Anything else refuses (OUT stays for a non-hermetic row).
HERMETIC_PINS = {
    'scripts/test-secrets-off-argv-s13y.sh': (
        r'env -i HOME=/home/builduser PATH=/usr/local/bin:/usr/bin:/bin LANG=C\.UTF-8 TMPDIR=/tmp bash \.\./scripts/test-secrets-off-argv-s13y\.sh',
        r'test-secrets-off-argv-s13y: (?P<n>[1-9][0-9]*) passed, 0 failed'),
}
def hermetic_evidence(ev, w0=''):
    """Pure. (count, reason) for a HERMETIC_PINS gate."""
    g = ev['script']; pin, ok_line = HERMETIC_PINS[g]; lab = 'T:' + gate_row_label(g)
    if lab not in (ev.get('gec') or ()): return 0, '%s; HERMETIC: no "GATE-ENV=clean %s" row (a green from the row environment is not proof)' % (w0, lab)
    inv = [x.strip() for x in (ev.get('gi') or [])]
    pre_ = 'echo "GATE-ENV=clean %s"; ' % lab   # L9 12 Dec: the launcher's own label echo, EXACTLY this, may lead the step (a builtin echo cannot reach env -i's child)
    inv = [x[len(pre_):] if x.startswith(pre_) else x for x in inv]
    if len(inv) != 1 or not re.fullmatch(pin, inv[0]): return 0, 'HERMETIC: the step runs %s as %s: only the pinned env -i command credits' % (g, ' + '.join('"%s"' % x[:90] for x in inv) or 'nothing readable')
    if ev.get('rc') != 0: return 0, 'rc %s' % ev.get('rc')
    if ev.get('src') != 'repo': return 0, 'not the repo script at this head (src=%s)' % ev.get('src')
    if ev.get('bad', 1) != 0: return 0, '%s FAIL/NO DATA/SKIP/HARNESS/COULD-NOT-LOOK line(s)' % ev.get('bad')
    if ev.get('sbad') != 0: return 0, 'HERMETIC: GATEEV-STRICT sbad must be present and 0 (%s)' % ev.get('sbad')
    fin = re.sub(r'\x1b\[[0-9;]*[A-Za-z]', '', ev.get('final', '') or '').replace('\r', '').strip()
    m = re.fullmatch(ok_line, fin)
    if not m: return 0, 'HERMETIC: final line is not the exact success line (%s)' % (fin[:90] or 'none')
    if ev.get('vtail') != 1 or not isinstance(ev.get('vac'), int) or (ev.get('vrn') or 0) < 1 or ev['vac'] > 0:
        return 0, 'HERMETIC: vacuity screen not clean (vac=%s tail=%s)' % (ev.get('vac'), ev.get('vtail'))
    return int(m.group('n')), 'ok (HERMETIC: GATE-ENV=clean row, pinned env -i command, exact success line)'

_gate_evidence_v3 = gate_evidence
def gate_evidence(ev):
    c, w = _gate_evidence_v3(ev)
    if c > 0: return c, w
    g = ev.get('script') or ''
    if g in HERMETIC_PINS: return hermetic_evidence(ev, w)
    if g.endswith(SELFTEST_SUFFIX) or not str(w).startswith(INVERT_ELIGIBLE): return c, w
    if (g in GATE_SUCCESS_MAP or g in GATE_SUCCESS_MAP_V2 or g in SELFTEST_STRICT or g in STRICT_PINNED or g in GATE_RUNS_TESTS
            or g == RCC_GATE or g == 'scripts/check-tests-lane.sh'): return c, w
    if g in GATE_OUT_V3: return 0, '%s; GATE-INVERT: out (%s)' % (w, GATE_OUT_V3[g][:90])
    if g in GATE_INVERT_DENY: return 0, '%s; GATE-INVERT: deny-listed (%s)' % (w, GATE_INVERT_DENY[g][:90])
    sec = ev['_sec'] if '_sec' in ev else SECURITY_GATES
    if is_security_gate(g, sec):
        return 0, '%s; GATE-INVERT: a security gate keeps its positive PASS line (rr/security-gates.txt %s)' % (w, 'missing: all gates' if sec is None else SECURITY_GATES_SHA)
    if ev.get('rc') != 0 or ev.get('src') != 'repo' or ev.get('bad', 1) != 0: return c, w
    inv = ev.get('gi') or []
    if not inv: return 0, 'GATE-INVERT: the step command for %s is not readable in the row header' % g
    canon = re.compile(r'(?:env -C \.\. )?(?:bash|python3) (?:\.\./)?' + re.escape(g))
    if len(inv) != 1 or not canon.fullmatch(inv[0].strip()):
        return 0, 'GATE-INVERT: the step runs %s as %s: only one bare gate command credits' % (g, ' + '.join('"%s"' % x[:70] for x in inv))
    if ev.get('gw') is None: return 0, 'GATE-INVERT: the row header words were not read'
    hit = sorted(w_ for w_ in ev['gw'] if gate_env_denied(g, w_))
    if hit: return 0, 'GATE-INVERT: the row header names %s, which can change the verdict of %s' % (','.join(hit[:6]), g)
    fin = re.sub(r'\x1b\[[0-9;]*[A-Za-z]', '', ev.get('final', '') or '').replace('\r', '').strip()
    if not fin: return 0, 'GATE-INVERT: no end line read for %s' % g
    if ev.get('vtail') != 1 or not isinstance(ev.get('vac'), int) or (ev.get('vrn') or 0) < 1:
        return 0, 'GATE-INVERT: the vacuity screen could not look (no "-- tail" block of %s read)' % g
    if ev['vac'] > 0: return 0, 'GATE-INVERT: %d of its last 30 lines name %s' % (ev['vac'], VACUITY_TXT)
    return max(ev.get('checks') or 0, 1), 'ok (GATE-INVERT: rc 0, repo script, bare command, end line "%s", vacuity screen clean)' % fin[:60]

# .106 L9 17 Dec STATUS-STRICT (observer ruling 17 Dec 17:36 AEDT, delegated; not the Captain's words, via XO; grader fix (1)): the generic
# bad count (l6-gateev.snip l6re) counts a flagged word ANYWHERE in a line, so a PASSING arm whose name says SKIP / NO-DATA / FAIL
# refuses a green gate. Additive outermost layer: only a step every earlier layer credits 0 is tried. It credits ONLY when rc 0,
# src=repo, GATEEV-STRICT sbad present and 0, bad <= 5 (the snip prints at most 5 GATEEV-BAD lines: more cannot be read) and exactly
# bad GATEEV-BAD lines were read for the step, each under 160 bytes (the snip cuts there: a cut line could hide a "# SKIP"), each with
# PASS or ok at its STATUS POSITION (the line's first word) and no TAP "# SKIP" / "# TODO" directive anywhere. Then the step is graded
# again by every earlier layer with bad 0, so the final verdict line, the maps, the floors, the pins and the vacuity screen all still
# decide. Observer YES 06:46Z (delegated; not the Captain's words): EXCLUDES security gates (is_security_gate; they keep the plain
# count, and their flagged lines go through the head-bound read-and-credit route). A "FAIL x", "not ok", "ok 3 # SKIP", "SKIP (could not look)", "NO-DATA ..." or "VERDICT=FAIL" line, or rc 1, never credits.
STATUS_STRICT_CAP = 5
STATUS_STRICT_CUT = 160
_STATUS_PASS_RE = re.compile(r'(?:PASS(?=[\s:]|$)|\[PASS\](?=\s|$)|ok(?=\s|$))')
_TAP_DIRECTIVE_RE = re.compile(r'#\s*(?:SKIP|TODO)(?![A-Za-z])', re.I)

def status_pass_line(l):
    """Pure. True only for a flagged line whose status position (first word, after leading blanks) is PASS / [PASS] / ok and
    which carries no TAP # SKIP / # TODO directive and is shorter than the snip's cut."""
    if len(l.encode('utf-8', 'surrogateescape')) >= STATUS_STRICT_CUT: return False
    x = re.sub(r'\x1b\[[0-9;]*[A-Za-z]', '', l).replace('\r', '').lstrip()
    if _TAP_DIRECTIVE_RE.search(x): return False
    return bool(_STATUS_PASS_RE.match(x))

_gate_evidence_v4 = gate_evidence
def gate_evidence(ev):
    c, w = _gate_evidence_v4(ev)
    if c > 0: return c, w
    b = ev.get('bad')
    if not isinstance(b, int) or b < 1 or ev.get('rc') != 0 or ev.get('src') != 'repo' or ev.get('sbad') != 0: return c, w
    g_ = ev.get('script') or ''; g0_ = g_[:-len(SELFTEST_SUFFIX)] if g_.endswith(SELFTEST_SUFFIX) else g_
    sec = ev['_sec'] if '_sec' in ev else SECURITY_GATES
    if is_security_gate(g_, sec) or is_security_gate(g0_, sec): return c, w   # observer 06:46Z 17 Dec: a security gate keeps the plain count (rr/security-gates.txt; unreadable = all)
    gb = ev.get('gb')
    if gb is None: return c, w
    if b > STATUS_STRICT_CAP or len(gb) != b: return c, w
    if not all(status_pass_line(l) for l in gb): return c, w
    c2, w2 = _gate_evidence_v4(dict(ev, bad=0))
    if c2 < 1: return c, w
    return c2, '%s (STATUS-STRICT: %d flagged line(s), each PASS/ok at its status position: %s)' % (w2, b, ' | '.join(l.strip()[:50] for l in gb))

_gate_evidence_v5 = gate_evidence
def gate_evidence(ev):
    """L9 21 Dec (#88236, observer 02:23 AEDT 22 Dec via XO): the ALL PASS map entry credits only with >= PGPWSUDO_MIN_CHECKS
    check lines in the same GATEEV record; it then counts those checks. Every other gate: exactly the grade below."""
    c, w = _gate_evidence_v5(ev)
    if ev.get('script') != _PGPWSUDO or c < 1: return c, w
    k = ev.get('checks')
    if not isinstance(k, int) or k < PGPWSUDO_MIN_CHECKS:
        return 0, 'ALL PASS with %s check line(s), fewer than its %d arms (observer 02:23 AEDT 22 Dec)' % (k, PGPWSUDO_MIN_CHECKS)
    return k, w

_gate_evidence_v6 = gate_evidence
def gate_evidence(ev):
    """L9 21 Dec (#88247, observer 03:41 AEDT 22 Dec via XO): the two entries above credit only with exactly one step command
    line, and the runuser gate only with >= RSENV_MIN_CHECKS check lines (it then counts them). Every other gate: unchanged."""
    c, w = _gate_evidence_v6(ev)
    s = ev.get('script')
    if s not in (_RSENV, _ICEREC, _LLMADD) or c < 1: return c, w
    gi = ev.get('gi') or []
    if len(gi) != 1: return 0, '%d step command line(s) for %s, needs exactly one (observer 03:41 AEDT 22 Dec)' % (len(gi), s)
    if s in (_ICEREC, _LLMADD): return c, w
    k = ev.get('checks')
    if not isinstance(k, int) or k < RSENV_MIN_CHECKS:
        return 0, 'VERDICT=PASS with %s check line(s) counted, fewer than its %d arms (observer 03:49 AEDT 22 Dec)' % (k, RSENV_MIN_CHECKS)
    return k, w

_gate_evidence_v7 = gate_evidence
def gate_evidence(ev):
    """L9 27 Dec DLR (observer 04:01:43 AEDT via XO): a deploy-lane-refusal step credits only with exactly one step command line and at
    least DLR_MIN_REAL distinct "  ok   REAL CLI: " lines in its kept log (@@RL). Every other gate: unchanged."""
    c, w = _gate_evidence_v7(ev)
    s = ev.get('script')
    if s not in _DLR or c < 1: return c, w
    gi = ev.get('gi') or []
    if len(gi) != 1: return 0, '%d step command line(s) for %s, needs exactly one' % (len(gi), s)
    rl = ev.get('rl')
    if not isinstance(rl, dict) or rl.get('n', 0) < 1: return 0, 'its PASS line stands, but no kept log of this very run was found, so its "ok   REAL CLI" lines were not read'
    if rl['rl'] < DLR_MIN_REAL: return 0, 'its PASS line stands, but with %d "ok   REAL CLI" line(s), needs %d: the real program did not run' % (rl['rl'], DLR_MIN_REAL)
    return ev.get('checks') or c, 'ok (its exact PASS line and %d "ok   REAL CLI" lines)' % rl['rl']

_gate_evidence_v8 = gate_evidence
def gate_evidence(ev):
    """L9 27 Dec PIN3 (observer 11:16:32 and 11:19:29 AEDT via XO / optimiser): a _PIN3 step credits only with exactly one command line and with
    the launcher's whole line about its pinned program before the PASS line, and no other such line in the step. Every other gate: unchanged."""
    c, w = _gate_evidence_v8(ev)
    s = ev.get('script')
    if s not in _PIN3 or c < 1: return c, w
    if len(ev.get('gi') or []) != 1: return 0, '%d step command line(s) for %s, needs exactly one' % (len(ev.get('gi') or []), s)
    if not ev.get('pl') or any(x != (1, True) for x in ev['pl']):
        return 0, 'its PASS line stands, but the launcher\'s whole line about the pinned program (L6-GITLEAKS-BIN / L6-CLOUD-CLI ... match) does not stand alone before it'
    return c, w

HOST_STOPPED_DIR = '/var/tmp/lane-nine'   # injectable (fixtures set it to their temp dir, so a live HOST-STOPPED file cannot change them)

# .70 L9 15 Dec NODE_DCOLLECT (XO order, the Captain's 01:00 AEDT node_d order; route (a), install first, observer review after):
# the node_d build VM that runs the scheduled rows is a collect host. Its name and runner root come ONLY from the optimiser's
# runner config (one list, no copy here); bh.sh reaches it by that name. Same COLLECT script and the same '== rc=N T:label'
# grading: only its first line changes, to cd into $NODE_D_ROOT/detached. A log name seen on two hosts is never graded: it
# reads as still running (refuse).
# .71 L9 15 Dec NODE_DSOFT (observer 01:26 via XO; the Captain's never-pause-PRs order): for the node_d runner ONLY, could-not-read
# (VM unreachable, config missing or bad, collect-script shape) SKIPS that host for the round with one loud line on stderr
# ("<host> not read: <why>; scheduled rows there are not credited this round") and does NOT touch COLLECT_FAIL: a lab box that
# holds no PR row must not stop PR signing. Rows there are simply not seen, so nothing there is credited. worker_a/worker_b keep
# refuse-every-head unchanged. REVISIT THIS FIRST if a PR-head row is ever placed on node_d (a skipped host would hide its red).
NODE_D_CONF = os.environ.get('AUTOSIGN_NODE_D_CONF', '/home/reviewer/src/build-train/train/bin/node_d-runner.conf')
COLLECT_CD = 'cd ~/review_lane/detached 2>/dev/null || exit 0'

def node_d_conf(path=None):
    """(name, root) from the runner config, or an error string. Pure but for the file read."""
    path = path or NODE_D_CONF
    try: txt = open(path).read()
    except OSError as e: return f'runner config {path} unreadable ({type(e).__name__})'
    kv = {}
    for l in txt.splitlines():
        l = l.split('#', 1)[0].strip()
        if '=' in l:
            k, v = l.split('=', 1); kv[k.strip()] = v.strip()
    name, root = kv.get('NODE_D_HOST_NAME', ''), kv.get('NODE_D_ROOT', '')
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,40}', name): return f'runner config: bad NODE_D_HOST_NAME {name[:40]!r}'
    if not re.fullmatch(r'/[A-Za-z0-9._/-]{1,200}', root) or '..' in root.split('/'): return f'runner config: bad NODE_D_ROOT {root[:60]!r}'
    return name, root.rstrip('/')

NODE_D_SKIPPED = []   # .71: this round's node_d not-read reasons (also printed); never COLLECT_FAIL

def node_d_skip(name, why):
    NODE_D_SKIPPED.append(f'{name}: {why}')
    print(f'{name} not read: {why}; scheduled rows there are not credited this round', file=sys.stderr, flush=True)

OLDBOX_SKIP = '/var/tmp/lane-nine/SIGNER-SKIP-worker_b-oldbox'   # .98: signer-only; the train's HOST-STOPPED-worker_b means build-2604
def collect_hosts():
    """[(host, COLLECT script, soft)] to read, in order: worker_a, worker_b (soft=False: unreadable refuses every head), then
    the node_d runner from its config (soft=True: unreadable skips the host for the round, .71)."""
    hs = [(h, COLLECT, False) for h in ('worker_a', 'worker_b', 'build-2604') if not os.path.exists(f'{HOST_STOPPED_DIR}/HOST-STOPPED-{h}')]
    # .98 L9 16 Dec (observer ruling 15:3xZ): since the cutover the TRAIN's "worker_b" is build-2604 (rr/bh-train.sh), and six train
    # tools read HOST-STOPPED-worker_b, so that flag must never be written. The signer's worker_b (lane-fleet/bh.sh) is the OLD box
    # 198.51.100.14; this signer-only flag stops reading it without touching the train's flag. build-2604 is read under its own name.
    if os.path.exists(OLDBOX_SKIP): hs = [x for x in hs if x[0] != 'worker_b']
    off = os.path.exists(f'{HOST_STOPPED_DIR}/HOST-STOPPED-node_d')
    f5 = node_d_conf()
    if isinstance(f5, str):
        if not off: node_d_skip('node_d', f5)
        return hs
    name, root = f5
    if off or os.path.exists(f'{HOST_STOPPED_DIR}/HOST-STOPPED-{name}'): return hs
    if COLLECT.count(COLLECT_CD) != 1:
        node_d_skip(name, 'collect script shape (the cd line is not there exactly once)'); return hs
    hs.append((name, COLLECT.replace(COLLECT_CD, f'cd {root}/detached 2>/dev/null || exit 0', 1), True))
    return hs

def collect(h8s, fail=None):
    # L9 23 Dec SCOPE (observer pick via XO): a per-change read passes its own list as fail, so an unreadable host refuses that
    # change only; the round main read (fail=None) still fills the global COLLECT_FAIL, which refuses every head.
    merged = {}
    # L6 3 Dec (XO stopped worker_c at 05:00Z): a host with /var/tmp/lane-nine/HOST-STOPPED-<host> (written when it is stopped
    # on purpose) is not collected, so its unreachable ssh no longer refuses every PR. Rows that ran there cannot be credited.
    # .70 NODE_DCOLLECT: the hosts come from collect_hosts() (worker_a, worker_b, the node_d runner); each host parses into its
    # own dict, merged below, so a log name on two hosts can never mix their lines.
    for host, cscript, soft in collect_hosts():   # worker_c TERMINATED (Captain 2 Dec 21:36 AEDT)
        logs = {}
        rc, out = sh([BH, host, 'run', 'bash -s'], inp=cscript % ' '.join(h8s))
        if rc != 0 and soft:   # .71: the node_d runner unreadable: skip it (nothing there is read or credited), no COLLECT_FAIL
            node_d_skip(host, f'rc={rc}'); continue
        if rc != 0: (COLLECT_FAIL if fail is None else fail).append(f'{host} rc={rc}')
        for l in out.splitlines():
            p = l.split(' ')
            if p[0] == '@@R':
                logs[p[1]] = dict(host=host, mtime=int(p[2]), start=int(p[3]), end=' '.join(p[4:]), steps=[], passed=0, notrun=[])
            elif p[0] == '@@S' and p[1] in logs:
                m = re.match(r'== rc=(\d+) (\S+)', ' '.join(p[2:]))
                # XO ruling 2 Dec: a RED step is NOT-RUN (re-run, never red, never green) ONLY when EVERY failing test in it
                # fails on the slot test DB's own refusal ('too many clients', or connection refused + the slot PG address in
                # the same block; a 'pool timed out' alone never counts). A step with no failing-test block qualifies only
                # when it shows that refusal and no panic/assert/FAILED/compile error. Anything else is a red.
                if m and p[-1] == '@@DBNOTRUN' and int(m.group(1)) != 0: logs[p[1]].setdefault('notrun', []).append(m.group(2))
                elif m: logs[p[1]]['steps'].append((m.group(2), int(m.group(1))))
            elif p[0] == '@@FI' and p[1] in logs and len(p) >= 5:   # L9 12 Dec INHERITED: (kind, payload) per red step, in log order
                logs[p[1]].setdefault('fi', {}).setdefault(p[2], []).append((p[3], ' '.join(p[4:])))
            elif p[0] == '@@RFL' and p[1] in logs and len(p) >= 5:   # L6 24 Dec RED-FILES: (kind, payload) per red step; INFO ONLY (redline_line)
                logs[p[1]].setdefault('rfl', {}).setdefault(p[2], []).append((p[3], ' '.join(p[4:])))
            elif p[0] == '@@PK' and p[1] in logs:   # L9 11 Dec (XO minute): the main-inherited pr_1703 shape fields (pk_shape_ok)
                logs[p[1]]['pk'] = dict(x.split('=', 1) for x in p[2:] if '=' in x)
            elif p[0] == '@@TLF' and p[1] in logs:   # L9 12 Dec: a red tests-lane row's failed programs + the gate log's totals (tlf_decision)
                logs[p[1]]['tlf'] = dict(x.split('=', 1) for x in p[2:] if '=' in x)
            elif p[0] == '@@STX' and p[1] in logs and len(p) == 3 and p[2] in ('1', '?'):   # L9 13 Dec SERIAL-TAIL guard: T:api-full ran with the tail exclusion (1) / launch record unreadable (?)
                logs[p[1]]['stx'] = p[2]
            elif p[0] == '@@HD' and p[1] in logs and len(p) == 3 and re.fullmatch(r'[0-9a-f]{40}', p[2]):   # L9 10 Dec NOT-ARM: the row's head40 (REMOTE-RUN START head=)
                logs[p[1]]['head40'] = p[2]
            elif p[0] == '@@EF' and p[1] in logs:   # XO 2 Dec: this red step's ONLY failures are engine_unreachable
                logs[p[1]].setdefault('ef', set()).add(p[2])
            elif p[0] == '@@V' and p[1] in logs and len(p) >= 5:   # XO 2 Dec: per-step tests-run counts (vacuous-step rule)
                kv = dict(x.split('=', 1) for x in p[3:] if '=' in x)
                try: logs[p[1]].setdefault('tc', {})[p[2]] = dict(tot=int(kv.pop('tot')), nx=int(kv.pop('nx')), rs=int(kv.pop('rs', 0)), nis=int(kv.pop('nis', 0)), keys={k: int(n) for k, n in kv.items()})
                except (KeyError, ValueError): pass
            elif p[0] == '@@G' and p[1] in logs:   # XO 2 Dec: gate-row evidence (queue-X-gaterow + l6-gateev.snip), graded by gate_evidence()
                ev = parse_gateev(' '.join(p[2:]))
                if ev:   # XO 2 Dec 00:0xZ: the step's executed-test count (@@V tot, cargo/nextest summaries in that step) rides along
                    ev['tests'] = logs[p[1]].get('tc', {}).get('T:' + gate_row_label(ev['script']), {}).get('tot')
                    if 'gec' in logs[p[1]]: ev['gec'] = logs[p[1]]['gec']
                    ev['nis'] = logs[p[1]].get('tc', {}).get('T:' + gate_row_label(ev['script']), {}).get('nis')   # build-train optimiser 12 Dec
                    ev['sbad'] = logs[p[1]].get('gstrict', {}).get(ev['script'])   # GATEEV-STRICT precedes GATEEV-VERDICT in the log
                    rcd = logs[p[1]].get('rcc', {}).get('T:' + gate_row_label(ev['script']))   # XO 6 Dec rcc per-gate credit (@@RC precedes @@G)
                    if rcd is not None: ev['rcc'] = rcd   # only a step with rcc lines carries it (other gates' evidence is unchanged)
                    logs[p[1]].setdefault('gateev', {})[ev['script']] = ev
            elif p[0] == '@@SMO' and p[1] in logs and len(p) >= 6 and re.fullmatch(r'rc=\d+', p[2]) and p[4].startswith('blob='):   # XO 6 Dec SMO layer
                logs[p[1]].setdefault('smo', []).append((p[3], int(p[2][3:]), p[4][5:], ' '.join(p[5:])))
            elif p[0] == '@@SMOX' and p[1] in logs and len(p) == 6 and re.fullmatch(r'nst=[0-9]+', p[3]) and re.fullmatch(r'a2=[0-9]+', p[4]) and p[5].startswith('mods='):   # .68 SMOREDYIELD: per SMO step, its distinct [label] stop lines and checksum-refused versions
                logs[p[1]].setdefault('smox', {}).setdefault(p[2], []).append({'nst': int(p[3][4:]), 'a2': int(p[4][3:]), 'mods': [] if p[5] == 'mods=-' else p[5][5:].split(',')})
            elif p[0] == '@@SMOD' and p[1] in logs and len(p) >= 4:   # observer 10:28 variant: the step's DATA-CHANGING line
                logs[p[1]].setdefault('smod', {})[p[2]] = ' '.join(p[3:])
            elif p[0] == '@@RC' and p[1] in logs and len(p) >= 8:   # XO 6 Dec: "@@RC <log> <label> shipped=<n> shipped_before_ok=<n> ok=<n> n=<N> sn=<shipped entries>"
                try: logs[p[1]].setdefault('rcc', {})[p[2]] = {k: int(float(v)) for k, v in (x.split('=', 1) for x in p[3:8])}
                except ValueError: pass
            elif p[0] == '@@RD' and p[1] in logs and len(p) >= 4:   # XO 6 Dec: "@@RD <log> <label> nd=<distinct lines> current digests: prompt=.. tools=.. cases=.. requests=.. (n=N)"
                rm_ = re.fullmatch(r'nd=(\d+) current digests: prompt=([0-9a-f]{12}) tools=([0-9a-f]{12}) cases=([0-9a-f]{12}) requests=([0-9a-f]{12}) \(n=(\d+)\)', ' '.join(p[3:]))
                if rm_: logs[p[1]].setdefault('rd', {})[p[2]] = dict(nd=int(rm_.group(1)), prompt=rm_.group(2), tools=rm_.group(3), cases=rm_.group(4), requests=rm_.group(5), n=int(rm_.group(6)))
            elif p[0] == '@@RB' and p[1] in logs and len(p) >= 4:   # Captain GO 23 Dec: "@@RB <log> <label> nd=<distinct lines> base digests at <mb40>: prompt=.. tools=.. cases=.. requests=.. (n=N)"
                rb_ = re.fullmatch(r'nd=(\d+) base digests at ([0-9a-f]{40}): prompt=([0-9a-f]{12}) tools=([0-9a-f]{12}) cases=([0-9a-f]{12}) requests=([0-9a-f]{12}) \(n=(\d+)\)', ' '.join(p[3:]))
                if rb_: logs[p[1]].setdefault('rb', {})[p[2]] = dict(nd=int(rb_.group(1)), mb=rb_.group(2), prompt=rb_.group(3), tools=rb_.group(4), cases=rb_.group(5), requests=rb_.group(6), n=int(rb_.group(7)))
            elif p[0] == '@@BM' and p[1] in logs and len(p) == 8:   # .95 L9 17 Dec KMS-BAR: "@@BM <log> <label> sum= sumbad= fail= nxok= nxbad="
                try: logs[p[1]].setdefault('bm', {}).setdefault(p[2], {'mm': []}).update({k: int(v) for k, v in (x.split('=', 1) for x in p[3:8])})
                except ValueError: pass
            elif p[0] == '@@BMM' and p[1] in logs and len(p) >= 6 and p[3].isdigit() and p[4].isdigit():   # .95 KMS-BAR: "@@BMM <log> <label> <want> <got> <scope>"
                logs[p[1]].setdefault('bm', {}).setdefault(p[2], {'mm': []})['mm'].append((' '.join(p[5:]), int(p[3]), int(p[4])))
            elif p[0] == '@@TT' and p[1] in logs and len(p) >= 8:   # XO 3 Dec ETXTBSY-PAIRED interim (per-step counts)
                try: logs[p[1]].setdefault('tt', {})[p[2]] = {k: int(v) for k, v in (x.split('=', 1) for x in p[3:8])}
                except ValueError: pass
            elif p[0] == '@@GC' and p[1] in logs and len(p) >= 3:   # XO 3 Dec route B: a gate step's CANNOT-TELL: lines
                g = logs[p[1]].get('gateev', {}).get(p[2])
                if g is not None: g.setdefault('ct', set()).add(' '.join(p[3:]))
            elif p[0] == '@@RL' and p[1] in logs and len(p) == 5 and re.fullmatch(r'n=\d+', p[3]) and re.fullmatch(r'rl=-?\d+', p[4]):   # L9 27 Dec DLR
                g = logs[p[1]].get('gateev', {}).get(p[2])
                if g is not None and 'rl' not in g: g['rl'] = {'n': int(p[3][2:]), 'rl': int(p[4][3:])}
            elif p[0] == '@@PL' and p[1] in logs and len(p) == 5 and re.fullmatch(r'n=\d+', p[3]) and p[4] in ('ok=0', 'ok=1'):   # L9 27 Dec PIN3
                g = logs[p[1]].get('gateev', {}).get(p[2])
                if g is not None: g.setdefault('pl', []).append((int(p[3][2:]), p[4] == 'ok=1'))
            elif p[0] == '@@GX' and p[1] in logs and len(p) >= 5:   # L9 5 Dec (observer 15:34/15:46): the step's "GATE-CMD T:<label> <script> <args>" lines
                g = logs[p[1]].get('gateev', {}).get(p[2])
                if g is not None: g.setdefault('gcmd', []).append((p[3], p[4], ' '.join(p[5:])))
            elif p[0] == '@@LK' and p[1] in logs and len(p) == 8 and all(x.isdigit() for x in p[2:8]):   # r37 item 4 (+ H1: ready/cached counts)
                logs[p[1]]['lk'] = dict(cmdok=int(p[2]), sp=int(p[3]), sn=int(p[4]), rc=int(p[5]), rd=int(p[6]), ch=int(p[7]))
            elif p[0] == '@@GW' and p[1] in logs:   # observer 12:07 (gate-map v3): upper-case words of the row's launch header
                logs[p[1]]['gw'] = set(p[2:])
                for g in logs[p[1]].get('gateev', {}).values(): g['gw'] = logs[p[1]]['gw']
            elif p[0] == '@@GI' and p[1] in logs and len(p) >= 4:   # observer 12:07 (gate-map v3): "<gate> <the step's command for it>"
                g = logs[p[1]].get('gateev', {}).get(p[2])
                if g is not None: g.setdefault('gi', []).append(' '.join(p[3:]))
            elif p[0] == '@@GS' and p[1] in logs and len(p) >= 4:   # XO 3 Dec (#85209): self-test strict bad count ("  FAIL " / "  NO DATA " lines)
                sm = re.match(r'script=(\S+) sbad=(\d+)$', ' '.join(p[2:]))
                if sm: logs[p[1]].setdefault('gstrict', {})[sm.group(1)] = int(sm.group(2))
            elif p[0] == '@@GEC' and p[1] in logs and len(p) == 3:   # L9 12 Dec HERMETIC: a GATE-ENV=clean label line (any position; the pinned command is the proof)
                logs[p[1]].setdefault('gec', set()).add(p[2])
                for g in logs[p[1]].get('gateev', {}).values(): g['gec'] = logs[p[1]]['gec']
            elif p[0] == '@@GV' and p[1] in logs and len(p) >= 5:   # L9 12 Dec GATE-INVERT (observer ruling): the vacuity screen of the gate's last 30 lines
                g = logs[p[1]].get('gateev', {}).get(p[2]); kv = dict(x.split('=', 1) for x in p[3:] if '=' in x)
                if g is not None and 'vac' not in g:
                    try: g['vac'] = int(kv['vac']); g['vtail'] = int(kv['tail']); g['vrn'] = int(kv.get('rn', -1))
                    except (KeyError, ValueError): pass
            elif p[0] == '@@GB' and p[1] in logs and len(p) >= 4:   # .106 STATUS-STRICT: the step's GATEEV-BAD lines (the snip prints at most 5, cut at 160), in log order
                g = logs[p[1]].get('gateev', {}).get(p[2])
                if g is not None: g.setdefault('gb', []).append(' '.join(p[3:]))
            elif p[0] == '@@GF' and p[1] in logs and len(p) >= 3:   # XO 2 Dec 23:5xZ: the gate's final output line, read by GATE_SUCCESS_MAP
                g = logs[p[1]].get('gateev', {}).get(p[2])
                if g is not None and 'final' not in g: g['final'] = ' '.join(p[3:])
            elif p[0] == '@@GL' and p[1] in logs and len(p) >= 4:   # L9 27 Dec LANE-END: the line right before the lane's own closing line
                g = logs[p[1]].get('gateev', {}).get(p[2])
                if g is not None and 'lane_before' not in g: g['lane_before'] = ' '.join(p[3:])
            elif p[0] == '@@UB' and p[1] in logs and len(p) >= 5:   # XO 2 Dec 07:2xZ own-tests T rule: tests run per step per binary
                try: d = logs[p[1]].setdefault('ub', {}).setdefault(p[2], {}); d[p[3]] = d.get(p[3], 0) + int(p[4])
                except ValueError: pass
            elif p[0] == '@@UC' and p[1] in logs and len(p) >= 3:   # the unit paths a step's command names
                logs[p[1]].setdefault('uc', {}).setdefault(p[2], set()).update(p[3:])
            elif p[0] == '@@CL' and p[1] in logs and len(p) >= 7:   # XO 5 Dec clippy rule: "@@CL <log> <label> <n calls> <cd 0|1> <wired 0|1> <cmd>"
                try: logs[p[1]].setdefault('cl', {})[p[2]] = (int(p[3]), p[4] == '1', p[5] == '1', ' '.join(p[6:]))
                except ValueError: pass
            elif p[0] == '@@DA' and p[1] in logs and len(p) >= 4:   # L9 12 Dec DEPADV: "@@DA <log> <label> DEPADV ..."
                logs[p[1]].setdefault('da', {}).setdefault(p[2], set()).add(' '.join(p[3:]))
            elif p[0] == '@@DL' and p[1] in logs and len(p) == 5:   # XO 9 Dec lockfile proof: "@@DL <log> <label> DENY-OK <dir>" (and AUDIT-OK, deny-config rule)
                logs[p[1]].setdefault('dl', {}).setdefault(p[2], set()).add((p[3], p[4]))
            elif p[0] == '@@SE':   # RENAME-CREDIT row (2): "@@SE <log> <rc> gcn=<n> sen=<n>\t<GATE-CMD args>\t<verdict line>" (last step wins)
                tp_ = l.split('\t'); hp_ = tp_[0].split(' ')
                if (len(tp_) == 3 and len(hp_) == 5 and hp_[1] in logs and hp_[2].isdigit()
                        and re.fullmatch(r'gcn=\d+', hp_[3]) and re.fullmatch(r'sen=\d+', hp_[4])):
                    logs[hp_[1]]['se'] = dict(rc=int(hp_[2]), gcn=int(hp_[3][4:]), sen=int(hp_[4][4:]), gcmd=tp_[1], verdict=tp_[2])
                elif len(hp_) > 1 and hp_[1] in logs: logs[hp_[1]]['se'] = dict(rc=-1, gcn=-1, sen=-1, gcmd='', verdict='', bad='unparseable @@SE line')   # fail closed
            elif p[0] == '@@T' and p[1] in logs:
                logs[p[1]]['passed'] = int(p[2])
        for f_, v_ in logs.items():   # .70: one log name on two hosts is never graded (it reads as still running: refuse)
            if f_ in merged:
                merged[f_] = dict(host=merged[f_]['host'] + ',' + host, mtime=max(merged[f_]['mtime'], v_['mtime']), start=0,
                                  end='RUNNING', steps=[], passed=0, notrun=[], dup=True)
            else:
                merged[f_] = v_
    logs = merged
    # XO 2 Dec 08:1x (worker_a RAM PG ENOSPC 21:00-21:19Z + OOM 21:20Z): a row named in rr/void-rows.txt ("<tag> <reason>")
    # is VOID: dropped here as if it never ran, so it never counts as a red or a green; the owner re-runs it.
    try: VOID = {l.split()[0] for l in open(RR + '/void-rows.txt') if l.strip() and not l.startswith('#')}
    except OSError: VOID = set()
    for f in [f for f in logs if re.sub(r'\.log$', '', os.path.basename(f)) in VOID]: del logs[f]
    return logs

def armlog(p, x):
    """An arm run log of PR p (XO 08:50 audit, class A: arms were also written as run-<p>-par-<x>.log and arm_worker/l6-arm-<p>-*.out,
    which the signer did not scan, so it refused 'no arm result' while a finished arm existed)."""
    b = os.path.basename(x)
    return bool(re.fullmatch(rf'run-[0-9-]*{p}[0-9-]*(-par(-[a-z0-9]+)?)?\.log', b) or re.fullmatch(rf'l6-arm-{p}-[A-Za-z0-9._-]+\.out', b))

def ispar(x):
    """A parallel-executor arm log (its result file is l6-<p>-res-<host>-par.json): run-*-par[-x].log and every l6-arm-*.out."""
    b = os.path.basename(x); return '-par' in b or b.endswith('.out')

def _armhost(g):
    """.92 BUILD2604ARM (L6 16 Dec 13:39Z cutover): an arm run on build-2604 prints host=nostromo-build-2604 but keeps the slot name
    worker_b and its result file l6-<p>-res-worker_b[-par].json, so '2604' binds as 'worker_b'; interim-N binds as interimN."""
    return 'worker_b' if g == '2604' else g.replace('-', '')

def find_arm(p, h8, why):
    """The arm result file for PR p at head h8, or None / 'BOUND-FAIL' (reason appended to why).
    L6 2 Dec (#85179): one head can have arms on several hosts (a VOID worker_a arm whose result was moved aside as *.void-*,
    and a clean worker_b arm). Every arm line for this head is a candidate, NEWEST first; the first that binds (it is the
    newest finished arm of this PR on its host) AND whose result file exists wins. A missing result for an older run never
    masks a newer complete one; a renamed *.void-* result is never picked (only the exact result name is read)."""
    logs = [x for x in (os.path.join(HA, y) for y in os.listdir(HA)) if armlog(p, x)]
    seen = []   # (sort key, host, par) newest first
    for lg in logs:
        txt = open(lg, errors='replace').read()
        for mm in re.finditer(rf'ARM {p} head={h8}[^\n]*host=nostromo-build-(interim-[0-9]+|2604)\b', txt):   # .92 BUILD2604ARM: build-2604 arms keep the worker_b result name (L6 16 Dec cutover)
            seen.append(((os.path.getmtime(lg), mm.start()), _armhost(mm.group(1)), ispar(lg)))
    seen.sort(reverse=True); fallback = None; fails = []
    for _, hst, kind in seen:
        if any(h == hst and k == kind for h, k in (x[1:] for x in fails)): continue
        cand = f"{HA}/l6-{p}-res-" + hst + ('-par' if kind else '') + '.json'
        # XO MAJOR 2 Dec: the result file is per PR+host, not per head, so a later arm of this PR on the same host overwrites
        # it. Bind it: the NEWEST arm of this PR on this host, across every run log of the same kind, must be THIS head, finished.
        last = None
        for lg2 in sorted((x for x in logs if ispar(x) == kind), key=os.path.getmtime):
            t2 = open(lg2, errors='replace').read()
            for mm in re.finditer(rf'ARM {p} head=([0-9a-f]{{8}})[^\n]*host=nostromo-build-(interim-[0-9]+|2604)\b', t2):
                if _armhost(mm.group(2)) == hst: last = (mm.group(1), re.split(rf'ARM {p} head=', t2[mm.end():])[0])
        if not last or last[0] != h8 or not re.search(rf'ARM-DONE {p}\b', last[1]):
            fails.append((f'A: the newest {hst} arm of #{p} is not a finished arm at {h8} (newest: {last[0] if last else "none"}{"" if last and re.search(rf"ARM-DONE {p}\b", last[1]) else ", not done"}): its result file is not this head\'s', hst, kind))
            continue
        if os.path.exists(cand): return cand
        fallback = fallback or cand   # bound but no result file: graded NOT-RUN below unless another host's arm is complete
    if fallback: return fallback
    if fails: why.append(fails[0][0]); return 'BOUND-FAIL'
    return None

def stem(f):  # tag minus .log and its -<slot>; a re-launch suffix on the PR number (gated85108b, l2f1615000rr) is the same job
    s = re.sub(r'-[a-z0-9]{1,2}\.log$', '', f)
    return re.sub(r'^([a-z0-9-]*?\d{5})[a-z]{1,2}(?=-)', r'\1', s)

def per_pr_exclude():
    """XO 2 Dec (Captain single-server ruling): the labels gated-rows.py keeps OUT of per-PR selection. Read from that
    file (one source); unreadable or malformed -> empty set, so nothing is ignored (fail closed)."""
    try:
        import ast
        for l in open(RR + '/gated-rows.py'):
            if l.startswith('PER_PR_EXCLUDE ='):
                v = {x for x in ast.literal_eval(l.split('=', 1)[1].strip()) if isinstance(x, str)}
                # XO 2 Dec: the doctest half nx derives for a whole-crate row (queue-X-gated-nx.sh: "${lab%]}-doc]"), derived
                # exactly from each listed label, no pattern.
                return v | {x[:-1] + '-doc]' for x in v if x.endswith(']')}
    except Exception: pass
    return set()

_GROWS = None
SERIAL_TAIL_LAB = 'T:api-full-serial-tail'

def serial_tail_guard(logs):
    """L9 13 Dec SERIAL-TAIL guard (XO; observer KEEPs the tail). A row whose T:api-full ran GREEN with the serial-tail
    exclusion filter (collector @@STX 1: its own segment of the launch record has "not (test(=" / "not ((binary(=") leaves
    the listed tests out of that step; they run only in T:api-full-serial-tail, right after it, in the SAME row. So that
    row's green T:api-full proves the excluded tests nothing unless the same row also holds a T:api-full-serial-tail step.
    No tail step in the row (stopped early, or built by an older path) = NOT-RUN, refused. A launch record that cannot be
    read (@@STX ?) cannot rule the exclusion out: refused the same way (fail-closed). A tail that ran red is refused by the
    ordinary red-step rule (R: T:api-full-serial-tail newest rc=N), not here. In plain English: the signer never accepts an
    api run that quietly skipped the few timing-sensitive tests without also seeing those tests run on their own."""
    out = []
    for f, v in sorted(logs.items()):
        st = {}
        for lab, rc in v.get('steps', []): st[lab] = rc
        x = v.get('stx')
        if st.get('T:api-full') != 0 or not x: continue
        if x == '1' and SERIAL_TAIL_LAB in st: continue
        why = ('its launch record (.in, else .sh) could not be read, so the serial-tail exclusion cannot be ruled out' if x != '1'
               else f'no {SERIAL_TAIL_LAB} step ran in this row (stopped early, or built by an older path)')
        out.append(f'R: {SERIAL_TAIL_LAB} NOT-RUN ({f}): T:api-full ran green with the serial-tail exclusion filter but {why}: '
                   f'the excluded tests never ran (L9 13 Dec SERIAL-TAIL guard, XO)')
    return out

def step_cmd(f, lab):
    """XO 2 Dec (vacuous rule): the command a job log's step ran. A lane step is the "T:<label>|<cmd>" literal in the queue
    script its launch record names (rr/launch/<tag>.json); a gated-nx step is its gated-rows.tsv row (the "-doc]" half is a
    whole-crate --doc run). None when it cannot be found: the step is then not judged (the bar is never loosened by it)."""
    global _GROWS
    if _GROWS is None:
        _GROWS = {}
        try:
            for l in open(RR + '/gated-rows.tsv', errors='replace'):
                c = l.rstrip('\n').split('\t')
                if len(c) >= 3 and not l.startswith('#'): _GROWS['T:' + c[1]] = c[2]
        except (OSError, ValueError): pass
    try: lj = json.load(open(f'{RR}/launch/{f[:-4]}.json')); scr = lj.get('script', '') or ''
    except Exception: lj, scr = {}, ''
    if scr and os.path.exists(scr):
        try:
            for l in open(scr, errors='replace'):
                i = l.find('"' + lab + '|')
                if i >= 0:
                    # L6 2 Dec (#85375): the step ends at its FIRST unescaped closing quote, not the line's last one, so a
                    # second step on the same line (EXTRA=("T:a|..." "T:b|... --test $RT")) is never read into the first.
                    c = l[i + len(lab) + 2:]; k = 0
                    while k < len(c):
                        if c[k] == '\\': k += 2; continue
                        if c[k] == '"': return c[:k]
                        k += 1
                    return c
        except (OSError, ValueError): return None   # a directory / vanished / unreadable script: this step is not judged
    # XO 6 Dec ruling (ii), applied alone ahead of the batch: a lane step passed to the launcher as an ARGUMENT
    # (queue-X-l1-rows.sh / -run.sh: the launch record's "args" hold "<tag> <sha> T:<label>|<cmd>", shell-escaped) is read from
    # there: exactly one argument starting "<label>|" (else None: not judged, as before).
    a = lj.get('args') if isinstance(lj, dict) else None
    if isinstance(a, str) and a.strip():
        import shlex
        try: hits = [t[len(lab) + 1:] for t in shlex.split(a) if t.startswith(lab + '|')]
        except ValueError: hits = []
        if len(hits) == 1: return hits[0]
    # XO 6 Dec (L4 #85405): a gate row (queue-X-gaterow.sh, cover rows from coversplit included) carries no "T:<label>|"
    # literal anywhere: its record's args are "<sha> <prefix> <gate list>", each token "scripts/x.sh[+--a+--b]", and the
    # launcher labels it T:$(basename x .sh) (T:x+self-test only for args exactly --self-test). Its step command is the gate
    # script itself, so FEATURE-GATE judges it as the script row it is (never a literal cargo row). Exactly one match, else None.
    if isinstance(a, str) and os.path.basename(scr) == 'queue-X-gaterow.sh':
        import shlex
        try: toks = [w for t in shlex.split(a)[2:] for w in t.split()]   # the launcher word-splits its gate list (for g in $G)
        except ValueError: toks = []
        hits = []
        for g in toks:
            ga = ''
            if '+' in g: g, ga = g.split('+', 1); ga = ' ' + ga.replace('+', ' ')
            b = os.path.basename(g); lb = b[:-3] if b.endswith('.sh') else b
            if lab == 'T:' + lb or (ga == ' --self-test' and lab == 'T:' + lb + '+self-test'):
                hits.append(('bash ' if g.endswith('.sh') else '') + g + ga)
        if len(hits) == 1: return hits[0]
    if lab in _GROWS: return _GROWS[lab]
    if lab.endswith('-doc]') and lab[:-5] + ']' in _GROWS: return _GROWS[lab[:-5] + ']'] + ' --doc'
    return None

_CT_VAL = {'-p', '--package', '--features', '-F', '--test', '--bin', '--example', '--bench', '--manifest-path', '--target-dir',
           '--target', '-j', '--jobs', '--profile', '--exclude', '--config', '-Z', '--message-format', '--color', '--cargo-profile',
           '-E', '--filter-expr', '--partition', '-P', '--retries', '--test-threads', '--run-ignored', '--status-level',
           '--final-status-level', '--failure-output', '--success-output', '--max-fail', '--slots', '--skip', '--format',
           '--logfile', '--shuffle-seed', '--archive-file', '--tool-config-file'}

NORUN = [0, 0]   # [build-only --no-run invocations, test-running invocations] of the last named_tests() call

def norun_only(cmd):
    """XO 2 Dec: True when every cargo test / nextest invocation in cmd is --no-run (a build step: no test claim)."""
    named_tests(cmd); return NORUN[0] > 0 and NORUN[1] == 0

def named_tests(cmd):
    """XO 2 Dec: what a step's cargo test / nextest invocations NAME. Returns (named, mixed, targets): named = some invocation
    names a test file (--test X, nextest binary(...)) or a test name (a bare filter before or after '--', nextest test(...));
    mixed = the step also has a test invocation that names nothing; targets = the --test file names (for per-file counts)."""
    import shlex
    try:
        lx = shlex.shlex(cmd, posix=True, punctuation_chars=True); lx.whitespace_split = True; toks = list(lx)
    except ValueError: toks = cmd.split()
    inv, cur = [], []
    skip = False
    for t in toks:
        if skip: skip = False; continue
        # XO 2 Dec (review MED): a redirect is not a test-name filter. shlex splits `2>&1` into 2 >& 1 and `>f` into > f:
        # drop the operator, its target, and a bare fd number just before it.
        if re.fullmatch(r'[0-9]*[<>&|]*[<>][<>&|]*', t) and not re.fullmatch(r'[0-9]+', t):
            if cur and re.fullmatch(r'[0-9]+', cur[-1]): cur.pop()
            if not t.endswith(('&1', '&2')): skip = True
            continue
        if t in ('&&', '||', ';', '|', '(', ')', '&', ';;'): inv.append(cur); cur = []
        else: cur.append(t)
    inv.append(cur)
    named = unnamed = False; targets = set(); NORUN[0] = NORUN[1] = 0
    for tk in inv:
        if any(t.endswith('nextest-lanes.sh') for t in tk) and '--' in tk: tk = ['nextest'] + tk[tk.index('--') + 1:]   # its own '--' first
        if 'cargo' in tk and 'test' in tk[tk.index('cargo'):]: rest = tk[tk.index('test', tk.index('cargo')) + 1:]
        elif 'nextest' in tk: rest = tk[tk.index('nextest') + 1:]; rest = rest[1:] if rest[:1] == ['run'] else rest
        else: continue
        # XO 2 Dec (MAJOR): a --no-run invocation only builds: it makes NO test claim (never named, never a pass)
        if '--no-run' in rest[:rest.index('--')] if '--' in rest else '--no-run' in rest: NORUN[0] += 1; continue
        NORUN[1] += 1
        me = False; prev = None
        for t in rest:
            if prev is not None:
                if prev == '--test': me = True; targets.add(t)
                elif prev in ('-E', '--filter-expr') and re.search(r'\b(test|binary|binary_id)\(', t): me = True
                prev = None; continue
            if t == '--': continue
            if t.startswith('-'):
                if '=' in t:
                    k, v = t.split('=', 1)
                    if k == '--test': me = True; targets.add(v)
                    elif k in ('-E', '--filter-expr') and re.search(r'\b(test|binary|binary_id)\(', v): me = True
                elif t in _CT_VAL: prev = t
                continue
            if t.startswith('$') or t.startswith('>') or t[:1].isdigit() and '>' in t: continue
            me = True   # a bare token: a test-name filter
        if me: named = True
        else: unnamed = True
    return named, named and unnamed, targets

def vacuous(cmd, tc):
    """None, or why the step ran 0 tests although it names what it tests."""
    named, mixed, targets = named_tests(cmd)
    if not named: return None
    tc = tc or dict(tot=0, nx=0, keys={})
    # XO 2 Dec (#85425): a GREEN red-once step that printed its own exact "RED-SHOWN" line after >= 1 "test result: FAILED.
    # 0 passed; N failed" ran its named test and saw the INTENDED red: not vacuous. Either half alone is still judged.
    if tc.get('rs', 0) >= 1: return None
    if mixed and targets and not tc['nx']:   # count only the named files' binaries when the step also runs unnamed ones
        import fnmatch
        hit = [k for k in tc['keys'] if any(fnmatch.fnmatch(k, f'tests/{t}.rs') or fnmatch.fnmatch(k, f'tests/{t}/main.rs') for t in targets)]
        if hit: return None if sum(tc['keys'][k] for k in hit) > 0 else 'its named test files ran 0 tests: ' + ' '.join(sorted(targets))
    if tc['tot'] > 0: return None
    return 'names ' + (' '.join('--test ' + t for t in sorted(targets)) if targets else 'a test filter') + ' but ran 0 tests'

# L9 14 Dec NXNAMED (XO: L6 NEXTEST-V1 item 5; observer reviews): a named step may now be `nextest-lanes.sh ... -- -p <crate>
# -E '<filterset>'` instead of `cargo test --test <program>`. nx_filter_units() reads ONLY the exact filterset shapes L6's
# named-cover.py writes, and returns the units the filter runs WHOLE: ('bin', X) for binary(=X) alone (a whole test program),
# ('stem', S, P) for binary(=P) & test(/^S::/) (one folded test file inside program P). Anything else (test(=name), a regex
# other than /^S::/, not/-/and words, a $VAR) is None: no unit, so nothing is credited from it (fail closed).
_NX_STEM_T = r'test\(/\^([A-Za-z0-9_]+)::/\)'


def _nx_split_or(e):
    """Pure. Top-level ' | ' parts of filterset e, or None on unbalanced parentheses."""
    parts, d, cur = [], 0, ''
    for ch in e:
        if ch == '(': d += 1
        elif ch == ')':
            d -= 1
            if d < 0: return None
        if ch == '|' and d == 0: parts.append(cur); cur = ''
        else: cur += ch
    if d != 0: return None
    parts.append(cur); return [x.strip() for x in parts]

def _nx_unwrap(t):
    """Pure. t without ONE outer pair of parentheses that wraps all of it."""
    if not (t.startswith('(') and t.endswith(')')): return t
    d = 0
    for i, ch in enumerate(t):
        d += ch == '('; d -= ch == ')'
        if d == 0 and i < len(t) - 1: return t
    return t[1:-1].strip()

def nx_filter_units(e):
    """Pure. The set of units filterset e runs whole, or None when any part is not an exact named-cover.py shape."""
    if not isinstance(e, str) or not e.strip() or '$' in e or '`' in e: return None
    parts = _nx_split_or(e.strip())
    if not parts: return None
    units = set()
    for t in parts:
        t = _nx_unwrap(t)
        m = re.fullmatch(r'binary\(=([A-Za-z0-9_]+)\)', t)
        if m: units.add(('bin', m.group(1))); continue
        m = re.fullmatch(r'binary\(=([A-Za-z0-9_]+)\)\s*&\s*(.+)', t)
        if not m: return None
        prog, rest = m.group(1), _nx_unwrap(m.group(2).strip())
        ss = _nx_split_or(rest)
        if not ss: return None
        for x in ss:
            mm = re.fullmatch(_NX_STEM_T, x)
            if not mm or mm.group(1) == prog: return None
            units.add(('stem', mm.group(1), prog))
    return units or None

_NX_VAL_OK = {'-p', '--package', '--features', '-F', '-E', '--filter-expr', '--test-threads', '--retries'}
_NX_FLAG_OK = {'--locked', '--no-fail-fast', '--all-features', '--no-default-features'}

def nx_step_units(cmd):
    """Pure. [(crate, units)] for each nextest invocation of cmd (nextest-lanes.sh normalised as in named_tests) that has
    exactly -p <crate>, one or more -E filtersets all readable by nx_filter_units, and nothing else that could narrow or split
    the run (a bare name filter, --bin/--lib, --partition, --skip, --exact, --run-ignored, any unlisted flag): such an
    invocation contributes nothing (fail closed).
    .59 (XO order, observer 10:28 delegated, 14 Dec): `--test X` / `--test=X` is accepted only when EVERY --test value is a
    program the invocation's own -E filters name (X of ('bin', X), P of ('stem', S, P)); any other --test gives nothing."""
    import shlex
    try:
        lx = shlex.shlex(cmd or '', posix=True, punctuation_chars=True); lx.whitespace_split = True; toks = list(lx)
    except ValueError: return []
    inv, cur = [], []
    for t in toks:
        if t in ('&&', '||', ';', '|', '(', ')', '&', ';;'): inv.append(cur); cur = []
        else: cur.append(t)
    inv.append(cur); out = []
    for tk in inv:
        if any(t.endswith('nextest-lanes.sh') for t in tk) and '--' in tk: tk = ['nextest'] + tk[tk.index('--') + 1:]
        elif 'nextest' in tk: tk = tk[tk.index('nextest'):]
        else: continue
        rest = tk[1:]; rest = rest[1:] if rest[:1] == ['run'] else rest
        crates, exprs, tests, ok, k = [], [], [], True, 0
        while k < len(rest):
            t = rest[k]
            if re.fullmatch(r'[0-9]*[<>&]+.*', t): break   # a redirect ends the invocation's arguments
            if '=' in t and t.startswith('--'): kk, v = t.split('=', 1); k += 1
            elif t in _NX_VAL_OK or t == '--test':
                if k + 1 >= len(rest): ok = False; break
                kk, v = t, rest[k + 1]; k += 2
            elif t in _NX_FLAG_OK: k += 1; continue
            else: ok = False; break
            if kk == '--test': tests.append(v); continue
            if kk not in _NX_VAL_OK: ok = False; break
            if kk in ('-p', '--package'): crates.append(v)
            elif kk in ('-E', '--filter-expr'): exprs.append(v)
        if not ok or len(crates) != 1 or not exprs: continue
        us = set()
        for e in exprs:
            u = nx_filter_units(e)
            if u is None: ok = False; break
            us |= u
        if ok and tests:   # .59: every --test must be a program the -E filters name, else the invocation gives nothing
            progs = {x[1] for x in us if x[0] == 'bin'} | {x[2] for x in us if x[0] == 'stem'}
            ok = all(re.fullmatch(r'[A-Za-z0-9_]+', v) and v in progs for v in tests)
        if ok: out.append((crates[0], us))
    return out

def nx_unit_ran(ub_lab, crate, unit):
    """Pure. >= 1 test of this unit ran in the step (collector @@UB): ('bin', X) -> NX:<crate>::X PASS ids; ('stem', S, P) ->
    FOLD:S (NXFOLD: own PASS ids under P's api_NN program, no other status for S)."""
    ub_lab = ub_lab or {}
    if unit[0] == 'bin': return sum(n for k, n in ub_lab.items() if k.startswith('NX:') and _tnorm(k[3:].partition('::')[0]) == _tnorm(crate)
                                    and _tnorm(k[3:].partition('::')[2]) == _tnorm(unit[1]))
    return ub_lab.get('FOLD:' + unit[1], 0)

def nx_credit(name, crate, cmd, ub_lab):
    """Pure. (count, unit) when a nextest -E invocation of cmd (for crate, or any crate when crate is None) runs program or
    folded file `name` WHOLE and >= 1 of its tests ran in this step; else (0, None)."""
    for c, us in nx_step_units(cmd):
        if crate is not None and _tnorm(c) != _tnorm(crate): continue
        for u in sorted(us):
            if _tnorm(u[1]) != _tnorm(name): continue
            n = nx_unit_ran(ub_lab, c, u)
            if n >= 1: return n, u
    return 0, None

LAST_IGN = []

# XO ruling 3 Dec (interim until L8's ETXTBSY fix is on main): a RED sampleci-ctl parallel step pairs with a SERIAL green at the
# same head only when (1) every failing test's block carries "Text file busy (os error 26)" and nothing else failed (no
# assert, signal or compile error); (2) a sampleci-ctl `--test-threads=1` step at this head is rc 0 with 0 failed and a test
# count >= the parallel run's; (3) the pairing is written to the receipt ("ETXTBSY-PAIRED: ..."). Any other text blocks.
# The interim is on while ETX_PAIR_FILE exists and ETX_FIX_PR (once known) has not merged.
ETX_PAIR_FILE = '/var/tmp/lane-nine/ETXTBSY-PAIR-ON'
ETX_FIX_PR = 15212   # L8 3 Dec: sampleci-ctl ETXTBSY fix; the pairing interim ends when it merges
_ETX_ON = []
def etx_interim_on():
    if not _ETX_ON:
        on = os.path.exists(ETX_PAIR_FILE)
        if on and ETX_FIX_PR:
            r, o = sh(['gh', 'pr', 'view', str(ETX_FIX_PR), '-R', REPO, '--json', 'state', '-q', '.state'])
            on = r == 0 and o.strip() not in ('MERGED', '')
        _ETX_ON.append(on)
    return _ETX_ON[0]

KB_SCOPE_RE = re.compile(r'([a-z0-9][a-z0-9_-]*) ([a-z_][a-z0-9_]*)::')
KB_TESTATTR_RE = re.compile(r'#\[(tokio::)?test(\(.*\))?\]')
KB_FN_RE = re.compile(r'(pub(\([^)]*\))?\s+)?(async\s+)?fn\s')

def kb_cfg_out(G_, H, crate, mod, feats, sh_fn=None):
    """.95 L9 17 Dec KMS-BAR (observer YES): the number of test fns under backend/crates/<crate>/src/<mod>.rs or src/<mod>/ at H
    whose attribute block holds EXACTLY #[cfg(not(feature = "F"))] for an F in feats (any other cfg shape is not counted), or
    None when unreadable, or when that exact line appears anywhere it is not such a test fn attribute (fail closed)."""
    sh_fn = sh_fn or sh; base = f'backend/crates/{crate}/src/'
    r, ls_ = sh_fn(['git', '-C', G_, 'ls-tree', '-r', '--name-only', H, '--', base + mod + '.rs', base + mod + '/'])
    if r != 0: return None
    paths = [x for x in ls_.split('\n') if x.endswith('.rs') and (x == base + mod + '.rs' or x.startswith(base + mod + '/'))]
    if not paths: return None
    want = {f'#[cfg(not(feature = "{F}"))]' for F in feats}; n = 0
    for pth in paths:
        r, tx = sh_fn(['git', '-C', G_, 'show', f'{H}:{pth}'])
        if r != 0: return None
        seen = sum(tx.count(w) for w in want); got = 0; attrs = []
        for ln in tx.split('\n'):
            t = ln.strip()
            if t.startswith('#['): attrs.append(t); continue
            if t.startswith('//'): continue
            if KB_FN_RE.match(t) and any(a in want for a in attrs) and any(KB_TESTATTR_RE.fullmatch(a) for a in attrs): got += sum(1 for a in attrs if a in want)
            attrs = []
        if got != seen: return None   # the exact line also sits somewhere else (a string, a comment, a non-test item): unread
        n += got
    return n

def kms_bar_decision(d_, logs, H, fetched, sh_fn=None):
    """.95 L9 17 Dec KMS-BAR (observer ruling, narrowest form): an rc=1 step whose only failure is its BAR-MISS lines credits when,
    for every BAR-MISS [<crate> <mod>::] want W got N, N == W - k with k > 0 the tests under that module carrying exactly
    #[cfg(not(feature = "F"))] for an F the step enables (--features with one -p <crate>), counted at the head; and the run is
    clean: every nextest exit=0, every Summary all passed, no FAIL line. (True, note) or (False, 'R: ...')."""
    lab, rc, f = d_
    no = lambda w: (False, f'R: {lab} newest rc={rc} ({f}): KMS-BAR not credited: {w}')
    b = logs.get(f, {}).get('bm', {}).get(lab) or {}
    if rc != 1 or not b.get('mm'): return no('not an rc=1 BAR-MISS step')
    if not fetched: return no('the head could not be fetched')
    if b.get('fail', 1) or b.get('sumbad', 1) or b.get('sum', 0) < 1 or b.get('nxok', 0) < 1 or b.get('nxbad', 1):
        return no(f'not a clean run (fail={b.get("fail")} sum={b.get("sum")} sumbad={b.get("sumbad")} nxok={b.get("nxok")} nxbad={b.get("nxbad")})')
    try: c = step_cmd(f, lab)
    except Exception: c = None
    if not c: return no('the step command could not be read')
    c = re.sub(r'\\(.)', r'\1', c)
    if '--all-features' in c: return no('--all-features: not a named feature')
    calls = re.findall(r'(?:nextest-lanes\.sh|cargo\s+(?:nextest\s+run|test))\s([^;>)]*)', c)
    if len(calls) != 1: return no(f'{len(calls)} cargo test calls in the step (exactly one is read)')
    pk = re.findall(r'(?:^|\s)(?:-p|--package)[= ]([A-Za-z0-9_-]+)', calls[0]); fl = re.findall(r'(?:^|\s)--features[= ]([A-Za-z0-9_/,-]+)', calls[0])
    notes = []
    for m, w, g in sorted(set(b['mm'])):
        sm = KB_SCOPE_RE.fullmatch(m)
        if not sm: return no(f'bar scope [{m}] is not a <crate> <module>:: scope')
        crate, mod = sm.group(1), sm.group(2)
        feats = set()
        for x in ','.join(fl).split(','):
            if '/' in x:
                if x.split('/', 1)[0] == crate: feats.add(x.split('/', 1)[1])
            elif x and pk == [crate]: feats.add(x)
        if not feats: return no(f'the step enables no named feature of {crate}')
        k = kb_cfg_out(G, H, crate, mod, sorted(feats), sh_fn=sh_fn)
        if k is None: return no(f'[{m}]: the head files could not be read exactly')
        if k < 1 or g != w - k: return no(f'[{m}] want {w} minus {k} cfg-out = {w - k}, PASS got {g}')
        notes.append(f'[{m}] {w} - {k} = {g}')
    return (True, f'KMS-BAR: {lab} rc=1 ({f}): ' + '; '.join(notes) + f' (#[cfg(not(feature = ...))] tests at {H[:8]}); nextest exit=0, Summary all passed, 0 FAIL (observer 17 Dec)')

def etx_pair(lab, rc, f, logs):
    """The receipt line when red step lab (rc, log f) is an ETXTBSY-only sampleci-ctl parallel failure paired with a serial
    green at this head (logs = this head's logs), else None."""
    t = logs.get(f, {}).get('tt', {}).get(lab)
    if not t or not (t.get('etx') == 1 and t.get('ctl') == 1 and t.get('ser') == 0 and t.get('failed', 0) > 0) or not etx_interim_on():
        return None
    for f2, v2 in logs.items():
        for labnode_b, rc2 in v2['steps']:
            s2 = v2.get('tt', {}).get(labnode_b)
            if rc2 == 0 and s2 and s2.get('ctl') == 1 and s2.get('ser') == 1 and s2.get('failed') == 0 and s2.get('tot', 0) >= t['tot'] > 0:
                return (f'ETXTBSY-PAIRED: {lab} rc={rc} ({f}): all {t["failed"]} failing test(s) of {t["tot"]} = "Text file busy (os error 26)"; '
                        f'serial green {labnode_b} ({f2}) ran {s2["tot"]} tests, 0 failed (XO 3 Dec interim)')
    return None

LAST_DEFER_REVAL = []   # XO 6 Dec: (label, rc, log) of routing-eval NO-DATA 'no evidence matches' steps, judged per PR by reval_credit()
LAST_DEFER_TLF = []   # L9 12 Dec: (label, rc, log) of red tests-lane rows judged per failed program (tlf_decision)
LAST_DEFER_BM = []   # .95 L9 17 Dec KMS-BAR (observer YES): (label, rc, log) of rc=1 BAR-MISS steps judged per head (kms_bar_decision)
LAST_DEFER_PK = []   # L9 11 Dec: (label, rc, log) of exact main-inherited pr_1703 tests-lane reds parked by rows_verdict (pk_inherit_decision)
LAST_DEFER_CWT = []   # route B: (label, rc, log) of exact euid-0 CANNOT-TELL steps parked by rows_verdict

def rows_verdict(logs):
    why = []
    global LAST_IGN, LAST_DEFER_CWT, LAST_DEFER_REVAL, LAST_DEFER_PK, LAST_DEFER_TLF, LAST_DEFER_BM; LAST_IGN = []; LAST_DEFER_CWT = []; LAST_DEFER_REVAL = []; LAST_DEFER_PK = []; LAST_DEFER_TLF = []; LAST_DEFER_BM = []
    if not logs: return ['R: no job log at this head'], 0
    # XO 2 Dec ruling (1a): a step whose label is in PER_PR_EXCLUDE is out of per-PR selection: it never refuses, and it is
    # kept visible (R-IGNORED, written into the receipt). Every other label still refuses on red.
    ex = per_pr_exclude()
    for f, v in logs.items():
        ign = [(lab, rc) for lab, rc in v['steps'] if lab.startswith('T:') and lab[2:] in ex]
        if ign:
            v['steps'] = [(lab, rc) for lab, rc in v['steps'] if not (lab.startswith('T:') and lab[2:] in ex)]
            # the job's non-zero end is explained by the ignored step alone when every other step it ran is rc 0
            v['only_ignored'] = not v['steps'] or (any(rc != 0 for _, rc in ign) and all(rc == 0 for _, rc in v['steps']))
            LAST_IGN += [f'R-IGNORED: out of per-PR selection (single-server ruling): {lab} rc={rc} ({f})' for lab, rc in ign]
        v['notrun'] = [lab for lab in v.get('notrun', []) if not (lab.startswith('T:') and lab[2:] in ex)]
    # XO 2 Dec (MAJOR, bounded both ways): a GREEN step whose only test invocations are `--no-run` built and ran nothing: it is
    # not refused as vacuous AND it counts as no pass for its label (dropped from the graded steps, listed NO-TEST-CLAIM). A red
    # --no-run step is a compile failure and stays red.
    if os.path.exists('/var/tmp/lane-nine/VACUOUS-ON') or os.environ.get('L9_VACUOUS') == '1':
        for f, v in logs.items():
            keep = []
            for lab, rc in v['steps']:
                try: nr = rc == 0 and bool(step_cmd(f, lab)) and norun_only(step_cmd(f, lab))
                except Exception: nr = False
                if nr: LAST_IGN.append(f'NO-TEST-CLAIM: {lab} in {f} ran only `cargo test --no-run` (a build): not a test result, NOT RUN')
                else: keep.append((lab, rc))
            v['steps'] = keep
    run = [f for f, v in logs.items() if v['end'] == 'RUNNING']
    if run: why.append('R: still running/queued: ' + ' '.join(run))
    for v in logs.values():   # XO: a disk-guard kill or an ENOSPC death never ran: its steps are not results
        if 'NOTRUN-DISK' in v['end'] or 'NOTRUN-ENOSPC' in v['end']: v['steps'] = []; v['notrun'] = []
    newest = {}
    for f, v in sorted(logs.items(), key=lambda kv: kv[1]['mtime']):
        for lab, rc in v['steps']: newest[lab] = (rc, f, v['mtime'])
    for lab, (rc, f, _) in newest.items():
        if rc != 0:
            g = logs[f].get('gateev', {}).get('scripts/check-tests-lane.sh') if lab == 'T:check-tests-lane' else None
            if g and NOTHING_RE.fullmatch(re.sub(r'\x1b\[[0-9;]*[A-Za-z]', '', g.get('final', '')).strip()):   # XO 3 Dec: judged ONLY by the scope rule
                LAST_IGN.append(f'R-DEFERRED: {lab} NOTHING-TO-RUN rc={rc} ({f}): counts only by the independent backend-scope rule'); continue
            r_ = logs[f].get('gateev', {}).get(REVAL_KEY) if lab == REVAL_LAB and rc == 2 else None
            if r_ and REVAL_NODATA_RE.match(re.sub(r'\x1b\[[0-9;]*[A-Za-z]', '', r_.get('final', '')).strip()):   # judged per PR (reval_credit)
                LAST_DEFER_REVAL.append((lab, rc, f)); continue
            pr_ = etx_pair(lab, rc, f, logs)
            if pr_: LAST_IGN.append(pr_); continue
            c = logs[f].get('gateev', {}).get(CWT_KEY) if lab == 'T:check-consumer-workspaces-test' else None
            if c and cwt_euid0_only(c):   # route B: parked; the per-PR code defers it (fix in base) or refuses it
                LAST_DEFER_CWT.append((lab, rc, f)); continue
            if lab == 'T:check-tests-lane' and pk_shape_ok(logs[f].get('pk')):   # L9 11 Dec (XO minute): judged per PR (pk_inherit_decision)
                LAST_DEFER_PK.append((lab, rc, f)); continue
            if rc == 1 and logs[f].get('bm', {}).get(lab, {}).get('mm'):   # .95 L9 17 Dec KMS-BAR (observer YES): judged per head (kms_bar_decision)
                LAST_DEFER_BM.append((lab, rc, f)); continue
            if lab == 'T:check-tests-lane' and TLF_ON and logs[f].get('tlf'):   # L9 12 Dec (Captain order; XO+observer reconciled ruling): judged per failed program
                LAST_DEFER_TLF.append((lab, rc, f)); continue
            why.append(f'R: {lab} newest rc={rc} ({f})')
    why.extend(serial_tail_guard(logs))   # L9 13 Dec SERIAL-TAIL guard (XO): a green T:api-full with the tail exclusion and no tail step in its row = NOT-RUN
    # XO 2 Dec (L5 #85020: a --test file behind #![cfg(feature)] ran 0 tests green): a GREEN newest step that NAMES what it
    # tests (--test X, a nextest binary()/test() filter, a test-name filter) and ran 0 tests is refused as VACUOUS: not a red,
    # its owner fixes the feature or filter. Steps that name nothing (check, clippy, fmt, doc, whole crate) are untouched.
    for lab, (rc, f, _) in newest.items():
        if rc == 0:
            try:   # XO 2 Dec: one step's bad input skips that step, never the round
                cmd = step_cmd(f, lab)
                vw = vacuous(cmd, logs[f].get('tc', {}).get(lab)) if cmd else None
            except Exception: vw = None
            if vw and (os.path.exists('/var/tmp/lane-nine/VACUOUS-ON') or os.environ.get('L9_VACUOUS') == '1'): why.append(f'V: {lab} in {f} {vw}: row vacuous, fix the feature or filter (XO 2 Dec)')
    # XO 2 Dec (until L5's stand-in readiness fix and clock seam land): in a T:sampleci-inference* row a newer green re-run
    # replaces a red ONLY when every failed test is (a) the stand-in site: panicked in tests/pr_cbr_pr4_level_routing.rs on
    # its 'routed:' assert carrying engine_unreachable (review HIGH: tests with deliberately unreachable engines, e.g.
    # failover_to_owned, print engine_unreachable in their bodies, so the text alone credits nothing),
    # or (b) a d17_* test (its engines are unreachable BY DESIGN, so (a) never credits it) whose block shows the
    # x-sampleci-inference-level-raised header = classifier_unavailable AND says the classifier budget was exceeded.
    # Any other failure keeps it red.
    for f, v in logs.items():
        for lab, rc in v['steps']:
            if rc != 0 and lab.startswith('T:sampleci-inference') and newest.get(lab, (0, f))[1] != f and lab not in v.get('ef', set()):
                why.append(f'R: {lab} red rc={rc} in {f} is not engine_unreachable-only / d17-budget-only: a green re-run does not clear it (XO 2 Dec)')
    for f, v in logs.items():   # a DB-refused step needs a NEWER run of its label (any newer result then grades it)
        for lab in v.get('notrun', []):
            if lab not in newest or newest[lab][2] < v['mtime']:
                why.append(f'R: {lab} NOT-RUN in {f} (every failing test refused by the slot test DB: too many clients / connection refused to the slot PG): re-run it')
    for f, v in logs.items():
        if v['end'] in ('RUNNING', 'DETACHED-END rc=0') or v.get('only_ignored'): continue
        if 'NOTRUN-DISK' in v['end'] or 'NOTRUN-ENOSPC' in v['end']: v['steps'] = []   # XO: disk-guard or ENOSPC = never ran   # XO: the disk guard stopped it; it never ran, whatever its rc
        if v['steps']:
            if not all(newest[l][1] != f and newest[l][0] == 0 for l, _ in v['steps']):
                if not any(newest[l][1] == f and rc != 0 for l, rc in v['steps']):  # a red newest step is reported above
                    why.append(f'R: {f} ended {v["end"]} after {len(v["steps"])} steps with no newer green re-run of them')
        else:
            if re.fullmatch(r'DETACHED-END rc=(143|137)( .*)?', v['end']):   # KILLED (Captain via optimiser 12 Dec): a signal kill with no step is no result;
                LAST_IGN.append(f'KILLED-NO-STEP: {f} ended {v["end"][:40]} with no step: a signal kill (cancel / slot move), not a result; its labels stay needed'); continue   # the labels' needs stay open
            twins = [g for g, w in logs.items() if g != f and stem(g) == stem(f) and w['end'] == 'DETACHED-END rc=0']
            if not twins: why.append(f'R: {f} ended {v["end"]} with no step and no green twin (NOT-RUN)')
    tests = sum(v['passed'] for v in logs.values() if v['end'] == 'DETACHED-END rc=0')
    tests += sum(gate_evidence(ev)[0] for v in logs.values() if v['end'] == 'DETACHED-END rc=0' for k_, ev in v.get('gateev', {}).items() if not k_.endswith(SELFTEST_SUFFIX))   # XO 2 Dec gate-row evidence rule (L9 5 Dec: never a --self-test run)
    if tests == 0 and not why: why.append('T: zero tests reported at this head')
    return why, newest

EMPTY_TREE = '4b32157437041870ecddbb6f5534baf8fc5a9b0e'
def gh_mergeable(p, H, sh_fn):
    """GitHub's mergeable for PR p, counted only when GitHub reports it for head H; anything else is 'UNKNOWN'."""
    rc, o = sh_fn(['gh', 'pr', 'view', str(p), '-R', REPO, '--json', 'mergeable,headRefOid'], t=30)
    try: j = json.loads(o) if rc == 0 else {}
    except ValueError: j = {}
    return (j.get('mergeable') or 'UNKNOWN') if isinstance(j, dict) and j.get('headRefOid') == H else 'UNKNOWN'

def mergeable_refusal(p, m, H, sh_fn, retry_s=5):
    """(refusal or None, note or None) for queueing a SIGNED head (LANDING-38-SIGNER; PROPOSAL-SIGNER-MERGEABLE accepted in
    direction, observer 07:58 AEDT 8 Dec). Read PER CHANGE at queue time (not from the batch list: observer term 1).
    GitHub first: the runner merges THROUGH GitHub, so its answer decides. UNKNOWN (computed lazily after the base moves) -> one
    re-read after retry_s. Still UNKNOWN -> a local merge-tree of H into refs/l9s/base-<p> with attributes from the EMPTY tree
    (git --attr-source), so a merge=union file (Documentation/MINOR-LOG.md) conflicts here as on GitHub. merge-tree exits 1 for
    a bad ref too, so a conflict / clean answer counts only with the tree id on its first line; anything else = could not look."""
    st = gh_mergeable(p, H, sh_fn)
    if st == 'UNKNOWN':
        time.sleep(retry_s); st = gh_mergeable(p, H, sh_fn)
    if st == 'CONFLICTING': return f"M: GitHub says CONFLICTING with {(m or {}).get('baseRefName', '?')}: not queued (restack)", None
    if st == 'MERGEABLE': return None, None
    rc, o = sh_fn(['git', '--attr-source=' + EMPTY_TREE, '-C', G, 'merge-tree', '--write-tree', '--name-only', f'refs/l9s/base-{p}', H])
    first = (o.splitlines() or [''])[0].strip()
    if rc == 1 and re.fullmatch(r'[0-9a-f]{40}', first):
        files = [l for l in o.split('\n\n')[0].splitlines()[1:] if l.strip()]
        return (f"M: GitHub UNKNOWN; local merge-tree (no merge drivers) conflicts in {len(files)} file(s)"
                f" (first: {files[0] if files else '?'}): not queued (restack)"), None
    # DELIBERATE FAIL-OPEN (observer term 2, 07:58 AEDT 8 Dec): GitHub still UNKNOWN + a clean drivers-off merge-tree QUEUES.
    # Do not "fix" this to fail closed: the merge loop's merged-tree check (rr/automerge.sh premerge-sim, merge-tree rc=0 on the
    # base it merges into) stands behind it at merge time, and GitHub refuses a CONFLICTING merge itself. Failing closed here
    # would stall every change GitHub is slow to compute after each main move.
    if rc == 0 and re.fullmatch(r'[0-9a-f]{40}', first): return None, 'M?: GitHub mergeable UNKNOWN; local merge-tree (no merge drivers) clean: queued'
    return f'M: could not read mergeability (GitHub UNKNOWN, merge-tree rc {rc}): not queued this round', None

MIGCHECK = os.environ.get('AUTOSIGN_MIGCHECK', '/var/tmp/lane-nine/check-migration-order.sh')
def migration_order_refusal(p, m, H, sh_fn):
    """MIGQ (.48; optimiser ask for #85036, XO minute 13 Dec ~06:3xZ): at queue time, run the SAME check the int merge loop
    runs (automerge-l9.sh: check-migration-order.sh <head> <base>) against this PR's signer base refs/l9s/base-<p>. BAD ->
    'M: migration ... not above the tip's max ...: re-stamp (restack)', so the head is not queued round after round into
    the merge loop's MIGRATION-ORDER refusal. OK / NONE / WINDOW-EXEMPT -> None. Integration only (the loop that refuses).
    FAIL-OPEN by design (optimiser's term): COULD-NOT-LOOK or anything unreadable queues as before, and the merge loop keeps
    its own check, so this never lets a bad stamp merge; it only stops a known-bad one from being queued."""
    if (m or {}).get('baseRefName') != TARGET: return None
    rc, o = sh_fn(['env', f'MO_GIT={G}', 'bash', MIGCHECK, H, f'refs/l9s/base-{p}'], t=60)
    line = ([l for l in (o or '').splitlines() if l.startswith('MIGRATION-ORDER ')] or [''])[-1]
    if rc == 1 and line.startswith('MIGRATION-ORDER BAD '):
        mm = re.search(r': (.+?) not above tip max (\d{14}) \(([0-9a-f]+)\)', line)
        if mm: return f"M: migration {mm.group(1)} is not above the tip's max {mm.group(2)} ({mm.group(3)}): not queued (re-stamp at restack)"
        return f"M: {line[len('MIGRATION-ORDER '):]}: not queued (re-stamp at restack)"
    return None

def look_failed(why, failed=False):
    """(LANDING-38-SIGNER, DAYLIST-38-SIGNER 1; #86006 19:34:59Z) True when there is at least one reason and this grade rests on
    a look that could not be made: `failed` (the caller's own state: the job logs could not be collected, or the head could not
    be fetched; those failures add follow-on reasons such as 'R: no job log at this head' that no wording test can tell from a
    judgement: landing review HIGH 1), or EVERY reason is a failed look by its wording (gh / CI read / gated rows). Never
    vacuous: an empty why is a SIGN, and 'no receipt' is not a look-failure (review HIGH on the day-list text). Fail-safe: a
    True here only defers a withdraw; the runner's --recheck still refuses the merge (exit 2) until a full look says OK."""
    return bool(why) and (bool(failed) or all(_WC_LOOK.search(w) or w.strip() in ('C: CI', 'C: CI COULD-NOT-READ') for w in why))

def held(p, base, title):
    """XO sequencing ruling (MASTER_PLAN 5 line 4437): into integration, Stage 14/15 rows wait for G-S13. Listed PRs
    (rr/hold-int.txt) and any S14.x / S15.x title except the Captain-direction rows S14.15-S14.22 are HELD: they may be
    signed, but are never queued and never merged. Returns the reason or None."""
    if base != TARGET: return None
    hf = RR + '/hold-int.txt'
    if os.path.exists(hf):
        for l in open(hf):
            f = l.split(None, 1)
            if f and f[0] == str(p): return 'HELD: ' + (f[1].strip() if len(f) > 1 else 'listed in rr/hold-int.txt')
    # L9 9 Dec (observer CLEARED, delegated, via XO ~00:40Z; the Captain's 09:46 order: no class holds): the S14.x/S15.x title
    # rule ("HELD: Stage 14/15 after G-S13") and its rr/hold-exempt.txt branch are deleted. Only by-name holds remain (above).
    return None

# XO one-off GO (3 Dec, runner PRs #85202/#85203 under the Captain's 12:09 order): a line in XO_GO_FILE
# "<PR> <head40> <reason prefix> # <ruling>" drops ONLY reasons starting with that prefix, for that PR at EXACTLY that head
# (any push voids it), and records "XO-GO one-off: ..." in the receipt. Never a pattern, never another head or reason.
# L9 12 Dec XO-REQUIRE (XO order ~10:00Z, #86231): a line in XO_REQUIRE_FILE "<PR> <head40> <name> # <ruling>" adds the
# reason "R: XO-REQUIRE <name> at <h8> (<ruling>)" for that PR at EXACTLY that head. Stricter only: nothing drops it (it is
# added after the one-offs), and L9 removes the line by hand only after reading the named row green at that head.
XO_REQUIRE_FILE = '/var/tmp/lane-nine/xo-require.txt'
def xo_require(p, H, path=None):
    try: lines = open(path or XO_REQUIRE_FILE).read().splitlines()
    except FileNotFoundError: return []
    except OSError: return [f'R: XO-REQUIRE file unreadable ({path or XO_REQUIRE_FILE})']
    out = []
    for l in lines:
        body, _, ruling = l.partition('#'); f = body.split()
        if len(f) < 3 or f[0] != str(p) or not re.fullmatch(r'[0-9a-f]{40}', f[1]) or f[1] != H: continue
        out.append(f'R: XO-REQUIRE {" ".join(f[2:])} green at {H[:8]} ({ruling.strip() or "XO order"})')
    return out

# L9 15 Dec REVIEW-VERDICT (observer, after the replay of 126 merges since 15 Dec 00:00Z: 5 merged before L9's verdict, 18 with
# none found): no change signs without an L9 review verdict at EXACTLY its head. REVIEW_VERDICT_FILE is append-only, written only by
# /var/tmp/lane-nine/verdict.py (it checks the head against the live PR head), one line "<PR>\t<head40>\t<CLEAN|HIGH>\t<utc>\t<note>".
# The LAST line at this PR's head decides: CLEAN passes, HIGH refuses with its note. No line at this head: a CLEAN at an older head
# names the delta L9 reads; none at all says so. A malformed line, or a file that cannot be read, refuses every change (fail closed).
# There is no exempt class (syncs, windows and one-line PRs included), and it is added after the one-offs: nothing drops it.
REVIEW_VERDICT_FILE = '/var/tmp/lane-nine/review-verdicts.tsv'
REVIEW_VERDICT_WAIT = '/var/tmp/lane-nine/review-verdict-wait.tsv'
_RV_LINE = re.compile(r'([1-9][0-9]{0,6})\t([0-9a-f]{40})\t(CLEAN|HIGH)\t(20[0-9]{2}-[01][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]Z)\t([^\t]*)')
def _rv_read(path=None):
    """(lines by PR {pr: [(head40, verdict, utc, note)]}, error or None). Comment ('#') and blank lines are skipped."""
    fp = path or REVIEW_VERDICT_FILE
    try: text = open(fp, encoding='utf-8', errors='strict').read()
    except FileNotFoundError: return {}, None
    except (OSError, UnicodeDecodeError) as e: return None, f'unreadable ({type(e).__name__})'
    out = {}
    for n, l in enumerate(text.splitlines(), 1):
        if not l.strip() or l.startswith('#'): continue
        mt = _RV_LINE.fullmatch(l)
        if not mt: return None, f'line {n} malformed'
        out.setdefault(int(mt.group(1)), []).append(mt.groups()[1:])
    return out, None
def review_verdict(p, H, path=None, carry=None, notes=None):
    """[] when the last L9 verdict at exactly head H is CLEAN, or (RV-CARRY) when H is a clean merge of main onto a head whose last
    verdict is CLEAN ([rv_merge_carry], given as carry(H, clean_heads) -> (from_head or None, why_not)); otherwise one 'V:' reason."""
    by, err = _rv_read(path)
    if err: return [f'V: the L9 review-verdict file is {err}: fail closed, every change refuses until L9 fixes it']
    mine = by.get(int(p), [])
    at = [g for g in mine if g[0] == H]
    if at:
        if at[-1][1] == 'CLEAN': return []
        return [f'V: L9 HIGH at {H[:8]} ({at[-1][3][:160] or "no note"}): the fix needs an L9 CLEAN at its own head']
    cw_ = ''
    if mine and carry is not None:
        last_ = {}
        for g in mine: last_[g[0]] = g[1]
        src_, cw_ = carry(H, {h for h, v in last_.items() if v == 'CLEAN'})
        if src_:
            if notes is not None: notes.append(f'RV-CARRY: the L9 CLEAN at {src_[:8]} carries to {H[:8]}, a clean merge of main onto it (first parent = the CLEAN head, second parent on main, merge tree = git merge-tree of the two)')
            return []
        cw_ = f' (not carried: {cw_})' if cw_ else ''
    if mine:
        g = mine[-1]
        if g[1] == 'CLEAN': return [f'V: L9 CLEAN is at {g[0][:8]}; L9 reads the delta {g[0][:8]}..{H[:8]}{cw_}']
        return [f'V: L9 HIGH at {g[0][:8]} ({g[3][:160] or "no note"}); L9 reads the fix {g[0][:8]}..{H[:8]}{cw_}']
    return [f'V: no L9 review verdict at {H[:8]}']

# L9 24 Dec RV-CARRY (observer via XO; changes the merge bar: STAGED for the Captain, installed only on his answer): a filed CLEAN
# carries across a clean merge of main, checked here and never taken on a lane's word. H carries the CLEAN of head A only when ALL hold:
# H has exactly two parents; the first is A (a head whose LAST verdict line is CLEAN); the second is on main (merge-base --is-ancestor
# of main_ref, fetched this round); git merge-tree --write-tree of the two parents is clean (rc 0); and H's tree equals that merged
# tree, so no hand edit or hand resolution can hide in the merge commit. One level only: a merge onto a carried merge needs a line at
# its first parent. A conflict (a merge=union file with no attributes read included) is not carried: it is a hand resolution, L9 reads it.
def rv_merge_carry(H, clean_heads, G_, main_ref, sh_fn):
    """(the CLEAN head carried from, '') or (None, why not). Pure but for sh_fn (git in G_); rr/test-rv-carry.sh drives it."""
    hx = re.compile(r'[0-9a-f]{40}')
    rc, o = sh_fn(['git', '-C', G_, 'rev-list', '--parents', '-n', '1', H]); f = o.split() if rc == 0 else []
    if not f or f[0] != H: return None, f'could not read the parents of {H[:8]} (rc {rc})'
    if len(f) != 3: return None, f'{H[:8]} is not a two-parent merge commit'
    p1, p2 = f[1], f[2]
    if p1 not in clean_heads: return None, f'its first parent {p1[:8]} has no L9 CLEAN as its last verdict'
    rc, _ = sh_fn(['git', '-C', G_, 'merge-base', '--is-ancestor', p2, main_ref])
    if rc != 0: return None, f'its second parent {p2[:8]} is not on main (rc {rc})'
    rc, mt = sh_fn(['git', '-C', G_, 'merge-tree', '--write-tree', p1, p2]); mt = (mt.splitlines() or [''])[0].strip()
    if rc != 0 or not hx.fullmatch(mt): return None, f'git merge-tree of its parents is not clean (rc {rc}): a hand resolution, L9 reads it'
    rc, ht = sh_fn(['git', '-C', G_, 'rev-parse', H + '^{tree}']); ht = ht.strip()
    if rc != 0 or not hx.fullmatch(ht): return None, f'could not read the tree of {H[:8]} (rc {rc})'
    if ht != mt: return None, f'its tree differs from git merge-tree of its parents: the merge commit carries an edit, L9 reads it'
    return p1, ''
def review_verdict_sig(p, path=None):
    """Skip-cache key part: this PR's own verdict lines (or the file error), so a verdict re-grades only its own PR."""
    by, err = _rv_read(path)
    return 'rv-err:' + err if err else 'rv:' + hashlib.sha256(repr(by.get(int(p), [])).encode()).hexdigest()[:16]
def rv_wait_update(p, H, why, now=None, path=None):
    """--sign rounds only: keep '<PR>\t<head40>\t<first utc>\t<first epoch>' while V: is the ONLY reason (the change would SIGN but
    for L9's verdict); drop the PR's line otherwise. verdict-watchdog.sh pages L9 (who relays to the XO) after 15 minutes."""
    fp = path or REVIEW_VERDICT_WAIT; now = int(now if now is not None else time.time())
    try: old = [l.split('\t') for l in open(fp).read().splitlines() if l.count('\t') == 3]
    except FileNotFoundError: old = []
    keep = [f for f in old if f[0] != str(p)]
    if why and all(w.startswith('V: ') for w in why):
        prev = [f for f in old if f[0] == str(p) and f[1] == H]
        keep.append(prev[0] if prev else [str(p), H, time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now)), str(now)])
    if keep == old: return
    tmp = fp + f'.tmp{os.getpid()}'
    with open(tmp, 'w') as fh: fh.write(''.join('\t'.join(f) + '\n' for f in keep))
    os.replace(tmp, fp)

XO_GO_FILE = '/var/tmp/lane-nine/xo-go-oneoff.txt'
def xo_go_apply(p, H, why, path=None):
    """Pure-ish: returns (why_kept, notes). Reads path (default XO_GO_FILE); unreadable -> nothing dropped."""
    try: lines = open(path or XO_GO_FILE).read().splitlines()
    except OSError: return why, []
    keep, notes = list(why), []
    for l in lines:
        body, _, ruling = l.partition('#'); f = body.split(None, 2)
        if len(f) < 3 or f[0] != str(p) or not re.fullmatch(r'[0-9a-f]{40}', f[1]) or f[1] != H: continue
        pre = f[2].strip()
        if len(pre) < 6: continue
        hit = [w for w in keep if w.startswith(pre) and not w.startswith('SMO:')]   # observer 10:28: SMO reasons only via smo_gate's exact one-off
        keep = [w for w in keep if not (w.startswith(pre) and not w.startswith('SMO:'))]
        notes += [f'XO-GO one-off: dropped "{w}" for #{p} at {H[:8]} ({ruling.strip() or "no ruling text"})' for w in hit]
    return keep, notes

def keep_signed(H, why):
    """XO MED-3: a signed head stays mergeable only while the signer still agrees NOW (its base may have moved and need new
    gated rows). An AUTOSIGN-L9 receipt needs a full SIGN; a hand-signed receipt (INHERITED / CARRY rulings) needs at least
    a complete gated set (no 'G:' reason). No receipt: nothing to keep."""
    rc = os.path.join(OK, H)
    if not os.path.exists(rc): return False
    auto = 'AUTOSIGN-L9' in open(rc).read()
    # review HIGH: a hand ruling (e.g. INHERITED) may cover a gated row that ran RED, so only a gated row that is MISSING at this
    # head (the base moved and the set grew) or a gated set that cannot be computed withdraws a hand-signed head.
    # XO 2 Dec 08:04 (#85063: hand receipt 18:41Z, its full-surface row FAILED at 18:44Z, signer REFUSEd every round, still queued):
    # a hand receipt never outranks the signer's latest round. Any REFUSE withdraws, hand or auto (was: hand kept unless G: missing).
    return not why

# XO 2 Dec ruling (a) (#83784: docs PRs have no slot rows, so "any REFUSE withdraws" left them no path; (b) a hand path is refused).
# The signer SIGNS a docs-only head only when ALL hold: (1) every changed path is on the strict allowlist below (any other file =
# not docs-only, graded as code); (2) TREE-EQ (head tree == merge tree) or a union PASS on the merge tree; (3) the docs gates
# at that head pass: check-anchors (always in the arm) and regenerate.sh --check (in the arm whenever its trigger
# Documentation/verification/**/*.md is touched) rc 0, and doc-links (precheck-doclinks.sh: no more broken links than main;
# could-not-look refuses); (4) CI green (graded by the common path). The arm's own A: reasons and CI still apply.
DOCS_RE = re.compile(r'^(?:docs/.+\.(?:md|png|svg|jpg)|Documentation/.+\.(?:md|html|png|svg|jpg|css)|\.claude/(?:skills|rules)/.+\.md|[^/]+\.md)$')
ANCHORS_KEY = 'Documentation/verification/check-anchors.py'
REGEN_KEY = 'Documentation/verification/site/regenerate.sh --check'

# XO ruling 9 Dec (Captain's guest order 14:55, "without hand holding"; #86083): the e2e browser specs need a browser, so no
# build-host row can run them. A changed file that is one of them, or one of their top-level helpers, is "no row by ruling":
# recorded as an E2E-BROWSER note, never a T: "no rule maps it" reason. Scoped to the current tree (main da143157): the Playwright
# spec files at the top of e2e/standalone, e2e/tests and e2e/tests-remote, and the .ts files at the top of e2e/helpers. Every
# other path (e2e configs, package files, scripts/, nested helpers) keeps its normal rules. XO ruling 14 Dec (a), #86543: every .ts
# under e2e/screenplay/ (its questions, tasks and the rest, at any depth) is the same Playwright support code as e2e/helpers, so it is
# treated the same way: an E2E-BROWSER note, no row (a per-PR tsc row would be a new per-PR check, ruled out by the 12 Dec cut). A change whose EVERY
# path matches also drops the two job-log reasons (no row can exist); the arm, CI, gated rows and all other reasons still apply.
E2E_BROWSER_RE = re.compile(r'^e2e/(?:standalone|tests|tests-remote)/[^/]+\.spec\.ts$|^e2e/helpers/[^/]+\.ts$|^e2e/screenplay/(?:[^/]+/)*[^/]+\.ts$')
E2E_RULING = 'XO 9 Dec: e2e browser specs need a browser, so no build-host row'

# XO 9 Dec + observer ruling 06:10Z (delegated; not the Captain's words), #86108 MAJOR supply-chain red: a unit whose only change
# is <dir>/Cargo.lock has no code of its own to test. It is credited by TWO green steps at THIS head, each the newest step of its
# label at rc 0 and run by exactly its pinned command (read from the launch record, step_cmd): (1) cargo-deny advisories over
# <dir>, printing "DENY-OK <dir>" (L6's row, launcher 1525); (2) a build of that workspace against the lock: `cargo check|build|test
# --locked --manifest-path <dir>/Cargo.toml` (deny alone proves the lock is clean, not that the crate builds). Anything else (another
# command, a dir not in the deny list, a count that is not the list's length) credits nothing: the unit keeps its "no tests" refusal.
_LF_DIRS = r'(?P<dirs>[A-Za-z0-9_./-]+(?: [A-Za-z0-9_./-]+)*)'
LOCKFILE_DENY_PIN = re.compile(r'\( cd \.\. && f=0; for d in ' + _LF_DIRS + r'; do cargo deny --manifest-path \$d/Cargo\.toml check advisories > '
                               r'(?P<t>/tmp/[A-Za-z0-9_.]+\.\$\$) 2>&1; r=\$\?; if \[ \$r -eq 0 \]; then echo "DENY-OK \$d"; else echo "DENY-FAIL \$d rc=\$r"; '
                               r'grep -E "\^error" -A4 (?P=t) \| head -n 20; f=\$\(\(f\+1\)\); fi; done; rm -f (?P=t); '
                               r'echo "DENY-FAIL-COUNT \$f/(?P<n>[0-9]+)"; \[ \$f -eq 0 \] \)')
LOCKFILE_BUILD_PIN = re.compile(r'\( cd \.\. && cargo (?:check|build|test) --locked (?:--all-targets )?--manifest-path (?P<d>[A-Za-z0-9_./-]+)/Cargo\.toml \)')

def lockfile_t(unit, newest, logs, cmd_of=None):
    """Pure but for cmd_of (default step_cmd). ([], [note]) when both proofs hold for <dir>/Cargo.lock, else ([refusal], [])."""
    cmd_of = cmd_of or step_cmd; d = os.path.dirname(unit); deny = build = None
    for lab, n in (newest.items() if isinstance(newest, dict) else []):
        if not n or n[0] != 0: continue                               # only a label's newest step, and only at rc 0
        f = n[1]
        if not deny and ('DENY-OK', d) in ((logs.get(f) or {}).get('dl') or {}).get(lab, set()):
            m = LOCKFILE_DENY_PIN.fullmatch(cmd_of(f, lab) or '')
            if m and d in m.group('dirs').split() and int(m.group('n')) == len(m.group('dirs').split()): deny = f'{lab} ({f})'
        if not build and lab.startswith('T:'):
            m = LOCKFILE_BUILD_PIN.fullmatch(cmd_of(f, lab) or '')
            if m and m.group('d') == d: build = f'{lab} ({f})'
    if deny and build: return [], [f'LOCKFILE-PROOF: {unit} (only Cargo.lock changed): {deny} DENY-OK, {build} cargo --locked build green']
    miss = ' and '.join(x for x, v in (('a pinned cargo-deny DENY-OK step', deny), ('a pinned cargo check|build|test --locked step', build)) if not v)
    return [f'T: unit {unit} has no tests (no rule maps it to a test row; a lockfile-only unit needs {miss} for {d} at this head)'], []

# XO ruling 9 Dec (b), #85768 (L1): a change whose EVERY path is a cargo-deny config (<c>/deny.toml) or a cargo-audit config
# (<d>/.cargo/audit.toml) has no unit test that can read it; its test is the tool that reads it. cargo-deny 0.19 reads <cwd>/deny.toml
# unless --config is given, so the pin names the config. <c>/deny.toml is credited when every in-repo workspace it configures (a dir with
# Cargo.toml AND Cargo.lock, at or under <c>, whose nearest deny.toml at or above is <c>/deny.toml) has a green newest step that is
# exactly DENYCFG_PIN with --config <c>/deny.toml, <d> in its list and n = the list's length, and printed "DENY-OK <d>"; and only
# lines inside its [advisories] table changed (the pin checks advisories only). <d>/.cargo/audit.toml is credited by a green newest
# step that is exactly AUDIT_PIN for <d> and printed "AUDIT-OK <d>". A config no in-repo workspace reads (tools/lakekeeper-fips:
# no Cargo.toml) keeps its unit rule. Anything else credits nothing. Pure but for cmd_of (fixture: stage-gv/test-deny-config.py).
DENYCFG_RE = re.compile(r'(?:(?P<c>[A-Za-z0-9_./-]+)/)?deny\.toml|(?P<a>[A-Za-z0-9_./-]+)/\.cargo/audit\.toml')
DENYCFG_PIN = re.compile(r'\( cd \.\. && f=0; for d in ' + _LF_DIRS + r'; do cargo deny --manifest-path \$d/Cargo\.toml check --config '
                         r'(?P<c>[A-Za-z0-9_./-]+)/deny\.toml advisories > (?P<t>/tmp/[A-Za-z0-9_.]+\.\$\$) 2>&1; r=\$\?; if \[ \$r -eq 0 \]; '
                         r'then echo "DENY-OK \$d"; else echo "DENY-FAIL \$d rc=\$r"; grep -E "\^error" -A4 (?P=t) \| head -n 20; '
                         r'f=\$\(\(f\+1\)\); fi; done; rm -f (?P=t); echo "DENY-FAIL-COUNT \$f/(?P<n>[0-9]+)"; \[ \$f -eq 0 \] \)')
AUDIT_PIN = re.compile(r'\( cd \.\./(?P<d>[A-Za-z0-9_./-]+) && cargo audit > (?P<t>/tmp/[A-Za-z0-9_.]+\.\$\$) 2>&1; r=\$\?; '
                       r'tail -n 40 (?P=t); rm -f (?P=t); if \[ \$r -eq 0 \]; then echo "AUDIT-OK (?P=d)"; fi; exit \$r \)')

def deny_cfg_only(files):
    """Pure. True when files is non-empty and every path is a deny.toml or a .cargo/audit.toml."""
    return bool(files) and all(DENYCFG_RE.fullmatch(f) for f in files)

def deny_cfg_workspaces(c, paths):
    """Pure. The in-repo workspaces <c>/deny.toml configures (see above). c = '' for a root deny.toml."""
    ps = set(paths); out = []
    for ct in sorted(x for x in ps if x == 'Cargo.toml' or x.endswith('/Cargo.toml')):
        d = ct[:-len('/Cargo.toml')] if '/' in ct else ''
        if (d + '/Cargo.lock' if d else 'Cargo.lock') not in ps: continue
        if c and not (d == c or d.startswith(c + '/')): continue
        near, cur = None, d
        while True:
            if (cur + '/deny.toml' if cur else 'deny.toml') in ps: near = cur; break
            if not cur: break
            cur = cur.rsplit('/', 1)[0] if '/' in cur else ''
        if near == c: out.append(d)
    return out

def toml_tables_changed(old, new):
    """Pure. The set of TOML tables ('' = top level) holding a removed or added line between two texts (a changed header line
    counts as its own table and the one before it)."""
    import difflib
    def tabs(txt):
        cur, out = '', []
        for l in (txt or '').splitlines():
            m = re.match(r'\s*\[\[?\s*([^\]\s]+)\s*\]\]?\s*(#.*)?$', l)
            if m: out.append(cur + '|' + m.group(1)); cur = m.group(1); continue
            out.append(cur)
        return out
    a, b = (old or '').splitlines(), (new or '').splitlines(); ta, tb = tabs(old), tabs(new); ch = set()
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == 'equal': continue
        for i in range(i1, i2): ch.update(ta[i].split('|'))
        for j in range(j1, j2): ch.update(tb[j].split('|'))
    return ch

def deny_cfg_t(files, newest, logs, paths, head_text, base_text, cmd_of=None):
    """(need, notes) for a deny-config-only change, or (None, None) when a config is read by no in-repo workspace and no other rule is
    given here (the caller then applies the unit rules to it)."""
    cmd_of = cmd_of or step_cmd; need, notes, rest = [], [], []
    nw = newest if isinstance(newest, dict) else {}
    for f in sorted(files):
        m = DENYCFG_RE.fullmatch(f)
        if m.group('a') is not None:
            d = m.group('a'); hit = None
            for lab, n in sorted(nw.items()):
                if not n or n[0] != 0: continue
                if ('AUDIT-OK', d) not in ((logs.get(n[1]) or {}).get('dl') or {}).get(lab, set()): continue
                pm = AUDIT_PIN.fullmatch(cmd_of(n[1], lab) or '')
                if pm and pm.group('d') == d: hit = f'{lab} ({n[1]})'; break
            if hit: notes.append(f'DENY-CONFIG: {f} credited by {hit} AUDIT-OK {d}')
            else: need.append(f'T: unit {f}: a cargo-audit config: no green pinned cargo audit step for {d} (AUDIT-OK {d}) at this head')
            continue
        c = m.group('c') or ''
        ws = deny_cfg_workspaces(c, paths)
        if not ws: rest.append(f); continue
        try: tabs_ = toml_tables_changed(base_text(f), head_text(f))
        except Exception: tabs_ = None
        if tabs_ is None or not tabs_ or any(x != 'advisories' and not x.startswith('advisories.') for x in tabs_):
            need.append(f'T: unit {f}: a cargo-deny config changed outside its [advisories] table ({", ".join(sorted(tabs_ or {"unreadable"}))}): the pinned check reads advisories only'); continue
        miss = []
        for d in ws:
            ok_ = False
            for lab, n in sorted(nw.items()):
                if not n or n[0] != 0: continue
                if ('DENY-OK', d) not in ((logs.get(n[1]) or {}).get('dl') or {}).get(lab, set()): continue
                pm = DENYCFG_PIN.fullmatch(cmd_of(n[1], lab) or '')
                if pm and pm.group('c') == c and d in pm.group('dirs').split() and int(pm.group('n')) == len(pm.group('dirs').split()): ok_ = True; break
            if not ok_: miss.append(d)
        if miss: need.append(f'T: unit {f}: a cargo-deny config: no green pinned cargo deny step with --config {f} printed DENY-OK for {", ".join(miss)} at this head')
        else: notes.append(f'DENY-CONFIG: {f} credited: every workspace it configures ({", ".join(ws)}) DENY-OK under --config {f}')
    return need, notes, rest

def e2e_browser_only(files):
    """Observer 15:27 AEDT 9 Dec (positive list): True only when the change has an e2e browser file and EVERY changed path is
    (a) an e2e browser spec or helper (E2E_BROWSER_RE), (b) a .md under e2e/, (c) a docs path (DOCS_RE), or (d) a path under
    MCP-chrome-testing/ or reports/ that is not code (T_CODE_EXT). Any other path, unit or not (a workflow, Dockerfile, json,
    yaml, conf, html, CLAUDE.md ...), keeps it False, so the job-log reasons stay."""
    try:
        def ok_(f):
            return bool(E2E_BROWSER_RE.match(f) or (f.startswith('e2e/') and f.endswith('.md')) or (DOCS_RE.match(f) and '/' in f)   # (c) DOCS_RE without its top-level `[^/]+\.md` alternative (observer 15:30): every other alternative has a '/'
                        or (f.startswith(('MCP-chrome-testing/', 'reports/')) and not f.endswith(T_CODE_EXT)))
        return bool(files) and any(E2E_BROWSER_RE.match(f) for f in files) and all(ok_(f) for f in files)
    except Exception:
        return False

def e2e_changed_files(G_, base_ref, H, sh_fn=None):
    """The head's changed paths (--no-renames, vs its merge-base with base_ref), or None when they cannot be read."""
    try:
        sh_fn = sh_fn or sh
        r1, mb_ = sh_fn(['git', '-C', G_, 'merge-base', base_ref, H]); mb_ = mb_.strip()
        if r1 != 0 or not re.fullmatch(r'[0-9a-f]{40}', mb_): return None
        r2, fl = sh_fn(['git', '-C', G_, 'diff', '--name-only', '--no-renames', mb_, H])
        fs = [x for x in fl.splitlines() if x.strip()]
        return fs if r2 == 0 and fs else None
    except Exception:
        return None

# L9 12 Dec (Captain 13:22 AEDT order: full CI/CD stopped, every GitHub workflow disabled; optimiser YES 03:1xZ + observer
# read before install): CI-DISABLED. While the flag file exists, a head with NO check at all (ci-grade NONE) is judged by the
# train steps that stand in for what ci.yml ran on a pull_request, from the PR's OWN changed files (vs its merge-base with its
# base, as GitHub's PR file list; a fold that merges int brings int's files into the head but not into this list). The three
# patterns are ci.yml's own "changes" job greps. Rustfmt and Flutter analyze are credited only by a green step at this head
# whose command is EXACTLY the pinned literal (whitespace-normalised). The IMDS guard cannot run on the train host (AppArmor
# userns; XO ruling 2026-11-20): refuse. Dependency Review (a lock in the PR's own diff): a lock-only Cargo.lock (no
# Cargo.toml beside it) needs the green check-lockfile-only-advisories.py gate row (local-gates.tsv selects it for such
# locks); any other Cargo.lock or a pubspec.lock has no train advisory gate: refuse. RED/PENDING are never touched (NONE only).
CI_DISABLED_FLAG_NAME = 'CI-DISABLED'
CI_RUST_RE = re.compile(r'(\.rs$|(^|/)Cargo\.(toml|lock)$|^rust-toolchain|^backend/|^\.github/workflows/ci\.yml$|^scripts/check-test-lane-coverage\.py$)')
CI_DART_RE = re.compile(r'(\.dart$|(^|/)pubspec\.(yaml|lock)$|^frontend/|^packages/|(^|/)analysis_options\.ya?ml$|^\.github/workflows/ci\.yml$)')
CI_IMDS_RE = re.compile(r'(^deploy/cloudformation/(sampleci-cluster\.yaml|node-provision\.sh|deploy\.sh|tests/imds-guard-test\.py)$|^\.github/workflows/ci\.yml$)')
CI_SUB_STEPS = {
    'T:rustfmt': 'cargo fmt --all -- --check',
    'T:flutter-analyze': '(set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | grep 3.44.2 > /dev/null || { echo NO-FLUTTER-3.44.2; exit 7; }; cd ../frontend/ && flutter pub get > /dev/null || exit 9; flutter analyze --no-pub)',   # .74 L9 15 Dec (XO order after main red e3af03be #86576): infos fatal, as tipcheck/run.sh:71 flutter-analyze-frontend (flutter analyze --no-pub); was --no-fatal-infos
}
CI_LOCKONLY_GATE = 'scripts/check-lockfile-only-advisories.py'
# L9 12 Dec follow-up (observer read 14:12 AEDT; optimiser ruling 03:1xZ): tools-desktop.yml runs on a pull_request for these
# paths (its on.pull_request.paths); no train step stands in for its flutter test/build: refuse.
CI_TOOLS_DESKTOP_RE = re.compile(r'^(tools/policy_pulse/|tools/demo/alice_coi_injector/|packages/policy_stream_client/|\.github/workflows/tools-desktop\.yml$)')
# A Cargo.lock with a manifest: (a) INTERNAL-ONLY when the PR's own lock diff adds, removes or changes no [[package]] block
# that has a `source =` line (registry/git) and no checksum (Dependency Review judges external packages only); else (b) for
# backend/Cargo.lock only, a green T:cargo-deny step whose command is EXACTLY security.yml's backend leg (repo-root cwd).
CI_DENY_STEP = ('T:cargo-deny', 'cargo deny --manifest-path backend/Cargo.toml check advisories licenses bans')
# Other dependency locks Dependency Review reads (npm, Python): no train substitute, refuse.
CI_OTHER_LOCK_RE = re.compile(r'(^|/)(package-lock\.json|yarn\.lock|pnpm-lock\.yaml|requirements[^/]*\.txt|go\.sum|poetry\.lock|Pipfile\.lock|uv\.lock)$')

def cargo_lock_external(text):
    """Pure. frozenset of (name, version, source, checksum) for every [[package]] block with a `source =` line, or None when
    the text has no [[package]] block (unreadable: fail closed)."""
    if not text or '[[package]]' not in text: return None
    out = set()
    for blk in text.split('[[package]]')[1:]:
        kv = {}
        for l in blk.splitlines():
            m_ = re.match(r'^(name|version|source|checksum)\s*=\s*"([^"]*)"\s*$', l.strip())
            if m_: kv[m_.group(1)] = m_.group(2)
            if l.startswith('['): break
        if 'source' in kv: out.add((kv.get('name'), kv.get('version'), kv['source'], kv.get('checksum')))
    return frozenset(out)

def ci_lock_pair(G_, base_ref, H, path):
    """(merge-base text, head text) of path, '' for a side where it is absent; None when the merge-base cannot be read."""
    r1, mb_ = sh(['git', '-C', G_, 'merge-base', base_ref, H]); mb_ = mb_.strip()
    if r1 != 0 or not re.fullmatch(r'[0-9a-f]{40}', mb_): return None
    ro, old = sh(['git', '-C', G_, 'show', f'{mb_}:{path}']); rn, new = sh(['git', '-C', G_, 'show', f'{H}:{path}'])
    return (old if ro == 0 else '', new if rn == 0 else '')

def ci_pin_norm(c):
    """Pure. PIN-NORM (L9 12 Dec, optimiser): a pinned CI command compared with whitespace collapsed and ONE pair of
    wrapping parentheses (a subshell) stripped; any other difference (a flag, a prefix) still differs."""
    t = ' '.join((c or '').split())
    if t.startswith('(') and t.endswith(')'): t = ' '.join(t[1:-1].split())
    return t

DEPADV_LABEL = 'T:dependency-advisory-new'
def depadv_credit(lk, h8, newest, logs):
    """Pure. L9 12 Dec DEPADV (L6 rr/depadv-step.py, osv-scanner): a Dependency Review lock is credited ONLY when the NEWEST
    T:dependency-advisory-new step at this head is rc 0, and its own lines show every verdict PASS with new=0, lockfiles>=1 and
    head=<this head's 8>, and a 'DEPADV file=<this lock> ... new=0' line. Anything else (red, rc 2, no lines, another head, the
    lock not scanned, lockfiles=0) returns None (no credit). Returns the crediting log's name."""
    n = newest.get(DEPADV_LABEL) if isinstance(newest, dict) else None
    if not n or n[0] != 0 or not isinstance(logs, dict): return None
    da = (logs.get(n[1]) or {}).get('da', {}).get(DEPADV_LABEL) or set()
    vs = [l for l in da if l.startswith('DEPADV verdict=')]
    if not vs: return None
    for v in vs:
        m = re.fullmatch(r'DEPADV verdict=PASS lockfiles=(\d+) new=0 head=([0-9a-f]{8}) base=[0-9a-f]{8}', v)
        if not m or int(m.group(1)) < 1 or m.group(2) != h8: return None
    if not any(re.fullmatch(r'DEPADV file=' + re.escape(lk) + r' head=\d+ base=\d+ new=0', l) for l in da): return None
    if any(re.fullmatch(r'DEPADV file=' + re.escape(lk) + r' head=\d+ base=\d+ new=[1-9]\d*', l) for l in da): return None
    return n[1]

# L9 13 Dec MAIN-POSTER (observer finding via XO, install-first): on a MAIN-base PR the build train's CI stand-in,
# ci-status-post.py (DART_RE :24 / RUST_RE :23; plan(): a green T:flutter-analyze / T:rustfmt train row at the head, else
# it posts nothing and the merge bar waits), enforces the Rust and Dart contexts itself and reads no one-off file. So a
# one-off may never drop those two CI-DISABLED reasons on a main PR: the signer would SIGN and the PR would then stall
# in the queue (#86374 8be4b5c3, refused 24 times). Every other CI reason, and every reason on any other base, goes
# through xo_go_apply exactly as before. Pure given apply_fn (fixture: stage-mainposter/test-mainposter.py).
MAIN_POSTER_CI = ('C: CI NONE (CI-DISABLED: Rust changed', 'C: CI NONE (CI-DISABLED: Dart changed')

def ci_disabled_go(base, cdn, apply_fn):
    """(reasons, notes): apply_fn (the one-off pass) on every CI-DISABLED reason except, on a main PR, the poster-enforced ones."""
    keep = [w for w in cdn if base == 'main' and w.startswith(MAIN_POSTER_CI)]
    rest, xg = apply_fn([w for w in cdn if w not in keep])
    return keep + rest, list(xg) + [f'MAIN-POSTER: kept "{w[:70]}": main\'s CI poster (ci-status-post.py) requires it; no one-off drops it' for w in keep]

def ci_disabled_decide(files, newest, logs, step_cmd_fn, has_manifest, gate_fn, lock_pair=None, h8=None):
    """Pure given its inputs. (need, notes) that REPLACE 'C: CI NONE' while CI-DISABLED is set. files None = unreadable."""
    if files is None: return ['C: CI NONE (CI-DISABLED: the PR\'s own changed files could not be read; fail closed)'], []
    need, notes = [], []
    if any(CI_IMDS_RE.search(f) for f in files):
        need.append('C: CI NONE (CI-DISABLED: an IMDS guard input changed; that test needs a CI runner, the train host cannot run it)')
    if any(CI_TOOLS_DESKTOP_RE.search(f) for f in files):
        need.append('C: CI NONE (CI-DISABLED: a tools-desktop app changed; its flutter test/build needs CI or a ruling)')
    for lk in sorted(f for f in files if CI_OTHER_LOCK_RE.search(f)):
        da_ = depadv_credit(lk, h8, newest, logs) if h8 else None
        if da_: notes.append(f'CI-DISABLED: {lk} (Dependency Review) credited by green {DEPADV_LABEL} ({da_}): new=0 at this head'); continue
        need.append(f'C: CI NONE (CI-DISABLED: {lk} changed (Dependency Review); no train advisory gate covers it, so it waits for CI or a ruling)')
    for lab, pat, what in (('T:rustfmt', CI_RUST_RE, 'Rust'), ('T:flutter-analyze', CI_DART_RE, 'Dart')):
        if not any(pat.search(f) for f in files): continue
        n = newest.get(lab) if isinstance(newest, dict) else None
        cmd = step_cmd_fn(n[1], lab) if n else None
        exact = cmd is not None and ci_pin_norm(cmd) == ci_pin_norm(CI_SUB_STEPS[lab])
        if n and n[0] == 0 and not exact and isinstance(logs, dict):   # PIN-ANY (L9 12 Dec, L6 #86315): the newest is green but not the pinned
            # command; an OLDER green step of the same label at this head that ran the pinned command credits it (both green,
            # same head). A red newest never reaches here, so a newer red still refuses.
            for f_, v_ in sorted(logs.items(), key=lambda kv: -kv[1].get('mtime', 0)):
                if (lab, 0) in (v_.get('steps') or []):
                    c_ = step_cmd_fn(f_, lab)
                    if c_ is not None and ci_pin_norm(c_) == ci_pin_norm(CI_SUB_STEPS[lab]): n = (0, f_) + tuple(n[2:]); exact = True; break
        if n and n[0] == 0 and exact: notes.append(f'CI-DISABLED: {what} changed; ci.yml\'s check credited by green {lab} ({n[1]})')
        elif n and n[0] == 0: need.append(f'C: CI NONE (CI-DISABLED: {what} changed; {lab} in {n[1]} is green but its command is not the pinned one: {CI_SUB_STEPS[lab]})')
        else: need.append(f'C: CI NONE (CI-DISABLED: {what} changed; needs a green {lab} step at this head: {CI_SUB_STEPS[lab]})' + (f' [newest {n[1]} rc={n[0]}]' if n else ''))
    for lk in sorted(f for f in files if os.path.basename(f) in ('Cargo.lock', 'pubspec.lock')):
        d = os.path.dirname(lk) or '.'
        if os.path.basename(lk) == 'Cargo.lock' and has_manifest(d) is False:
            if gate_fn(CI_LOCKONLY_GATE): notes.append(f'CI-DISABLED: {lk} (lock-only) credited by the green T:{gate_row_label(CI_LOCKONLY_GATE)} gate row')
            else: need.append(f'C: CI NONE (CI-DISABLED: {lk} changed (Dependency Review); needs a green T:{gate_row_label(CI_LOCKONLY_GATE)} gate row at this head)')
        elif os.path.basename(lk) == 'Cargo.lock':
            pr_ = lock_pair(lk) if lock_pair else None
            eo_, en_ = (cargo_lock_external(pr_[0]), cargo_lock_external(pr_[1])) if pr_ else (None, None)
            if eo_ is not None and en_ is not None and eo_ == en_:
                notes.append(f'CI-DISABLED: {lk} INTERNAL-ONLY (Dependency Review has nothing to judge): the PR\'s own lock diff leaves all {len(en_)} external [[package]] blocks (source + checksum) unchanged; only path/workspace crates move')
                continue
            ext_ = ('the lock could not be read at the merge-base or head' if eo_ is None or en_ is None else
                    f'external packages added {sorted(n for n, *_ in en_ - eo_)[:5]} removed {sorted(n for n, *_ in eo_ - en_)[:5]}')
            lab, lit = CI_DENY_STEP
            n = newest.get(lab) if (lk == 'backend/Cargo.lock' and isinstance(newest, dict)) else None
            cmd = step_cmd_fn(n[1], lab) if n else None
            if n and n[0] == 0 and cmd is not None and ' '.join(cmd.split()) == ' '.join(lit.split()):
                notes.append(f'CI-DISABLED: {lk} changes external packages ({ext_}); credited by green {lab} ({n[1]})')
            elif lk == 'backend/Cargo.lock' and h8 and depadv_credit(lk, h8, newest, logs):
                notes.append(f'CI-DISABLED: {lk} changes external packages ({ext_}); credited by green {DEPADV_LABEL} ({depadv_credit(lk, h8, newest, logs)}): new=0 at this head')
            elif lk == 'backend/Cargo.lock':
                need.append(f'C: CI NONE (CI-DISABLED: {lk} changed (Dependency Review): {ext_}; needs a green {lab} step at this head, repo-root cwd: {lit})' + (f' [newest {n[1]} rc={n[0]}{"" if n[0] or cmd is None else ", command not the pinned one"}]' if n else ''))
            elif h8 and depadv_credit(lk, h8, newest, logs):
                notes.append(f'CI-DISABLED: {lk} changes external packages ({ext_}); credited by green {DEPADV_LABEL} ({depadv_credit(lk, h8, newest, logs)}): new=0 at this head')
            else:
                need.append(f'C: CI NONE (CI-DISABLED: {lk} changed (Dependency Review): {ext_}; no train advisory gate covers this workspace, so it waits for CI or a ruling)')
        elif h8 and depadv_credit(lk, h8, newest, logs):
            notes.append(f'CI-DISABLED: {lk} (Dependency Review) credited by green {DEPADV_LABEL} ({depadv_credit(lk, h8, newest, logs)}): new=0 at this head')
        else:
            need.append(f'C: CI NONE (CI-DISABLED: {lk} changed (Dependency Review); no train advisory gate covers it, so it waits for CI or a ruling)')
    return need, notes

def docs_only(files):
    return bool(files) and all(DOCS_RE.match(f) for f in files)

# XO 3 Dec 02:5xZ (Captain: "get main merging again"): a PR whose every file is docs/**.md has nothing to compile, so a union
# is UNION-NOTHING and can never PASS (#85202, #84735, #84587, #84745, #84750 all stuck on it). Such a PR needs no TREE-EQ or
# union; every other docs bar stays (check-anchors, doc-links ok, a clean merge tree, CI, the arm). rr/automerge.sh mirrors it.
DOCS_MD_RE = re.compile(r'^docs/.+\.md$')
# XO GO 6 Dec 02:2xZ (DOCS-MD-ONLY widening; L5 #85857, L3 #85190/#85252): every docs-only path (DOCS_RE above: docs/, Documentation/,
# .claude/skills|rules .md, top-level .md) has nothing to compile, exactly as docs/**.md: union-check.sh files all of them under
# "nothing" (its `*.md|Documentation/*|docs/*` case) and writes PASS nothing-to-compile. So the D: bar no longer asks a docs-only
# head for TREE-EQ or a union PASS; every other docs bar stays (check-anchors, regenerate on verification .md, doc-links, a
# computable merge tree that is not the base's, CI, the arm). The merge loops are unchanged: rr/automerge.sh still merges only
# docs/**.md with no union and no_union_change() below still mirrors that; any other docs-only path takes the runner's union
# path, whose union-check row is PASS nothing-to-compile.
def docs_md_only(files):
    return docs_only(files)

ANCHORS_OK_LINE = 'OK: every resolvable anchor still points at what its sentence claims.'   # check-anchors.py :1215, the scan's last line

def anchors_row_ok(newest, logs):
    """XO 6 Dec (L2, #85344): check-anchors passing in a green gate row at THIS head counts for the docs bar, as the arm's
    check-anchors does. check-anchors prints no ok/PASS lines and its own summary ('FAILED : 0', the grandfathered
    'ambiguous path' count) trips the GATEEV-BAD pattern, so gate_evidence() can never count it; its exit code is its
    verdict (it exits 1 on any failed citation). Counts only: the newest T:check-anchors.py step rc 0, its GATEEV for
    Documentation/verification/check-anchors.py rc 0, the repo's own script (src=repo), no '  FAIL '/'  NO DATA ' line
    (sbad 0), its final line is the scan's own OK line (ANCHORS_OK_LINE; review M1), and at most one launcher line
    naming this step. Pure (fixture: test-signer-anchors-row.sh)."""
    n = newest.get('T:' + gate_row_label(ANCHORS_KEY)) if isinstance(newest, dict) else None
    if not n or n[0] != 0: return False
    ev = ((logs.get(n[1], {}) or {}).get('gateev', {}) or {}).get(ANCHORS_KEY)
    if not ev or ev.get('rc') != 0 or ev.get('src') != 'repo' or ev.get('sbad') != 0: return False
    # review M1 (XO 6 Dec): only the full scan counts. A run with arguments (e.g. --emit) keeps the same label and GATEEV,
    # prints no GATE-CMD and exits 0 without checking a citation; only the scan path ends with this exact line (:1215).
    fin = re.sub(r'\x1b\[[0-9;]*[A-Za-z]', '', ev.get('final') or '').replace('\r', '').strip()
    if fin != ANCHORS_OK_LINE: return False
    gc = ev.get('gcmd') or []
    return len(gc) <= 1 and (not gc or gc[0][:2] == ('T:' + gate_row_label(ANCHORS_KEY), ANCHORS_KEY))

def docs_reasons(files, arm_rows, doclinks, head_tree, merge_tree, union_st, anchors_row=False):
    """Pure (fixture-tested). arm_rows: {key: rc}; doclinks: the precheck-doclinks.sh line for this PR; union_st: union-status.sh output.
    anchors_row: anchors_row_ok() for this head (a green T:check-anchors.py gate row counts as the arm's check-anchors).
    Returns [] when the docs-only bar holds, else 'D:' reasons."""
    why = []
    # MB (Captain 08:3xZ via optimiser): check-anchors is no longer required here: premerge-sim runs it on the merge result at merge time
    if any(f.startswith('Documentation/verification/') and f.endswith('.md') for f in files) and arm_rows.get(REGEN_KEY) != 0:
        why.append(f'D: regenerate.sh --check not rc 0 at this head ({arm_rows.get(REGEN_KEY, "missing")})')
    if not re.search(r' (ok|skip \(no docs\))$', (doclinks or '').strip()): why.append(f'D: doc-links not ok ({(doclinks or "no line").strip()[:120]})')
    if not merge_tree: why.append('D: cannot compute the merge tree: refuse')
    # MB: no union on either branch since UNION-SKIP (main 08:10Z, int 08:24Z): merge-tree rc 0 is the bar, so no union PASS is asked
    return why

# A docs-only head has no test job by design: these two row reasons never apply to it (L9 audit 2 Dec: #83758, #84115).
# Every other reason (arm A:, CI C:, the docs D: bar) still applies.
DOCS_DROPS = ('R: no job log at this head', 'T: zero tests reported at this head')

def docs_drop(why):
    return [w for w in why if w not in DOCS_DROPS]

# XO 8 Dec 02:0xZ (#85962; Captain 6 Dec "re-test only what changed"): on the docs-only path (docs_path() below: every changed
# path, --no-renames, is on the strict DOCS_RE allowlist, so no .rs/.toml/.lock/.dart/.sh/.py or other code file) the arm's
# check-tests-lane step that did NOT RUN is credited as not needed, ONLY when docs_tl_block() finds (1) no row of the head's own
# scripts/check-tests-lane-readers.tsv (exact path, glob, or dir/** walking a folder) matching a changed path (observer 13:10 AEDT,
# delegated: the table is the fleet's list of backend tests that read files outside backend/), and (2) no changed path named by
# any file under backend/ or tools/ at the head (review HIGH-1, second guard: metrics_exposition_tests include_str!s
# docs/admin-manual/src/instrumentation/metrics.md). A matched row KEEPS the reason (no by-binary credit yet): the readers it
# names must run. Only that exact reason (NOT-RUN, this key); a red rc, a CB step, any other key and every D:/C:/G: reason
# still apply. Fixture: docs-tl/test-docs-tl.sh.
DOCS_TL_NOTRUN_RE = re.compile(r'A: arm bad scripts/check-tests-lane\.sh rc=NOT-RUN \([^()]*\)')

READERS_TSV = 'scripts/check-tests-lane-readers.tsv'

def _readers_match_one(pattern, path):
    import fnmatch
    if pattern.endswith('/**'):
        b_ = pattern[:-3]; return path == b_ or path.startswith(b_ + '/')
    return fnmatch.fnmatchcase(path, pattern)

def readers_glob_match(pattern, path):
    """Pure. The lane's own rule (scripts/check-tests-lane-readers.py glob_match): `dir/**` matches anything under dir and
    dir itself; any other pattern is fnmatchcase. L9 11 Dec (XO minute + observer YES, L2 4b770698 `tools/**,!tools/*.md`):
    a row path may be a comma list; a `!` pattern that matches takes the path back out, else any positive pattern matches.
    Without this the comma form matched NOTHING, and once on main (head AND base) a tools/**/*.rs-only PR got the
    NOTHING-TO-RUN credit without its reader test."""
    pats = pattern.split(',')
    if any(_readers_match_one(p[1:], path) for p in pats if p.startswith('!')): return False
    return any(_readers_match_one(p, path) for p in pats if not p.startswith('!'))

def docs_tl_block(G_, base_ref, H, sh_fn=None):
    """None when no path this head changes (vs its merge-base with base_ref, --no-renames) matches a row of
    check-tests-lane-readers.tsv AND none is named, by full path or file name, in any file of DOC_READER_SCOPE (the whole tree
    but docs/, Documentation/, .flutter-pub-cache/, *.md, .github/; L9 10 Dec, was backend/ and tools/ only) --
    both read at the HEAD and at base_ref (XO 02:2xZ MED-a: a reader the base added later counts); else the reason the
    credit is withheld. Fails closed: a merge-base, diff, table or grep it cannot read, or ANY exception (MED-b: a
    non-UTF-8 table must never crash the round), withholds."""
    try:
        return _docs_tl_block(G_, base_ref, H, sh_fn or sh)
    except Exception as e_:
        return f'docs-tl check raised {type(e_).__name__}: could not look'

def readers_table_rows(G_, ref, side, sh_fn):
    """(None, rows) or (reason, None). READERS_TSV at ref: each non-blank, non-# line is <glob>TAB<crate>TAB<binary|*>. A table
    it cannot read, a malformed line or no rows is a reason ('could not look'). Shared by DOCS-TL and the nothing-to-run guard."""
    rt_, tab = sh_fn(['git', '-C', G_, 'show', f'{ref}:{READERS_TSV}'])
    if rt_ != 0: return f'{READERS_TSV} could not be read at the {side}: could not look', None
    rows_ = []
    for n_, ln in enumerate(tab.splitlines(), 1):
        if not ln.strip() or ln.startswith('#'): continue
        cols = ln.split('\t')
        if len(cols) < 3 or not all(cols[:3]): return f'{READERS_TSV}:{n_} at the {side} is not <glob>TAB<crate>TAB<binary|*>: could not look', None
        rows_.append(cols[:3])
    if not rows_: return f'{READERS_TSV} has no rows at the {side}: could not look', None
    return None, rows_

# Observer 13:53 AEDT 8 Dec (delegated; not the Captain's words), via XO: a tests-lane "nothing to run" row (MAIN_NOTHING_FINAL or
# NOTHING_RE) is credited only when the head touches no backend scope AND no changed path (vs the merge-base, --no-renames) matches
# a READERS_TSV row at the head AND at the base: a row launched from a wrong base can end "nothing to run" on a head whose manual
# page or contract file a test outside backend/ reads. Any row that matches (a '*' binary or a '*' glob included), a table or diff
# it cannot read, or any exception withholds. gate_evidence reads ev['readers_block']; absent means not read and withholds.
NTR_READERS_UNREAD = 'the readers table was not read for this head'

def readers_ntr_block(G_, base_ref, mb_, H, sh_fn=None, lock_only=False):
    """None only when no path H changes vs mb_ (--no-renames) matches a READERS_TSV row at H and at base_ref; else the reason."""
    try:
        sh_fn = sh_fn or sh
        if not re.fullmatch(r'[0-9a-f]{40}', mb_ or ''): return 'merge-base could not be read'
        r2, fl = sh_fn(['git', '-C', G_, 'diff', '--name-only', '--no-renames', mb_, H]); fs = [x for x in fl.splitlines() if x.strip()]
        if r2 != 0 or not fs: return 'changed paths could not be read'
        for side, ref in (('head', H), ('base', base_ref)):
            e_, rows_ = readers_table_rows(G_, ref, side, sh_fn)
            if e_: return e_
            # L9 9 Dec (XO, #86108): for a lockfile-only change (lock_only_read) only rows whose glob names Cargo.lock itself count;
            # a directory-wide row (tools/**, deploy/**) is a source or doc reader, and a lockfile reader needs its own row
            if lock_only: rows_ = [r for r in rows_ if r[0].rsplit('/', 1)[-1] == 'Cargo.lock']
            hit_ = [(f, r) for f in fs for r in rows_ if readers_glob_match(r[0], f)]
            if hit_:
                rb = sorted({f'{r[1]}:{r[2]}' for _, r in hit_})
                return f'{len(hit_)} {READERS_TSV} match(es) at the {side}, e.g. {hit_[0][0]} -> {hit_[0][1][0]}; reader tests outside the lane scope must run: {" ".join(rb[:6])}'
        return None
    except Exception as e_:
        return f'readers guard raised {type(e_).__name__}: could not look'

# .89 L9 16 Dec I18N-EDGE (observer 08:55 AEDT 16 Dec, after #86034 left int red and #86957 left main red on i18n-chat-it; auto-one
# edge (j) places T:i18n-<dir>-<lang>): a head whose diff (vs its merge-base, --no-renames) touches <dir>/assets/i18n/*.json, for dir in
# chat and frontend, or scripts/i18n-seed-validate.py (both dirs), needs for each language in I18N_EDGE_LANGS a NEWEST step labelled
# T:i18n-<dir>-<lang> that is rc 0 and whose command runs i18n-seed-validate.py with --target <dir>/assets/i18n/<lang>.json and
# --lang <lang> (the validator exits 1 on any FAIL). A newest red step is a refuse with its log. Applied after the one-offs and
# XO-REQUIRE, so nothing drops it. Fails closed: an unreadable merge-base or diff, or any exception, is a T: reason. Off switch:
# /var/tmp/lane-nine/I18N-EDGE-OFF. Fixture: /var/tmp/lane-nine/stage-89i18n/test-i18n-edge.py.
I18N_EDGE_DIRS = ('chat', 'frontend')
I18N_EDGE_LANGS = ('de', 'it', 'sv')
I18N_EDGE_OFF = '/var/tmp/lane-nine/I18N-EDGE-OFF'

def i18n_edge_dirs(paths):
    """The app dirs whose translation check a set of changed paths needs."""
    out = set()
    for f in paths:
        if f == 'scripts/i18n-seed-validate.py': out.update(I18N_EDGE_DIRS); continue
        m_ = re.fullmatch(r'(chat|frontend)/assets/i18n/[^/]+\.json', f)
        if m_: out.add(m_.group(1))
    return sorted(out)

def i18n_edge_t(G_, base_ref, H, newest, sh_fn=None, cmd_fn=None, off_path=None):
    """([why], [info]). Pure given sh_fn (git) and cmd_fn (step command of (log, label))."""
    try:
        if os.path.exists(off_path or I18N_EDGE_OFF): return [], ['I18N-EDGE: off (I18N-EDGE-OFF present)']
        sh_fn = sh_fn or sh; cmd_fn = cmd_fn or step_cmd
        r1, mb_ = sh_fn(['git', '-C', G_, 'merge-base', base_ref, H]); mb_ = (mb_ or '').strip()
        if r1 != 0 or not re.fullmatch(r'[0-9a-f]{40}', mb_): return ['T: I18N-EDGE: the merge-base could not be read: could not look'], []
        r2, fl = sh_fn(['git', '-C', G_, 'diff', '--name-only', '--no-renames', mb_, H])
        if r2 != 0: return ['T: I18N-EDGE: the changed paths could not be read: could not look'], []
        dirs = i18n_edge_dirs([x for x in (fl or '').splitlines() if x.strip()])
        why_, info_ = [], []
        for d_ in dirs:
            for lg in I18N_EDGE_LANGS:
                lab = f'T:i18n-{d_}-{lg}'
                v_ = (newest or {}).get(lab)
                if not v_:
                    why_.append(f'T: I18N-EDGE: {d_}/assets/i18n changed; no {lab} step at this head (auto-one edge (j); python3 scripts/i18n-seed-validate.py --en {d_}/assets/i18n/en.json --target {d_}/assets/i18n/{lg}.json --lang {lg})'); continue
                rc_, g = v_[0], v_[1]
                if rc_ != 0: why_.append(f'T: I18N-EDGE: {lab} is red at this head: rc={rc_} ({g})'); continue
                cmd = cmd_fn(g, lab) or ''
                ok_cmd = ('i18n-seed-validate.py' in cmd and f'--target {d_}/assets/i18n/{lg}.json' in cmd
                          and re.search(rf'--lang {lg}(\s|$|\))', cmd) is not None)
                if not ok_cmd: why_.append(f'T: I18N-EDGE: {lab} ({g}) does not run i18n-seed-validate.py on {d_}/assets/i18n/{lg}.json --lang {lg}: not credited'); continue
                info_.append(f'I18N-EDGE: {lab} green at this head ({g})')
        return why_, info_
    except Exception as e_:
        return [f'T: I18N-EDGE: the check raised {type(e_).__name__}: could not look'], []

# .78 L9 15 Dec READERS-OWN-T (XO ruling (ii), 15 Dec, after #86034 left int red on sampleci-agent chat_tools_drift:137; the
# Captain's per-change rule): the A-TL-NOT-REQUIRED credit (no whole-crate tests-lane run per change, 12 Dec) left the readers
# table unread for every code PR, so a chat-only change signed without the Rust tests that read the chat's own files. When that
# credit is taken, each path the head changes (vs its merge-base with the base, --no-renames) that matches a READERS_TSV row at
# the head OR at the base whose (crate, binary) is in the light set (READERS_LIGHT_FILE, L9 22 Dec; was six binaries that need no database and no
# sample_project-api build) needs, at this head, a green NEWEST step whose command runs that binary (cargo --test <binary>, or a
# nextest -E unit of it, crate checked, with >= 1 test run) that is not vacuous, and no newest red step that runs it. Other rows
# (doc-links tests, sample_project-api builds, '*' rows) are not required (XO (ii): speed). Fails closed: an unreadable table, diff
# or merge-base, or any exception, is a T: reason. Fixture: /var/tmp/lane-nine/stage-78/test-readers-own-t.sh.
# L9 22 Dec READERS-LIGHT (observer YES 17:12 AEDT 22 Dec 2026 via XO; the optimiser LIGHT variant): the six-binary set is
# replaced by the ONE light list READERS_LIGHT_FILE, which rr/readers-place.py (auto-one step (g)) reads too. A row is required
# when its binary is not '*', its crate is not heavy and (crate, binary) is not excluded. A required binary with no test target
# at the head is its own reason (fix the row). Fails closed: an unreadable or malformed list, or one with no heavy crate, is a
# T: reason, never "everything light". Fixture: /var/tmp/lane-nine/stage-rlight/test-readers-light.sh.
READERS_LIGHT_FILE = '/var/tmp/lane-nine/readers-light.tsv'

def readers_light_load(text, name='readers-light.tsv'):
    """Pure. (None, heavy, excluded) or (reason, None, None). rr/readers-place.py load_light is the same rule (the fixture checks)."""
    heavy, excl = set(), {}
    for n_, ln in enumerate(text.splitlines(), 1):
        if not ln.strip() or ln.startswith('#'): continue
        c = ln.split('\t')
        if c[0] == 'heavy' and len(c) == 2 and c[1].strip(): heavy.add(c[1].strip())
        elif c[0] == 'exclude' and len(c) == 4 and all(x.strip() for x in c[1:]): excl[(c[1].strip(), c[2].strip())] = c[3].strip()
        else: return f'{name}:{n_} is not heavy<TAB>crate or exclude<TAB>crate<TAB>binary<TAB>why', None, None
    if not heavy: return f'{name} names no heavy crate', None, None
    return None, frozenset(heavy), excl

def readers_light_in(crate, binary, heavy, excl):
    """Pure. Whether a (crate, binary) row of READERS_TSV is in the per-PR reader set."""
    return binary != '*' and crate not in heavy and (crate, binary) not in excl

def readers_has_target(G_, H, crate, binary, sh_fn):
    """Whether crate has a test target named binary at H: tests/<binary>.rs, tests/<binary>/main.rs, or a [[test]] name."""
    base = f'backend/crates/{crate}'
    for p in (f'{base}/tests/{binary}.rs', f'{base}/tests/{binary}/main.rs'):
        r_, _o = sh_fn(['git', '-C', G_, 'cat-file', '-e', f'{H}:{p}'])
        if r_ == 0: return True
    r_, toml = sh_fn(['git', '-C', G_, 'show', f'{H}:{base}/Cargo.toml'])
    return r_ == 0 and re.search(r'^name\s*=\s*"' + re.escape(binary) + r'"', toml or '', re.M) is not None

def readers_own_t(G_, base_ref, H, newest, logs, sh_fn=None, cmd_fn=None):
    """([why], [info]). Pure given sh_fn (git) and cmd_fn (step command of (log, label))."""
    try:
        sh_fn = sh_fn or sh; cmd_fn = cmd_fn or step_cmd
        r1, mb_ = sh_fn(['git', '-C', G_, 'merge-base', base_ref, H]); mb_ = (mb_ or '').strip()
        if r1 != 0 or not re.fullmatch(r'[0-9a-f]{40}', mb_): return ['T: READERS-OWN-T: the merge-base could not be read: could not look'], []
        r2, fl = sh_fn(['git', '-C', G_, 'diff', '--name-only', '--no-renames', mb_, H]); fs = [x for x in (fl or '').splitlines() if x.strip()]
        if r2 != 0 or not fs: return ['T: READERS-OWN-T: the changed paths could not be read: could not look'], []
        try: _lt = open(READERS_LIGHT_FILE, encoding='utf-8').read()
        except OSError as e_: return [f'T: READERS-OWN-T: {READERS_LIGHT_FILE} unreadable ({type(e_).__name__}): could not look'], []
        e_l, heavy_, excl_ = readers_light_load(_lt, READERS_LIGHT_FILE)
        if e_l: return [f'T: READERS-OWN-T: {e_l}: could not look'], []
        need = {}
        for side, ref in (('head', H), ('base', base_ref)):
            e_, rows_ = readers_table_rows(G_, ref, side, sh_fn)
            if e_: return [f'T: READERS-OWN-T: {e_}'], []
            for f in fs:
                for g_, c_, b_ in rows_:
                    if readers_light_in(c_, b_, heavy_, excl_) and readers_glob_match(g_, f): need.setdefault((c_, b_), f)
        why_, info_ = [], []
        for (c_, b_), f in sorted(need.items()):
            if not readers_has_target(G_, H, c_, b_, sh_fn):
                why_.append(f'T: READERS-OWN-T: {f} changed; {READERS_TSV} names {c_}:{b_}, which has no test target at this head: fix the row (auto-one places a READER-ERROR step)')
                continue
            green, red = [], []
            for labnode_b, v_ in sorted((newest or {}).items()):
                try:
                    rc2_, g = v_[0], v_[1]
                    cmd = cmd_fn(g, labnode_b)
                    if not cmd: continue
                    _n, _m, targets = named_tests(cmd)
                    runs = b_ in (targets or ())
                    if not runs:
                        nxn, _u = nx_credit(b_, c_, cmd, (((logs or {}).get(g) or {}).get('ub') or {}).get(labnode_b))
                        runs = bool(nxn)
                    if not runs: continue
                    if rc2_ != 0: red.append(f'{labnode_b} rc={rc2_} ({g})'); continue
                    if vacuous(cmd, (((logs or {}).get(g) or {}).get('tc') or {}).get(labnode_b)): continue
                    green.append(f'{labnode_b} ({g})')
                except Exception: continue
            if red:
                why_.append(f'T: READERS-OWN-T: {f} changed; its reader {c_}:{b_} is red at this head: {red[0]}')
            elif not green:
                why_.append(f'T: READERS-OWN-T: {f} changed; its reader {c_}:{b_} ({READERS_TSV}) has no green step at this head: needs cargo test -p {c_} --test {b_} (with the --features its #![cfg] names; rr/readers-place.py places it)')
            else:
                info_.append(f'READERS-OWN-T: {f} changed; reader {c_}:{b_} green at this head: {green[0]}')
        return why_, info_
    except Exception as e_:
        return [f'T: READERS-OWN-T: the readers check raised {type(e_).__name__}: could not look'], []

def _docs_tl_block(G_, base_ref, H, sh_fn):
    r1, mb_ = sh_fn(['git', '-C', G_, 'merge-base', base_ref, H]); mb_ = mb_.strip()
    if r1 != 0 or not re.fullmatch(r'[0-9a-f]{40}', mb_): return 'merge-base could not be read'
    r2, fl = sh_fn(['git', '-C', G_, 'diff', '--name-only', '--no-renames', mb_, H]); fs = [x for x in fl.splitlines() if x.strip()]
    if r2 != 0 or not fs: return 'changed paths could not be read'
    pats = sorted({x for x in set(fs) | {os.path.basename(f) for f in fs} if x})
    for side, ref in (('head', H), ('base', base_ref)):
        e_, rows_ = readers_table_rows(G_, ref, side, sh_fn)
        if e_: return e_
        hit_ = [(f, r) for f in fs for r in rows_ if readers_glob_match(r[0], f)]
        if hit_:
            rb = sorted({f'{r[1]}:{r[2]}' for _, r in hit_})
            return f'{len(hit_)} {READERS_TSV} match(es) at the {side}, e.g. {hit_[0][0]} -> {hit_[0][1][0]} ({hit_[0][1][1]} {hit_[0][1][2]}); the readers must run: {" ".join(rb[:6])}'
        r3, hits = sh_fn(['git', '-C', G_, 'grep', '-l', '-F', '-f', '/dev/stdin', ref, '--'] + DOC_READER_SCOPE, inp='\n'.join(pats) + '\n')   # L9 10 Dec (XO): the whole tree, as docs_readers_needed
        if r3 == 0:
            hl = [h.split(':', 1)[-1] for h in hits.splitlines() if h.strip()]
            return f'a changed doc is named by {len(hl)} file(s) outside the docs at the {side}, e.g. {hl[0] if hl else "?"}: a test may read it'
        if r3 != 1: return f'git grep could not look at the {side} (rc={r3})'
    return None

def docs_tl_drop(why):
    hit = [w for w in why if DOCS_TL_NOTRUN_RE.fullmatch(w)]
    return [w for w in why if w not in hit], [f'A-DOCS-NOT-NEEDED: {w[3:]} (docs-only head: no code file, check-tests-lane has nothing to run; XO 8 Dec)' for w in hit]

# L9 10 Dec (XO + observer YES, Captain's "why don't docs-only PRs merge"; staged): BY-BINARY credit for a docs-only head. When
# every changed path matches rr/docs-at-once.ere (the pinned DOCS_AT_ONCE_PIN) and docs_tl_block() kept the tests-lane NOT-RUN
# reason because a test reads a changed doc, the whole lane is replaced by EXACTLY the reader tests: each <crate> <binary> row of
# check-tests-lane-readers.tsv (head and base) that matches a changed path, plus each tests/<t>.rs (or tests/<t>/main.rs) of a
# backend crate that names a changed doc. Fails closed (the lane reason stays): a '*' reader row, a doc named in any other file
# (src/, build.rs, tools/, a tests/ helper module) on a line that LOADS it (include_str!/include_bytes!/fs read), a table, diff or
# grep it cannot read, a path outside the pin, or any exception. A plain mention elsewhere (a link or a path in text) is not a
# reader: the in-product link readers cover it. Any non-Rust file (script, Dart, YAML, JSON...) naming a changed doc keeps the lane. Every other reason (the docs D: bar, every other arm entry: book build, customer
# scrub, links, lint; CI) is untouched, so a red docs gate still refuses.
DOC_LOAD_RE = re.compile(r'include_(?:str|bytes)!|read_to_string|fs::read|File::open|read_dir|tokio::fs')
_READER_TEST_RE = re.compile(r'(?:backend|keyservice)/crates/([^/]+)/tests/(?:([^/]+)\.rs|([^/]+)/main\.rs)$')
# the whole tree is searched (a keyservice test include_str!s docs/admin-manual/src/SUMMARY.md: main 3bc51625), except the docs
# themselves, vendored pub caches, markdown, and CI workflows (CI is its own required reason)
_COMMENT_LINE_RE = re.compile(r'\s*(?:#|//|/\*|\*|<!--|;|--\s)')   # a whole-line comment in a non-Rust file (shell, Python, YAML, Dart, JS, HTML, SQL)
DOC_READER_SCOPE = ['.', ':(exclude)docs/', ':(exclude)Documentation/', ':(exclude).flutter-pub-cache/', ':(exclude)*.md', ':(exclude).github/']
# L9 10 Dec (XO MAJOR "the Captain's docs order is broken", observer ruling (a)+(b), delegated; not the Captain's words, via XO):
# (a) readers.tsv:47 (docs/** -> pr_2026_11_21_in_product_doc_links_tests) and :48 (docs/admin-manual/src/** ->
#     pr_2026_11_21_preflight_doc_links_tests) are COVERED on a docs-only head when the pinned Python copy of the in-product
#     test (INPROD_PY, proven by a differential against the Rust test on main plus a mutant in each book) PASSES on the merge
#     tree of the PR's base and the head. :48's other two tests read route, deploy/ and tools/ sources only, which a docs-only
#     head cannot change; its /admin-docs/ page check is a subset of the in-product check. Any other result (FAIL, a pin
#     mismatch, an error) covers nothing: those two reader binaries must run, as before. inprod_gate() never raises.
# (b) a non-Rust file naming a changed doc: a data file (READER_DATA_EXTS: YAML, tsv, JSON...) or a whole-line comment is a
#     plain mention and needs nothing (the tests lane runs only cargo tests, so it could not serve it); a script
#     (READER_CHECK_EXTS) is a check that may read the doc and keeps ITS OWN gate requirement: a green gate row at the head for
#     rr/script-serves.txt's gate for it, else for the script itself (arm_notrun_covered). Any other non-Rust file refuses
#     (the lane reason stays), as before.
INPROD_PY = os.environ.get('L9_INPROD_PY', '/var/tmp/lane-nine/docsgate/inprod_doclinks.py')
INPROD_PY_SHA256 = os.environ.get('L9_INPROD_PY_SHA256', 'PIN-NOT-SET')
INPROD_COVERED = frozenset({('docs/**', 'sample_project-api', 'pr_2026_11_21_in_product_doc_links_tests'),
                            ('docs/admin-manual/src/**', 'sample_project-api', 'pr_2026_11_21_preflight_doc_links_tests')})
INPROD_FINAL_RE = re.compile(r'INPROD links=([0-9]+) distinct=([0-9]+) broken=([0-9]+) problems=([0-9]+) verdict=(PASS|FAIL)')
READER_DATA_EXTS = ('.yml', '.yaml', '.tsv', '.json', '.toml', '.txt', '.csv', '.out', '.log')   # data and run logs: a plain mention
READER_CHECK_EXTS = ('.sh', '.bash', '.py')

def inprod_gate(G_, base_ref, H, sh_fn=None, py=None, pin=None):
    """(True, line) only when the pinned INPROD_PY passes (rc 0, verdict=PASS, broken=0, problems=0, links >= 1) on the tree
    git merge-tree --write-tree base_ref H; (False, line) when it reports FAIL (rc 1); (None, why) when it could not look.
    Objects go to a private object dir (the shared clone gets none). Never raises."""
    import hashlib, shlex, shutil, tempfile
    sh_fn = sh_fn or sh; py = py or INPROD_PY; pin = pin or INPROD_PY_SHA256
    tmp = None
    try:
        try: dig = hashlib.sha256(open(py, 'rb').read()).hexdigest()
        except OSError: return None, f'{py} not readable'
        if dig != pin: return None, f'{os.path.basename(py)} sha256 {dig[:12]} is not the pinned {str(pin)[:12]}'
        rc0, gd = sh_fn(['git', '-C', G_, 'rev-parse', '--path-format=absolute', '--git-common-dir']); gd = gd.strip()
        if rc0 != 0 or not gd: return None, 'git dir could not be read'
        tmp = tempfile.mkdtemp(prefix='l9-inprod-', dir='/var/tmp/lane-nine')
        os.makedirs(f'{tmp}/obj/info'); os.makedirs(f'{tmp}/tree')
        env_ = f'GIT_OBJECT_DIRECTORY={shlex.quote(tmp + "/obj")} GIT_ALTERNATE_OBJECT_DIRECTORIES={shlex.quote(gd + "/objects")}'
        r1, mt = sh_fn(f'{env_} git -C {shlex.quote(G_)} merge-tree --write-tree {shlex.quote(base_ref)} {shlex.quote(H)}')
        mt = (mt.splitlines() or [''])[0].strip()
        if r1 != 0 or not re.fullmatch(r'[0-9a-f]{40}', mt): return None, f'merge tree could not be written (rc={r1})'
        r2, _ = sh_fn(f'set -o pipefail; {env_} git -C {shlex.quote(G_)} archive {mt} | tar -x -C {shlex.quote(tmp + "/tree")}', t=300)
        if r2 != 0: return None, f'merge tree {mt[:8]} could not be extracted (rc={r2})'
        r3, out = sh_fn(['python3', '-I', py, '--root', f'{tmp}/tree'], t=300)
        fin = next((l for l in reversed(out.splitlines()) if l.startswith('INPROD ')), '')
        m = INPROD_FINAL_RE.fullmatch(fin.strip())
        if r3 == 0 and m and m.group(5) == 'PASS' and m.group(3) == '0' and m.group(4) == '0' and int(m.group(1)) >= 1:
            return True, f'{fin.strip()} on merge tree {mt[:8]}'
        if r3 == 1 and m and m.group(5) == 'FAIL': return False, f'{fin.strip()} on merge tree {mt[:8]}'
        return None, f'rc={r3}, final line not understood: {fin.strip()[:120] or "none"}'
    except Exception as e_:
        return None, f'inprod gate raised {type(e_).__name__}: could not look'
    finally:
        if tmp: shutil.rmtree(tmp, ignore_errors=True)

def _script_serves():
    try: return dict(l.split()[:2] for l in open(RR + '/script-serves.txt') if len(l.split()) >= 2 and not l.startswith('#'))
    except OSError: return {}

def docs_readers_needed(G_, base_ref, H, sh_fn=None, covered=frozenset()):
    """(None, {(crate, binary)} | {('GATE', <script>)}, note) when the readers of this docs-only head's changed paths are all
    named test binaries or script gates; else (reason, None, ''). covered: READERS_TSV rows (glob, crate, binary) another
    check has already answered (INPROD_COVERED when inprod_gate() passed). Read-only git; never raises."""
    try:
        sh_fn = sh_fn or sh
        pin = docs_at_once_re()
        if pin is None: return f'{DOCS_AT_ONCE_ERE} missing or not the pinned pattern', None, ''
        r1, mb_ = sh_fn(['git', '-C', G_, 'merge-base', base_ref, H]); mb_ = mb_.strip()
        if r1 != 0 or not re.fullmatch(r'[0-9a-f]{40}', mb_): return 'merge-base could not be read', None, ''
        r2, fl = sh_fn(['git', '-C', G_, 'diff', '--name-only', '--no-renames', mb_, H]); fs = [x for x in fl.splitlines() if x.strip()]
        if r2 != 0 or not fs: return 'changed paths could not be read', None, ''
        other = next((f for f in fs if not pin.match(f)), None)
        if other: return f'{other} is outside the docs-at-once pattern', None, ''
        pats = sorted({x for x in set(fs) | {os.path.basename(f) for f in fs} if x})
        need, mentions = set(), set()
        for side, ref in (('head', H), ('base', base_ref)):
            e_, rows_ = readers_table_rows(G_, ref, side, sh_fn)
            if e_: return e_, None, ''
            for f in fs:
                for r in rows_:
                    if tuple(r[:3]) in covered: continue   # (a) answered by inprod_gate on this head's merge tree
                    if readers_glob_match(r[0], f):
                        if r[2] == '*': return f'{READERS_TSV} row {r[0]} -> {r[1]} * at the {side}: every test of the crate reads it', None, ''
                        need.add((r[1], r[2]))
            r3, hits = sh_fn(['git', '-C', G_, 'grep', '-n', '-F', '-f', '/dev/stdin', ref, '--'] + DOC_READER_SCOPE, inp='\n'.join(pats) + '\n')
            if r3 not in (0, 1): return f'git grep could not look at the {side} (rc={r3})', None, ''
            for h in (hits.splitlines() if r3 == 0 else []):
                parts = h.split(':', 3)
                if len(parts) < 4: return f'git grep line not understood at the {side}: could not look', None, ''
                path, text = parts[1], parts[3]
                m = _READER_TEST_RE.match(path)
                if m: need.add((m.group(1), m.group(2) or m.group(3))); continue
                if path == READERS_TSV: continue   # the table itself: its rows are read above
                if not path.endswith('.rs') and _COMMENT_LINE_RE.match(text): mentions.add(path); continue   # a comment cannot read a file
                if not path.endswith('.rs') and path.endswith(READER_DATA_EXTS): mentions.add(path); continue   # (b) a plain mention in data
                if not path.endswith('.rs') and path.endswith(READER_CHECK_EXTS): need.add(('GATE', path)); continue   # (b) a check keeps its gate
                if not path.endswith('.rs'): return f'{path} names a changed doc at the {side} ({text.strip()[:80]}): not Rust, so a read cannot be told from a mention', None, ''
                if DOC_LOAD_RE.search(text): return f'{path} loads a changed doc at the {side} ({text.strip()[:80]}): its crate must build and test', None, ''
                mentions.add(path)
        return None, need, f'{len(need)} reader binary(ies); {len(mentions)} file(s) only mention a changed doc'
    except Exception as e_:
        return f'docs readers check raised {type(e_).__name__}: could not look', None, ''

def docs_reader_credit(need, newest, logs, cmd_fn=None):
    """Pure but for cmd_fn (default step_cmd). (missing, credited): each (crate, binary) needs a GREEN newest step at this head
    whose command runs `cargo test`/nextest for that crate (-p/--package <crate>) naming --test <binary>, and that step's count
    for tests/<binary>.rs (or tests/<binary>/main.rs) is >= 1; a step naming only that one target may use its total instead."""
    import fnmatch
    cmd_fn = cmd_fn or step_cmd
    missing, credited = [], []
    serves = None
    for crate, binary in sorted(need):
        ok_ = None
        if crate == 'GATE':   # (b) a script naming a changed doc: its own gate (rr/script-serves.txt's, else itself), green at the head
            if serves is None: serves = _script_serves()
            g_ = serves.get(binary, binary)
            if arm_notrun_covered(g_, newest, logs): credited.append(f'{binary}: gate row T:{gate_row_label(g_)} green')
            else: missing.append(f'gate row T:{gate_row_label(g_)} ({binary} names a changed doc)')
            continue
        for lab, (rc, f, _) in sorted(newest.items() if isinstance(newest, dict) else []):   # L9 9 Dec: rows_verdict returns 0 with no job log (#86136 crashed the dry read)
            if rc != 0: continue
            try: cmd = cmd_fn(f, lab) or ''
            except Exception: cmd = ''
            if not re.search(rf'(?:^|\s)(?:-p|--package)(?:\s+|=){re.escape(crate)}(?:\s|$)', cmd): continue
            _, _, targets = named_tests(cmd)
            if binary not in targets:
                nxn, nxu = nx_credit(binary, crate, cmd, (logs.get(f, {}).get('ub') or {}).get(lab))   # L9 14 Dec NXNAMED: an -E step
                if nxn >= 1: ok_ = f'{lab} in {os.path.basename(f)} ran {nxn} (nextest -E {nxu[0]} {nxu[1]})'; break
                continue
            tc = logs.get(f, {}).get('tc', {}).get(lab) or {}
            keys = tc.get('keys') or {}
            kn = [k for k in keys if fnmatch.fnmatch(k, f'tests/{binary}.rs') or fnmatch.fnmatch(k, f'tests/{binary}/main.rs')]
            n = sum(keys[k] for k in kn) if kn else (tc.get('tot', 0) if targets == {binary} else 0)
            if n >= 1: ok_ = f'{lab} in {os.path.basename(f)} ran {n}'; break
        if ok_: credited.append(f'{crate} --test {binary}: {ok_}')
        else: missing.append(f'{crate} --test {binary}')
    return missing, credited


def docs_readers_decide(why, blk_, daw_, G_, base_ref, H, newest, logs, needed_fn=None, credit_fn=None, covered=frozenset()):
    """main()'s docs branch once docs_tl_block() kept the lane reason and docs-at-once declined. Returns (why, ignored lines).
    Only the exact tests-lane NOT-RUN reason is touched: dropped when every reader binary is green at this head (none mapped
    = no reader row needed), REPLACED by an 'A: docs readers' refusal naming the missing binaries otherwise, and kept as it is
    when docs_readers_needed() declines (a mixed head, a '*' row, a loader line, anything it cannot read)."""
    rr_, need_, rnote_ = ((needed_fn or docs_readers_needed)(G_, base_ref, H, covered=covered) if covered
                          else (needed_fn or docs_readers_needed)(G_, base_ref, H))
    if rr_ is not None:
        return why, [f'A-DOCS-TL-KEPT: check-tests-lane NOT-RUN still needs its row: {blk_} (docs-at-once: {daw_}; readers: {rr_})']
    miss_, okn_ = (credit_fn or docs_reader_credit)(need_, newest, logs)
    if not miss_:
        why2, tln_ = docs_tl_drop(why)
        return why2, [f'A-DOCS-READERS: {w[len("A-DOCS-NOT-NEEDED: "):]} -- replaced by its reader tests, green at this head: {"; ".join(okn_) or "none mapped"} ({rnote_}); every docs gate still applies' for w in tln_]
    if not any(DOCS_TL_NOTRUN_RE.fullmatch(w) for w in why): return why, []
    return ([w for w in why if not DOCS_TL_NOTRUN_RE.fullmatch(w)] + [f'A: docs readers: docs-only head, the tests lane is replaced by its reader tests; not green at this head: {", ".join(miss_)}'],
            [f'A-DOCS-READERS-NEEDED: {"; ".join(miss_)} ({rnote_}; credited: {"; ".join(okn_) or "none"})'])

# Captain order 9 Dec ~03:30Z ("nothing to test PR's should be found and merged straight away"); observer rulings 03:40Z and
# 14:54 AEDT 9 Dec (delegated; not the Captain's words), via XO: a change whose every path is under docs/ or Documentation/
# signs with no rows ONLY when it removes nothing a product link can point at. ONE definition for the launcher and the signer:
# the pattern is rr/docs-at-once.ere and the link check is link_safe() in L6's rr/docs_no_rows.py, imported here, run on this
# head's diff against its merge-base with the PR's base. The signer accepts the file only when it is EXACTLY the pinned
# DOCS_AT_ONCE_PIN (a strict subset of DOCS_RE: docs_at_once_selftest), so a widened file signs nothing at once until the
# signer is changed. Fails closed: a missing/other file, an import, merge-base or diff failure, a non-matching path, or a
# link_safe "no" keeps today's path (the tests-lane reason stands and its rows launch). DOCLINKS (docs_path) stays the doc check.
DOCS_AT_ONCE_ERE = os.environ.get('L9_DOCS_AT_ONCE_ERE', RR + '/docs-at-once.ere')
DOCS_AT_ONCE_MOD = os.environ.get('L9_DOCS_NO_ROWS', RR + '/docs_no_rows.py')
DOCS_AT_ONCE_PIN = r'^(docs/.+\.(md|png|svg|jpg)|Documentation/.+\.(md|html|png|svg|jpg|css))$'

def docs_at_once_re():
    """The pinned pattern when rr/docs-at-once.ere holds exactly it (one line, trailing newline optional); else None."""
    try:
        s = open(DOCS_AT_ONCE_ERE).read()
    except Exception:
        return None
    return re.compile(DOCS_AT_ONCE_PIN) if s.rstrip('\n') == DOCS_AT_ONCE_PIN and '\n' not in s.rstrip('\n') else None

def docs_at_once_selftest():
    """Strict subset of DOCS_RE (observer 03:40Z): every probe the pin matches, DOCS_RE matches; and DOCS_RE matches some the pin
    does not. Returns a list of failures (empty = pass)."""
    pin = re.compile(DOCS_AT_ONCE_PIN); bad = []
    yes = ['docs/a.md', 'docs/x/y/z.png', 'docs/a.svg', 'docs/a.jpg', 'Documentation/a.md', 'Documentation/v/x.html',
           'Documentation/s.css', 'Documentation/i.png']
    no_ = ['README.md', 'CLAUDE.md', '.claude/skills/a/SKILL.md', '.claude/rules/r.md', 'docs/a.sh', 'docs/a.md.bak', 'docs/.md',
           'backend/docs/a.md', 'docs/a.html', 'docs/a.css', 'Documentation/a.py', 'xdocs/a.md', 'docs', 'Documentation/']
    for f in yes:
        if not pin.match(f): bad.append(f'pin misses {f}')
        if not DOCS_RE.match(f): bad.append(f'not a subset: {f}')
    for f in no_:
        if pin.match(f): bad.append(f'pin matches {f}')
    if not any(DOCS_RE.match(f) and not pin.match(f) for f in no_): bad.append('not strict: DOCS_RE matches no probe the pin refuses')
    return bad

def docs_at_once(G_, base_ref, H, sh_fn=None, link_safe_fn=None):
    """(True, note) when this head signs with no rows; else (False, why). Never raises."""
    try:
        sh_fn = sh_fn or sh
        if docs_at_once_selftest(): return False, 'docs-at-once self-test failed'
        pin = docs_at_once_re()
        if pin is None: return False, f'{DOCS_AT_ONCE_ERE} missing or not the pinned pattern'
        r1, mb_ = sh_fn(['git', '-C', G_, 'merge-base', base_ref, H]); mb_ = mb_.strip()
        if r1 != 0 or not re.fullmatch(r'[0-9a-f]{40}', mb_): return False, 'merge-base could not be read'
        r2, fl = sh_fn(['git', '-C', G_, 'diff', '--name-only', '--no-renames', mb_, H]); fs = [x for x in fl.splitlines() if x.strip()]
        if r2 != 0 or not fs: return False, 'changed paths could not be read'
        other = next((f for f in fs if not pin.match(f)), None)
        if other: return False, f'{other} is outside docs/ and Documentation/ (md/png/svg/jpg; html/css)'
        if link_safe_fn is None:
            import importlib.machinery as _ilm
            ld_ = _ilm.SourceFileLoader('docs_no_rows', DOCS_AT_ONCE_MOD); mod_ = _ilu.module_from_spec(_ilu.spec_from_loader('docs_no_rows', ld_)); ld_.exec_module(mod_)
            link_safe_fn = mod_.link_safe
        ok_, lwhy = link_safe_fn(mb_, H, repo=G_, base_ref=base_ref)   # (f) greps the head AND the PR's base tip (MED-a, as _docs_tl_block)
        if ok_ is not True: return False, f'not link-safe: {lwhy}'
        return True, f'{len(fs)} file(s) under docs/ or Documentation/, {lwhy}'
    except Exception as e_:
        return False, f'docs-at-once check raised {type(e_).__name__}: could not look'

def docs_path(G, base_ref, H, p, rows, doclinks_cmd=None, union_status_cmd=None, anchors_row=False):
    """Returns (is_docs_only, D-reasons, receipt note). The merge tree is git merge-tree <base_ref> <H> of THIS head, and the
    union status is read for THAT tree only (XO 2 Dec MAJOR: two PRs must never read one another's status). Commands are
    injectable for the fixture (test-signer-docs-tree.sh)."""
    dl_cmd = doclinks_cmd or ['bash', '/var/tmp/example-lane/rr/precheck-doclinks.sh']
    us_cmd = union_status_cmd or ['bash', '/var/tmp/lane-nine/union-status.sh']
    mbr, dmb = sh(['git', '-C', G, 'merge-base', base_ref, H]); dmb = dmb.strip()
    if mbr != 0 or not re.fullmatch(r'[0-9a-f]{40}', dmb): return False, [], ''
    # review H1 (DOCS-MD-ONLY widening, 6 Dec): --no-renames, so a file renamed INTO a docs path also lists its old (deleted) name
    # and a code deletion cannot pass as docs-only (plain --name-only reports a rename's new name only).
    _, dfl = sh(['git', '-C', G, 'diff', '--name-only', '--no-renames', dmb, H]); dfiles = [x for x in dfl.splitlines() if x.strip()]
    if not docs_only(dfiles): return False, [], ''
    arows = {x['key']: x['rc'] for x in rows} if rows else {}
    _, dl = sh(dl_cmd + [f'{p}:{H}'], t=600)
    dl = next((l for l in dl.splitlines() if l.startswith(f'DOCLINKS #{p} ')), '')
    trc, mt = sh(['git', '-C', G, 'merge-tree', '--write-tree', base_ref, H]); mt = mt.splitlines()[0].strip() if trc == 0 and mt.strip() else ''
    _, ht = sh(['git', '-C', G, 'rev-parse', H + '^{tree}']); ht = ht.strip()
    ust = (sh(us_cmd + [mt])[1].splitlines() or [''])[0] if mt else ''
    why = docs_reasons(dfiles, arows, dl, ht, mt, ust, anchors_row=anchors_row)
    # L6 2 Dec 23:3xZ (XO MAJOR: four MERGED heads all printed main's tree b91116cb): a head whose merge with base IS base's own
    # tree adds nothing (already merged, or empty). That is never a docs-only signature.
    _, bt = sh(['git', '-C', G, 'rev-parse', base_ref + '^{tree}']); bt = bt.strip()
    if mt and bt and mt == bt: why.append(f'D: merge tree {mt[:8]} equals the base tree: the head adds nothing on top of base (already merged?)')
    if os.path.exists(RR + '/DOCS-PATH-SUSPENDED'): why.append('D: docs-only path SUSPENDED (XO MAJOR: two PRs read one merge tree; rr/DOCS-PATH-SUSPENDED)')
    note = f'DOCS-ONLY path (XO 2 Dec (a)): {dl.strip() or "doc-links ?"}; head {H[:8]} merge tree {mt[:8]} ' + ('TREE-EQ' if ht == mt else ('DOCS-MD-ONLY (docs-only paths, nothing to compile; XO 3 Dec, widened 6 Dec)' if docs_md_only(dfiles) and not (ust or '').startswith('PASS') else (ust or 'NONE')[:60]))
    # review LOW-1 (L2 patch): say so when the green T:check-anchors.py gate row, not the arm, carried check-anchors
    if anchors_row and arows.get(ANCHORS_KEY) != 0: note += f'; check-anchors from the green T:check-anchors.py gate row (arm: {arows.get(ANCHORS_KEY, "missing")})'
    return True, why, note

def gate_row_label(key):
    """The step label queue-X-gaterow gives a gate: T:$(basename <script> .sh) (a .py keeps its extension)."""
    b = os.path.basename(key.split()[0]); return b[:-3] if b.endswith('.sh') else b

# L9 25 Dec PQBP (#89507; XO order; the observer via XO to clear): ONE key, "<_PQBP> --build-proof". The script ends that form on its own line
# (:165 at 58ba3b9d, printed only when the feature build is refused on all three strings, then exit 0), which no generic rule reads. It is
# credited here and nowhere else, so gate_evidence is unchanged for every form of the script (--manifests, --tree, --self-test, bare).
_PQBP = 'scripts/check-test-only-pq-keyring-not-shipped.sh'
_PQBP_CMD = re.compile(r'env -C \.\. bash scripts/check-test-only-pq-keyring-not-shipped\.sh --build-proof')
_PQBP_LINE = 'TEST-ONLY-PQ-KEYRING-NOT-SHIPPED BUILD-PROOF VERDICT=PASS profile=release the feature build carries all three strings and is refused'

def pq_build_proof_covered(logs):
    """Pure. The NEWEST record of _PQBP at this head decides; only a record whose one readable command is another form of the script is
    passed over. It needs: one step command, exactly the --build-proof one; its step rc 0; GATEEV rc 0, src=repo, bad 0, sbad 0;
    any GATE-CMD line naming exactly --build-proof; no denied header word; and the script's own whole last line."""
    lab_ = 'T:' + gate_row_label(_PQBP); c = []
    for f_, v_ in (logs or {}).items():
        ev = ((v_ or {}).get('gateev') or {}).get(_PQBP)
        if not ev: continue
        gi = [x.strip() for x in ev.get('gi') or []]
        if len(gi) == 1 and _PQBP in gi[0] and '--build-proof' not in gi[0]: continue
        c.append((v_.get('mtime', 0), f_, ev, gi, [rc_ for l_, rc_ in v_.get('steps', []) if l_ == lab_]))
    if not c: return False
    _, _, ev, gi, rcs = max(c, key=lambda x: (x[0], x[1]))
    if len(gi) != 1 or not _PQBP_CMD.fullmatch(gi[0]) or rcs != [0]: return False
    if ev.get('rc') != 0 or ev.get('src') != 'repo' or ev.get('bad') != 0 or ev.get('sbad') != 0: return False
    if any(tuple(g_) != (lab_, _PQBP, '--build-proof') for g_ in ev.get('gcmd') or []) or len(ev.get('gcmd') or []) > 1: return False
    if ev.get('gw') is None or any(gate_env_denied(_PQBP, w_) for w_ in ev['gw']): return False
    return (ev.get('final') or '') == _PQBP_LINE

# L9 27 Dec GPUSTUB (#91134, #91336; the observer via XO to clear): TWO keys of one script, credited here and nowhere else, so
# gate_evidence is unchanged for every form of it. The script counts no arms (checks=0) and ends each form on a line of its own that no
# generic rule reads: the bare form reads the source (:133 at b33b6d02: the guard is there), --oracle runs the compiler (:165: the default
# build passed, then the build with the feature failed WITH the guard's words; printed only then, exit 0; every other end is exit 1 or 2).
# exit 101 is cargo's own "did not compile". Both forms share one row label, so each key looks only at rows of its own command.
_GPUS = 'scripts/check-sampleci-embed-gpu-stub.sh'
_GPUS_RUN = r'(?:env -C \.\. )?bash (?:\.\./)?scripts/check-sampleci-embed-gpu-stub\.sh'
_GPUS_FORMS = {'': (re.compile(_GPUS_RUN), 'check-sampleci-embed-gpu-stub: PASS \u2014 the gpu feature is guarded by compile_error! (V1 stub).'),
               '--oracle': (re.compile(_GPUS_RUN + ' --oracle'), "check-sampleci-embed-gpu-stub: PASS \u2014 cargo check --features gpu failed (exit 101) with the guard's message.")}

def gpu_stub_covered(form, logs):
    """Pure. The NEWEST record of _GPUS at this head decides; only a record whose one readable command is exactly the OTHER form is
    passed over. It needs: one step command, exactly this form's; its step rc 0; GATEEV rc 0, src=repo, bad 0, sbad 0; no GATE-CMD line
    or one that names this form; no denied header word, nor SAMPLECI_EMBED_DIR (it points the check at another tree); and this form's own
    whole last line."""
    if form not in _GPUS_FORMS: return False
    lab_ = 'T:' + gate_row_label(_GPUS); cmd, line = _GPUS_FORMS[form]; other = _GPUS_FORMS['--oracle' if form == '' else ''][0]; c = []
    for f_, v_ in (logs or {}).items():
        ev = ((v_ or {}).get('gateev') or {}).get(_GPUS)
        if not ev: continue
        gi = [x.strip() for x in ev.get('gi') or []]
        if len(gi) == 1 and other.fullmatch(gi[0]): continue
        c.append((v_.get('mtime', 0), f_, ev, gi, [rc_ for l_, rc_ in v_.get('steps', []) if l_ == lab_]))
    if not c: return False
    _, _, ev, gi, rcs = max(c, key=lambda x: (x[0], x[1]))
    if len(gi) != 1 or not cmd.fullmatch(gi[0]) or rcs != [0]: return False
    if ev.get('rc') != 0 or ev.get('src') != 'repo' or ev.get('bad') != 0 or ev.get('sbad') != 0: return False
    if len(ev.get('gcmd') or []) > 1 or any(tuple(g_) != (lab_, _GPUS, form) for g_ in ev.get('gcmd') or []): return False
    if ev.get('gw') is None or 'SAMPLECI_EMBED_DIR' in ev['gw'] or any(gate_env_denied(_GPUS, w_) for w_ in ev['gw']): return False
    return (ev.get('final') or '') == line

def arm_notrun_covered(key, newest, logs, backend_touched=None, readers_block=NTR_READERS_UNREAD, lock_only=None):
    """XO 2 Dec rule: an arm step that did NOT run (train2 skipped / rc 97) counts only when the same gate has a green
    gate row at THIS head: newest[T:<label>] rc 0 AND that log's GATEEV for the same script passes gate_evidence (the
    gate-row evidence rule). Anything else refuses. Pure (fixture: rr/test-arm-notrun.sh)."""
    # L9 13 Dec STV (XO yes, item 2): the five spellings of a self-test run (--self-test, --selftest, self-test, selftest) all take ONLY this route
    if len(key.split()) == 2 and key.split()[1] in SELFTEST_ARG_SPELLINGS: return selftest_row_covered(key.split()[0], newest, logs)   # L9 13 Dec STX (L6 fixture, over-credit): a "<script> --self-test" key is credited ONLY by its +self-test row, never by the plain T:<script> route below (a bare run is not a self-test run)
    # was: L9 6 Dec (XO GO, #85810 gd): an arm "<script> --self-test" step is covered by its green T:<stem>+self-test row (selftest_row_covered: one exact launcher line, gate_evidence); else as before
    if key == _PQBP + ' --build-proof': return pq_build_proof_covered(logs)   # L9 25 Dec PQBP
    if key.split()[0] == _GPUS: return gpu_stub_covered(' '.join(key.split()[1:]), logs)   # L9 27 Dec GPUSTUB (its --self-test took the line above)
    sc = os.path.basename(key.split()[0]); ka = ' '.join(key.split()[1:]); lab_ = 'T:' + gate_row_label(key)
    # L9 13 Dec GC3 (XO (B) + observer review of .50 GC2): an args key, where any record at this head carries GATE-CMD lines,
    # is credited ONLY by the NEWEST record (any row at this head) whose GATE-CMD names exactly the key args: that row's own
    # newest step of the label rc 0 and its GATEEV passes gate_evidence. A bare or other-args record is simply not evidence
    # for this key (it no longer refuses, and never credits). No GATE-CMD anywhere = as before (step 3 makes it required).
    if ka and isinstance(logs, dict) and any(ev.get('gcmd') for v_ in logs.values() for s_, ev in ((v_ or {}).get('gateev') or {}).items() if os.path.basename(s_) == sc):
        cands = sorted(((v_.get('mtime', 0), f_, ev, [rc_ for l_, rc_ in v_.get('steps', []) if l_ == lab_])
                        for f_, v_ in logs.items() for s_, ev in ((v_ or {}).get('gateev') or {}).items()
                        if os.path.basename(s_) == sc and ev.get('gcmd') and all(g_[2] == ka for g_ in ev['gcmd'])), key=lambda x: (x[0], x[1]))
        if not cands: return False
        _, _, ev, rcs = cands[-1]
        if not rcs or rcs[-1] != 0: return False
        return gate_evidence(dict(ev, backend_touched=backend_touched, readers_block=readers_block, lock_only=lock_only))[0] > 0
    n = newest.get(lab_) if isinstance(newest, dict) else None
    if not n: return False
    evs = [ev for s_, ev in (logs.get(n[1], {}).get('gateev', {}) or {}).items() if os.path.basename(s_) == sc]
    if not evs: return False
    res = [gate_evidence(dict(ev, backend_touched=backend_touched, readers_block=readers_block, lock_only=lock_only)) for ev in evs]
    if n[0] != 0:   # XO 3 Dec: a non-zero row covers ONLY as an accepted check-tests-lane NOTHING-TO-RUN (independent scope read)
        return all(c > 0 and r.startswith('ok (NOTHING-TO-RUN') for c, r in res)
    return all(c > 0 for c, _ in res)

def notarm_row_credit(gs, H, newest, logs):
    """L9 10 Dec (XO + observer (a), after 18 heads / 12 PRs sat on a missing hand GATEROW-GREEN line): a NOT-ARM gate with no
    receipt line is credited from the green queue-X-gaterow row's OWN GATEEV block, through the same gate_evidence rule
    arm_notrun_covered uses. (tag, why) when credited, (None, why) when not. Refuses unless ALL hold: no row still running at
    this head (its result is not known yet); the NEWEST T:<label> step at this head is rc 0 (an older green never outvotes a
    newer red); that row's own head40 (REMOTE-RUN START head=) is H; it carries a GATEEV block for exactly gs (a +--self-test
    block never counts); and that block passes gate_evidence (GATE_SUCCESS_MAP_V2's exact success line, strict count).
    Pure (fixture: /var/tmp/lane-nine/notarm/test-notarm.sh)."""
    lab = 'T:' + gate_row_label(gs)
    run = sorted(f for f, v in logs.items() if v.get('end') == 'RUNNING')
    if run: return None, f'a row is still running at this head ({run[0]}): the newest {lab} result is not known yet'
    n = newest.get(lab) if isinstance(newest, dict) else None
    if not n: return None, f'no {lab} row at this head'
    if n[0] != 0: return None, f'the newest {lab} row is red (rc={n[0]}, {n[1]}): an older green never counts'
    v = logs.get(n[1]) or {}
    if v.get('head40') != H: return None, f'{n[1]} ran head {str(v.get("head40"))[:12]}, not this head {H[:12]}'
    ev = (v.get('gateev') or {}).get(gs)
    if not ev: return None, f'{n[1]} has no GATEEV block for {gs}'
    c, w = gate_evidence(dict(ev, backend_touched=None, readers_block=NTR_READERS_UNREAD, lock_only=None))
    if c <= 0: return None, f'{n[1]} GATEEV for {gs} does not pass gate_evidence ({w})'
    return (n[1][:-4] if n[1].endswith('.log') else n[1]), f'gate_evidence ok {n[1]} ({w})'

def notarm_verdict(gates, rec, H, newest, logs, where='rr/receipt-notes'):
    """(why lines, receipt note lines) for the NOT-ARM gates of a main head. A hand "GATEROW-GREEN <gs> " line in rec (the
    receipt notes, or gated-ok once signed) stays an override; else notarm_row_credit decides, and a credit becomes the note
    line "GATEROW-GREEN <gs> <tag>  # signer: ..." the sign copies into the receipt (rr/automerge.sh:85 greps
    "GATEROW-GREEN <gs> "). Pure (fixture: /var/tmp/lane-nine/notarm/test-notarm.sh)."""
    why, notes = [], []
    for gs in gates:
        if re.search(r'^\s*GATEROW-GREEN ' + re.escape(gs) + r' ', rec, re.M): continue
        tg_, nw_ = notarm_row_credit(gs, H, newest, logs)
        if tg_: notes.append(f'GATEROW-GREEN {gs} {tg_}  # signer: {nw_}')
        else: why.append(f'N: NOT-ARM gate {gs} needs a green row (rr/queue-X-gaterow.sh) and a "GATEROW-GREEN {gs} <tag>" line in {where}/<head40> (the main loop refuses without it); the signer could not credit a row: {nw_}')
    return why, notes

# XO 3 Dec ruling (#85209, #85187; same class as #85201/#85207/#85178/#85182): a PR whose changed files are ALL under
# scripts/** or .claude/** has nothing for the backend test step to run, so "T: zero tests reported" is not a refusal for it.
# Its T is met instead by, for EACH changed scripts/*.sh|*.py: a green gate row at the head for its own self-test
# (scripts/test-<name>.sh or scripts/<name>-test.sh, '_' read as '-', when one exists at the head); a changed script that IS
# a self-test or a check-*/test-* gate needs its own green row; any other script needs the gate it serves, named in
# rr/script-serves.txt ("<script> <gate script>"), green at the head. The arm still applies. Pure (rr/test-signer-scripts-only.sh).
# XO 2 Dec 18:5xZ (#85378 was queued unheld by the timer and could jump the chain): a PR queued BEHIND others carries
# train-hold, added BEFORE the append (no unheld window); the one-per-merge lift releases it in queue order. Only a PR
# that is next in order (nothing else queued) goes in unheld. A label that cannot be added = not queued (fail closed).
def needs_hold(queue_text, p):
    """Only a PR NOT yet in the queue, going in behind another PR's line. A PR already queued (any line of its own) is
    never re-labelled: the lane lifts labels one per merge (review HIGH-1: a re-sign re-held the lifted front PR)."""
    ls = [l.split()[0] for l in queue_text.splitlines() if l.strip() and not l.lstrip().startswith('#')]
    return str(p) not in ls and len(ls) > 0
# XO 5 Dec 15:5x amended (observer 15:27 + 15:51; L6 option 1): queue order is kept by the merge loop ("not its turn", L6).
# Until that is live, the queue-order label goes ONLY on a NO-UNION change (every file docs/**.md with the docs-path receipt,
# or TREE-EQ against base, and no check-consumer-workspaces-test deferred to the union): that is the change that can merge
# the moment its hold comes off (#85552, 04:36:35Z, under #85532's in-flight union). A union change goes in unheld: it merges
# only on its own chained union. NO_UNION[str(p)] is set by the main path just before the queue step (True / False / None);
# None (could not look, or a caller that set nothing) keeps today's hold (fail closed). HOLD_NO_UNION_BEHIND = False once
# the merge loop's "not its turn" is live (then no change is ever labelled for queue order). Fixture after-cut/nql/test-signer-nql.sh.
HOLD_NO_UNION_BEHIND = False   # XO GO 5 Dec (condition met: #85748 DOCS-MD-ONLY 10:51:25Z, AUTOMERGED 64074527): the merge loop refuses "not its turn" (L6), so no change is labelled for queue order
NO_UNION = {}

def no_union_change(G_, base_ref, H, receipt_text):
    """True = the merge loop would merge H with no union (automerge.sh DOCS-MD-ONLY, automerge-l9.sh DOCS-ONLY-NO-UNION, or TREE-EQ,
    CWT not deferred); False =
    it needs its own union; None = could not look. Mirrors rr/automerge.sh at the head and base the signer just fetched."""
    if re.search(r'(?m)^ *DEFERRED-TO-UNION: ', receipt_text or ''): return False   # route B / observer P=A: a deferred check forces its own union
    mr, mb_ = sh(['git', '-C', G_, 'merge-base', base_ref, H]); mb_ = mb_.strip()
    if mr != 0 or not re.fullmatch(r'[0-9a-f]{40}', mb_): return None
    dr, dfl = sh(['git', '-C', G_, 'diff', '--name-only', '--no-renames', mb_, H]); fl = [x for x in dfl.splitlines() if x.strip()]
    if dr != 0 or not fl: return None
    # L9 10 Dec (XO docs-only (2)): both loops skip the union for the whole pinned docs-at-once pattern when rr/docs-at-once.ere is
    # exactly the pin (else docs/**.md, as before); main's DOCS-MD-ONLY and integration's DOCS-ONLY-NO-UNION branches.
    pin_ = docs_at_once_re(); dre_ = pin_ if pin_ is not None else re.compile(r'docs/.+\.md$')
    if all(dre_.match(x) and dre_.fullmatch(x) for x in fl) and 'DOCS-ONLY path' in (receipt_text or ''): return True
    tr, ct = sh(['git', '-C', G_, 'merge-tree', '--write-tree', base_ref, H]); hr, ht = sh(['git', '-C', G_, 'rev-parse', H + '^{tree}'])
    ct = ct.splitlines()[0].strip() if tr == 0 and ct.strip() else ''; ht = ht.strip()
    if not re.fullmatch(r'[0-9a-f]{40}', ct) or hr != 0 or not re.fullmatch(r'[0-9a-f]{40}', ht): return None
    return ct == ht

def queue_with_hold(q, line, p, sh_fn):
    """(queued, note). Pure but for sh_fn (the gh call) and QEDIT (the queue write); rr/test-signer-qhold.sh drives it."""
    try: cur = open(q).read()
    except OSError: cur = ''
    note = ''
    nu = NO_UNION.get(str(p))
    if q.endswith(QUEUES.get('main', '\0')) and needs_hold(cur, p) and nu is False:
        note = 'queued unheld behind others: a union change (it merges only on its own chained union; XO 5 Dec)'
    elif q.endswith(QUEUES.get('main', '\0')) and needs_hold(cur, p) and HOLD_NO_UNION_BEHIND:   # main only: no lifter runs on the int queue (review MED-3)
        rc, o = sh_fn(['gh', 'pr', 'edit', str(p), '-R', REPO, '--add-label', 'train-hold'], t=30)
        if rc != 0: return False, 'train-hold could not be added (queued behind others needs it): ' + str(o)[:120]
        note = 'train-hold added (queued behind others: ' + ('a no-union change; L6 lifts it at its turn)' if nu else 'union need could not be read: held, fail closed)')
    QEDIT.edit(q, 'append', line)   # XO 2 Dec 07:52: every queue write takes the queue lock (qedit.py)
    return True, note

# .69 L9 14 Dec SYNC1 (XO order ~14:2xZ, after #86662 merged unchecked at 14:06Z and made the sync #86447 conflict with int):
# until the main-into-int sync is in int, the signer QUEUES an int PR only if, in that same round, merge-tree(int tip + this
# head, then the CURRENT sync head read by ls-remote) is rc 0. rc 1, or anything that cannot be checked, is a by-name hold:
# a hold-int line, the train-hold label and HOLD-<PR>.txt in both rr dirs, fail closed. L9 lifts it by hand after the sync
# merges. Spent by itself once the sync head is an ancestor of the int tip. Never drops a reason; it only stops a queue write.
SYNC1_PR = os.environ.get('AUTOSIGN_SYNC1_PR', '16447')
SYNC1_URL = 'https://github.com/' + REPO + '.git'
SYNC1_HOLD_DIRS = (RR, '/home/reviewer/src/build-train/live/rr')

def _sync1_git(g, args, env):
    try:
        r = subprocess.run(['git', '-C', g] + args, capture_output=True, text=True, env=env, timeout=120)
        return r.returncode, r.stdout
    except Exception:
        return 255, ''

def sync1_refusal(p, H, sh_fn, g=None, url=None, tmpdir=None):
    """None = queue. Otherwise the hold reason (str). Pure but for sh_fn (ls-remote, fetch) and git in a PRIVATE object dir
    (merge-tree --write-tree and commit-tree write only there; G gets refs/l9s/sync1-* from the fetch, nothing else)."""
    import tempfile, shutil
    g = g or G; url = url or SYNC1_URL
    if str(p) == SYNC1_PR: return None
    cnc = 'sync-1: could not check against the #%s sync head (%%s): not queued this round, fail closed (re-checked next round)' % SYNC1_PR
    try:
        rc, o = sh_fn(['git', 'ls-remote', url, f'refs/pull/{SYNC1_PR}/head', 'refs/heads/' + TARGET], t=60)
        refs = {}
        for l in (o or '').splitlines():
            f = l.split('\t')
            if len(f) == 2: refs[f[1].strip()] = f[0].strip()
        sh_, it_ = refs.get(f'refs/pull/{SYNC1_PR}/head', ''), refs.get('refs/heads/' + TARGET, '')
        if rc != 0 or not re.fullmatch(r'[0-9a-f]{40}', sh_) or not re.fullmatch(r'[0-9a-f]{40}', it_):
            return cnc % f'ls-remote rc {rc}, sync head {sh_[:8] or "unread"}, int tip {it_[:8] or "unread"}'
        if not re.fullmatch(r'[0-9a-f]{40}', str(H)): return cnc % 'no head40'
        fr, _ = sh_fn(['git', '-C', g, 'fetch', '-q', url, f'+{sh_}:refs/l9s/sync1-head', f'+{it_}:refs/l9s/sync1-int'], t=120)
        if fr != 0: return cnc % f'fetch rc {fr}'
        env0 = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
        ar, _ = _sync1_git(g, ['merge-base', '--is-ancestor', sh_, it_], env0)
        if ar == 0: return None   # the sync is in int: SYNC1 is spent
        if ar != 1: return cnc % f'is-ancestor rc {ar}'
        tmp = tempfile.mkdtemp(prefix='sync1.', dir=tmpdir)
        try:
            env = dict(env0, GIT_OBJECT_DIRECTORY=tmp, GIT_ALTERNATE_OBJECT_DIRECTORIES=os.path.join(g, '.git', 'objects') if os.path.isdir(os.path.join(g, '.git')) else os.path.join(g, 'objects'),
                       GIT_AUTHOR_NAME='l9-sync1', GIT_AUTHOR_EMAIL='l9-sync1@invalid', GIT_COMMITTER_NAME='l9-sync1', GIT_COMMITTER_EMAIL='l9-sync1@invalid',
                       GIT_AUTHOR_DATE='2000-01-01T00:00:00Z', GIT_COMMITTER_DATE='2000-01-01T00:00:00Z')
            r1, o1 = _sync1_git(g, ['merge-tree', '--write-tree', '--name-only', it_, H], env)
            if r1 == 1:
                fl = [x for x in o1.split('\n\n')[0].splitlines()[1:] if x.strip()]
                return f'sync-1: #{p} {H[:8]} conflicts with int {it_[:8]} itself (CONFLICT {",".join(fl[:4]) or "?"}): held, fail closed'
            t1 = o1.splitlines()[0].strip() if r1 == 0 and o1.strip() else ''
            if not re.fullmatch(r'[0-9a-f]{40}', t1): return cnc % f'merge-tree(int, PR) rc {r1}'
            cr, co = _sync1_git(g, ['commit-tree', t1, '-p', it_, '-p', H, '-m', 'l9 sync1 sim'], env)
            c1 = co.strip()
            if cr != 0 or not re.fullmatch(r'[0-9a-f]{40}', c1): return cnc % f'commit-tree rc {cr}'
            r2, o2 = _sync1_git(g, ['merge-tree', '--write-tree', '--name-only', c1, sh_], env)
            if r2 == 0 and re.fullmatch(r'[0-9a-f]{40}', (o2.splitlines() or [''])[0].strip()): return None
            if r2 == 1:
                fl = [x for x in o2.split('\n\n')[0].splitlines()[1:] if x.strip()]
                return (f'sync-1: merge-tree(int {it_[:8]} + #{p} {H[:8]}, then #{SYNC1_PR} {sh_[:8]}) rc=1, CONFLICT {",".join(fl[:4]) or "?"}: '
                        f'held until #{SYNC1_PR} merges, then the owner restacks (signer .69 SYNC1)')
            return cnc % f'merge-tree(sim, sync) rc {r2}'
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    except Exception as e:
        return cnc % ('error ' + type(e).__name__)

def sync1_is_conflict(reason):
    """.72 (observer 01:21): only a real conflict (merge-tree rc 1 with named files) becomes a by-name hold. A could-not-check
    is not queued in that round (fail closed) and is re-checked the next round, with no lasting hold."""
    return bool(re.search(r'\) rc=1, CONFLICT \S|conflicts with int [0-9a-f]{8} itself \(CONFLICT \S', reason or ''))

def sync1_spent_report(sh_fn, g=None, url=None, hf=None):
    """.72 (observer 01:21): once per --queue round. When the sync head is in int (the gate is spent), print every sync-1 hold
    still in rr/hold-int.txt so each is lifted or restacked that hour. Returns that PR list, [] when spent with none, or None
    (not spent, or it could not tell: then it says nothing)."""
    g = g or G; url = url or SYNC1_URL; hf = hf or RR + '/hold-int.txt'
    try:
        hl = [f[0] for f in (l.split(None, 1) for l in open(hf)) if len(f) == 2 and f[1].startswith('sync-1')]
    except OSError:
        hl = []
    try:
        rc, o = sh_fn(['git', 'ls-remote', url, f'refs/pull/{SYNC1_PR}/head', 'refs/heads/' + TARGET], t=60)
        refs = {x.split('\t')[1].strip(): x.split('\t')[0].strip() for x in (o or '').splitlines() if len(x.split('\t')) == 2}
        sh_, it_ = refs.get(f'refs/pull/{SYNC1_PR}/head', ''), refs.get('refs/heads/' + TARGET, '')
        if rc != 0 or not re.fullmatch(r'[0-9a-f]{40}', sh_) or not re.fullmatch(r'[0-9a-f]{40}', it_): return None
        fr, _ = sh_fn(['git', '-C', g, 'fetch', '-q', url, f'+{sh_}:refs/l9s/sync1-head', f'+{it_}:refs/l9s/sync1-int'], t=120)
        if fr != 0: return None
        ar, _ = _sync1_git(g, ['merge-base', '--is-ancestor', sh_, it_], dict(os.environ, GIT_OPTIONAL_LOCKS='0'))
        if ar != 0: return None
    except Exception:
        return None
    if hl:
        print(f'SYNC1 SPENT: #{SYNC1_PR} {sh_[:8]} is in int {it_[:8]}; sync-1 holds still in rr/hold-int.txt: '
              + ' '.join('#' + x for x in hl) + ' (lift or restack each this hour)', file=sys.stderr, flush=True)
    return hl

def sync1_hold(p, H, reason, sh_fn, dirs=None, now=None):
    """The by-name hold for a SYNC1 refusal: hold-int line (via QEDIT), train-hold label, HOLD-<PR>.txt in both rr dirs.
    Returns the notes (each step that failed is named; the hold-int line is written first, so the queue stays shut)."""
    dirs = dirs or SYNC1_HOLD_DIRS; ts = now or time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()); notes = []
    line = f'{p} {reason} [signer .69 SYNC1 {ts} at {H[:8]}; L9 lifts by hand after #{SYNC1_PR} merges]'
    hf = dirs[0] + '/hold-int.txt'
    try:
        have = any((l.split(None, 1) or [''])[0] == str(p) for l in open(hf)) if os.path.exists(hf) else False
        if not have: QEDIT.edit(hf, 'append', line)
    except Exception as e: notes.append('hold-int line NOT written: ' + type(e).__name__)
    rc, o = sh_fn(['gh', 'pr', 'edit', str(p), '-R', REPO, '--add-label', 'train-hold'], t=30)
    if rc != 0: notes.append('train-hold label NOT added (rc %s)' % rc)
    for d in dirs:
        try:
            hp = os.path.join(d, f'HOLD-{p}.txt')
            if not os.path.exists(hp):
                with open(hp + '.new', 'w') as fh: fh.write(line + '\n')
                os.replace(hp + '.new', hp)
        except Exception as e: notes.append(f'HOLD file NOT written in {d}: ' + type(e).__name__)
    return notes

SCRIPTS_ONLY_ZERO = 'T: zero tests reported at this head'
SELF_CASE_RE = re.compile(r'(?m)^[ \t]*(?:[^\s|()#]+\|)*["\']?--self-test["\']?(?:\|[^\s|()]+)*\)')

def selftest_row_covered(f, newest, logs):
    """Pure. The ONLY credit for a --self-test run: the newest T:<stem>+self-test row at this head is rc 0, and its GATEEV under
    "f+--self-test" passes gate_evidence (one launcher line). Text in the script is never evidence: SELF_CASE_RE only selects."""
    n = newest.get(selftest_label(f)) if isinstance(newest, dict) else None
    if not n or n[0] != 0: return False
    ev = (logs.get(n[1], {}).get('gateev', {}) or {}).get(f + SELFTEST_SUFFIX)
    return bool(ev) and gate_evidence(ev)[0] > 0

def scripts_only_t(files, head_has, newest, logs, serves=None, head_text=None):
    """(applies, missing reasons, notes). applies=False when any file is outside scripts/** and .claude/**."""
    if not files or not all(f.startswith(('scripts/', '.claude/')) for f in files): return False, [], []
    if serves is None:
        try: serves = dict(l.split()[:2] for l in open(RR + '/script-serves.txt') if len(l.split()) >= 2 and not l.startswith('#'))
        except OSError: serves = {}
    need, notes = [], []
    for f in files:
        if not f.startswith('scripts/') or not f.endswith(('.sh', '.py')): continue
        b = os.path.basename(f); stem = b.rsplit('.', 1)[0]
        if b.startswith('test-') or stem.endswith('-test') or b.startswith('check-'): target = f
        else:
            d = os.path.dirname(f); cands = []
            for st in dict.fromkeys([stem, stem.replace('_', '-')]):
                cands += [f'{d}/test-{st}.sh', f'{d}/{st}-test.sh', f'scripts/test-{st}.sh', f'scripts/{st}-test.sh']
            target = next((c for c in dict.fromkeys(cands) if head_has(c)), None) or serves.get(f)
            try: txt = head_text(f) if (not target and head_text) else None
            except (UnicodeDecodeError, ValueError): txt = None   # review HIGH: an undecodable script never crashes the round; it selects nothing (refused)
            if txt and SELF_CASE_RE.search(txt):   # L9 5 Dec (XO/observer): its own in-script --self-test case is its gate, any author
                if selftest_row_covered(f, newest, logs): notes.append(f'SCRIPTS-ONLY T: {f} covered by a green self-test row {selftest_label(f)} (GATE-CMD {f} --self-test) at this head')
                else: need.append(f'T: scripts-only PR: {f} needs a green self-test row {selftest_label(f)} at this head gate={f}+--self-test (one launcher line "GATE-CMD {selftest_label(f)} {f} --self-test"; final line {SELFTEST_FORM_TXT} or its SELFTEST_STRICT line)')
                continue
        if target == f and selftest_row_covered(f, newest, logs):   # the changed script is its own target (test-/check-/-test, or a self-serve line), run with --self-test
            notes.append(f'SCRIPTS-ONLY T: {f} covered by a green self-test row {selftest_label(f)} (GATE-CMD {f} --self-test) at this head'); continue
        if not target:
            need.append(f'T: scripts-only PR: {f} has no self-test at this head and no gate named in rr/script-serves.txt: refuse'); continue
        if arm_notrun_covered(target, newest, logs): notes.append(f'SCRIPTS-ONLY T: {f} covered by a green gate row T:{gate_row_label(target)} at this head')
        else: need.append(f'T: scripts-only PR: {f} needs a green gate row T:{gate_row_label(target)} at this head gate={target}{SELFTEST_SUFFIX if serves.get(f) == f == target else ""} (its self-test or the gate it serves)')
    return True, need, notes

# XO ruling 2 Dec 07:2xZ (#85241, own tests; supersedes "T: zero tests reported" for every PR whose file list is read): a
# change counts as tested only when ITS OWN tests ran on the box. STRICT: every changed code unit needs a green step at the
# head that ran >= 1 test OF THAT UNIT (the collector's @@UB: cargo Running + test result per binary, nextest PASS ids,
# isolated-runner RESULT lines, full-surface groups=, Python "Ran N tests" + "OK", pytest "N passed", flutter "All tests
# passed!"; @@UC: the unit paths a step's command names). Units: backend/crates/<c> (backend/migrations -> sample_project-db)
# by executed binaries of that crate (a workspace-wide run counts only through binaries of that crate it executed);
# tools/<x> by its packages' binaries, or Python/pytest counts in a step naming tools/<x>; chat/, frontend/, packages/<p>
# by a flutter pass in a step naming it; backend workspace files (Cargo.toml/lock, vendor) by any backend crate binary;
# a script (.sh/.py outside those) by its own self-test or served gate (the scripts-only rule, per file); docs, *.md,
# Documentation/** non-code and .claude/** need none. A unit with no tests at the head refuses "T: unit <x> has no tests"
# (pilot rule: a fix needs a passing test). Pure parts fixture-tested: rr/test-signer-owntests.sh.
T_CODE_EXT = ('.rs', '.toml', '.sql', '.py', '.sh', '.dart', '.ts', '.js')

# L9 12 Dec (XO MINUTE, standing): files under Documentation/**/evidence/** are evidence artefacts (proof scripts, SQL, logs),
# not product code: no unit test is asked, as for reports/**. The rest of Documentation/** is unchanged. Each use is logged.
T_EVID_RE = re.compile(r'Documentation/(?:.+/)?evidence/.+')
def t_units(files):
    """Pure. {unit: kind} for the changed code units of a PR (kind crate|tool|flutter|mock|workspace|script|other)."""
    u = {}
    for f in files:
        if f.startswith(('.claude/', 'docs/', 'reports/')) or f.endswith('.md'): continue   # reports/** = evidence artefacts, not shipped code
        if T_EVID_RE.fullmatch(f): continue   # L9 12 Dec XO standing minute: Documentation/**/evidence/** = evidence artefacts, like reports/**
        if not (f.endswith(T_CODE_EXT) or f.endswith('Cargo.lock')): continue
        m = re.match(r'(backend/crates/[^/]+)/', f)
        if m: u[m.group(1)] = 'crate'; continue
        if f.startswith('backend/migrations/'): u['backend/migrations'] = 'workspace'; continue   # any backend crate binary (DB tests run the migrations)
        m = re.match(r'(tools/[^/]+)/', f)
        if m: u[m.group(1)] = 'tool'; continue
        # L7 7 Dec (XO: MAJOR, no keyservice PR could ever be signed): keyservice is its own Cargo workspace
        # (keyservice/Cargo.toml). Its crates are crate units, tested only by a step that names keyservice (see
        # t_unit_tested); the Dart CLI (dart test) and the Flutter admin app are flutter units; the workspace files are
        # credited by any keyservice crate binary, as backend workspace files are by any backend one.
        m = re.match(r'(keyservice/crates/[^/]+)/', f)
        if m: u[m.group(1)] = 'crate'; continue
        m = re.match(r'(keyservice/(?:cli|admin))/', f)
        if m: u[m.group(1)] = 'flutter'; continue
        if f in ('keyservice/Cargo.toml', 'keyservice/Cargo.lock', 'keyservice/deny.toml'): u['keyservice'] = 'ksworkspace'; continue
        if f.startswith('chat/design/mock/'): u['chat/design/mock'] = 'mock'; continue   # L6 2 Dec: standalone HTML/JS design mock, tested by the L1 mock row
        m = re.match(r'(chat|frontend)/', f) or re.match(r'(packages/[^/]+)/', f)
        if m: u[m.group(1)] = 'flutter'; continue
        # L9 20 Dec (XO, L6 read of #87903): a Cargo.lock below backend/ other than backend/Cargo.lock belongs to its own nested
        # workspace (backend/fuzz has its own [workspace]), not to the backend workspace: it is its own unit, so the lockfile
        # proof (lockfile_t: pinned DENY-OK + a pinned cargo --locked build of <dir>) decides it, as for any nested lock.
        if f.startswith('backend/') and f != 'backend/Cargo.lock' and f.rsplit('/', 1)[-1] == 'Cargo.lock': u[f] = 'other'; continue
        if f.startswith('backend/') or f in ('Cargo.lock', 'Cargo.toml', 'rust-toolchain.toml'): u.setdefault('backend', 'workspace'); continue
        if f.endswith(('.sh', '.py')): u[f] = 'script'; continue
        u[f] = 'other'
    return u

def _tnorm(s): return s.lower().replace('-', '_')

def t_index(cargo_tomls, paths):
    """Pure. cargo_tomls {Cargo.toml path: text}, paths = every file at the head. Returns (bin->units, pkg->unit, unit->has_tests
    from tests/ files). A unit is backend/crates/<c> or tools/<x>; bins = lib name, tests/*.rs stems, [[test]]/[[bin]] names,
    src/main.rs (package name) and src/bin/*.rs stems, all normalised ('-' -> '_')."""
    b2u, p2u, has = collections.defaultdict(set), {}, {}
    for ct, txt in cargo_tomls.items():
        d = ct[:-len('/Cargo.toml')]
        m = re.match(r'(backend/crates/[^/]+|tools/[^/]+|keyservice/crates/[^/]+)', d)
        if not m: continue
        unit = m.group(1); sec = ''; pkg = None; names = set()
        for line in txt.splitlines():
            s = line.strip()
            if s.startswith('['): sec = s; continue
            nm = re.match(r'name\s*=\s*"([^"]+)"', s)
            if not nm: continue
            if sec == '[package]' and pkg is None: pkg = nm.group(1)
            elif sec in ('[lib]', '[[test]]', '[[bin]]', '[[bench]]'): names.add(nm.group(1))
        if not pkg: continue
        p2u[pkg] = unit; names |= {pkg}
        for f in paths:
            if f.startswith(d + '/tests/') and f.endswith('.rs') and f.count('/') == d.count('/') + 2:
                names.add(f.rsplit('/', 1)[1][:-3]); has[unit] = True
            elif f.startswith(d + '/src/bin/') and f.endswith('.rs') and f.count('/') == d.count('/') + 3:
                names.add(f.rsplit('/', 1)[1][:-3])
        for n in names: b2u[_tnorm(n)].add(unit)
    return b2u, p2u, has

def t_unit_has_tests(unit, kind, paths, has_tests_dir, grep_hit):
    """Pure. grep_hit(unit) -> True when a #[test]/#[tokio::test] is in the unit at the head (injected)."""
    if kind in ('workspace', 'mock', 'ksworkspace'): return True
    if kind in ('crate', 'tool') and (has_tests_dir.get(unit) or grep_hit(unit)): return True
    if kind == 'tool' and any(f.startswith(unit + '/') and re.search(r'(^|/)(test_[^/]*\.py|[^/]*_test\.py)$', f) for f in paths): return True
    if kind == 'flutter' and any(f.startswith(unit + '/') and f.endswith('_test.dart') for f in paths): return True
    return False

def t_unit_tested(unit, kind, logs, b2u, p2u, feat=None):
    """Pure. (True, evidence) when a green step at the head ran >= 1 test of the unit (feat: the FEATURE-GATE rule below)."""
    fgbad = set()
    for f, v in sorted(logs.items()):
        green = {lab for lab, rc in v.get('steps', []) if rc == 0}
        for lab, ub in v.get('ub', {}).items():
            if lab not in green: continue
            paths = v.get('uc', {}).get(lab, set())
            if unit.startswith('keyservice') and not any(p.startswith('keyservice/') for p in paths): continue   # L7 7 Dec
            for k, n in ub.items():
                if n <= 0: continue
                if k.startswith('NX:'): us = {p2u.get(k[3:].split('::')[0])}
                elif k.startswith('CR:'): us = {p2u.get(k[3:])}
                elif k == 'FLCHAT': us = {'chat'}
                elif k == 'MOCK': us = {'chat/design/mock'}
                elif k in ('PY', 'FL'): us = {unit} if (kind in ('tool', 'flutter') and any(p.rstrip('/') == unit or p.startswith(unit) for p in paths)) else set()
                else: us = b2u.get(_tnorm(k), set())
                if kind == 'workspace' and any(x and x.startswith('backend/crates/') for x in us): return True, f'{os.path.basename(f)} {lab} {k}={n}'
                if unit.startswith('keyservice') and any(x and not x.startswith('keyservice/') for x in us): continue   # L7 7 Dec (review MED): a name shared with another workspace credits no keyservice unit
                if kind == 'ksworkspace' and any(x and x.startswith('keyservice/crates/') for x in us): return True, f'{os.path.basename(f)} {lab} {k}={n}'
                if unit in us:
                    if feat and unit in feat['req']:   # XO 6 Dec FEATURE-GATE rule (below): a gated crate's credit needs its features
                        if (f, lab) in fgbad: continue   # review LOW: judged once per step
                        why = feat['ok'](f, lab, unit)
                        if why: fgbad.add((f, lab)); feat['near'].setdefault(unit, []).append(f'{os.path.basename(f)} {lab}: {why}'); feat.setdefault('nears', {}).setdefault(unit, []).append((f, lab)); continue
                    if feat and unit in feat['req'] and feat.get('files') is not None:   # XO 6 Dec MUST-RUN
                        info = feat['req'][unit]; must = fg_must(unit, info, feat['files'])
                        miss = sorted(q for q in must if not any(
                            labnode_b in {l for l, rc in v2.get('steps', []) if rc == 0} and feat['ok'](f2, labnode_b, unit) is None
                            and feat.get('okfile', lambda *_: False)(f2, labnode_b, unit, q) and fg_ran(v2.get('ub', {}).get(labnode_b, {}), unit, info, q)
                            for f2, v2 in sorted(logs.items()) for labnode_b in v2.get('ub', {})))
                        if miss:
                            feat.setdefault('nears', {}).setdefault(unit, []).append(None)   # FG-CASE1: the change's own gated file: never dropped
                            feat['near'].setdefault(unit, []).append(f'MUST-RUN: {len(miss)} gated test file(s) the change touches ran in no crediting step with their features: ' + ', '.join(x.rsplit('/', 1)[1] + '[' + ','.join(sorted(info['files'][x])) + ']' if info['files'][x] != 'UNREADABLE' else x.rsplit('/', 1)[1] + '[ALL]' for x in miss[:4]) + (f' +{len(miss) - 4} more' if len(miss) > 4 else ''))
                            return False, ''
                    return True, f'{os.path.basename(f)} {lab} {k}={n}'
    return False, ''

# XO 6 Dec GO (L3/L6: sampleci-mcp's mcp-all legs ran `cargo test -p sampleci-mcp` without --features mcp-server, so every
# #![cfg(feature = "mcp-server")] test file compiled EMPTY while the contract module's lib tests made the step green).
# FEATURE-GATE RULE: a crate unit (backend/crates/<c> or tools/<x>) whose test-bearing .rs files carry a FILE-LEVEL
# #![cfg(...feature = "..."...)] gate at the head is credited by a green step only when EVERY cargo test / nextest invocation
# in that step that targets the crate turns on the features gating the gated files in that invocation's scope: the files its
# --test targets name (by stem), or the crate's src/ files for a --lib-only run, else every gated file of the crate. Enabled =
# the closure, over the crate's own [features] table, of its bare --features/-F values (only when the invocation selects that
# one package: -p <it> alone, or --manifest-path <its Cargo.toml>), its "<package>/<feature>" values, and its default features
# (unless --no-default-features); --all-features covers everything. Fails closed: a $VAR or backquote in a features value, an
# any()/not() gate (only --all-features covers it), an unreadable Cargo.toml, or a step with NO cargo test / nextest invocation
# for the crate (a script row: its own cargo calls cannot be read) does not credit a gated crate. An ungated crate is unchanged.
# The crate -> features map is built from the head tree by t_head_inputs (never by hand). Pure: featgate/test-signer-featgate.sh.
_FG_CFG = re.compile(r'^\s*#!\[cfg\((.*)\)\]\s*(//.*|/\*.*\*/\s*)?$')
FG_OPEN = '\x00OPEN'   # review HIGH-2: a #![cfg( line that does not close on its own line (multi-line gate): unreadable

def fg_line(text):
    """Pure. A '#![cfg(' line -> its expression, or FG_OPEN when it does not close on that line (trailing comment allowed)."""
    m = _FG_CFG.match(text)
    return m.group(1) if m else FG_OPEN

# XO 6 Dec FEATURE-GATE correction (observer 11:41): a cfg expression is read as a BOOLEAN over (features on, test target).
# feature="x" = x on; not(...) = the reverse (code under not(feature="x") compiles only with x OFF, so --all-features or a step
# with x on never covers it); any(...)/all(...) as written; `test` = the step builds the crate's own test target; host terms
# read for these Linux hosts (unix, target_os="linux", target_family="unix": true; windows, other target_os: false;
# debug_assertions: true; doc, docsrs, miri, coverage, fuzzing: false). Anything else (target_arch, a cfg it cannot parse) is
# UNREADABLE (only --all-features covers it, as before). A gate that is a plain feature or all() of features (with true host
# terms) stays the frozenset it always was; every other readable gate is an FGX and is evaluated per step.
_FGX_TOK = re.compile(r'\s*(?:(?P<s>"[^"]*")|(?P<i>[A-Za-z_][A-Za-z0-9_]*)|(?P<p>[(),=]))')
_FG_HOST = {'unix': True, 'windows': False, 'debug_assertions': True, 'doc': False, 'docsrs': False, 'miri': False,
            'coverage': False, 'fuzzing': False}
def fg_parse(expr):
    """Pure. A cfg expression -> AST ('f', name) | ('t',) | ('c', bool) | ('not', a) | ('all'|'any', [a...]), or None."""
    toks, i = [], 0
    while i < len(expr):
        m = _FGX_TOK.match(expr, i)
        if not m or m.end() == i:
            if expr[i:].strip() == '': break
            return None
        toks.append((m.lastgroup, m.group(m.lastgroup))); i = m.end()
    pos = [0]
    def peek(): return toks[pos[0]] if pos[0] < len(toks) else (None, None)
    def take(): t = peek(); pos[0] += 1; return t
    def term():
        k, v = take()
        if k != 'i': raise ValueError
        if peek() == ('p', '('):
            if v not in ('all', 'any', 'not'): raise ValueError
            take(); args = []
            while peek() != ('p', ')'):
                args.append(term())
                if peek() == ('p', ','): take()
                elif peek() != ('p', ')'): raise ValueError
            take()
            if v == 'not':
                if len(args) != 1: raise ValueError
                return ('not', args[0])
            return (v, args)
        if peek() == ('p', '='):
            take(); k2, s = take()
            if k2 != 's': raise ValueError
            s = s[1:-1]
            if v == 'feature': return ('f', s)
            if v == 'target_os': return ('c', s == 'linux')
            if v == 'target_family': return ('c', s == 'unix')
            raise ValueError
        if v == 'test': return ('t',)
        if v in _FG_HOST: return ('c', _FG_HOST[v])
        raise ValueError
    try:
        a = term()
        if pos[0] != len(toks): return None
        return a
    except (ValueError, TypeError): return None
def fg_eval(a, on, test):
    """Pure. The cfg AST under (features on, test target built)."""
    k = a[0]
    if k == 'f': return a[1] in on
    if k == 't': return bool(test)
    if k == 'c': return a[1]
    if k == 'not': return not fg_eval(a[1], on, test)
    if k == 'all': return all(fg_eval(x, on, test) for x in a[1])
    return any(fg_eval(x, on, test) for x in a[1])
def fg_feats(a, neg=False, out=None):
    """Pure. {(feature, wanted_on)} named by the AST (wanted_on False under an odd number of not())."""
    out = set() if out is None else out
    if a[0] == 'f': out.add((a[1], not neg))
    elif a[0] == 'not': fg_feats(a[1], not neg, out)
    elif a[0] in ('all', 'any'):
        for x in a[1]: fg_feats(x, neg, out)
    return out
class FGX:
    """A readable feature gate that is not a plain conjunction of features (not(), any(), test, a false host term)."""
    __slots__ = ('expr', 'ast')
    def __init__(self, expr, ast): self.expr, self.ast = expr, ast
    def __repr__(self): return f'cfg({self.expr})'
    def __eq__(self, o): return isinstance(o, FGX) and o.expr == self.expr
    def __hash__(self): return hash(self.expr)
def fg_on_ok(g, on, test, allf=False):
    """Pure. True when gate g (frozenset | FGX | 'UNREADABLE') compiles in a step with these features on. allf: --all-features
    (covers a frozenset or UNREADABLE as before; an FGX is evaluated with every feature on, so a not() is NOT covered)."""
    if g == 'UNREADABLE': return bool(allf)
    if isinstance(g, FGX): return fg_eval(g.ast, on, test)
    return bool(allf) or g <= on
def fg_test_ctx(d, unit, p):
    """Pure. Whether invocation d builds the crate's own test target for file p (cfg(test) on): a tests/ file always is (a test
    target); a src/ file only when the lib/bins are built as tests: no target selector, --lib/--bins, --tests or --all-targets."""
    if p.startswith(unit + '/tests/'): return True
    return bool(d['lib'] or d['alltgt'] or not (d['tests'] or d['anytest']))

def fg_gate(expr):
    """Pure. A file-level cfg expression -> frozenset of the features it needs (all of them), None when it names no feature,
    'UNREADABLE' when it uses any()/not() over features or does not close on its line (only --all-features covers it)."""
    if expr == FG_OPEN: return 'UNREADABLE'
    feats = re.findall(r'feature\s*=\s*"([^"]+)"', expr)
    if not feats: return None
    a = fg_parse(expr)
    if a is None: return 'UNREADABLE'
    # a plain feature, or all() of features and TRUE host terms: the frozenset it always was
    if a[0] == 'f': return frozenset([a[1]])
    if a[0] == 'all' and all(x[0] == 'f' or x == ('c', True) for x in a[1]): return frozenset(x[1] for x in a[1] if x[0] == 'f')
    # a gate no build on these hosts can turn on (e.g. all(windows, feature="x")) compiles nowhere here: no requirement
    fs = sorted({f for f, _ in fg_feats(a)})
    if len(fs) <= 8 and not any(fg_eval(a, {f for j, f in enumerate(fs) if mask >> j & 1}, t) for mask in range(1 << len(fs)) for t in (False, True)):
        return None
    return FGX(expr, a)

def fg_crate(unit, gated, toml_text):
    """Pure. gated {path: expr} for one unit (test-bearing files with a file-level cfg) + its Cargo.toml text ->
    dict(files={path: frozenset|'UNREADABLE'}, table={feature: [subfeatures]}, default=[...], pkg=name) or None when no file
    is feature-gated; 'UNREADABLE' when the Cargo.toml cannot be parsed."""
    h1 = {p for p, e in gated.items() if e.startswith(FG_H1)}   # H1: gated only through a parent's `mod` line (compile-only)
    files = {p: g for p, g in ((p, fg_gate(e[len(FG_H1):] if e.startswith(FG_H1) else e)) for p, e in gated.items()) if g is not None}
    try:
        import tomllib; ct = tomllib.loads(toml_text or '')
        table = {k: [x for x in v if isinstance(x, str)] for k, v in (ct.get('features') or {}).items() if isinstance(v, list)}
        pkg = (ct.get('package') or {}).get('name')
        tts = ct.get('test') or []
    except Exception: return 'UNREADABLE' if files else None
    # XO 6 Dec (MED-2): a [[test]] target with required-features is SKIPPED by cargo (silently) unless they are on: it is a
    # gated test file, keyed by its target NAME (tests/<name>.rs, so --test <name> scopes it); a file-level gate on its path
    # joins it. A required-features or name that is not plain strings is unreadable (only --all-features covers it).
    srcp = {}
    for t in (tts if isinstance(tts, list) else [None]):
        if not isinstance(t, dict): files[f'{unit}/tests/?[[test]].rs'] = 'UNREADABLE'; continue
        nm, pth, rf = t.get('name'), t.get('path'), t.get('required-features')
        if isinstance(nm, str) and isinstance(pth, str): srcp[f'{unit}/tests/{nm}.rs'] = f'{unit}/{pth}'   # the target's source path (MUST-RUN)
        if isinstance(nm, str) and isinstance(pth, str) and f'{unit}/{pth}' in files and f'{unit}/{pth}' != f'{unit}/tests/{nm}.rs':
            files[f'{unit}/tests/{nm}.rs'] = files.pop(f'{unit}/{pth}')   # a file-level gate scoped by the target's name
        if rf is None: continue
        if not isinstance(nm, str) or not isinstance(rf, list) or not all(isinstance(x, str) for x in rf):
            files[f'{unit}/tests/{nm if isinstance(nm, str) else "?"}.rs'] = 'UNREADABLE'; continue
        if not rf: continue
        k = f'{unit}/tests/{nm}.rs'; old = files.get(k)
        if isinstance(old, FGX): files[k] = FGX('all(' + old.expr + ', ' + ', '.join(f'feature = "{x}"' for x in rf) + ')', ('all', [old.ast] + [('f', x) for x in rf])); continue
        files[k] = 'UNREADABLE' if old == 'UNREADABLE' else frozenset(rf) | (old or frozenset())
    if not files: return None
    if not isinstance(pkg, str) or not pkg: return 'UNREADABLE'
    dc = fg_closure(table.get('default', []), table)
    # replay (L9 6 Dec): a crate whose every gate its DEFAULT features already turn on compiles them in any run that keeps the
    # defaults: only an invocation with --no-default-features is judged for it (a script row still credits it)
    return dict(files=files, table=table, default=list(table.get('default', [])), pkg=pkg, src=srcp,
                dflt_only=all(g != 'UNREADABLE' and (all(w for _, w in fg_feats(g.ast)) and fg_eval(g.ast, dc, False) and fg_eval(g.ast, dc, True) if isinstance(g, FGX) else g <= dc)
                              for g in files.values()), h1={p for p in h1 if p in files})

def fg_closure(feats, table):
    """Pure. The features turned on by feats, following the crate's own [features] table (dep:/pkg/ entries are not its own)."""
    seen, st = set(), list(feats)
    while st:
        x = st.pop()
        if x in seen: continue
        seen.add(x); st += [y for y in table.get(x, []) if '/' not in y and not y.startswith('dep:')]
    return seen

def fg_invocations(cmd):
    """Pure. Every cargo test / nextest invocation of a step command -> list of dicts (pkgs, manifest, feats, bad, all,
    nodef, tests, lib)."""
    import shlex
    try:
        lx = shlex.shlex(cmd, posix=True, punctuation_chars=True); lx.whitespace_split = True; toks = list(lx)
    except ValueError: toks = cmd.split()
    inv, cur = [], []
    for t in toks:
        if t in ('&&', '||', ';', '|', '(', ')', '&', ';;'): inv.append(cur); cur = []
        else: cur.append(t)
    inv.append(cur); out = []; pend_ = None
    for tk in inv:
        te_ = tk[1:] if tk[:1] == ['{'] else tk   # `{ echo "..."; cargo ...; } > $O`: the group's brace is no command
        if len(te_) == 2 and te_[0] == 'echo':   # L9 12 Dec FOLD: L6's translator writes the marker before each folded run
            m_ = re.fullmatch(r'=== fold stem ([A-Za-z0-9_]+) ([A-Za-z0-9_]+) ===', te_[1])
            if m_: pend_ = (m_.group(1), m_.group(2)); continue
        fi_ = next((i for i, t in enumerate(tk) if t.endswith('api-fold-ci-run.sh')), None)
        if fi_ is not None:   # L9 12 Dec FOLD
            out.append(fg_fold_inv(tk[fi_ + 1:])); continue
        if any(t.endswith('nextest-lanes.sh') for t in tk) and '--' in tk: tk = ['nextest'] + tk[tk.index('--') + 1:]
        if 'cargo' in tk and 'test' in tk[tk.index('cargo'):]: rest = tk[tk.index('test', tk.index('cargo')) + 1:]
        elif 'nextest' in tk: rest = tk[tk.index('nextest') + 1:]; rest = rest[1:] if rest[:1] == ['run'] else rest
        else: continue
        ftail_ = rest[rest.index('--') + 1:] if '--' in rest else []   # L9 12 Dec FOLD: the libtest args (a folded program's <stem>:: filter)
        if '--' in rest: rest = rest[:rest.index('--')]
        if '--no-run' in rest: continue   # a build: no test claim (NORUN rule)
        d = dict(pkgs=set(), manifest=None, feats=set(), bad=False, all=False, nodef=False, tests=set(), lib=False,
                 anytest=False, alltgt=False, barevar=False); k = 0
        while k < len(rest):
            t = rest[k]; nx = rest[k + 1] if k + 1 < len(rest) else None
            if t.startswith(('$', '`')): d['barevar'] = True; k += 1; continue   # a bare $VAR may hold any flag (--no-default-features)
            key, val = (t.split('=', 1) + [None])[:2] if t.startswith('--') and '=' in t else (t, None)
            if key in ('-p', '--package', '--features', '-F', '--manifest-path', '--test') and val is None:
                if nx is None: d['bad'] = True; break
                val = nx; k += 1
            elif re.fullmatch(r'-p[A-Za-z0-9_-]+', t): key, val = '-p', t[2:]
            elif re.fullmatch(r'-F\S+', t): key, val = '-F', t[2:]
            if key in ('-p', '--package'): d['pkgs'].add(val)
            elif key in ('--features', '-F'):
                if '$' in val or '`' in val: d['bad'] = True
                d['feats'] |= {x for x in re.split(r'[ ,]+', val) if x}
            elif key == '--manifest-path': d['manifest'] = val
            elif key == '--test':   # review HIGH-1: a $VAR / glob / expansion names no one file: every tests/ file is in scope
                if re.fullmatch(r'[A-Za-z0-9_-]+', val): d['tests'].add(val)
                else: d['anytest'] = True
            elif key == '--all-features': d['all'] = True
            elif key == '--no-default-features': d['nodef'] = True
            elif key in ('--lib', '--bins', '--bin', '--doc'): d['lib'] = True   # src/ targets (a --bin value is consumed below)
            elif key in ('--tests', '--all-targets'): d['alltgt'] = True
            if key == '--bin' and val is None and nx is not None and not nx.startswith('-'): k += 1
            k += 1
        fg_fold_tests(d, ftail_, pend_); pend_ = None
        if 'nextest' in tk and not (d['bad'] or d['barevar']):   # .60 FGSCOPE (observer 13:03 AEDT 14 Dec): the -E units scope it
            nxu_ = nx_step_units(shlex.join(tk[tk.index('nextest'):]))
            if len(nxu_) == 1 and nxu_[0][0] in d['pkgs'] and nxu_[0][1]: d['nxunits'] = frozenset(nxu_[0][1])
        out.append(d)
    return out

FOLD_PROG_RE = re.compile(r'api_(?:[0-9]+|(?:cluster|tli)_[0-9]+|frontend|harness|hooks|topology)')   # .61 NXTLI (XO): ONLY the groups.tsv target shapes on main 14 Dec (sharded prefix_<i>: api_NN, api_tli_N, api_cluster_N); a new prefix fails closed until listed here and in the COLLECT nxs()

def fg_fold_tests(d, tail, pend=None):
    """Pure, in place. L9 12 Dec FOLD: `cargo test -p sample_project-api --test api_NN -- <stem>:: [--skip <other>::]...` runs one
    folded test file. An api_NN target of sample_project-api is no test file: it is replaced by the <stem> of each `<stem>::`
    filter, or, with --exact, any other filter, a $VAR or no filter at all, by every tests/ file (anytest, fail closed)."""
    if not (d['pkgs'] == {'sample_project-api'} or (not d['pkgs'] and d['manifest'] and 'sample_project-api' in d['manifest'])): return
    progs = {t for t in d['tests'] if FOLD_PROG_RE.fullmatch(t)}
    if not progs: return
    d['tests'] -= progs
    if pend and progs == {pend[1]}: d['tests'].add(pend[0]); return   # the marker names the one file this run holds (L6's translator)
    stems = set(); wide = False; k = 0
    while k < len(tail):
        t = tail[k]
        if t in ('--skip', '--test-threads', '--format', '--logfile', '--color', '-Z', '--shuffle-seed'): k += 2; continue
        if t.startswith('-'):
            if t == '--exact': wide = True
            k += 1; continue
        m = re.fullmatch(r'([A-Za-z0-9_]+)::', t)
        if m and not FOLD_PROG_RE.fullmatch(m.group(1)): stems.add(m.group(1))
        else: wide = True
        k += 1
    if wide or not stems: d['anytest'] = True
    else: d['tests'] |= stems

def fg_fold_inv(args):
    """Pure. L9 12 Dec FOLD: the cargo test that scripts/api-fold-ci-run.sh <args> runs, as an fg_invocations dict. Anything it
    cannot read fails closed: an unknown flag or a missing value sets bad (and anytest), a $VAR anywhere sets bad/barevar."""
    d = dict(pkgs={'sample_project-api'}, manifest=None, feats=set(), bad=False, all=False, nodef=False, tests=set(), lib=False,
             anytest=False, alltgt=False, barevar=False); k = 0; seen = set()
    while k < len(args):
        t = args[k]; nx = args[k + 1] if k + 1 < len(args) else None
        if t.startswith(('$', '`')): d['barevar'] = True; d['bad'] = True; d['anytest'] = True; k += 1; continue
        if t in ('--features', '--stems', '--programs', '--map', '--manifest-path', '--libtest'):
            if nx is None: d['bad'] = True; d['anytest'] = True; break
            seen.add(t)
            if '$' in nx or '`' in nx: d['bad'] = True
            if t == '--features':
                if '$' in nx or '`' in nx: d['barevar'] = True
                d['feats'] |= {x for x in re.split(r'[ ,]+', nx) if x}
            elif t == '--stems':
                ss = nx.split()
                if ss and all(re.fullmatch(r'[A-Za-z0-9_-]+', x) for x in ss): d['tests'] |= set(ss)
                else: d['anytest'] = True
            elif t == '--programs': d['anytest'] = True
            elif t == '--manifest-path': d['manifest'] = nx
            k += 2; continue
        if t == '--lib': d['lib'] = True; k += 1; continue
        if t == '--locked': k += 1; continue
        if t in ('>', '>>', '2>', '2>&1', '<', '|', '&>'): break
        d['bad'] = True; d['anytest'] = True; k += 1   # an argument the script does not take (it exits 2) or cannot be read
    if not ({'--stems', '--programs'} & seen): d['anytest'] = True
    return d

def fg_targets(d, unit, pkg):
    """Pure. 'own' when invocation d selects this crate alone (bare --features apply to it), 'shared' when it may include it
    among others (only <pkg>/<feature> values and --all-features apply), None when it cannot include it."""
    if d['manifest']:
        mp = d['manifest']
        while mp.startswith(('../', './')): mp = mp[3:] if mp.startswith('../') else mp[2:]
        mine = mp in (f'{unit}/Cargo.toml', unit.replace('backend/', '', 1) + '/Cargo.toml')
        other = re.fullmatch(r'(?:backend/)?crates/[A-Za-z0-9_.-]+/Cargo\.toml|tools/[A-Za-z0-9_.-]+/Cargo\.toml', mp) and not mine
        # review MED-1: a manifest it cannot place ($PWD/..., absolute, a '..' inside) may be this crate: 'shared'
        if not d['pkgs']: return 'own' if mine else (None if other else 'shared')
    if d['pkgs']: return ('own' if d['pkgs'] == {pkg} else 'shared') if pkg in d['pkgs'] else None
    return 'shared'   # no -p and no manifest: the cwd's package or workspace (cannot tell which)

FGM_FILE = '/var/tmp/lane-nine/feature-gate-missing.json'   # XO 6 Dec (L6 autolaunch): written by the timer's --sign --queue round only
FGM_KEEP_S = 86400
def fgm_next(old, res, now):
    """Pure. The next FEATURE-GATE-MISSING entries. A judged change: its own (none when nothing is missing); a skipped one keeps its entry while its head
    is the same. A change that was not in this round (held ones come every third round, optimiser 26 Dec 2026) keeps its entry for a day from the last
    round it was in: every reader compares the entry's head with the change's, so an entry of a moved or closed change is never used."""
    new = {}
    for p, r in res.items():
        o = old.get(str(p))
        if r.get('skipped'):
            if isinstance(o, dict) and o.get('head') == r.get('head'): new[str(p)] = dict(o, seen=int(now))
        elif r.get('fgmissing'): new[str(p)] = dict(head=r['head'], missing=r['fgmissing'], seen=int(now))
    judged = {str(p) for p in res}
    for p, o in old.items():
        if p not in judged and isinstance(o, dict) and 0 <= now - o.get('seen', now) < FGM_KEEP_S: new[p] = dict(o, seen=o.get('seen', int(now)))
    return new

def fg_missing(unit, info, files):
    """Pure. READ-ONLY output for a crate the FEATURE-GATE rule refused (XO 6 Dec, for L6's autolaunch): the row it needs, as
    (package, [features], tests): tests = the PR's changed top-level tests/<x>.rs stems (that row runs them), else '--lib' when
    only src/ changed, else '-' (the whole crate). features = what those files' gates need beyond the defaults; 'ALL' means only
    --all-features covers it (an unreadable gate). Never changes a verdict."""
    if not isinstance(info, dict): return None, ['ALL'], '-'
    dc = fg_closure(info['default'], info['table'])
    stems = sorted({f.rsplit('/', 1)[1][:-3] for f in files if f.startswith(unit + '/tests/') and f.endswith('.rs') and f.count('/') == unit.count('/') + 2})
    if stems:
        tn = {x.replace('-', '_') for x in stems}
        scope = [g for p, g in info['files'].items() if p.startswith(unit + '/tests/') and p.rsplit('/', 1)[1][:-3].replace('-', '_') in tn]; tests = ','.join(stems)
    elif any(f.startswith(unit + '/src/') for f in files): scope = [g for p, g in info['files'].items() if p.startswith(unit + '/src/')]; tests = '--lib'
    else: scope = list(info['files'].values()); tests = '-'
    if any(g == 'UNREADABLE' for g in scope): return info['pkg'], ['ALL'], tests
    return info['pkg'], sorted(set().union(*[((set() if fg_eval(g.ast, dc, True) else {f for f, w in fg_feats(g.ast) if w}) if isinstance(g, FGX) else g) - dc for g in scope]) if scope else set()), tests

# .60 FGSCOPE (observer ruling 13:03 AEDT 14 Dec, L9): a nextest invocation whose -E nx_step_units reads is scoped to the
# files its units run: ('stem', S, P) -> tests/S.rs; ('bin', X) -> every file of program X (a sample_project-api fold program
# by tests/fold/groups.tsv at the head; any other X, tests/X.rs). A file whose program cannot be told (an FGX or unreadable
# gate, no groups row, no groups file) is in every ('bin', fold program) scope (fail closed). No readable -E, a $VAR features
# value, a bare $VAR or any flag nx_step_units refuses: no units, the scope stays every gated file (as before).
FOLD_GROUPS_REL = 'tests/fold/groups.tsv'

def fg_itemf_at(G_, H_):
    """A memoised reader of a file's text at H_ (None when it cannot be read), for the item-level gates (.60 FGSCOPE)."""
    memo = {}
    def rd(pth):
        if pth not in memo: memo[pth] = (lambda r: r[1] if r[0] == 0 else None)(sh(['git', '-C', G_, 'show', f'{H_}:{pth}']))
        return memo[pth]
    return rd

def fold_groups_parse(text):
    """Pure. groups.tsv text -> (default feature set, {key: (prefix, shards)}), or None when any row cannot be read."""
    if not isinstance(text, str): return None
    dflt, rows = None, {}
    for ln in text.splitlines():
        if not ln.strip() or ln.startswith('#'): continue
        c = ln.split('\t')
        if c[0] == 'default':
            if len(c) != 2 or dflt is not None: return None
            dflt = frozenset(x for x in c[1].split(',') if x); continue
        if len(c) != 4 or c[3] != 'fnv1a32' or not re.fullmatch(r'[1-9][0-9]*', c[2]) or not re.fullmatch(r'[A-Za-z0-9_]+', c[1]) or c[0] in rows: return None
        rows[c[0]] = (c[1], int(c[2]))
    return (dflt, rows) if dflt is not None and rows else None

def _fnv1a32(s):
    h = 0x811c9dc5
    for b in s.encode('utf-8'): h = ((h ^ b) * 0x01000193) & 0xffffffff
    return h

def fold_program(stem, g, fold):
    """Pure. The fold program tests/<stem>.rs compiles into, given its gate g (a frozenset; an FGX / 'UNREADABLE' -> None) and
    the parsed groups (None -> None). The key is g's non-default features, sorted and comma-joined, or '-'."""
    if fold is None or not isinstance(g, frozenset): return None
    dflt, rows = fold
    r = rows.get(','.join(sorted(g - dflt)) or '-')
    if r is None: return None
    pre, n = r
    return pre if n == 1 else f'{pre}_{_fnv1a32(stem) % n:0{len(str(n - 1))}d}'

# .60 FGSCOPE part 2 (observer 13:11 AEDT 14 Dec): the ITEM-level gates of every file the units select, read as rr/named-cover.py
# needs() reads them: each feature named in a #[cfg(...)] attribute anywhere in the file (not under not(...); only one the
# crate declares), plus test-license-injection when the file uses the licence harness (LICENSE_USE). They are added to the
# file's gate for this step. A selected file it cannot read is 'UNREADABLE' (only --all-features covers it).
FG_LICENSE_USE = re.compile(r'\bapply_full_license_and_assert\b|\barchiving_harness\b|\bseed_archiving_env\b|\barchiving_env\b|\bretrieval_eval_common\b')

def fg_item_feats(t):
    """Pure. named-cover.py cfg_feats(): features named in #[cfg(...)] attributes of text t, except under not(...)."""
    t = re.sub(r'//[^\n]*', '', t); fs = set()
    for m in re.finditer(r'#\[cfg\(', t):
        i, st, word, depth = m.end(), [], '', 1
        while i < len(t) and depth:
            ch = t[i]
            if ch == '(': st.append(word.strip()); word = ''; depth += 1
            elif ch == ')': depth -= 1; st and st.pop(); word = ''
            elif ch == '"':
                j = t.find('"', i + 1); lit = t[i + 1:j] if j > i else ''
                if re.search(r'\bfeature\s*=\s*$', word) and 'not' not in st: fs.add(lit)
                i = j if j > i else len(t); word = ''
            elif ch == ',': word = ''
            else: word += ch
            i += 1
    return fs

def _fg_with_items(p, g, info):
    """Pure given info['itemf']. Gate g of selected file p with its item-level features added ('UNREADABLE' when unread)."""
    t = info['itemf'](p)
    if t is None: return 'UNREADABLE'
    extra = (fg_item_feats(t) | ({'test-license-injection'} if FG_LICENSE_USE.search(t) else set())) & set(info['table'])
    if g is None: return frozenset(extra) if extra else None
    if g == 'UNREADABLE' or not extra: return g
    if isinstance(g, FGX): return FGX('all(' + g.expr + ', ' + ', '.join(f'feature = "{x}"' for x in sorted(extra)) + ')', ('all', [g.ast] + [('f', x) for x in sorted(extra)]))
    return g | frozenset(extra)

def _fg_scope(d, unit, files, fold=None, info=None):
    """Pure. The gated files in one invocation's scope (review HIGH-1: the UNION of what it selects; no selector = all)."""
    if d.get('nxunits') and isinstance(info, dict) and callable(info.get('itemf')) and isinstance(info.get('tpaths'), (list, tuple, set, frozenset)):
        # .60 FGSCOPE: the files the -E units run (every top-level tests/ file of the crate, gated or not), each with its item gates
        out = {}
        for p in sorted(set(info['tpaths']) | set(files)):
            if not p.startswith(unit + '/tests/') or p.count('/') != unit.count('/') + 2 or not p.endswith('.rs'): continue
            st = p.rsplit('/', 1)[1][:-3]; g = files.get(p)
            for u in d['nxunits']:
                if u[0] == 'stem': hit = _tnorm(u[1]) == _tnorm(st)
                elif FOLD_PROG_RE.fullmatch(u[1]) and d['pkgs'] == {'sample_project-api'}:
                    fp_ = fold_program(st, g if g is not None else frozenset(), fold); hit = fp_ is None or fp_ == u[1]
                else: hit = _tnorm(u[1]) == _tnorm(st)
                if hit:
                    gi = _fg_with_items(p, g, info)
                    if gi is not None: out[p] = gi
                    break
        return out
    if d['alltgt'] or not (d['tests'] or d['anytest'] or d['lib']): return dict(files)
    tn = {x.replace('-', '_') for x in d['tests']}
    return {p: g for p, g in files.items() if
            (p.startswith(unit + '/tests/') and (d['anytest'] or p.rsplit('/', 1)[1][:-3].replace('-', '_') in tn))
            or (d['lib'] and p.startswith(unit + '/src/'))}

def _fg_on(d, how, info):
    """Pure. The features one invocation turns on for the crate (a $VAR in a value only ADDS: its literal parts count;
    a bare $VAR may drop the defaults)."""
    pkg = info['pkg']; lit = {x for x in d['feats'] if '$' not in x and '`' not in x}
    on = set() if (d['nodef'] or d['barevar']) else set(info['default'])
    on |= {x.split('/', 1)[1] for x in lit if x.startswith(pkg + '/')}
    if how == 'own': on |= {x for x in lit if '/' not in x}
    return fg_closure(on, info['table'])

def fg_why(cmd, unit, info):
    """Pure. None when the step command covers unit's feature gates in its scope, else the reason (a short string)."""
    if info == 'UNREADABLE': return 'its Cargo.toml [features] could not be read (fail closed)'
    if info.get('dflt_only') and (cmd is None or not any(d['nodef'] or d['barevar'] for d in fg_invocations(cmd))): return None
    if cmd is None: return 'step command not found (fail closed)'
    hit = False
    for d in fg_invocations(cmd):
        how = fg_targets(d, unit, info['pkg'])
        if how is None: continue
        hit = True
        if d['all'] and not any(isinstance(g, FGX) for g in info['files'].values()): continue
        scope = _fg_scope(d, unit, info['files'], info.get('fold'), info)
        if not scope: continue
        on = fg_closure(list(info['table']), info['table']) if d['all'] else _fg_on(d, how, info)
        for p, g in sorted(scope.items()):
            if isinstance(g, FGX):
                if fg_eval(g.ast, on, fg_test_ctx(d, unit, p)): continue
                if d['bad'] or d['barevar']: return f'a $VAR/backquote it cannot read and {p} (cfg({g.expr})) does not compile with its literal flags'
                return f'{p} (cfg({g.expr})) does not compile in this step (features on: {",".join(sorted(on)) or "none"}; test target: {"yes" if fg_test_ctx(d, unit, p) else "no"})'
            if d['all']: continue
            if g == 'UNREADABLE': return f'{p} has an any()/not() feature gate (only --all-features covers it)'
            if not g <= on and (d['bad'] or d['barevar']): return f'a $VAR/backquote it cannot read (a features value, or a bare token that may drop the defaults) and its literal features do not turn on {",".join(sorted(g - on))} for {p} (fail closed)'
            if not g <= on: return f'without feature(s) {",".join(sorted(g - on))} {p} compiled EMPTY ({len(scope)} gated file(s) in scope)'
    return None if hit else 'no cargo test / nextest invocation in the step targets it (a script row: its cargo calls cannot be read; fail closed)'

# XO 6 Dec (L6 found it): a narrow --test row that credits the crate must not clear gated test files it never ran. MUST-RUN:
# every gated test file the change touches (by its source path; a [[test]] target's path too), or, for a crate-level gate (a
# gated src/lib.rs or src/main.rs), every gated file of the crate, must run in some crediting step: green, fg_why None, the
# file in an invocation's scope with its features on (or --all-features), and the file's own test binary ran >= 1 test there.
def fg_must(unit, info, files):
    """Pure. The gated files (keys of info['files']) that must run, given the change's file list."""
    if not isinstance(info, dict): return set()
    fs = set(files or ()); src = info.get('src', {})
    if any(p in (unit + '/src/lib.rs', unit + '/src/main.rs') for p in info['files']) or any(src.get(p) in (unit + '/src/lib.rs', unit + '/src/main.rs') for p in info['files']):
        return set(info['files']) - set(info.get('h1', ()))
    return {p for p in info['files'] if (p in fs or src.get(p) in fs) and p not in info.get('h1', ())}

def fg_file_ok(cmd, unit, info, p):
    """Pure. True when some invocation of the step targets the crate with gated file p in its scope and p's features on."""
    if not isinstance(info, dict) or cmd is None: return False
    g0 = info['files'].get(p)
    for d in fg_invocations(cmd):
        g = g0
        how = fg_targets(d, unit, info['pkg'])
        sc_ = _fg_scope(d, unit, info['files'], info.get('fold'), info)
        if how is None or p not in sc_: continue
        g = sc_.get(p, g)   # .60 FGSCOPE: with its item gates
        if isinstance(g, FGX):
            if fg_eval(g.ast, fg_closure(list(info['table']), info['table']) if d['all'] else _fg_on(d, how, info), fg_test_ctx(d, unit, p)): return True
            continue
        if d['all']: return True
        if g != 'UNREADABLE' and g <= _fg_on(d, how, info): return True
    return False

def fg_ran(ub_lab, unit, info, p):
    """Pure. True when the step's per-binary counts show p's own test binary ran >= 1 test (tests/<x>.rs -> binary x; a src/
    file -> the lib/bin binary, the package name)."""
    pkg = _tnorm(info['pkg'])
    want = {_tnorm(p.rsplit('/', 1)[1][:-3])} if p.startswith(unit + '/tests/') else {pkg}
    for k, n in ub_lab.items():
        if n <= 0: continue
        if k.startswith('NX:'):
            a, _, b = k[3:].partition('::')
            if _tnorm(a) == pkg and (_tnorm(b.split('/')[-1]) in want if b else pkg in want): return True
        elif k.startswith('FOLD:'):   # L9 12 Dec FOLD: the collector's per-file count inside a folded program
            if p.startswith(unit + '/tests/') and _tnorm(k[5:]) in want: return True
        elif _tnorm(k) in want: return True
    return False

# FG-CASE1 (observer 24 Dec 12:31 AEDT via XO; signer L9): the FEATURE-GATE line in two cases.
#   Case 1: a crate's gated tests did not run and the change did NOT edit them. The line is dropped: the daily run on main runs
#           them. Base main only. A red run still refuses (R:, untouched here).
#   Case 2: a gated test file THE CHANGE EDITS ran in no green step at its head: the line STAYS, for every crate.
# Case 1 is proved, never assumed: every changed file of the unit is an ungated .rs it can read at the head (src/**, or a
# top-level tests/*.rs) that does not mix a feature gate or the licence harness with tests; every gated file the turned-down
# steps compiled empty is one a DAILY command below runs with its features (XO 24 Dec: only where the daily row really runs that
# file). Anything it cannot read or place keeps the line.
# DAILY_FG: the commands of the daily "Full run (the rest)" on main (.github/full-run/steps.txt groups gated, crates-a and
# crates-b; every one green in run 51405569334, 23 Dec). A crate not here is not covered. sample_project-api is NOT here (XO 24 Dec):
# five of its ten daily shards are red (run 51405149090) and cluster-mode has no daily step. When a daily step is dropped or
# narrowed, narrow it here too.
_DAILY_A = 'sampleci-inference/test-license-injection,sampleci-inference/inference-engine,sampleci-mcp/mcp-server'
_DAILY_B = ('sample_project-storage/s3,sample_project-storage-construction/s3,sample_project-storage/azure,sample_project-storage-construction/azure,'
            'sample_project-arrow-flight/engine,sample_project-auth/test-license-injection,vectordrop-api/test-license-injection,vectordrop-core/test-license-injection')
_DAILY_CL = ['sample_project-cluster-config', 'sample_project-cluster-migration', 'sample_project-cluster-topology', 'sample_project-peer-transport', 'sample_project-redis']
DAILY_FG = {}
for _p, _fs in ([(x, _DAILY_A) for x in ('sampleci-mcp', 'sampleci-inference')] + [(x, _DAILY_B) for x in (
        'sample_project-storage', 'sample_project-storage-construction', 'sample_project-arrow-flight', 'sample_project-auth', 'vectordrop-api', 'vectordrop-core')]):
    DAILY_FG[_p] = [f'cargo test --locked --lib -p {_p} --features {_fs}', f'cargo test --locked -p {_p} --features {_fs} --test $EVERY']
for _p in _DAILY_CL:
    DAILY_FG[_p] = ['cargo test --locked ' + ' '.join('-p ' + x for x in _DAILY_CL) + ' --features ' + ','.join(x + '/cluster-mode' for x in _DAILY_CL)]
for _p, _c in (('sampleci-agent', '--features runner'), ('sampleci-agent', '--features pg --tests'), ('sampleci-nas', '--features test-fakes'),
               ('sampleci-gss', '--features test-support'), ('sampleci-connect', '--features service'), ('sample_project-classify', '--features extractors'),
               ('sample_project-classify-bound', '--features test-fixtures'), ('sample_project-embed-registry', '--features service'),
               ('sample_project-storage', '--features fault-injection'), ('sample_project-storage', '--features monoio-storage --lib'), ('sample_project-inference', '--features live-cc'),
               ('sample_project-storage', '--features azurite-test-endpoint --test azure_integration --test pr_2026_11_09_azurite_oauth_primary_ops_tests'),
               ('ExampleOrg-support-gateway-broker', '--features audit'), ('sample_project-crypto', '--features test-short-key-cache --tests'),
               ('sample_storage-api', '--features s3,azure,monoio-storage,block_compression_zstd,parquet-select,test-hooks --test pr_2026_10_09_s3_cache_generation_tests '
                                 '--test pr_2026_10_12_post_object_folder_lookup_fail_closed_tests --test pr_2026_10_12_s3_wal_pending_write_gate_tests')):
    DAILY_FG.setdefault(_p, []).append(f'cargo test --locked -p {_p} {_c}')
DAILY_FG['sampleci-ner-sidecar'] = ['cargo test --locked --manifest-path ../tools/sampleci-ner-sidecar/Cargo.toml --features provenance,gliner-onnx']
FG_TEST_ATTR = re.compile(r'#\s*\[\s*(?:[A-Za-z_]\w*::)*(?:test|rstest|test_case|sqlx_test)\b|\bproptest!|\bcfg_attr\s*\([^)]*\btest\b')

def fg_unrun(cmd, unit, info):
    """Pure. The gated files in the scope of the step's invocations of unit that did NOT compile with their features, or None
    when any of it cannot be read (no command, a $VAR, an unreadable gate)."""
    if cmd is None or not isinstance(info, dict): return None
    out, hit = set(), False
    for d in fg_invocations(cmd):
        how = fg_targets(d, unit, info['pkg'])
        if how is None: continue
        hit = True
        if d['bad'] or d['barevar']: return None
        on = fg_closure(list(info['table']), info['table']) if d['all'] else _fg_on(d, how, info)
        for p, g in _fg_scope(d, unit, info['files'], info.get('fold'), info).items():
            if g == 'UNREADABLE' and not d['all']: return None
            if not fg_on_ok(g, on, fg_test_ctx(d, unit, p), d['all']): out.add(p)
    return out if hit else None

def fg_daily_runs(unit, info, p):
    """Pure. True when a DAILY_FG command of the crate runs gated file p with its features. A binary's own file (src/main.rs,
    src/bin/**) is run only by a command that names no target."""
    binf = p == unit + '/src/main.rs' or p.startswith(unit + '/src/bin/')
    return any(fg_file_ok(c, unit, info, p) for c in DAILY_FG.get(info['pkg'], ())
               if not (binf and re.search(r' --(lib|test|tests)( |$)', c)))

def fg_case1(unit, info, files, base, cmds, head_text):
    """Pure given head_text(path) -> text|None. (True, note) when the unit's FEATURE-GATE line is case 1 and is dropped, else
    (False, why it stays). cmds: the turned-down steps' commands (None = unreadable, or the change's own gated file)."""
    if base != 'main': return False, f'base is {base}, not main'
    if not isinstance(info, dict): return False, 'its Cargo.toml could not be read'
    gated = set(info['files']) | set(info.get('src', {}).values())
    mine = [f for f in files if f.startswith(unit + '/')]
    if not mine or not cmds: return False, 'nothing to judge'
    for f in mine:
        top = f.startswith(unit + '/tests/') and f.count('/') == unit.count('/') + 2
        if not f.endswith('.rs') or not (top or f.startswith(unit + '/src/')): return False, f'cannot tell what tests {f} belongs to'
        if f in gated: return False, f'the change edits the gated file {f}'
        t = head_text(f)
        if t is None: return False, f'{f} cannot be read at the head'
        if FG_LICENSE_USE.search(t): return False, f'{f} uses the licence harness'
        if re.search(r'#\s*!\s*\[\s*cfg[^\]]*\bfeature\s*=', t): return False, f'{f} has a file-level feature gate'
        if re.search(r'\bfeature\s*=\s*"', t) and FG_TEST_ATTR.search(t): return False, f'{f} has both tests and a feature gate, so an edited test may be gated'
    if info['pkg'] not in DAILY_FG: return False, f"{info['pkg']} is not covered by the daily run on main"
    unrun = set()
    for c in cmds:
        u = fg_unrun(c, unit, info)
        if u is None: return False, 'a turned-down step could not be read'
        unrun |= u
    if not unrun: return False, 'no gated file was found that a step left out'
    bad = sorted(p for p in unrun if not fg_daily_runs(unit, info, p))
    if bad: return False, f'the daily run on main does not run {bad[0]}' + (f' (+{len(bad) - 1} more)' if len(bad) > 1 else '')
    return True, f'the change edits none of the {len(unrun)} gated file(s) its steps left out, and the daily run on main runs them all'

# XO 5 Dec (after the release-35 cut; #85708 needed receipts for it; observer 09:25 form): an IMAGE CHECKER is classified
# by PATH alone: deploy/packer/scripts/**/check-*.sh (the bake runs these against `/`, so run bare they check the build host,
# not an image; no text read, so no read of the checker can fail open). It is credited ONLY through the fixture gates
# scripts/local-gates.tsv names for it: every row whose applies-when "glob:" list names its path. Paths compare normalised
# (strip, os.path.normpath) both ways; a wildcard (deploy/packer/**) does not name it; the checker's own row and any gate
# that is itself an image checker never count. Each named gate needs a green gate row at the head; an unreadable
# local-gates.tsv, no named gate (the reason says what to add) or a red/missing row refuses. Pure: rr/test-signer-imagechecker.sh.
IMAGE_CHECKER_DIR = 'deploy/packer/scripts/'
def _npath(p): return os.path.normpath(p.strip())
def is_image_checker(path):
    p = _npath(path); b = os.path.basename(p)
    return p.startswith(IMAGE_CHECKER_DIR) and b.startswith('check-') and b.endswith('.sh')

def local_gates_naming(path, tsv):
    """Pure. The gate scripts (column 1, normalised) whose applies-when (column 3) is a glob: list naming `path`."""
    me, out = _npath(path), []
    for l in tsv.splitlines():
        if not l.strip() or l.startswith('#'): continue
        c = l.split('\t')
        if len(c) < 3 or not c[2].startswith('glob:'): continue
        g = _npath(c[0])
        if g == me or is_image_checker(g) or gate_row_label(g) == gate_row_label(me): continue   # itself / another checker
        if me in [_npath(i) for i in c[2][5:].split(',') if i.strip()]: out.append(g)
    return list(dict.fromkeys(out))

def image_checker_t(unit, newest, logs, head_text):
    """(None, None) when unit is not an image checker; else (need, notes)."""
    if not is_image_checker(unit): return None, None
    tsv = head_text('scripts/local-gates.tsv') if head_text else None
    if tsv is None: return [f'T: unit {unit} is an image checker and scripts/local-gates.tsv could not be read at this head: refuse'], []
    gates = local_gates_naming(unit, tsv)
    if not gates: return [f'T: unit {unit} is an image checker (deploy/packer/scripts/check-*.sh, never run bare) and no scripts/local-gates.tsv row names it: add a fixture gate row whose applies-when glob: list names {unit}: refuse'], []
    miss = [g for g in gates if not arm_notrun_covered(g, newest, logs)]
    if miss: return [f'T: unit {unit}: image checker: no green gate row T:{gate_row_label(g)} at this head (local-gates.tsv names it for the checker)' for g in miss], []
    return [], [f'OWN-T: {unit} image checker credited through ' + ', '.join(f'T:{gate_row_label(g)}' for g in gates) + ' (local-gates.tsv names it; never run bare)']

# r37 item 4 (XO ruling 6 Dec, #85767; waiver to 15 Dec): tools/lakekeeper-fips (lock, patches, deny.toml: no Cargo.toml, no in-repo
# workspace) is tested by building it: the NEWEST T:lk-build step at the head must be rc 0, run as exactly LK_CMD right after the launcher
# (collector @@LK cmdok), print the dist binary's PASS line and no other verdict, and its row header names no GLOBAL deny word and none of
# the two scripts' own overrides (env census of build-lakekeeper.sh 2d69075f and check-lakekeeper-fips-binary.sh dc9d2f40).
LK_UNIT, LK_LABEL = 'tools/lakekeeper-fips', 'T:lk-build'
LK_DENY = ['LAKEKEEPER_FIPS_DIR', 'LAKEKEEPER_WORK_DIR', 'LAKEKEEPER_CRATES_URL', 'LAKEKEEPER_FIPS_VARIANT', 'VARIANT', 'LK_COMMIT',
           'RUSTUP_TOOLCHAIN', 'CARGO_BUILD_JOBS', 'LK_FIPS_MIN_SYMBOLS_OVERRIDE']
def lk_fips_t(newest, logs):
    """Pure. (need, notes) for the tools/lakekeeper-fips unit."""
    u = LK_UNIT; nw = newest.get(LK_LABEL) if isinstance(newest, dict) else None   # L9 7 Dec: rows_verdict returns 0 when there is no job log (crashed rounds 167-195)
    if not nw: return [f'T: unit {u}: no {LK_LABEL} step at this head (its test is the build: scripts/build-lakekeeper.sh + check-lakekeeper-fips-binary.sh)'], []
    rc, f = nw[0], nw[1]; L = logs.get(f) or {}; lk = L.get('lk')
    if rc != 0: return [f'T: unit {u}: the newest {LK_LABEL} step at this head is rc {rc} ({f})'], []
    if not lk: return [f'T: unit {u}: {f} {LK_LABEL}: its command and verdict lines were not read'], []
    if lk['cmdok'] != 1: return [f'T: unit {u}: {f} {LK_LABEL} is not exactly the pinned build-and-check command (the first step of the row, launcher preamble then the command, nothing else; no cd, function, source or trap in the header)'], []
    if lk['ch'] or lk['rd'] < 1: return [f'T: unit {u}: {f} {LK_LABEL} did not build fresh: {lk["rd"]} "binary ready" line(s), {lk["ch"]} "Cached binary OK" line(s) (needs >= 1 and 0)'], []
    if lk['sn'] or lk['sp'] < 1: return [f'T: unit {u}: {f} {LK_LABEL} prints {lk["sp"]} dist PASS line(s) and {lk["sn"]} non-PASS verdict line(s) (needs >= 1 and 0)'], []
    if L.get('gw') is None: return [f'T: unit {u}: {f}: the row header words were not read'], []
    hit = sorted(w for w in L['gw'] if w == 'BASH_FUNC_EXPORTED' or any((d.endswith('*') and w.startswith(d[:-1])) or w == d for d in GATE_ENV_DENY_GLOBAL + LK_DENY))
    if hit: return [f'T: unit {u}: {f}: the row header names {",".join(hit[:6])}, which can change the build or its check: refuse'], []
    return [], [f'OWN-T: {u} built and FIPS-checked at this head: {f} {LK_LABEL} (XO ruling 6 Dec)']

# L9 11 Dec (XO minute 14:5xZ + observer YES, -54's finding on #86202/#85737): LANE-OWN. A T:check-tests-lane gate row at a head
# that changes only the lane's own files has no crate to test (NOTHING-TO-RUN rc 3, credited only by the backend-scope rule), so
# a scripts-only change to the lane itself could never be credited. When EVERY changed path is a lane-own file (or a .claude/**.md
# doc, or scripts/local-gates.tsv), the lane's own real test -- the newest T:test-check-tests-lane gate row at this head, green
# under the strict self-test map, with at least LANE_OWN_MIN[pr] checks (default: main's copy) -- credits check-tests-lane.sh and
# check-tests-lane-select.py. Any other changed path keeps the real tl row; check-tests-lane-readers.py keeps its own gate.
LANE_OWN_RE = re.compile(r'scripts/(?:check-tests-lane\.sh|check-tests-lane-select\.py|check-tests-lane-[A-Za-z0-9_-]+\.tsv|check-tests-lane-readers\.py|test-check-tests-lane\.sh)')
LANE_OWN_EXTRA = ('scripts/local-gates.tsv',)
LANE_OWN_CREDITED = ('scripts/check-tests-lane.sh', 'scripts/check-tests-lane-select.py')
LANE_OWN_SELFTEST = 'scripts/test-check-tests-lane.sh'
LANE_OWN_MIN = {'16202': 105, '15737': 93, '16208': 131}   # XO minute: each head's arm count (checks on its green row)
LANE_OWN_MIN_DEFAULT = 92   # main a8fcaac1's copy (L2 4b770698: 92 arms); a PR not listed needs at least main's count
# Observer ruling 11 Dec (delegated; not the Captain's words), via XO: the stub-cargo self-test alone is not enough. LANE-OWN also
# needs the newest T:check-tests-lane-smoke row at the head green: rr/tl-smoke.sh (pinned by sha256 below; unpinned or changed =
# refuse) runs the HEAD's check-tests-lane.sh with REAL cargo over one synthetic commit to one small backend crate, and ends on
# its exact verdict line; ran>0 is checked against the step's own cargo summaries (@@V tot), and a head whose lane prints
# TL-SCOPE must report a TL-SCOPE mode (narrow|whole|lib), a head without it mode=none.
LANE_SMOKE_SCRIPT = RR + '/tl-smoke.sh'
LANE_SMOKE_LABEL = 'T:check-tests-lane-smoke'   # L6's launcher label (GATE-CMD T:check-tests-lane-smoke rr/tl-smoke.sh <head40>); its @@V tot is read by this label
LANE_SMOKE_SHA256 = '0000000000000000000000000000000000000000000000000000000000000000'   # L9 read L6's rr/tl-smoke.sh 11 Dec (3885 bytes); a change refuses until re-read and re-pinned
LANE_SMOKE_FINAL = re.compile(r'TL-SMOKE VERDICT=PASS crate=([A-Za-z0-9_-]+) file=(\S+) mode=(narrow|whole|lib|none) ran=([1-9][0-9]*)')

def lane_smoke_pin_ok():
    """(ok, why): the live rr/tl-smoke.sh matches LANE_SMOKE_SHA256."""
    if not LANE_SMOKE_SHA256: return False, 'rr/tl-smoke.sh is not pinned in the signer yet'
    try:
        import hashlib; h_ = hashlib.sha256(open(LANE_SMOKE_SCRIPT, 'rb').read()).hexdigest()
    except OSError as e_: return False, f'rr/tl-smoke.sh cannot be read ({type(e_).__name__})'
    return (True, 'pinned') if h_ == LANE_SMOKE_SHA256 else (False, f'rr/tl-smoke.sh sha256 {h_[:12]} is not the pinned {LANE_SMOKE_SHA256[:12]}')

def lane_smoke_credit(newest, logs, head_text=None, pin_ok=None):
    """(ok, why). The newest T:check-tests-lane-smoke row at this head: rc 0, exactly one tl-smoke.sh GATEEV with rc 0 and the exact
    verdict final line, the step's own executed-test count >= 1, the mode rule, and the pinned script."""
    po, pw = (pin_ok or lane_smoke_pin_ok)()
    if not po: return False, pw
    n = newest.get(LANE_SMOKE_LABEL) if isinstance(newest, dict) else None
    if not n: return False, f'no {LANE_SMOKE_LABEL} row at this head (the real-cargo smoke, observer 11 Dec)'
    if n[0] != 0: return False, f'the newest {LANE_SMOKE_LABEL} row is red (rc={n[0]}, {n[1]})'
    evs = [ev for k_, ev in (logs.get(n[1], {}).get('gateev', {}) or {}).items() if os.path.basename(k_) == 'tl-smoke.sh']
    if len(evs) != 1: return False, f'{n[1]}: {len(evs)} tl-smoke.sh GATEEV record(s) (exactly one)'
    ev = evs[0]
    if ev.get('rc') != 0: return False, f'{n[1]}: tl-smoke.sh rc={ev.get("rc")}'
    fin = re.sub(r'\x1b\[[0-9;]*[A-Za-z]', '', ev.get('final', '') or '').replace('\r', '').strip()
    m = LANE_SMOKE_FINAL.fullmatch(fin)
    if not m: return False, f'{n[1]}: final line is not the exact TL-SMOKE PASS line ({fin[:90] or "none"})'
    tot_ = ((logs.get(n[1], {}).get('tc', {}) or {}).get(LANE_SMOKE_LABEL) or {}).get('tot')
    if (tot_ or 0) < 1: return False, f'{n[1]}: the step counted no executed test (cargo summaries under {LANE_SMOKE_LABEL}), whatever the line says'
    txt = head_text('scripts/check-tests-lane.sh') if head_text else None
    if txt is None: return False, 'scripts/check-tests-lane.sh at this head could not be read (mode rule)'
    want = ('narrow', 'whole', 'lib') if 'TL-SCOPE' in txt else ('none',)
    if m.group(3) not in want: return False, f'{n[1]}: smoke mode={m.group(3)}, this head\'s lane needs {"|".join(want)}'
    return True, f'smoke {n[1]} crate={m.group(1)} mode={m.group(3)} ran={m.group(4)} tests={tot_}'

# L9 12 Dec (optimiser pick (b) 04:04Z, observer agrees; #86304): scripts/test-feature-policy.tsv is read by scripts/build_train.py
# too, so it is not a lane-own file. It counts as one for LANE-OWN ONLY when its diff changes nothing but the reason text (column 4,
# 1-based) of existing rows: the same lines in the same order, every non-row line byte-identical, and in each row columns 1-3 and
# 5+ byte-identical, at the merge-base and the head; the header (first non-comment line) byte-identical and every changed row's new
# reason non-blank (check-tests-lane.sh:589+ reads both). Unreadable at either side, or any other change, = not lane-own (normal rules).
FEATURE_POLICY_TSV = 'scripts/test-feature-policy.tsv'

def feature_policy_reason_only(base_txt, head_txt):
    """Pure. (True, why) when head_txt differs from base_txt only in column 4 (tab-separated, 1-based) of row lines; else (False, why)."""
    if not isinstance(base_txt, str) or not isinstance(head_txt, str) or not base_txt or not head_txt:
        return False, f'{FEATURE_POLICY_TSV} could not be read at the merge-base and the head'
    bl, hl = base_txt.split('\n'), head_txt.split('\n')
    if len(bl) != len(hl): return False, f'{FEATURE_POLICY_TSV}: {len(bl)} lines at the merge-base, {len(hl)} at the head (row set changed)'
    n = 0
    hdr = next((i for i, b_ in enumerate(bl, 1) if b_.strip() and not b_.lstrip().startswith('#')), None)   # optimiser read: the reader's HEADER line
    for i, (b_, h_) in enumerate(zip(bl, hl), 1):
        if b_ == h_: continue
        if i == hdr: return False, f'{FEATURE_POLICY_TSV}:{i} is the header line (crate, feature, decision, reason) and changed'
        bc, hc = b_.split('\t'), h_.split('\t')
        if b_.lstrip().startswith('#') or h_.lstrip().startswith('#') or len(bc) < 4 or len(hc) < 4:
            return False, f'{FEATURE_POLICY_TSV}:{i} changed and is not a row whose reason column alone changed'
        if bc[:3] != hc[:3] or bc[4:] != hc[4:]:
            return False, f'{FEATURE_POLICY_TSV}:{i} changes a column other than the reason (column 4)'
        if not hc[3].strip(): return False, f'{FEATURE_POLICY_TSV}:{i}: the new reason is blank (the lane reader needs it non-empty)'
        n += 1
    return True, f'{FEATURE_POLICY_TSV}: reason text only ({n} row(s))'

def lane_own_files(files, base_text=None, head_text=None):
    """(lane-own file list, note or None). Drops FEATURE_POLICY_TSV from files when its change is reason-only (so lane_own_only
    can hold); otherwise returns files unchanged. Pure but for the two readers."""
    if FEATURE_POLICY_TSV not in files: return files, None
    try:
        ok, why = feature_policy_reason_only(base_text(FEATURE_POLICY_TSV) if base_text else None, head_text(FEATURE_POLICY_TSV) if head_text else None)
    except (UnicodeDecodeError, ValueError, OSError) as e_:
        ok, why = False, f'{FEATURE_POLICY_TSV} could not be read ({type(e_).__name__})'
    return ([f for f in files if f != FEATURE_POLICY_TSV], why) if ok else (files, None)

def lane_own_only(files):
    """Pure. True when files is non-empty and every path is a lane-own file, scripts/local-gates.tsv, or a .claude/**.md doc."""
    return bool(files) and all(LANE_OWN_RE.fullmatch(f) or f in LANE_OWN_EXTRA or (f.startswith('.claude/') and f.endswith('.md')) for f in files)

def lane_own_credit(newest, logs, pr=None, head_text=None, pin_ok=None):
    """Pure. (True, note) when the newest T:test-check-tests-lane row at this head is rc 0 and its GATEEV for the self-test is
    credited by gate_evidence (strict map: exact 'SELF-TEST PASS (N arms)', sbad 0, src=repo) with checks >= the minimum; else (False, why)."""
    mn = LANE_OWN_MIN.get(str(pr), LANE_OWN_MIN_DEFAULT)
    n = newest.get('T:' + gate_row_label(LANE_OWN_SELFTEST)) if isinstance(newest, dict) else None
    if not n: return False, f'no T:{gate_row_label(LANE_OWN_SELFTEST)} gate row at this head (min {mn} checks)'
    if n[0] != 0: return False, f'the newest T:{gate_row_label(LANE_OWN_SELFTEST)} row is red (rc={n[0]}, {n[1]})'
    ev = (logs.get(n[1], {}).get('gateev', {}) or {}).get(LANE_OWN_SELFTEST)
    if not ev: return False, f'no GATEEV for {LANE_OWN_SELFTEST} in {n[1]}'
    c, w = gate_evidence(ev)
    if c < 1: return False, f'{n[1]}: {w}'
    if (ev.get('checks') or 0) < mn: return False, f'{n[1]}: {ev.get("checks") or 0} check line(s), needs at least {mn} (LANE_OWN_MIN)'
    so_, sw_ = lane_smoke_credit(newest, logs, head_text, pin_ok)
    if not so_: return False, f'self-test {n[1]} green, but {sw_}'
    return True, f'{n[1]} checks={ev.get("checks")} >= {mn}; {sw_}'

# L9 14 Dec NXONLY (.58; observer ruling 09:36-09:37 AEDT via XO, delegated): a changed sample_project-api TEST PROGRAM file,
# backend/crates/sample_project-api/tests/<x>.rs or tests/<x>/main.rs, present at the head, is credited as "its own test ran"
# ONLY by a nextest PASS of its own in a green newest step: the collector key NX:sample_project-api::<x> (a pre-fold binary) or
# NXFOLD:<x> (a nextest PASS id under an api_NN fold program, no other status for <x>; .55 NXFOLD). An in-process cargo
# green no longer credits it, including the cargo fold path FOLD:<x> ('=== fold stem' + 'test result'); a NEXTEST-FALLBACK
# step is such a cargo step, so it refuses. Helper modules (tests/common/**, any tests/<dir>/*.rs other than main.rs) and
# other crates are unchanged. No grandfathering. Additive: it only ADDS reasons. Pure: stage-nxonly/test-nxonly.py.
NXONLY_CRATE = 'sample_project-api'
_NXONLY_RE = re.compile(r'backend/crates/sample_project-api/tests/(?:([A-Za-z0-9_]+)\.rs|([A-Za-z0-9_]+)/main\.rs)')

def api_test_programs(files, head_has):
    """Pure but for head_has. Sorted program names of the changed sample_project-api test program files present at the head."""
    out = set()
    for f in files or []:
        m = _NXONLY_RE.fullmatch(f)
        if not m: continue
        try:
            if not head_has(f): continue
        except Exception: pass   # cannot tell: keep it (fail closed: it then needs its nextest PASS)
        out.add(m.group(1) or m.group(2))
    return sorted(out)

def nxonly_t(files, newest, logs, head_has):
    """Pure but for head_has. (need, notes): each program from api_test_programs needs a green newest step whose @@UB shows
    NX:sample_project-api::<x> >= 1 or NXFOLD:<x> >= 1."""
    need, notes = [], []
    for x in api_test_programs(files, head_has):
        cred = None
        for lab, ent in sorted((newest or {}).items()):
            try: rc, f = ent[0], ent[1]
            except (TypeError, IndexError): continue
            if rc != 0: continue
            ub = ((logs or {}).get(f, {}).get('ub') or {}).get(lab) or {}
            n = sum(c for k, c in ub.items() if k.startswith('NX:') and _tnorm(k[3:].partition('::')[0]) == _tnorm(NXONLY_CRATE)
                    and _tnorm(k[3:].partition('::')[2]) == _tnorm(x)) + (ub.get('NXFOLD:' + x, 0) or 0)
            if n >= 1: cred = f'{lab} in {os.path.basename(f)} ({n} nextest PASS)'; break
        fp = f'backend/crates/sample_project-api/tests/{x}.rs'
        if cred: notes.append(f'NXONLY: {fp} ran under nextest: {cred}')
        else: need.append(f'T: NXONLY: {fp}: no nextest PASS of its own at this head (an in-process cargo green does not credit a sample_project-api test file; observer 14 Dec)')
    return need, notes

def t_own(files, logs, newest, b2u, p2u, has_dir, paths, grep_hit, head_has, serves=None, head_text=None, feat=None, base_text=None, pr=None):
    """Pure given its inputs. (reasons, notes) for the own-tests T rule. head_text(path) -> the file's text at the head or None.
    feat = None (no feature-gate rule) or dict(req={unit: fg_crate info}, ok=f(log, label, unit) -> None|why, near={})."""
    need, notes = [], []
    if serves is None:   # r37 item 2 (XO MAJOR, #85899): the call in main never passed serves, so no unit outside scripts/ was ever credited
        try: serves = dict(l.split()[:2] for l in open(RR + '/script-serves.txt') if len(l.split()) >= 2 and not l.startswith('#'))
        except OSError: serves = {}
    if deny_cfg_only(files) and head_text and base_text:   # XO ruling 9 Dec (b), #85768: the deny-config rule
        dn_, dno_, files = deny_cfg_t(files, newest, logs, paths, head_text, base_text); need += dn_; notes += dno_
    lo_files, lo_tsv = lane_own_files(files, base_text, head_text)   # L9 12 Dec (optimiser (b) + observer): reason-only feature-policy edits
    if lane_own_only(lo_files):   # L9 11 Dec (XO minute + observer YES): LANE-OWN, see lane_own_credit
        if lo_tsv: notes.append(f'LANE-OWN: {lo_tsv}, so it does not take the change out of LANE-OWN')
        lo_ok, lo_why = lane_own_credit(newest, logs, pr, head_text)
        for u in [f for f in files if f in LANE_OWN_CREDITED]:
            if lo_ok: notes.append(f'LANE-OWN T: {u} covered by the lane\'s own green self-test row T:{gate_row_label(LANE_OWN_SELFTEST)} ({lo_why})')
            else: need.append(f'T: lane-own PR: {u} needs a green T:{gate_row_label(LANE_OWN_SELFTEST)} gate row at this head ({lo_why})')
        files = [f for f in files if f not in LANE_OWN_CREDITED]
    ev_x = [f for f in files if T_EVID_RE.fullmatch(f) and f.endswith(T_CODE_EXT)]
    if ev_x: notes.append(f'EVIDENCE-EXEMPT: {len(ev_x)} file(s) under Documentation/**/evidence/** need no unit test (XO standing minute 12 Dec): ' + ', '.join(ev_x[:4]) + (' …' if len(ev_x) > 4 else ''))
    for unit, kind in sorted(t_units(files).items()):
        if unit == LK_UNIT:   # r37 item 4 (XO ruling 6 Dec, #85767)
            ln, lo = lk_fips_t(newest, logs); need += ln; notes += lo; continue
        if kind == 'script':
            ap, sn, so = scripts_only_t([unit], head_has, newest, logs, serves, head_text) if unit.startswith('scripts/') else (False, [], [])
            if ap: need += sn; notes += so; continue
            icn, ico = image_checker_t(unit, newest, logs, head_text)
            if icn is not None: need += icn; notes += ico; continue
            b = os.path.basename(unit); stem = b.rsplit('.', 1)[0]; d = os.path.dirname(unit)
            cands = [unit] if (b.startswith(('test-', 'check-')) or stem.endswith('-test')) else [f'{d}/test-{stem}.sh', f'{d}/{stem}-test.sh', f'scripts/test-{stem}.sh']
            tgt = next((c for c in cands if head_has(c)), None) or (serves or {}).get(unit)
            if not tgt: need.append(f'T: unit {unit} has no tests'); continue
            if arm_notrun_covered(tgt, newest, logs): notes.append(f'OWN-T: {unit} covered by a green gate row T:{gate_row_label(tgt)}')
            else: need.append(f'T: unit {unit}: no green gate row T:{gate_row_label(tgt)} at this head (its own test)')
            continue
        if kind == 'other' and E2E_BROWSER_RE.match(unit): notes.append(f'E2E-BROWSER: {unit} is an e2e browser spec or helper: no row by ruling ({E2E_RULING})'); continue
        if kind == 'other' and os.path.basename(unit) == 'Cargo.lock':   # XO 9 Dec + observer 06:10Z lockfile proof (#86108)
            ln, lo = lockfile_t(unit, newest, logs); need += ln; notes += lo; continue
        if kind == 'other': need.append(f'T: unit {unit} has no tests (no rule maps it to a test row)'); continue
        if not t_unit_has_tests(unit, kind, paths, has_dir, grep_hit):
            # LKTOOL, L9 24 Dec (L6's question on #89273 and #89507): t_units names tools/<x>/Cargo.lock by its tool, so a tool with
            # no tests of its own whose ONLY changed file is its lock never reached the lockfile proof above. The same proof, unchanged.
            if kind == 'tool' and [f for f in files if f.startswith(unit + '/')] == [unit + '/Cargo.lock']:
                ln, lo = lockfile_t(unit + '/Cargo.lock', newest, logs); need += ln; notes += lo; continue
            need.append(f'T: unit {unit} has no tests'); continue
        if feat is not None: feat['files'] = files   # XO 6 Dec MUST-RUN: the change's file list
        ok, ev = t_unit_tested(unit, kind, logs, b2u, p2u, feat)
        if ok: notes.append(f'OWN-T: {unit} tested: {ev}' + (' (feature gates covered)' if feat and unit in feat['req'] else ''))
        elif feat and feat['near'].get(unit) and (lambda r_: (r_[0], notes.append(f'FG-CASE1: {unit}: FEATURE-GATE line ' + ('dropped' if r_[0] else 'kept') + f': {r_[1]}'))[0])(
                feat['case1'](unit) if callable(feat.get('case1')) else (False, 'no case-1 reader')): pass
        elif feat and feat['near'].get(unit):
            nr = feat['near'][unit]; pk, fs, ts = fg_missing(unit, feat['req'].get(unit), files)
            feat.setdefault('missing', []).append(dict(crate=unit, pkg=pk, features=fs, tests=ts))   # XO 6 Dec: FEATURE-GATE-MISSING (read-only output)
            need.append(f'T: unit {unit}: no green step at this head ran a test of it with the features its gated test files need '
                        f'(FEATURE-GATE, XO 6 Dec) [' + '; '.join(nr) + ']')   # r37 item 5: the full list
        else: need.append(f'T: unit {unit}: no green step at this head ran a test of it')
    return need, notes

# XO 5 Dec GO (#85678 turned integration red on clippy-api: a tests-only .rs change was credited by a green TEST step and no
# row at its head ran clippy). CLIPPY RULE: every unit backend/crates/<c> or tools/<x> with a changed .rs file (tests/*.rs
# included) needs a GREEN step at the head whose command, read from that row log's own launch header (@@CL), is exactly ONE
# `cargo clippy` call that (1) has --all-targets (the failing row's scope), (2) denies warnings after `--` (-D warnings /
# -Dwarnings / --deny warnings) with no lint loosened there (-A/-W/--allow/--warn/--cap-lints), and (3) covers the unit:
# -p/--package <its package> (not --exclude'd), or --manifest-path <the unit's Cargo.toml> (../tools/<x>, crates/<c>,
# backend/crates/<c>) with no cd/pushd before it other than the launcher's first "cd backend;" (review HIGH 3: the shell's cwd
# carries across steps). A call with neither credits nothing (review HIGH 3: the workspace form is dropped). (4) The call is
# WIRED (review HIGH 1+2): it sits at a command position ("; ", "&& ", "then ", "do " before it; never inside echo/comment
# text) and is followed only by redirections (and at most one "&& echo <plain words>", which runs only when clippy exits 0) and
# then the launcher's "; r=$?", so the step rc is 0 only when clippy's is (a pipe, ||, any other && or ; credits nothing). Anything unreadable ($VAR/backquote in the call, two calls in one step, an absolute
# manifest path) credits nothing. backend/vendor/** (third-party, workspace-excluded) and .rs outside those units are not
# clippy units (the own-tests rule still grades them). A red step never credits; R grades red steps. Pure: test-signer-clippy.sh.
CLIPPY_LOOSE = ('-A', '-W', '--allow', '--warn', '--cap-lints', '--force-warn')

def clippy_rs_units(files):
    """Pure. The clippy units of a PR: backend/crates/<c> or tools/<x> holding a changed .rs file."""
    return sorted({m.group(1) for f in files if f.endswith('.rs') for m in [re.match(r'(backend/crates/[^/]+|tools/[^/]+|keyservice/crates/[^/]+)/', f)] if m})

def clippy_scope(cmd):
    """Pure. The scope of ONE `cargo clippy ...` call, or None when it cannot be read."""
    toks = [t.strip('\'"') for t in cmd.split()]
    if toks[:2] != ['cargo', 'clippy'] or any('$' in t or '`' in t for t in toks): return None
    i = toks.index('--') if '--' in toks else len(toks)
    pre, post = toks[2:i], toks[i + 1:]
    sc = dict(pkgs=set(), excl=set(), manifest=None, all_targets=False, deny=False, loose=False); k = 0
    while k < len(pre):
        t = pre[k]; nx = pre[k + 1] if k + 1 < len(pre) else None
        if t in ('-p', '--package', '--manifest-path', '--exclude') and nx is None: return None
        if t in ('-p', '--package'): sc['pkgs'].add(nx); k += 2; continue
        if t == '--exclude': sc['excl'].add(nx); k += 2; continue
        if t == '--manifest-path': sc['manifest'] = nx; k += 2; continue
        if t.startswith('--package='): sc['pkgs'].add(t.split('=', 1)[1])
        elif t.startswith('--exclude='): sc['excl'].add(t.split('=', 1)[1])
        elif t.startswith('--manifest-path='): sc['manifest'] = t.split('=', 1)[1]
        elif re.fullmatch(r'-p[A-Za-z0-9_-]+', t): sc['pkgs'].add(t[2:])
        elif t == '--all-targets': sc['all_targets'] = True
        k += 1
    for j, t in enumerate(post):
        nx = post[j + 1] if j + 1 < len(post) else None
        if (t in ('-D', '--deny') and nx == 'warnings') or t in ('-Dwarnings', '--deny=warnings'): sc['deny'] = True
        if t in CLIPPY_LOOSE or re.match(r'(-A|-W|--allow=|--warn=|--cap-lints=|--force-warn=)\S', t): sc['loose'] = True
    return sc

def clippy_covers(sc, p2u, has_cd):
    """Pure. The units ONE clippy call lints with the full scope (empty when it is not a full-scope call)."""
    if sc is None or not sc['all_targets'] or not sc['deny'] or sc['loose']: return set()
    if sc['pkgs']: return {p2u[x] for x in sc['pkgs'] - sc['excl'] if x in p2u}
    if sc['manifest']:
        mp = sc['manifest']
        if mp.startswith('/') or has_cd: return set()
        while mp.startswith(('../', './')): mp = mp[3:] if mp.startswith('../') else mp[2:]
        m = re.fullmatch(r'(?:backend/)?crates/([^/]+)/Cargo\.toml', mp) or None
        if m: return {'backend/crates/' + m.group(1)}
        m = re.fullmatch(r'(tools/[^/]+|keyservice/crates/[^/]+)/Cargo\.toml', mp)
        return {m.group(1)} if m else set()
    return set()   # review HIGH 3: no -p and no --manifest-path (the cwd's workspace) credits nothing

def fg_clippy_why(cmd, unit, info, files):
    """Pure. XO 6 Dec FEATURE-GATE H3: None when the ONE cargo clippy call in cmd compiles every CHANGED gated file of unit
    (fg_why's reading of the call as if it were a test run: features, defaults, --all-features, -p/--manifest-path; test
    target = --all-targets/--tests), else the reason. A crate whose gates its defaults turn on needs nothing unless the call
    drops the defaults. Read-only reuse of fg_invocations (clippy's own `-- -D warnings` tail is not read)."""
    if not isinstance(info, dict): return 'its Cargo.toml [features] could not be read (fail closed)'
    fs = set(files or ()); srcm = info.get('src', {})
    gch = {p: g for p, g in info['files'].items() if p in fs or srcm.get(p) in fs}
    if not gch: return None
    ds = [d for d in fg_invocations(re.sub(r'\bcargo\s+clippy\b', 'cargo test', cmd, count=1)) if fg_targets(d, unit, info['pkg'])]
    if info.get('dflt_only') and ds and not any(d['nodef'] or d['barevar'] for d in ds): return None
    if not ds: return 'the clippy call cannot be read for this crate (fail closed)'
    for d in ds:
        how = fg_targets(d, unit, info['pkg']); allon = fg_closure(list(info['table']), info['table'])
        on = allon if d['all'] else _fg_on(d, how, info); bad = []
        for p, g in sorted(gch.items()):
            if p.startswith(unit + '/tests/') and not d['alltgt']: bad.append(p); continue
            if not fg_on_ok(g, on, bool(d['alltgt']), d['all']): bad.append(p)
        if not bad: return None
    g0 = gch[bad[0]]
    want = sorted({f for f, w in fg_feats(g0.ast) if w}) if isinstance(g0, FGX) else (['ALL'] if g0 == 'UNREADABLE' else sorted(g0))
    return f'{len(bad)} changed gated file(s) do not compile in it, e.g. {bad[0]} ({g0!r}); a row that clears it: cargo clippy -p {info["pkg"]} --all-targets' + (f' --features {",".join(want)}' if want and want != ['ALL'] else '') + ' -- -D warnings'

# Captain 12 Dec 07:11:46Z ("yes, option 1", in the optimiser session; /var/tmp/bt-narrow-stage/LINT-AT-CUT-ORDER.md): lint
# moves to the release cut and the scheduled main/int rows. With the flag file CLIPPY_AT_CUT_FLAG present, the CLIPPY RULE adds
# NO reason for a missing clippy step; a clippy step that RAN red on the unit still refuses (a known red is never ignored); and
# FEATURE-GATE H3 is met by a green TEST or CHECK build of the changed gated files (fg_build_why), never by clippy. Without the
# flag, t_clippy is byte-for-byte the rule above. Pure: stage-cac/test-signer-clippy-at-cut.sh.
CLIPPY_AT_CUT_FLAG = RR + '/CLIPPY-AT-CUT'
def clippy_at_cut():
    return os.path.exists(CLIPPY_AT_CUT_FLAG)

def fg_build_why(unit, info, files, logs, cmdf):
    """Pure given cmdf(log, label)->step command|None. CLIPPY-AT-CUT's H3: None when every CHANGED gated file of unit
    compiles, with its features on, in some GREEN step at the head that is a cargo test/nextest call (fg_file_ok) or a
    `cargo check` call (read as H3 reads a clippy call, so a tests/ file needs --all-targets/--tests), else the reason. A
    crate whose gates its defaults turn on needs nothing (as H3: the default build compiles them). Fail closed on unreadable info."""
    if not isinstance(info, dict): return 'its Cargo.toml [features] could not be read (fail closed)'
    fs = set(files or ()); srcm = info.get('src', {})
    left = {p for p in info['files'] if p in fs or srcm.get(p) in fs}
    if not left or info.get('dflt_only'): return None
    for f, v in sorted(logs.items()):
        for lab in sorted({l for l, rc in v.get('steps', []) if rc == 0}):
            cmd = cmdf(f, lab) if cmdf else None
            if not cmd: continue
            if re.search(r'\bcargo\s+check\b', cmd):
                ck = re.sub(r'\bcargo\s+check\b', 'cargo clippy', cmd, count=1)
                left = {q for q in left if fg_clippy_why(ck, unit, info, [q]) is not None}
            left = {q for q in left if not (fg_file_ok(cmd, unit, info, q) or fg_src_built(cmd, unit, info, q))}
            if not left: return None
    return f'{len(left)} changed gated file(s) compile in no green test/check step at this head, e.g. {sorted(left)[0]} (CLIPPY-AT-CUT: a gated change needs a test or check build with its features, not clippy)'

def fg_src_built(cmd, unit, info, q):
    """Pure. CLIPPY-AT-CUT: True when src/ file q compiles in some cargo test/nextest invocation of cmd that targets the crate
    (a --test selector still builds the lib, as a non-test build: cfg(test) off for q), with q's gate on. tests/ files: False
    (fg_file_ok judges them). An any()/not() gate counts only under --all-features (as fg_file_ok)."""
    if not q.startswith(unit + '/src/') or not isinstance(info, dict): return False
    g = info['files'].get(q)
    for d in fg_invocations(cmd):
        how = fg_targets(d, unit, info['pkg'])
        if how is None: continue
        on = fg_closure(list(info['table']), info['table']) if d['all'] else _fg_on(d, how, info)
        if isinstance(g, FGX):
            if fg_eval(g.ast, on, fg_test_ctx(d, unit, q)): return True
        elif d['all'] or (g != 'UNREADABLE' and g is not None and g <= on): return True
    return False

def t_clippy(files, logs, p2u, freq=None, at_cut=False, cmdf=None):
    """Pure given its inputs. (reasons, notes) for the clippy rule. freq (XO 6 Dec FEATURE-GATE H3): the crates' gate info.
    at_cut (Captain 12 Dec, the CLIPPY-AT-CUT flag): see CLIPPY_AT_CUT_FLAG above; cmdf = step_cmd (H3 by test/check build)."""
    if at_cut: return t_clippy_at_cut(files, logs, p2u, freq, cmdf)
    need, notes = [], []
    for unit in clippy_rs_units(files):
        hit, near = None, []
        for f, v in sorted(logs.items()):
            st = dict(v.get('steps', []))
            for lab, (n, cd, wired, cmd) in sorted(v.get('cl', {}).items()):
                if lab not in st: continue
                where = f'{os.path.basename(f)} {lab}'
                if n != 1: near.append(f'{where}: {n} cargo clippy calls in one step (not read)'); continue
                sc = clippy_scope(cmd)
                if sc is None: near.append(f'{where}: clippy call not readable'); continue
                if not wired: near.append(f'{where}: step rc is not clippy\'s own (needs the call at a command position, then only redirections and "; r=$?")'); continue
                cov = clippy_covers(sc, p2u, cd)
                if unit in cov:
                    fw = fg_clippy_why(cmd, unit, freq[unit], files) if freq and unit in freq else None
                    if fw: near.append(f'{where}: FEATURE-GATE: {fw}'); continue
                    if st[lab] == 0: hit = hit or where
                    else: near.append(f'{where}: red rc={st[lab]}')
                elif unit in clippy_covers(dict(sc, all_targets=True, deny=True, loose=False), p2u, cd):
                    near.append(f'{where}: names it without the full scope (' + ', '.join(x for x, bad in (('no --all-targets', not sc['all_targets']), ('no -D warnings', not sc['deny']), ('a lint loosened', sc['loose'])) if bad) + ')')
        if hit: notes.append(f'CLIPPY: {unit} linted: {hit}')
        else: need.append(f'T: unit {unit}: a .rs file changed and no green clippy step at this head lints it (one `cargo clippy -p <its package> --all-targets -- -D warnings` step)' + (' [' + '; '.join(near) + ']' if near else ''))   # r37 item 5: the full list
    return need, notes

def t_clippy_at_cut(files, logs, p2u, freq, cmdf):
    """Pure given cmdf. CLIPPY-AT-CUT (Captain 12 Dec): (reasons, notes). Per clippy unit: a full-scope clippy step on the unit
    that RAN red refuses (the same "T: unit" reason, red named); a missing clippy step adds only a note; a changed gated file
    must compile in a green test/check build (fg_build_why), else a "T: unit ... FEATURE-GATE" reason."""
    need, notes = [], []
    for unit in clippy_rs_units(files):
        red = []
        for f, v in sorted(logs.items()):
            st = dict(v.get('steps', []))
            for lab, (n, cd, wired, cmd) in sorted(v.get('cl', {}).items()):
                if lab not in st or st[lab] == 0: continue
                sc = clippy_scope(cmd) if n == 1 else None
                if n != 1 or sc is None or unit in clippy_covers(dict(sc, all_targets=True, deny=True, loose=False), p2u, cd):
                    red.append(f'{os.path.basename(f)} {lab}: red rc={st[lab]}')
        if red: notes.append(f'CLIPPY-AT-CUT: {unit}: a clippy step ran RED, not required per PR (Captain 12 Dec; lint at the cut and the scheduled rows) [' + '; '.join(red) + ']')
        fw = fg_build_why(unit, freq[unit], files, logs, cmdf) if freq and unit in freq else None
        if fw: need.append(f'T: unit {unit}: FEATURE-GATE (CLIPPY-AT-CUT H3): {fw}')
        if not fw: notes.append(f'CLIPPY-AT-CUT: {unit}: no per-PR clippy needed (lint runs at the release cut and the scheduled main/int rows; Captain 12 Dec)')
    return need, notes

FG_H1 = '\x00H1 '   # an H1 gate's expression in t_head_inputs' gates map (fg_crate strips it and records info['h1'])
_FG_MODDECL = r'\s*(?:pub(?:\s*\([^)]*\))?\s+)?mod\s+%s\s*([;{])'
_FG_PATHDECL = r'#\[path\s*=\s*"([^"\\]+)"\]$'
def fg_path_chain(show, unit, f, pathfiles, depth=0):
    """Pure given show. L9 18 Dec (#87431, XO order (b)): FIX-PATH-DECL. f is not declared from its directory's parent; find
    the `#[path = "..."] mod x;` lines that name it, among pathfiles (every unit/src file holding `#[path` or a cfg_attr
    `path =`, from one git grep at the head). Exactly one top-level declaration (column 0, `;` form) whose path, joined to
    its declaring file's directory, is f: the gate = that declaring file's own chain + its file-level #![cfg( feature gate
    + the cfg( feature lines on the declaration. Anything else (none, two, an indented #[path], a cfg_attr path, an
    unreadable block, a gated or unreadable declaring file): (out, False), UNREADABLE as before."""
    if depth > 8: return [], False
    hits = []
    for pp in sorted(pathfiles):
        t = show(pp)
        if t is None: return [], False
        L = t.split('\n')
        for i, l in enumerate(L):
            if re.search(r'cfg_attr\(.*\bpath\s*=', l): return [], False
            if '#[path' not in l: continue
            if l != l.lstrip(): return [], False   # inside an inline module (another base dir): not read
            m = re.fullmatch(_FG_PATHDECL, l.rstrip())
            if not m: return [], False
            k = i
            while k + 1 < len(L) and L[k + 1].startswith('#['): k += 1
            if k + 1 >= len(L) or not re.match(r'(?:pub(?:\s*\([^)]*\))?\s+)?mod\s+\w+\s*;', L[k + 1]): return [], False
            tgt = os.path.normpath(os.path.join(os.path.dirname(pp), m.group(1)))
            if tgt != f: continue
            ex, ok = _fg_attr_block(L, k + 1)
            if not ok: return [], False
            hits.append((pp, ex))
    if len(hits) != 1: return [], False
    pp, ex = hits[0]
    pex, pok = fg_mod_chain(show, unit, pp, pathfiles, depth + 1)
    if not pok: return [], False
    own = []
    for l in show(pp).split('\n'):
        if re.match(r'\s*#!\[cfg\(', l):
            e = fg_line(l)
            if e == FG_OPEN: return [], False
            if re.search(r'feature\s*=', e): own.append(e)
    return pex + own + ex, True

def _fg_attr_block(L, i):
    """Pure. The cfg( feature expressions in the attribute block right above line i (a `mod` line), as fg_mod_chain reads
    them; (exprs, ok). A #[path] in the block is allowed here (fg_path_chain resolves it)."""
    out, j, blk = [], i - 1, []
    while j >= 0:
        s = L[j].strip()
        if s == '' or s.startswith('#!') or (s.endswith((';', '{', '}')) and not s.startswith(('#', '//'))): break   # an inner #![..] gates the file, not this item
        blk.insert(0, s); j -= 1
    code = [s for s in blk if not s.startswith('//')]
    if any(not s.startswith('#[') or not s.endswith(']') for s in code): return out, False
    for s in code:
        if s.startswith('#[path'): continue
        if s.startswith('#[cfg_attr('):
            if re.search(r'feature\s*=', s) and not re.search(r',\s*(allow|warn|deny|expect|derive|doc)\s*[(=]', s): return out, False
            continue
        if s.startswith('#[cfg('):
            mm = re.fullmatch(r'#\[cfg\((.*)\)\]', s)
            if not mm: return out, False
            if re.search(r'feature\s*=', mm.group(1)): out.append(mm.group(1))
        elif not s.startswith('#['): return out, False
    return out, True

def fg_mod_chain(show, unit, f, pathfiles=None, depth=0):
    """Pure given show(path)->text|None. The cfg expressions on the `mod` lines that reach CHANGED file f (unit/src/...rs) from
    the crate roots (lib.rs, main.rs; a parent is <dir>.rs or <dir>/mod.rs, so a 2018-style foo.rs declaring `mod bar;`
    counts), file-level #![cfg( lines of each parent excluded (they gate the parent, read separately). Returns (exprs, ok):
    ok False = not readable (inline `mod a { mod b; }`, #[path], cfg_attr other than a lint/derive/doc, a multi-line #[cfg(,
    no declaring parent found): UNREADABLE."""
    rel = f[len(unit) + 5:]
    if not rel.endswith('.rs') or rel in ('lib.rs', 'main.rs') or rel.startswith('bin/'): return [], True
    parts = rel[:-3].split('/')
    if parts[-1] == 'mod': parts = parts[:-1]
    out = []
    for k in range(len(parts)):
        name, pd = parts[k], '/'.join(parts[:k])
        parents = [f'{unit}/src/lib.rs', f'{unit}/src/main.rs'] if k == 0 else [f'{unit}/src/{pd}.rs', f'{unit}/src/{pd}/mod.rs']
        found = False
        for pp in parents:
            t = show(pp)
            if t is None: continue
            L = t.split('\n')
            for i, l in enumerate(L):
                m = re.match(_FG_MODDECL % re.escape(name), l)
                if not m: continue
                if m.group(1) == '{': return out, False   # an inline module: its inner `mod` lines are not followed
                found = True; j = i - 1; blk = []
                while j >= 0:   # the attribute block right above: stop at a blank line or a code line
                    s = L[j].strip()
                    if s == '' or (s.endswith((';', '{', '}')) and not s.startswith(('#', '//'))): break
                    blk.insert(0, s); j -= 1
                code = [s for s in blk if not s.startswith('//')]
                if any(not s.startswith('#[') or not s.endswith(']') for s in code):   # a multi-line attribute
                    if re.search(r'feature\s*=', ' '.join(code)): return out, False
                    break
                for s in code:
                    if s.startswith('#[path'): return out, False
                    if s.startswith('#[cfg_attr('):
                        if re.search(r'feature\s*=', s) and not re.search(r',\s*(allow|warn|deny|expect|derive|doc)\s*[(=]', s): return out, False
                        continue
                    if s.startswith('#[cfg('):
                        mm = re.fullmatch(r'#\[cfg\((.*)\)\]', s)
                        if not mm: return out, False   # multi-line or trailing text
                        if re.search(r'feature\s*=', mm.group(1)): out.append(mm.group(1))
                    elif not s.startswith('#['): return out, False   # a continuation line we cannot read
                break
            if found: break
        if not found:
            if pathfiles is None: return out, False
            return fg_path_chain(show, unit, f, pathfiles, depth)   # FIX-PATH-DECL: the dir route does not reach f; a #[path] line must
    return out, True

def t_head_inputs(G, H, units, changed=None):
    """Reads the head tree once: (paths, cargo_tomls, grep_hit) or None when it cannot be read (a refusal)."""
    rc, out = sh(['git', '-C', G, 'ls-tree', '-r', '--name-only', H])
    if rc != 0: return None
    paths = [x for x in out.splitlines() if x]
    cts = [x for x in paths if x.endswith('/Cargo.toml') and re.match(r'(backend/crates/[^/]+|tools/[^/]+|keyservice/crates/[^/]+)/', x)]
    try: raw = subprocess.run(['git', '-C', G, 'cat-file', '--batch'], input=''.join(f'{H}:{x}\n' for x in cts).encode(), capture_output=True, timeout=120).stdout
    except subprocess.TimeoutExpired: return None
    texts, i = {}, 0
    for x in cts:
        j = raw.index(b'\n', i); hdr = raw[i:j].split(); i = j + 1
        if len(hdr) < 3 or hdr[1] != b'blob': continue
        n = int(hdr[2]); texts[x] = raw[i:i + n].decode('utf-8', 'replace'); i += n + 1
    hits = set()
    dirs = [u for u, k in units.items() if k in ('crate', 'tool')]
    if dirs:
        r, o = sh(['git', '-C', G, 'grep', '-l', '-E', r'#\[(tokio::)?test', H, '--'] + dirs)
        hits = {m.group(1) for l in o.splitlines() for m in [re.match(r'[0-9a-f]+:((?:backend/crates|tools|keyservice/crates)/[^/]+)/', l)] if m}
    # XO 6 Dec FEATURE-GATE rule: the file-level feature gates of the judged crates' test-bearing .rs files, read from the head
    # tree (one grep for the gates, one for the test attributes); a grep that fails makes the head unreadable (a refusal).
    gates = {}
    if dirs:
        r, o = sh(['git', '-C', G, 'grep', '-n', '-E', r'^\s*#!\[cfg\(', H, '--'] + [f'{u}/src' for u in dirs] + [f'{u}/tests' for u in dirs])
        if r not in (0, 1): return None
        cand = {}
        for l in o.splitlines():
            m = re.match(r'[0-9a-f]+:((?:backend/crates|tools|keyservice/crates)/[^/]+)/([^:]+\.rs):\d+:(.*)$', l)
            if m and fg_gate(fg_line(m.group(3))) is not None: cand[m.group(1) + '/' + m.group(2)] = (m.group(1), fg_line(m.group(3)))   # review HIGH-2
        # A top-level tests/<x>.rs is a test target (its tests may sit in submodules: tests/chaos.rs + tests/chaos/*): always
        # kept. A src/ file is kept when it, or a file under its module directory, holds a test attribute.
        def moddir(p): return p.rsplit('/', 1)[0] + '/' if p.endswith(('/mod.rs', '/lib.rs', '/main.rs')) else p[:-3] + '/'
        for pth, (un, e) in cand.items():
            if pth.startswith(un + '/tests/') and pth.count('/') == un.count('/') + 2: gates.setdefault(un, {})[pth] = e
        src = {p: v for p, v in cand.items() if p.startswith(v[0] + '/src/')}
        if src:
            r, o = sh(['git', '-C', G, 'grep', '-l', '-E', r'#\[([a-z_]+::)?test\b', H, '--'] + sorted(set(src) | {moddir(p) for p in src}))
            if r not in (0, 1): return None
            th = {l.split(':', 1)[1] if ':' in l else l for l in o.splitlines()}
            for pth, (un, e) in src.items():
                if pth in th or any(x.startswith(moddir(pth)) for x in th): gates.setdefault(un, {})[pth] = e   # a gated lib.rs gates all of src/
    # XO 6 Dec FEATURE-GATE H1 (observer 11:41): a CHANGED src .rs reached only through a cfg(feature) `mod` line in any parent is
    # gated by those lines (all of them, with its own file-level gate); unreadable -> UNREADABLE. Compile-only (fg_must skips it).
    if dirs and changed:
        def show(p):
            r = subprocess.run(['git', '-C', G, 'show', f'{H}:{p}'], capture_output=True, timeout=60)
            return r.stdout.decode('utf-8', 'replace') if r.returncode == 0 else None
        pset = set(paths)
        pfc = {}
        def pathfiles(un):   # FIX-PATH-DECL: the unit's src files that hold a #[path or a cfg_attr path, one grep per unit
            if un not in pfc:
                r, o = sh(['git', '-C', G, 'grep', '-l', '-E', r'#\[path|cfg_attr\(.*\bpath[[:space:]]*=', H, '--', f'{un}/src'])
                pfc[un] = None if r not in (0, 1) else {l.split(':', 1)[1] for l in o.splitlines() if ':' in l}
            return pfc[un]
        for f in sorted(set(changed)):
            mm = re.match(r'((?:backend/crates|tools|keyservice/crates)/[^/]+)/src/.+\.rs$', f)
            if not mm or mm.group(1) not in dirs or f not in pset: continue
            un = mm.group(1); pf = pathfiles(un); ex, ok = fg_mod_chain(show, un, f, pf) if pf is not None else ([], False)
            own = cand.get(f, (None, None))[1] if dirs else None
            if not ok: gates.setdefault(un, {})[f] = FG_H1 + FG_OPEN; continue
            if not ex: continue
            allx = ex + ([own] if own and own != FG_OPEN else [])
            if own == FG_OPEN: gates.setdefault(un, {})[f] = FG_H1 + FG_OPEN; continue
            gates.setdefault(un, {})[f] = FG_H1 + (allx[0] if len(allx) == 1 else 'all(' + ', '.join(allx) + ')')
    return paths, texts, (lambda u: u in hits), gates

def queue_file(base):
    """The queue a PR on <base> sits in (XO 2 Dec 08:04: withdraw used to target the int queue only, so a REFUSEd main head stayed)."""
    return QUEUES.get(base, 'automerge-queue-int.txt')

def fresh_sign(H, t_collect):
    """L9 3 Dec (#85018): a round read the rows at collect time t_collect and withdrew a head that a NEWER sign (receipt written
    after t_collect, from rows that finished meanwhile) had just queued. A receipt newer than this round's collect wins for this
    round: no withdraw. The next round grades on the new rows and withdraws if it still refuses."""
    try: return os.path.getmtime(os.path.join(OK, H)) >= t_collect
    except OSError: return False

def withdraw(qfile, p, H):
    """Remove the queue line '<p> <H> ...' through qedit.py (queue lock, checked, atomic rename); True when one was removed."""
    if not os.path.exists(qfile): return False
    return QEDIT.edit(qfile, 'drop', p, H)[0]

def drop_stale_heads(p, H, rr=None):
    """L9 6 Dec (observer 20:56 via XO; queue hygiene, not grading): withdraw() drops only '<p> <current head>', so a line queued at
    an EARLIER head of the same change was never removed: after a push it sat first and the in-order runner waited on it for hours
    (#85295 integration, #85851 main). Every queue line of change p whose head is not H is dropped through qedit (queue lock,
    checked, atomic). The line at H is kept; other changes are untouched. Returns [(queue file name, dropped head40)]."""
    out = []
    for qn in sorted(set(QUEUES.values())):
        qf = (rr or RR) + '/' + qn
        try: lines = open(qf).read().splitlines()
        except OSError: continue
        for h in [l.split()[1] for l in lines if len(l.split()) >= 2 and l.split()[0] == str(p) and l.split()[1] != H]:
            if QEDIT.edit(qf, 'drop', str(p), h)[0]: out.append((qn, h))
    return out

# XO 3 Dec (Captain "fix the build train", item 3: a round took ~540 s over ~90 PRs, ~5 s each in fetch, gated-rows and two
# gh calls). In the timer's --sign --queue mode a PR is NOT re-graded when (a) it was REFUSED within SKIP_MAXAGE and nothing
# it is graded on changed since: same head, state, draft, base, title, CI rollup, arm files (run logs + result json), job
# rows at the head (name, mtime, end) and the ruling files below; or (b) it was opened more than HOLD_SKIP_DAYS days ago and
# rr/HOLD-<PR>.txt is set. Never skipped: a SIGN, a refusal with a transient reason (cannot read/compute), a D: (docs/union,
# depends on the base tip) refusal, a round whose host collect failed. A skipped PR prints its last reasons (launch-missing.sh
# reads them) and touches no queue. AUTOSIGN_NOSKIP=1 grades everything.
SKIP_CACHE = os.environ.get('AUTOSIGN_SKIP_CACHE', '/var/tmp/lane-nine/skip-cache.json'); SKIP_MAXAGE = 1800; HOLD_SKIP_DAYS = 7
SKIP_TRANSIENT = ('R: cannot read', 'G: cannot compute', 'A: cannot read grade-arm', 'gh view failed')
def _st(fn):
    try: s_ = os.stat(fn); return f'{s_.st_mtime_ns}:{s_.st_size}'
    except OSError: return '-'
# L9 9 Dec (XO + observer): the skip cache is keyed on GRADE_VERSION, not on this file's stat, so a swap that cannot change a
# verdict (a comment, a log line) keeps the cache. BUMP IT in every change that can alter a verdict (a grading rule, a map, a reason).
_GV32 = '2026-12-12.32+sec:'
_GV33 = '2026-12-12.33+sec:'
_GV34 = '2026-12-12.34+sec:'
GRADE_VERSION = '2026-12-27.OMITTED_EMBEDDED_PAYLOAD:'   # L9 27 Dec GPUSTUB (staged; the observer via XO to clear): the two forms of check-sampleci-embed-gpu-stub.sh credit on their own exact end lines
# was: GRADE_VERSION = '2026-12-27.OMITTED_EMBEDDED_PAYLOAD:'   # L9 27 Dec LANE-END (staged; the observer via XO to clear): the test lane's own closing line after a mapped gate's success line is passed over
# was: GRADE_VERSION = '2026-12-27.OMITTED_EMBEDDED_PAYLOAD:'   # L9 27 Dec DLR (observer via XO): deploy-lane-refusal credits only on its exact PASS line with its REAL CLI lines
# was: GRADE_VERSION = '2026-12-26.OMITTED_EMBEDDED_PAYLOAD:'   # L9 26 Dec LLMADD (observer via XO): a success-map entry for scripts/check-sampleci-llm-addon.sh, at least 37 arms
# was: GRADE_VERSION = '2026-12-25.OMITTED_EMBEDDED_PAYLOAD:'   # L9 25 Dec LKTOOL (staged; the observer via XO to clear): a testless tool whose only change is its Cargo.lock takes the lockfile proof
# was: GRADE_VERSION = '2026-12-25.OMITTED_EMBEDDED_PAYLOAD:'   # L9 25 Dec NXREAD2 (staged; the observer via XO to clear): an off-is-main list with no failed test of the tripwire's name refuses
# was: GRADE_VERSION = '2026-12-25.OMITTED_EMBEDDED_PAYLOAD:'   # L9 25 Dec NXREAD (staged; the observer via XO to clear): INHERITED reads a red nextest step and the tripwire's listed differences
# was: GRADE_VERSION = '2026-12-24.cut23+rvcarry+apionly+fgcase1+icerec42+rc2nd+lkpin+sec:'   # L9 25 Dec LKPIN (staged; the observer via XO to clear): the T:lk-build pin also knows the launcher text of 24 Dec
# was: GRADE_VERSION = '2026-12-24.cut23+rvcarry+apionly+fgcase1+icerec42+rc2nd+sec:'   # L9 24 Dec: EVAL-PROMPT-ONLY withdrawn (the observer via XO): routing-eval NOT-RUN and NO-DATA leave every single change
# was: GRADE_VERSION = '2026-12-24.cut23+evalprompt+rvcarry+apionly+fgcase1+icerec42+sec:'   # L9 24 Dec FG-CASE1 (observer 12:31 AEDT via XO): a FEATURE-GATE line whose gated files the change does not edit is dropped on main when the daily run covers them
# was: GRADE_VERSION = '2026-12-24.cut23+evalprompt+rvcarry+apionly+sec:'   # L9 24 Dec API-ONLY-AT-CUT (staged; Captain GO via XO pending): check-api-only-build MISSING/CB off the per-PR need
# was: GRADE_VERSION = '2026-12-24.cut23+evalprompt+rvcarry+sec:'   # L9 24 Dec RV-CARRY (staged; Captain to answer)
# was: GRADE_VERSION = '2026-12-24.cut23+evalprompt+sec:'   # L6 24 Dec EVAL-PROMPT-ONLY (XO GO, L9 OK): routing-eval still refuses a change editing the prompt/tools/eval
# was: GRADE_VERSION = '2026-12-23.cut23+sec:'   # L9 23 Dec CUT-CAPTAIN-23DEC (Captain 21:25 AEDT via XO, install first): a missing gated row, a FEATURE-GATE compile line, routing-eval arm NOT-RUN and NO-DATA no longer refuse; a gate that ran RED still does
# was: GRADE_VERSION = '2026-12-23.scope+sec+evalown:'   # L6 23 Dec EVALOWN (Captain GO, observer word via XO; value set by L9): routing-eval refuses only a change whose own diff moves a digest (reval_own_diff)
# was: GRADE_VERSION = '2026-12-23.scope+sec:'   # L9 23 Dec SCOPE (observer pick via XO, Captain GO asked): a failed per-change collect refuses that change only
_GVRL2 = '2026-12-23.rlight2+sec:'   # L9 23 Dec GO 4 follow-up: READERS-OWN-T once per PR, not only via the arm tests-lane key
# was: GRADE_VERSION = '2026-12-22.rlight+sec:'   # L9 22 Dec READERS-LIGHT (observer YES 17:12 AEDT 22 Dec via XO): the reader set is the light list, not six binaries   # was: GRADE_VERSION = '2026-12-22.tlunres+sec:'   # L9 22 Dec #88687 (the Captain's GO, 00:38 AEDT 23 Dec 2026, relayed by the observer): check-tests-lane-readers success line takes unresolved=N, still VERDICT=PASS problems=0   # was: GRADE_VERSION = '2026-12-21.rsenvmap+sec:'   # L9 21 Dec #88247 (observer 03:41 AEDT 22 Dec via XO): runuser-env VERDICT=PASS (N and checks >= 21) + iceberg-reconcile cases 33 entries, one command each   # was: GRADE_VERSION = '2026-12-21.pgpwmap+sec:'   # L9 21 Dec #88236 (observer 02:23 AEDT 22 Dec via XO): ALL PASS map entry for test-no-secret-through-sudo-pg-password.sh, whole line, checks>=7   # was: GRADE_VERSION = '2026-12-20.lfmap+sec:'   # optimiser 20 Dec (staged for L9): INHERITED reads the cargo failures: block too
# was: GRADE_VERSION = '2026-12-18.108+sec:'   # .108 L9 18 Dec FIX-PATH-DECL (observer read 10:29 AEDT; XO install order): a src file reached only through a top-level #[path] mod line takes that line's gate + its declaring file's chain, else UNREADABLE as before   # was: .107   # .107 L9 17 Dec ENOSPC-CLEAN (observer 21:13 AEDT via orchestrator): the ENOSPC text voids a row only when it did NOT finish clean (clean = DETACHED-END rc=0 AND every launched T: step of its .sh has exactly one result line AND each is rc=0)   # was: .106   # .106 L9 17 Dec STATUS-STRICT (observer ruling 17:36 AEDT, grader fix (1)): a flagged word counts only at a line's status position (outermost additive layer; security gates excluded, observer 06:46Z)   # was: .105   # .105 L9 17 Dec #87159 strict line for scripts/test-provision-fetch-retry.sh (standing ruling; PARTIAL word-hit in a passing arm)   # .104 L9 17 Dec SKIP-BODY (observer YES 16 Dec ~22:35Z, #87176): the PR body hash joins skip_sig (body added to both gh --json field lists), so a body edit re-grades at once instead of repeating a cached B: refusal up to SKIP_MAXAGE   # .103 L9 17 Dec #87173 (standing ruling: floor up, arms added): test-appliance-image-vmware.sh + test-bake-provision.sh floor pin 6[14] -> 6[147] (FLOOR 64->67); T_DRACUT_BIN denied on both   # was: .102   # .102 L9 17 Dec #87165: test-appliance-image-vmware.sh + test-bake-provision.sh floor pin 6[01] -> 6[14] (the PR moves FLOOR 61->64)   # was: .101   # .101 L9 17 Dec #87158 (observer YES): strict line for scripts/test-provision-addon-install-log.sh (N/N passed, 0 failed, N>=4; pinned PROVISIONER, STUB_MODE, SAMPLECI_ADDON_INSTALL_LOG)   # was: .100   # .100 L9 17 Dec #87136 (observer YES): strict line for deploy/test-ExampleOrg-gateway-release-gates.sh (N/N passed, 0 failed, N>=65; pinned GW_*, STUB_SKIP, PRE_*_REF, REAL_DEB)   # was: .99   # .99 L9 17 Dec #87048 (observer YES): _SMAP_V2 line for test-wal-archive-conf.sh (N/N passed, 0 failed, N>=10; SAMPLECI_* denied)   # was: .98   # .98 L9 17 Dec OLDBOX: SIGNER-SKIP-worker_b-oldbox stops reading the old worker_b box (signer-only flag; observer ruling 16 Dec 15:3xZ)   # was: .97   # .97 L9 17 Dec #87145 (observer YES): strict line LOCK-TEST VERDICT=PASS for test-provision-vector-rag-lock.sh (security gate; checks>=12; pinned LOCK_TEST_*, PROVISIONER)   # was: .96   # .96 L9 17 Dec #87145 (observer YES): strict line for check-vector-rag-provisioner-selftest.sh (HN VERDICT=PASS, arms_run=floor=pass>=333, fail=0; pinned)   # was: .95   # .95 L9 17 Dec KMS-BAR (observer YES): an rc=1 BAR-MISS step credits when its bar minus exact #[cfg(not(feature = F))] tests (F enabled by the step) at the head = its PASS count, run clean   # was: .94   # .94 L9 16 Dec #87084: test-bake-provision.sh pin floor=6[01] like its target test-appliance-image-vmware.sh (stale since #85669)   # was: .93   # .93 L9 16 Dec #87135: success line LICENCE-REFRESH-UNIT PASS checks=6 for test-licence-refresh-unit-sudo.sh (security gate)   # was: .92   # .92 L9 16 Dec BUILD2604ARM: arm lines host=nostromo-build-2604 bind to the worker_b result name (L6 cutover 13:39:45Z)   # was: .91   # .91 L9 16 Dec BUILD2604: build-2604 (198.51.100.4) rows are read exactly as worker_b's (hard host: unreadable refuses every head; HOST-STOPPED-build-2604 skips it) (Captain via optimiser+XO: cut over at 43's download check)   # was: .90   # .90 L9 16 Dec #86949: success line for test-postinst-feature-units.sh  # was: .89 L9 16 Dec I18N-EDGE: T:i18n-<dir>-<lang> required on assets/i18n/*.json or the validator changing (observer 08:55 AEDT)   # was: .88 L9 16 Dec #86949: E4 self-test key  # .88 L9 16 Dec #86949: E4 self-test key for the renamed test-sampleci-agent-package-runtime-on.sh   # was: .87 L9 16 Dec CUT3 content trigger removed (Captain 03:22: moved checks stay at the cut; only own-file edits keep a gate per PR)   # was: .86 L9 15 Dec REVIEW-VERDICT gate (observer): V: no sign without an L9 CLEAN at exactly the head   # was: .85   # .85 L9 15 Dec #86863: GENPAGES sync exemption for any lane's PR/l<N>-sync-main-into-int (was L1's name only)   # was: .84 L9 15 Dec #86869: selftest-eh.sh --self-test (EH-SELFTEST PASS mutants_red=N of=N, N>=9) and backend/selftest.sh --self-test (BACKEND-SELFTEST PASS) on the strict map   # was: .83 L9 15 Dec #86866: backend-diff.py --self-test on the strict map (SELF-TEST PASS cases>=70 failed=0)   # was: .82 L9 15 Dec #86739: check-no-system-openssl.sh --self-test on the strict map (SELF-TEST PASS, floor 8)   # was: .81 L9 15 Dec WINDOW-CREDIT, RECORD-ONLY by default (window-arm/MODE; Captain 16:08 AEDT order; observer 16:30/16:36/16:44; design window-arm/DESIGN.md)   # was: .80 L9 15 Dec #86776: test-run-ExampleOrg-io-battery.sh moved from gate-map v2 (needs bad 0) to the strict map (sbad 0, pinned, floor 140)   # was: .79 #86776 v2 map
_GV77 = '2026-12-15.77+sec:'   # .77 L9 15 Dec SHARDMAP (observer + XO minute): GATE_SUCCESS_MAP entry for scripts/test-ci-shard-assign.py (security gate; full arms A-E line only)
_GV76 = '2026-12-15.76+sec:'   # .76 L9 15 Dec EC2SEND-MAP (observer YES + XO minute): GATE_SUCCESS_MAP entries for keyservice/scripts/test-deploy-ec2-send.sh (new wrapper, listed in rr/security-gates.txt) and test-deploy-ec2-send-binary.sh (n >= 12)
_GV75 = '2026-12-15.75+sec:'   # .75 L9 15 Dec G065-STRICT (observer YES 05:30 AEDT + XO minute): SELFTEST_STRICT entry for scripts/g065-t3-value-level-both-halves.sh+--self-test, floor 52 in the pattern (script :694)
_GV74 = '2026-12-15.74+sec:'   # .74 L9 15 Dec ANALYZE-FATAL (XO order, install first: stricter only): the pinned T:flutter-analyze literal runs flutter analyze --no-pub (infos fatal, the tip check form), not --no-fatal-infos
_GV73 = '2026-12-15.73+sec:'   # .73 L9 15 Dec SUCCESSMAP2 (XO minute + observer): GATE_SUCCESS_MAP entries for scripts/test-demo-procurement-seed.py (its success-only PASS line, n >= 30) and scripts/test-license-mint-verify.sh (TEST-MINT: PASS)
_GV72 = '2026-12-15.72+sec:'   # .72 L9 15 Dec SYNC1B (observer 01:21 follow-ups): a SYNC1 could-not-check is not queued that round but leaves no lasting hold (only rc 1 with named files holds); a spent gate prints every sync-1 hold still in hold-int each --queue round
_GV71 = '2026-12-15.71+sec:'   # .71 L9 15 Dec NODE_DSOFT (observer 01:26 via XO): an unreadable node_d runner (VM, config, script shape) is skipped for the round with a loud stderr line, never COLLECT_FAIL; interims unchanged
_GV70 = '2026-12-15.70+sec:'   # .70 L9 15 Dec NODE_DCOLLECT (XO order, Captain 01:00 AEDT node_d order): the node_d runner VM (name + root from build-train train/bin/node_d-runner.conf) is a collect host with the same COLLECT script and grading; config/VM failures refuse (COLLECT_FAIL) unless HOST-STOPPED; a log name on two hosts reads as running
_GV69 = '2026-12-14.69+sec:'   # .69 L9 14 Dec SYNC1 (XO order ~14:2xZ): no int PR is queued unless merge-tree(int tip + PR, then the CURRENT #86447 head) is rc 0 in that round; else hold-int + label + HOLD files, fail closed
_GV68 = '2026-12-14.68+sec:'   # .68 L9 14 Dec SMOREDYIELD (XO route (a), observer read): for #86447 only, the SMO red-step refusal yields to an exact CARRY-ROW line when every red sync-mo step is a sole step-A2 checksum refusal on the PR own M migrations and an exact R line exists (smo_red_yield)   # .67 L9 14 Dec SCREENPLAY (XO ruling (a), #86543): every .ts under e2e/screenplay/ is an E2E-BROWSER note like e2e/helpers, no row   # .66 L9 14 Dec RAW-ABS (optimiser find, XO install-first): a step RAW= path counts only when absolute and readable, so the echoed script text RAW=$R; no longer blanks the first step   # .65 L9 14 Dec ARM-INHERITED v3 (observer 18:39 AEDT): merge-base bound at definition, both-capped tails drop their first line, base arm files in the skip signature. .64 L9 14 Dec ARM-INHERITED (XO 18:02 AEDT (a), observer shape-OK 18:07): an arm red matched line for line on a PR-less base arm at the merge-base / base tip / (sync) main tip is credited
_GV63 = '2026-12-14.63+sec:'   # .63 L9 14 Dec VACOK (XO MINUTE 16:06 AEDT (2)): the gate-row vacuity screen does not count a passing libtest line "test <name> ... ok" (a name may say skip); "... ignored", FAILED and every other line still count
_GV62 = '2026-12-14.62+sec:'   # .62 L9 14 Dec SMOCARRY (XO 16:0x AEDT): an exact XO line may clear the 'no green sync migration-order row' reason by a named row the signer reads as PASS on the merged tree (smo_carry)
_GV61 = '2026-12-14.61+sec:'   # .61 L9 14 Dec NXTLI: the nextest collector and FOLD_PROG_RE read ONLY the groups.tsv fold targets (api_NN, api_tli_N, api_cluster_N, api_frontend, api_harness, api_hooks, api_topology) as fold programs, so a file folded into one is credited by its own nextest PASS ids
_GV60 = '2026-12-14.60+sec:'   # .60 L9 14 Dec FGSCOPE (observer ruling 13:03 AEDT): a nextest step's FEATURE-GATE scope is the files its -E units run (stems; a fold program's files by groups.tsv); unreadable -E / $VAR stays every gated file
_GV59 = '2026-12-14.59+sec:'   # .59 L9 14 Dec NXTEST (XO order, observer 10:28 delegated): a named nextest step's --test X credits only when every X is a program its own -E names
_GV57 = '2026-12-14.57+sec:'   # .57 L9 14 Dec NXNAMED (XO: NEXTEST-V1 item 5): TLF + docs-reader credit read nextest -E units (nx_filter_units; exact named-cover shapes; >=1 own PASS per unit)
_GV56 = '2026-12-14.56+sec:'   # .56 L9 14 Dec GENPAGES (XO panel MAJOR; observer reviews): a citation-line-number-only file under Documentation/verification/, or a catalogue doc in a feature PR, refuses (strip it, the cut regenerates); window/ heads and the main-into-int sync PR exempt   # .55 L9 14 Dec NXFOLD (L6 nextest recipe; observer conditions): a nextest PASS id 'sample_project-api::api_NN <stem>::<test>' credits FOLD:<stem> (>=1 own PASS, no other status line for the stem); AC_EXTRA_LABELS adds T:check-chat-design-citations-plain to ANCHORS-AT-CUT; BOUNDED-ORDER (expired 20:28:47Z 13 Dec) removed   # .54 L9 13 Dec SERIAL-TAIL guard (XO; observer KEEPs the tail): green T:api-full with the tail exclusion and no T:api-full-serial-tail in its row = NOT-RUN   # .53 L9 13 Dec CATCREDIT (XO standing A: + observer conditions; expires 15 Dec 01:00Z)   # .52 L9 13 Dec GC3 (XO (B), observer review of .50): an args key is credited by the newest exact-args GATE-CMD record at the head (green step + gate_evidence); bare/other-args records are not evidence   # .51 L9 13 Dec MUTK (L7 #86319; XO: install-first, observer reviews): an exact 'MUTANT-KILLED Mn rc=N (k/k killers red)' line counts as the step red-once proof like RED-SHOWN (still needs a FAILED. 0 passed; N failed line)   # .50 L9 13 Dec GC2 (XO item 3, L6 gaterow stage2): the GATEEV re-file to +--self-test needs a +self-test label and takes the four spellings; selftest_run takes the four; an args arm key needs a GATE-CMD args match where one exists   # .49 L9 13 Dec VMQ+STV (XO, observer direction): test-build-vm-queue.sh credits only its pinned --mutants run ('mutants: all caught'); the self-test spellings --selftest/self-test/selftest take only the self-test route like --self-test   # .48 L9 13 Dec STX (L6 fixture: over-credit): an arm "<script> --self-test" key is credited only by its +self-test row, never by a plain T:<script> run   # .47 L9 13 Dec RESTACK-READ (found on #86374; XO YES install-first): RESTACK-CREDIT reads the crate from each `READ <crate> ...` line of readers --select, not the word READ; any other line shape fails closed   # .46 L9 13 Dec MAIN-POSTER (observer finding via XO, install-first): on a main PR no one-off drops the Rust/Dart CI-DISABLED reasons ci-status-post.py enforces   # .45 L9 13 Dec CTBG-STRICT (XO ask #86374; observer + XO first): SELFTEST_STRICT credits ci-test-baseline-grade.py --self-test only on its exact "SELF-TEST PASS" line, floor 13   # .44 L9 13 Dec SIGNED-SKIP (optimiser ask; observer + XO first): a SIGN that could not be queued is not re-graded while its inputs are unchanged; only its queue conditions are re-read   # .43 L9 13 Dec VLT-STRICT (XO minute ~23:5xZ + observer YES): SELFTEST_STRICT credits check-vector-live-tiers-selftest.sh only on its exact "SELF-TEST PASS (N arms)" line   # .42 L9 12 Dec PKG-NARROW (observer ruling via XO ~21:3xZ): check-sampleci-package-manifest per PR only for its own scripts / package-manifest.tsv   # .41 L9 12 Dec FGATE-CARGO (XO minute ~20:5xZ): a crate Cargo.toml edit is gated only for [features] / optional or feature-gated deps   # .40 L9 12 Dec BIN-NARROW (XO direct minute ~20:3xZ, install-first): check-bin-target-tests kept per PR only for its own files or CUT3-KEEP   # .39 L9 12 Dec BODY-KW (optimiser ask): the merge bar's closing-keyword refusal shown at sign time   # .38 L9 12 Dec CUT-RED (XO direct minute ~19:1xZ): moved-to-cut gates not graded per PR whatever rc; ran reds -> rr/cut-watch.tsv   # .37 L9 12 Dec FOLD (XO YES ~18:4xZ): api-fold-ci-run.sh steps + '=== fold stem' per-file counts   # .36v VEC-NARROW   # .36v L9 12 Dec VEC-NARROW (XO panel MAJOR ~18:4xZ): check-vector-security-suites per PR only for CUT3-KEEP.txt (named leak fixes)   # .35 L9 12 Dec DEPADV: a green T:dependency-advisory-new (new=0, this head, the lock scanned) credits the Dependency Review CI-DISABLED reasons   # .34 L9 12 Dec EMPTYDB: a GATE_SUCCESS_MAP_V2 entry for scripts/test-lane-empty-db-test.sh (#86290)   # .33 L9 12 Dec CI-GO: xo_go_apply also runs on the CI-DISABLED reasons   # .32 L9 12 Dec MOVED-TO-CUT: the signer reads rr/moved-to-cut.txt (observer ruling via XO; staged)
_GV31 = '2026-12-12.31+sec:'   # .31 L9 12 Dec: emit prints every G: gated-missing and R: running line past the 8-line summary (launch-missing reads them); --gated-decide passes the head's green-step evidence (GATED-NARROW); + SECURITY_GATES_SHA   # .30 L9 12 Dec HERMETIC pin TMPDIR=/tmp (L6: /home/builduser/tmp-s13y does not exist on worker_b); .29 L9 12 Dec HERMETIC (test-secrets-off-argv-s13y credited only from a GATE-ENV=clean env -i row; observer (4)) + API-ONLY-CLOSURE (the api-only-build keep reads only src/build files of crates in sample_project-api's normal+build dependency closure)   # .28 L9 12 Dec GATE-INVERT (observer ruling for the Captain: an ordinary unmapped gate credits on rc 0 + repo script + bare command + end line + clean vacuity screen; security gates (rr/security-gates.txt, missing = all) keep the positive line)
_GV27 = '2026-12-12.27'   # .27 L9 12 Dec GATED-NARROW (a test file's plain cfg(feature) covered by a green step that ran it; observer YES)   # .26 L9 12 Dec EVIDENCE-EXEMPT (Documentation/**/evidence/** needs no unit test; XO standing minute)   # .25 L9 12 Dec XO-REQUIRE (xo-require.txt: a named reason per PR+head; XO order #86231)   # .18 L9 12 Dec KILLED-NO-STEP: a row ended rc=143/137 with no step is no reason (its labels stay needed; Captain via optimiser); .17 L9 12 Dec FX (observer review after MB): a RED at the head of a moved gate / variant / api-only build blocks again (unless INHERITED); only missing / NOT-RUN / CB / N: need is dropped; lint-only clippy red stays a note; .16 L9 12 Dec MB: share-cap + 4 NOT-ARM gates join CUT3 (N: dropped, option (i)); red moved variants / api-only-build dropped; red lint-only clippy steps dropped under CLIPPY-AT-CUT; docs path asks no check-anchors and no union (Captain 08:3xZ; standing ruling); .15 L9 12 Dec INHERITED (#1): a red whose every failing item is red in a PR-less row at the merge-base or base tip no longer blocks (Captain 08:01:41Z; observer conditions; standing ruling); .14 L9 12 Dec FGATE-AT-CUT (b): feature variants + check-api-only-build off the per-PR need unless feature-gated code is touched (Captain ~08:2xZ; standing ruling); .13 L9 12 Dec CUT3 (c): +check-sampleci-package-manifest, +check-retrieval-eval off the per-PR need; (d) class-release.txt no longer orders the round (Captain ~08:2xZ); .12 L9 12 Dec CUT3: vector-suites, bin-target-tests, governance battery off the per-PR need (Captain 08:01:41Z #3/#4; observer exception (b); XO standing ruling, installed on build); .11 L9 12 Dec CLIPPY-AT-CUT flag (t_clippy_at_cut; Captain option 1 via optimiser; observer read pending); .10 L9 12 Dec LANE-OWN accepts a reason-only scripts/test-feature-policy.tsv edit (optimiser (b), observer; #86304); .9 L9 12 Dec CI-DISABLED follow-up: tools-desktop refuse, other dependency locks refuse, Cargo.lock INTERNAL-ONLY / T:cargo-deny (observer read pending); .8 L9 12 Dec CI-DISABLED (ci_disabled_decide; optimiser YES + observer read); .7 L9 12 Dec V2 map += Documentation/verification/site/regenerate.sh --check (#86247; observer YES); .6 L9 12 Dec V2 map += test-lane-claim-race-test (#86290; XO: map entry; observer YES); .5 L9 12 Dec strict map += the 3 test-check-vector-security-suites-* tests (#86274; XO route (a); observer YES); .4 L9 12 Dec success map += deploy/test-connection-egress-classify.sh (L4 #85440; observer YES); .3 L9 12 Dec @@PK kept-log line may carry STEPSECS= (bug fix to the MAIN-INHERITED credit; XO YES + observer conditions); .2 L9 12 Dec TLF (a red tests-lane row judged per failed program; XO+observer reconciled ruling); .1 L9 12 Dec TL-NOT-REQUIRED (arm tests-lane NOT-RUN/CB no longer refuses; Captain order via XO, piece 3); .1 L9 11 Dec MAIN-INHERITED-RED (pk_inherit_decision; XO minute + observer YES, expires 48 h after #86234); .12 L9 10 Dec NOT-ARM row credit (notarm_row_credit; XO + observer (a)); L9 11 Dec: test-quiet-console strict + MIN 11 (#85669); .9 LANE-OWN (a lane-own-files PR: the green strict T:test-check-tests-lane row credits the lane)
# Observer (via XO, 9 Dec): every DATA or helper file the grading reads is keyed by its own stat, so a data edit clears the
# cache by itself and GRADE_VERSION covers only this file's code. In-tree files (readers TSV, local-gates.tsv) are read at the head,
# which H already keys. Not keyed (as before; bounded by SKIP_MAXAGE): union records (one per merged tree) and the base tip.
def sig_data_files(H):
    return [RR + '/script-serves.txt', DOCS_AT_ONCE_ERE, DOCS_AT_ONCE_MOD, RR + '/gated-rows.tsv', RR + '/gated-rows.py',
            RR + '/grade-arm.py', RR + '/gaterow-need.py', RR + '/ci-grade.py', RR + '/precheck-doclinks.sh', RR + '/DOCS-PATH-SUSPENDED',
            THREE_PRED, '/var/tmp/lane-nine/union-status.sh', UNION_DIR + '/THREE-OFF', '/var/tmp/lane-nine/VACUOUS-ON', BH,
            f'{HOST_STOPPED_DIR}/HOST-STOPPED-worker_a', f'{HOST_STOPPED_DIR}/HOST-STOPPED-worker_b', f'{HOST_STOPPED_DIR}/CI-DISABLED', os.path.join(SMO_DC_READ_DIR, H), INPROD_PY, CLIPPY_AT_CUT_FLAG]
def skip_sig(p, m, H, logs):
    roll = sorted(f"{c.get('name') or c.get('context')}={c.get('status') or ''}/{c.get('conclusion') or c.get('state') or ''}" for c in (m.get('statusCheckRollup') or []))
    arms = sorted(f'{y}={_st(os.path.join(HA, y))}' for y in os.listdir(HA) if armlog(p, os.path.join(HA, y)) or re.fullmatch(rf'l6-{p}-res-[A-Za-z0-9-]+\.json', y)
                  or ARMINH_BASEFILE_RE.fullmatch(y))   # v3 (observer 18:36): a new base arm (ARM-INHERITED) re-grades every PR
    rows = sorted(f"{os.path.basename(f)}={v['mtime']}={v['end']}" for f, v in logs.items())
    glob = [_st(x) for x in (RR + '/void-rows.txt', RR + '/required-rows.txt', XO_GO_FILE, ETX_PAIR_FILE, RR + '/hold-int.txt', RR + '/hold-exempt.txt',
                             RR + '/automerge-stopped.txt', RR + '/automerge-stopped-int.txt', RR + '/receipt-notes/' + H, f'{RR}/HOLD-{p}.txt', os.path.join(OK, H))]
    glob += [_st(x) for x in sig_data_files(H)]
    glob += [review_verdict_sig(p)]   # .86 REVIEW-VERDICT: a verdict re-grades its own PR only
    return hashlib.sha256(json.dumps([H, m.get('state'), m.get('isDraft'), m.get('baseRefName'), m.get('title'), hashlib.sha256((m.get('body') or '').encode()).hexdigest()[:16], roll, arms, rows, glob, GRADE_VERSION]).encode()).hexdigest()[:16]   # .104 observer 16 Dec: an edited body (merge-bar fix) forces a fresh grade
# SKIP-CONFLICTING (L9 23 Dec, XO + L6; order only, no rule change): a head GitHub reports CONFLICTING in the round's one
# list call (the same response as its headRefOid, so at that exact head) would be refused at queue time anyway (queue_tail ->
# mergeable_refusal: not queued, withdrawn). It is not graded in full this round: REFUSE with one M: line and its queue line
# withdrawn, as the full grade would. Only a head the skip cache would grade in full is affected (an UNCHANGED or
# SIGNED-UNCHANGED hit stays as it was). Never cached, so the first round GitHub reports it MERGEABLE grades it in full.
# MERGEABLE, UNKNOWN or a missing field: graded as before.
def conflict_skip(m):
    if not isinstance(m, dict) or m.get('mergeable') != 'CONFLICTING': return None
    return 'CONFLICTING', [f"M: GitHub says CONFLICTING with {m.get('baseRefName', '?')} at this head: not graded this round (restack; SKIP-CONFLICTING)"]
def skip_check(p, m, sig, cache, now):
    try: age_d = (now - calendar.timegm(time.strptime(m.get('createdAt') or '', '%Y-%m-%dT%H:%M:%SZ'))) / 86400
    except ValueError: age_d = 0
    if age_d > HOLD_SKIP_DAYS and os.path.exists(f'{RR}/HOLD-{p}.txt'):
        return 'HOLD-OLD', [f'S: skipped: opened {age_d:.0f} days ago and rr/HOLD-{p}.txt is set (XO 3 Dec round-speed rule); not graded this round']
    c = cache.get(str(p))
    if c and c.get('kind') == 'SIGNED':   # SIGNED-SKIP (.44): a SIGN that could not be queued, at this head, with its receipt
        if (c.get('sig') == sig and c.get('H') == m.get('headRefOid') and 0 <= now - c.get('t', 0) < SKIP_MAXAGE
                and re.fullmatch(r'[0-9a-f]{40}', str(c.get('H'))) and os.path.exists(os.path.join(OK, c['H']))):
            return 'SIGNED-UNCHANGED', [f"S: signed at {time.strftime('%H:%M:%SZ', time.gmtime(c['t']))} and unchanged since (no new head, arm, row, CI or ruling-file change): not re-graded; only its queue conditions are read again"]
        return None
    if c and c.get('sig') == sig and 0 <= now - c.get('t', 0) < SKIP_MAXAGE and not any(w.startswith('D:') for w in c.get('why', [])):
        return 'UNCHANGED', [f"S: unchanged since its refusal at {time.strftime('%H:%M:%SZ', time.gmtime(c['t']))} (no new head, arm, row, CI or ruling-file change; XO 3 Dec): its reasons then:"] + list(c['why'])
    return None
def skip_cache_update(cache, p, sig, why, now, head=None):
    # L9 5 Dec (L6 (c)): H = the head these reasons were computed at; gates = every scripts-only "gate=<path>[+<arg>...]" token
    # in the FULL reason list (why is cut to 12), so the guest service launches exactly the rows the signer will look for.
    if why and not any(w.startswith(SKIP_TRANSIENT) for w in why):
        cache[str(p)] = dict(sig=sig, why=why[:12], t=now, H=head, gates=sorted(set(re.findall(r' gate=(\S+)', '\n'.join(why)))))
    else: cache.pop(str(p), None)

# L9 9 Dec (observer YES via XO, (c) and (d); staged, not live until the observer's read and the XO's minute). Grading is
# unchanged: (c) only reorders the timer round, (d) only appends to a side file. Both run in the timer's mode (SKIPMODE) only.
# LASTROWS_FILE: per change, the head and the ended-row set at its last judged grade ({"H": head40, "rs": sig, "red": bool}).
LASTROWS_FILE = os.environ.get('AUTOSIGN_LASTROWS', '/var/tmp/lane-nine/last-graded-rows.json')
HEAD_MOVES_FILE = os.environ.get('AUTOSIGN_HEAD_MOVES', '/var/tmp/lane-nine/head-moves.log')
def row_state(H, logs_all):
    """Pure. (sig, red) of the ENDED rows at head H: sig = sha over (log name, mtime, end line) of every ended row there, or
    None when none has ended (a running row is not a result); red = an ended row there has a non-zero step or end rc."""
    at = [(f, v) for f, v in logs_all.items() if f'-{H[:8]}-' in f and str(v.get('end', '')).startswith('DETACHED-END')]
    if not at: return None, False
    rs = sorted(f"{os.path.basename(f)}={v['mtime']}={v['end']}" for f, v in at)
    red = any(rc != 0 for _, v in at for _, rc in v.get('steps', [])) or any(v['end'] != 'DETACHED-END rc=0' for _, v in at)
    return hashlib.sha256(json.dumps([H, rs]).encode()).hexdigest()[:16], red
def crit_first(prs, crit):
    """Pure (CRIT-FIRST). A stable split: the changes named in crit (rr/crit-prs.txt) first, the rest after, each part in
    the order it was given. Only the order moves."""
    cs = set(crit)
    return [q for q in prs if q in cs] + [q for q in prs if q not in cs]
def fresh_first(prs, meta, logs_all, lr):
    """Pure (fixture-tested, (c)). A stable split: the changes with an ended row at their head that was not there at their
    last judged grade (a new result) come first, the rest after; each part keeps the order it was given (release, members,
    rest). Returns (ordered, fresh, state) with state[p] = row_state() at p's head ((None, False) when gh gave no meta)."""
    st = {q: (row_state(meta[q]['headRefOid'], logs_all) if meta.get(q) else (None, False)) for q in prs}
    fresh = [q for q in prs if st[q][0] and (lr.get(str(q)) or {}).get('rs') != st[q][0]]
    fs = set(fresh)
    return fresh + [q for q in prs if q not in fs], fresh, st
def head_move_cause(G_, old, new, base_ref, red_old, sh_fn=None):
    """(d) (cause, detail), read-only git. BASE-MERGE: old..new holds a merge whose other parent is in the base (a sync);
    REBASE: old is not an ancestor of new (rebase or force-push); FIX-AFTER-RED: commits on top of a head with a red ended
    row; UNKNOWN: anything else, or the old head cannot be read here."""
    sh_fn = sh_fn or sh
    if sh_fn(['git', '-C', G_, 'cat-file', '-e', old + '^{commit}'])[0] != 0: return 'UNKNOWN', 'old head not in the signer repo'
    if sh_fn(['git', '-C', G_, 'cat-file', '-e', new + '^{commit}'])[0] != 0: return 'UNKNOWN', 'new head not in the signer repo'
    if sh_fn(['git', '-C', G_, 'merge-base', '--is-ancestor', old, new])[0] != 0: return 'REBASE', f'red_at_old={int(bool(red_old))}'
    rc, o = sh_fn(['git', '-C', G_, 'rev-list', '--merges', '--parents', f'{old}..{new}'])
    if rc == 0:
        for l in o.split('\n'):
            ps = l.split()[2:]   # the merged-in parents of each merge commit (the first parent is the branch side)
            if any(sh_fn(['git', '-C', G_, 'merge-base', '--is-ancestor', x, base_ref])[0] == 0 for x in ps):
                return 'BASE-MERGE', f'merge {l.split()[0][:8]} red_at_old={int(bool(red_old))}'
    if red_old: return 'FIX-AFTER-RED', 'new commits on a head with a red ended row'
    return 'UNKNOWN', 'new commits; no red ended row at the old head' if rc == 0 else f'rev-list rc={rc}'
def head_move_log(p, old, new, cause, detail, now=None, path=None):
    """(d) Append one line per head move: epoch, PR, old head, new head, cause, detail (tab-separated). Never raises."""
    try:
        with open(path or HEAD_MOVES_FILE, 'a') as fh: fh.write(f"{int(now or time.time())}\t{p}\t{old}\t{new}\t{cause}\t{detail}\n")
    except OSError: pass

# L9 10 Dec, RENAME-CREDIT (STAGED; observer YES, delegated; not the Captain's words, via XO). The ruling's terms: "credit a
# head's rows from its previous signed or green head when the trees differ ONLY by renamed migration files with identical
# blobs, plus reference lines whose only change is the old name to the new. The union freshness rule is unchanged. Two
# required rows at the new head: (1) the db upgrade-order test; (2) a schema-equality row: on the same base, a fresh database
# migrated in the new head's order, dumped schema-only, must be byte-identical (after normalising, and ignoring the migrations
# bookkeeping table's names) to the same dump in the credited head's order. Any difference means a full row set ... Tests
# both ways: a pure rename credits; any SQL byte, any other file, or a schema-dump difference doesn't."
# What is credited: the previous head's JOB-LOG ROWS only (merged into this head's logs for grading; a row at this head wins
# on the same job stem). Never credited: the arm (find_arm is per head), the union, rr/required-rows.txt (stem-keyed on this
# head's h8), the SMO sync row (smo_gate reads head=<h8> from the line), or anything else keyed on the head. Fails closed:
# any exception or unreadable input = no credit, graded exactly as before. One hop only: the previous head's OWN logs.
# GATEEV src=repo ("the repo script at this head") read from a credited row means the script at the previous head. The two
# trees can differ only by the renamed migrations and by reference lines whose only change is old name -> new, so a gate
# script is either byte-identical or differs only in the migration name it names (it then reads the renamed file).
RNC_GATED_OK = os.environ.get('AUTOSIGN_RNC_GATED_OK', OK)   # read-only here (eligibility); signing still writes OK only
RNC_MIG_RE = re.compile(r'backend/migrations/([0-9]{14})_([^/]+\.sql)')
RNC_UO_CRATE = 'sample_project-db'
RNC_UO_BIN = 'pr_2026_12_08_notification_type_check_upgrade_order_tests'   # required row (1): the db upgrade-order test
# Required row (2), the rowsr form (L6's launcher step: it echoes "GATE-CMD T:schema-equality schema-eq.sh sha256=<12> old=<40>
# new=<40>" once, then the script's last "SCHEMA-EQ VERDICT=" line once, last before "== rc="; no GATEEV lines). The observer
# accepted L6's schema-eq.sh as the second required row (XO 22:0xZ); its sha256 prefix is pinned here (collector pass @@SE).
SCHEMA_EQ_LABEL = 'T:schema-equality'
SCHEMA_EQ_SHA12 = '71f83d600b1c'   # observer accepted L6's schema-eq.sh as the second required row, XO 22:0xZ
SCHEMA_EQ_VERDICT_RE = r'SCHEMA-EQ VERDICT=PASS migrations=([1-9][0-9]*) diff=0 old=([0-9a-f]{8}) new=([0-9a-f]{8})'

def _rnc_git(G_, args, t=120):
    """(rc, text) of a read-only git call; bytes decoded with surrogateescape (never a decode error), C locale, no pager."""
    try:
        r = subprocess.run(['git', '-C', G_, '-c', 'core.quotepath=off', '-c', 'diff.noprefix=false', '-c', 'diff.mnemonicPrefix=false'] + args,
                           capture_output=True, timeout=t, env=dict(os.environ, LC_ALL='C', GIT_PAGER='cat', GIT_OPTIONAL_LOCKS='0'))
    except (subprocess.TimeoutExpired, OSError): return 124, ''
    return r.returncode, r.stdout.decode('utf-8', 'surrogateescape')

def rnc_rust_grouped(ver):
    """Pure. 20261209005135 -> 20_261_209_005_135 (Rust's underscore grouping by threes from the right)."""
    g = []; s = ver
    while len(s) > 3: g.insert(0, s[-3:]); s = s[:-3]
    return '_'.join([s] + g)

def rnc_subst_map(renames):
    """Pure. {old form: new form} for every rename (old basename -> new): the full basename, the basename without .sql,
    the 14-digit version and its Rust underscore-grouped form."""
    mp = {}
    for ob, nb in renames.items():
        ov, nv = ob[:14], nb[:14]
        for a_, b_ in ((ob, nb), (ob[:-4], nb[:-4]), (ov, nv), (rnc_rust_grouped(ov), rnc_rust_grouped(nv))):
            if mp.get(a_, b_) != b_: return None   # one old form, two new forms: ambiguous
            mp[a_] = b_
    return mp

def rnc_apply(line, mp):
    """Pure. One pass, longest form first (a substituted part is never substituted again)."""
    if not mp: return line
    rx = re.compile('|'.join(re.escape(k) for k in sorted(mp, key=lambda k: (-len(k), k))))
    return rx.sub(lambda m_: mp[m_.group(0)], line)

def rnc_pair_hunks(diff_text, mp):
    """Pure. None when every hunk of a -U0 diff has equal counts of - and + lines and each pair (in order) becomes
    byte-equal after rnc_apply on the - line; else the reason. A '\\ No newline' marker binds to the line before it."""
    hunks = []; cur = None; started = False; last = None
    for l in diff_text.split('\n'):
        if l.startswith('@@ '):
            started = True; cur = ([], []); hunks.append(cur); last = None; continue
        if not started:
            if l.startswith(('diff --git ', 'index ', '--- ', '+++ ')) or l == '': continue
            return 'unreadable diff header line: ' + l[:80]
        if l.startswith('-'): cur[0].append(l[1:]); last = cur[0]; continue
        if l.startswith('+'): cur[1].append(l[1:]); last = cur[1]; continue
        if l.startswith('\\'):
            if not last: return 'a "\\ No newline" marker without a line'
            last[-1] += '\x00NONL'; continue
        if l == '': continue
        if l.startswith('Binary files ') or l.startswith('GIT binary patch'): return 'a binary file change'
        return 'unexpected diff line: ' + l[:80]
    if not hunks: return 'no hunk in a modified file (a mode-only or unreadable change)'
    for i, (mi, pl) in enumerate(hunks, 1):
        if len(mi) != len(pl) or not mi: return f'hunk {i}: {len(mi)} removed vs {len(pl)} added line(s) (an unpaired line)'
        for a_, b_ in zip(mi, pl):
            if rnc_apply(a_, mp) != b_ or a_ == b_:
                return f'hunk {i}: a line differs by more than the old name -> new ({a_[:60]!r} -> {b_[:60]!r})'
    return None

def rename_only_delta(G_, old, new):
    """(ok, renames, why). ok only when the trees of old and new differ by (a) migrations removed and added under
    backend/migrations/ with the SAME blob and mode, the same name after the 14-digit version, and a different version
    (renames = {old basename: new basename}), and (b) modified regular files whose -U0 hunks pair line for line, each pair
    byte-equal after substituting old -> new (rnc_subst_map). Anything else, or anything unreadable, is (False, {}, why)."""
    try:
        for c_ in (old, new):
            if not re.fullmatch(r'[0-9a-f]{40}', c_ or ''): return False, {}, f'not a full head id: {c_!r}'
            if _rnc_git(G_, ['cat-file', '-e', c_ + '^{commit}'])[0] != 0: return False, {}, f'{c_[:8]} is not in the signer repo'
        rc, raw = _rnc_git(G_, ['diff-tree', '-r', '-z', '--no-renames', '--no-abbrev', '--raw', '--ignore-submodules=none', old, new])
        if rc != 0: return False, {}, f'diff-tree rc={rc}'
        parts = raw.split('\0')
        if parts and parts[-1] == '': parts.pop()
        if len(parts) % 2: return False, {}, 'unreadable diff-tree output'
        rem, add, mod = {}, {}, []
        for i in range(0, len(parts), 2):
            hd, path = parts[i], parts[i + 1]
            f_ = hd.lstrip(':').split(' ')
            if len(f_) != 5: return False, {}, f'unreadable diff-tree entry for {path}'
            om, nm, ob, nb, st = f_
            mg = RNC_MIG_RE.fullmatch(path)
            if st == 'D':
                if not mg: return False, {}, f'removed file {path} (not a migration)'
                rem[path] = (om, ob, mg.group(1), mg.group(2))
            elif st == 'A':
                if not mg: return False, {}, f'added file {path} (not a migration)'
                add[path] = (nm, nb, mg.group(1), mg.group(2))
            elif st == 'M':
                if om != nm: return False, {}, f'mode change {om} -> {nm} on {path}'
                if om not in ('100644', '100755'): return False, {}, f'{path} is not a regular file (mode {om})'
                if mg or path.startswith('backend/migrations/'): return False, {}, f'a migration file changed in place: {path}'
                mod.append(path)
            else: return False, {}, f'change kind {st} on {path}'
        renames = {}; used = set()
        for rp, (om, ob, ov, sfx) in sorted(rem.items()):
            hit = [ap for ap, (nm, nb, nv, nsfx) in add.items() if nb == ob and nsfx == sfx and nm == om and nv != ov]
            if len(hit) != 1: return False, {}, f'removed migration {rp} has {len(hit)} added twin(s) with its blob, mode and name (exactly one)'
            if hit[0] in used: return False, {}, f'added migration {hit[0]} pairs with two removed ones'
            used.add(hit[0]); renames[os.path.basename(rp)] = os.path.basename(hit[0])
        extra = sorted(set(add) - used)
        if extra: return False, {}, f'added migration {extra[0]} renames nothing (a new or changed migration)'
        if not renames: return False, {}, 'no renamed migration'
        mp = rnc_subst_map(renames)
        if mp is None: return False, {}, 'ambiguous renames (one old name maps to two new names)'
        for path in mod:
            rc, d_ = _rnc_git(G_, ['diff', '--no-renames', '--no-color', '--no-ext-diff', '--no-textconv', '--diff-algorithm=myers',
                                   '-U0', '--inter-hunk-context=0', '--src-prefix=a/', '--dst-prefix=b/', old, new, '--', path])
            if rc != 0: return False, {}, f'diff of {path} rc={rc}'
            w_ = rnc_pair_hunks(d_, mp)
            if w_: return False, {}, f'{path}: {w_}'
        return True, renames, f'{len(renames)} rename(s), {len(mod)} file(s) with reference lines only'
    except Exception as e_:
        return False, {}, f'could not read ({type(e_).__name__})'

def rnc_candidate(p, H, moves_text):
    """Pure. The previous head (40 hex) of PR p for current head H: the LATEST head-moves.log line with that PR and new == H,
    when its kind is not BASE-MERGE (that line alone decides). None otherwise."""
    old = None
    for l in (moves_text or '').splitlines():
        f_ = l.split('\t')
        if len(f_) >= 5 and f_[1] == str(p) and f_[3] == H: old = f_[2] if f_[4] != 'BASE-MERGE' else None
    return old if old and re.fullmatch(r'[0-9a-f]{40}', old) and old != H else None

def _rnc_newest(logs):
    """Pure. label -> (rc, log) of the newest step per label (by log mtime); a disk-guard / ENOSPC job ran nothing."""
    nw = {}
    for f, v in sorted(logs.items(), key=lambda kv: kv[1].get('mtime', 0)):
        if 'NOTRUN-DISK' in str(v.get('end', '')) or 'NOTRUN-ENOSPC' in str(v.get('end', '')): continue
        for lab, rc in v.get('steps', []): nw[lab] = (rc, f)
    return nw

def rnc_upgrade_order_row(logs):
    """Pure. (evidence, None) when a step at this head that is the newest of its label, rc 0, ran the sample_project-db test
    binary RNC_UO_BIN with >= 1 test passed (cargo 'Running ... deps/<bin>-<hash>' + 'test result', or nextest
    'PASS [..] sample_project-db::<bin> ...'); else (None, why)."""
    seen = []
    for lab, (rc, f) in sorted(_rnc_newest(logs).items()):
        ub = (logs[f].get('ub') or {}).get(lab) or {}
        n = (ub.get(RNC_UO_BIN) or 0) + (ub.get(f'NX:{RNC_UO_CRATE}::{RNC_UO_BIN}') or 0)
        if n >= 1 and rc == 0: return f'{f} {lab} {RNC_UO_BIN}={n}', None
        if n >= 1: seen.append(f'{lab} rc={rc} ({f})')
    return None, ('its newest step is red: ' + '; '.join(seen[:2]) if seen else f'no green step ran {RNC_UO_BIN}')

def rnc_schema_eq_row(logs, old, new):
    """Pure. (evidence, None) only when the newest SCHEMA_EQ_LABEL step at this head (new) is rc 0 and its log's @@SE record
    (the last schema-equality step of that log) has rc 0, exactly one GATE-CMD T:schema-equality line and exactly one
    SCHEMA-EQ VERDICT= line, the GATE-CMD args are exactly the pinned script sha + old40 (the credited previous head) + new40
    (this head), and the verdict full-matches SCHEMA_EQ_VERDICT_RE with old8/new8 = old[:8]/new[:8]; else (None, why)."""
    ent = _rnc_newest(logs).get(SCHEMA_EQ_LABEL)
    if not ent: return None, f'no {SCHEMA_EQ_LABEL} step'
    rc, f = ent
    if rc != 0: return None, f'newest {SCHEMA_EQ_LABEL} rc={rc} ({f})'
    se = logs[f].get('se')
    if not isinstance(se, dict): return None, f'no schema-equality record (@@SE) in {f}'
    if se.get('bad'): return None, f'{se["bad"]} ({f})'
    if se.get('rc') != 0: return None, f'@@SE rc={se.get("rc")} ({f})'
    if se.get('gcn') != 1: return None, f'{se.get("gcn")} "GATE-CMD {SCHEMA_EQ_LABEL}" lines in the step (exactly one) ({f})'
    if se.get('sen') != 1: return None, f'{se.get("sen")} "SCHEMA-EQ VERDICT=" lines in the step (exactly one) ({f})'
    want = f'{SCHEMA_EQ_LABEL} schema-eq.sh sha256={SCHEMA_EQ_SHA12} old={old} new={new}'
    if se.get('gcmd') != want: return None, f'GATE-CMD is "{str(se.get("gcmd"))[:150]}", not the pinned "{want}" ({f})'
    mm = re.fullmatch(SCHEMA_EQ_VERDICT_RE, se.get('verdict') or '')
    if not mm: return None, f'verdict is not the pinned PASS line ({str(se.get("verdict"))[:100] or "none"}) ({f})'
    if (mm.group(2), mm.group(3)) != (old[:8], new[:8]): return None, f'verdict names old={mm.group(2)} new={mm.group(3)}, not {old[:8]}/{new[:8]} ({f})'
    return f'{f} {SCHEMA_EQ_LABEL} migrations={mm.group(1)} script={SCHEMA_EQ_SHA12}', None

def rename_credit(G_, H, old, logs, logs_all, fetched, ok_dir=None, delta_fn=None):
    """(logs_for_grading, why_add, notes). Unchanged logs unless every condition holds (fail closed)."""
    o8, n8 = old[:8], H[:8]
    if not fetched: return logs, [], [f'RENAME-CREDIT: not checked vs {o8}: the head could not be fetched; graded on this head\'s rows only']
    rcpt = os.path.exists(os.path.join(ok_dir or RNC_GATED_OK, old))
    sig, red = row_state(old, logs_all)
    if not rcpt and (sig is None or red):
        return logs, [], [f'RENAME-CREDIT: {o8} is not eligible (no receipt, and ' + ('a red ended row there' if red else 'no ended row there') + ')']
    olds = {f: v for f, v in logs_all.items() if f'-{o8}-' in f}
    if not olds: return logs, [], [f'RENAME-CREDIT: {o8} has no job log to credit']
    ok, renames, dw = (delta_fn or rename_only_delta)(G_, old, H)
    if not ok: return logs, [], [f'RENAME-CREDIT: not a pure rename vs {o8}: {dw}']
    rn = ', '.join(f'{a_}->{b_}' for a_, b_ in sorted(renames.items()))
    uo, uw = rnc_upgrade_order_row(logs); se, sw = rnc_schema_eq_row(logs, old, H)
    why = []
    if not uo: why.append(f'R: rename-credit from {o8} needs green upgrade-order ({RNC_UO_CRATE} {RNC_UO_BIN}) at this head: {uw}')
    if not se: why.append(f'R: rename-credit from {o8} needs green {SCHEMA_EQ_LABEL} at this head: {sw}')
    if why: return logs, why, [f'RENAME-CREDIT: pure rename vs {o8} ({rn}); not credited until the required rows are green at {n8}']
    import copy
    tag = lambda f, h: re.sub(rf'-{h}$', '', stem(f))
    here = {tag(f, n8) for f in logs}
    merged = {f: copy.deepcopy(v) for f, v in olds.items() if tag(f, o8) not in here}
    merged.update(logs)
    return merged, [], [f'RENAME-CREDIT: rows from {o8} (renames: {rn}); required at {n8}: upgrade-order {uo}, schema-equality {se}'
                        + (f'; {len(olds) - (len(merged) - len(logs))} row(s) of {o8} replaced by this head\'s same-stem row' if len(merged) - len(logs) != len(olds) else '')]

# --- RESTACK-CREDIT (L9 12 Dec; observer spec 12 Dec, optimiser GO, standing ruling; the observer reads the first three receipts
# after install). When a PR's head moves ONLY by a merge of its base (head-moves.log BASE-MERGE), a GREEN cargo test step of the
# signed old head keeps its credit at the new head when the base movement cannot have reached it. Fail closed, every rule:
#  1. The PR's own change is identical: H's parents are exactly [old, X], X on the base, and the full `git patch-id --stable`
#     of mb_old..old equals that of X..H (mb_old = merge-base(old, X); X is the new merge-base). Any conflict resolution or
#     extra edit, docs included, breaks it. The old head must hold a receipt (gated-ok/<old>).
#  2. Per step: the base movement mb_old..X, mapped by the narrow planner's own path map (scripts/check-tests-lane.sh
#     scope_from_files at H: backend/crates/<c>/ -> c; backend/migrations/ or *.sql -> its DB_CRATES set; paths outside
#     backend/ -> scripts/check-tests-lane-readers.py --select at H; backend/Cargo.toml, Cargo.lock or any other backend/
#     path -> everything), touches no crate in the step's crates' path-dependency closure at H. Else the step re-runs.
#  3. Never carried: a red, a NOT-RUN, any step that is not a plain `cargo test -p <crate>` (gate scripts, exception-(b)
#     gates, migration-order, poster results, rustfmt, clippy, workspace-wide cargo), a log that did not end rc 0, a label
#     the new head already ran, the arm (the new head needs its own), and everything when a merge-base or tree is unreadable.
#  4. Receipt: "RESTACK-CREDIT <label> from <old8> mb <o8>-><n8> base-diff <n> files, none in scope".
RS_CARGO_RE = re.compile(r'\bcargo\s+(?:\+\S+\s+)?test\b')

def rs_step_crates(cmd):
    """Pure. The set of crates a plain cargo test step names with -p/--package (and `crate/feature` features), or None when
    the step is anything else (a script, several programs, no -p, --workspace/--all)."""
    if not cmd or not RS_CARGO_RE.search(cmd): return None
    if re.search(r'\.(sh|py)\b|\bbash\b|\bpython3?\b|--workspace\b|--all\b|\|', re.sub(r'(\.\./)?scripts/test-lane\.sh', '', cmd)): return None
    parts = [x for x in re.split(r'&&|;|\(|\)', cmd) if x.strip()]
    out = set()
    for part in parts:
        t = part.split()
        t = [x for x in t if x not in ('@TL@', 'cd', 'backend', 'env')]
        if not t: continue
        if t[0] != 'cargo': return None
        ps = [t[i + 1] for i, x in enumerate(t[:-1]) if x in ('-p', '--package')] + [x.split('=', 1)[1] for x in t if x.startswith('--package=')]
        if not ps: return None
        out |= set(ps)
        for i, x in enumerate(t):
            fs = t[i + 1] if x == '--features' and i + 1 < len(t) else (x.split('=', 1)[1] if x.startswith('--features=') else None)
            if fs: out |= {y.split('/')[0] for y in re.split(r'[ ,]', fs) if '/' in y}
    return out or None

def rs_crate_graph(tomls):
    """Pure. tomls: {path: text} for backend/Cargo.toml and backend/crates/*/Cargo.toml. (dir2pkg, deps) where deps[pkg] is
    the set of local packages it names in any dependency table (normal, dev, build, target.*), by key, package= or path."""
    import tomllib
    dir2pkg, raw = {}, {}
    for pth, txt in tomls.items():
        if pth == 'backend/Cargo.toml': continue
        d_ = tomllib.loads(txt); nm = d_['package']['name'] if isinstance(d_.get('package', {}).get('name'), str) else None
        if not nm: raise ValueError(f'{pth}: no package name')
        dir2pkg[pth.split('/')[2]] = nm; raw[nm] = d_
    loc = set(dir2pkg.values())
    wsd = {}   # [workspace.dependencies]: a `x = { workspace = true }` dependency resolves through the root's entry
    if 'backend/Cargo.toml' in tomls:
        wsd = (tomllib.loads(tomls['backend/Cargo.toml']).get('workspace') or {}).get('dependencies') or {}
    def tables(d_):
        for k in ('dependencies', 'dev-dependencies', 'build-dependencies'):
            if isinstance(d_.get(k), dict): yield d_[k]
        for tv in (d_.get('target') or {}).values():
            if isinstance(tv, dict): yield from tables(tv)
    deps = {}
    for nm, d_ in raw.items():
        s_ = set()
        for tb in tables(d_):
            for k, v in tb.items():
                cand = {k}
                if isinstance(v, dict) and v.get('workspace') is True and isinstance(wsd.get(k), dict): v = dict(wsd[k], **{x_: y_ for x_, y_ in v.items() if x_ != 'workspace'})
                if isinstance(v, dict):
                    if isinstance(v.get('package'), str): cand.add(v['package'])
                    if isinstance(v.get('path'), str): cand.add(dir2pkg.get(os.path.basename(v['path'].rstrip('/')), ''))
                s_ |= cand & loc
        deps[nm] = s_ - {nm}
    return dir2pkg, deps

def rs_closure(pkgs, deps):
    seen, todo = set(), list(pkgs)
    while todo:
        x = todo.pop()
        if x in seen: continue
        seen.add(x); todo += list(deps.get(x, ()))
    return seen

def rs_base_scope(files, dir2pkg, db_crates, readers_fn):
    """Pure but for readers_fn. ('ALL', why) or (set_of_packages, None) for the base movement's files (rule 2's path map)."""
    out, outside = set(), []
    for f in files:
        if f.startswith('backend/crates/'):
            d_ = f.split('/')[2]
            if d_ not in dir2pkg: return 'ALL', f'{f}: a crate folder with no Cargo.toml at the head'
            out.add(dir2pkg[d_])
        elif f.startswith('backend/migrations/') or f.endswith('.sql'):
            if not db_crates: return 'ALL', f'{f}: the DB crate set could not be read'
            out |= set(db_crates)
        elif f.startswith('backend/'): return 'ALL', f'{f} (workspace or backend file outside a crate)'
        else: outside.append(f)
    if outside:
        r_ = readers_fn(outside)
        if r_ is None: return 'ALL', 'check-tests-lane-readers.py --select could not look'
        for c in r_:
            if c not in set(dir2pkg.values()): return 'ALL', f'reader crate {c} unknown at the head'
        out |= set(r_)
    return out, None

def restack_candidate(p, H, moves_text):
    """Pure. The old head (40 hex) when the LATEST head-moves.log line for PR p with new == H is BASE-MERGE; else None."""
    old = None
    for l in (moves_text or '').splitlines():
        f_ = l.split('\t')
        if len(f_) >= 5 and f_[1] == str(p) and f_[3] == H: old = f_[2] if f_[4] == 'BASE-MERGE' else None
    return old if old and re.fullmatch(r'[0-9a-f]{40}', old) and old != H else None

def rs_git_facts(G_, old, H, base_ref, sh_fn):
    """(facts, None) or (None, why). Rule 1 plus everything rule 2 needs read from git at H."""
    r, o = sh_fn(['git', '-C', G_, 'rev-list', '--parents', '-n', '1', H]); ps = o.split()
    if r != 0 or len(ps) != 3: return None, f'the head is not a two-parent merge'
    chain = 0
    if ps[1] != old:   # RESTACK-R docs-chain (observer YES 12 Dec): F may differ from old only via DOCS-DELTA condition 1
        F_ = ps[1]
        if sh_fn(['git', '-C', G_, 'merge-base', '--is-ancestor', old, F_])[0] != 0: return None, f'its first parent {F_[:8]} is not the signed head {old[:8]}'
        r, o_ = sh_fn(['git', '-C', G_, 'rev-list', '--parents', f'{old}..{F_}'])
        cs_ = [l.split() for l in o_.splitlines() if l.strip()] if r == 0 else None
        if not cs_ or any(len(c) != 2 for c in cs_): return None, f'its first parent {F_[:8]} is not the signed head {old[:8]} (no linear chain to it)'
        r, fp_ = sh_fn(['git', '-C', G_, 'rev-list', '--first-parent', f'{old}..{F_}'])
        if r != 0 or len(fp_.split()) != len(cs_): return None, f'the chain {old[:8]}..{F_[:8]} is not linear'
        for c in cs_:
            r, fl_ = sh_fn(['git', '-C', G_, 'diff-tree', '--no-commit-id', '--name-only', '-r', '--no-renames', c[0]])
            fs_ = [x for x in fl_.split('\n') if x.strip()] if r == 0 else None
            if not fs_ or any(not (DD_DOC_RE.fullmatch(x) or RS_SKILL_RE.fullmatch(x)) for x in fs_):
                return None, f'the chain {old[:8]}..{F_[:8]}: commit {c[0][:8]} is not documentation-only (Documentation/**/*.md, .claude/skills/**/*.md)'
        chain = len(cs_)
    X = ps[2]
    if sh_fn(['git', '-C', G_, 'merge-base', '--is-ancestor', X, base_ref])[0] != 0: return None, f'its second parent {X[:8]} is not on the base'
    r, mbo = sh_fn(['git', '-C', G_, 'merge-base', old, X]); mbo = mbo.strip()
    if r != 0 or not re.fullmatch(r'[0-9a-f]{40}', mbo): return None, 'the old merge-base could not be read'
    # RESTACK-R (observer YES 12 Dec, 3 conditions): rule 1 compares the patch-id over every path EXCEPT Documentation/**/*.md
    # (.md outside Documentation/, and .tsv/.json/assets under it, all count). Each Documentation/**/*.md path the new PR diff
    # still touches must be in the old diff with the SAME per-path patch-id; a path the old diff touched and the new one does
    # not is a RESTORATION, proved by blob identity (H:<path> == X:<path>, or absent at both). Anything else: no credit.
    DX = ':(exclude,glob)Documentation/**/*.md'
    # observer 12 Dec: .claude/skills/**/*.md pages count like Documentation/**/*.md for RESTORATIONS ONLY: a skill page the old PR
    # diff touched and the new one does not, with H:path == X:path, leaves the code patch-id; every other skill-page change stays in it.
    def spaths(a, b):
        r_, o_ = sh_fn(['git', '-C', G_, 'diff', '--name-only', '--no-renames', a, b, '--', ':(glob).claude/skills/**/*.md'])
        return None if r_ != 0 else {x for x in o_.split('\n') if x.strip()}
    so_, sn_ = spaths(mbo, old), spaths(X, H)
    if so_ is None or sn_ is None: return None, 'the skill pages could not be listed'
    srest = []
    for d_ in sorted(so_ - sn_):
        bh = sh_fn(['git', '-C', G_, 'rev-parse', '-q', '--verify', f'{H}:{d_}']); bx = sh_fn(['git', '-C', G_, 'rev-parse', '-q', '--verify', f'{X}:{d_}'])
        if (bh[0] == 0) == (bx[0] == 0) and (bh[0] != 0 or bh[1].strip() == bx[1].strip()): srest.append(d_)
    SX = [f':(exclude,literal){d_}' for d_ in srest]
    def pid(a, b, spec):
        r_, d_ = sh_fn(['git', '-C', G_, 'diff', '--no-renames', '--binary', a, b, '--'] + spec)
        if r_ != 0: return None
        if not d_.strip(): return 'EMPTY'
        r2, o2 = sh_fn(['git', 'patch-id', '--stable'], inp=d_)
        return o2.split()[0] if r2 == 0 and o2.split() else None
    a_, b_ = pid(mbo, old, ['.', DX] + SX), pid(X, H, ['.', DX] + SX)
    if not a_ or not b_: return None, 'patch-id could not be computed'
    if a_ != b_: return None, f'the PR\'s own change differs (code patch-id {a_[:8]} at {old[:8]} vs {b_[:8]} now): a resolution or an edit'
    def dpaths(a, b):
        r_, o_ = sh_fn(['git', '-C', G_, 'diff', '--name-only', '--no-renames', a, b, '--', ':(glob)Documentation/**/*.md'])
        return None if r_ != 0 else {x for x in o_.split('\n') if x.strip()}
    po, pn = dpaths(mbo, old), dpaths(X, H)
    if po is None or pn is None: return None, 'the documentation paths could not be listed'
    if pn - po: return None, f'the PR now changes {sorted(pn - po)[0]}, a page it did not change at {old[:8]} (an edit, not a restoration)'
    for d_ in sorted(pn):
        x1, x2 = pid(mbo, old, [d_]), pid(X, H, [d_])
        if not x1 or not x2 or x1 != x2: return None, f'{d_}: its change differs from the signed head\'s (not a restoration to the base)'
    restored = sorted((po - pn) | set(srest))
    for d_ in restored:
        bh = sh_fn(['git', '-C', G_, 'rev-parse', '-q', '--verify', f'{H}:{d_}']); bx = sh_fn(['git', '-C', G_, 'rev-parse', '-q', '--verify', f'{X}:{d_}'])
        if (bh[0] == 0) != (bx[0] == 0) or (bh[0] == 0 and bh[1].strip() != bx[1].strip()): return None, f'{d_}: not restored to the base blob (H vs X differ)'
    r, fl = sh_fn(['git', '-C', G_, 'diff', '--name-only', '--no-renames', mbo, X])
    if r != 0: return None, 'the base movement could not be listed'
    files = [x for x in fl.split('\n') if x.strip()]
    r, ls_ = sh_fn(['git', '-C', G_, 'ls-tree', '-r', '--name-only', H, '--', 'backend/Cargo.toml', 'backend/crates'])
    if r != 0: return None, 'the head tree could not be listed'
    tp = [x for x in ls_.split('\n') if x == 'backend/Cargo.toml' or re.fullmatch(r'backend/crates/[^/]+/Cargo\.toml', x)]
    tomls = {}
    for t_ in tp:
        r, tx = sh_fn(['git', '-C', G_, 'show', f'{H}:{t_}'])
        if r != 0: return None, f'{t_} could not be read'
        tomls[t_] = tx
    r, lane = sh_fn(['git', '-C', G_, 'show', f'{H}:scripts/check-tests-lane.sh'])
    m_ = re.search(r'^DB_CRATES=\(([^)]*)\)', lane, re.M) if r == 0 else None
    db = m_.group(1).split() if m_ else None
    return dict(X=X, mbo=mbo, pid=a_, files=files, tomls=tomls, db=db, restored=restored, chain=chain), None

def rs_parse_readers(out):
    """Pure. The crates check-tests-lane-readers.py --select names, one `READ <crate> <binary|*> <path>` line per match (its
    only output shape since 5 Dec), or None (fail closed: scope ALL) when any non-blank line has another shape. .47: the
    old parse took the first word, "READ", as the crate, so every reader hit read as an unknown crate (scope ALL)."""
    cr = set()
    for l_ in (out or '').splitlines():
        if not l_.strip() or l_.startswith('#'): continue
        f_ = l_.split()
        if len(f_) < 4 or f_[0] != 'READ': return None
        cr.add(f_[1])
    return cr

def rs_readers_fn(G_, H, sh_fn):
    """readers_fn for rs_base_scope: runs the head's own check-tests-lane-readers.py --select (isolated copy of its two files)."""
    def f(paths):
        import tempfile, shutil
        d_ = tempfile.mkdtemp(prefix='l9-rs-'); 
        try:
            os.makedirs(d_ + '/scripts')
            for n_ in ('check-tests-lane-readers.py', 'check-tests-lane-readers.tsv'):
                r, tx = sh_fn(['git', '-C', G_, 'show', f'{H}:scripts/{n_}'])
                if r != 0: return None
                open(f'{d_}/scripts/{n_}', 'w').write(tx)
            r = subprocess.run(['python3', '-I', 'scripts/check-tests-lane-readers.py', '--select'], cwd=d_, input='\n'.join(paths) + '\n',
                               capture_output=True, text=True, timeout=60)
            if r.returncode != 0: return None
            return rs_parse_readers(r.stdout)
        except Exception: return None
        finally: shutil.rmtree(d_, ignore_errors=True)
    return f

def restack_credit(G_, p, H, old, logs, logs_all, fetched, ok_dir=None, sh_fn=None, cmd_fn=None, readers_fn=None, facts=None):
    """(logs_for_grading, notes). Unchanged logs unless rules 1-3 hold; then each carriable green step of the old head
    is added as a copy of its log holding only the carried steps. Never raises past the caller's try."""
    o8, n8 = old[:8], H[:8]
    if not fetched: return logs, [f'RESTACK-NO: vs {o8}: the head could not be fetched']
    if not os.path.exists(os.path.join(ok_dir or OK, old)):
        rs_trial(G_, p, H, old, logs, logs_all, fetched, sh_fn, cmd_fn, readers_fn, facts)   # RS-TRIAL: record only, never raises
        return logs, [f'RESTACK-NO: {o8} was never signed (no receipt)']
    sh_fn = sh_fn or sh; cmd_fn = cmd_fn or step_cmd
    fx_, w_ = facts if facts is not None else rs_git_facts(G_, old, H, f'refs/l9s/base-{p}', sh_fn)
    if fx_ is None: return logs, [f'RESTACK-NO: vs {o8}: {w_}']
    try: dir2pkg, deps = rs_crate_graph(fx_['tomls'])
    except Exception as e_: return logs, [f'RESTACK-NO: vs {o8}: the crate graph could not be read ({type(e_).__name__})']
    rf_ = readers_fn or rs_readers_fn(G_, H, sh_fn)
    scope, sw = rs_base_scope(fx_['files'], dir2pkg, fx_['db'], rf_)
    nf = len(fx_['files']); mbs = f"mb {fx_['mbo'][:8]}->{fx_['X'][:8]}"
    rst = fx_.get('restored') or []; rrd = set(); rtail = f" via docs-chain {fx_['chain']} commits" if fx_.get('chain') else ''
    if rst:   # RESTACK-R: the restored pages are read like DOCS-DELTA's
        for d_ in rst:
            r_ = rf_([d_])
            if r_ is None: return logs, [f'RESTACK-NO: vs {o8}: readers.py --select could not read the restored page {d_}']
            rrd |= set(r_)
        rtail += f"; restored {len(rst)} page(s) ({', '.join(rst[:5])}{', ...' if len(rst) > 5 else ''}), readers: {','.join(sorted(rrd)) or 'none'}"
    olds = {f: v for f, v in logs_all.items() if f'-{o8}-' in f}
    newest = {}
    for f, v in sorted(olds.items(), key=lambda kv: kv[1].get('mtime', 0)):
        for lab, rc in v.get('steps', []): newest[lab] = (rc, f)
    here = {lab for v in logs.values() for lab, _ in v.get('steps', [])} | {lab for v in logs.values() for lab in v.get('notrun', [])}
    notes, carry = [], {}
    for lab, (rc, f) in sorted(newest.items()):
        v = olds[f]
        if lab in here: notes.append(f'RESTACK-NO {lab}: this head ran it'); continue
        if rc != 0: notes.append(f'RESTACK-NO {lab}: red rc={rc} at {o8}'); continue
        if v.get('end') != 'DETACHED-END rc=0': notes.append(f'RESTACK-NO {lab}: its log {f} ended {str(v.get("end"))[:30]}'); continue
        if lab in v.get('notrun', []): notes.append(f'RESTACK-NO {lab}: NOT-RUN at {o8}'); continue
        cr = rs_step_crates(cmd_fn(f, lab))
        if not cr: notes.append(f'RESTACK-NO {lab}: not a plain cargo test -p step (re-runs)'); continue
        if not cr <= set(dir2pkg.values()): notes.append(f'RESTACK-NO {lab}: crate(s) {sorted(cr - set(dir2pkg.values()))} unknown at {n8}'); continue
        if scope == 'ALL': notes.append(f'RESTACK-NO {lab}: base movement in scope of every step: {sw}'); continue
        hit = rs_closure(cr, deps) & scope
        if hit: notes.append(f'RESTACK-NO {lab}: {mbs} base-diff {nf} files touches {sorted(hit)[:3]}'); continue
        rh_ = rs_closure(cr, deps) & rrd
        if rh_: notes.append(f'RESTACK-NO {lab}: a restored page is read by {sorted(rh_)[:3]}{rtail}'); continue
        carry.setdefault(f, []).append((lab, rc))
        notes.append(f'RESTACK-CREDIT {lab} from {o8} {mbs} base-diff {nf} files, none in scope{rtail}')
    if not carry: return logs, notes
    import copy
    merged = dict(logs)
    for f, st in carry.items():
        c_ = copy.deepcopy(olds[f]); c_['steps'] = st; c_['notrun'] = []; c_['gateev'] = {}; c_['fi'] = {}; c_['passed'] = 0; c_['restack_from'] = old
        merged[f] = c_
    return merged, notes


# --- WINDOW-CREDIT (.81, L9 15 Dec). Captain /blockers 16:08 AEDT ("give the chat branch priority to merge once a day"), via the
# observer and the XO; observer rulings 16:30 and 16:36 AEDT (delegated; not the Captain's words), XO battery minute 16:3x AEDT.
# Design: /var/tmp/lane-nine/window-arm/DESIGN.md (L9 + L6, one page). A window PR (head branch window/...) with rr/window-arm-<PR>.txt
# (L6's launcher is its only writer: one `cut <head40> <utc>` line, then `head <head40> <utc>` lines in order) is graded on its
# own head's rows PLUS, per step, the step's newest run at an earlier listed head when that run is green and the tree difference
# from that head to this one touches none of the step's inputs: a plain cargo test step by RESTACK's rule 2 (rs_base_scope /
# rs_closure, unchanged); a flutter step of one app when nothing under that app or packages/ changed. Never credited this way:
# gate and script steps (v1), label gates (gated rows), the governance battery, CI (rustfmt, flutter-analyze), clippy, the arm.
# Fail closed: no or malformed arm file, an unlisted head, an unreadable tree, crate graph, readers or command -> the step re-runs.
# The newest RUN decides: a newer red or NOT-RUN is never passed over for an older green. No credit for a running row (R: stays).
WINDOW_HEAD_RE = re.compile(r'window/')
# RECORD-ONLY (observer 16:44 AEDT, the Captain's 6 Dec condition: a new credit rule is "trialled in record-only mode before it
# credits anything", read by the observer AND the Captain). One switch file decides: `on` credits; anything else, missing or
# unreadable is `record`: the credit is computed and logged (WINDOW-WOULD-CREDIT, window_rerun_would) and changes NO verdict,
# NO why and NO other credit (RENAME / RESTACK / DOCS-DELTA run as in .80). Read each round; a change is logged.
WINDOW_MODE_FILE = os.environ.get('AUTOSIGN_WINDOW_MODE_FILE') or '/var/tmp/lane-nine/window-arm/MODE'
WINDOW_MODE_LAST = os.environ.get('AUTOSIGN_WINDOW_MODE_LAST') or '/var/tmp/lane-nine/window-arm/.mode-last'
WINDOW_ARM_DIR = os.environ.get('AUTOSIGN_WINDOW_ARM_DIR') or None   # tests only; None = RR

def window_mode(path=None):
    try: return 'on' if open(path or WINDOW_MODE_FILE).read().strip() == 'on' else 'record'
    except Exception: return 'record'

def window_mode_note(mode, last_path=None, write=False):
    """'WINDOW-MODE <mode> (was <last>)' when the mode differs from the last one recorded, else None. Writes only when asked
    (the --sign rounds), so a dry read never takes the change line from the round log."""
    lp = last_path or WINDOW_MODE_LAST
    try: last = open(lp).read().strip()
    except Exception: last = ''
    if last == mode: return None
    if write:
        try:
            open(lp + '.new', 'w').write(mode + '\n'); os.replace(lp + '.new', lp)
        except Exception: pass
    return f'WINDOW-MODE {mode} (was {last or "unset"})'
WINDOW_NEVER = ('rustfmt', 'flutter-analyze', 'governance-safety-battery')
WINDOW_APPS = ('chat', 'frontend')

def window_arm_read(p, rr=None):
    """(heads, None) with heads = [cut, head, ...] in file order, or (None, why). Fail closed on any doubt."""
    path = f'{rr or RR}/window-arm-{p}.txt'
    try: lines = open(path).read().splitlines()
    except FileNotFoundError: return None, f'no rr/window-arm-{p}.txt'
    except (OSError, UnicodeDecodeError) as e_: return None, f'rr/window-arm-{p}.txt unreadable ({type(e_).__name__})'
    heads = []
    for l_ in lines:
        if not l_.strip() or l_.startswith('#'): continue
        f_ = l_.split()
        if len(f_) < 2 or f_[0] not in ('cut', 'head') or not re.fullmatch(r'[0-9a-f]{40}', f_[1]):
            return None, f'rr/window-arm-{p}.txt: malformed line {l_[:60]!r}'
        if (f_[0] == 'cut') != (not heads): return None, f'rr/window-arm-{p}.txt: the cut line must be the first and only cut'
        if f_[1] in heads: return None, f'rr/window-arm-{p}.txt: head {f_[1][:8]} listed twice'
        heads.append(f_[1])
    if not heads: return None, f'rr/window-arm-{p}.txt: no cut line'
    return heads, None

def window_candidate(p, m, rr=None):
    """The earlier listed heads (newest first) for an armed window PR at its current head, else None. No git."""
    if not m or not WINDOW_HEAD_RE.match(m.get('headRefName') or ''): return None
    heads, _ = window_arm_read(p, rr or WINDOW_ARM_DIR)
    H = m.get('headRefOid') or ''
    if not heads or H not in heads: return None
    return list(reversed(heads[:heads.index(H)]))

WINDOW_CARGO_RE = re.compile(r'(?:^|[\s;(&|])cargo\s+(?:\+\S+\s+)?(test|check|nextest\s+run)\b([^;&|>)]*)')

def window_cargo_crates(cmd):
    """Pure. The crates of a cargo step, bare or in L6's lane wrapper (`( @TL@ cargo test ... > /tmp/x 2>&1; r=$?; cat ...;
    grep ...; exit $r )`), or None. Every `cargo` call must be test / check / nextest run naming -p; none may run a repo script
    (scripts/, *.sh, *.py) or --workspace / --all. Features `crate/feature` add that crate (as rs_step_crates)."""
    if not cmd or re.search(r'\bscripts/|\.(sh|py)\b|--workspace\b|--all\b', cmd): return None
    calls = len(re.findall(r'(?:^|[\s;(&|])cargo\b', cmd))
    segs = WINDOW_CARGO_RE.findall(cmd)
    if not segs or len(segs) != calls: return None
    out = set()
    for _, rest in segs:
        t = rest.split()
        ps = [t[i + 1] for i, x in enumerate(t[:-1]) if x in ('-p', '--package')] + [x.split('=', 1)[1] for x in t if x.startswith('--package=')]
        if not ps: return None
        out |= set(ps)
        for i, x in enumerate(t):
            fs = t[i + 1] if x == '--features' and i + 1 < len(t) else (x.split('=', 1)[1] if x.startswith('--features=') else None)
            if fs: out |= {y.split('/')[0] for y in re.split(r'[ ,]', fs) if '/' in y}
    return out or None

def window_kind(lab, cmd):
    """Pure. ('cargo', crates) | ('flutter', app) | ('never', why) | ('rerun', why)."""
    base = lab[2:] if lab.startswith('T:') else lab
    if re.fullmatch(r'[A-Za-z0-9_.-]+\[[^\]]*\]', base): return 'never', 'a label gate (a gated row) re-runs at every final head'
    if base in WINDOW_NEVER or base.startswith('clippy'): return 'never', 'CI, clippy and the governance battery are never tree-credited'
    if not cmd: return 'rerun', 'its command could not be read'
    cr = window_cargo_crates(cmd)
    if cr: return 'cargo', cr
    if re.search(r'\bflutter\s+(test|analyze)\b', cmd) and not re.search(r'(?:^|[\s;(&|])cargo\b', cmd):
        if re.search(r'\bscripts/|\.(sh|py)\b', cmd): return 'rerun', 'a flutter step that runs a repo script'
        apps = {a_ for a_ in WINDOW_APPS if re.search(r'\bcd\s+(\.\./)?' + a_ + r'\b', cmd)}
        if len(apps) == 1: return 'flutter', apps.pop()
        return 'rerun', 'a flutter step whose app could not be told (one `cd chat` or `cd frontend` is needed)'
    if re.search(r'(?:^|[\s;(&|])cargo\b', cmd): return 'rerun', 'a cargo step this rule cannot read (no -p, another cargo verb, or a script)'
    return 'never', 'a gate or script step (v1: gates are never tree-credited)'

def window_app_reads(G_, H, app, sh_fn):
    """The repo paths an app's tests name outside the app, as prefixes (cwd = the app folder: '../backend/x' -> 'backend/x'),
    or 'ALL' (a bare '..' / '../' literal, Directory.current.parent, or the grep could not run). chat tests read backend
    sources, docs and scripts by literal path (e.g. chat/test/mcp/mcp_contract_test.dart: '../backend/crates/sampleci-mcp/src/contract.rs')."""
    dirs = [f'{app}/test', f'{app}/integration_test', f'{app}/test_driver']
    r, o = sh_fn(['git', '-C', G_, 'grep', '-h', '-o', '-I', '-E', r"""['"](\.\.(/[^'"]*)?|Directory\.current\.parent)['"]?""", H, '--'] + dirs)
    if r not in (0, 1): return 'ALL'
    r2, o2 = sh_fn(['git', '-C', G_, 'grep', '-l', '-I', '-F', 'Directory.current.parent', H, '--'] + dirs)
    if r2 == 0 and o2.strip(): return 'ALL'
    if r2 not in (0, 1): return 'ALL'
    out = set()
    for lit in o.split('\n'):
        lit = lit.strip().strip('\'"')
        if not lit: continue
        if lit in ('..', '../'): return 'ALL'
        nrm = os.path.normpath(os.path.join(app, lit))
        if nrm.startswith('..') or nrm in ('.', ''): continue   # outside the repo (a relative import from a test file)
        out.add(nrm)
    return out

def window_head_facts(G_, H, sh_fn):
    """(dir2pkg, deps, db_crates) read at H, or raises (the caller's try turns it into WINDOW-NO for every cargo step)."""
    r, ls_ = sh_fn(['git', '-C', G_, 'ls-tree', '-r', '--name-only', H, '--', 'backend/Cargo.toml', 'backend/crates'])
    if r != 0: raise RuntimeError('the head tree could not be listed')
    tomls = {}
    for t_ in [x for x in ls_.split('\n') if x == 'backend/Cargo.toml' or re.fullmatch(r'backend/crates/[^/]+/Cargo\.toml', x)]:
        r, tx = sh_fn(['git', '-C', G_, 'show', f'{H}:{t_}'])
        if r != 0: raise RuntimeError(f'{t_} could not be read')
        tomls[t_] = tx
    dir2pkg, deps = rs_crate_graph(tomls)
    r, lane = sh_fn(['git', '-C', G_, 'show', f'{H}:scripts/check-tests-lane.sh'])
    m_ = re.search(r'^DB_CRATES=\(([^)]*)\)', lane, re.M) if r == 0 else None
    return dir2pkg, deps, (m_.group(1).split() if m_ else None)

def window_credit(G_, p, H, earlier, logs, logs_all, fetched, sh_fn=None, cmd_fn=None, readers_fn=None, facts=None):
    """(logs_for_grading, notes, rerun). earlier: the listed heads before H, newest first (window_candidate). Each creditable
    green step is added as a copy of its log holding only the credited steps. rerun: every step seen at an earlier head that
    was not credited (L6 places exactly these plus the label gates and the battery). Never raises past the caller's try."""
    h8 = H[:8]
    if not fetched: return logs, [f'WINDOW-NO: vs {h8}: the head could not be fetched (graded on this head\'s rows only)'], []
    sh_fn = sh_fn or sh; cmd_fn = cmd_fn or step_cmd
    here = {lab for v in logs.values() for lab, _ in v.get('steps', [])} | {lab for v in logs.values() for lab in v.get('notrun', [])}
    seen = {}   # label -> (X, rc or 'NOTRUN', file) at the NEWEST earlier head that ran it
    olds_by = {}
    for X in earlier:
        olds = {f: v for f, v in logs_all.items() if f'-{X[:8]}-' in f}
        olds_by[X] = olds
        newest = {}
        for f, v in sorted(olds.items(), key=lambda kv: kv[1].get('mtime', 0)):
            for lab, rc in v.get('steps', []): newest[lab] = (rc, f)
            for lab in v.get('notrun', []): newest[lab] = ('NOTRUN', f)
        for lab, (rc, f) in newest.items():
            if lab not in seen: seen[lab] = (X, rc, f)
    notes, rerun, carry = [], [], {}
    gfacts, dcache, scache, reads = facts, {}, {}, {}
    rf_ = readers_fn or rs_readers_fn(G_, H, sh_fn)
    for lab in sorted(seen):
        if lab in here: continue
        X, rc, f = seen[lab]; x8 = X[:8]; v = olds_by[X][f]
        def no(why_):
            notes.append(f'WINDOW-NO {lab}: {why_}'); rerun.append(lab)
        if rc == 'NOTRUN': no(f'NOT-RUN at {x8} (its newest run)'); continue
        if rc != 0: no(f'red rc={rc} at {x8} (its newest run)'); continue
        if v.get('end') != 'DETACHED-END rc=0': no(f'its log {f} at {x8} ended {str(v.get("end"))[:30]}'); continue
        kind, arg = window_kind(lab, cmd_fn(f, lab))
        if kind in ('never', 'rerun'): no(arg); continue
        if X not in dcache:
            r_, o_ = sh_fn(['git', '-C', G_, 'diff', '--name-only', '--no-renames', X, H])
            dcache[X] = [x for x in o_.split('\n') if x.strip()] if r_ == 0 else None
        D = dcache[X]
        if D is None: no(f'the tree difference {x8}..{h8} could not be read'); continue
        if kind == 'flutter':
            hit = [x for x in D if x.startswith(arg + '/') or x.startswith('packages/')]
            if hit: no(f'{x8}..{h8} D={len(D)} files touches {arg}/ or packages/ ({hit[0]})'); continue
            if arg not in reads: reads[arg] = window_app_reads(G_, H, arg, sh_fn)
            if reads[arg] == 'ALL': no(f'{arg} tests name paths outside {arg}/ this rule cannot bound'); continue
            hit = [x for x in D if any(x == r_ or x.startswith(r_.rstrip('/') + '/') for r_ in reads[arg])]
            if hit: no(f'{x8}..{h8} D={len(D)} files touches {hit[0]}, which {arg} tests read by path'); continue
        else:
            if gfacts is None:
                try: gfacts = window_head_facts(G_, H, sh_fn)
                except Exception as e_: gfacts = ('ERR', str(e_)[:80] or type(e_).__name__)
            if gfacts[0] == 'ERR': no(f'the crate graph at {h8} could not be read ({gfacts[1]})'); continue
            dir2pkg, deps, db = gfacts
            if not arg <= set(dir2pkg.values()): no(f'crate(s) {sorted(arg - set(dir2pkg.values()))} unknown at {h8}'); continue
            if X not in scache: scache[X] = rs_base_scope(D, dir2pkg, db, rf_)
            scope, sw = scache[X]
            if scope == 'ALL': no(f'{x8}..{h8} D={len(D)} files in scope of every step: {sw}'); continue
            hit = rs_closure(arg, deps) & scope
            if hit: no(f'{x8}..{h8} D={len(D)} files touches {sorted(hit)[:3]}'); continue
        carry.setdefault((X, f), []).append((lab, rc))
        notes.append(f'WINDOW-CREDIT {lab} from {x8} D={len(D)} files, none in scope')
    if not carry: return logs, notes, rerun
    import copy
    merged = dict(logs)
    for (X, f), st in carry.items():
        c_ = copy.deepcopy(olds_by[X][f]); c_['steps'] = st; c_['notrun'] = []; c_['gateev'] = {}; c_['fi'] = {}; c_['passed'] = 0; c_['window_from'] = X
        merged[f] = c_
    return merged, notes, rerun


# --- RS-TRIAL (L9 13 Dec; observer YES 15:4x AEDT (delegated; not the Captain's words), via the Optimiser; XO YES ~05:0xZ).
# A 24-hour RECORD-ONLY trial: when RESTACK-CREDIT refuses only because the old head was never signed (no receipt), log what
# would have carried under rules 1-3 unchanged. It grants nothing and changes no grade, note or verdict: it reads, appends one
# JSON line per (PR, old head, new head) to RS_TRIAL_FILE, and swallows every error (logged to the same file). Per step it
# records the decision and the scope rule that decided it; scripts/rs-trial-oracle.py later adds each would-carry step's rc and
# seconds at the new head from the train store (the false-carry oracle).
RS_TRIAL_FILE = os.environ.get('AUTOSIGN_RS_TRIAL_FILE') or '/var/tmp/lane-nine/rs-trial.jsonl'
RS_TRIAL_UNTIL = os.environ.get('AUTOSIGN_RS_TRIAL_UNTIL') or '2026-12-14T05:30:00Z'

def rs_trial_seen(path, key):
    try:
        with open(path) as f_:
            return any(f'"key": "{key}"' in l_ for l_ in f_)
    except FileNotFoundError:
        return False

def rs_trial_decide(G_, H, old, logs, logs_all, sh_fn, cmd_fn, readers_fn, facts, base_ref):
    """Pure but for git/readers. (record, None) or (None, why): rule 1 and every per-step rule of restack_credit, the receipt
    rule aside. Each step: (label, 'carry'|'rerun', rule)."""
    o8, n8 = old[:8], H[:8]
    fx_, w_ = facts if facts is not None else rs_git_facts(G_, old, H, base_ref, sh_fn)
    if fx_ is None: return None, f'rule1: {w_}'
    dir2pkg, deps = rs_crate_graph(fx_['tomls'])
    rf_ = readers_fn or rs_readers_fn(G_, H, sh_fn)
    scope, sw = rs_base_scope(fx_['files'], dir2pkg, fx_['db'], rf_)
    rrd = set()
    for d_ in (fx_.get('restored') or []):
        r_ = rf_([d_])
        if r_ is None: return None, f'readers could not read the restored page {d_}'
        rrd |= set(r_)
    olds = {f: v for f, v in logs_all.items() if f'-{o8}-' in f}
    newest = {}
    for f, v in sorted(olds.items(), key=lambda kv: kv[1].get('mtime', 0)):
        for lab, rc in v.get('steps', []): newest[lab] = (rc, f)
    here = {lab for v in logs.values() for lab, _ in v.get('steps', [])} | {lab for v in logs.values() for lab in v.get('notrun', [])}
    steps = []
    for lab, (rc, f) in sorted(newest.items()):
        v = olds[f]
        if lab in here: steps.append((lab, 'rerun', 'ran-at-new-head')); continue
        if rc != 0: steps.append((lab, 'rerun', f'red rc={rc}')); continue
        if v.get('end') != 'DETACHED-END rc=0': steps.append((lab, 'rerun', 'log-not-ended-rc0')); continue
        if lab in v.get('notrun', []): steps.append((lab, 'rerun', 'notrun')); continue
        cr = rs_step_crates(cmd_fn(f, lab))
        if not cr: steps.append((lab, 'rerun', 'not-plain-cargo-test-p')); continue
        if not cr <= set(dir2pkg.values()): steps.append((lab, 'rerun', 'crate-unknown')); continue
        if scope == 'ALL': steps.append((lab, 'rerun', f'scope-ALL: {sw}')); continue
        cl = rs_closure(cr, deps)
        hit = cl & scope
        if hit: steps.append((lab, 'rerun', f'closure-hit: {",".join(sorted(hit)[:4])}')); continue
        rh_ = cl & rrd
        if rh_: steps.append((lab, 'rerun', f'restored-page-reader: {",".join(sorted(rh_)[:4])}')); continue
        steps.append((lab, 'carry', f'closure-clear: crates {",".join(sorted(cr))} closure {len(cl)} vs scope {",".join(sorted(scope)) or "none"}'))
    return dict(mbo=fx_['mbo'], X=fx_['X'], base_files=len(fx_['files']),
                scope='ALL' if scope == 'ALL' else sorted(scope), scope_why=sw, old_logs=sorted(olds), steps=steps), None

def rs_trial(G_, p, H, old, logs, logs_all, fetched, sh_fn=None, cmd_fn=None, readers_fn=None, facts=None, path=None, now=None):
    """Record only (RS-TRIAL). Never raises, never touches logs; returns None."""
    path = path or RS_TRIAL_FILE
    try:
        now_ = now or time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
        if now_ >= RS_TRIAL_UNTIL: return None
        key = f'{p}:{old}:{H}'
        if rs_trial_seen(path, key): return None
        t0 = time.time()
        if not fetched: rec, why = None, 'the head could not be fetched'
        else: rec, why = rs_trial_decide(G_, H, old, logs, logs_all, sh_fn or sh, cmd_fn or step_cmd, readers_fn, facts, f'refs/l9s/base-{p}')
        line = dict(key=key, utc=now_, pr=p, old=old, new=H, ms=int((time.time() - t0) * 1000), grade=GRADE_VERSION)
        if rec is None: line.update(evaluated=False, why=why)
        else:
            line.update(evaluated=True, **rec)
            line['would_carry'] = [s_[0] for s_ in rec['steps'] if s_[1] == 'carry']
        with open(path, 'a') as f_: f_.write(json.dumps(line) + '\n')
    except Exception as e_:
        try:
            with open(path, 'a') as f_: f_.write(json.dumps(dict(key=f'{p}:{old}:{H}', error=f'{type(e_).__name__}: {e_}'[:300])) + '\n')
        except Exception: pass
    return None

# --- ANCHORS-AT-CUT (L9 12 Dec): CAPTAIN'S ORDER 09:06:40Z (verified by the XO as typed by him): "stop committing generated pages
# in PRs, generate them at the cut". Line-number checks leave the per-PR bar on BOTH branches: check-anchors (and fix-anchors),
# regenerate.sh --check, and the two code-citation checkers. They run at the cut (fix-anchors --since=<rr/anchors-baseline.txt>).
# A red that ran, a NOT-RUN or a CB of these is a note, not a refusal, UNLESS the PR edits the checker itself or (for the chat
# design citations) the design docs it checks. Changed files unreadable -> every one stays (fail closed). Pure (fixture
# stage-ac/test-ac.py).
AC_GATES = {
    ANCHORS_KEY: re.compile(r'Documentation/verification/((check|fix|plan-check)-anchors[A-Za-z0-9_.-]*|reanchor[A-Za-z0-9_.-]*)|Documentation/PLANS/[^/]+/tools/plan-check-anchors\.py'),
    REGEN_KEY: re.compile(r'Documentation/verification/site/.+'),
    'scripts/check-chat-design-citations.py': re.compile(r'scripts/(test-)?check-chat-design-citations[A-Za-z0-9_.-]*|chat/design/.+\.md'),
    'scripts/check-mcp-dart-citations.py': re.compile(r'scripts/(test-)?check-mcp-dart-citations[A-Za-z0-9_.-]*'),
}
AC_EXTRA_LABELS = {'scripts/check-chat-design-citations.py': ('T:check-chat-design-citations-plain',)}   # L9 14 Dec (observer follow-up on #86490): L6's plain row of the same check, from the repo root
AC_NOTE = "Captain 09:06:40Z: generated pages and line-number checks run at the cut, not per PR"

def ac_kept(files):
    """Pure. {gate: why it stays per PR, or None (moved to the cut)}."""
    if files is None: return {g: 'changed files unreadable (fail closed)' for g in AC_GATES}
    out = {}
    for g, rx in AC_GATES.items():
        own = [f for f in files if rx.fullmatch(f)]
        out[g] = f'the PR edits {own[0]}' if own else None
    return out

# GENPAGES (XO panel MAJOR 14 Dec 08:3x AEDT; the Captain's 12 Dec order "stop committing generated pages in PRs"):
# (1) a file under Documentation/verification/ whose every changed line pair differs only in citation line numbers
# (<name>.<ext>:NNN, #LNNN: a re-point) and (2) a catalogue doc (EndpointReference.md, SchemaDesign.md) edited in a feature PR (one that changes
# a path outside Documentation/, .claude/, docs/, release/ that is not *.md) both refuse: strip it, the cut regenerates. A window PR (head branch
# window/...) and the main-into-int sync PR (PR/l1-sync-main-into-int) are exempt: they carry other PRs' merged content. Read on the PR diff vs its merge-base, renames off. Only an XO one-off drops it.
GP_VER = 'Documentation/verification/'
GP_CAT = ('.claude/skills/sample_projectApi/EndpointReference.md', '.claude/skills/DatabaseIntegration/SchemaDesign.md')
GP_FREE = ('Documentation/', '.claude/', 'docs/', 'release/')   # docs/release paths and any *.md are not feature paths (a collate or claim PR is not refused)
GP_EXT = ('rs', 'dart', 'py', 'sh', 'sql', 'toml', 'md', 'ts', 'tsx', 'js', 'json', 'yml', 'yaml', 'tf', 'html', 'css', 'proto',
          'service', 'timer', 'conf', 'txt', 'lock', 'tsv')   # observer 08:46: source-file extensions only (an IP or host:port is not a citation)
GP_CITE = re.compile(r'([A-Za-z0-9_][A-Za-z0-9_./-]*\.(?:' + '|'.join(GP_EXT) + r'):)[0-9]+(?:-[0-9]+)?(?:,[0-9]+(?:-[0-9]+)?)*(?::[0-9]+)?(?![0-9A-Za-z_])')   # <file>.<ext>:NNN[-NNN][,NNN[-NNN]]*[:col]
GP_LANCH = re.compile(r'#L[0-9]+(?:-L?[0-9]+)?')   # #LNNN[-LNNN]
def gp_mask(x):
    """Mask ONLY citation line numbers (observer 08:40): <name>.<ext>:NNN (with an optional -NNN range or :col) and #LNNN."""
    return GP_LANCH.sub('#L#', GP_CITE.sub(lambda m_: m_.group(1) + '#', x))
GP_EXEMPT_HEAD = re.compile(r'(window/|PR/l[0-9]+-sync-main-into-int$)')   # a window, or the main-into-int sync PR: both carry other PRs' merged content
# .85 L9 15 Dec (XO ruling ~22:2x AEDT on #86863, observer YES pending): the sync exemption is the PR's ROLE, not L1's name: any lane's
# PR/l<N>-sync-main-into-int (L3 runs #86863 on PR/l3-sync-main-into-int). Still anchored (match + $): no prefix or suffix variant.

def gp_digit_only(diff_text):
    """One file's `git diff -U0` text. True only when it has at least one hunk, the file is neither added nor deleted
    nor binary, and every hunk is n '-' lines then n '+' lines whose pairs are equal once their CITATION line numbers
    are masked (gp_mask) and differ before: a test count, a date, a release or control number is a real edit. Anything else (a pure add or remove, an uneven hunk, a word change) is False."""
    if not diff_text or re.search(r'^(new file mode|deleted file mode|Binary files )', diff_text, re.M): return False
    hunks, cur = [], None
    for ln in diff_text.split('\n'):
        if ln.startswith('@@'):
            cur = ([], []); hunks.append(cur); continue
        if cur is None or ln.startswith('\\'): continue
        if ln.startswith('-'):
            if cur[1]: return False   # a '-' after a '+' in one hunk: not a plain pair list
            cur[0].append(ln[1:])
        elif ln.startswith('+'): cur[1].append(ln[1:])
    if not hunks: return False
    for a, b in hunks:
        if not a or len(a) != len(b): return False
        for x, y in zip(a, b):
            if x == y or gp_mask(x) != gp_mask(y): return False
    return True

def genpages_reasons(G_, base_ref, H, head_ref, sh_fn=None):
    """The GENPAGES refusal lines for this head (empty list = nothing to strip). Raises when git cannot be read."""
    run = sh_fn or sh
    if GP_EXEMPT_HEAD.match(head_ref or ''): return []
    rc, mb = run(['git', '-C', G_, 'merge-base', base_ref, H]); mb = mb.strip()
    if rc != 0 or not re.fullmatch(r'[0-9a-f]{40}', mb): raise RuntimeError('merge-base unreadable')
    rc, fo = run(['git', '-C', G_, 'diff', '--no-renames', '--name-only', mb, H])
    if rc != 0: raise RuntimeError('diff --name-only failed')
    files = [f for f in fo.split('\n') if f.strip()]
    out = []
    dig = []
    for f in files:
        if not f.startswith(GP_VER): continue
        rc, d = run(['git', '-C', G_, 'diff', '--no-renames', '-U0', mb, H, '--', f])
        if rc != 0: raise RuntimeError(f'diff failed for {f}')
        if gp_digit_only(d): dig.append(f)
    if dig:
        out.append(f'P: GENPAGES: {len(dig)} file(s) under {GP_VER} change only line numbers ({", ".join(dig[:3])}'
                   f'{" ..." if len(dig) > 3 else ""}): strip it, the cut regenerates (Captain 12 Dec order; XO 14 Dec)')
    cat = [f for f in files if f in GP_CAT]
    feat = [f for f in files if not (f.startswith(GP_FREE) or f.endswith('.md'))]
    if cat and feat:
        out.append(f'P: GENPAGES: a feature PR ({len(feat)} non-doc path(s), e.g. {feat[0]}) '
                   f'edits the catalogue doc(s) {", ".join(cat)}: strip it, the cut regenerates (observer catalogue ruling; XO 14 Dec)')
    return out

def anchors_cut_filter(why, kept):
    """Pure. (why, notes): drops the A:/R:/D:/N: reasons of AC_GATES that ac_kept moved to the cut."""
    out, notes = [], []
    for w in why:
        g = None
        for g_ in AC_GATES:
            sc = g_.split()[0]; lab = 'T:' + gate_row_label(g_)
            if (w.startswith(f'A: arm bad {sc} ') or w.startswith(f'A: arm bad {sc}\t') or w.startswith(f'A: arm CB {sc} ')
                    or w.startswith(f'R: {lab} newest rc=') or w.startswith(f'N: NOT-ARM gate {sc} ')
                    or any(w.startswith(f'R: {x} newest rc=') for x in AC_EXTRA_LABELS.get(g_, ()))
                    or (g_ == REGEN_KEY and w.startswith('D: regenerate.sh --check not rc 0'))):
                g = g_; break
        if g is None: out.append(w); continue
        if kept.get(g): out.append(w); notes.append(f'ANCHORS-AT-CUT: {g.split()[0]} kept per PR: {kept[g]}'); continue
        notes.append(f'ANCHORS-AT-CUT: dropped "{w[:160]}" ({AC_NOTE})')
    return out, notes

# --- DOCS-DELTA (L9 12 Dec; observer YES 12 Dec with two conditions; Captain 09:06:40Z clean-up pushes; optimiser): a head that
# differs from a SIGNED head only by documentation pages keeps the signed head's plain cargo test credits. Fail closed:
#  1. old..H is a LINEAR chain (every commit has exactly one parent, the chain reaches old) and EVERY commit touches only
#     Documentation/**/*.md (deletions and restorations included). A merge or any other path anywhere: no credit.
#  2. The head's own scripts/check-tests-lane-readers.py --select runs on EACH changed page; a page it cannot read means no
#     credit. A step re-runs when a crate in its path-dependency closure reads a changed page.
#  3. Never carried: as RESTACK (reds, NOT-RUN, gates and every non `cargo test -p` step, the arm, logs not ended rc 0, labels
#     the new head ran). Receipt: "DOCS-DELTA-CREDIT <label> from <o8> docs <n> files, readers: none|<crate,...>".
DD_DOC_RE = re.compile(r'Documentation/.+\.md')
RS_SKILL_RE = re.compile(r'\.claude/skills/.+\.md')

def docs_delta_candidate(p, H, moves_text):
    """Pure. The old head when the LATEST head-moves.log line for PR p with new == H is NOT a BASE-MERGE (that is RESTACK's)."""
    old = None
    for l in (moves_text or '').splitlines():
        f_ = l.split('\t')
        if len(f_) >= 5 and f_[1] == str(p) and f_[3] == H: old = f_[2] if f_[4] != 'BASE-MERGE' else None
    return old if old and re.fullmatch(r'[0-9a-f]{40}', old) and old != H else None

def dd_git_facts(G_, old, H, sh_fn):
    """(facts, None) or (None, why): condition 1, plus the head's Cargo.toml files for the crate graph."""
    if sh_fn(['git', '-C', G_, 'merge-base', '--is-ancestor', old, H])[0] != 0: return None, f'{old[:8]} is not an ancestor of the head'
    r, o = sh_fn(['git', '-C', G_, 'rev-list', '--parents', f'{old}..{H}'])
    if r != 0: return None, 'the chain could not be listed'
    cs = [l.split() for l in o.splitlines() if l.strip()]
    if not cs: return None, 'no commit between the heads'
    if any(len(c) != 2 for c in cs): return None, 'the chain has a merge commit'
    r, fp = sh_fn(['git', '-C', G_, 'rev-list', '--first-parent', f'{old}..{H}'])
    if r != 0 or len(fp.split()) != len(cs): return None, 'the chain is not linear from the signed head'
    files = set()
    for c in cs:
        r, fl = sh_fn(['git', '-C', G_, 'diff-tree', '--no-commit-id', '--name-only', '-r', '--no-renames', c[0]])
        if r != 0: return None, f'commit {c[0][:8]} could not be read'
        fs = [x for x in fl.split('\n') if x.strip()]
        bad = [x for x in fs if not DD_DOC_RE.fullmatch(x)]
        if bad: return None, f'commit {c[0][:8]} touches {bad[0]} (not a Documentation/**.md page)'
        if not fs: return None, f'commit {c[0][:8]} changes no file'
        files |= set(fs)
    r, ls_ = sh_fn(['git', '-C', G_, 'ls-tree', '-r', '--name-only', H, '--', 'backend/Cargo.toml', 'backend/crates'])
    if r != 0: return None, 'the head tree could not be listed'
    tomls = {}
    for t_ in [x for x in ls_.split('\n') if x == 'backend/Cargo.toml' or re.fullmatch(r'backend/crates/[^/]+/Cargo\.toml', x)]:
        r, tx = sh_fn(['git', '-C', G_, 'show', f'{H}:{t_}'])
        if r != 0: return None, f'{t_} could not be read'
        tomls[t_] = tx
    return dict(files=sorted(files), commits=len(cs), tomls=tomls), None

def docs_delta_credit(G_, p, H, old, logs, logs_all, fetched, ok_dir=None, sh_fn=None, cmd_fn=None, readers_fn=None, facts=None):
    """(logs_for_grading, notes). Unchanged logs unless conditions 1-3 hold."""
    o8 = old[:8]
    if not fetched: return logs, [f'DOCS-DELTA-NO: vs {o8}: the head could not be fetched']
    if not os.path.exists(os.path.join(ok_dir or OK, old)): return logs, [f'DOCS-DELTA-NO: {o8} was never signed (no receipt)']
    sh_fn = sh_fn or sh; cmd_fn = cmd_fn or step_cmd
    fx_, w_ = facts if facts is not None else dd_git_facts(G_, old, H, sh_fn)
    if fx_ is None: return logs, [f'DOCS-DELTA-NO: vs {o8}: {w_}']
    try: dir2pkg, deps = rs_crate_graph(fx_['tomls'])
    except Exception as e_: return logs, [f'DOCS-DELTA-NO: vs {o8}: the crate graph could not be read ({type(e_).__name__})']
    rf = readers_fn or rs_readers_fn(G_, H, sh_fn)
    rd = set()
    for f in fx_['files']:
        r_ = rf([f])
        if r_ is None: return logs, [f'DOCS-DELTA-NO: vs {o8}: readers.py --select could not read {f}']
        if not set(r_) <= set(dir2pkg.values()): return logs, [f'DOCS-DELTA-NO: vs {o8}: reader crate(s) {sorted(set(r_) - set(dir2pkg.values()))} unknown at {H[:8]}']
        rd |= set(r_)
    rtxt = 'readers: ' + (','.join(sorted(rd)) if rd else 'none')
    nf = len(fx_['files'])
    olds = {f: v for f, v in logs_all.items() if f'-{o8}-' in f}
    newest = {}
    for f, v in sorted(olds.items(), key=lambda kv: kv[1].get('mtime', 0)):
        for lab, rc in v.get('steps', []): newest[lab] = (rc, f)
    here = {lab for v in logs.values() for lab, _ in v.get('steps', [])} | {lab for v in logs.values() for lab in v.get('notrun', [])}
    notes, carry = [], {}
    for lab, (rc, f) in sorted(newest.items()):
        v = olds[f]
        if lab in here: notes.append(f'DOCS-DELTA-NO {lab}: this head ran it'); continue
        if rc != 0: notes.append(f'DOCS-DELTA-NO {lab}: red rc={rc} at {o8}'); continue
        if v.get('end') != 'DETACHED-END rc=0': notes.append(f'DOCS-DELTA-NO {lab}: its log {f} ended {str(v.get("end"))[:30]}'); continue
        if lab in v.get('notrun', []): notes.append(f'DOCS-DELTA-NO {lab}: NOT-RUN at {o8}'); continue
        cr = rs_step_crates(cmd_fn(f, lab))
        if not cr: notes.append(f'DOCS-DELTA-NO {lab}: not a plain cargo test -p step (re-runs)'); continue
        if not cr <= set(dir2pkg.values()): notes.append(f'DOCS-DELTA-NO {lab}: crate(s) {sorted(cr - set(dir2pkg.values()))} unknown at {H[:8]}'); continue
        hit = rs_closure(cr, deps) & rd
        if hit: notes.append(f'DOCS-DELTA-NO {lab}: a changed page is read by {sorted(hit)[:3]} ({rtxt})'); continue
        carry.setdefault(f, []).append((lab, rc))
        notes.append(f'DOCS-DELTA-CREDIT {lab} from {o8} docs {nf} files, {rtxt}')
    if not carry: return logs, notes
    import copy
    merged = dict(logs)
    for f, st in carry.items():
        c_ = copy.deepcopy(olds[f]); c_['steps'] = st; c_['notrun'] = []; c_['gateev'] = {}; c_['fi'] = {}; c_['passed'] = 0; c_['docs_delta_from'] = old
        merged[f] = c_
    return merged, notes

def fetch_head(p, m, H):
    """Fetch PR p's head into refs/l9s/pr<p> and its base into refs/l9s/base-<p>; return 0 only when both are present.
    pull/<p>/head first (one retry: a concurrent fetch can hold a ref lock). XO 3 Dec 00:2xZ (CHANGES #377; #85460: GitHub
    lost refs/pull/<p>/head, close+reopen did not restore it): a SAME-REPO PR then fetches its head BRANCH instead, and it
    counts only when that branch's sha equals the PR's headRefOid H; otherwise the nonzero rc stands (refuse as before)."""
    frc, _ = sh(['git', '-C', G, 'fetch', '-q', 'origin', f'+pull/{p}/head:refs/l9s/pr{p}', f"+refs/heads/{m['baseRefName']}:refs/l9s/base-{p}"])
    if frc != 0: time.sleep(5); frc, _ = sh(['git', '-C', G, 'fetch', '-q', 'origin', f'+pull/{p}/head:refs/l9s/pr{p}', f"+refs/heads/{m['baseRefName']}:refs/l9s/base-{p}"])
    if frc != 0 and m.get('isCrossRepository') is False and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._/-]*', m.get('headRefName') or ''):
        brc, _ = sh(['git', '-C', G, 'fetch', '-q', 'origin', f"+refs/heads/{m['headRefName']}:refs/l9s/pr{p}", f"+refs/heads/{m['baseRefName']}:refs/l9s/base-{p}"])
        vrc, vo = sh(['git', '-C', G, 'rev-parse', '--verify', '-q', f'refs/l9s/pr{p}^{{commit}}']) if brc == 0 else (1, '')
        if brc == 0 and vrc == 0 and vo.strip() == H: frc = 0
    return frc

# XO GO (A) 5 Dec 19:3x (B-2 syncs, #85782): a main->integration SYNC is graded on what the merge itself adds, not on every
# file main changed. Scope, read from git (never from the title): the head has exactly two parents, one an ancestor of the
# integration base, the other on main's FIRST-PARENT history. Then (i) units main changed are credited by main's own
# evidence (each main commit reached main through the train); (ii) the hand resolutions are graded by their own rows:
# files whose head content differs from BOTH parents, plus files BOTH sides changed since their merge-base (taking one
# side's copy drops the other side's change, which is also a resolution); (iii) a green union on the merged tree;
# (iv) the gated parts still run at this head (the G loop is unchanged); (v) CI (unchanged).
SYNC_BASE = 'integration/ExampleOrg-agents'; UNION_DIR = '/var/tmp/lane-nine/union'
# XO + observer order 6 Dec 08:15 (#85810, option (ii), STAGED): a sync may also be the two-parent merge M followed by up to
# SYNC_TOP_MAX single-parent commits on top ("tops"). The walk stops at the FIRST commit with more than one parent below the
# head: that commit must be the sync merge itself (a top commit that is a merge is never skipped over, so it fails the merge
# checks below), it must be new in this change (not already an ancestor of the base), and every check reads M's two
# parents. Every file the tops touch (each top commit's own file list, plus the M..head tree diff) is graded as the change's
# own. Main's evidence credits a file only when its head blob is byte-identical to the main parent's (it is outside d_m):
# checked from the trees, never from the title.
SYNC_TOP_MAX = 8
SYNC_OLDMAIN_MAX = 300   # XO 6 Dec old-main credit: how far back main's first-parent history of a path is searched
SYNC_OLDMAIN_CONFLICTS = True   # variant (XO/observer to rule): a git CONFLICT path whose integration copy is an older main blob is credited too
_SYNC_FETCH = {}; _SYNC_FP = {}   # follow-up perf: per-run caches (a run is one process)

def sync_walk(G_, H, sh_fn=None):
    """('ok', M, tops) | ('NOT', why) | ('ERR', why). M = the first commit below (or at) H with more than one parent,
    reached through single-parent commits only (tops, newest first, at most SYNC_TOP_MAX)."""
    sh_fn = sh_fn or sh; c = H; tops = []
    while True:
        rc, o = sh_fn(['git', '-C', G_, 'rev-list', '--parents', '-n', '1', c])
        if rc != 0: return ('ERR', f'cannot read the parents of {c[:8]}')
        par = o.split()[1:]
        if len(par) >= 2: return ('ok', c, tops)
        if not par: return ('NOT', f'head {H[:8]} has 1 parent(s), not 2, and no merge below it (reached a root commit)')
        tops.append(c)
        if len(tops) > SYNC_TOP_MAX: return ('NOT', f'head {H[:8]} has 1 parent(s), not 2, and no merge within {SYNC_TOP_MAX} commits below it')
        c = par[0]

def sync_scope(G_, base_ref, H, main_ref, sh_fn=None):
    """('SYNC', dict(pi, pm, resolved, main_side, M, tops)) | ('NOT', why) | ('ERR', why)."""
    sh_fn = sh_fn or sh
    w = sync_walk(G_, H, sh_fn)
    if w[0] != 'ok': return w
    M, tops = w[1], w[2]
    rc, o = sh_fn(['git', '-C', G_, 'rev-list', '--parents', '-n', '1', M])
    if rc != 0: return ('ERR', f'cannot read the parents of {M[:8]}')
    par = o.split()[1:]
    if len(par) != 2: return ('NOT', f'merge {M[:8]} has {len(par)} parent(s), not 2')
    if tops:   # follow-up m1 (L2 review): rc 0 = already in the base (NOT), rc 1 = new, any other rc = could not look (ERR)
        arc = sh_fn(['git', '-C', G_, 'merge-base', '--is-ancestor', M, base_ref])[0]
        if arc == 0: return ('NOT', f'the merge {M[:8]} below head {H[:8]} is already in the base: a change on top of the branch, not a sync')
        if arc != 1: return ('ERR', f'cannot tell whether the merge {M[:8]} is in the base (merge-base rc={arc})')
    ck = (G_, main_ref) if sh_fn is sh else None   # follow-up perf: main's first-parent line read once per run (real shell only)
    if ck is None: rc, fp = sh_fn(['git', '-C', G_, 'rev-list', '--first-parent', main_ref])
    else:
        if ck not in _SYNC_FP: _SYNC_FP[ck] = sh_fn(['git', '-C', G_, 'rev-list', '--first-parent', main_ref])
        rc, fp = _SYNC_FP[ck]
    if rc != 0: return ('ERR', 'cannot read main\'s first-parent history')
    fps = set(fp.split())
    pm = [x for x in par if x in fps]
    if len(pm) != 1: return ('NOT', f'exactly one parent must be on main\'s first-parent history (found {len(pm)})')
    pm = pm[0]; pi = [x for x in par if x != pm][0]
    if sh_fn(['git', '-C', G_, 'merge-base', '--is-ancestor', pi, base_ref])[0] != 0:
        return ('NOT', f'the other parent {pi[:8]} is not an integration commit (not an ancestor of the base)')
    def names(a, b):
        r, x = sh_fn(['git', '-C', G_, '-c', 'diff.ignoreSubmodules=none', 'diff', '--name-only', '--no-renames', a, b])   # m2
        return None if r != 0 else {l for l in x.splitlines() if l.strip()}
    rc, mb = sh_fn(['git', '-C', G_, 'merge-base', pi, pm]); mb = mb.strip()
    d_i, d_m, d_pp = names(pi, H), names(pm, H), names(pi, pm)
    s_i, s_m = (names(mb, pi), names(mb, pm)) if rc == 0 and mb else (None, None)
    if None in (d_i, d_m, d_pp, s_i, s_m): return ('ERR', 'cannot read the sync diffs')
    # review HIGH 1: git's own merge of the two parents is the reference. Every file where the head differs from it (a side
    # reverted, a change dropped, content in neither parent) and every path git could not merge is a hand resolution.
    mrc, mo = sh_fn(['git', '-C', G_, 'merge-tree', '--write-tree', '--name-only', pi, pm])
    ml = mo.split('\n') if mrc in (0, 1) else []
    if not ml or not re.fullmatch(r'[0-9a-f]{40}', ml[0].strip()): return ('ERR', f'cannot compute git\'s merge of the parents (merge-tree rc={mrc})')
    conf = set()
    for l in ml[1:]:
        if not l.strip(): break
        conf.add(l.strip())
    d_auto = names(ml[0].strip(), H)
    if d_auto is None: return ('ERR', 'cannot diff the head against git\'s merge of the parents')
    # plus: both sides changed it AND the two parents still differ there (an identical change on both sides chose nothing)
    res = (d_i & d_m) | (s_i & s_m & d_pp) | d_auto | conf
    # XO 6 Dec (old-main credit, STAGED; #85810 e2e files): a file both sides changed, whose head copy IS the main parent's and
    # whose integration copy is an OLDER main blob (an earlier single-parent sync, e.g. 12e89b10, carried main's version in; git
    # cannot see it, so the merge-base is older and its three-way merge reads both sides as changed). Nothing of integration's
    # is dropped, so main's evidence credits it. Bounded to main's first-parent history of that path (newest SYNC_OLDMAIN_MAX
    # commits that touched it). Never a conflict path; top-commit files are added back below. A git error refuses (ERR).
    old = set()
    for f_ in sorted((res if SYNC_OLDMAIN_CONFLICTS else res - conf) & (d_i - d_m)):   # variant: a conflict here is main-old vs main-new only
        r1, bi = sh_fn(['git', '-C', G_, 'rev-parse', '-q', '--verify', f'{pi}:{f_}'])
        if r1 != 0 or not re.fullmatch(r'[0-9a-f]{40}', bi.strip()): continue   # integration has no such blob: stays own
        r2, cl = sh_fn(['git', '-C', G_, 'log', '--first-parent', f'-n{SYNC_OLDMAIN_MAX}', '--format=%H', pm, '--', f_])
        if r2 != 0: return ('ERR', f"cannot read main's history of {f_}")
        cs = [c for c in cl.split() if re.fullmatch(r'[0-9a-f]{40}', c)]
        if not cs: continue
        r3, bo = sh_fn(['git', '-C', G_, 'cat-file', '--batch-check'], inp=''.join(f'{c}:{f_}\n' for c in cs))
        if r3 != 0: return ('ERR', f"cannot read main's blobs of {f_}")
        if any(l.split()[0] == bi.strip() for l in bo.splitlines() if l.split()): old.add(f_)
    res -= old
    if tops:   # option (ii): every file a top commit touches is the change's own (each commit's list, and the M..H tree diff)
        d_top = names(M, H)
        if d_top is None: return ('ERR', 'cannot diff the head against the sync merge')
        for t_ in tops:
            r_, x_ = sh_fn(['git', '-C', G_, 'diff-tree', '--no-commit-id', '--name-only', '-r', '--no-renames', t_])
            if r_ != 0: return ('ERR', f'cannot read the files of top commit {t_[:8]}')
            d_top |= {l for l in x_.splitlines() if l.strip()}
        res |= d_top
    cred = d_i - res
    return ('SYNC', dict(pi=pi, pm=pm, resolved=sorted(res), main_side=len(cred), M=M, tops=list(tops), old_main=sorted(old - res)))

def sync_tree_check(G_, H, pm, pi, files, sh_fn=None):
    """Follow-up m3 (L2 review): the files a sync credits, checked from the trees. Each must be byte-identical (ls-tree mode,
    type and oid) to the main parent's entry (main content) or to the integration parent's (already in the base). Returns
    the files that are neither (every file when a tree cannot be read: fail closed)."""
    sh_fn = sh_fn or sh
    if not files: return []
    def tree(c):
        rc, o = sh_fn(['git', '-C', G_, 'ls-tree', '-r', '--full-tree', c])
        if rc != 0: return None
        d = {}
        for l in o.splitlines():
            meta, _, path = l.partition('\t')
            if path: d[path] = meta
        return d
    th, tm, ti = tree(H), tree(pm), tree(pi)
    if None in (th, tm, ti): return list(files)
    return [f for f in files if th.get(f) != tm.get(f) and th.get(f) != ti.get(f)]

# --- CUT3 (L9 12 Dec): CAPTAIN ORDER 08:01:41Z "do all four" #3/#4 (via optimiser; observer confirmed human origin; XO standing
# ruling 19:0x AEDT: PR-hour cuts install on build, observer reviews after). Three gates leave the PER-PR requirement; they run
# in the pre-cut set (a red or missing one blocks the cut) and in the twice-daily scheduled rows. Observer exception (b): a PR
# that IS a zero-leak fix (rr/CUT3-KEEP.txt, "<PR> # why"), that edits a suite/battery file, or that changes a test program the
# vector suite's manifest runs (it names its tests as proof) keeps the gate per-PR. Changed files unreadable -> all kept (fail
# closed). Pure: cut3_kept / cut3_filter (fixture stage-cut3/test-cut3.py).
CUT3_GATES = ('scripts/check-vector-security-suites.sh', 'scripts/check-bin-target-tests.sh', 'scripts/governance-safety-battery.sh',
              'scripts/check-sampleci-package-manifest.sh', 'scripts/check-retrieval-eval.sh',
              # MB (Captain 08:3xZ via optimiser): share-cap guard; the four NOT-ARM gates (option (i), both branches)
              'scripts/check-share-cap-guard.sh', 'scripts/check-full-surface-classification.sh', 'scripts/check-vector-wire-conformance.sh',
              'scripts/milvus-pymilvus-e2e.sh', 'scripts/test-sampleci-memory-dropin.sh')   # (c) Captain ~08:2xZ "do all four": +package manifest, +retrieval eval
CUT3_OWN = {
    'scripts/check-vector-security-suites.sh': re.compile(r'scripts/(check-vector-security-suites\.sh|vector-security-suites\.(py|tsv)|check-vector-security-suite-manifest\.py|test-check-vector-security-suites-[A-Za-z0-9_.-]+)'),
    'scripts/check-bin-target-tests.sh': re.compile(r'scripts/(test-)?check-bin-target-tests[A-Za-z0-9_.-]*'),   # BIN-NARROW (XO ~20:3xZ): own files only (was: + backend src/bin|main.rs)
    'scripts/governance-safety-battery.sh': re.compile(r'scripts/(governance-safety-battery[A-Za-z0-9_.-]*|e2e/both_halves_matrix\.py|local-gates\.tsv|test-lane\.sh|verify-column-seal-runtime\.sh|verify-cross-rack-durability\.py|verify-sampleci-artifacts\.sh)'),
    # (c): the gate, the packaging manifest and every package script / its tests, and the docs/manual files the manifest packages
    'scripts/check-sampleci-package-manifest.sh': re.compile(r'scripts/(test-)?check-sampleci-package-manifest[A-Za-z0-9_.-]*|deploy/sampleci/package-manifest\.tsv'),   # PKG-NARROW (observer ruling via XO 12 Dec ~21:3xZ): own scripts + package-manifest.tsv only (was: + build-sampleci-package*, deploy/sampleci/**, docs/manual/**)
    # (c): the gate and its helpers, and any path naming retrieval (the eval set, its tests and the retrieval code)
    'scripts/check-share-cap-guard.sh': re.compile(r'scripts/(test-)?check-share-cap-guard[A-Za-z0-9_.-]*|backend/crates/sample_project-acl/.+'),   # + any changed file naming acl_entries (cut3_kept)
    'scripts/check-full-surface-classification.sh': re.compile(r'scripts/((test-)?check-full-surface-classification[A-Za-z0-9_.-]*|full-surface-classification-lane\.sh)'),
    'scripts/check-vector-wire-conformance.sh': re.compile(r'scripts/(test-)?check-vector-wire-conformance[A-Za-z0-9_.-]*'),
    'scripts/milvus-pymilvus-e2e.sh': re.compile(r'scripts/(test-)?milvus-pymilvus-e2e[A-Za-z0-9_.-]*'),
    'scripts/test-sampleci-memory-dropin.sh': re.compile(r'scripts/test-sampleci-memory-dropin\.sh'),
    'scripts/check-retrieval-eval.sh': re.compile(r'(?i)scripts/(check-retrieval-eval\.(sh|py)|retrieval_eval_lib\.py|assert-tests-ran\.py)|.*retrieval.*'),
}
CUT3_KEEP_FILE = RR + '/CUT3-KEEP.txt'
VEC_SUITE = 'scripts/check-vector-security-suites.sh'   # XO 12 Dec ~18:4xZ: kept per PR ONLY for a PR in CUT3-KEEP.txt (a named leak fix); own-file, manifest-test and moved-to-cut keep-if-edits keeps no longer apply to it
BIN_TARGET = 'scripts/check-bin-target-tests.sh'   # BIN-NARROW, XO 12 Dec ~20:3xZ install-first (Captain 19:01 move-to-cut; same as VEC-NARROW): kept per PR only when the PR edits the check's own files, or is in CUT3-KEEP.txt; the Cargo.toml/Cargo.lock/toolchain/.cargo and src/bin|main.rs keeps no longer apply
BIN_TARGET_KEEP = ('scripts/check-bin-target-tests*', 'scripts/test-check-bin-target-tests*')
PKG_MANIFEST = 'scripts/check-sampleci-package-manifest.sh'   # PKG-NARROW (observer ruling, (delegated; not the Captain's words), via XO 12 Dec ~21:3xZ, install-first): kept per PR ONLY when the PR edits the check's own scripts or deploy/sampleci/package-manifest.tsv; build-sampleci-package.sh and deploy/sampleci/debian/* no longer keep it
PKG_MANIFEST_KEEP = ('scripts/check-sampleci-package-manifest*', 'scripts/test-check-sampleci-package-manifest*', 'deploy/sampleci/package-manifest.tsv')

def mtc_keep_globs(script, keep):
    """Pure. The moved-to-cut.txt keep-if-edits globs that still apply to a gate: none for the vector suite (VEC-NARROW), the
    check's own files for bin-target (BIN-NARROW, whatever moved-to-cut.txt lists), else the file's own list."""
    b = os.path.basename(script or '')
    if b == os.path.basename(VEC_SUITE): return []
    if b == os.path.basename(BIN_TARGET): return list(BIN_TARGET_KEEP)
    if b in (os.path.basename(PKG_MANIFEST), 'check-sampleci-package-manifest.py'): return list(PKG_MANIFEST_KEEP)
    return list(keep or [])

CUT3_NOTARM = ('scripts/check-full-surface-classification.sh', 'scripts/check-vector-wire-conformance.sh', 'scripts/milvus-pymilvus-e2e.sh', 'scripts/test-sampleci-memory-dropin.sh')
CUT3_NOTE = 'Captain orders 12 Dec (08:01:41Z #3/#4; ~08:2xZ (c)): not required per PR; it runs in the pre-cut set (red or missing blocks the cut) and twice daily'

def cut3_manifest_tests(tsv):
    """Pure. The test-file path patterns of the vector manifest's 'test' rows, or None when the text is unreadable/empty."""
    if not tsv: return None
    pats = []
    for l in tsv.splitlines():
        if not l.strip() or l.startswith('#'): continue
        c = l.split('\t')
        if len(c) >= 3 and c[1] == 'test' and re.fullmatch(r'[A-Za-z0-9_-]+', c[0]) and re.fullmatch(r'[A-Za-z0-9_]+', c[2]):
            pats.append(re.compile(r'backend/crates/' + re.escape(c[0]) + r'/tests/' + re.escape(c[2]) + r'(\.rs|/.+)'))
    return pats or None

def cut3_kept(pr, files, manifest_tsv, keep_text, text_at=None):
    """Pure. {gate: reason it stays per-PR, or None when it moves to the cut}. Fail closed: unreadable files keep all three."""
    keep = {}
    for l in (keep_text or '').splitlines():
        m = re.match(r'\s*([0-9]+)\b(.*)$', l)
        if m: keep[int(m.group(1))] = m.group(2).strip().lstrip('#').strip() or 'listed'
    if pr in keep: return {g: f'zero-leak fix kept per PR (rr/CUT3-KEEP.txt: {keep[pr][:80]})' for g in CUT3_GATES}
    if files is None: return {g: 'changed files unreadable (fail closed)' for g in CUT3_GATES}
    out = {}
    for g in CUT3_GATES:
        if g == VEC_SUITE: out[g] = None; continue   # XO 12 Dec ~18:4xZ (panel MAJOR, Captain 08:01-08:20Z): per PR only for a listed leak fix (rr/CUT3-KEEP.txt, above)
        own = [f for f in files if CUT3_OWN[g].fullmatch(f)]
        out[g] = f'the PR edits its own file {own[0]}' if own else None
    # .87 (Captain ~03:22 AEDT 16 Dec, "No, keep all at the cut", via observer and XO): no content trigger. The share-cap guard
    # is kept per PR only when the PR edits the guard's OWN files (CUT3_OWN, the moved-to-cut.txt keep-if-edits column); a PR
    # whose Rust names acl_entries no longer keeps it (was the MB rule here).
    return out

_CUT3_RES = (re.compile(r'A: arm (?:bad (\S+) rc=NOT-RUN|CB (\S+) rc=\S+:) .*', re.S), re.compile(r'(?!)'), re.compile(r'N: NOT-ARM gate (\S+) needs .*', re.S))   # FX (observer review 08:3x): a red that RAN at the head is never dropped here; only not-required (NOT-RUN, CB, N: need)
def cut3_filter(why, kept):
    """Pure. (why without the moved gates' reasons, notes). Only these exact shapes are dropped: the arm's 'A: arm bad|CB <gate>'
    and a red gate row 'R: T:<gate label> newest rc=N (...)'. A kept gate's reasons stay."""
    labnode_bg = {'T:' + gate_row_label(g): g for g in CUT3_GATES}; labnode_bg.update({'T:' + os.path.basename(g): g for g in CUT3_GATES})
    out, notes = [], []
    for w in why:
        g = None
        m = _CUT3_RES[0].fullmatch(w)
        if m and (m.group(1) or m.group(2)) in CUT3_GATES: g = m.group(1) or m.group(2)
        m = _CUT3_RES[1].fullmatch(w)
        if m and ('T:' + m.group(1)) in labnode_bg: g = labnode_bg['T:' + m.group(1)]
        m = _CUT3_RES[2].fullmatch(w)
        if m and m.group(1) in CUT3_GATES: g = m.group(1)
        if g and kept.get(g) is None:
            notes.append(f'GATE-AT-CUT: {g}: {CUT3_NOTE}; dropped "{w[:200]}"'); continue
        out.append(w)
    for g in CUT3_GATES:
        if kept.get(g): notes.append(f'GATE-PER-PR: {g} kept: {kept[g]}')
    return out, notes

# --- CUT-CAPTAIN-23DEC (L9 23 Dec; the Captain 21:25 AEDT "yes, accept your test cut suggestions", GO to install first via XO,
# the observer reads the diff after). Only these exact shapes leave the per-PR need, each noted in the grade:
#  (1) "G: gated row <label> has no rc-0 step at this head (missing)" (a gated row that never ran; "(red rc=N)" stays) and
#      "T: unit <u>: FEATURE-GATE (CLIPPY-AT-CUT H3): N changed gated file(s) compile in no green test/check step at this head, ..."
#      (no green build covered the file; a red build is graded elsewhere and stays);
#  (2) "A: arm bad scripts/check-routing-eval-evidence.sh rc=NOT-RUN (...)" (the gate never ran) and the routing-eval NO-DATA
#      refusal "R: T:check-routing-eval-evidence newest rc=2 (...): routing-eval NO-DATA not credited by target-branch evidence: ..."
#      (the gate printed VERDICT=NO-DATA: no evidence for the digests; that is also the own-diff arm's refusal). A routing-eval
#      FAIL (rc 1, or any rc but 2) keeps its own R:/A: line and still refuses: a red gate is never deferred.
# Pure: cut23_filter (fixture stage-cut23/test-cut23.py).
CUT23_NOTE = 'Captain 21:25 AEDT 23 Dec via XO: not required per PR; a gate that ran RED still refuses'
# EVAL-PROMPT-ONLY (L6, 23 Dec 13:26Z to 24 Dec) WITHDRAWN (L9 24 Dec; the observer's direction via XO): it kept the two routing-eval
# shapes for a change to the prompt or the tools. The Captain's accepted cut took them off every single change, the own-diff arm
# included; one live eval a day runs at main's tip instead.
_CUT23_RES = (
    ('gated row missing', re.compile(r'G: gated row \S+ has no rc-0 step at this head \(missing\)')),
    ('FEATURE-GATE compile', re.compile(r'T: unit \S+: FEATURE-GATE \(CLIPPY-AT-CUT H3\): [0-9]+ changed gated file\(s\) compile in no green test/check step at this head, e\.g\. \S+ \(CLIPPY-AT-CUT: a gated change needs a test or check build with its features, not clippy\)')),
    ('routing-eval arm NOT-RUN', re.compile(r'A: arm bad scripts/check-routing-eval-evidence\.sh rc=NOT-RUN \([^()]*\)')),
    ('routing-eval NO-DATA', re.compile(r'R: T:check-routing-eval-evidence newest rc=2 \([^()\s]+\): routing-eval NO-DATA not credited by target-branch evidence: .*', re.S)),
    # L9 24 Dec (the XO, with the EVAL-PROMPT-ONLY withdrawal): the gate's rc 2 is always VERDICT=NO-DATA ("could not look");
    # its rc 1 (FAIL) and every other rc keep refusing.
    ('routing-eval arm rc 2', re.compile(r'A: arm bad scripts/check-routing-eval-evidence\.sh rc=2 \([^()\s]+\)')),
    ('routing-eval rc 2', re.compile(r'R: T:check-routing-eval-evidence newest rc=2 \([^()\s]+\)')),
)

def cut23_filter(why):
    """Pure. (why without the exact shapes above, one 'CUT-CAPTAIN-23DEC: dropped ...' note per dropped line)."""
    out, notes = [], []
    for w in why:
        k = next((n for n, r in _CUT23_RES if r.fullmatch(w)), None)
        if k: notes.append(f'CUT-CAPTAIN-23DEC: dropped {k}: "{w[:200]}" ({CUT23_NOTE})'); continue
        out.append(w)
    return out, notes

# --- MOVED-TO-CUT (L9 12 Dec; observer ruling via XO ~14:0xZ, PRIORITY ONE after the R41 signs): the signer reads
# rr/moved-to-cut.txt, the SAME file the placer reads (rr/headgate.sh l6_strip_at_cut). A moved gate that NEVER RAN at this
# head (the arm's NOT-RUN or cargo-blocked line, or a NOT-ARM need) is CUT-DEFERRED: it runs at the cut and in the scheduled
# rows (Captain orders 08:01:41Z and 08:09:27Z). A gate that ran and went RED is never deferred (CUT3's FX rule, observer
# 08:3x). Kept per PR: a PR that edits the gate's own files (column 2 "keep-if-edits:"), a PR in rr/CUT3-KEEP.txt (the placer
# never strips those either), and every gate when the PR's changed files cannot be read. A "keep-if-gated:" line and the
# "@gated-rows-labels" line are left to FGATE-AT-CUT (the signer's own gated decision, which the placer asks); a "when:<file>"
# line applies only while rr/<file> exists. The file missing, unreadable, empty or with a column this code does not know ->
# NO gate is deferred (fail closed). Pure: mtc_rules / mtc_filter (fixture stage-mtc/test-mtc.py).
MTC_FILE = RR + '/moved-to-cut.txt'
MTC_NOTE = 'Captain orders 12 Dec 08:01:41Z and 08:09:27Z; observer ruling, via XO: runs at the cut and in the scheduled rows'
_MTC_RE = re.compile(r'A: arm (?:bad (\S+)(?: [^\n]*?)? rc=NOT-RUN|CB (\S+)(?: [^\n]*?)? rc=\S+:)(?: .*)?|N: NOT-ARM gate (\S+) needs .*', re.S)

def mtc_rules(text):
    """Pure. rr/moved-to-cut.txt -> [(line, regex, keep_globs, when_file, gated)], or None (missing, empty, a bad ERE or an
    unknown column: fail closed, every gate stays required)."""
    if not text or not text.strip(): return None
    rules = []
    for n, raw in enumerate(text.split('\n'), 1):
        if not raw.strip() or raw.lstrip().startswith('#'): continue
        cols = raw.split('\t'); pat = cols[0].strip()
        keep, when, gated = [], None, False
        for c in (x.strip() for x in cols[1:]):
            if not c: continue
            if c.startswith('keep-if-edits:'): keep = [g for g in c[len('keep-if-edits:'):].split(',') if g]
            elif c.startswith('when:'): when = c[len('when:'):]
            elif c.startswith('keep-if-gated:'): gated = True
            else: return None
        if pat.startswith('@'): rules.append((n, None, keep, when, True)); continue
        try: rx = re.compile(pat)
        except re.error: return None
        rules.append((n, rx, keep, when, gated))
    return rules or None

def mtc_filter(why, rules, files, pr, keep_text, when_exists):
    """Pure. (why without the CUT-DEFERRED reasons, notes)."""
    import fnmatch
    if not any(_MTC_RE.fullmatch(w) for w in why): return why, []
    if rules is None:
        return why, ['MOVED-TO-CUT: rr/moved-to-cut.txt missing, unreadable, empty or malformed: every moved gate stays required (fail closed)']
    if str(pr) in {l.split()[0] for l in (keep_text or '').split('\n') if l.strip() and not l.lstrip().startswith('#')}:
        return why, [f'MOVED-TO-CUT: #{pr} is in rr/CUT3-KEEP.txt: every moved gate stays per PR']
    out, notes = [], []
    for w in why:
        m = _MTC_RE.fullmatch(w)
        word = m and (m.group(1) or m.group(2) or m.group(3))
        hit = None
        if word:
            for (n, rx, keep, when, gated) in rules:
                if rx is None or not rx.search(word): continue
                if when and not when_exists(when): continue
                hit = (n, keep, gated); break
        if not hit or hit[2]: out.append(w); continue
        n, keep, _ = hit
        if files is None:
            out.append(w); notes.append(f'MOVED-TO-CUT: {word} kept per PR: changed files unreadable (fail closed)'); continue
        own = [f for f in files if any(fnmatch.fnmatchcase(f, g) for g in mtc_keep_globs(word, keep))]   # XO ~18:4xZ VEC-NARROW: vector keep = leak-fix list only; XO ~20:3xZ BIN-NARROW: bin-target = own files only
        if own:
            out.append(w); notes.append(f'MOVED-TO-CUT: {word} kept per PR: the PR edits its own file {own[0]} (moved-to-cut.txt:{n})'); continue
        notes.append(f'CUT-DEFERRED: {word} (moved-to-cut.txt:{n}; {MTC_NOTE}); dropped "{w[:200]}"')
    return out, notes

# --- BODY-KW (L9 12 Dec; optimiser ask 19:24Z, install-first: no new bar, an existing merge-loop refusal moved to sign time). A
# change that would SIGN has its title, body and commit messages checked by the merge loops' own closing-keyword rules: rr/merge_bar.py
# closing_keywords (merge-int / merge-b1: title, body AND every commit) and merge-pinned.sh's body regex (main), copied below byte for
# byte (the fixture checks the copy still matches merge-pinned.sh:18). A hit is a refusal its owner can see; gh failing refuses too
# (fail closed: the next round retries). #86323 waited 167 min signed-but-unmergeable on exactly this. Pure with sh_fn/bar_path stubs.
BODYKW_PINNED_RE = re.compile(r"\b(close[sd]?|fix(e[sd])?|resolve[sd]?)\b\s*:?\s*#\d+|must-fix #\d+", re.I)   # = rr/merge-pinned.sh:18

def body_kw_reasons(p, sh_fn=None, bar_path=None):
    """[] or one 'B: merge bar ...' reason for PR p (title/body/commits read with gh)."""
    sh_fn = sh_fn or sh
    sp_ = _ilu.spec_from_file_location('merge_bar_l9', bar_path or RR + '/merge_bar.py'); mb_ = _ilu.module_from_spec(sp_); sp_.loader.exec_module(mb_)
    rc, o = sh_fn(['gh', 'pr', 'view', str(p), '-R', REPO, '--json', 'title,body,commits'], t=60)
    if rc != 0: return [f'B: merge bar closing-keyword check: gh pr view rc={rc} (fail closed; the next round retries)']
    d = json.loads(o)
    kw = list(mb_.closing_keywords(d)) + [m.group(0).replace(' ', '_') for m in BODYKW_PINNED_RE.finditer(d.get('body') or '')]
    if not kw: return []
    return [f'B: merge bar: closing keyword(s) in the PR title, body or a commit message ({" ".join(sorted(set(kw)))[:200]}): the merge loop refuses these (rr/merge_bar.py, merge-pinned.sh); reword them (e.g. "for #N" / "see #N")']

# --- CUT-RED (L9 12 Dec; XO DIRECT MINUTE ~19:1xZ, the general rule for moved-to-cut gates): a gate moved to the cut is NOT
# graded per PR, whatever its rc (stopped 143/137, never run, or a red). That is a CUT3 gate this PR does not keep (cut3_kept) or a
# gate script a rr/moved-to-cut.txt rule names that keep-if-edits / keep-if-gated / when: / rr/CUT3-KEEP.txt (the leak-fix list) do
# not keep. Its 'R: T:<gate> newest rc=N (log)' line and its arm 'A: arm bad <script> rc=N (json)' line are dropped. A stop with no
# named failure is only noted (CUT-DEFERRED). A red that RAN is NOT forgotten: it is written to the cut watch file (rr/cut-watch.tsv:
# PR, head, step, log, rc, failing items) that the cut's whole run must show cleared (CUT-WATCH); the line is dropped only after the
# write succeeds. A kept gate, a label no rule names, a T:-anchored moved-to-cut rule (clippy and unions keep their own filters) or
# anything unreadable keeps the line (fail closed). Pure: cutred_gate / cutred_filter (fixture stage-cutred/fixture.py).
CUT_WATCH = os.environ.get('AUTOSIGN_CUT_WATCH', RR + '/cut-watch.tsv')
CUTRED_STOP_RCS = (143, 137)
CUTRED_NOTE = 'XO direct minute 12 Dec ~19:1xZ: a moved-to-cut gate is not graded per PR; the cut run must clear a red'
_CUTRED_ARM_RE = re.compile(r'A: arm bad (\S+) rc=([0-9]+) \(([^()\s]+)\)')

def cutred_script(lab):
    """Pure. The gate script a gate-row step label names (gate_row_label's inverse), or None."""
    if not lab.startswith('T:') or not re.fullmatch(r'[A-Za-z0-9_.-]+', lab[2:]): return None
    b = lab[2:]; return 'scripts/' + (b if b.endswith('.py') else b + '.sh')

def cutred_gate(script, c3kept, rules, files, pr, keep_text, when_exists):
    """Pure. (script, None) when the gate script is moved to the cut and NOT kept per PR for this PR, else (None, why)."""
    import fnmatch
    if not script: return None, 'not a gate step'
    if str(pr) in {l.split()[0] for l in (keep_text or '').split('\n') if l.strip() and not l.lstrip().startswith('#')}:
        return None, f'#{pr} is in rr/CUT3-KEEP.txt (a leak fix)'
    if script in CUT3_GATES:
        if c3kept is None: return None, 'the CUT3 keep decision is unavailable (fail closed)'
        if c3kept.get(script) is not None: return None, f'kept per PR: {c3kept[script]}'
        return script, None
    if rules is None: return None, 'rr/moved-to-cut.txt missing, unreadable, empty or malformed (fail closed)'
    for (n, rx, keep, when, gated) in rules:
        if rx is None or rx.pattern.startswith('^T:') or not rx.search(script): continue
        if when and not when_exists(when): continue
        if gated: return None, f'moved-to-cut.txt:{n} is keep-if-gated'
        if files is None: return None, 'changed files unreadable (fail closed)'
        own = [f for f in files if any(fnmatch.fnmatchcase(f, g) for g in mtc_keep_globs(script, keep))]   # VEC-NARROW + BIN-NARROW
        if own: return None, f'kept per PR: the PR edits its own file {own[0]} (moved-to-cut.txt:{n})'
        return script, None
    return None, 'no moved-to-cut rule names it'

def cutred_filter(why, gate_fn, logs):
    """Pure. (why without the moved gates' R:/arm red lines, notes, watch records [(step, rc, log, items)]). gate_fn(script)."""
    out, notes, recs = [], [], []
    for w in why:
        m = INH_R_RE.fullmatch(w); a = None if m else _CUTRED_ARM_RE.fullmatch(w)
        if not m and not a: out.append(w); continue
        if m: lab, rc, f = m.group(1), int(m.group(2)), m.group(3); script = cutred_script(lab)
        else: script, rc, f = a.group(1), int(a.group(2)), a.group(3); lab = 'arm:' + script
        g, _w = gate_fn(script) if script else (None, 'not a gate step')
        if not g or rc == 0: out.append(w); continue
        if m:
            ev = ((logs.get(f) or {}).get('fi') or {}).get(lab) or []
            named = [v for k, v in ev if k in ('V', 'W', 'S', 'T', 'B')]
            if rc in CUTRED_STOP_RCS and not named:
                notes.append(f'CUT-DEFERRED: {g}: stopped rc={rc} in {f} with no named failure, not a result ({CUTRED_NOTE}); dropped "{w[:160]}"'); continue
            it, err = inh_items(ev)
            if it and any(re.search(r'\s', x) for x in it):   # a gate's GATEEV-BAD lines hold spaces: the checker reads items as space-separated names, so the whole step must pass (L9 review of cut_watch_check.py)
                items = f'WHOLE-STEP (gate, {len(it)} bad line(s)): read {f}'
            else: items = ' '.join(sorted(it))[:1500] if it else f'UNREADABLE ({err}): read {f}'
        else:
            if rc in CUTRED_STOP_RCS:
                notes.append(f'CUT-DEFERRED: {g}: arm step stopped rc={rc} ({f}), not a result ({CUTRED_NOTE}); dropped "{w[:160]}"'); continue
            items = f'arm red: read {f}'
        recs.append((lab, rc, f, items))
        notes.append(f'CUT-WATCH: {g}: red rc={rc} in {f} is not graded per PR; written to {CUT_WATCH} for the cut run to clear ({CUTRED_NOTE}); dropped "{w[:160]}"')
    return out, notes, recs

def cut_watch_append(recs, pr, head, path=None):
    """Append new (PR, head, step, log) records to the cut watch file; raises on an I/O error (the caller then keeps the lines)."""
    path = path or CUT_WATCH
    if not recs: return 0
    try: have = open(path).read()
    except FileNotFoundError: have = ''
    keys = {tuple(l.split('\t')[1:5]) for l in have.splitlines() if l and not l.startswith('#')}
    new = []
    for lab, rc, f, items in recs:
        k = (str(pr), head, lab, f)
        if k in keys: continue
        keys.add(k)
        new.append('\t'.join([time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), str(pr), head, lab, f, f'rc={rc}', re.sub(r'[\t\n]+', ' ', items)]))
    if new:
        hdr = '' if have else ("# cut-watch.tsv (L9 signer CUT-RED; XO direct minute 12 Dec ~19:1xZ): a moved-to-cut gate that went RED per PR.\n"
                               "# The cut's whole run must show each one cleared.\n# utc\tPR\thead40\tstep\tlog\trc\tfailing items\n")
        with open(path, 'a') as fh: fh.write(hdr + '\n'.join(new) + '\n')
    return len(new)

# --- FGATE-AT-CUT (L9 12 Dec): CAPTAIN ORDER ~08:2xZ "do all four" (b) via optimiser; XO standing ruling (PR-hour cut, installed on
# build, observer reviews after). A feature-variant gated row (crate[feature], gated-rows.py) and scripts/check-api-only-build.sh
# are no longer required per PR UNLESS the PR touches feature-gated code of that crate: a changed .rs file whose base or head text
# has a cfg(feature ...)/cfg_attr(feature ...), a changed file inside a module its parent declares under a cfg(feature), a test
# target with required-features, a path naming the feature, the crate's build.rs or Cargo.toml (or backend/Cargo.toml). A need
# that does not come from the crate's own changed files (Cargo.lock / workspace), or anything unreadable, is KEPT (fail closed).
# Only MISSING is dropped: a red gated row or a red check-api-only-build still blocks. Pure: fgate_touch / fgate_filter.
FG_CFG_RE = re.compile(r'cfg(?:_attr)?!?\s*\([^\]\n;{]*?\bfeature\b')   # any depth: cfg(all(test, feature = "x")) too
FG_API_ONLY = 'scripts/check-api-only-build.sh'
FG_NOTE = 'Captain order 12 Dec ~08:2xZ (b): a feature variant is not required per PR unless the PR touches feature-gated code; it runs in the pre-cut set and the scheduled rows'

GN_CFG_RE = re.compile(r'#!?\[\s*cfg(_attr)?\s*\(')
GN_PLAIN_RE = re.compile(r'(?:all|any)\s*\(|feature\s*=\s*"[A-Za-z0-9_.-]+"|[\s,()]')
def gn_cfg_feats(texts):
    """Pure. The set of features named by the cfg attributes in texts when EVERY cfg attribute that mentions a feature is a
    plain positive feature list (cfg(feature = "x"), all/any of such); None when any is cfg_attr, uses not(...), or mixes
    another predicate (observer condition 2). Attributes with no feature at all (cfg(test)) are ignored."""
    feats = set()
    for x in texts:
        x = x or ''
        for m in GN_CFG_RE.finditer(x):
            i = m.end(); depth = 1; j = i
            while j < len(x) and depth:
                depth += {'(': 1, ')': -1}.get(x[j], 0); j += 1
            body = x[i:j - 1]
            if 'feature' not in body: continue
            if m.group(1): return None
            if GN_PLAIN_RE.sub('', body).strip(): return None
            feats |= set(re.findall(r'feature\s*=\s*"([A-Za-z0-9_.-]+)"', body))
    return feats or None

def _gn_norm(x): return x.replace('_', '-')

def gn_narrow(f, rel, t, crate, vfeats, cover, cargo_toml=None):
    """Pure but for cover. A note when the variant need is narrowed for test file f, else None (kept)."""
    ps = rel.split('/')
    if ps[0] != 'tests' or len(ps) < 2 or not f.endswith('.rs'): return None
    fs = gn_cfg_feats(t)
    if not fs: return None
    if {_gn_norm(v) for v in (vfeats or []) if v} & {_gn_norm(x) for x in fs}: return None   # condition (a): the variant's own feature
    name = os.path.basename(f)[:-3] if len(ps) == 2 else ps[1]
    ev = cover(name, crate, fs, cargo_toml)
    if not ev: return None
    return f'GATED-NARROW: {f}: cfg(feature={",".join(sorted(fs))}) covered by {ev}'

def fg_cover_fn(logs, cmd_of):
    """Pure but for cmd_of. cover(binary, crate, feats) -> evidence or None: a green step at this head (never a RESTACK or
    DOCS-DELTA carried credit) that executed >= 1 test of <binary> under -p <crate> with every feature in feats enabled."""
    def cover(name, crate, feats, cargo_toml=None):
        want = {_gn_norm(x) for x in feats}
        try: ftab = (tomllib.loads(cargo_toml).get('features') or {}) if cargo_toml else {}
        except Exception: ftab = {}
        ftab = {_gn_norm(k): [_gn_norm(x) for x in (v or []) if isinstance(x, str) and '/' not in x and not x.startswith('dep:')] for k, v in ftab.items()}
        def close(xs):   # the crate's own feature implications ([features] table), transitively
            out, todo = set(), list(xs)
            while todo:
                x = todo.pop()
                if x in out: continue
                out.add(x); todo += ftab.get(x, [])
            return out
        for f, v in sorted((logs or {}).items()):
            if v.get('restack_from') or v.get('docs_delta_from'): continue
            green = {lab for lab, rc in v.get('steps', []) if rc == 0}
            for lab, ub in (v.get('ub') or {}).items():
                if lab not in green: continue
                n = max([c for k, c in ub.items() if _tnorm(k) == _tnorm(name)] or [0])
                if n < 1: continue
                cmd = cmd_of(f, lab) or ''
                if not re.search(r'(?:^|\s)(?:-p|--package)[= ]' + re.escape(crate) + r'(?=\s|$)', cmd): continue
                if '--all-features' in cmd: return f'{os.path.basename(f)} {lab} {name}={n} (--all-features)'
                on = set()
                for m in re.finditer(r'--features[= ]"?([^\s"]+)', cmd):
                    for x in m.group(1).split(','):
                        if '/' in x:
                            c_, ft_ = x.split('/', 1)
                            if c_ == crate: on.add(_gn_norm(ft_))
                        elif x: on.add(_gn_norm(x))
                if '--no-default-features' not in cmd: on |= set(ftab.get('default', []))
                if want <= close(on): return f'{os.path.basename(f)} {lab} {name}={n}'
        return None
    return cover

def fg_cargo_gated(base, head):
    """Pure. FGATE-CARGO (XO minute 12 Dec ~20:5xZ): the reason a crate Cargo.toml diff touches feature-gated code, or None.
    It does only when it changes the [features] table, or a dependency that is optional or named by a feature (in base
    or head). A plain version bump or plain dependency edit does not. Unparsable: kept."""
    try: b = tomllib.loads(base or ''); h = tomllib.loads(head or '')
    except Exception: return 'Cargo.toml unparsable (fail closed)'
    if (b.get('features') or {}) != (h.get('features') or {}): return 'its [features] table changed'
    def deps(t):
        out = {}
        for sec in ('dependencies', 'dev-dependencies', 'build-dependencies'):
            for k, v in (t.get(sec) or {}).items(): out[(sec, '', k)] = v
        for tg, tv in (t.get('target') or {}).items():
            for sec in ('dependencies', 'dev-dependencies', 'build-dependencies'):
                for k, v in ((tv or {}).get(sec) or {}).items(): out[(sec, tg, k)] = v
        return out
    def feat_named(t):
        n = set()
        for vals in (t.get('features') or {}).values():
            for x in vals or []:
                x = str(x); n.add(x[4:] if x.startswith('dep:') else x.split('/')[0].rstrip('?'))
        return n
    bd, hd = deps(b), deps(h); fn = feat_named(b) | feat_named(h)
    for k in set(bd) | set(hd):
        if bd.get(k) == hd.get(k): continue
        opt = any(isinstance(v, dict) and v.get('optional') for v in (bd.get(k), hd.get(k)))
        if opt or k[2] in fn: return f'its {k[0]} entry {k[2]} is optional or feature-named and changed'
    return None

def fgate_touch(crate_dir, feat, files, text_at, cargo_toml, crate=None, vfeats=None, cover=None, gn_notes=None):
    """Pure. None when the crate's changed files touch no feature-gated code; else the reason the need stays.
    text_at(path) -> (base_text or '', head_text or '') or None when unreadable; cargo_toml = the crate's head Cargo.toml text or None."""
    if files is None: return 'changed files unreadable (fail closed)'
    if 'backend/Cargo.toml' in files: return 'backend/Cargo.toml changed'
    if not crate_dir: return 'the crate directory is unknown (fail closed)'
    own = [f for f in files if f.startswith(crate_dir + '/')]
    if not own: return 'the need does not come from this crate\'s own files (lock/workspace): kept'
    fv = {feat, feat.replace('-', '_'), feat.replace('_', '-')} if feat else set()
    for f in own:
        rel = f[len(crate_dir) + 1:]
        if rel == 'build.rs': return f'the PR edits {f}'
        if rel == 'Cargo.toml':   # FGATE-CARGO (XO ~20:5xZ / 21:1xZ): only a [features] / optional or feature-gated dependency change
            t = text_at(f)
            if t is None: return f'{f} unreadable (fail closed)'
            r = fg_cargo_gated(t[0], t[1])
            if r: return f'{f}: {r}'
            continue
        if fv and any(x in fv or x.rsplit('.', 1)[0] in fv for x in rel.split('/')): return f'{f} is the feature\'s own module'
        if not f.endswith('.rs'): continue
        t = text_at(f)
        if t is None: return f'{f} unreadable (fail closed)'
        if any(FG_CFG_RE.search(x or '') for x in t):
            # L9 12 Dec GATED-NARROW (observer YES 11:0xZ): a TEST file whose every cfg is a plain positive feature list, none
            # of them the variant's own feature, is not kept when a green step at this head EXECUTED its binary (>= 1 test,
            # not a carried credit) with all those features on. Any doubt keeps it.
            gn = gn_narrow(f, rel, t, crate, vfeats, cover, cargo_toml) if (cover is not None and crate) else None
            if gn is None: return f'{f} carries a cfg(feature) gate'
            if gn_notes is not None: gn_notes.append(gn)
            continue
        ps = rel.split('/')
        if ps[0] == 'tests' and len(ps) >= 2:
            if cargo_toml is None: return 'Cargo.toml unreadable (fail closed)'
            nm = ps[1][:-3] if ps[1].endswith('.rs') else ps[1]
            try: tt = tomllib.loads(cargo_toml)
            except Exception: return 'Cargo.toml unparsable (fail closed)'
            if any(x.get('name') == nm and x.get('required-features') for x in tt.get('test') or []): return f'{f} is a test target with required-features'
        if ps[0] == 'src' and len(ps) >= 2:   # the module chain: a parent declaring this module under a cfg(feature)
            mods = [x[:-3] if x.endswith('.rs') else x for x in ps[1:]]
            if mods[-1] in ('mod', 'lib', 'main'): mods = mods[:-1]
            for i in range(len(mods)):
                parent = ps[0] + ('/' + '/'.join(mods[:i]) if i else '')
                cands = [crate_dir + '/' + parent + '/' + n for n in (('lib.rs', 'main.rs') if i == 0 else ('mod.rs',))] + ([crate_dir + '/' + parent + '.rs'] if i else [])
                pr_ = re.compile(r'#\[cfg(?:_attr)?\s*\([^\]]*?\bfeature\b[^\]]*\]\s*(?:#\[[^\]]*\]\s*)*(?:pub(?:\([^)]*\))?\s+)?mod\s+' + re.escape(mods[i]) + r'\b')
                for c in cands:
                    t2 = text_at(c)
                    if t2 is None: continue
                    if any(pr_.search(x or '') for x in t2): return f'{f} sits in module {mods[i]}, declared under a cfg(feature) in {c}'
    return None

FG_G_RE = re.compile(r'G: gated row (\S+) has no rc-0 step at this head \(missing\)')   # FX: a red gated row blocks (unless INHERITED)
FG_R_RE = re.compile(r'(?!)')   # FX: a red variant / api-only-build row blocks (unless INHERITED)
FG_A_RE = re.compile(r'A: arm (?:bad scripts/check-api-only-build\.sh rc=NOT-RUN|CB scripts/check-api-only-build\.sh rc=)', re.S)   # FX: NOT-RUN and CB only; a red arm run blocks
def fg_keep_labels(p, H, fgm=None, tsv=None):
    """L9 18 Dec FG-KEEP (XO order + optimiser measure, #87467/#87438/#87423): the gated-rows.tsv labels this head's FEATURE-GATE
    refusal maps to, so --gated-decide KEEPs them and the cut strip (@gated-rows-labels keep-if-gated) does not empty the very
    step the refusal asks for. Source: the signer's own FEATURE-GATE-MISSING record for (p, H) (FGM_FILE, written by the timer's
    --sign --queue round). Mapping: every tsv row of the crate's package whose command passes fg_why for the unit (the test
    featgate-rows.py pick() applies). Read-only; changes no verdict. No record for this head: no labels (as before)."""
    out = {'labels': set(), 'notes': []}
    try: d = json.load(open(fgm or os.environ.get('L9_FGM_FILE') or FGM_FILE))
    except (OSError, ValueError): return out
    e = d.get(str(p)) if isinstance(d, dict) else None
    if not isinstance(e, dict) or e.get('head') != H: return out
    us = []
    for mi in e.get('missing') or []:
        c = mi.get('crate') if isinstance(mi, dict) else None
        if isinstance(c, str) and c and c not in us: us.append(c)
    if not us: return out
    try:
        rows = []
        for ln in open(tsv or (RR + '/gated-rows.tsv'), errors='replace'):
            if ln.startswith('#') or not ln.strip(): continue
            c = ln.rstrip('\n').split('\t')
            if len(c) >= 3: rows.append((set(c[0].split(',')), c[1], c[2]))
        thi = t_head_inputs(G, H, {u: 'crate' for u in us})
        if thi is None: out['notes'].append('FG-KEEP: head inputs unreadable; no label kept'); return out
        for u in us:
            info = fg_crate(u, thi[3].get(u, {}), thi[1].get(u + '/Cargo.toml'))
            if not isinstance(info, dict): continue
            for crs, lab, cmd in rows:
                if info['pkg'] in crs and fg_why(cmd, u, info) is None: out['labels'].add(lab)
        if out['labels']: out['notes'].append('FG-KEEP: the FEATURE-GATE refusal at this head maps to ' + ', '.join(sorted(out['labels'])))
    except Exception as ex:
        out['notes'].append(f'FG-KEEP: could not map ({type(ex).__name__}); no label kept'); out['labels'] = set()
    return out

def fgate_keep_fn(p, H, frc, mb, cover=None, gn_notes=None):
    """L9 12 Dec GATED-DECIDE: (keep_of(label) -> reason or None, changed files). The FGATE-AT-CUT decision, shared by the
    per-PR grade and the read-only --gated-decide CLI (rr/gates34.py signer_says_gated). Needs refs/l9s/base-<p> fetched."""
    fbf_ = e2e_changed_files(G, f'refs/l9s/base-{p}', H) if frc == 0 else None
    fbmb_ = mb if isinstance(mb, str) and re.fullmatch(r'[0-9a-f]{40}', mb) else (lambda r: r[1].strip() if r[0] == 0 else '')(sh(['git', '-C', G, 'merge-base', f'refs/l9s/base-{p}', H]))
    def fbtxt_(pth, _mb=fbmb_):
        if not re.fullmatch(r'[0-9a-f]{40}', _mb): return None
        rb = sh(['git', '-C', G, 'show', f'{_mb}:{pth}']); rh = sh(['git', '-C', G, 'show', f'{H}:{pth}'])
        if rb[0] != 0 and rh[0] != 0: return None if sh(['git', '-C', G, 'cat-file', '-e', f'{H}^{{commit}}'])[0] != 0 else ('', '')
        return (rb[1] if rb[0] == 0 else '', rh[1] if rh[0] == 0 else '')
    fbdirs_ = {}
    for f_ in (fbf_ or []):
        mm_ = re.match(r'((?:backend/crates|tools)/[^/]+)/', f_)
        if mm_ and mm_.group(1) not in fbdirs_.values():
            ct_ = sh(['git', '-C', G, 'show', f'{H}:{mm_.group(1)}/Cargo.toml'])
            try: nm_ = tomllib.loads(ct_[1]).get('package', {}).get('name') if ct_[0] == 0 else None
            except Exception: nm_ = None
            if nm_: fbdirs_[nm_] = mm_.group(1)
    def fbkeep_(k):
        if k == FG_API_ONLY:
            if fbf_ is None: return 'changed files unreadable (fail closed)'
            if FG_API_ONLY in fbf_ or 'scripts/test-check-api-only-build.sh' in fbf_: return 'the PR edits the gate itself'
            return None   # L9 24 Dec API-ONLY-AT-CUT (Captain GO pending): a MISSING / CB check-api-only-build moves to the cut (daily full run, api-other group); a red run at the head still blocks (FG_R_RE)
        cr_, ft_ = re.fullmatch(r'([A-Za-z0-9_.-]+)\[([^\]]+)\]', k).groups()
        d_ = fbdirs_.get(cr_)
        ct_ = sh(['git', '-C', G, 'show', f'{H}:{d_}/Cargo.toml']) if d_ else (1, '')
        return fgate_touch(d_, ft_.split(',')[0], fbf_, fbtxt_, ct_[1] if ct_[0] == 0 else None, crate=cr_, vfeats=ft_.split(','), cover=cover, gn_notes=gn_notes)
    return fbkeep_, fbf_

def api_only_closure(show, root='backend/crates/sample_project-api'):
    """L9 12 Dec API-ONLY-CLOSURE. Package names that `cargo check -p sample_project-api --no-default-features` can compile: the
    root plus every path dependency (normal + build, target tables too, optional ones included; workspace = true resolved
    through backend/Cargo.toml), transitively. show(path) -> (rc, text) at the head. None on ANY read/parse failure (fail
    closed: the caller then narrows nothing)."""
    try:
        ws = show('backend/Cargo.toml')
        if ws[0] != 0: return None
        wsd = tomllib.loads(ws[1]).get('workspace', {}).get('dependencies', {})
        seen, todo = {}, [root]
        while todo:
            d = todo.pop()
            r = show(d + '/Cargo.toml')
            if r[0] != 0: return None
            t = tomllib.loads(r[1]); nm = t['package']['name']
            if nm in seen: continue
            seen[nm] = d
            tabs = [t.get('dependencies', {}), t.get('build-dependencies', {})]
            for tv in (t.get('target', {}) or {}).values(): tabs += [tv.get('dependencies', {}), tv.get('build-dependencies', {})]
            for tab in tabs:
                for dn, spec in tab.items():
                    base = d
                    if isinstance(spec, dict) and spec.get('workspace'): spec = wsd.get(dn); base = 'backend'
                    if isinstance(spec, dict) and 'path' in spec: todo.append(os.path.normpath(os.path.join(base, spec['path'])))
        return frozenset(seen)
    except Exception: return None

def fgate_filter(why, keep_of):
    """Pure. keep_of(label) -> reason or None (None = moved to the cut). Drops only 'G: gated row <crate[feat]> ... (missing)' and the
    api-only-build arm NOT-RUN / CB lines (keep_of(FG_API_ONLY)). A label without [feature] is never dropped."""
    out, notes = [], []
    for w in why:
        m = FG_G_RE.fullmatch(w); k = None
        if m and re.fullmatch(r'[A-Za-z0-9_.-]+\[[A-Za-z0-9_,.-]+\]', m.group(1)): k = m.group(1)
        elif FG_A_RE.match(w): k = FG_API_ONLY
        elif FG_R_RE.fullmatch(w): k = FG_R_RE.fullmatch(w).group(1); k = FG_API_ONLY if k.startswith('check-api-only-build') else k   # MB: a red moved variant row
        if k is not None:
            r = keep_of(k)
            if r is None: notes.append(f'GATED-AT-CUT: {k}: {FG_NOTE}; dropped "{w[:200]}"'); continue
            notes.append(f'GATED-PER-PR: {k} kept: {r}')
        out.append(w)
    return out, notes

# --- INHERITED (L9 12 Dec): CAPTAIN ORDER 08:01:41Z "do all four" #1 (via optimiser; observer conditions; XO standing ruling:
# PR-hour cut, installed on build). A red step at the PR head no longer blocks when EVERY failing item in it is also red in a
# PR-LESS row (no PR number in its stem) that ended at the PR's exact merge-base or at its base branch's current tip (the row's
# own REMOTE-RUN head40 must equal that sha). Items: binary::test for cargo steps ("test X ... FAILED", "---- X stdout ----",
# under the "Running ... /deps/<binary>-<hash>" they ran in) and for the vector suite ("--- suite::test (stdout)"); for any other
# gate, "<script>::<GATEEV-BAD line>". The label alone never matches; a name red at the head and not red on the base blocks.
# Fail closed: a compile error / crash / signal / overflow in the head step, a per-binary count that does not match its
# "test result: FAILED ... N failed", an unattributable name, no parsed items, or no base evidence -> the reason stays.
# Each credit is written to the receipt: "INHERITED <label> base <sha8> <row tag>: <names>". Same rule on main and int.
INH_PRLESS_RE = re.compile(r'[0-9]{4,}')
INH_R_RE = re.compile(r'R: (T:\S+) newest rc=([0-9]+) \(([^()\s]+)\)(?:: .*)?', re.S)
INH_G_RE = re.compile(r'G: gated row (\S+) has no rc-0 step at this head \(red rc=[0-9]+\)')

INH_NXSUM_RE = re.compile(r'([0-9]+) tests? run: [0-9]+ passed(?: \([0-9]+ slow\))?(?:, ([0-9]+) failed)?(?:, [0-9]+ skipped)?')
INH_NXNAME_RE = re.compile(r'([A-Za-z0-9_.-]+)(?:::(?:(?:bin|example|bench|proc-macro)/)?([A-Za-z0-9_.-]+))? ([A-Za-z0-9_][^ ]*)')
INH_TRIPWIRE = 'off_is_main_tripwire'

def inh_tripwire(it, ev):
    """Pure. NXREAD (L9 25 Dec): the off-is-main tripwire is ONE test that lists every difference it finds, so its name says
    nothing about WHICH difference is red. It is never an item by its name: each listed difference is. (items, None), or (None,
    why) when the list is absent, is there more than once, is not whole, or more than one test of that file failed."""
    tw = sorted(x for x in it if INH_TRIPWIRE in x)
    if not tw:   # NXREAD2 (L9 25 Dec): a list with no failed test of that name = the test was renamed; its name alone is no evidence
        return (None, 'an off-is-main list of differences, and no failed test of the tripwire by its name (renamed?)') if any(k == 'P' for k, _ in ev) else (it, None)
    n = [int(v) for k, v in ev if k == 'P']; q = [re.sub(r'\s+', ' ', v).strip() for k, v in ev if k == 'Q']
    if len(tw) != 1: return None, f'{len(tw)} tests of the off-is-main tripwire failed; only its one listing test can be read'
    if len(n) != 1: return None, f'the off-is-main tripwire is red with {len(n)} list(s) of differences, not one'
    if n[0] < 1 or len(q) != n[0] or len(set(q)) != n[0]: return None, f'the off-is-main tripwire says {n[0]} difference(s) and {len(set(q))} are listed'
    return (it - set(tw)) | {f'{tw[0]}::{x}' for x in q}, None

def inh_nextest(ev):
    """Pure. NXREAD: (items, None) or (None, why) for a red step that ran cargo nextest. Items are named as a cargo step names
    them (<test binary>::<test>, a lib by its crate), so a base row of either form is evidence. Fail closed: only a step read
    from its whole raw output; every Summary in the exact full-run form (a run nextest stopped early says "n/m tests run");
    the failures the Summaries count must be exactly the distinct FAIL lines; nothing of another runner in the same step."""
    kinds = {k for k, _ in ev}
    if 'Z' not in kinds: return None, 'a nextest step without its whole raw output (no RAW= line)'
    mixed = sorted(kinds & set('FSTRXVWBGK'))
    if mixed: return None, f'a nextest step with the output of another runner in it ({"".join(mixed)})'
    failed = 0; runs = [v for k, v in ev if k == 'M']
    for v in runs:
        m = INH_NXSUM_RE.fullmatch(v)
        if not m: return None, f'a nextest summary that is not a whole plain run: {v[:90]}'
        failed += int(m.group(2) or 0)
    it = set()
    for v in (v for k, v in ev if k == 'N'):
        m = INH_NXNAME_RE.fullmatch(v)
        if not m: return None, f'unreadable nextest failure {v[:90]}'
        it.add(f'{(m.group(2) or m.group(1)).replace("-", "_")}::{m.group(3)}')
    if not runs or failed < 1 or failed != len(it): return None, f'nextest counts {failed} failed in {len(runs)} run(s) but names {len(it)}'
    return frozenset(it), None

def inh_items(ev):
    """Pure. (items, None) or (None, why): [`_inh_items`], with the off-is-main tripwire read by its listed differences."""
    it, err = _inh_items(ev)
    if err: return None, err
    it, err = inh_tripwire(it, ev)
    return (frozenset(it), None) if not err else (None, err)

def _inh_items(ev):
    """Pure. (frozenset of items, None) or (None, why) for one red step's @@FI events [(kind, payload), ...]."""
    if not ev: return None, 'no failing-item record for this step (a row from before the INHERITED emitter, or nothing printed)'
    ks = [k for k, _ in ev]
    if 'O' in ks: return None, 'more than 1500 failure lines (overflow)'
    e = [v for k, v in ev if k == 'E']
    if e: return None, 'compile error / crash marker: ' + e[0][:100]
    if 'M' in ks or 'N' in ks: return inh_nextest(ev)
    vit = {v for k, v in ev if k == 'V'}
    wl = [v for k, v in ev if k == 'W']
    if vit or wl:   # the vector suite: per-suite counts must equal its named failures; every bad line must be a suite failure
        wc = {}
        for w in wl:
            m = re.fullmatch(r'([A-Za-z0-9_]+): ([0-9]+) failed', w)
            if not m: return None, f'unreadable suite summary {w[:80]}'
            wc[m.group(1)] = max(wc.get(m.group(1), 0), int(m.group(2)))
        for su, n in wc.items():
            if n < 1 or sum(1 for x in vit if x.startswith(su + '::')) != n: return None, f'suite {su}: {n} failed but {sum(1 for x in vit if x.startswith(su + "::"))} named'
        if any(x.split('::', 1)[0] not in wc for x in vit): return None, 'a named failure has no suite summary'
        for b in (v for k, v in ev if k == 'B'):
            m = re.fullmatch(r'\s*([A-Za-z0-9_]+)\s+FAILED\s+passed=[0-9]+ failed=[0-9]+.*', b) or re.fullmatch(r'\s*FAILED ([A-Za-z0-9_]+): [0-9]+ failed\s*', b)
            if not m or m.group(1) not in wc: return None, f'a gate bad line that is not a suite failure: {b[:90]}'
        return (frozenset(vit), None) if vit else (None, 'no named suite failure')
    gs = [v for k, v in ev if k == 'G']
    if gs:   # any other gate: its distinct GATEEV-BAD lines, under its script
        m = re.match(r'script=(\S+) rc=([0-9]+) .*\bbad=([0-9]+)', gs[-1])
        if not m: return None, 'unreadable GATEEV-VERDICT'
        bl = {re.sub(r'\s+', ' ', v).strip() for k, v in ev if k == 'B'}
        if not bl or int(m.group(3)) < 1 or len(bl) > int(m.group(3)): return None, f'the gate has rc={m.group(2)} bad={m.group(3)} and {len(bl)} distinct bad line(s)'
        return frozenset(f'{m.group(1)}::{x}' for x in bl), None
    cur = None; names = collections.defaultdict(set); tc = {}; tgt = []
    for k, v in ev:
        if k == 'K': cur = None
        elif k == 'R': cur = v
        elif k in ('F', 'S'): names[cur or '?'].add(v)
        elif k == 'T':
            n = int(v) if v.isdigit() else -1
            if n < 0: return None, 'unreadable test result line'
            if n > 0: tc[cur or '?'] = max(tc.get(cur or '?', 0), n)
        elif k == 'X': tgt.append(v)
    for nm in names.pop('?', set()):
        if any(nm in s_ for s_ in names.values()): continue
        cand = [b for b in tc if b != '?']
        if len(cand) != 1: return None, f'failing test {nm[:60]} cannot be tied to one test binary'
        names[cand[0]].add(nm)
    q = tc.pop('?', None)
    if q is not None and q not in tc.values(): return None, 'a FAILED result line with no test binary matches no binary'
    for b in set(names) | set(tc):
        if len(names.get(b, ())) != tc.get(b, 0): return None, f'binary {b}: {tc.get(b, 0)} failed but {len(names.get(b, ()))} named'
    for t in tgt:
        m = re.fullmatch(r'-p (\S+) (?:--test|--bin) (\S+)', t) or re.fullmatch(r'-p (\S+) --(lib|doc)', t)
        if not m: return None, f'unreadable failed target {t[:60]}'
        b = m.group(2) if m.group(2) not in ('lib', 'doc') else (m.group(1).replace('-', '_') if m.group(2) == 'lib' else 'doctest')
        if tc.get(b, 0) < 1: return None, f'failed target {t[:60]} has no failing test (crashed?)'
    it = frozenset(f'{b}::{n}' for b, s_ in names.items() for n in s_)
    return (it, None) if it else (None, 'no failing test named')

def inh_tag_part(f):
    """L9 12 Dec (PL): the job-tag part of a row's stem, without its -<head8>, so a base row whose head8 has 4+ digits in a row
    (l6bti-2fe0a216) is not read as PR-numbered. A stem with no -<8 hex> suffix is returned whole (judged as before)."""
    return re.sub(r'-[0-9a-f]{8}$', '', stem(f))

def inh_base_index(blogs, shas):
    """Pure. {item: (sha8, tag)} over the PR-less, ended rows in blogs whose own head40 is one of shas (every red step)."""
    out = {}
    for f, v in sorted(blogs.items()):
        tag = re.sub(r'\.log$', '', os.path.basename(f))
        if INH_PRLESS_RE.search(inh_tag_part(f)) or v.get('end', 'RUNNING') == 'RUNNING' or v.get('head40') not in shas: continue
        for lab, ev in (v.get('fi') or {}).items():
            it, _ = inh_items(ev)
            for x in it or ():
                out.setdefault(x, (v['head40'][:8], tag))
    return out

def inh_apply(why, logs, newest, base_idx, base_ok):
    """Pure. (why, notes). base_ok None = base evidence readable; else the reason it is not (every candidate stays)."""
    out, notes, inh_labs = [], [], set()
    for w in why:
        m = INH_R_RE.fullmatch(w); lab = f = None
        if m: lab, f = m.group(1), m.group(3)
        else:
            m = INH_G_RE.fullmatch(w)
            if m and isinstance(newest, dict) and newest.get('T:' + m.group(1)): lab = 'T:' + m.group(1); f = newest[lab][1]
        if not lab: out.append(w); continue
        if base_ok is not None: notes.append(f'INHERITED-NO: {lab}: {base_ok}'); out.append(w); continue
        it, err = inh_items(((logs.get(f) or {}).get('fi') or {}).get(lab))
        if err: notes.append(f'INHERITED-NO: {lab} ({f}): {err}'); out.append(w); continue
        miss = sorted(x for x in it if x not in base_idx)
        if miss: notes.append(f'INHERITED-NO: {lab} ({f}): {len(miss)} of {len(it)} failing item(s) not red in a PR-less base row: {", ".join(miss[:5])}'); out.append(w); continue
        by = collections.defaultdict(list)
        for x in sorted(it): by[base_idx[x]].append(x)
        for (s8, tag), xs in sorted(by.items()): notes.append(f'INHERITED {lab} base {s8} {tag}: {len(xs)} name(s): {"; ".join(xs)}')
        inh_labs.add(lab)
    out2 = []
    for w in out:   # the arm's NOT-RUN / CB of a gate whose head row was credited above
        m = re.fullmatch(r'A: arm (?:bad (\S+) rc=NOT-RUN|CB (\S+) rc=\S+:) .*', w, re.S)
        g = m and (m.group(1) or m.group(2))
        if g and 'T:' + gate_row_label(g) in inh_labs: notes.append(f'INHERITED-ARM: {g}: its gate row T:{gate_row_label(g)} is an inherited red (above); dropped "{w[:160]}"'); continue
        out2.append(w)
    return out2, notes

# --- ARM-INHERITED (L9 14 Dec; XO 18:02 AEDT (a), observer shape-OK 18:07 AEDT, via XO). An arm red "A: arm bad <key> rc=N"
# no longer blocks when a PR-LESS base arm (L6 runs it once per base sha, as PR id base-<sha8>; bound like any arm by
# find_arm: its newest finished arm on that host is that sha) at the PR's merge-base, its base branch's current tip, or, for a
# sync, main's tip, has the SAME key with the SAME non-zero rc, and every failure line at the head is also a failure line on
# that base after one normalisation: the worktree prefix and tmp.XXXX names are dropped and only the digits right after a
# path (file.ext:123 or file.ext:12-34) are masked. Fewer lines at the head credits (the PR fixed some); any extra line at the
# head refuses (the PR added a failure under an existing red). Second condition (observer 18:15 AEDT): every OTHER non-blank head
# line, all digits masked, must be a line of the base tail under the same masking, so a new failure in any words refuses. Fail closed: no base arm, an unreadable one, a key absent or
# with another rc on the base, a could-not-look / NO DATA / NOT-RUN / cargo-blocked tail on either side, or no failure line
# to compare. A failure line is one naming FAIL / BROKEN / ERROR / error:, plus every indented line right under it (the files
# a FAIL header lists), so a different file under the same header never matches. Host-made reds are not code reds and are never credited here. Each credit goes to the receipt as
# "ARM-INHERITED <key> rc=N base <sha8> <arm file>: ..."; each miss as an ARM-INHERITED-NO note beside the kept reason.
ARMINH_FAIL_RE = re.compile(r'FAIL|BROKEN|ERROR|[Ee]rror:')
ARMINH_NOLOOK_RE = re.compile(r'(?i:could[ -]not[ -]look)|NO[ -]DATA|NOT[ -]RUN|L6-CARGO-BLOCKED|no free lane')
ARMINH_BASEFILE_RE = re.compile(r'run-base-[0-9a-f]{8}(?:-par)?\.log|l6-base-[0-9a-f]{8}-res-[A-Za-z0-9-]+\.json')
ARMINH_CAP = 1490   # v3 (observer 18:36): the arm writer keeps the last 1500 chars; >= 1490 is a cut tail (as rr/cut_watch_check.py TRUNC_AT)
ARMINH_HOST_RE = re.compile(r'/usr/lib/python3[^/\s]*/dist-packages/|/site-packages/|No module named|command not found')   # host-made: never credited (observer 18:07)

def arminh_norm(line):
    """Pure. One tail line as compared: no worktree prefix, tmp names masked, digits after a path masked, spaces squeezed."""
    s = re.sub(r'(?:/[^\s/:]+)*/wt-[^/\s]+/', '', line)
    s = re.sub(r'\btmp\.[A-Za-z0-9]{6,}\b', 'tmp.X', s)
    s = re.sub(r'(\S\.[A-Za-z0-9]+):[0-9]+(?:-[0-9]+)?', r'\1:#', s)
    return re.sub(r'\s+', ' ', s).strip()

def arminh_lines(tail):
    """Pure. (frozenset of normalised failure lines, None) or (None, why)."""
    if ARMINH_NOLOOK_RE.search(tail or ''): return None, 'the tail says could-not-look / NO DATA / NOT-RUN / cargo blocked'
    if ARMINH_HOST_RE.search(tail or ''): return None, 'the tail names a host package or a missing host command (host-made, not inherited code)'
    ls, inblk = set(), False   # a failure line AND the indented detail lines under it (the files a FAIL header lists)
    for l in (tail or '').splitlines():
        if ARMINH_FAIL_RE.search(l): ls.add(arminh_norm(l)); inblk = True
        elif inblk and l[:1] in (' ', '\t') and l.strip(): ls.add(arminh_norm(l))
        else: inblk = False
    ls.discard('')
    return (frozenset(ls), None) if ls else (None, 'no failure line in the tail to compare')

def arminh_masked(line):
    """Pure. A tail line for the second condition: arminh_norm, then EVERY digit run masked (timings, counters)."""
    return re.sub(r'[0-9]+', '#', arminh_norm(line))

def arminh_other_new(head_tail, base_tail):
    """Pure. (observer 18:15 AEDT) the head's non-blank lines that are NOT failure lines and, all digits masked, are not lines
    of the base tail under the same masking: a new failure announced in any words (panicked, Traceback, Killed) shows here."""
    fl, _ = arminh_lines(head_tail)
    base = {arminh_masked(l) for l in (base_tail or '').splitlines() if l.strip()}
    return sorted({arminh_masked(l) for l in (head_tail or '').splitlines()
                   if l.strip() and arminh_norm(l) not in (fl or frozenset())} - base)

def arminh_uncap(head_tail, base_tail):
    """Pure. v3 (observer 18:36 AEDT): when BOTH tails are at the cap, the 1500-char windows start at different points
    (worktree paths of different lengths), so each first line is a fragment cut at a different place: drop the first line
    on BOTH sides. (head, base, dropped). A drift of a whole line or more still leaves an extra head line, so it refuses."""
    h, b = head_tail or '', base_tail or ''
    if len(h) >= ARMINH_CAP and len(b) >= ARMINH_CAP:
        return h.split('\n', 1)[1] if '\n' in h else '', b.split('\n', 1)[1] if '\n' in b else '', True
    return h, b, False

def arminh_decide(key, rc, head_tail, bases):
    """Pure. bases [(sha8, file, rows)] in preference order. (True, receipt note) or (False, why)."""
    if not str(rc).lstrip('-').isdigit() or int(rc) == 0: return False, f'rc={rc} is not a non-zero exit'
    hl, err = arminh_lines(head_tail)
    if err: return False, 'head: ' + err
    if not bases: return False, 'no base arm at the merge-base or the base tip'
    why = []
    for s8, fn, rows in bases:
        b = next((r for r in rows if isinstance(r, dict) and r.get('key') == key), None)
        if b is None: why.append(f'{s8}: key not in the base arm'); continue
        if str(b.get('rc')) != str(rc): why.append(f'{s8}: base rc={b.get("rc")}, head rc={rc}'); continue
        bl, berr = arminh_lines(b.get('tail', ''))
        if berr: why.append(f'{s8}: base: {berr}'); continue
        ht_, bt_, cut_ = arminh_uncap(head_tail, b.get('tail', ''))
        hl_, herr_ = arminh_lines(ht_) if cut_ else (hl, None)
        bl, berr = arminh_lines(bt_) if cut_ else (bl, None)
        if herr_ or berr: why.append(f'{s8}: both tails at the cap, first line dropped: {"head: " + herr_ if herr_ else "base: " + berr}'); continue
        cutn = '; both tails at the cap (>= {} chars): first line dropped on both'.format(ARMINH_CAP) if cut_ else ''
        extra = sorted(hl_ - bl)
        if extra: why.append(f'{s8}: {len(extra)} failure line(s) at the head not on the base, e.g. {extra[0][:100]}{cutn}'); continue
        onew = arminh_other_new(ht_, bt_)
        if onew: why.append(f'{s8}: {len(onew)} other head line(s) the base never printed (digits masked), e.g. {onew[0][:100]}{cutn}'); continue
        return True, f'ARM-INHERITED {key} rc={rc} base {s8} {fn}: {len(hl_)} failure line(s) at the head, all on the base ({len(bl)}){cutn}'
    return False, '; '.join(why)

def arminh_shas(merge_base, base_tip, is_sync, main_tip):
    """Pure. The base shas whose arm may credit, in order: the merge-base, the base branch tip, and main's tip ONLY for a sync."""
    return [x for x in (merge_base, base_tip, main_tip if is_sync else '') if isinstance(x, str) and re.fullmatch(r'[0-9a-f]{40}', x)]

def arminh_bases(shas, find=None, load=None):
    """[(sha8, file, rows)] for the bound, readable base arms at shas (in order, each once)."""
    find = find or find_arm; load = load or load_arm; out = []; seen = set()
    for s in shas:
        if not (isinstance(s, str) and re.fullmatch(r'[0-9a-f]{40}', s)) or s[:8] in seen: continue
        seen.add(s[:8]); tmp = []
        f = find('base-' + s[:8], s[:8], tmp)
        if not f or f == 'BOUND-FAIL': continue
        rows = load(f)
        if rows: out.append((s[:8], os.path.basename(f), rows))
    return out

# --- CATCREDIT (L9 13 Dec; XO standing A: credit, observer conditions; install-first). The int red #10 wave: a PR based before
# 3a09c936 (#85253, int's own api-catalogue fix) shows "A: arm bad scripts/build-api-catalogue.py --check rc=1" from its stale
# base. That ONE arm red is credited only when ALL hold: it is the only arm red; the credit is not retired (CAT_RETIRED file, or
# CAT_EXPIRE_UTC = 15 Dec 12:00 AEDT); the target tip contains CAT_FIX and the head does not; the PR touches neither the checker
# (CAT_CHECKER: build-api-catalogue.py and the extractor it loads) since the merge-base; merge-tree(head, tip) is clean; and
# int's OWN checker (the tip's copies, written over the merged tree) prints "VERDICT=PASS ... stale=0" with rc 0 on that tree.
# The receipt note names the tip and tree it was computed on; a moved tip is recomputed every round (the base ref is re-read).
CAT_ARM_RE = re.compile(r'A: arm bad scripts/build-api-catalogue\.py --check rc=1 \([^()\s]+\)')
CAT_FIX = '5019eccfdb8b23ddc3efe4b2e5c57ab6eccf51ce'
CAT_EXPIRE_UTC = '2026-12-15T01:00:00Z'
CAT_RETIRED = '/var/tmp/lane-nine/CATCREDIT-RETIRED'
CAT_CHECKER = ('scripts/build-api-catalogue.py', 'scripts/check-frontend-api-route-parity.py')

def cat_credit(G_, base_ref, H, why, now=None, cat_fix=None, retired=None, sh_fn=None):
    """(credited, why, note). Fixture: stage-catc/prove-catc.sh (a scratch repo, six XO/observer cases + expiry + fixed base)."""
    import tempfile, shutil, datetime
    sh_fn = sh_fn or sh; cat_fix = cat_fix or CAT_FIX; retired = CAT_RETIRED if retired is None else retired
    no = lambda w: (False, why, f'CATCREDIT-NO: {w}')
    arms = [w for w in why if w.startswith('A: arm ')]
    if len(arms) != 1 or not CAT_ARM_RE.fullmatch(arms[0]): return no(f'{len(arms)} arm red(s); the credit needs the catalogue arm red ALONE')
    now = now or datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    if os.path.exists(retired) or now >= CAT_EXPIRE_UTC: return no(f'RETIRED ({retired if os.path.exists(retired) else "expired " + CAT_EXPIRE_UTC})')
    trc, tip = sh_fn(['git', '-C', G_, 'rev-parse', f'{base_ref}^{{commit}}']); tip = tip.strip()
    if trc != 0 or not re.fullmatch(r'[0-9a-f]{40}', tip): return no('the target tip could not be read')
    if sh_fn(['git', '-C', G_, 'merge-base', '--is-ancestor', cat_fix, tip])[0] != 0: return no(f'the target tip {tip[:12]} does not carry the catalogue fix {cat_fix[:12]}')
    if sh_fn(['git', '-C', G_, 'merge-base', '--is-ancestor', cat_fix, H])[0] == 0: return no(f'the head already carries the fix {cat_fix[:12]}: this red is its own')
    mrc, mb = sh_fn(['git', '-C', G_, 'merge-base', tip, H]); mb = mb.strip()
    if mrc != 0 or not re.fullmatch(r'[0-9a-f]{40}', mb): return no('the merge-base could not be read')
    drc, dd = sh_fn(['git', '-C', G_, 'diff', '--name-only', mb, H, '--', *CAT_CHECKER])
    if drc != 0: return no('the checker diff could not be read')
    if dd.strip(): return no('the PR changes the catalogue checker: ' + ' '.join(dd.split()))
    xrc, tree = sh_fn(['git', '-C', G_, 'merge-tree', '--write-tree', H, tip]); tree = (tree.split() or [''])[0]
    if xrc != 0 or not re.fullmatch(r'[0-9a-f]{40}', tree): return no(f'merge-tree(head, {tip[:12]}) is not clean (rc={xrc})')
    T_ = tempfile.mkdtemp(prefix='l9-catc-')
    try:
        arc = subprocess.run(f'git -C "{G_}" archive {tree} | tar -x -C "{T_}"', shell=True, capture_output=True, timeout=120).returncode
        if arc != 0: return no('the merged tree could not be extracted')
        for c_ in CAT_CHECKER:
            src_rc, src = sh_fn(['git', '-C', G_, 'show', f'{tip}:{c_}'])
            if src_rc != 0: return no(f'the tip copy of {c_} could not be read')
            os.makedirs(os.path.dirname(os.path.join(T_, c_)), exist_ok=True); open(os.path.join(T_, c_), 'w').write(src)
        r_ = subprocess.run(['python3', '-I', os.path.join(T_, CAT_CHECKER[0]), '--check'], cwd=T_, capture_output=True, text=True, timeout=180)
        vl = [l for l in (r_.stdout + r_.stderr).splitlines() if 'VERDICT=' in l]
        if r_.returncode != 0 or not vl or 'VERDICT=PASS' not in vl[-1] or not re.search(r'\bstale=0\b', vl[-1]):
            return no(f'int\'s checker on merge-tree(head, {tip[:12]}) = {tree[:12]}: rc={r_.returncode} {(vl[-1] if vl else "no VERDICT line")[:120]}')
    except (OSError, subprocess.SubprocessError) as e_:
        return no(f'the check could not run ({type(e_).__name__})')
    finally:
        shutil.rmtree(T_, ignore_errors=True)
    return True, [w for w in why if w is not arms[0]], (f'CATCREDIT-ARM: dropped "{arms[0][:110]}": int red #10 inherited from a base before {cat_fix[:12]}; '
                                                       f'int\'s checker PASS stale=0 on merge-tree(head, tip {tip}) = {tree} (XO standing A:, expires {CAT_EXPIRE_UTC})')

_INH_BASE = {}
def inh_base_logs(shas):
    """The collected rows at these shas (cached per process), and the hosts that could not be read for them.
    L9 23 Dec SCOPE (observer pick via XO): the failure is this change only (never COLLECT_FAIL), and a failed read is never
    cached, so a later change that needs the same rows makes its own read (no retry of this one)."""
    k = tuple(sorted(shas))
    if k in _INH_BASE: return _INH_BASE[k], []
    f_ = []; got = collect(sorted({s[:8] for s in shas}), fail=f_)
    if not f_: _INH_BASE[k] = got
    return got, f_

CLIP_R_RE = re.compile(r'R: (T:\S+) newest rc=([0-9]+) \(([^()\s]+)\)')
def clip_red_filter(why, cmdf):
    """MB (Captain 08:3xZ via optimiser; CLIPPY-AT-CUT on): a red step that is ONLY a lint (its literal runs cargo clippy and no
    cargo test/nextest/build/check/run) is not required per PR. Unreadable literal -> kept (fail closed). Pure given cmdf."""
    out, notes = [], []
    for w in why:
        m = CLIP_R_RE.fullmatch(w)
        if m:
            try: c = cmdf(m.group(3), m.group(1)) or ''
            except Exception: c = ''
            if 'cargo clippy' in c and not re.search(r'cargo (test|nextest|build|check|run)\b', c):
                notes.append(f'CLIPPY-AT-CUT: {m.group(1)} red rc={m.group(2)} ({m.group(3)}): a lint-only step, not required per PR (lint at the cut and the scheduled rows)'); continue
        out.append(w)
    return out, notes

def receipt_notes(ignored):
    """The note lines a receipt (gated-ok/<head>) carries, one per note, exactly as main() writes them. automerge-l9.sh reads
    the SYNC note from them (observer 09:32: test-syncunion.sh runs the runner's own grep on this output, never a copy)."""
    return ''.join(f'   {x}\n' for x in ignored)

# L9 14 Dec (observer 17:46 AEDT): automerge-l9.sh's own switch (its line 30: USKIP=0 only while this file exists; same env override)
SYNC_UNION_SKIP_OFF = os.environ.get('UNION_SKIP_INT_OFF_FILE') or '/var/tmp/example-lane/rr/UNION-SKIP-INT-OFF'
def sync_union_waits(path=None):
    """True when the integration merge waits on a union (the UNION-SKIP-INT-OFF file exists), as automerge-l9.sh reads it."""
    return os.path.exists(path or SYNC_UNION_SKIP_OFF)

def sync_union(G_, base_ref, H, p, sh_fn=None, udir=None, us_script=None):
    """None when the merged tree has a PASS union record; else the refusal reason."""
    sh_fn = sh_fn or sh; udir = udir or UNION_DIR
    rc, t = sh_fn(['git', '-C', G_, 'merge-tree', '--write-tree', base_ref, H])
    t = t.split()[0] if rc == 0 and t.split() else ''
    if not re.fullmatch(r'[0-9a-f]{40}', t): return f'U: sync: the merged tree could not be computed (merge-tree rc={rc}): refuse'
    # review HIGH 2: through union-status.sh with UNION_FOR=<PR> (a PASS another PR's row wrote prints FOREIGN; PENDING is polled)
    urc, st = sh_fn(['env', f'UNION_FOR={p}', f'UNION_DIR={udir}', 'bash', us_script or '/var/tmp/lane-nine/union-status.sh', t])
    st = st.strip().splitlines()[-1].strip() if urc == 0 and st.strip() else ''
    return None if st.startswith('PASS') else f'U: sync: no green union for #{p} on merged tree {t[:8]} ({st.split()[0] if st else "could not look"})'

# XO + observer 6 Dec (SMO layer, design accepted 23:1xZ; L3 #85855 scripts/check-sync-migration-order.sh): a sync that ADDS a
# versioned backend/migrations file (merge-base..head, no rename detection) SIGNs only with a green sync migration-order row at
# this head: a step labelled T:sync-mo*, rc 0, whose last verdict line is the exact PASS line with head = this head, head_mig =
# this head's backend/migrations tree, start_mig = the integration tip's (refs/l9s/base-<p>, fetched at sign time) and
# diff_lines=0, run by the script whose blob is main's (or L3's #85855 head's while main lacks the script). Any red/NO-DATA step at
# the same inputs refuses even beside a green. data_changing > 0 refuses outright (XO Q1). A git error refuses, named.
SMO_SCRIPT = 'scripts/check-sync-migration-order.sh'; SMO_SCRIPT_PR = 15855
SMO_RE = re.compile(r'SYNC-MIGRATION-ORDER VERDICT=PASS tip=([0-9a-f]{8}) head=([0-9a-f]{8}) start_mig=([0-9a-f]{12}) head_mig=([0-9a-f]{12}) '
                    r'added=(\d+) out_of_order=(\d+) data_changing=(\d+) diff_lines=0')
_SMO_PR = {}   # per-run cache: the #85855 head fetch
SMO_DC_READ_DIR = '/var/tmp/lane-nine/smo-dc-read'   # observer 10:28 variant: the owners' readings, one file per head

def smo_want(G_, sh_fn):
    """(blob, source) of the script the row must have run, or (None, why)."""
    rc, o = sh_fn(['git', '-C', G_, 'ls-tree', 'refs/l9s/main', '--', SMO_SCRIPT])
    if rc != 0: return (None, f'cannot list {SMO_SCRIPT} at main (ls-tree rc={rc})')
    f_ = o.split()
    if len(f_) >= 3 and re.fullmatch(r'[0-9a-f]{40}', f_[2]): return (f_[2], 'main')
    if o.strip(): return (None, f'unreadable ls-tree line for {SMO_SCRIPT} at main')
    ck = G_ if sh_fn is sh else None
    if ck is None or ck not in _SMO_PR:
        r_ = sh_fn(['git', '-C', G_, 'fetch', '-q', 'origin', f'+pull/{SMO_SCRIPT_PR}/head:refs/l9s/smo-pr'])[0]
        if ck is None: frc_ = r_
        else: _SMO_PR[ck] = r_
    if ck is not None: frc_ = _SMO_PR[ck]
    if frc_ != 0: return (None, f'cannot fetch #{SMO_SCRIPT_PR} (rc={frc_}) while main lacks {SMO_SCRIPT}')
    rc, o = sh_fn(['git', '-C', G_, 'ls-tree', 'refs/l9s/smo-pr', '--', SMO_SCRIPT]); f_ = o.split()
    if rc == 0 and len(f_) >= 3 and re.fullmatch(r'[0-9a-f]{40}', f_[2]): return (f_[2], f'#{SMO_SCRIPT_PR} head')
    return (None, f'{SMO_SCRIPT} not readable at #{SMO_SCRIPT_PR} head (rc={rc})')

# .62 L9 14 Dec SMOCARRY (XO 15:55 + 16:0x AEDT 14 Dec, #86447; revisits observer 10:28 for ONE reason only): a line in XO_GO_FILE
# "<PR> <head40> <the full 'no green sync migration-order row' reason> CARRY-ROW <row log name> # <ruling>" clears THAT reason only
# when the signer itself reads the named row as: ended, every step rc=0, no NOT-RUN step; every sync-migration-order step in it rc=0
# with an exact PASS line (diff_lines=0), none red/NO-DATA; the script blob = the one this head needs; data_changing=0 and its
# DATA-CHANGING line (when present) "none"; added = out_of_order = this PR's own added count; the row's start migration file NAMES
# = the integration tip's (contents may differ: that is why the row exists); the row's head_mig tree = the merged tree's
# (git merge-tree of this head into refs/l9s/base-<p>) backend/migrations; and the names it adds = this PR's added files. Exact PR,
# head, start_mig, head_mig (all inside the reason text). xo_go_apply still never drops an SMO: reason. Anything else refuses, named.
SMO_CARRY_LOGS = {}   # set by main() after collect(): {row log name: its collected evidence}
SMO_CARRY_RE = re.compile(r'(SMO: sync adds [0-9]+ migration\(s\): no green sync migration-order row for head [0-9a-f]{8} on start_mig [0-9a-f]{12} head_mig [0-9a-f]{12}) CARRY-ROW ([A-Za-z0-9][A-Za-z0-9._-]*\.log)')
SMO_CARRY_LABELS = ('T:check-sync-migration-order',)   # plus every T:sync-mo* label (the gate's own)
def smo_carry_lines(path=None):
    """[(pr, head40, reason, row log name, ruling)] from XO_GO_FILE; unreadable -> []."""
    try: lines = open(path or XO_GO_FILE).read().splitlines()
    except OSError: return []
    out = []
    for l in lines:
        body, _, ruling = l.partition('#'); f = body.split(None, 2)
        if len(f) < 3 or not re.fullmatch(r'[0-9]+', f[0]) or not re.fullmatch(r'[0-9a-f]{40}', f[1]): continue
        m_ = SMO_CARRY_RE.fullmatch(f[2].strip())
        if m_: out.append((f[0], f[1], m_.group(1), m_.group(2), ruling.strip()))
    return out

def smo_carry_h8s(path=None):
    """Every 8-hex segment of each carry row's log name, so collect() reads the named rows."""
    return {x for c in smo_carry_lines(path) for x in re.findall(r'(?<=-)[0-9a-f]{8}(?=-)', c[3])}

def smo_carry(G_, p, H, rsn0, added, tr, want, sh_fn, carry_logs=None, path=None):
    """(True, notes) when an exact carry line and its named row pass every check; else (False, [why]) ([] = no line)."""
    cl = [c for c in smo_carry_lines(path) if c[0] == str(p) and c[1] == H and c[2] == rsn0]
    if not cl: return (False, [])
    _, _, _, fn, ruling = cl[-1]
    row = (SMO_CARRY_LOGS if carry_logs is None else carry_logs).get(fn)
    if not row: return (False, [f'named row {fn} not found'])
    if not str(row.get('end', '')).startswith('DETACHED-END rc=0'): return (False, [f'{fn} has not ended green ({row.get("end")})'])
    if not row.get('steps') or any(rc_ != 0 for _, rc_ in row['steps']) or row.get('notrun'):
        return (False, [f'{fn} has a red, NOT-RUN or no step'])
    ents = [e for e in row.get('smo', []) if e[0].startswith('T:sync-mo') or e[0] in SMO_CARRY_LABELS]
    if not ents: return (False, [f'{fn} has no sync-migration-order step'])
    bad = [e for e in ents if e[1] != 0 or not SMO_RE.fullmatch(e[3])]
    if bad: return (False, [f'{fn} has a red/NO-DATA sync-migration-order step: {bad[0][0]} rc={bad[0][1]} {bad[0][3][:120]}'])
    lab, _, blob, line = ents[-1]; pm = SMO_RE.fullmatch(line)
    if blob != want: return (False, [f'{fn} ran script blob {blob[:12]}, not {want[:12]}'])
    if int(pm.group(7)) != 0: return (False, [f'{fn} data_changing={pm.group(7)}'])
    dl = row.get('smod', {}).get(lab)
    if dl is not None and dl.strip() != 'DATA-CHANGING: none': return (False, [f'{fn} DATA-CHANGING line is not none'])
    n = len(added)
    if int(pm.group(5)) != n or int(pm.group(6)) != n: return (False, [f'{fn} added={pm.group(5)} out_of_order={pm.group(6)}, not this PR\'s {n}'])
    base = f'refs/l9s/base-{p}'
    def names(ref):
        rc_, o_ = sh_fn(['git', '-C', G_, 'ls-tree', '--name-only', ref])
        return set(o_.split()) if rc_ == 0 and o_.strip() else None
    st = names(pm.group(3)); bs = names(f'{base}:backend/migrations')
    if st is None or bs is None: return (False, [f'could not list {fn} start_mig {pm.group(3)} or the base migrations'])
    if st != bs: return (False, [f'{fn} start_mig {pm.group(3)} names differ from the base ({len(st ^ bs)} name(s))'])
    mrc, mt = sh_fn(['git', '-C', G_, 'merge-tree', '--write-tree', base, H]); mt = (mt.splitlines() or [''])[0].strip()
    if mrc != 0 or not re.fullmatch(r'[0-9a-f]{40}', mt): return (False, [f'merge-tree of {H[:8]} into the base is not clean (rc={mrc})'])
    rc_, mm = sh_fn(['git', '-C', G_, 'rev-parse', '--verify', '-q', f'{mt}:backend/migrations']); mm = mm.strip()
    if rc_ != 0 or mm[:12] != pm.group(4): return (False, [f'{fn} head_mig {pm.group(4)} is not the merged tree\'s {mm[:12] or "?"}'])
    hs = names(mm)
    if hs is None or hs - st != {a.rsplit('/', 1)[-1] for a in added}: return (False, [f'{fn} adds names other than this PR\'s {n}'])
    # observer 16:03 AEDT (i): the row's start must be EXACTLY the merged migrations minus this PR's added files (any M or D refuses)
    rc_, ns_ = sh_fn(['git', '-C', G_, 'diff', '--no-renames', '--name-status', pm.group(3), mm])
    dl_ = [l_.split('\t') for l_ in ns_.splitlines() if l_.strip()]
    if rc_ != 0 or len(dl_) != n or any(len(x) != 2 or x[0] != 'A' for x in dl_) or {x[1] for x in dl_} != {a.rsplit('/', 1)[-1] for a in added}:
        return (False, [f'{fn} start_mig {pm.group(3)} is not the merged migrations minus this PR\'s {n} added file(s): {" ".join(chr(32).join(x) for x in dl_ if x[0] != "A")[:200] or f"rc={rc_} lines={len(dl_)}"}'])
    return (True, [f'SMO: CARRY {fn} PASS start_mig={pm.group(3)} head_mig={pm.group(4)} added={n} out_of_order={n} data_changing=0 script={want[:12]}',
                   f'XO-GO one-off (SMO carry, exact head/reason/row): {ruling or "no ruling text"}'])

# .68 SMOREDYIELD (XO route (a) 14 Dec, observer read first): THIS PATH EXISTS FOR #86447 ONLY. After #86447 lands, int carries the
# Option A text of the two notification migrations and plain-int sync migration-order rows pass by themselves. Ask the XO and the
# observer before reusing it (or widening SMO_RED_YIELD_PRS). The red return in smo_gate ("a red/NO-DATA sync migration-order step
# at the same inputs") yields ONLY when ALL hold: the PR is in SMO_RED_YIELD_PRS; (i) an exact CARRY-ROW line for this PR, head and
# no-green-row reason exists and smo_carry passes it with every existing check unchanged (smo_gate runs it); (ii) EVERY red
# sync-migration-order step at this head and these inputs is VERDICT=FAIL rc!=0 (NO-DATA refuses) whose log shows exactly ONE
# distinct "[label] ..." stop line, the step-A2 "the sync head.s migrations do not apply on top of the tip", and whose migrator
# error names only versions "migration N was previously applied but has been modified" that are this PR's own M files in
# backend/migrations (M from the merge-base AND from the integration tip); (iii) an exact head-bound line
# "<PR> <head40> R: T:<label> newest rc=<rc>" (optionally "(<log>)") in XO_GO_FILE for each such red step.
# xo_go_apply still never drops an SMO: reason (line "observer 10:28" there stays as is).
SMO_RED_YIELD_PRS = {'16447'}
SMO_A2_FILES_RE = re.compile(r'backend/migrations/([0-9]{8,})_[^/]+\.sql')
def smo_red_yield(G_, p, H, mb, base, rsn0, reds_s, logs, sh_fn, path=None):
    """(True, notes) when the red return may yield to the carry; else (False, [why]) ([] = no carry line: the red reason stays as it was)."""
    if not [c for c in smo_carry_lines(path) if c[0] == str(p) and c[1] == H and c[2] == rsn0]: return (False, [])
    if str(p) not in SMO_RED_YIELD_PRS: return (False, [f'#{p} is not in SMO_RED_YIELD_PRS (this path is for #86447 only)'])
    if not reds_s: return (False, ['no red step'])
    def mset(a, b):
        rc_, o_ = sh_fn(['git', '-C', G_, 'diff', '--no-renames', '--name-status', a, b, '--', 'backend/migrations'])
        if rc_ != 0: return None
        return {m_.group(1) for x in o_.splitlines() if x.startswith('M\t') for m_ in [SMO_A2_FILES_RE.fullmatch(x[2:].strip())] if m_}
    m1, m2 = mset(mb, H), mset(base, H)
    if m1 is None or m2 is None: return (False, ['could not list the PR M files in backend/migrations'])
    mv = m1 & m2
    if not mv: return (False, ['this PR modifies no migration (no M file from both the merge-base and the tip)'])
    try: lines = open(path or XO_GO_FILE).read().splitlines()
    except OSError: return (False, ['XO_GO_FILE unreadable'])
    rl = set()
    for l in lines:
        body = l.partition('#')[0]; f_ = body.split(None, 2)
        if len(f_) == 3 and f_[0] == str(p) and f_[1] == H: rl.add(f_[2].strip())
    notes = []
    for f, lab, vd, rc_ in reds_s:
        if vd != 'FAIL' or rc_ == 0: return (False, [f'{f} {lab} VERDICT={vd} rc={rc_} is not a FAIL'])
        xs = (logs.get(f) or {}).get('smox', {}).get(lab) or []
        if not xs: return (False, [f'{f} {lab}: its stop line was not read'])
        for x in xs:
            if x['nst'] != 1 or x['a2'] != 1: return (False, [f'{f} {lab}: not a sole step-A2 stop ({x["nst"]} stop line(s), A2={x["a2"]})'])
            if not x['mods']: return (False, [f'{f} {lab}: no checksum refusal named'])
            bad = [v for v in x['mods'] if v not in mv]
            if bad: return (False, [f'{f} {lab}: checksum refusal on {",".join(bad)}, not among this PR M files {",".join(sorted(mv))}'])
        if not ({f'R: T:{lab.removeprefix("T:")} newest rc={rc_}', f'R: T:{lab.removeprefix("T:")} newest rc={rc_} ({f})'} & rl):
            return (False, [f'no exact head-bound line "{p} {H} R: T:{lab.removeprefix("T:")} newest rc={rc_}"'])
        notes.append(f'SMO: RED-YIELD {f} {lab} FAIL rc={rc_}: sole step-A2 stop, checksum refusal on {",".join(sorted({v for x in xs for v in x["mods"]}))} (this PR M files {",".join(sorted(mv))}), exact R line present')
    return (True, notes)

def smo_gate(G_, p, H, logs, sh_fn=None, carry_logs=None):
    """(reasons, notes) for a SYNC (sync_gate calls it only then)."""
    sh_fn = sh_fn or sh; base = f'refs/l9s/base-{p}'; h8 = H[:8]
    rc, mb = sh_fn(['git', '-C', G_, 'merge-base', base, H]); mb = mb.strip()
    if rc != 0 or not re.fullmatch(r'[0-9a-f]{40}', mb): return ([f'SMO: sync migration-order check could not look (merge-base rc={rc}): refuse'], [])
    rc, ad = sh_fn(['git', '-C', G_, '-c', 'diff.ignoreSubmodules=none', 'diff', '--no-renames', '--diff-filter=A', '--name-only', mb, H, '--', 'backend/migrations'])
    if rc != 0: return ([f'SMO: sync migration-order check could not look (diff rc={rc}): refuse'], [])
    added = [l for l in ad.split() if re.match(r'backend/migrations/[0-9]{8,}_', l)]
    if not added: return ([], [])
    tr = {}
    for k, ref in (('start', f'{base}:backend/migrations'), ('head', f'{H}:backend/migrations')):
        rc, o = sh_fn(['git', '-C', G_, 'rev-parse', '--verify', '-q', ref]); o = o.strip()
        if rc != 0 or not re.fullmatch(r'[0-9a-f]{40}', o): return ([f'SMO: sync migration-order check could not look (rev-parse {ref} rc={rc}): refuse'], [])
        tr[k] = o[:12]
    want, src = smo_want(G_, sh_fn)
    if not want: return ([f'SMO: sync migration-order check could not look ({src}): refuse'], [])
    n = len(added); good = []; reds = []; other = []; reds_s = []
    for f in sorted(logs):
        for lab, rc_, blob, line in logs[f].get('smo', []):
            if not lab.startswith('T:sync-mo'): continue
            kv = dict(re.findall(r'([a-z_]+)=(\S+)', line)); vd = (re.match(r'SYNC-MIGRATION-ORDER VERDICT=(\S+)', line) or [None, '?'])[1]
            pm = SMO_RE.fullmatch(line)
            if kv.get('head') != h8: continue
            if pm and rc_ == 0:
                if pm.group(3) == tr['start'] and pm.group(4) == tr['head']:
                    if blob == want: good.append((f, pm))
                    else: other.append(f'{f} ran script blob {blob[:12]}, not {src}\'s {want[:12]}')
                else: other.append(f'{f} is stale (start_mig={pm.group(3)} head_mig={pm.group(4)})')
                continue
            # a red / NO-DATA / malformed line at this head: stale only when it NAMES other trees; otherwise it counts (fail closed)
            if (kv.get('start_mig') not in (None, tr['start'])) or (kv.get('head_mig') not in (None, tr['head'])):
                other.append(f'{f} {lab} {vd} rc={rc_} on other trees'); continue
            reds.append(f'{f} {lab} VERDICT={vd} rc={rc_}'); reds_s.append((f, lab, vd, rc_))
    if reds:
        rsn_red = f'SMO: sync adds {n} migration(s): a red/NO-DATA sync migration-order step at the same inputs: {"; ".join(reds)[:300]}: refuse'
        rsn0 = f'SMO: sync adds {n} migration(s): no green sync migration-order row for head {h8} on start_mig {tr["start"]} head_mig {tr["head"]}'
        ok_y, yn = smo_red_yield(G_, p, H, mb, base, rsn0, reds_s, logs, sh_fn)   # .68 SMOREDYIELD (XO route (a), observer read): #86447 only
        if ok_y:
            ok_c, cw = smo_carry(G_, p, H, rsn0, added, tr, want, sh_fn, carry_logs)   # (i) the existing carry, every check unchanged
            if ok_c: return ([], yn + cw)
            return ([rsn_red + f' [red-yield: the carry refused: {(cw or ["no exact CARRY-ROW line"])[0][:240]}]'], [])
        return ([rsn_red + (f' [red-yield refused: {yn[0][:240]}]' if yn else '')], [])
    if not good:
        rsn0 = f'SMO: sync adds {n} migration(s): no green sync migration-order row for head {h8} on start_mig {tr["start"]} head_mig {tr["head"]}'
        ok_c, cw = smo_carry(G_, p, H, rsn0, added, tr, want, sh_fn, carry_logs)   # .62 SMOCARRY (XO MINUTE 16:0x AEDT 14 Dec)
        if ok_c: return ([], cw)
        return ([rsn0 + (f' ({"; ".join(other)[:240]})' if other else '') + (f' [carry refused: {cw[0][:300]}]' if cw else '')], [])
    f, pm = good[-1]
    dc = int(pm.group(7))
    if dc > 0:
        # observer 10:28 AEDT (variant): data_changing > 0 is accepted ONLY as a head-bound one-off: this green row (diff_lines=0),
        # the migrations it names, the owner's two-line reading of each (SMO_DC_READ_DIR/<head40>: "READ <file> <lane>: <text>",
        # >= 2 lines per file), and the XO's word in xo-go-oneoff.txt on the exact reason below (it carries head via the line,
        # start_mig, head_mig and the files). Anything less refuses.
        lab = next((l_ for l_, rc_, b_, ln in logs[f].get('smo', []) if ln == pm.group(0)), None)
        dl = logs[f].get('smod', {}).get(lab, '') if lab else ''
        ents = [e.strip() for e in dl[len('DATA-CHANGING: '):].split(';')] if dl.startswith('DATA-CHANGING: ') else []
        files = [re.match(r'([0-9]{8,}_[A-Za-z0-9_.-]+\.sql) \([A-Z,]+\)$', e) for e in ents]
        if not ents or not all(files) or len(files) != dc:
            return ([f'SMO: DATA-CHANGING could not look: {f} says data_changing={dc} but its DATA-CHANGING line names {len(ents)} parseable file(s): refuse'], [])
        names = [m_.group(1) for m_ in files]
        rp = os.path.join(SMO_DC_READ_DIR, H); rd = {}
        try:
            for l_ in open(rp).read().splitlines():
                mm_ = re.match(r'READ (\S+) (\S+): (\S.*)$', l_.strip())
                if mm_: rd.setdefault(mm_.group(1), []).append(f'{mm_.group(2)}: {mm_.group(3)}')
        except OSError: rd = {}
        short = [n_ for n_ in names if len(rd.get(n_, [])) < 2]
        if short:
            return ([f"SMO: DATA-CHANGING {dc} file(s) need the owner's two-line read: {','.join(short)} (smo-dc-read/{H[:12]}; {f})"], [])
        rnotes = [f'SMO: owner read {n_}: {x}' for n_ in names for x in rd[n_]]
        rsn = f'SMO: DATA-CHANGING-READ start_mig={pm.group(3)} head_mig={pm.group(4)} files={",".join(names)}: needs the XO\'s head-bound word (xo-go-oneoff)'
        ok_ = None
        try:
            for l_ in open(XO_GO_FILE).read().splitlines():
                body, _, ruling = l_.partition('#'); f_ = body.split(None, 2)
                if len(f_) == 3 and f_[0] == str(p) and f_[1] == H and f_[2].strip() == rsn: ok_ = ruling.strip() or 'no ruling text'
        except OSError: ok_ = None
        pn = [f'SMO: PASS {f} start_mig={pm.group(3)} head_mig={pm.group(4)} added={pm.group(5)} out_of_order={pm.group(6)} data_changing={dc} script={want[:12]} ({src})'] + rnotes
        if ok_ is None: return ([rsn], pn)
        return ([], pn + [f'XO-GO one-off (SMO data-changing, exact head/start_mig/head_mig/files): {ok_}'])
    return ([], [f'SMO: PASS {f} start_mig={pm.group(3)} head_mig={pm.group(4)} added={pm.group(5)} out_of_order={pm.group(6)} script={want[:12]} ({src})'])

def sync_gate(p, m, H, frc, sh_fn=None, G_=None, udir=None, us_script=None, logs=None):
    """(info|None, reasons to add, notes to add) for one PR. Only an integration PR that is titled as a sync or whose head
    has two parents is looked at; anything else returns (None, [], []) without a git call."""
    sh_fn = sh_fn or sh; G_ = G_ or G
    title = (m.get('title') or '').lower()
    if m['baseRefName'] != SYNC_BASE or frc != 0: return (None, [], [])
    if not title.startswith('sync:'):   # option (ii): a merge at the head, or below it and NEW in this change (not in the base)
        w_ = sync_walk(G_, H, sh_fn)
        # observer 09:16 (m1 condition): a git error in the sync checks REFUSES with a named reason, it never just withholds credit
        if w_[0] == 'ERR': return (None, [f'S: sync check could not look ({w_[1]}): refuse'], [])
        if w_[0] != 'ok': return (None, [], [])
        if w_[2]:
            arc = sh_fn(['git', '-C', G_, 'merge-base', '--is-ancestor', w_[1], f'refs/l9s/base-{p}'])[0]
            if arc == 0: return (None, [], [])   # m1: the merge is already in the base: an ordinary change
            if arc != 1: return (None, [f'S: sync check could not look (merge-base --is-ancestor rc={arc} on merge {w_[1][:8]}): refuse'], [])
    # follow-up perf (L2 review): with the real shell, main is fetched once per run, not once per PR whose walk finds a merge
    ck = G_ if sh_fn is sh else None
    if ck is None or ck not in _SYNC_FETCH:
        r_ = sh_fn(['git', '-C', G_, 'fetch', '-q', 'origin', '+refs/heads/main:refs/l9s/main'])[0]
        if ck is None: frm = r_
        else: _SYNC_FETCH[ck] = r_
    if ck is not None: frm = _SYNC_FETCH[ck]
    ss = sync_scope(G_, f'refs/l9s/base-{p}', H, 'refs/l9s/main', sh_fn) if frm == 0 else ('ERR', f'fetch main rc={frm}')
    if ss[0] == 'SYNC':
        uw = sync_union(G_, f'refs/l9s/base-{p}', H, p, sh_fn, udir, us_script)
        tp = ss[1].get('tops') or []
        note = (f"SYNC: parents {ss[1]['pi'][:8]} (integration) + {ss[1]['pm'][:8]} (main first-parent)"
                + (f" of merge {ss[1]['M'][:8]} + {len(tp)} top commit(s) {' '.join(t[:8] for t in tp)} (their files graded as own)" if tp else '')
                + f": {ss[1]['main_side']} "
                f"file(s) from main credited by main's own evidence; {len(ss[1]['resolved'])} hand-resolved file(s) graded: "
                f"{' '.join(ss[1]['resolved'])[:300]}")
        # observer 08:53 ruling (option 2, the union deadlock): a sync SIGNs without U. union-prune.sh keeps unions only for
        # queued (signed) changes, so a U reason here could never clear. Its merge waits on the union for its merged tree
        # instead: automerge-l9.sh takes the union path for a receipt with a SYNC note even when the head tree equals the
        # merged tree (never TREE-EQ), and the chain / runner launch that union like any queued change's.
        # L9 14 Dec (observer 17:46 AEDT, via XO): the note follows the SAME switch automerge-l9.sh reads (USKIP, L6 12 Dec, Captain
        # cut): with no UNION-SKIP-INT-OFF file the int merge waits on no union, a sync included; with the file it waits as before.
        us_ = uw[2:].strip() if uw else 'PASS already recorded'
        if sync_union_waits():
            un = f"SYNC-UNION: signed without U (observer 08:53, option 2); the merge waits on the union for its merged tree: " + us_
        else:
            un = (f"SYNC-UNION: signed without U (observer 08:53, option 2); the merge does NOT wait on a union: automerge-l9.sh "
                  f"UNION-SKIP-INT is on ({SYNC_UNION_SKIP_OFF} absent; Captain 12 Dec), so it merges on its merge-tree check and "
                  f"migration guard; union for the record: " + us_)
        sr_, sn_ = smo_gate(G_, p, H, logs or {}, sh_fn)   # XO 6 Dec SMO layer
        return (ss[1], sr_, [note, un] + sn_)
    if title.startswith('sync:'):
        return (None, [f'S: titled as a sync but not one by git ({ss[1]}): refuse'], [])
    if ss[0] == 'ERR':   # observer 09:16 (m1 condition): a candidate whose sync check errored refuses, named
        return (None, [f'S: sync check could not look ({ss[1]}): refuse'], [])
    return (None, [], [])

def grade_gateev_cli(h8s, collect_fn=None):
    """Read-only (observer YES 10 Dec, the launch-end net for #85654/#85747's class): grade every GATEEV block in the ENDED rows at
    the given 8-hex heads with the LIVE gate_evidence(). One line per block: "GATEEV-GRADE <log> <script> <counted> <reason>";
    counted 0 = the signer will NOT credit that gate from this row. Writes nothing. Exit 0; 2 = bad usage or a host collect failed."""
    h8s = [h for h in h8s if re.fullmatch(r'[0-9a-f]{8}', h)]
    if not h8s: print('GATEEV-GRADE usage: --grade-gateev <h8> [<h8> ...]'); return 2
    logs = (collect_fn or collect)(h8s)
    for f, v in sorted(logs.items()):
        if v.get('end') == 'RUNNING': continue
        for s_, ev in sorted((v.get('gateev') or {}).items()):
            try: c, w = gate_evidence(ev)
            except Exception as e_: c, w = 0, 'grader raised %s: could not look' % type(e_).__name__
            print('GATEEV-GRADE %s %s %d %s' % (f, s_, c, w))
    if COLLECT_FAIL: print('GATEEV-GRADE COULD-NOT-LOOK ' + ' '.join(COLLECT_FAIL)); return 2
    return 0

CI_READ_S = 300
def ci_from_read(m, t, now=None):
    """A301 (optimiser, 26 Dec 2026): ci-grade.py's word on the checks this change was already read with, instead of a second GitHub request for
    the same field. None = ask again: read over CI_READ_S ago, no list in the answer, 100 entries or more (gh pr list stops there), or the grader failed."""
    r = (m or {}).get('statusCheckRollup'); now = time.time() if now is None else now
    if not isinstance(r, list) or len(r) >= 100 or not t or not 0 <= now - t <= CI_READ_S: return None
    rc, o = sh(['python3', RR + '/ci-grade.py'], json.dumps({'statusCheckRollup': r}))
    w = o.strip().splitlines()[-1:] if rc == 0 else []
    return w[0] if w and re.match(r'(GREEN|PENDING|NONE|RED:)', w[0]) else None

def main():
    a = sys.argv[1:]; sign = '--sign' in a; queue = '--queue' in a; js = '--json' in a
    if sys.argv[1:2] == ['--gated-decide']:   # L9 12 Dec: read-only; for rr/gates34.py signer_says_gated(). Prints one line per gated row
        try:   # and for check-api-only-build: 'KEEP <label> <why>' or 'DROP <label>'; then 'GATED-DECIDE OK'. Any failure: 'GATED-DECIDE UNKNOWN <why>', exit 2.
            p, H = sys.argv[2].split(':'); assert re.fullmatch(r'[0-9]+', p) and re.fullmatch(r'[0-9a-f]{40}', H)
            rc_, o_ = sh(['gh', 'pr', 'view', p, '-R', REPO, '--json', 'baseRefName,headRefName,isCrossRepository,headRefOid'])
            m = json.loads(o_) if rc_ == 0 else None; assert m and m.get('headRefOid') == H, 'the PR head is not ' + H[:8]
            frc = fetch_head(p, m, H); assert frc == 0, 'fetch failed'
            mrc, mb = sh(['git', '-C', G, 'merge-base', f'refs/l9s/base-{p}', H]); mb = mb.strip(); assert mrc == 0 and re.fullmatch(r'[0-9a-f]{40}', mb), 'no merge-base'
            grc, gr = sh(['python3', RR + '/gated-rows.py', G, mb, H, '--labels']); assert grc == 0 and gr.startswith('GATED '), 'gated-rows failed'
            need = [l.strip() for l in gr.splitlines()[1:] if l.startswith(' ') and l.strip()]
            gdl_ = {f: v for f, v in collect([H[:8]]).items() if f'-{H[:8]}-' in f}   # L9 12 Dec (observer, L6 finding): GATED-NARROW needs the head's evidence
            gdn_ = []; keep_of, _ = fgate_keep_fn(p, H, frc, mb, cover=(None if COLLECT_FAIL else fg_cover_fn(gdl_, step_cmd)), gn_notes=gdn_)
            for x_ in sorted(set(gdn_)): print('NOTE ' + x_[:220])
            fgk_ = fg_keep_labels(p, H)   # L9 18 Dec FG-KEEP (XO + optimiser, #87467): a label this head's FEATURE-GATE refusal maps to is kept
            for x_ in fgk_.get('notes', []): print('NOTE ' + x_[:220])
            for lab in [x for x in need if re.fullmatch(r'[A-Za-z0-9_.-]+\[[A-Za-z0-9_,.-]+\]', x)] + [FG_API_ONLY]:
                r_ = keep_of(lab)
                if not r_ and lab in fgk_.get('labels', set()): r_ = 'FG-KEEP: the FEATURE-GATE refusal at this head maps to this label (featgate-rows pick)'
                print(f'KEEP {lab} {r_}' if r_ else f'DROP {lab}')
            print('GATED-DECIDE OK'); sys.exit(0)
        except SystemExit: raise
        except Exception as e_: print(f'GATED-DECIDE UNKNOWN {type(e_).__name__}: {str(e_)[:120]}'); sys.exit(2)
    if a[:1] == ['--grade-gateev']: sys.exit(grade_gateev_cli(a[1:]))   # read-only net (observer YES 10 Dec); writes nothing
    # --recheck <PR> <H40>: the runner asks just before merging (MED-3). Exit 0 = still OK to merge H; 1 = not (reason printed).
    recheck = a[a.index('--recheck') + 2] if '--recheck' in a and len(a) > a.index('--recheck') + 2 else None
    if recheck: a = [a[a.index('--recheck') + 1]]
    AT = dict(x.split(':', 1) for x in a if re.fullmatch(r'\d+:[0-9a-f]{40}', x))   # back-test: grade PR at a past head
    prs = [x for x in a if x.isdigit()] + list(AT)
    if AT and (sign or queue): sys.exit('autosign: PR:HEAD (back-test) is read-only')
    meta = {}; CUR = {}
    SKIPMODE = sign and queue and not recheck and not AT and os.environ.get('AUTOSIGN_NOSKIP') != '1'
    if queue and not AT:   # .72 SYNC1: a spent gate names the sync-1 holds still in place, every round until each is lifted
        try: sync1_spent_report(sh)
        except Exception: pass
    BATCH = {}; CACHE = {}; NOW = T_BATCH = time.time()
    if SKIPMODE: wc_helpers_begin()   # observer 11:39: record the two writer helpers' results for whole_crate_view (never raises)
    if SKIPMODE:   # one gh call for every PR's head/state/rollup instead of one per PR (same GraphQL fields as gh pr view)
        brc, bo = sh(['gh', 'pr', 'list', '-R', REPO, '--state', 'open', '--limit', '400', '--json', 'number,state,isDraft,baseRefName,headRefOid,headRefName,isCrossRepository,statusCheckRollup,title,createdAt,body,mergeable'], t=120)   # SKIP-CONFLICTING: +mergeable
        try: BATCH = {str(x['number']): x for x in json.loads(bo)} if brc == 0 else {}
        except ValueError: BATCH = {}
        try: CACHE = json.load(open(SKIP_CACHE))
        except (OSError, ValueError): CACHE = {}
    T_META = {p: T_BATCH for p in BATCH}   # A301: when each change was read, taken before the read
    for p in prs:
        if p in BATCH: meta[p] = dict(BATCH[p]); CUR[p] = meta[p]['headRefOid']; continue
        T_META[p] = time.time()
        rc, o = sh(['gh', 'pr', 'view', p, '-R', REPO, '--json', 'state,isDraft,baseRefName,headRefOid,headRefName,isCrossRepository,statusCheckRollup,title,body'])
        try: meta[p] = json.loads(o) if rc == 0 else None
        except ValueError: meta[p] = None   # landing review HIGH 2: unparseable gh output is a failed look, not a crash (exit 1 = withdraw)
        if meta[p]: CUR[p] = meta[p]['headRefOid']
        if meta[p] and p in AT: meta[p]['headRefOid'] = AT[p]
    SYNC_INFO = {}
    T_COLLECT = time.time()   # fresh_sign(): a receipt written after this instant is not withdrawn by this round
    # RENAME-CREDIT (L9 10 Dec, staged): the previous head of a change whose current head is the new end of a non-merge move in
    # head-moves.log; only those old heads are added to the collect (no git here).
    try: _mv = open(HEAD_MOVES_FILE).read()
    except OSError: _mv = ''
    RNC_CAND = {}; RSC_CAND = {}; DD_CAND = {}; WA_CAND = {}   # RSC: RESTACK-CREDIT candidates (BASE-MERGE head moves); WA: .81 WINDOW-CREDIT
    for p_, m_ in meta.items():
        try: o_ = rnc_candidate(p_, m_['headRefOid'], _mv) if m_ else None
        except Exception: o_ = None
        if o_: RNC_CAND[p_] = o_
        try: o2_ = restack_candidate(p_, m_['headRefOid'], _mv) if m_ else None
        except Exception: o2_ = None
        if o2_: RSC_CAND[p_] = o2_
        try: o3_ = docs_delta_candidate(p_, m_['headRefOid'], _mv) if m_ else None
        except Exception: o3_ = None
        if o3_: DD_CAND[p_] = o3_
        try: o4_ = window_candidate(p_, m_)   # .81 WINDOW-CREDIT: the earlier listed heads of an armed window (no git)
        except Exception: o4_ = None
        if o4_ is not None: WA_CAND[p_] = o4_
    WA_MODE = window_mode()   # .81 RECORD-ONLY: once per round
    _wn = window_mode_note(WA_MODE, write='--sign' in sys.argv)
    if _wn: print(_wn, flush=True)
    logs_all = collect(sorted({m['headRefOid'][:8] for m in meta.values() if m} | {o_[:8] for o_ in RNC_CAND.values()} | {o_[:8] for o_ in RSC_CAND.values()} | {o_[:8] for o_ in DD_CAND.values()} | {x_[:8] for v_ in WA_CAND.values() for x_ in v_} | smo_carry_h8s()))
    REDLINE_LOGS.clear(); REDLINE_LOGS.update(logs_all)   # L6 24 Dec RED-FILES: INFO ONLY (emit)
    SMO_CARRY_LOGS.clear(); SMO_CARRY_LOGS.update({c[3]: logs_all[c[3]] for c in smo_carry_lines() if c[3] in logs_all})   # .62 SMOCARRY
    res = {}; FGM = {}   # FGM: XO 6 Dec FEATURE-GATE-MISSING (read-only output)
    # L9 6 Dec (XO MAJOR, observer 17:54: rounds 160-162 hit the 1500 s timeout and printed NOTHING; the skip cache, written only
    # after the loop, was never saved, so every later round graded all ~200 in full again). In the timer's mode (SKIPMODE):
    # (3) rr/class-release.txt's changes are judged FIRST, then rr/class-members.txt's (the picker's own class files, the one
    # source; XO 17:57), so a cut never lands on them; (2) each change's verdict is printed and flushed, and the skip cache saved, as soon as the change is judged (at the
    # start of the next one, and after the loop); SIGTERM (the timer's `timeout 1500`) sets a stop flag: the change being judged
    # finishes, "ROUND-TIMEOUT judged N of M" is printed, and the round ends through the normal path (cache, FGM file, summary).
    # What is accepted is unchanged: only the order, the printing time and the cache-save time move.
    STREAM = SKIPMODE and not js; EMITTED = set(); STOP = []; prev = None; FGM_OLD = {}
    LR = {}; RSTATE = {}; FRESH = []   # (c)/(d): filled in SKIPMODE only
    if SKIPMODE:
        def cls_nums(fn):
            try: return [l.split()[0] for l in open(RR + '/' + fn) if re.match(r'[0-9]+(\s|$)', l)]
            except OSError: return []
        rel, mem = set(), set(cls_nums('class-members.txt'))   # (d) Captain ~08:2xZ via optimiser: rr/class-release.txt retired here (it only ordered the round; no verdict read it)
        prs = [p for p in prs if p in rel] + [p for p in prs if p in mem and p not in rel] + [p for p in prs if p not in rel and p not in mem]
        # (c) L9 9 Dec (observer YES via XO): the changes with a new ended row since their last grade are judged first.
        try: LR = json.load(open(LASTROWS_FILE))
        except (OSError, ValueError): LR = {}
        prs, FRESH, RSTATE = fresh_first(prs, meta, logs_all, LR)
        # CRIT-FIRST (L9 23 Dec, observer/XO train item (b); pace only, no rule or bar change): a change listed in
        # rr/crit-prs.txt (first token = its number, as slotpick and auto-one read it) is judged before every other,
        # so its receipt and queue line are written at the start of the pass, not after ~100 other grades.
        prs = crit_first(prs, cls_nums('crit-prs.txt'))
        if not js: print(f"FRESH-FIRST {len(FRESH)} of {len(prs)}: {' '.join(FRESH[:40])}", flush=True)
        signal.signal(signal.SIGTERM, lambda s_, f_: STOP.append(time.time()))
    if STREAM:
        try: FGM_OLD = json.load(open(FGM_FILE))
        except (OSError, ValueError): FGM_OLD = {}
    def lr_note(q):   # (c)/(d): the head and ended-row set this change was judged at (SKIPMODE; a judged change only)
        if not SKIPMODE or q not in res or res[q].get('interrupted') or not meta.get(q): return
        st_ = RSTATE.get(q) or (None, False)
        LR[str(q)] = dict(H=meta[q]['headRefOid'], rs=st_[0], red=bool(st_[1]))
        try:
            with open(LASTROWS_FILE + '.new', 'w') as fh: json.dump(LR, fh)
            os.replace(LASTROWS_FILE + '.new', LASTROWS_FILE)
        except OSError: pass
    def move_note(q, H_, fetched):   # (d): one side-file line when this change's head is not the one it was last judged at
        if not SKIPMODE or q in AT: return
        old_ = (LR.get(str(q)) or {}).get('H') or (CACHE.get(str(q)) or {}).get('H')
        if not old_ or old_ == H_: return
        c_, d_ = head_move_cause(G, old_, H_, f'refs/l9s/base-{q}', (LR.get(str(q)) or {}).get('red', False)) if fetched else ('UNKNOWN', 'new head not fetched this round (skipped)')
        head_move_log(q, old_, H_, c_, d_)
    def done_one(q):
        if q in EMITTED or q not in res: return
        r = res[q]
        if r.get('skipped') and str(q) in FGM_OLD and FGM_OLD[str(q)].get('head') == r.get('head'): r['fgmissing'] = FGM_OLD[str(q)]['missing']
        emit(q, r); EMITTED.add(q)
        try:
            with open(SKIP_CACHE + '.new', 'w') as fh: json.dump(CACHE, fh)
            os.replace(SKIP_CACHE + '.new', SKIP_CACHE)
        except OSError: pass
        lr_note(q)
    for p in prs:
        _gt0 = time.monotonic()   # L9 9 Dec (XO): the per-head grade-time line
        try:
            if STREAM and prev is not None: done_one(prev)
            if STOP:
                print(f"ROUND-TIMEOUT judged {sum(1 for q in EMITTED if not res[q].get('interrupted'))} of {len(prs)} (SIGTERM at {time.strftime('%H:%M:%SZ', time.gmtime(STOP[0]))}; next unjudged #{p}; release/sync first)", flush=True); break
            prev = p
            m = meta[p]; why = []
            if not m and recheck:   # landing review HIGH 2: was `continue` -> main() returned -> exit 0 = "RECHECK OK" with no look at all
                print(f'RECHECK-COULD-NOT-LOOK #{p} {recheck[:8]} :: gh view failed'); sys.exit(2)   # rr/automerge.sh:45 keeps the line, no merge
            if not m: res[p] = dict(verdict='REFUSE', why=['gh view failed']); continue
            H = m['headRefOid']; h8 = H[:8]
            if queue and p not in AT:   # L9 6 Dec (observer 20:56): a moved head takes its old queue line with it (before any early exit)
                for qn_, h_ in drop_stale_heads(p, H): print(f'STALE-HEAD-DROPPED #{p} {h_[:8]} from {qn_} (head now {h8})', flush=True)
            if p not in AT and (m['state'] != 'OPEN' or m['isDraft']): why.append(f"state {m['state']} draft={m['isDraft']}")
            logs = {f: v for f, v in logs_all.items() if f'-{h8}-' in f}
            wa_old = WA_CAND.get(p)   # .81 WINDOW-CREDIT: an armed window takes no other cross-head credit (no double credit)
            wa_on = wa_old is not None and WA_MODE == 'on'   # RECORD-ONLY: in record mode every other credit runs as in .80
            rnc_old = RNC_CAND.get(p) if not wa_on else None   # RENAME-CREDIT: the previous head's rows key the skip cache too (a change there re-grades)
            rnc_logs = {f: v for f, v in logs_all.items() if f'-{rnc_old[:8]}-' in f} if rnc_old else {}
            wa_logs = {f: v for f, v in logs_all.items() if any(f'-{x_[:8]}-' in f for x_ in (wa_old or []))} if wa_on else {}   # .81: earlier window heads key the skip cache (ON only)
            sig_logs_ = dict(wa_logs, **dict(rnc_logs, **logs))
            sig_ = skip_sig(p, m, H, sig_logs_) if SKIPMODE else None
            sk = skip_check(p, m, sig_, CACHE, NOW) if SKIPMODE and not COLLECT_FAIL and p in BATCH else None
            if not sk and SKIPMODE and not COLLECT_FAIL and p in BATCH and not why: sk = conflict_skip(m)   # SKIP-CONFLICTING
            if sk and sk[0] == 'SIGNED-UNCHANGED':   # SIGNED-SKIP (.44): no re-grade; the cheap queue conditions only
                move_note(p, H, False)
                res[p] = dict(head=H, base=m['baseRefName'], verdict='SIGN', why=[], skipped=sk[0], need=[], arm=None, green=[], ignored=sk[1], signed=os.path.join(OK, H))
                queue_tail(p, m, H, res[p], [], queue, queue_file(m['baseRefName']), STOP)
                if res[p].get('queued') or not res[p].get('not_queued'): CACHE.pop(str(p), None)   # queued (or nothing stops it): the next round grades in full
                continue
            if sk:
                move_note(p, H, False)
                res[p] = dict(head=H, base=m['baseRefName'], verdict='REFUSE', why=sk[1], skipped=sk[0], need=[], arm=None, green=[], ignored=[])
                if sk[0] == 'CONFLICTING' and queue and withdraw(RR + '/' + queue_file(m['baseRefName']), p, H): res[p]['withdrawn'] = 'WITHDRAWN (' + sk[1][0] + ')'   # SKIP-CONFLICTING
                continue
            rnc_frc = None; rnc_why = []; rnc_notes = []
            if rnc_old:   # RENAME-CREDIT (L9 10 Dec, staged): fetch first (reused below), then credit or not; never raises
                try:
                    rnc_frc = fetch_head(p, m, H)
                    logs_, rnc_why, rnc_notes = rename_credit(G, H, rnc_old, logs, logs_all, rnc_frc == 0)
                    logs = logs_
                except Exception as e_:
                    rnc_why = []; rnc_notes = [f'RENAME-CREDIT: not applied ({type(e_).__name__}); graded on this head\'s rows only']
            rsc_notes = []
            rsc_old = RSC_CAND.get(p) if not rnc_old and not wa_on else None
            if rsc_old:   # RESTACK-CREDIT (L9 12 Dec, observer spec): per-step carry across a base-only merge; never raises
                try:
                    rsc_frc = rnc_frc if rnc_frc is not None else fetch_head(p, m, H)
                    logs, rsc_notes = restack_credit(G, p, H, rsc_old, logs, logs_all, rsc_frc == 0)
                except Exception as e_:
                    rsc_notes = [f'RESTACK-NO: not applied ({type(e_).__name__}); graded on this head\'s rows only']
            dd_old = DD_CAND.get(p) if not rnc_old and not rsc_old and not wa_on else None
            if dd_old:   # DOCS-DELTA (L9 12 Dec, observer YES): a docs-only linear chain on a signed head; never raises
                try:
                    dd_frc = rnc_frc if rnc_frc is not None else fetch_head(p, m, H)
                    logs, dd_n = docs_delta_credit(G, p, H, dd_old, logs, logs_all, dd_frc == 0); rsc_notes += dd_n
                except Exception as e_:
                    rsc_notes += [f'DOCS-DELTA-NO: not applied ({type(e_).__name__}); graded on this head\'s rows only']
            wa_notes, wa_rerun = [], None
            if wa_old is not None:   # .81 WINDOW-CREDIT; never raises
                try:
                    wa_frc = rnc_frc if rnc_frc is not None else fetch_head(p, m, H)
                    rnc_frc = wa_frc   # the fetch is reused below (frc)
                    wl_, wa_notes, wa_rerun = window_credit(G, p, H, wa_old, logs, logs_all, wa_frc == 0)
                    if wa_on: logs = wl_
                    else: wa_notes = [n_.replace('WINDOW-CREDIT ', 'WINDOW-WOULD-CREDIT ', 1) for n_ in wa_notes]   # RECORD-ONLY: logged, not credited
                except Exception as e_:
                    wa_notes = [f'WINDOW-NO: not applied ({type(e_).__name__}); graded on this head\'s rows only']; wa_rerun = None
            rw, newest = rows_verdict(logs); why += rw; ignored = list(LAST_IGN); deferc = list(LAST_DEFER_CWT); deferr = list(LAST_DEFER_REVAL); deferpk = list(LAST_DEFER_PK); defertlf = list(LAST_DEFER_TLF); deferbm = list(LAST_DEFER_BM)
            why += rnc_why; ignored += rnc_notes + rsc_notes + wa_notes
            # XO one-PR preconditions (rr/required-rows.txt: "<PR> <stem> [<stem>...]  # why"): each named job stem must have a
            # log at THIS head that ended DETACHED-END rc=0 (e.g. #85170's F16 auth proofs). Not a general gate.
            rq = RR + '/required-rows.txt'
            if os.path.exists(rq):
                for l in open(rq):
                    f_ = l.split('#', 1)[0].split()
                    if f_ and f_[0] == str(p):
                        for st in f_[1:]:
                            if not any(stem(fn) == f'{st}-{h8}' and v['end'] == 'DETACHED-END rc=0' for fn, v in logs.items()):
                                why.append(f'P: required row {st} has no green job at {h8} (XO precondition, rr/required-rows.txt)')
            if COLLECT_FAIL: why.append('R: cannot read the job logs from ' + ', '.join(COLLECT_FAIL) + ': refuse')
            # gated completeness
            # timer review HIGH 1: a failed fetch / merge-base / gated-rows run must REFUSE, never read as "0 gated rows needed".
            # Own ref namespace (refs/l9s/), so the signer never moves the runner's refs/l9/base-<PR> under its merge sim.
            frc = rnc_frc if rnc_frc is not None else fetch_head(p, m, H)   # CHANGES #377/#379 (RENAME-CREDIT: fetched above already): pull/N/head, one retry, then the same-repo head-branch fallback
            move_note(p, H, frc == 0)   # (d) L9 9 Dec: record only; nothing below reads it
            mrc, mb = sh(['git', '-C', G, 'merge-base', f'refs/l9s/base-{p}', H]); mb = mb.strip()
            grc, gr = sh(['python3', RR + '/gated-rows.py', G, mb, H, '--labels']) if frc == 0 and mrc == 0 and re.fullmatch(r'[0-9a-f]{40}', mb) else (1, '')
            if grc != 0 or not gr.startswith('GATED '):
                why.append(f'G: cannot compute the gated rows (fetch rc={frc} merge-base rc={mrc} gated-rows rc={grc}): refuse')
            need = [l.strip() for l in gr.splitlines()[1:] if l.startswith(' ') and l.strip()]  # SKIP-NOT-MEMBER lines are not needed rows
            for d_ in deferbm:   # .95 L9 17 Dec KMS-BAR (observer YES): a credited step counts as green for the T rules below
                ok_, txt = kms_bar_decision(d_, logs, H, frc == 0)
                if ok_:   # the per-PR dict gets a copy of that log's entry (logs_all is never touched): its step reads green from here on
                    ignored.append(txt); newest[d_[0]] = (0,) + tuple(newest[d_[0]][1:])
                    logs[d_[2]] = dict(logs[d_[2]], steps=[(l_, 0 if (l_ == d_[0] and r_ == 1) else r_) for l_, r_ in logs[d_[2]]['steps']])
                else: why.append(txt)
            si_, wa_, ia_ = sync_gate(p, m, H, frc, logs=logs); why += wa_; ignored += ia_
            if si_: SYNC_INFO[p] = si_
            rblock = NTR_READERS_UNREAD   # observer 13:53 (8 Dec): readers guard result; unread withholds the nothing-to-run credit
            btouch = None   # XO 3 Dec: independent backend-scope read for the NOTHING-TO-RUN rule (None = could not read = refuse)
            lockonly = None   # L9 9 Dec (XO, #86108): lock_only_read(); None = not read = no credit
            if frc == 0 and mrc == 0 and re.fullmatch(r'[0-9a-f]{40}', mb):
                drc, dfl2 = sh(['git', '-C', G, '-c', 'diff.ignoreSubmodules=none', 'diff', '--name-only', mb, H])   # follow-up m2
                if drc == 0: btouch = backend_touched_read(G, mb, H)   # observer/XO 14:01 (8 Dec): renames read as both paths
                if btouch: lockonly = lock_only_read(G, mb, H)   # L9 9 Dec (XO, #86108)
                if btouch is False or lockonly is True: rblock = readers_ntr_block(G, f'refs/l9s/base-{p}', mb, H, lock_only=bool(btouch and lockonly is True))   # observer 13:53: the nothing-to-run readers guard (L9 9 Dec: Cargo.lock rows only for a lock-only change)
                # XO ruling 2 Dec 07:2xZ: the own-tests T rule replaces "T: zero tests reported" and the scripts-only special case
                why = [w for w in why if w != SCRIPTS_ONLY_ZERO]
                if drc != 0: why.append('T: the PR file list could not be read (own-tests rule): refuse')
                else:
                    tfl = [x for x in dfl2.splitlines() if x.strip()]
                    if SYNC_INFO.get(p):   # XO GO (A): a sync grades only its hand resolutions here; main's units by main's evidence
                        sk = sorted(set(tfl) - set(SYNC_INFO[p]['resolved']))   # follow-up m3: the files the sync credits (skips here)
                        bad = sync_tree_check(G, H, SYNC_INFO[p]['pm'], SYNC_INFO[p]['pi'], sk)
                        if bad: why.append(f'S: sync invariant: {len(bad)} credited file(s) at the head match neither the main parent nor the integration parent ({" ".join(bad[:3])}): refuse')
                        else: tfl = SYNC_INFO[p]['resolved']
                    tun = t_units(tfl)
                    thi = t_head_inputs(G, H, tun, changed=tfl) if tun else ([], {}, lambda u: False, {})
                    if thi is None: why.append('T: the head tree could not be read (own-tests rule): refuse')
                    else:
                        b2u, p2u, hasd = t_index(thi[1], thi[0])
                        freq = {u: i for u in sorted(set(thi[3]) | {x for x, k in tun.items() if k in ('crate', 'tool')}) for i in [fg_crate(u, thi[3].get(u, {}), thi[1].get(u + '/Cargo.toml'))] if i is not None}   # MED-2: every crate unit ([[test]] required-features)
                        for u_, i_ in freq.items():   # .60 FGSCOPE: the fold programs of sample_project-api's gated test files
                            if isinstance(i_, dict) and i_.get('pkg') == 'sample_project-api': i_['fold'] = fold_groups_parse((lambda r: r[1] if r[0] == 0 else None)(sh(['git', '-C', G, 'show', f'{H}:{u_}/{FOLD_GROUPS_REL}'])))
                            if isinstance(i_, dict): i_['tpaths'] = [x for x in thi[0] if x.startswith(u_ + '/tests/') and x.endswith('.rs') and x.count('/') == u_.count('/') + 2]; i_['itemf'] = fg_itemf_at(G, H)
                        feat = dict(req=freq, near={}, missing=[], ok=lambda f, lab, u: fg_why(step_cmd(f, lab), u, freq[u]),
                                    okfile=lambda f, lab, u, q: fg_file_ok(step_cmd(f, lab), u, freq[u], q)); feat['case1'] = lambda u: fg_case1(u, freq.get(u), tfl, m.get('baseRefName'), [step_cmd(*x) if x else None for x in feat.get('nears', {}).get(u, [])], fg_itemf_at(G, H)); FGM[p] = feat['missing']   # XO 6 Dec FEATURE-GATE (+ its read-only MISSING output, filled by t_own)
                        tn, tnotes = t_own(tfl, logs, newest, b2u, p2u, hasd, thi[0], thi[2],
                                           lambda pth: sh(['git', '-C', G, 'cat-file', '-e', f'{H}:{pth}'])[0] == 0,
                                           head_text=lambda pth: (lambda r: r[1] if r[0] == 0 else None)(sh(['git', '-C', G, 'show', f'{H}:{pth}'])), feat=feat, pr=p,
                                           base_text=lambda pth: (lambda mb_: (lambda r: r[1] if r[0] == 0 else '')(sh(['git', '-C', G, 'show', f'{mb_}:{pth}'])) if re.fullmatch(r'[0-9a-f]{40}', mb_) else None)((lambda r: r[1].strip() if r[0] == 0 else '')(sh(['git', '-C', G, 'merge-base', f'refs/l9s/base-{p}', H]))))
                        why += tn; ignored += tnotes
                        try:   # L9 14 Dec NXONLY (.58, observer ruling): a sample_project-api test program file needs a nextest PASS of its own
                            nxn_, nxo_ = nxonly_t(tfl, newest, logs, lambda pth: sh(['git', '-C', G, 'cat-file', '-e', f'{H}:{pth}'])[0] == 0)
                            why += nxn_; ignored += nxo_
                        except Exception as e_: why.append(f'T: NXONLY-COULD-NOT-LOOK: the nextest-only check could not run ({type(e_).__name__}): fail closed')
                        cn, cnotes = t_clippy(tfl, logs, p2u, freq=freq, at_cut=clippy_at_cut(), cmdf=step_cmd); why += cn; ignored += cnotes   # XO 5 Dec clippy rule (+ FEATURE-GATE H3, XO 6 Dec; CLIPPY-AT-CUT flag, Captain 12 Dec)
            for lab in need:
                n = newest.get('T:' + lab) if isinstance(newest, dict) else None
                if not n: why.append(f'G: gated row {lab} has no rc-0 step at this head (missing)')
                elif n[0] != 0: why.append(f'G: gated row {lab} has no rc-0 step at this head (red rc={n[0]})')
            # L6 3 Dec (XO, #85347 sat 1 h 40 min): rr/automerge.sh refuses a main head whose touched NOT-ARM gate (rr/gaterow-need.py)
            # has no "GATEROW-GREEN <script> " line in its receipt; the signer refuses on the same read so the gap shows at sign time.
            # Record the line in rr/receipt-notes/<H> before the sign (copied into the receipt) or in gated-ok/<H> after it.
            if m['baseRefName'] == 'main' and frc == 0 and mrc == 0 and re.fullmatch(r'[0-9a-f]{40}', mb):
                nrc, nout = sh(['python3', RR + '/gaterow-need.py', G, mb, H])
                if nrc != 0: why.append(f'N: gaterow-need.py could not look (rc={nrc}): refuse')
                else:
                    # Same file the loop reads once signed; before the sign, the notes file the sign copies into the receipt.
                    fn_ = os.path.join(OK, H) if os.path.exists(os.path.join(OK, H)) else RR + '/receipt-notes/' + H
                    try: rec = open(fn_).read()
                    except OSError: rec = ''
                    # L9 10 Dec (XO + observer (a)): a hand line stays an override; else the green gaterow row's own GATEEV credits
                    # the gate and the note rides into the receipt this sign writes (receipt_notes(ignored)), so rr/automerge.sh:85
                    # reads it unchanged.
                    nw_, nn_ = notarm_verdict(nout.split(), rec, H, newest, logs, 'gated-ok' if os.path.exists(os.path.join(OK, H)) else 'rr/receipt-notes')
                    why += nw_; ignored += nn_
            # observer P=A (9 Dec, see THREE_KEYS): which changes defer the three checks to their union (one shared predicate)
            t3 = sh(['python3', THREE_PRED, G, mb, H], t=180)[1].strip().splitlines()[:1] if frc == 0 and mrc == 0 and re.fullmatch(r'[0-9a-f]{40}', mb) else ['THREE-NEED could-not-read (base or merge-base unreadable)']
            ignored += three_defer_lines(t3[0] if t3 else '')
            # arm at this head
            _ro78 = False   # GO 4 follow-up (L9 23 Dec): READERS-OWN-T ran for this PR (in the arm loop or below)
            arm = find_arm(p, h8, why)
            rows = load_arm(arm) if arm and arm != 'BOUND-FAIL' else None
            if arm == 'BOUND-FAIL': pass   # reason recorded above
            elif not arm: why.append(f'A: no arm result at head {h8}')
            elif not rows: why.append(f'A: arm NOT-RUN (empty result) {os.path.basename(arm)}')
            else:
                _ai_ = {}   # ARM-INHERITED (L9 14 Dec): base arms read once, on the first numeric arm red
                def _arminh_b(_mb_=(mb if mrc == 0 and isinstance(mb, str) else '')):   # v3 (observer 18:39): bound NOW; `mb` is reused below for grade-arm's bad= match
                    if 'b' not in _ai_:
                        r_ = sh(['git', '-C', G, 'rev-parse', f'refs/l9s/base-{p}']); bt_ = r_[1].strip() if r_[0] == 0 else ''
                        mt_ = ''
                        if p in SYNC_INFO:
                            r_ = sh(['git', '-C', G, 'rev-parse', 'refs/l9s/main']); mt_ = r_[1].strip() if r_[0] == 0 else ''
                        _ai_['b'] = arminh_bases(arminh_shas(_mb_, bt_, p in SYNC_INFO, mt_))
                    return _ai_['b']
                _, go = sh(['python3', RR + '/grade-arm.py', BASEARM, arm])
                tails = {x['key']: (x['rc'], x.get('tail', '')) for x in rows}
                news = [(k, rc, c) for k, rc, c in re.findall(r"\('([^']+)', '?([A-Za-z0-9_-]+)'?, '([A-Z][A-Z-]*)'\)", go)]   # every bad category (NEW, BASE-NZ-DIFF-TAIL, ...); rc may be 'TIMEOUT'
                mb = re.search(r' bad=(\d+)', go)
                if not mb or int(mb.group(1)) != len(news):   # fail closed: an arm verdict we cannot fully read is a refuse
                    why.append(f'A: cannot read grade-arm output for {os.path.basename(arm)} (bad={mb.group(1) if mb else "?"}, parsed {len(news)})')
                for k, rc, cat in news:
                    if k in THREE_KEYS and (rc == 'NOT-RUN' or cat == 'CB' or not rc.lstrip('-').isdigit()):
                        ignored.append(f'A-UNION: {k} {"CB rc=" + rc if cat == "CB" else "rc=" + rc} in the arm: not required per head (observer P=A, 9 Dec); the union runs it on the landing tree'); continue
                    if k == CWT_KEY and deferc and (rc == 'NOT-RUN' or cat == 'CB'):
                        continue   # route B: decided once below from the parked head row (deferred to the union, or refused)
                    if k == 'scripts/check-tests-lane.sh' and (rc == 'NOT-RUN' or cat == 'CB'):   # CAPTAIN ORDER 12 Dec 00:5x AEDT via XO (piece 3, L9): no whole-crate run per change
                        ignored.append(f'A-TL-NOT-REQUIRED: {k} {"CB rc=" + rc if cat == "CB" else "NOT-RUN"} in the arm: no whole-crate tests-lane run per change (Captain order 12 Dec, via XO); the change signs on its named test programs (OWN-T/FEATURE-GATE), the arm and its other gates; the release-cut crall is the full-suite gate')
                        _rw78, _ri78 = readers_own_t(G, f'refs/l9s/base-{p}', H, newest, logs); why += [w for w in _rw78 if w not in why]; ignored += [w for w in _ri78 if w not in ignored]; _ro78 = True   # .78 L9 15 Dec READERS-OWN-T (XO (ii))
                        continue
                    if (rc == 'NOT-RUN' or cat == 'CB') and arm_notrun_covered(k, newest, logs, backend_touched=btouch, readers_block=rblock, lock_only=lockonly):   # XO 2 Dec: a NOT-RUN or CB (cargo blocked, never ran) arm step counts only beside a green gate row
                        ignored.append(f'A-COVERED: {k} {"CB rc=" + rc if cat == "CB" else "NOT-RUN"} in the arm; green gate row T:{gate_row_label(k)} at this head'); continue
                    if cat == 'CB':
                        why.append(f'A: arm CB {k} rc={rc}: cargo blocked, the check never ran; needs a green gate row T:{gate_row_label(k)} at this head ({os.path.basename(arm)})'); continue
                    if not rc.lstrip('-').isdigit():
                        why.append(f'A: arm bad {k} rc={rc} ({os.path.basename(arm)})'); continue
                    # the three host-blind checks were fixed on both hosts at HOSTFIX (CHANGES #55/#58): an arm run after it must RUN them
                    st = []   # XO RULING (after 15:0xZ): a check that did NOT RUN refuses (hand-signed until its host runs it); no automatic excuse, pre-fix arms included
                    ok = any(k == s and int(rc) == r and t in tails.get(k, (0, ''))[1] for s, r, t in st)
                    if k == 'scripts/milvus-pymilvus-e2e.sh' and any('milvus' in f and v['end'] == 'DETACHED-END rc=0' and all(r == 0 for _, r in v['steps']) for f, v in logs.items()):
                        ok = True
                    if not ok:
                        ai_ok, ai_txt = arminh_decide(k, rc, tails.get(k, (0, ''))[1], _arminh_b())
                        if ai_ok: ignored.append(ai_txt)
                        else:
                            ignored.append(f'ARM-INHERITED-NO: {k}: {ai_txt}')
                            why.append(f'A: arm bad {k} rc={rc} ({os.path.basename(arm)})')
            # GO 4 follow-up (L9 23 Dec; the Captain GO 4 via XO, every targeted test the reader table lists for the files a change
            # touches): READERS-OWN-T runs once per PR whatever the arm holds. Above, it ran only when the arm graded
            # scripts/check-tests-lane.sh bad, so an arm without that key (or no arm yet) never asked for the readers.
            if not _ro78:
                _rw78, _ri78 = readers_own_t(G, f'refs/l9s/base-{p}', H, newest, logs); why += [w for w in _rw78 if w not in why]; ignored += [w for w in _ri78 if w not in ignored]; _ro78 = True
            # route B (observer ruling 3 Dec): the newest T:check-consumer-workspaces-test step at this head is EXACTLY the euid-0
            # CANNOT-TELL (rows_verdict parked it). Defer it to the union only when #85195 is in the PR's base; the receipt line
            # makes rr/automerge.sh demand "== rc=0 T:check-consumer-workspaces-test" in this PR's union log. Otherwise refuse.
            if deferc:
                kind, txt = cwt_defer_decision(deferc, frc == 0 and cwt_fix_in_base(f'refs/l9s/base-{p}'))
                (ignored if kind == 'defer' else why).append(txt)
            for d_ in deferr:   # XO 6 Dec GO: routing-eval NO-DATA credited only by the target branch's own evidence (reval_credit)
                ok_, txt = reval_credit(G, f'refs/l9s/base-{p}', H, logs, d_, frc == 0)
                (ignored if ok_ else why).append(txt)
                if ok_ and txt.startswith('ROUTING-EVAL-OWN-DIFF:'): why = [w for w in why if not REVAL_ARM_RE.fullmatch(w)]   # Captain GO 23 Dec
            if deferpk:   # L9 11 Dec (XO minute, observer YES): the main-inherited pr_1703 red; credit drops only the arm tests-lane NOT-RUN
                ok_, txt = pk_inherit_decision(deferpk, H, frc == 0)
                if ok_: ignored.append(txt); why = [w for w in why if not PK_ARM_RE.fullmatch(w)]
                else: why.append(txt)
            for d_ in defertlf:   # L9 12 Dec (Captain order; XO+observer reconciled ruling): a red tests-lane row, per failed program
                ok_, txt, tl_ = tlf_decision(d_, logs, newest, p, H)
                (ignored if ok_ else why).append(txt); ignored += tl_
            # docs-only path (XO 2 Dec ruling (a)): see docs_path() / docs_reasons()
            if frc == 0:
                isdocs, dwhy, dnote = docs_path(G, f'refs/l9s/base-{p}', H, p, rows, anchors_row=anchors_row_ok(newest, logs))
                if isdocs:
                    why = docs_drop(why) + dwhy
                    ignored.append(dnote)
                    if any(DOCS_TL_NOTRUN_RE.fullmatch(w) for w in why):   # XO 8 Dec: a docs-only head needs no check-tests-lane run
                        blk_ = docs_tl_block(G, f'refs/l9s/base-{p}', H)   # review HIGH-1: unless a backend/tools file names a changed doc
                        if blk_ is None: why, tln_ = docs_tl_drop(why); ignored += tln_
                        else:
                            dao_, daw_ = docs_at_once(G, f'refs/l9s/base-{p}', H)   # Captain 9 Dec; observer 14:54 AEDT: link-safe docs sign at once
                            if dao_:
                                why, tln_ = docs_tl_drop(why)
                                ignored += [f'A-DOCS-AT-ONCE: {w[len("A-DOCS-NOT-NEEDED: "):]} -- {daw_}; DOCLINKS is the doc check (readers kept the reason: {blk_[:120]})' for w in tln_]
                            else:   # L9 10 Dec (XO design, observer read pending): the lane is replaced by exactly its reader tests
                                ipok_, ipl_ = inprod_gate(G, f'refs/l9s/base-{p}', H)   # L9 10 Dec, observer (a): readers :47/:48 covered on PASS
                                cov_ = INPROD_COVERED if ipok_ is True else frozenset()
                                why, dri_ = docs_readers_decide(why, blk_, daw_, G, f'refs/l9s/base-{p}', H, newest, logs, covered=cov_); ignored += dri_
                                ignored.append(f'INPROD: {ipl_} ({"readers :47/:48 covered" if cov_ else "covers nothing: their reader binaries must run"})')
                elif any(w in DOCS_DROPS for w in why):   # XO 9 Dec ruling: an e2e-browser-only change has no row to log
                    efs_ = e2e_changed_files(G, f'refs/l9s/base-{p}', H)
                    if efs_ is not None and e2e_browser_only(efs_):
                        why = docs_drop(why); ignored.append(f'E2E-BROWSER-ONLY: all {len(efs_)} changed file(s) are e2e browser specs or helpers, e2e notes, docs, or MCP-chrome-testing/reports evidence: no row can run them, so no job log ({E2E_RULING}); the arm, CI and every other reason still apply')
            if frc == 0 and any(CAT_ARM_RE.fullmatch(w) for w in why):   # L9 13 Dec CATCREDIT (XO standing A:, observer conditions)
                try: _ok, why, _txt = cat_credit(G, f'refs/l9s/base-{p}', H, why); ignored.append(_txt)
                except Exception as e_: ignored.append(f'CATCREDIT-NO: not applied ({type(e_).__name__}: {str(e_)[:80]})')
            try:   # INHERITED (Captain 08:01:41Z #1): a red whose every failing item is red in a PR-less row at the merge-base or base tip
                if any(INH_R_RE.fullmatch(w) or INH_G_RE.fullmatch(w) for w in why):
                    ib_ok_ = None; ib_idx_ = {}
                    if frc != 0: ib_ok_ = 'the head could not be fetched'
                    else:
                        t_ = sh(['git', '-C', G, 'rev-parse', f'refs/l9s/base-{p}^{{commit}}']); b_ = sh(['git', '-C', G, 'merge-base', f'refs/l9s/base-{p}', H])
                        shas_ = {x.strip() for x in (t_[1] if t_[0] == 0 else '', b_[1] if b_[0] == 0 else '') if re.fullmatch(r'[0-9a-f]{40}', x.strip())}
                        if not shas_: ib_ok_ = 'the base tip and merge-base could not be read'
                        else:
                            ibl_, ibf_ = inh_base_logs(shas_)
                            if ibf_:   # L9 23 Dec SCOPE: this change only; its reds stay and it refuses, the round grades on
                                ib_ok_ = 'the base-tip / merge-base rows could not be read (' + ', '.join(ibf_) + ')'
                                why.append('R: cannot read the job logs from ' + ', '.join(ibf_) + ' (this change, its base-tip / merge-base rows): refuse')
                            else: ib_idx_ = inh_base_index(ibl_, shas_)
                            if not ibf_ and not ib_idx_: ib_ok_ = f'no PR-less ended row with a red step at the base tip or merge-base ({" ".join(sorted(x[:8] for x in shas_))})'
                    why, ibn_ = inh_apply(why, logs, newest, ib_idx_, ib_ok_); ignored += ibn_
            except Exception as e_: ignored.append(f'INHERITED: not applied ({type(e_).__name__}: {str(e_)[:80]}): every red stays')
            c3kp_ = None   # CUT-RED reads this PR's CUT3 keep decision only (never a previous PR's)
            try:   # CUT3 (Captain 08:01:41Z #3/#4): three gates leave the per-PR need (observer exception (b) keeps them)
                c3f_ = e2e_changed_files(G, f'refs/l9s/base-{p}', H) if frc == 0 else None
                c3m_ = (lambda r: r[1] if r[0] == 0 else None)(sh(['git', '-C', G, 'show', f'{H}:scripts/vector-security-suites.tsv'])) if frc == 0 else None
                try: c3k_ = open(CUT3_KEEP_FILE).read()
                except OSError: c3k_ = ''
                c3mb_ = (lambda r: r[1].strip() if r[0] == 0 else '')(sh(['git', '-C', G, 'merge-base', f'refs/l9s/base-{p}', H])) if frc == 0 else ''
                def c3txt_(pth, _mb=c3mb_):
                    if not re.fullmatch(r'[0-9a-f]{40}', _mb): return None
                    rb = sh(['git', '-C', G, 'show', f'{_mb}:{pth}']); rh = sh(['git', '-C', G, 'show', f'{H}:{pth}'])
                    return (rb[1] if rb[0] == 0 else '', rh[1] if rh[0] == 0 else '') if (rb[0] == 0 or rh[0] == 0) else None
                c3kp_ = cut3_kept(p, c3f_, c3m_, c3k_, c3txt_)
                why, c3n_ = cut3_filter(why, c3kp_); ignored += c3n_
                if all(c3kp_.get(g_) is None for g_ in CUT3_NOTARM):   # option (i): no NOT-ARM gate is asked per PR, so gaterow-need's could-not-look asks nothing
                    ignored += [f'GATE-AT-CUT: NOT-ARM: dropped "{w[:160]}" (no NOT-ARM gate is required per PR; option (i))' for w in why if w.startswith('N: gaterow-need.py could not look')]
                    why = [w for w in why if not w.startswith('N: gaterow-need.py could not look')]
                if clippy_at_cut():   # MB: a red clippy step no longer refuses (lint runs at the cut and the scheduled rows)
                    why, ccn_ = clip_red_filter(why, step_cmd); ignored += ccn_
            except Exception as e_: ignored.append(f'CUT3: not applied ({type(e_).__name__}): the three gates stay per PR')
            try:   # FGATE-AT-CUT (Captain ~08:2xZ (b)): feature variants + check-api-only-build off the per-PR need unless feature-gated code is touched
                if any(FG_G_RE.fullmatch(w) or FG_A_RE.match(w) or FG_R_RE.fullmatch(w) for w in why):
                    gnn_ = []
                    fbkeep_, fbf_ = fgate_keep_fn(p, H, frc, mb, cover=fg_cover_fn(logs, step_cmd), gn_notes=gnn_)
                    why, fbn_ = fgate_filter(why, fbkeep_); ignored += fbn_ + sorted(set(gnn_))
            except Exception as e_: ignored.append(f'FGATE-AT-CUT: not applied ({type(e_).__name__}): feature variants stay per PR')
            try:   # MOVED-TO-CUT (observer ruling via XO 12 Dec): the signer reads rr/moved-to-cut.txt, the placer's own file
                if any(_MTC_RE.fullmatch(w) for w in why):
                    try: mtx_ = open(MTC_FILE).read()
                    except OSError: mtx_ = None
                    try: mtk_ = open(CUT3_KEEP_FILE).read()
                    except OSError: mtk_ = ''
                    mtf_ = e2e_changed_files(G, f'refs/l9s/base-{p}', H) if frc == 0 else None
                    why, mtn_ = mtc_filter(why, mtc_rules(mtx_), mtf_, p, mtk_, lambda f_: os.path.isfile(os.path.join(RR, os.path.basename(f_))))
                    ignored += mtn_
            except Exception as e_: ignored.append(f'MOVED-TO-CUT: not applied ({type(e_).__name__}): every moved gate stays required')
            try:   # CUT-RED (XO direct minute 12 Dec ~19:1xZ): a moved gate is not graded per PR whatever its rc; a red that ran goes to the cut watch file
                if any(INH_R_RE.fullmatch(w) or _CUTRED_ARM_RE.fullmatch(w) for w in why):
                    try: crx_ = open(MTC_FILE).read()
                    except OSError: crx_ = None
                    try: crk_ = open(CUT3_KEEP_FILE).read()
                    except OSError: crk_ = None
                    crf_ = e2e_changed_files(G, f'refs/l9s/base-{p}', H) if frc == 0 else None
                    crr_ = mtc_rules(crx_)
                    if crk_ is None: raise OSError('rr/CUT3-KEEP.txt unreadable')
                    crw_, crn_, crrec_ = cutred_filter(why, lambda s_, _k=c3kp_, _r=crr_, _f=crf_, _p=p, _t=crk_: cutred_gate(s_, _k, _r, _f, _p, _t, lambda f_: os.path.isfile(os.path.join(RR, os.path.basename(f_)))), logs)
                    if crrec_: cut_watch_append(crrec_, p, H)   # raises -> the lines stay (fail closed)
                    why = crw_; ignored += crn_
            except Exception as e_: ignored.append(f'CUT-RED: not applied ({type(e_).__name__}: {str(e_)[:80]}): a moved gate red still refuses')
            try:   # CUT-CAPTAIN-23DEC (Captain 21:25 AEDT via XO): missing gated rows / FEATURE-GATE compile / routing-eval NOT-RUN + NO-DATA leave the per-PR need
                why, c23n_ = cut23_filter(why); ignored += c23n_
            except Exception as e_: ignored.append(f'CUT-CAPTAIN-23DEC: not applied ({type(e_).__name__}): every line stays')
            try:   # ANCHORS-AT-CUT (Captain 09:06:40Z): line-number checks run at the cut
                if any(w.startswith(('A: arm ', 'R: T:', 'D: regenerate', 'N: NOT-ARM')) for w in why):
                    acf_ = e2e_changed_files(G, f'refs/l9s/base-{p}', H) if frc == 0 else None
                    why, acn_ = anchors_cut_filter(why, ac_kept(acf_)); ignored += acn_
            except Exception as e_: ignored.append(f'ANCHORS-AT-CUT: not applied ({type(e_).__name__}): line-number checks stay per PR')
            try:   # GENPAGES (XO panel MAJOR 14 Dec): generated pages are stripped from PRs, the cut regenerates
                if frc == 0: why += genpages_reasons(G, f'refs/l9s/base-{p}', H, m.get('headRefName') or '')
                else: why.append(f'P: GENPAGES-COULD-NOT-LOOK: the head could not be fetched, so the generated-page check could not look: fail closed (a P: GENPAGES: one-off never drops this)')
            except Exception as e_: why.append(f'P: GENPAGES-COULD-NOT-LOOK: the generated-page check could not run ({type(e_).__name__}: {str(e_)[:80]}): fail closed (a P: GENPAGES: one-off never drops this)')
            why, xg = xo_go_apply(p, H, why); ignored += xg
            why = why + xo_require(p, H)   # L9 12 Dec XO-REQUIRE (after the one-offs: nothing drops it)
            _wi89, _ii89 = i18n_edge_t(G, f'refs/l9s/base-{p}', H, newest); why = why + [w for w in _wi89 if w not in why]; ignored += _ii89   # .89 L9 16 Dec I18N-EDGE (observer 08:55 AEDT; after the one-offs: nothing drops it)
            if p in AT and AT[p] != CUR.get(p):   # a PAST head: its own check runs (GREEN = >=1, all completed, none failed); the current head uses ci-grade as live
                _, cr = sh(['gh', 'api', f'repos/{REPO}/commits/{H}/check-runs?per_page=100', '-q', '.check_runs[]|.status+" "+(.conclusion//"")'])
                cl = [l.split() for l in cr.splitlines() if l.strip()]
                ci = 'GREEN' if cl and all(c[0] == 'completed' and len(c) > 1 and c[1] in ('success', 'skipped', 'neutral') for c in cl) else f'NOT-GREEN({len(cl)} runs)'
            else:
                ci = ci_from_read(m, T_META.get(p))   # A301: the checks this change was read with, when that read is under 5 minutes old
                if ci is None: _, ci = sh(f"gh pr view {p} -R {REPO} --json statusCheckRollup | python3 {RR}/ci-grade.py | tail -n 1")
            if ci.strip() == 'NONE' and os.path.exists(f'{HOST_STOPPED_DIR}/{CI_DISABLED_FLAG_NAME}'):   # L9 12 Dec CI-DISABLED (see ci_disabled_decide)
                cdn_, cdo_ = ci_disabled_decide(e2e_changed_files(G, f'refs/l9s/base-{p}', H), newest, logs, step_cmd,
                                                lambda d: sh(['git', '-C', G, 'cat-file', '-e', f'{H}:{d}/Cargo.toml'])[0] == 0,
                                                lambda k: arm_notrun_covered(k, newest, logs),
                                                lambda f_: ci_lock_pair(G, f'refs/l9s/base-{p}', H, f_), h8=H[:8])
                cdn_, cxg_ = ci_disabled_go(m['baseRefName'], cdn_, lambda ws_, _p=p, _H=H: xo_go_apply(_p, _H, ws_)); ignored += cxg_   # L9 13 Dec MAIN-POSTER (was xo_go_apply direct); L9 12 Dec CI-GO: the XO's head-bound one-offs also reach the CI-DISABLED reasons (graded after the main one-off pass)
                why += cdn_; ignored += cdo_; ci = 'GREEN'
            if ci.strip() != 'GREEN': why.append('C: CI ' + ci.strip())
            try:   # BODY-KW (optimiser ask, install-first): only a change that would SIGN pays the extra gh read
                if not why: why += body_kw_reasons(p)
            except Exception as e_: why.append(f'B: merge bar closing-keyword check could not run ({type(e_).__name__}): fail closed, the next round retries')
            try:   # .86 REVIEW-VERDICT (observer 15 Dec): an L9 CLEAN at exactly this head; after the one-offs and BODY-KW, so nothing drops it
                def _rvc(H_, ch_, _p=p, _b=m['baseRefName']):   # L9 24 Dec RV-CARRY: main is this PR's fetched base, else fetched now
                    if frc != 0: return None, 'the head could not be fetched'
                    mr_ = f'refs/l9s/base-{_p}'
                    if _b != 'main':
                        mr_ = 'refs/l9s/main'
                        if sh(['git', '-C', G, 'fetch', '-q', 'origin', '+refs/heads/main:refs/l9s/main'])[0] != 0: return None, 'main could not be fetched'
                    return rv_merge_carry(H_, ch_, G, mr_, sh)
                why = why + review_verdict(p, H, carry=_rvc, notes=ignored)
            except Exception as e_: why = why + [f'V: the L9 review-verdict check could not run ({type(e_).__name__}): fail closed']
            if sign and not recheck:
                try: rv_wait_update(p, H, why)
                except Exception as e_: ignored.append(f'REVIEW-VERDICT wait record not written ({type(e_).__name__}): the 15-minute page may be late')
            green = sorted(f for f, v in logs.items() if v['end'] == 'DETACHED-END rc=0')
            lf_ = look_failed(why, bool(COLLECT_FAIL) or frc != 0)   # landing review HIGH 1: from the failure state, not only the wording
            if recheck:
                hd = held(p, m['baseRefName'], m.get('title'))
                ok = H == recheck and keep_signed(H, why) and not hd
                if not ok and H == recheck and not hd and os.path.exists(os.path.join(OK, H)) and lf_:
                    print(f'RECHECK-COULD-NOT-LOOK #{p} {recheck[:8]} :: ' + '; '.join(why)[:300]); sys.exit(2)   # rr/automerge.sh:45 keeps the line
                print(('RECHECK-OK' if ok else 'RECHECK-REFUSE') + f' #{p} {recheck[:8]}' + ('' if ok else ' :: ' + ('head moved to ' + H[:8] if H != recheck else hd or '; '.join(why)[:300] or 'no receipt')))
                sys.exit(0 if ok else 1)
            if STOP: CACHE.pop(str(p), None); res[p] = dict(head=H, base=m['baseRefName'], verdict='INTERRUPTED', why=['I: the round timeout (SIGTERM) came while this change was judged; its subprocesses may be dead, so no verdict was reached: no sign, receipt, queue, withdraw or cache entry; the next round judges it'], need=[], arm=None, green=[], ignored=[], interrupted=True); continue   # L9 6 Dec (observer 18:09, MED-1): fail closed
            qf = queue_file(m['baseRefName'])   # XO 2 Dec 08:04: the PR's OWN queue (main too), not int only
            if queue and why and not keep_signed(H, why) and fresh_sign(H, T_COLLECT):
                res_w = f'NOT WITHDRAWN from {qf}: its receipt is newer than this round\'s collect (a fresher sign; the next round re-grades)'
            elif queue and why and not keep_signed(H, why) and not lf_ and withdraw(RR + '/' + qf, p, H):   # a failed look never withdraws (LANDING-38-SIGNER)
                res_w = f'WITHDRAWN from {qf} ({why[0][:120]})'
            else: res_w = None
            res[p] = dict(head=H, base=m['baseRefName'], verdict='SIGN' if not why else 'REFUSE', why=why, need=need,
                          arm=os.path.basename(arm) if arm else None, green=green, ignored=ignored)
            if res_w: res[p]['withdrawn'] = res_w
            if FGM.get(p): res[p]['fgmissing'] = FGM[p]   # XO 6 Dec: FEATURE-GATE-MISSING (read-only)
            if wa_old is not None: res[p]['window_rerun' if wa_on else 'window_rerun_would'] = wa_rerun   # .81 (None: the credit could not be applied); record mode: would-be
            if SKIPMODE: skip_cache_update(CACHE, p, sig_, why, NOW, H)
            if SKIPMODE: wc_cache_store(CACHE, p, res[p], H, m)   # the W-list: the class at this FULL grade (never raises)
            if SKIPMODE and STOP: CACHE.pop(str(p), None)   # L9 6 Dec (XO cond. 2): SIGTERM came while this change was judged: not judged in full, never cached
            if SKIPMODE and res_w and res_w.startswith('NOT WITHDRAWN'): CACHE.pop(str(p), None)   # a fresher sign: always re-grade next round
            if not why and sign:
                rcpt = os.path.join(OK, H)
                if not os.path.exists(rcpt):
                    with open(rcpt, 'w') as fh:
                        fh.write(f"#{p} {H} {m['baseRefName']} AUTOSIGN-L9: rows newest-step GREEN ({' '.join(x[:-4] for x in green)[:400]}); "
                                 f"gated {len(need)}/{len(need)}; arm {res[p]['arm']} clean (standing host-blind excluded); CI GREEN. "
                                 f"{time.strftime('%H:%M:%SZ', time.gmtime())}\n" + receipt_notes(ignored)
                                 + (open(RR + '/receipt-notes/' + H).read() if os.path.exists(RR + '/receipt-notes/' + H) else ''))   # XO one-off notes (e.g. a retired log)
                res[p]['signed'] = rcpt
            queue_tail(p, m, H, res[p], why, queue, qf, STOP)
            if SKIPMODE and not why and not STOP and res[p].get('signed') and res[p].get('not_queued') and not res[p].get('queued'):
                signed_cache_store(CACHE, p, skip_sig(p, m, H, sig_logs_), H, NOW, res[p], m)   # SIGNED-SKIP (.44): keyed AFTER the receipt exists
        except Exception as e_:   # L9 9 Dec (observer + XO, after #86136 killed round 25 at 14:18Z): one head never stops the round
            tb_ = __import__('traceback').extract_tb(e_.__traceback__)[-1] if e_.__traceback__ else None
            at_ = f'{os.path.basename(tb_.filename)}:{tb_.lineno}' if tb_ else '?'
            print(f'GRADE-ERROR #{p} {type(e_).__name__}: {str(e_)[:160]} at {at_}', file=sys.stderr if js else sys.stdout, flush=True)
            CACHE.pop(str(p), None)
            res[p] = dict(head=(meta.get(p) or {}).get('headRefOid', ''), base=(meta.get(p) or {}).get('baseRefName', ''), verdict='INTERRUPTED', why=[f'I: grading this change raised {type(e_).__name__} at {at_}: no verdict this round (no sign, receipt, queue, withdraw or cache entry from the error); the next round judges it'], need=[], arm=None, green=[], ignored=[], interrupted=True)
        finally:
            if not js: print(f'GRADE-TIME #{p} {time.monotonic() - _gt0:.1f}s', flush=True)
    if STREAM and prev is not None: done_one(prev)
    if SKIPMODE and not STREAM:   # (c)/(d): --json with --sign --queue never emits through done_one
        for q in res: lr_note(q)
    if SKIPMODE:
        with open(SKIP_CACHE + '.new', 'w') as fh: json.dump(CACHE, fh)
        os.replace(SKIP_CACHE + '.new', SKIP_CACHE)
        if not js: print(f"SKIP-SUMMARY judged={sum(1 for r in res.values() if not r.get('interrupted'))} of {len(prs)} graded={sum(1 for r in res.values() if not r.get('skipped'))} skipped={sum(1 for r in res.values() if r.get('skipped'))} (unchanged={sum(1 for r in res.values() if r.get('skipped') == 'UNCHANGED')} hold-old={sum(1 for r in res.values() if r.get('skipped') == 'HOLD-OLD')})")
    if sign and queue:   # XO 6 Dec: the per-run FEATURE-GATE-MISSING file (L6 autolaunch); a skipped PR keeps its entry while its head is unchanged
        try: old = json.load(open(FGM_FILE))
        except (OSError, ValueError): old = {}
        new = fgm_next(old, res, time.time())
        try:
            with open(FGM_FILE + '.new', 'w') as fh: json.dump(dict(new, _written=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())), fh, indent=1)
            os.replace(FGM_FILE + '.new', FGM_FILE)
        except OSError: pass
        for p, r in res.items():
            if r.get('skipped') and str(p) in new: r['fgmissing'] = new[str(p)]['missing']
        # XO 7 Dec (observer + -54): the W-list, read only by rr/wholecrate-due.py. Additive; never read by main().
        try:   # observer 10:48: a round killed at the limit (SIGTERM, STOP) writes nothing
            if not STOP: wc_ready_write(res, meta, len(prs), bool(STOP), T_COLLECT, quiet=js, cache=CACHE)
        except Exception as e_: print(f'WC-READY not written: {type(e_).__name__}: {str(e_)[:120]}', flush=True)
        try:
            if not STOP: wc_helpers_save()
        except Exception as e_: print(f'WC-HELPERS not written: {type(e_).__name__}: {str(e_)[:120]}', flush=True)
    if js: print(json.dumps(res, indent=1)); return
    for p, r in res.items():
        if p not in EMITTED: emit(p, r)

# ── RED-FILES (L6 24 Dec; observer train move (2), XO). INFO ONLY: the merge bar is untouched and nothing here decides SIGN
# or REFUSE. emit() prints, after every existing line, one "RED-FILES T:<label>: <files>" line per plain red reason
# "R: T:<label> newest rc=N (<log>)": the failing test files of that step, read from this round's collect (@@RFL, plus the
# @@FI binary and test names; no new ssh). A file red at the newest decisive tip-check verdict on main (L9's tip check,
# tipcheck/runs.jsonl, mode=main, TC-VERDICT RED or GREEN) adds "red on main since <sha8>" (the tip of the first verdict of
# the unbroken run of RED verdicts that list it) and ", cure #N" when main-red-cures.tsv (file<TAB>PR, kept by the XO or L6)
# or a "MAIN RED" line of rr/crit-prs.txt names it. Any error prints one "not shown" note and never raises.
REDLINE_LOGS = {}
REDLINE_TC = os.environ.get('AUTOSIGN_REDLINE_TC', '/var/tmp/lane-nine/tipcheck/runs.jsonl')
REDLINE_CURES = os.environ.get('AUTOSIGN_REDLINE_CURES', '/var/tmp/lane-nine/main-red-cures.tsv')
REDLINE_CRIT = os.environ.get('AUTOSIGN_REDLINE_CRIT', RR + '/crit-prs.txt')
REDLINE_R_RE = re.compile(r'R: (T:\S+) newest rc=([0-9]+) \(([^()\s]+)\)(?:: .*)?', re.S)
REDLINE_TOK_RE = re.compile(r'([A-Za-z0-9_.:+-]+)(?:\(([^()]*)\))?')
_REDLINE_MEMO = {}

def redline_files(rfl, fi):
    """Pure. Ordered unique failing test files of one red step. rfl: its @@RFL events [(kind, payload)]: D a dart test file,
    N a nextest "crate::binary test", C a cargo "Running <src>" that had a failure, P cargo's "-p <crate> <binary|lib>",
    A a panic site under tests/. fi: its @@FI events (R binary, F/S test names), used for grouped api binaries and as the
    last fallback. Order of trust: D/N/C(+P) first, then A, then the @@FI binary names."""
    out, fb1, fb2 = [], [], []
    def add(lst, x):
        if x and x not in lst: lst.append(x)
    ev = list(rfl or [])
    crate_of, libs = {}, []
    for k, v in ev:
        if k == 'P':
            c_, _, b_ = v.partition(' ')
            if b_ == 'lib': add(libs, c_)
            elif b_: crate_of[b_] = c_
    fi_names, cur = collections.defaultdict(list), None
    for k, v in (fi or []):
        if k == 'K': cur = None
        elif k == 'R': cur = v
        elif k in ('F', 'S') and cur: fi_names[cur].append(v)
    def tests_files(c_, b_, names):   # a grouped api binary (api_NN, ...) runs one module per test file: name the file
        pre = f'crates/{c_}/tests/' if c_ else 'tests/'
        if FOLD_PROG_RE.fullmatch(b_):
            seg = []
            for n_ in names:
                if '::' in n_: add(seg, n_.split('::', 1)[0])
            if seg: return [pre + x + '.rs' for x in seg]
        return [pre + b_ + '.rs']
    for k, v in ev:
        if k == 'D': add(out, v)
        elif k == 'N':
            bid, _, tn = v.partition(' ')
            c_, _, b_ = bid.partition('::')
            if not b_: add(out, f'crates/{c_} (lib: {tn.split("::", 1)[0]})')
            elif b_.startswith('bin/'): add(out, f'crates/{c_}/src/bin/{b_[4:]}.rs')
            else:
                for x in tests_files(c_, b_, [tn]): add(out, x)
        elif k == 'C' and v != 'doctest':
            if v.startswith('tests/') and v.endswith('.rs'):
                b_ = v[6:-3]
                for x in tests_files(crate_of.get(b_, ''), b_, fi_names.get(b_, [])): add(out, x)
            elif libs:
                for c_ in libs: add(out, f'crates/{c_} (lib)')
            else: add(out, v)
        elif k == 'A': add(fb1, v[v.index('crates/'):] if 'crates/' in v else v)
    for b_, names in fi_names.items():
        if b_ != 'doctest':
            for x in tests_files(crate_of.get(b_, ''), b_, names): add(fb2, x)
    return out or fb1 or fb2

def redline_main_index(rows):
    """Pure. rows: tip-check runs, oldest first (dicts with mode, tip, verdict). (tip8 of the newest decisive main verdict or
    None, its class 'RED'/'GREEN' or None, {key: since_tip8}) where a key is ('L', label) for a red label that lists no files
    and ('F', file basename) for each file a red label lists. since = the tip of the first verdict of the unbroken run of
    decisive RED verdicts, ending at the newest, that has the key. NO-VERDICT, DISK-GUARD and other modes are skipped."""
    dec = []
    for r in rows:
        v = str((r or {}).get('verdict') or '')
        if (r or {}).get('mode') != 'main' or not re.match(r'TC-VERDICT (RED|GREEN) ', v): continue
        keys = set()
        if v.startswith('TC-VERDICT RED ') and ' reds: ' in v:
            for lab, fl in REDLINE_TOK_RE.findall(v.split(' reds: ', 1)[1]):
                fs = [x.strip() for x in fl.split(',') if x.strip()]
                if fs: keys |= {('F', os.path.basename(x)) for x in fs}
                else: keys.add(('L', lab))
        dec.append((str(r.get('tip') or '')[:8], v.split()[1], keys))
    if not dec: return None, None, {}
    tip8, cls, now = dec[-1]
    since = {}
    for key in now:
        s_ = tip8
        for t_, _, ks in reversed(dec):
            if key not in ks: break
            s_ = t_
        since[key] = s_
    return tip8, cls, since

def redline_main_match(fname, lab, since):
    """Pure. The since-sha8 if this PR red file (or its step label) is red at the newest main verdict, else None. A dart file
    matches by basename; a Rust test file by its stem against a file-less red label (share-cap-guard = share_cap_guard.rs) or
    a listed file; a file-less main label also matches the step's own label."""
    b_ = os.path.basename(fname.split(' (', 1)[0])
    if ('F', b_) in since: return since[('F', b_)]
    stem = b_[:-3] if b_.endswith('.rs') else None
    for (k, x), s_ in since.items():
        if k == 'L' and (x == lab[2:] or (stem and x.replace('-', '_') == stem)): return s_
    return None

def redline_cure(fname, lab, cures, crit):
    """Pure. '#N' from cures ({key: PR}, key = basename, stem or label) first, then a crit-prs line that says MAIN RED, starts
    with the PR number and has a word of 12+ characters inside the file's stem (or equal to the label); else ''."""
    b_ = os.path.basename(fname.split(' (', 1)[0]); stem = re.sub(r'(_test\.dart|\.rs)$', '', b_)
    for k in (b_, stem, lab[2:], lab):
        if k in cures: return '#' + cures[k]
    for l in crit:
        m = re.match(r'\s*([0-9]{4,})\b', l)
        if not m or 'MAIN RED' not in l: continue
        if any(w in stem or w == lab[2:] for w in re.findall(r'[A-Za-z0-9_-]{12,}', l[m.end():])): return '#' + m.group(1)
    return ''

def redline_load():
    """The tip-check index, the cures map and the crit lines, read once per process (local files only)."""
    if 'idx' not in _REDLINE_MEMO:
        rows = []
        try:
            with open(REDLINE_TC, errors='replace') as fh:
                for l in fh:
                    try: rows.append(json.loads(l))
                    except ValueError: pass
        except OSError: pass
        cures = {}
        try:
            for l in open(REDLINE_CURES, errors='replace'):
                if l.strip() and not l.lstrip().startswith('#') and '\t' in l:
                    k, v = l.rstrip('\n').split('\t')[:2]; v = v.strip().lstrip('#')
                    if k.strip() and v.isdigit(): cures.setdefault(k.strip(), v)
        except OSError: pass
        try: crit = [l.rstrip('\n') for l in open(REDLINE_CRIT, errors='replace')]
        except OSError: crit = []
        _REDLINE_MEMO['idx'] = (redline_main_index(rows), cures, crit)
    return _REDLINE_MEMO['idx']

def redline_text(w, logs, idx, cures, crit):
    """Pure. The RED-FILES line (without indent) for one reason w, or None when w is not a plain red R: reason."""
    m = REDLINE_R_RE.fullmatch(w)
    if not m: return None
    lab, f = m.group(1), m.group(3)
    v = (logs or {}).get(f)
    if v is None: return f'RED-FILES {lab}: row log {f} is not in this round\'s collect'
    fs = redline_files((v.get('rfl') or {}).get(lab), (v.get('fi') or {}).get(lab))
    if not fs: return f'RED-FILES {lab}: no test file named in the row log (build, gate or crash step)'
    tip8, cls, since = idx
    parts = []
    for x in fs[:6]:
        s_ = redline_main_match(x, lab, since) if cls == 'RED' else None
        if s_:
            c_ = redline_cure(x, lab, cures, crit)
            x += f' (red on main since {s_}' + (f', cure {c_}' if c_ else '') + ')'
        parts.append(x)
    more = f' (+{len(fs) - 6} more)' if len(fs) > 6 else ''
    at = f' [main verdict {cls} at {tip8}]' if tip8 else ' [no main tip-check verdict read]'
    return f'RED-FILES {lab}: ' + '; '.join(parts) + more + at

def redline_line(w):
    try:
        idx, cures, crit = redline_load()
        return redline_text(w, REDLINE_LOGS, idx, cures, crit) or ''
    except Exception as e_:
        return f'RED-FILES not shown: {type(e_).__name__}: {str(e_)[:100]}'

LKCREDIT_RE = re.compile(r'LOCKFILE-PROOF: (tools/[^/ ]+)/Cargo\.lock \(only Cargo\.lock changed\): (T:\S+ \([^() ]+\)) DENY-OK, (T:\S+ \([^() ]+\)) cargo --locked build green')

def lkcredit_lines(notes):
    """Pure, PRINT ONLY (XO 24 Dec): one line per tool credited by the LKTOOL lock-file proof, so the 4-note cut in emit cannot hide it."""
    return [f'LKTOOL-CREDIT {m.group(1)} {m.group(2)} + {m.group(3)}' for m in map(LKCREDIT_RE.fullmatch, map(str, notes or [])) if m]

def emit(p, r):
        print(f"#{p} {r.get('head','')[:8]} base={r.get('base','')} {r['verdict']}" + (' SIGNED' if r.get('signed') else '') + (' QUEUED' if r.get('queued') else '') + (' NOT-QUEUED: ' + r['not_queued'] if r.get('not_queued') else '') + (' HOLD: ' + r['hold'] if r.get('hold') else '') + (' ' + r['withdrawn'] if r.get('withdrawn') else '') + (' SKIPPED-' + r['skipped'] if r.get('skipped') else ''))
        rest_ = r['why'][8:]   # L9 12 Dec (observer, L6 acgate finding): launch-missing reads these lines; the 8-line cut is for people only
        for w in [x for x in rest_ if x.startswith('R: still running')]: print('   ' + w[:220])   # before any G: line, so a busy head is never launched past
        for w in r['why'][:8]: print('   ' + w[:220])
        for w in [x for x in rest_ if FG_G_RE.fullmatch(x)]: print('   ' + w[:220])   # every missing gated label, not only the first 8 reasons'
        for w in r.get('ignored', [])[:4]: print('   ' + w[:220])
        for w in lkcredit_lines(r.get('ignored', [])): print('   ' + w[:220])
        for i_, w in enumerate(r['why'][:8], 1):   # r37 item 5 (L6 #85888): the rest of a reason the 220-char cut hides
            for k_ in range(220, min(len(w), 4000), 400): print(f'   (cont. reason {i_}) ' + w[k_:k_ + 400])
        for x in r.get('fgmissing', []): print(f"   FEATURE-GATE-MISSING {p} {r.get('head', '')} {x['pkg']}[{','.join(x['features'])}] {x['tests']}")
        for w in r.get('why', []):   # L6 24 Dec RED-FILES: INFO ONLY; reads REDLINE_LOGS and local files, never ssh, never decides
            if REDLINE_R_RE.fullmatch(w): print('   ' + redline_line(w)[:600])
        sys.stdout.flush()


# ── TEST-SCOPE-B phase 1 (L9 7 Dec): would this head be signed if its one whole-crate run were left out? INERT: read only by
# rr/wholecrate-due.py (-54), never by main() or the timer. One definition of "ready": the signer's own reasons at this head.
WHOLECRATE_CLASS = 'W: waiting only for the whole-crate run'   # the stable reason class (TEST-SCOPE-B section 6)
WC_GATE = 'scripts/check-tests-lane.sh'
_WC_ARM_NOTRUN = re.compile(r'A: arm bad scripts/check-tests-lane\.sh rc=NOT-RUN( |$)')   # uncovered: a covered one is A-COVERED in ignored
_WC_OWN_T = re.compile(r'T: unit backend/crates/[A-Za-z0-9_.-]+: no green step at this head ran a test of it')
_WC_RUNNING = 'R: still running/queued: '
_WC_NO_LOG = 'R: no job log at this head'
# Observer YES 14:12 AEDT 8 Dec (delegated; not the Captain's words), via XO (Path B, #85928): a change to check-tests-lane.sh itself
# owes the scripts-only T line below, and the whole-crate run (a green T:check-tests-lane gate row) is the row that clears it. Waived
# ONLY while needs_whole_crate is set, ONLY this exact line; every other scripts-only line still refuses.
_WC_TL_SCRIPTS_ONLY = ('T: scripts-only PR: scripts/check-tests-lane.sh needs a green gate row T:check-tests-lane at this head '
                       'gate=scripts/check-tests-lane.sh (its self-test or the gate it serves)')
_WC_LOOK = re.compile(r'could not look|cannot read the job logs|cannot compute the gated rows|gh view failed|could not be read', re.I)
_WC_WHOLE_ROW = re.compile(r'^cover[0-9]+gf384-')   # review HIGH-1: only the gf384 cover (one gate: check-tests-lane.sh) is surely a
#   whole-crate row; a lane l<n>tl row can run one named test or other gates, so it counts as running (fail-safe: not due)
_WC_ARM_RED = re.compile(r'A: arm bad \S+ rc=([0-9]+)')
_WC_ONEOFF_TL = ('XO-GO one-off: dropped "R: T:check-tests-lane', 'XO-GO one-off: dropped "A: arm bad scripts/check-tests-lane.sh')
_WC_WRITERS = ('union-status.sh', 'precheck-doclinks.sh')   # review HIGH-3: scripts on main()'s path that write; refused here

def whole_crate_split(res, head40, meta):
    """Pure (fixture: after-cut/wholecrate/test-signer-wcd.sh). res = main()'s --json entry for this PR graded at head40
    (back-test mode), meta = gh's {state, isDraft, headRefOid, baseRefName, mergeable}. Returns the view -54's
    wholecrate-due.py reads (exactly its 9 keys, plus 'class' and 'why'). Requirement (1): needs_whole_crate comes only from the
    arm's uncovered NOT-RUN line for check-tests-lane.sh. When (and only when) that line is present, two reasons the whole-crate
    run itself clears are not counted as other refusals: "T: unit backend/crates/<c>: no green step at this head ran a test of
    it" (the run tests every backend crate) and "R: no job log at this head" (the run is a job log). Everything else refuses."""
    why = list((res or {}).get('why') or [])
    looked = bool(res) and bool(meta) and 'verdict' in res and res.get('head') == head40 \
        and not any(_WC_LOOK.search(w) for w in why)
    needs = [WC_GATE] if any(_WC_ARM_NOTRUN.match(w) for w in why) else []
    running, red, other = [], [], []
    for w in why:
        if w.startswith(_WC_RUNNING):
            running += [x for x in w[len(_WC_RUNNING):].split() if not _WC_WHOLE_ROW.search(x)]
            continue
        if _WC_ARM_NOTRUN.match(w): continue
        if needs and (_WC_OWN_T.fullmatch(w) or w == _WC_NO_LOG or w == _WC_TL_SCRIPTS_ONLY): continue
        if w.startswith('R: ') and w != _WC_NO_LOG: red.append(w)   # a newest-red row, a stopped row, a vacuous row: red
        other.append(w)
    armred = [w for w in why if (lambda m_: m_ and m_.group(1) != '0')(_WC_ARM_RED.match(w))]
    arm = 'none' if any(w.startswith('A: no arm result') for w in why) else ('red' if armred else 'green')
    m = meta or {}
    # review HIGH-2: the signer's own holds too (meta['hold'] = held()'s reason or rr/HOLD-<p>.txt, set by whole_crate_view)
    held = bool(m) and (m.get('isDraft') is True or m.get('state') != 'OPEN' or m.get('mergeable') == 'CONFLICTING' or bool(m.get('hold')))
    v = dict(looked=bool(looked), head_is_current=bool(m) and m.get('headRefOid') == head40, held=held,
             needs_whole_crate=needs, other_refusals=other, running=running, red=red, arm=arm,
             key=f"{head40}:{m.get('baseRefName', '')}" if m else '')
    v['class'] = WHOLECRATE_CLASS if (needs and not other and not running and not held and arm == 'green' and looked) else ''
    # XO + -54 (7 Dec), record only: the XO-GO one-off notes at this head that dropped the whole-crate requirement (the red tl
    # reason or the arm's tl NOT-RUN). Nothing above reads it: with such a line the signer needs no whole-crate run, needs = [].
    v['oneoff_whole_crate'] = [x for x in (res or {}).get('ignored') or [] if str(x).startswith(_WC_ONEOFF_TL)]
    v['why'] = why + ([f"tl requirement removed by a one-off line: {len(v['oneoff_whole_crate'])}"] if v['oneoff_whole_crate'] else []) \
        + ([f"held: {m['hold']}"] if m.get('hold') else [])
    return v

def _wc_private_sh(real, refused, reused=None, pr=None, head40=None):
    """review HIGH-3: main()'s back-test path fetches into refs/l9s/ (the timer's refs) and runs two scripts that write. For
    this call only: every refs/l9s/ argument goes to the private refs/l9wc/ namespace (consistently, so main()'s own reads see
    its own fetches), a git fetch never writes FETCH_HEAD, and a writer script is refused (noted in `refused` -> looked=False)."""
    def sh_(cmd, inp=None, t=200):
        if isinstance(cmd, (list, tuple)):
            if any(any(w in str(x) for w in _WC_WRITERS) for x in cmd):
                k_ = ' '.join(map(str, cmd)); st_ = _wc_stored(k_, pr, head40, real) if reused is not None else None
                if st_:
                    reused.append(f"{k_[:100]} (round {time.strftime('%H:%M:%SZ', time.gmtime(st_['t']))}, base tip {st_['base_tip'][:8]})")
                    return st_['rc'], st_['out']
                refused.append(k_[:120]); return 1, ''
            cmd = [str(x).replace('refs/l9s/', 'refs/l9wc/') for x in cmd]
            if cmd[:1] == ['git'] and 'fetch' in cmd and '--no-write-fetch-head' not in cmd:
                cmd.insert(cmd.index('fetch') + 1, '--no-write-fetch-head')
        elif isinstance(cmd, str):   # the one shell-string call today (gh | ci-grade.py) reads only; the same rules anyway
            if any(w in cmd for w in _WC_WRITERS) or re.search(r'\bgit\b[^|;&]*\bfetch\b', cmd):
                refused.append(cmd[:120]); return 1, ''
            cmd = cmd.replace('refs/l9s/', 'refs/l9wc/')
        return real(cmd, inp, t)
    return sh_

def whole_crate_view(pr, head40):
    """-54's entry point (rr/wholecrate-due.py): this change graded at head40 by main()'s back-test path (`<PR>:<head40>
    --json`: no receipt, no queue, no cache), then whole_crate_split. Its git fetches go to refs/l9wc/ (never the timer's
    refs/l9s/, never FETCH_HEAD); a script that writes is refused and the answer is a failed look. Any failure: looked=False."""
    import io, contextlib
    global sh
    pr = str(pr)
    if not re.fullmatch(r'[0-9]+', pr) or not re.fullmatch(r'[0-9a-f]{40}', str(head40 or '')):
        return whole_crate_split(None, str(head40), None)
    rc, o = sh(['gh', 'pr', 'view', pr, '-R', REPO, '--json', 'state,isDraft,headRefOid,baseRefName,mergeable,title'])
    try: meta = json.loads(o) if rc == 0 else None
    except ValueError: meta = None
    if meta:   # review HIGH-2: the signer's own holds
        hr = held(pr, meta.get('baseRefName'), meta.get('title'))
        if not hr and os.path.exists(f'{RR}/HOLD-{pr}.txt'): hr = f'rr/HOLD-{pr}.txt is set'
        meta['hold'] = hr or ''
    res, buf, argv, real, refused, reused = None, io.StringIO(), sys.argv, sh, [], []
    if meta:
        try:
            sys.argv = ['autosign-l9', f'{pr}:{head40}', '--json']; sh = _wc_private_sh(real, refused, reused, pr, head40)
            with contextlib.redirect_stdout(buf): main()
        except SystemExit: pass
        except Exception: buf = io.StringIO()
        finally: sys.argv = argv; sh = real
        t = buf.getvalue(); i = t.find('{')
        try: res = json.JSONDecoder().raw_decode(t[i:])[0].get(pr) if i >= 0 else None
        except (ValueError, AttributeError): res = None
        if refused: res = None   # a writer was needed: never answer from a partial grade
    v = whole_crate_split(res, head40, meta)
    if refused and not v.get('looked'):   # observer 11:39 (a): name what could not be read
        v['why'] = list(v.get('why') or []) + ['could not look: a writer was needed: ' + '; '.join(refused[:3])]
    if reused and v.get('looked'):        # observer 11:39 (b): name the reuse
        v['why'] = list(v.get('why') or []) + ['reused from the round (same head, base tip unchanged): ' + '; '.join(reused[:3])]
    return v

# ── The W-list (L9 7 Dec; XO + observer, -54's proposal: the direct due question costs 3-5 GraphQL points a call, too many
# for every held commit on every pass). Written at the end of each timer round from that round's OWN grades:
#   judged = every "<PR> <head40>" this round graded in full, or skipped with a class stored at its last full grade at that
#   head (never an interrupted one, never a skipped one with no stored class); ready = the judged commits whose class is
#   WHOLECRATE_CLASS (looked, head current), each with its key "<head40>:<baseRefName>"; early = the design's second
#   definition (head current, not held, a whole-crate run missing, arm green, nothing red; other rows/refusals allowed).
# The round's batch meta has no 'mergeable' and no signer hold, so ready is a SUPERSET on those two: -54 confirms each listed
# commit with one whole_crate_view call. "judged and not ready" = not due; "not judged" = ask directly (never "not due").
WC_READY_LIVE = '/var/tmp/lane-nine/wholecrate-ready.json'
def wc_ready_default(signer_path):
    """-54 23:57Z + observer 10:58: a staged copy wrote the live path. ONLY the live signer file (/var/tmp/lane-nine/autosign-l9.py)
    defaults to the live list, and only from the timer's --sign --queue round (the one call site, in main()'s sign-and-queue
    block). Any other copy writes only where AUTOSIGN_WC_READY points, and NOWHERE if it is unset."""
    return WC_READY_LIVE if os.path.abspath(signer_path) == '/var/tmp/lane-nine/autosign-l9.py' else None
WC_READY_FILE = os.environ.get('AUTOSIGN_WC_READY') or wc_ready_default(__file__)

def wc_at_grade(r, H, m):
    v = whole_crate_split(r, H, m)
    ok_ = bool(v.get('looked') and v.get('head_is_current') and v.get('key'))
    early = ok_ and not v.get('held') and bool(v.get('needs_whole_crate')) and v.get('arm') == 'green' and not v.get('red')
    return dict(H=H, w=bool(ok_ and v.get('class') == WHOLECRATE_CLASS), early=bool(early), key=v.get('key') or '')

def queue_tail(p, m, H, r, why, queue, qf, stop):
    """The queue conditions after a verdict (moved here unchanged from the round, SIGNED-SKIP .44, so the full grade and the
    SIGNED-UNCHANGED skip read the same ones): a STOPPED head, held(), mergeability, then the queue with its hold check."""
    stopped = any(f' {p} {H} ' in l for f in ('automerge-stopped.txt', 'automerge-stopped-int.txt') if os.path.exists(RR + '/' + f) for l in open(RR + '/' + f))
    if not why and queue and stopped: r['not_queued'] = 'a runner STOPPED this head (rr/automerge-stopped*.txt): a human re-queues it'   # review HIGH 2
    hd = held(p, m['baseRefName'], m.get('title'))
    if not why and queue and hd: r['not_queued'] = hd; stopped = True   # XO sequencing ruling: signed, never queued
    if queue and hd and withdraw(RR + '/' + qf, p, H): r['withdrawn'] = 'WITHDRAWN (' + hd + ')'
    if not why and queue and not stopped and not stop and m['baseRefName'] in QUEUES:   # LANDING-38-SIGNER: never queue a CONFLICTING head
        mr_, mn_ = mergeable_refusal(p, m, H, sh)
        if mn_: r['mergeable_note'] = mn_
        if mr_:
            r['not_queued'] = mr_; stopped = True
            if mr_.startswith('M: GitHub says CONFLICTING') or 'conflicts in' in mr_:
                if withdraw(RR + '/' + qf, p, H): r['withdrawn'] = 'WITHDRAWN (' + mr_ + ')'
    if not why and queue and not stopped and not stop and m['baseRefName'] in QUEUES:   # MIGQ (.48): never queue a known-bad stamp
        mo_ = migration_order_refusal(p, m, H, sh)
        if mo_:
            r['not_queued'] = mo_; stopped = True
            if withdraw(RR + '/' + qf, p, H): r['withdrawn'] = 'WITHDRAWN (' + mo_ + ')'
    if not why and queue and not stopped and not stop and m['baseRefName'] == TARGET:   # .69 SYNC1: never queue an int PR that breaks the sync
        s1_ = sync1_refusal(p, H, sh)
        if s1_:
            r['not_queued'] = s1_; stopped = True
            if sync1_is_conflict(s1_):   # .72: only a named conflict is a lasting by-name hold
                n1_ = sync1_hold(p, H, s1_, sh)
                if n1_: r['hold'] = '; '.join(n1_)
            if withdraw(RR + '/' + qf, p, H): r['withdrawn'] = 'WITHDRAWN (' + s1_ + ')'
    if not why and queue and not stopped and m['baseRefName'] in QUEUES:
        q = RR + '/' + QUEUES[m['baseRefName']]; line = f"{p} {H} {m['baseRefName']}"
        try: rtxt = open(os.path.join(OK, H)).read()
        except OSError: rtxt = None
        NO_UNION[str(p)] = no_union_change(G, f'refs/l9s/base-{p}', H, rtxt) if rtxt is not None else None
        okq, note = queue_with_hold(q, line, p, sh)
        if okq: r['queued'] = True
        if note: r['not_queued' if not okq else 'hold'] = note

def signed_cache_store(cache, p, sig, H, now, r, m):
    """SIGNED-SKIP (.44): remember a SIGN that could not be queued (CONFLICTING, HELD, STOPPED), keyed by the skip signature taken
    after its receipt was written. Never raises: on any error the entry is dropped and the next round grades in full."""
    try:
        e = dict(sig=sig, why=[], t=now, H=H, kind='SIGNED', gates=[])
        try: e['wc'] = wc_at_grade(r, H, m)
        except Exception: pass
        cache[str(p)] = e
    except Exception:
        cache.pop(str(p), None)

def wc_cache_store(cache, p, r, H, m):
    try:
        c = cache.get(str(p))
        if c is not None: c['wc'] = wc_at_grade(r, H, m)
    except Exception:
        try: cache.get(str(p), {}).pop('wc', None)
        except Exception: pass

def wc_ready_doc(res, meta, n_prs, timed_out, t_collect, now=None, cache=None):
    judged, ready, early = [], {}, {}
    for p in sorted(res, key=lambda x: int(x) if str(x).isdigit() else 0):
        r = res[p]
        H = str((r or {}).get('head', ''))
        if not r or r.get('interrupted') or not re.fullmatch(r'[0-9a-f]{40}', H): continue
        m = (meta or {}).get(p)
        if r.get('skipped') in ('UNCHANGED', 'SIGNED-UNCHANGED'):   # observer: the class stored at its last FULL grade at this head, never recomputed
            c = (cache or {}).get(str(p)) or {}
            wc = c.get('wc') if isinstance(c.get('wc'), dict) and c.get('H') == H and c['wc'].get('H') == H else None
            if wc is None: continue           # no stored class: not judged (-54 asks directly)
        elif r.get('skipped'):                # HOLD-OLD: held by rr/HOLD-<PR>.txt: judged, never ready or early
            wc = dict(w=False, early=False, key='')
        elif not m: wc = dict(w=False, early=False, key='')
        else: wc = wc_at_grade(r, H, m)
        judged.append(f'{p} {H}')
        if wc.get('w') and wc.get('key'): ready[f'{p} {H}'] = wc['key']
        if wc.get('early') and wc.get('key'): early[f'{p} {H}'] = wc['key']
    try: me = hashlib.sha256(open(os.path.abspath(__file__), 'rb').read()).hexdigest()[:16]
    except OSError: me = ''
    return dict(t=int(now if now is not None else time.time()), t_collect=int(t_collect or 0), signer=me,
                complete=bool(not timed_out and len(judged) == n_prs), n_prs=int(n_prs), judged=judged, ready=ready, early=early)

def wc_ready_write(res, meta, n_prs, timed_out, t_collect, path=None, quiet=False, cache=None):
    path = path or WC_READY_FILE
    if not path: return None   # not the live signer and AUTOSIGN_WC_READY unset: write nothing
    doc = wc_ready_doc(res, meta, n_prs, timed_out, t_collect, cache=cache)
    tmp = path + '.new'
    with open(tmp, 'w') as fh: json.dump(doc, fh, indent=1)
    os.replace(tmp, path)
    if not quiet: print(f"WC-READY ready={len(doc['ready'])} early={len(doc['early'])} judged={len(doc['judged'])} of {n_prs} complete={doc['complete']}", flush=True)
    return doc

# ── The writer helpers' results, for whole_crate_view (observer 11:39 AEDT 7 Dec (delegated; not the Captain's words), via XO;
# -54's shape). The timer round records each precheck-doclinks.sh / union-status.sh call it makes, keyed by the exact command,
# with the PR, its head (refs/l9s/pr<p>) and the base tip it saw (refs/l9s/base-<p>). The view reuses one only for the same PR
# and head while ITS OWN fresh fetch of the base (refs/l9wc/base-<p>) is the same commit. Nothing in main()'s verdicts reads it.
WC_HELPERS_LIVE = '/var/tmp/lane-nine/wc-helpers.json'
def wc_helpers_default(signer_path):
    return WC_HELPERS_LIVE if os.path.abspath(signer_path) == '/var/tmp/lane-nine/autosign-l9.py' else None
WC_HELPERS_FILE = os.environ.get('AUTOSIGN_WC_HELPERS') or wc_helpers_default(__file__)
_WC_REC = {}; _WC_CUR = {'p': None}
_WC_BASE_FETCH = re.compile(r':refs/l9s/base-([0-9]+)$')

def wc_helpers_begin():
    """Wrap sh() for this round: pass every call through unchanged; after a writer-helper call, record its result. Never raises."""
    global sh
    try:
        real = sh
        if getattr(real, '_wc_rec', False): return
        def rec(cmd, inp=None, t=200):
            if isinstance(cmd, (list, tuple)) and cmd[:1] == ['git'] and 'fetch' in cmd:
                for x in cmd:
                    m_ = _WC_BASE_FETCH.search(str(x))
                    if m_: _WC_CUR['p'] = m_.group(1)
            rc, out = real(cmd, inp, t)
            try:
                k = ' '.join(map(str, cmd)) if isinstance(cmd, (list, tuple)) else None
                p = _WC_CUR['p']
                if k and p and any(w in k for w in _WC_WRITERS):
                    _, bt = real(['git', '-C', G, 'rev-parse', '--verify', '-q', f'refs/l9s/base-{p}^{{commit}}'])
                    _, hd = real(['git', '-C', G, 'rev-parse', '--verify', '-q', f'refs/l9s/pr{p}^{{commit}}'])
                    bt, hd = bt.strip(), hd.strip()
                    # observer 12:43 (c): a command that names its own change (doc-links "<p>:<head>", union "UNION_FOR=<p>") is
                    # recorded only when that is the change whose base was fetched last, at that head; else it is not recorded.
                    pm_ = re.search(r'(?:^| )([0-9]+):([0-9a-f]{40})(?: |$)', k); um_ = re.search(r'\bUNION_FOR=([0-9]+)\b', k)
                    named_ok = not ((pm_ and (pm_.group(1) != p or pm_.group(2) != hd)) or (um_ and um_.group(1) != p))
                    if named_ok and re.fullmatch(r'[0-9a-f]{40}', bt) and re.fullmatch(r'[0-9a-f]{40}', hd):
                        _WC_REC[k] = dict(p=p, head=hd, base_tip=bt, rc=rc, out=out, t=int(time.time()))
            except Exception: pass
            return rc, out
        rec._wc_rec = True
        sh = rec
    except Exception: pass

def wc_helpers_save(path=None, now=None):
    path = path or WC_HELPERS_FILE
    if not path: return None   # not the live signer and AUTOSIGN_WC_HELPERS unset: write nothing
    now = now if now is not None else time.time()
    try: old = json.load(open(path))
    except (OSError, ValueError): old = {}
    keep = {k: v for k, v in (old.items() if isinstance(old, dict) else []) if isinstance(v, dict) and 0 <= now - v.get('t', 0) < 86400}
    keep.update(_WC_REC)
    tmp = path + '.new'
    with open(tmp, 'w') as fh: json.dump(keep, fh)
    os.replace(tmp, path)
    return len(_WC_REC)

def _wc_stored(cmd_key, pr, head40, real):
    """The round's stored result for this exact writer command, only for the same PR and head, and only while the view's own
    fresh base fetch (refs/l9wc/base-<pr>) is the commit the round saw. Anything else: None (the caller refuses, as before)."""
    try:
        if not WC_HELPERS_FILE or not pr or not head40: return None
        st = json.load(open(WC_HELPERS_FILE)).get(cmd_key)
        if not isinstance(st, dict) or str(st.get('p')) != str(pr) or st.get('head') != head40: return None
        if not (0 <= time.time() - float(st.get('t', 0)) < 86400): return None   # review HIGH-1: never older than the store's prune age
        _, bt = real(['git', '-C', G, 'rev-parse', '--verify', '-q', f'refs/l9wc/base-{pr}^{{commit}}'])
        if not (bt.strip() and bt.strip() == st.get('base_tip')): return None
        if 'precheck-doclinks.sh' in cmd_key:
            # review HIGH-1: doc-links grades against origin/main (it fetches main itself), not the PR's base: reuse only while
            # main's tip NOW (a read-only ls-remote) is the main the stored result names ("DOCLINKS main <m8> broken=N").
            m_ = re.search(r'^DOCLINKS main ([0-9a-f]{8}) broken=[0-9]+$', str(st.get('out', '')), re.M)
            rc_, lr = real(['git', '-C', G, 'ls-remote', 'origin', 'refs/heads/main'])
            now_main = (lr.split() or [''])[0] if rc_ == 0 else ''
            if not m_ or not re.fullmatch(r'[0-9a-f]{40}', now_main) or now_main[:8] != m_.group(1): return None
        return st
    except Exception: return None

if __name__ == '__main__':
    main()

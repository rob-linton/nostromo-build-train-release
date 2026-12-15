#!/usr/bin/env bash
# The scheduled full runs, on node_d buildnode_a, as a warm loop (the Captain, 15 Dec 2026 ~00:50Z):
#   1. clone main  2. build and test it  3. git pull, back to 2; main and int alternate, two kept clones.
# Each pass runs the whole test suite (check-tests-lane.sh --all) and the full sample_project-api suite (nextest),
# writes one result file per pass, and skips a branch whose tip has not moved since its last finished pass.
# Runs on buildnode_a as builder from ~/fsched; the fleet box's fsched-sync.sh keeps it running and copies the results.
set -u
R=$HOME/fsched
APIF="s3,azure,iceberg,s3-api,datalake-engine,block_compression_zstd,test-license-injection,dev-mock-storage,monoio-storage,provenance-topology,test-hooks,e2e-test-aids,test-harness"
# $HOME/opt/bin: promtool 2.53.2 and redis-sentinel (-> redis-server), worker_b parity (XO via L6, 16 Dec 2026)
export PATH="$HOME/opt/bin:$HOME/.cargo/bin:$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH" SAMPLECI_AGENT_TEST_NODE="$HOME/opt/node-v24.22.3/bin/node"
export APIF
export CARGO_BUILD_JOBS=${FSCHED_JOBS:-10} CARGO_INCREMENTAL=0
# The Captain, 15 Dec 2026: the test programs need no debug info, and are kept built between passes so only the ones
# whose code changed recompile. No debug info and no symbols (737 MB a program measured -> about 382 MB), and the
# whole step keeps its binaries (CHECK_TESTS_LANE_BATCH=0, built once, never deleted) while the disk has room.
export CARGO_PROFILE_DEV_DEBUG=false CARGO_PROFILE_DEV_STRIP=symbols CARGO_PROFILE_TEST_DEBUG=false CARGO_PROFILE_TEST_STRIP=symbols
# Parts of the scheduled set not run by this loop (report-only uploads and the inventory, which read the fleet box) (each is written NOT-RUN in every result file until it joins):
# the CodeQL upload and the coverage inventory run on the fleet box after the pass (fsched-post.sh), not here
NOTYET=""
mkdir -p "$R/res" "$R/logs"
ME=$(md5sum "$R/sched-loop.sh" | cut -c1-32)
exec 9>"$R/loop.lock"; flock -n 9 || { echo "another loop holds $R/loop.lock"; exit 0; }

counts() { # tests-run and failed from one log: nextest's Summary line, else the sum of cargo's "test result" lines
  local s; s=$(grep -aE '^ *Summary \[' "$1" | tail -n 1)
  if [ -n "$s" ]; then echo "$s" | awk '{for(i=1;i<=NF;i++){if($(i+1)=="tests"&&$(i+2)=="run:")r=$i; if($(i+1)~/^failed/)f=$i}} END{print r+0, f+0}'
  elif grep -qaE '^test result:' "$1"; then grep -aE '^test result:' "$1" | awk '{for(i=1;i<=NF;i++){if($(i+1)~/^passed/)p+=$i; if($(i+1)~/^failed/)f+=$i}} END{print p+f+0, f+0}'
  else grep -aoE '^[0-9:]+ \+[0-9]+( ~[0-9]+)?( -[0-9]+)?:' "$1" | tail -n 1 | sed -E 's/^[0-9:]+ \+([0-9]+)( ~[0-9]+)?( -([0-9]+))?:/\1 \4/' | awk '{print $1+$2+0, $2+0}' | grep . || echo "0 0"; fi
}

# The API test fold (tests/fold/README.md): sample_project-api's tests/*.rs are no longer one binary each. Each
# `cargo test ... -p sample_project-api ... --test <file>` step is rewritten, at this pass's own commit, by the product's
# converter (scripts/api-test-fold.py args) into one command per fold program; the step fails if any of them fails.
# A step the converter refuses, or one with shell syntax in its arguments, is left as it is.
fold_steps() {
  APIF="$APIF" FOLD="$R/$b/scripts/api-test-fold.py" ROOT="$R/$b" python3 -I -c '
import os, re, shlex, subprocess, sys
for line in sys.stdin:
    line = line.rstrip("\n")
    lab, _, cmd = line.partition("|")
    m = re.match(r"^(.*?\bcargo test) (.*)$", cmd)
    if not m or "-p sample_project-api" not in cmd or not re.search(r"--test \w", cmd) or re.search(r"[|;<>`]|\$\(", m.group(2)):
        print(line); continue
    args = m.group(2).replace("$APIF", os.environ["APIF"])
    r = subprocess.run([sys.executable, "-I", os.environ["FOLD"], "--root", os.environ["ROOT"], "args", args], capture_output=True, text=True)
    outs = [o for o in r.stdout.splitlines() if o.strip()]
    if r.returncode or not outs:
        print(line); continue
    print(lab + "|rc=0; " + " ".join("%s %s || rc=1;" % (m.group(1), o) for o in outs) + " exit $rc")
'
}

# main's API tests every 4 h (api-tick.sh, the Captain 13 Dec; observer 16 Dec): checked at every step boundary and when
# idle; a tick runs only after a mark has passed and only when main's tip has no green API run on buildnode_a yet
tick() { [ ! -e "$R/NO-TICK" ] && [ -f "$R/api-tick.sh" ] && bash "$R/api-tick.sh" "${1:-}" < /dev/null 9>&- ; return 0; }  # $1: the pass in hand

step() { # name, log, command...: run one step, append its line to the result file
  local n=$1 log=$2 t0 rc c; shift 2; tick "$b"; t0=$(date +%s)
  # per-step memory, measured for the 2-wide trial (observer 16 Dec): MemAvailable at the start and its minimum, swap
  # used at most, sampled every 5 s, one line per step in steps-mem.tsv beside the step logs (the result file is unchanged)
  ( a0=$(awk '/^MemAvailable/{print $2}' /proc/meminfo); mn=$a0; sw=0
    while :; do a=$(awk '/^MemAvailable/{print $2}' /proc/meminfo); [ "$a" -lt "$mn" ] && mn=$a
      u=$(awk '/^SwapTotal/{t=$2} /^SwapFree/{f=$2} END{print t-f}' /proc/meminfo); [ "$u" -gt "$sw" ] && sw=$u
      printf '%s\t%s\t%s\t%s\t%s\n' "$n" "$t0" "$a0" "$mn" "$sw" > "$L/.mem-cur"; sleep 5; done ) 9>&- & local mp=$!
  ( cd "$R/$b/backend" && nice -n 10 timeout ${FSCHED_STEP_TIMEOUT:-14400} "$@" ) > "$log" 2>&1 9>&-; rc=$?
  kill $mp 2>/dev/null; wait $mp 2>/dev/null; [ -f "$L/.mem-cur" ] && printf '%s\t%s\n' "$(cat "$L/.mem-cur")" "$(date +%s)" >> "$L/steps-mem.tsv"
  c=$(counts "$log"); ran=$(( ran + ${c% *} )); printf '%s\tT:%s\t%s\t%s\t%s\t%ss\n' "$rc" "$n" "${c% *}" "${c#* }" "$log" "$(( $(date +%s)-t0 ))" >> "$res.part"
  [ "$rc" = 0 ] || prc=1
}

while :; do
  # ~/fsched/NO-NEW-PASS (first used 16 Dec 2026, observer: node_d's disk pool nearly full): no new pass while it
  # exists; a pass in hand is not touched. Ticks have their own switch, ~/fsched/NO-TICK (observer: ticks resume at 120 GiB
  # of pool, whole passes at 200). The heartbeat keeps the sync's page quiet. Remove the file to go on.
  if [ -e "$R/NO-NEW-PASS" ]; then
    [ -n "${held:-}" ] || echo "$(date -u +%FT%TZ) HELD no new pass: $(head -c 200 "$R/NO-NEW-PASS")" >> "$R/loop.log"
    held=1; touch "$R/heartbeat"; tick ""; sleep "${FSCHED_HOLD_SLEEP:-60}" 9>&-; continue
  fi
  [ -z "${held:-}" ] || { held=; echo "$(date -u +%FT%TZ) HOLD-ENDED" >> "$R/loop.log"; }
  did=0
  # main and int ALTERNATE (the Captain, 15 Dec 00:37Z), also across a restart: ~/fsched/next names the branch to run first,
  # and each pass that starts names the other one. Before this, every restart began with main, so int never ran.
  order="main int"; [ "$(cat "$R/next" 2>/dev/null)" = int ] && order="int main"
  for b in $order; do
    [ -e "$R/NO-NEW-PASS" ] && break
    br=main; [ $b = int ] && br=integration/ExampleOrg-agents
    cd "$R/$b" || continue
    git fetch -q origin "$br" && git checkout -q --detach FETCH_HEAD || { echo "$(date -u +%FT%TZ) $b fetch failed" >> "$R/loop.log"; continue; }
    sha=$(git rev-parse HEAD); s8=${sha:0:8}
    [ "$(cat "$R/last-$b" 2>/dev/null)" = "$sha" ] && continue
    did=1; prc=0; ran=0; res="$R/res/fsched-$b-$s8.res"; L="$R/logs/$b-$s8"; mkdir -p "$L"; : > "$res.part"
    # a Postgres setting changed for the loop (e.g. max_connections) takes effect between passes, never mid-test, and only
    # with the switch file ~/fsched/PG-RESTART-OK (sudo on buildnode_a, this command only: the Captain's node_d grant, observer read 15 Dec 03:3xZ)
    if [ -e "$R/PG-RESTART-OK" ] && [ "$(psql -h localhost -d postgres -Atc "select count(*) from pg_settings where pending_restart" 2>/dev/null)" != 0 ]; then
      sudo -n systemctl restart postgresql; sleep 5
      echo "$(date -u +%FT%TZ) PG-RESTARTED unit=$(systemctl is-active postgresql) max_connections=$(psql -h localhost -d postgres -Atc 'show max_connections' 2>&1)" >> "$R/loop.log"; fi
    # never run a pass against a dead database: log it (fsched-sync prints the log's tail to its journal) and wait
    if ! pg_isready -q -t 30 -h localhost; then echo "$(date -u +%FT%TZ) PG-DOWN: pass of $b $s8 not started" >> "$R/loop.log"; sleep 300 9>&-; continue; fi
    # the isolated runner's slot databases (sample_project_ci_sN) left by a killed pass make the next pass fail "already exists":
    # drop ours before each pass (buildnode_a's PostgreSQL serves only this loop, and the loop lock means no pass of ours is running)
    for d in $(psql -h localhost -d postgres -Atc "select datname from pg_database where datname ~ '^sample_project_ci_s[0-9]+$'" 2>/dev/null); do
      psql -h localhost -d postgres -qc "drop database if exists \"$d\" with (force)" >/dev/null 2>&1; done
    [ $b = main ] && echo int > "$R/next" || echo main > "$R/next"
    echo "$(date -u +%FT%TZ) START $b $sha disk=$(df --output=avail -BG / | tail -n 1 | tr -dc 0-9)G" >> "$R/loop.log"
    # S19.7 (XO and observer 15 Dec 2026): once the pass's commit has #86842 (the lane's kmip_interop_env), the KMIP
    # test server runs for the pass, as builder on loopback (scripts/kmip-test-server/start.sh), and the whole step
    # requires it, as the pre-cut row does. Stopped at the end of the pass.
    kmip=0; unset CHECK_TESTS_LANE_KMIP
    if grep -q 'kmip_interop_env' "$R/$b/scripts/check-tests-lane.sh" 2>/dev/null; then
      kmip=1; export CHECK_TESTS_LANE_KMIP=require
      # the package is fetched once at host bring-up (`start.sh fetch`; start never downloads, observer ruling 15 Dec)
      ( cd "$R/$b" && timeout 900 bash scripts/kmip-test-server/start.sh start ) > "$L/kmip-start.log" 2>&1 9>&-; krc=$?
      echo "$(date -u +%FT%TZ) KMIP start rc=$krc $(grep -oE 'KMIP-TEST-SERVER OK.*|COULD-NOT-LOOK.*' "$L/kmip-start.log" | tail -n 1 | cut -c1-140)" >> "$R/loop.log"
    fi
    # keep the test binaries only while over 400G is free, else build-run-delete in batches of 25 (the lane's default).
    # Was 150G: keeping them adds ~100G, and node_d's disk pool (shared with every VM there) had 58 GiB left on 15 Dec
    # 23:56Z (L8), less than buildnode_a's own free space; keeping them saved only ~4.5 min a whole step (A171's numbers)
    if [ "$(df --output=avail -BG / | tail -n 1 | tr -dc 0-9)" -gt 400 ]; then export CHECK_TESTS_LANE_BATCH=0; else export CHECK_TESTS_LANE_BATCH=25; fi
    echo "$(date -u +%FT%TZ) WHOLE keep-binaries batch=$CHECK_TESTS_LANE_BATCH free=$(df --output=avail -BG / | tail -n 1 | tr -dc 0-9)G" >> "$R/loop.log"
    step whole "$L/whole.log" bash ../scripts/check-tests-lane.sh --all
    # a green whole step on main counts as main's API run at this sha (api-tick.sh skips it)
    [ $b = main ] && [ "$(tail -n 1 "$res.part" | cut -f1)" = 0 ] && [ "$(tail -n 1 "$res.part" | cut -f3)" -gt 0 ] && echo "$sha" > "$R/api-green"
    # T:api-full removed (15 Dec 2026): T:whole already runs every sample_project-api test program with the same 13 API
    # features (ci_api_features), so api-full ran the API suite a second time each pass (~1.5 h and ~2 set-aside DBs a second).
    mkdir -p "$HOME/review_lane/raw" "$HOME/review_lane/keep"
    [ -x "$R/$b/dist/lakekeeper-bin-native" ] && export LAKEKEEPER_BIN="$R/$b/dist/lakekeeper-bin-native"
    # the rest of the scheduled set, one T:<label>|<command> per line: steps.txt, then lint generated at this sha, then buildcheck
    { grep '^T:' "$R/steps.txt"
      for k in backend tools; do python3 -I "$R/gen-lint-steps.py" "$R/$b" "$sha" $k 2>/dev/null | grep '^T:'; done
      grep '^T:' "$R/buildcheck-steps.txt"; } | fold_steps > "$L/steps.run"
    while IFS= read -r line; do lab=${line%%|*}; lab=${lab#T:}; cmd=${line#*|}; cmd=${cmd//__M8__/$s8}
      step "$lab" "$L/$(echo "$lab" | tr -c 'A-Za-z0-9_.-' _).log" bash -c "$cmd"
    done < "$L/steps.run"
    for f in $NOTYET; do printf 'NOT-RUN\tT:%s\t0\t0\t-\t0s\n' "$f" >> "$res.part"; done
    echo "END $prc $(date -u +%FT%TZ) sha=$sha disk=$(df --output=avail -BG / | tail -n 1 | tr -dc 0-9)G" >> "$res.part"; mv "$res.part" "$res"
    # a pass where no test ran is a harness fault, not a result: leave the tip unmarked and retry after the pause
    [ "$kmip" = 1 ] && ( cd "$R/$b" && timeout 300 bash scripts/kmip-test-server/start.sh stop ) >> "$L/kmip-start.log" 2>&1 9>&-
    if [ "$ran" -gt 0 ]; then echo "$sha" > "$R/last-$b"; else sleep 300 9>&-; fi; echo "$(date -u +%FT%TZ) END $b $s8 rc=$prc ran=$ran" >> "$R/loop.log"
    # a new copy of this script (fsched-sync.sh puts it here) takes over between passes, never mid-build
    [ "$(md5sum "$R/sched-loop.sh" | cut -c1-32)" = "$ME" ] || { echo "$(date -u +%FT%TZ) RELOAD" >> "$R/loop.log"; exec bash "$R/sched-loop.sh"; }
  done
  # an idle loop (no tip moved) touches heartbeat, so the fleet box can tell idle from stalled
  [ $did = 0 ] && [ ! -e "$R/NO-NEW-PASS" ] && { touch "$R/heartbeat"; tick ""; sleep 300 9>&-; }
done

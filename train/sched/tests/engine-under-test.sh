#!/bin/bash
# engine-under-test.sh: does every shell test here judge the engine of the checkout it is run from?
# 8 Dec 2026: five test scripts copied the shim and never said which engine it should run, so from a side branch they
# passed on the INSTALLED engine (/home/reviewer/src/build-train/train/sched/pick.py), not on the candidate. A test
# that passes on the wrong object proves nothing about the change it was run for.
# This runs each script with a python3 first on PATH that records every engine file it is asked to run, and FAILS when
# an engine from outside this checkout was run. A script that cannot run here (a missing reference picker) is reported
# and does not fail this check, provided it ran no outside engine. Read-only; everything in temp folders.
# Run from the INSTALLED checkout the check is vacuous (both are the same file), and says so.
set -u; HERE=$(cd "$(dirname "$0")" && pwd); CO=$(cd "$HERE/../../.." && pwd); INST=/home/reviewer/src/build-train; B=$(mktemp -d); trap 'rm -rf "$B"' EXIT
REAL=$(command -v python3); bad=0
cat > "$B/python3" <<P
#!/bin/bash
for a in "\$@"; do case "\$a" in *pick*.py) echo "\$a" >> "\$ENGINE_LOG";; esac; done
exec "$REAL" "\$@"
P
chmod +x "$B/python3"
[ "$CO" = "$INST" ] && echo "NOTE: run from the installed checkout: an outside engine cannot be told apart here; run it from the candidate's checkout"
# script and its arguments (timing: 2 calls instead of 50)
LIST=("place-e2e.sh" "floor-e2e.sh" "head-e2e.sh" "caphead-e2e.sh" "next-e2e.sh" "avoidd-engine.sh" "gap-boundary.sh" "loadweight-ere.sh"
      "timing.sh /var/tmp/lane_six/stage-union0/slotpick.sh.new 2" "callers-test.sh" "handover-test.sh" "lockhold.sh" "shadow-trim.sh")
for item in "${LIST[@]}"; do
  read -r -a A <<< "$item"; sc=${A[0]}; [ -f "$HERE/$sc" ] || continue
  : > "$B/log"
  ( cd "$HERE" && env -u SCHED_V3_ENGINE ENGINE_LOG="$B/log" PATH="$B:$PATH" timeout 600 bash "./$sc" "${A[@]:1}" > "$B/out" 2>&1 ); rc=$?
  n=$(grep -c . "$B/log"); out=$(grep -v -e "^$CO/" -e "^/tmp/" -e "^/var/tmp/tmp" -e "^$HERE/" -e "^/nonexistent/" "$B/log" | sort | uniq -c | tr '\n' ';')
  # an engine under a temp folder is a copy the script made on purpose (a pinned or marked engine): allowed; so is
  # /nonexistent/pick.py, which handover-test.sh names on purpose to prove a missing engine falls back to the bash picker
  if [ -n "$out" ]; then echo "FAIL $sc ran an engine from outside this checkout:$out"; bad=1
  elif [ "$n" = 0 ]; then echo "NOTE $sc ran no engine (exit $rc: $(tail -n 1 "$B/out" | cut -c1-100))"
  else echo "PASS $sc: $n engine run(s), all this checkout's or its own temp copies (exit $rc)"; fi
done
[ $bad = 0 ] && echo "ENGINE-UNDER-TEST: PASS" || echo "ENGINE-UNDER-TEST: FAIL"; exit $bad

#!/bin/bash
# start-half.sh release|debug <40 digits> [--go] [--again]   Starts one half of full-surface on the build machine, in one piece, for 3 January 2027.
# Without --go it only checks and shows. --again: a second start on the SAME commit, once, only when the first row has ended WITHOUT a verdict
# (a fault that is gone; never over a red). The first start's files are first moved aside to "...-first", so nothing is mixed (L9, 30 Dec 2026).
# Any lane on the fleet box may start it; nothing of the optimiser's session is needed.
# release: processors 0-35 and 48-83 (72 of 96; whole cores, thread n is the twin of n+48). debug: 36-47 and 84-95, the packages' share, once they are through.
set -u; D=$(cd "$(dirname "$0")" && pwd); K=${1:-}; C=${2:-}; GO=; AG=; for a in "${@:3}"; do case "$a" in --go) GO=--go ;; --again) AG=1 ;; *) echo "REFUSE: what is $a?"; exit 2 ;; esac; done; R=/home/reviewer/src/sample_project6; L=/tmp/lane_six
case "$K" in release) ST=opJ3; S2=opJ5; F=$D/release-half.sh; CPU=${HALF_CPUS:-0-35,48-83}; N0=30260; T=release-half-whole; O=relhalf; W='RELEASE-HALF-ONLY: PASSED' ;;
  debug) ST=opJ4; S2=opJ6; F=$D/debug-half.sh; CPU=${HALF_CPUS:-36-47,84-95}; N0=30270; T=debug-half-whole; O=dbghalf; W='DEBUG-HALF-ONLY: PASSED' ;;
  *) echo "usage: start-half.sh release|debug <40 digits> [--go]"; exit 2 ;; esac
[[ $C =~ ^[0-9a-f]{40}$ ]] || { echo "REFUSE: 40 digits, please"; exit 2; }
( cd "$D" && sha256sum -c --quiet SHA256SUMS ) || { echo "REFUSE: a file in $D is not the one that was tried"; exit 2; }
git -C $R cat-file -e "$C^{commit}" 2>/dev/null || git -C $R fetch -q --no-write-fetch-head origin "$C" || { echo "REFUSE: no such commit"; exit 2; }
git -C $R fetch -q --no-write-fetch-head origin main:refs/btm/start-half-main 2>/dev/null || git -C $R fetch -q --no-write-fetch-head origin +main:refs/btm/start-half-main
git -C $R merge-base --is-ancestor "$C" refs/btm/start-half-main && echo "on main: yes, $(git -C $R log -1 --format='%cd %s' --date=format-local:'%d %b %H:%M' "$C" | cut -c1-90)" || echo "on main: NO, look twice"
h=${C:0:8}; RR=/var/tmp/example-lane/rr; MV=
# our own mark counts at once; the launcher's record comes some seconds later (a third start slipped through in the trial of 30 Dec)
seen(){ ls $RR/launch/$1-$h-*.json 2>/dev/null | head -1 | grep . || ls $D/started/$1-$h 2>/dev/null; }; first=$(seen $ST); second=$(seen $S2)
if [ -z "$AG" ]; then [ -z "$first" ] || { echo "REFUSE: this half was started on this commit already: $first. After a fault that is gone, and only if it ended without a verdict: --again"; exit 3; }
else
  [ -n "$first" ] || { echo "REFUSE: --again, but there was no first start on this commit"; exit 3; }
  [ -z "$second" ] || { echo "REFUSE: the second start was used already: $second. A third one is a word for the XO"; exit 3; }
  case "$first" in *.json) ;; *) echo "REFUSE: the first row was started a moment ago; look again in a minute"; exit 3 ;; esac
  tag=$(basename "$first" .json); q="f=\$(ls -t ~/review_lane/detached/$tag.log 2>/dev/null | head -1); echo LOOKED; [ -n \"\$f\" ] && echo LOG=yes; echo PROCS=\$(( \$(pgrep -fc 'named/$O-$h[.]sh') + \$(pgrep -fc 'detached/$tag[.]') )); grep -aoE '(RELEASE|DEBUG)-HALF-ONLY: (PASSED|FAILED|NO RESULT)' \"\$f\" | tail -n 1 | sed 's/^/WORD=/'; grep -aq DETACHED-END \"\$f\" && echo END=yes"
  a=$(cd $L && L6CMD="echo $(printf '%s' "$q" | base64 -w0) | base64 -d | timeout 40 bash 2>&1" timeout 60 bash $RR/rcmd-l6.sh l6one20691-66259abc-m </dev/null 2>&1 | grep -E '^(LOOKED|LOG=|PROCS=|WORD=|END=)')
  echo "first row $tag: $(echo $a)"
  case "$a" in *LOOKED*LOG=yes*) ;; *) echo "REFUSE: I could not look at the first row, so I start nothing"; exit 3 ;; esac
  case "$a" in *": PASSED"*|*": FAILED"*) echo "REFUSE: the first row has a verdict; a red is a red"; exit 3 ;; esac
  case "$a" in *PROCS=0*) ;; *) echo "REFUSE: the first row still runs"; exit 3 ;; esac
  ST=$S2; MV="cd \$D; for x in $O-$h $h-$O.out; do [ ! -e \$x ] || mv \$x \$x-first; done; cd - >/dev/null; "
fi
S=$L/s-$ST-$h.txt
N=$N0; while [ -e $L/postcut-rows-$N.sh ]; do N=$((N+1)); done; [ $N -lt $((N0+10)) ] || { echo "REFUSE: no launch number left"; exit 2; }
line="T:$T|( D=\$HOME/review_lane/raw/named; mkdir -p \$D; F=\$D/$O-$h.sh; ${MV}echo $(base64 -w0 "$F") | base64 -d > \$F || exit 2; taskset -c $CPU bash \$F )"
echo "row $ST-$h, number $N, processors $CPU, step $T"; echo "log on the build machine:  ~/review_lane/detached/$ST-$h-<slot>.log ; raw: ~/review_lane/raw/named/$h-$O.out ; one result file a group: ~/review_lane/raw/named/$O-$h/"
echo "does it run:  bash /tmp/lane_six/st.sh $ST-$h-<slot>   (STEPS=0 = still running); the folder above grows group by group"; echo "good end: the last line begins '$W'"
[ "$GO" = --go ] || { bash -n <(printf '%s\n' "${line#*|}") && echo "DRY: nothing started; the step's syntax is right. With --go it starts."; exit 0; }
mkdir -p "$D/started"; ( set -C; date > "$D/started/$ST-$h" ) 2>/dev/null || { echo "REFUSE: somebody is starting it at this moment"; exit 3; }
printf '%s\n' "$line" > "$S"; o=$(cd $L && AGAIN=1 timeout 60 bash "$D/oprow.sh" "$N" "44, $K half of full-surface, whole (3 January)" "$C" "$ST" 2>&1); printf '%s\n' "$o"
case "$o" in *"Running as unit"*) echo "STARTED $ST-$h at $(date +%H:%M:%S)" ;; *) rm -f "$D/started/$ST-$h"; echo "NOT STARTED: read the lines above"; exit 1 ;; esac

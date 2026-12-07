#!/bin/bash
# wcg-15min.sh <wcguard-log-lines-at-flip> <flip-utc-iso> (L6 7 Dec, XO 10:22:47Z): the guard ON 15-min counts from
# rr/gaterow-wcguard.log lines after the flip. TL-NOTDUE drops = ASK verdict=NOT-DUE (mode=on) + NOPR dropped + ASKED-BY-REFUSED.
# PR-MULTI = NOPR whose sha has >=2 open PRs at that head (re-looked now). NOPR on main = sha is an ancestor of origin/main.
set -u; RR=/var/tmp/example-lane/rr; L0=$1; FT=$2; C=/home/reviewer/src/sample_project6
N=$(tail -n +$((L0+1)) $RR/gaterow-wcguard.log)
c() { grep -cE "$1" <<< "$N"; }
echo "WCG lines since flip $FT: $(grep -c . <<< "$N") (to $(date -u +%TZ)); mode=on lines $(c 'mode=on ')"
nd=$(c 'WCG ASK mode=on .*verdict=NOT-DUE'); ef=$(c 'WCG EXEMPT-(FORCE|OVERRIDE|CRALL|MOVED) mode=on ')
# a NOT-DUE ask is a drop only when no EXEMPT line let it through (EXEMPT-FORCE after a NOT-DUE ask launches)
echo "TL-NOTDUE drops: $(( nd - ef < 0 ? $(c 'WCG NOPR mode=on ') + $(c 'WCG ASKED-BY-REFUSED mode=on ') : nd - ef + $(c 'WCG NOPR mode=on ') + $(c 'WCG ASKED-BY-REFUSED mode=on ') ))  (ASK NOT-DUE $nd, of them exempted $ef, NOPR-dropped $(c 'WCG NOPR mode=on '), ASKED-BY-REFUSED $(c 'WCG ASKED-BY-REFUSED mode=on '))"
echo "  DUE asks: $(c 'WCG ASK mode=on .*verdict=DUE')  ASKED-BY: $(c 'WCG ASKED-BY mode=on ')  REPORTED: $(c 'WCG REPORTED mode=on ')"
echo "NOLAUNCH: $(c 'WCG NOLAUNCH ')"
echo "LOOKFAIL-PR: $(c 'WCG LOOKFAIL-PR ')  ASK LOOKFAIL: $(c 'WCG ASK .*verdict=LOOKFAIL')  NOPR: $(c 'WCG NOPR ')"
echo "WC-FALLBACK kind=looks: $(c 'WCG WC-FALLBACK .*kind=looks')  kind=age: $(c 'WCG WC-FALLBACK .*kind=age')"
echo "EXEMPT: CRALL $(c 'WCG EXEMPT-CRALL ') MOVED $(c 'WCG EXEMPT-MOVED ') OVERRIDE $(c 'WCG EXEMPT-OVERRIDE ') FORCE $(c 'WCG EXEMPT-FORCE ')"
m=0; nm=''; while read -r l; do [ -n "$l" ] || continue; h=$(grep -oE 'for [0-9a-f]{40}' <<< "$l" | cut -c5-); [ -n "$h" ] || continue
  k=$(timeout 60 gh pr list -R ExampleOrg/sample_project --state open --search "$h" --json number,headRefOid -q ".[] | select(.headRefOid==\"$h\") | .number" 2>/dev/null </dev/null | grep -cE '^[0-9]+$')
  [ "$k" -ge 2 ] && m=$((m+1)); (cd $C && git merge-base --is-ancestor $h origin/main 2>/dev/null) && nm="$nm ${h:0:8}($(grep -oE 'tag=[^ ]+' <<< "$l"))"
done <<< "$(grep -E 'WCG NOPR ' <<< "$N")"
echo "PR-MULTI: $m  NOPR on a commit of main:${nm:- none}"
echo "Stopgap queued second-launch cancels (CHANGES since flip): $(grep -oE '^(- )?20[0-9]{2}-[0-9]{2}-[0-9]{2}T[0-9:]+Z.*' $RR/CHANGES.md | sed 's/^- //' | awk -v t="$FT" '$1>=t' | grep -iE 'stopgap|second whole-crate' | grep -ciE 'cancel')"
echo "--- refused/dropped/nolaunch lines:"; grep -E 'NOT-DUE|NOLAUNCH|NOPR|REFUSED|FALLBACK|LOOKFAIL' <<< "$N" | grep 'mode=on' | cut -c1-200 | head -n 15

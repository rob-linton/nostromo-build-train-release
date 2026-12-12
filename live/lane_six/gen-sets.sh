#!/bin/bash
# L6 12 Dec (Captain #3/#4 via optimiser: GATES34): the gate row's scripts pass rr/gates34.py filter (GATES34-/GATESC-SCHEDULED; CUT3-KEEP.txt and own-suite edits
# keep them; base = this set's base40); with rr/CLIPPY-AT-CUT the rowsr row reads its .named steps without T:clippy-* lines; with
# GATESC-SCHEDULED the gated line asks gates34.py variants (the signer hook; unknown = kept). Each decision: a stdout line and a
# '# ' line in the launcher. Every switch absent: the launcher is byte-identical to before.
# gen-sets.sh <launcher-no> <p:sha-or-prefix:set:base40>...: L9 rowsets-1937 set -> launcher (named rowsr + gated + gate row with col-4 "-" scripts); refuses on head/remote mismatch or missing gate
N=$1; shift; R=/home/reviewer/src/sample_project6; D=/var/tmp/lane-nine/rowsets-1937; F=/tmp/lane_six/postcut-rows-$N.sh
{ head -n 39 /tmp/lane_six/postcut-rows-2761.sh; echo "D=$D"
for x in "$@"; do IFS=: read p h s b <<<"$x"
 h=$(git -C $R rev-parse --verify -q "$h^{commit}") || h=BAD; r=$(cd $R && gh pr view $p --json headRefOid -q .headRefOid); [ "$r" = "$h" ] || h="BAD-remote-$r"
 re=$(cut -d'|' -f1 $D/$s.gated | sed 's/^T://; s/[][]/\\&/g' | paste -sd'|')
 gs=$(sed 's/^T://' $D/$s.gaterow 2>/dev/null | while read g; do f=$(git -C $R show $h:scripts/local-gates.tsv 2>/dev/null | awk -F'\t' -v g="$g" '($1 ~ ("^scripts/(check-)?" g "\\.sh$") || $1 ~ ("^deploy/" g "\\.sh$")) && $4=="-" {print $1; exit}'); echo "${f:-MISSING-$g}"; done | paste -sd' ')
 g34l=; if [ -n "$gs" ] && { [ -e "${GATES34_SCHEDULED_FILE:-/var/tmp/example-lane/rr/GATES34-SCHEDULED}" ] || [ -e "${GATESC_SCHEDULED_FILE:-/var/tmp/example-lane/rr/GATESC-SCHEDULED}" ]; }; then
   g34o=$(timeout 180 python3 -I "${GATES34_HELPER:-/var/tmp/example-lane/rr/gates34.py}" filter $p $h $b $gs 2>/dev/null </dev/null)
   if grep -q '^TOKENS' <<< "$g34o"; then g34l=$(sed -n 's/^LOG //p' <<< "$g34o"); gs=$(sed -n 's/^TOKENS //p' <<< "$g34o" | tail -n 1); else g34l="GATES34-ERROR #$p: rr/gates34.py gave no answer; gates kept"; fi; fi
 nsrc="\$D/$s.named"; if [ -e "${CLIPPY_AT_CUT_FILE:-/var/tmp/example-lane/rr/CLIPPY-AT-CUT}" ]; then nc=$(grep -c '^T:clippy-' $D/$s.named 2>/dev/null); [ "${nc:-0}" -gt 0 ] && { g34l="${g34l:+$g34l
}CLIPPY-AT-CUT skip $(grep -o '^T:clippy-[^|]*' $D/$s.named | paste -sd' ') #$p"; nsrc="<(grep -v '^T:clippy-' \$D/$s.named)"; }; fi
 if [ -n "$re" ] && [ -e "${GATESC_SCHEDULED_FILE:-/var/tmp/example-lane/rr/GATESC-SCHEDULED}" ]; then g34v=$(timeout 60 python3 -I "${GATES34_HELPER:-/var/tmp/example-lane/rr/gates34.py}" variants $p $h 2>/dev/null </dev/null)
   g34l="${g34l:+$g34l
}$(sed -n 's/^LOG //p' <<< "$g34v")"; grep -qx 'VARIANTS DROP' <<< "$g34v" && re=; fi
 [ -n "$g34l" ] && { echo "$g34l" >&2; sed 's/^/# /' <<< "$g34l"; }
 echo "# #$p $s"; echo "H=$h; B=$b"
 echo "( mapfile -t S < $nsrc; rowsr $p \$H l6nr$p 1 \"\${S[@]}\" </dev/null ) &"
 [ -n "$re" ] && echo "( gated $p \$H \$B '^T:($re)\$' w$p </dev/null ) &"
 [ -n "$gs" ] && echo "( gate $p \$H l6gw$p 1 \"$gs\" </dev/null ) &"
 echo "wait"
done; echo "echo \"$N DONE \$(date -u +%TZ)\""; } > $F
grep -E '^# (GATES34|GATESC|CLIPPY-AT-CUT)' $F; grep -cE 'BAD|MISSING' $F; grep -E '^(H=|\( gate )' $F | cut -c1-200; bash -n $F && echo SYNTAX-OK
# budget check (L6 12 Dec 00:1xZ, after 2793 was OVER-BUDGET-refused): print n vs the OVER-BUDGET-ALLOW max per PR
for x in "$@"; do p=${x%%:*}; n=$(python3 -c "import sqlite3; c=sqlite3.connect('file:/home/reviewer/train-v3/state.db?mode=ro',uri=True); r=c.execute('select launches from change_launches where pr=?',($p,)).fetchone(); print(r[0] if r else 0)"); mx=$(awk -v p=$p '$1==p{m=$2} END{print m+0}' /var/tmp/example-lane/rr/OVER-BUDGET-ALLOW); if [ "$n" -gt 40 ] && [ "$n" -ge "$mx" ]; then echo "BUDGET-STOP #$p n=$n max=$mx: needs an XO line before launch"; else echo "budget #$p n=$n max=$mx ok"; fi; done

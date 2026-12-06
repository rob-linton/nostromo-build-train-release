#!/bin/bash
# mutation-check.sh [scenarios-per-mutant] [seed]: can the differential test fail? Each mutant is a copy of pick.py (in a temp
# dir) with ONE rule changed (a boundary moved by one, a default flipped, a format changed). diff-test.py's scenarios must
# show at least one divergence between the mutant and the engine. The engine stands in for the bash picker on the reference
# side only because it is five times faster; `diff-test.py --seed <seed> --n <n>` on the same seed is what shows that the
# engine and the bash picker agree on those scenarios. A mutant's run stops at its first divergence; MUT_PAR (4) run at a time.
# Exit 0 = every mutant was caught.
set -u; HERE=$(cd "$(dirname "$0")" && pwd); N=${1:-400}; SEED=${2:-77}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0
PAR=${MUT_PAR:-4}; go() { mut "$@" & while [ "$(jobs -rp | wc -l)" -ge "$PAR" ]; do wait -n; done; }
mut() { local name=$1 from=$2 to=$3 f=$T/$1.py   # $4: extra options for the differential (unquoted on purpose: "--trim-age 40")
  echo "$name" >> "$T/names"; python3 -B - "$HERE/../pick.py" "$f" "$from" "$to" <<'PY' || { echo "MUTANT $name: the text to change was not found (update this check)"; return; }
import sys
s = open(sys.argv[1]).read()
if s.count(sys.argv[3]) != 1: sys.exit(1)
open(sys.argv[2], 'w').write(s.replace(sys.argv[3], sys.argv[4]))
PY
  local out; out=$(python3 -B "$HERE/diff-test.py" --n "$N" --seed "$SEED" --ref-engine "$HERE/../pick.py" --engine "$f" --max-diverging 1 --work "$T/w-$name" ${4:-} 2>&1 | tail -n 1)
  case "$out" in *"diverging=0"*) echo "MUTANT $name: NOT CAUGHT ($out)";; *diverging=*) echo "MUTANT $name: caught (${out#DIFF-TEST })"; : > "$T/caught.$name";; *) echo "MUTANT $name: the run broke ($out)";; esac; rm -rf "$T/w-$name"; }
go gap-boundary     "if ti is not None and ti > now - arith(hg):" "if ti is not None and ti >= now - arith(hg):"
go charge-window    "if ti is not None and ti > now - arith(PCHS):" "if ti is not None and ti >= now - arith(PCHS):"
go union-class      "            OCLS = 0
" "            OCLS = 1
"
go heavy-ok-tie     "        if not lightpick and x in HEAVY_OK:
            n += 1" "        if not lightpick and x in HEAVY_OK:
            n += 0"
go hold-not-over    "            if float(L5[h]) > float(LH):
                OVER += ' ' + h" "            if float(L5[h]) >= float(LH):
                OVER += ' ' + h"
go charge-format    "                eff = '%.2f' % (float(L5[h]) + rc * float(PCHG))" "                eff = '%.1f' % (float(L5[h]) + rc * float(PCHG))"
go eff-over-hold    "            over_hold = float(eff) > float(LH)" "            over_hold = float(eff) >= float(LH)"
go recent-pick-90   "    t90 = str(now - 90)" "    t90 = str(now - 120)"
go ageing           "                if over3 and t - awk_num(f[2]) >= awk_num(OAGE):" "                if over3 and t - awk_num(f[2]) > awk_num(OAGE):"
go lower-load-tie   "        if LO and hx in L5 and float(L5[hx]) > float(L5[LO]):
            n += 1" "        if LO and hx in L5 and float(L5[hx]) > float(L5[LO]):
            n += 0"
go floor-boundary   "if h in L5 and float(L5[h]) < float(PFLOOR) and int(PGAPLO) < int(PGAP):" "if h in L5 and float(L5[h]) <= float(PFLOOR) and int(PGAPLO) < int(PGAP):"
go gap-revert       "                    if h in L5 and float(L5[h]) > float(pgr):" "                    if h in L5 and float(L5[h]) >= float(pgr):"
go charge-revert    "                if h in L5 and float(L5[h]) > float(CBKREV):" "                if h in L5 and float(L5[h]) >= float(CBKREV):"
go gap-above        "            if not PGAPCEIL or awk_cmp(L5[h], PGAPCEIL) <= 0:" "            if not PGAPCEIL or awk_cmp(L5[h], PGAPCEIL) < 0:"
go tl-cap           "            if h not in TLC or int(TLC[h]) >= int(TLCAP):" "            if h not in TLC or int(TLC[h]) > int(TLCAP):"
go stale-holder     "        return a is not None and a > int(SM)" "        return a is not None and a >= int(SM)"
go waiter-stale     "                    if sni is None or not sni >= t - arith(OSTALE):" "                    if sni is None or not sni > t - arith(OSTALE):"
go hot-iowait       "awk_num(hn) * awk_num(x10) or awk_cmp(hw, iw) >= 0:" "awk_num(hn) * awk_num(x10) or awk_cmp(hw, iw) > 0:"
go load-weight      "                    lwb = 'worker_a' if a - b > p else ('worker_b' if b - a > p else '')" "                    lwb = 'worker_a' if a - b >= p else ('worker_b' if b - a >= p else '')"
go wait-log         "            if not t - arith(O['LW']) >= int(OWLOG):" "            if not t - arith(O['LW']) > int(OWLOG):"
# a ledger whose last line has no final newline: the engine reads it with this call's own lines on the end (7 Dec)
go led-open-no-merge "        if not text or text.endswith('\\n'):" "        if True:" "--led-open 80"
go led-open-no-revert-line "for e in d.effects if e[0] in ('say', 'revert'))" "for e in d.effects if e[0] in ('say',))" "--led-open 80"
# the age cut (lane 6, 7 Dec): the boundary, the no-epoch line, the backstop, the keep's validation, the octal reading
go trim-age-boundary "        if not _EPOCH2.match(f2) or int(f2) > cutoff:" "        if not _EPOCH2.match(f2) or int(f2) >= cutoff:" "--trim-age 40"
go trim-no-epoch-dropped "        if not _EPOCH2.match(f2) or int(f2) > cutoff:" "        if _EPOCH2.match(f2) and int(f2) > cutoff:" "--trim-age 40"
go trim-backstop    "    return out[-20000:]" "    return out[-20001:]" "--trim-age 40"
go trim-keep-under-window "        lk_ok = li is not None and li >= PWIN" "        lk_ok = li is not None" "--trim-age 40"
go trim-keep-decimal "    d.effects.append(('trim', None if lbad else now - arith(LKEEP)))" "    d.effects.append(('trim', None if lbad else now - int(LKEEP)))" "--trim-age 40"
go trim-bad-keep-cuts "    lbad = len(LKEEP) > 1 and LKEEP[0] == '0' and not re.match(r'[0-7]+\\Z', LKEEP)" "    lbad = False" "--trim-age 40"
go class4-cache-age "inp.now0 - inp.c4[0] <= int(OC4AGE)" "inp.now0 - inp.c4[0] < int(OC4AGE)"
go cold-1000        "        if not (wi is not None and wi >= 1000):" "        if not (wi is not None and wi > 1000):"
go light-empty      "            if q == 0:
                lightempty = True" "            if q <= 1:
                lightempty = True"
go db-default       "    DB = E('SLOTPICK_DB', '1') == '1'" "    DB = E('SLOTPICK_DB', '1') != '0'"
go last-line-read   "        for line in terminated_lines(lk.charge_by_kind):" "        for line in awk_records(lk.charge_by_kind):"
go awk-id-compare   "                if awk_cmp(f[2], me_awk) == 0:
                    rk, mc = str(nr), f[0]" "                if f[2] == OID:
                    rk, mc = str(nr), f[0]"
go hold-word        "                d.out = 'HOLD-FASTPOLL' if (ofast and E('SLOTPICK_FASTPOLL_OK', '0') == '1') else 'HOLD'" "                d.out = 'HOLD-FASTPOLL' if ofast else 'HOLD'"
go pgap-low-bound   "        if pgv and int(pgv) >= int(PGAPLO) and int(pgv) < int(PGAP):" "        if pgv and int(pgv) > int(PGAPLO) and int(pgv) < int(PGAP):"
go charge-default   "            pace_rows.append((f1, f2, ch[k] if k in ch else PCHG))" "            pace_rows.append((f1, f2, ch[k] if k in ch else '0'))"
wait; for n in $(cat "$T/names"); do [ -e "$T/caught.$n" ] || bad=1; done   # the mutants ran in subshells: their verdicts are files
[ $bad = 0 ] && echo "MUTATION-CHECK PASS (every mutant caught)" || echo "MUTATION-CHECK FAIL"; exit $bad

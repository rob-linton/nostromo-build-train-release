#!/bin/bash
# tlname.sh observe '<who gave the minute>' | on '<who>' | off '<why>' | status
# Named rows ask the cap: rr/SCHED-V3-TLNAME (docs/TLNAME-RULE.md). The host counts every running row whose script runs
# check-tests-lane; the picker asks the cap only of a caller whose hint names that script. `observe`: every answer is as
# without the file and each decision by a lane's row named ...tl or l<N>tls<digits> (l3s1tl, l2lktl, l3tls14961) records that it is one and
# which of its hosts are at the cap. `on`: such a row asks the cap like any full test-suite row. `on` only from observe
# and only while the engine decides; `observe` from absent or from on (the undo of on). `off` sets the file aside. The
# file is read by the PINNED engine, which must know the rule. Each change writes one CHANGES line.
set -u; RR=${TLNAME_RR:-/var/tmp/example-lane/rr}; F=$RR/SCHED-V3-TLNAME; E=${TLNAME_ENGINE:-$HOME/train-v3/sched/pick.py}
say() { echo "$(date -u +%TZ) $*"; }; chg() { echo "$(date -u +%FT%TZ) v3 (session -54) $*" >> "$RR/CHANGES.md"; }
cmd=${1:-status}; shift || true
knows() { grep -q "SCHED-V3-TLNAME" "$E" 2>/dev/null && grep -q "def tlname_params" "$E" 2>/dev/null; }
mode() { [ -e "$F" ] && awk '$1 == "mode" && ($2 == "observe" || $2 == "on") { m = $2 } END { print (m == "" ? "observe" : m) }' "$F" || echo absent; }
write() { ( umask 113; printf 'mode %s\n# rr/SCHED-V3-TLNAME: a lane'"'"'s full test-suite row named ...tl asks the cap (ExampleOrg/build-train docs/TLNAME-RULE.md). observe = every answer is as without this file, and each decision by such a row records it and which hosts are at the cap. on = such a row asks the cap (rr/TL-CAP) like a row whose hint names check-tests-lane. Written by train/sched/tlname.sh.\n' "$1" > "$F.tmp-54" && mv "$F.tmp-54" "$F" ); }
case "$cmd" in
  status) say "rule file: $(mode)$([ -e "$F" ] && echo "; sha256 $(sha256sum "$F" | cut -c1-12); since $(date -u -d @"$(stat -c %Y "$F")" +%TZ)")"
          say "engine decides: $([ -e "$RR/SCHED-V3-ON" ] && echo yes || echo 'no (bash picker: only a hint that names the script asks the cap)'); pinned engine $(sha256sum "$E" 2>/dev/null | cut -c1-12) knows the rule: $(knows && echo yes || echo NO)";;
  observe) WHO=${1:?say who gave the minute}; was=$(mode)
      knows || { say "REFUSE: the pinned engine ($E) does not know the rule: install the engine first"; exit 1; }
      [ "$was" != observe ] || { say "REFUSE: the rule file is already in observe"; exit 1; }
      write observe || { say "REFUSE: could not write $F"; exit 1; }
      chg "SCHED-V3 TLNAME OBSERVE ($WHO): rr/SCHED-V3-TLNAME mode observe (was $was), sha256 $(sha256sum "$F" | cut -c1-12); no answer changes; a lane's row named ...tl records that it is one and which hosts are at the cap"
      say "TLNAME observe (was $was)";;
  on) WHO=${1:?say who gave the minute}
      knows || { say "REFUSE: the pinned engine does not know the rule"; exit 1; }
      [ -e "$RR/SCHED-V3-ON" ] || { say "REFUSE: rr/SCHED-V3-ON is absent: the bash picker decides and never reads this file"; exit 1; }
      [ "$(mode)" = observe ] && [ -e "$F" ] || { say "REFUSE: the rule goes on only from observe mode (file absent or already on)"; exit 1; }
      write on || { say "REFUSE: could not write $F"; exit 1; }
      chg "SCHED-V3 TLNAME ON ($WHO): rr/SCHED-V3-TLNAME mode on, sha256 $(sha256sum "$F" | cut -c1-12); a lane's row named ...tl asks the full test-suite cap; undo: tlname.sh observe"
      say "TLNAME on";;
  off) WHY=${1:?why}; [ -e "$F" ] || { say "no rule file"; exit 0; }
      mv "$F" "$F.off-$(date -u +%Y%m%dT%H%M%SZ)" && chg "SCHED-V3 TLNAME OFF ($WHY): rr/SCHED-V3-TLNAME set aside; only a hint that names the script asks the cap, as before" && say "TLNAME off";;
  *) sed -n 2,8p "$0"; exit 2;;
esac

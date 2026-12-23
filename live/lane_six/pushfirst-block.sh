# L6 23 Dec 10:4xZ (XO GO "install first, observer reviews after"; optimiser's cut under the Captain's order to drive cuts):
# XO CORRECTION 10:4xZ (observer overruled): LOG-ONLY. Every row is placed as before; a call the rule would refuse writes one
# WOULD-REFUSE line (stem, lane, sha, purpose) to rr/pushfirst-refusals.log. Refusing needs rr/PUSHFIRST-REFUSE-ON, which stays
# ABSENT until the Captain answers the optimiser (create it to refuse: REFUSED-PUSHFIRST on stdout, exit 5).
# PUSH-FIRST GUARD, the 13 Dec rule (rr/CHANGES): a hand or lane row runs only at an open PR's CURRENT head. OPT-IN BY CALLER: it
# judges a call only when SLOTPICK_SHA (40 hex) is set, which the L6 launcher template's lr()/pick() and slotdefault.sh (for
# queue-X-l1-rows-run.sh only) do; every other caller (auto-one, autocover, gated, cut, union, package, tip checks) is untouched.
# It never refuses: a sha on origin/main or origin/integration/ExampleOrg-agents (tip checks, packages, bisects); a CRIT-flagged row (SLOTPICK_CRIT=1, or its #PR in
# crit-prs.txt); a train, cut or package row (first hint word cr*, gatedcr*, gated*, cover*, autocover*, l6one*, pkg*, *pkd*,
# tipcheck*, CUT*); a hint carrying
# PREPUSH-OK:a|b|c <reason> (the rule's three exceptions, logged EXCEPTION). FAIL OPEN: rr/pr-heads.tsv (SLOTPICK_PRHEADS)
# unreadable or its "# written <epoch>" header older than 600 s, or any gh error, places the row (logged FAIL-OPEN). A miss is
# re-checked once through gh (an open PR whose head is the sha; compare main...sha identical/behind = on main), cached 10 min in
# rr/pushfirst-cache.tsv. A refusal prints REFUSED-PUSHFIRST, exits 5 and writes one line to rr/pushfirst-refusals.log (the
# reason the lane reads). Undo: touch rr/PUSHFIRST-OFF (SLOTPICK_PUSHFIRST_DIR overrides where the switch, list, cache and
# log live: tests only). SLOTPICK_PUSHFIRST_ONLY=1 (tests only) answers PUSHFIRST-PASS <why> after the guard and exits 0.
case "$0" in */*) _v3d0=${0%/*};; *) _v3d0=.;; esac; _pf_d=${SLOTPICK_PUSHFIRST_DIR:-$_v3d0}; _pf_sha=${SLOTPICK_SHA:-}
if [ ! -e "$_pf_d/PUSHFIRST-OFF" ] && [[ "$_pf_sha" =~ ^[0-9a-f]{40}$ ]]; then
  _pf_h=${SLOTPICK_TAGHINT:-}; _pf_h=${_pf_h//[$'\t\n']/ }; _pf_log=$_pf_d/pushfirst-refusals.log; _pf_why=
  _pf_l() { echo "$(date -u +%FT%TZ) $1 ${_pf_sha:0:8} hint=$_pf_h${2:+ : $2}" >> "$_pf_log" 2>/dev/null; }
  _pf_pr=; [[ "$_pf_h" =~ \#([0-9]+) ]] && _pf_pr=${BASH_REMATCH[1]}
  if [ "${SLOTPICK_CRIT:-0}" = 1 ]; then _pf_why=crit
  elif [ -n "$_pf_pr" ] && awk -v p="$_pf_pr" '$1 == p {f = 1} END {exit !f}' "${SLOTPICK_CRITLIST:-$_v3d0/crit-prs.txt}" 2>/dev/null; then _pf_why=crit-list
  elif [[ "${_pf_h%% *}" =~ ^(cr|gatedcr|gated|cover|autocover|l6one|pkg|tipcheck|CUT) ]] || [[ "${_pf_h%% *}" == *pkd* ]]; then _pf_why=train
  elif [[ "$_pf_h" =~ PREPUSH-OK:([abc])([^[:alnum:]]|$) ]]; then _pf_why=exception-${BASH_REMATCH[1]}; _pf_l EXCEPTION "PREPUSH-OK:${BASH_REMATCH[1]}"
  else _pf_f=${SLOTPICK_PRHEADS:-$_pf_d/pr-heads.tsv}; _pf_w=$(head -n 1 "$_pf_f" 2>/dev/null | awk '$1 == "#" && $2 == "written" && $3 ~ /^[0-9]+$/ {print $3}')
    if [ -z "$_pf_w" ] || [ $(( $(date +%s) - _pf_w )) -gt 600 ]; then _pf_why=fail-open-list; _pf_l FAIL-OPEN "pr-heads.tsv unreadable or older than 600 s"
    elif awk -F'\t' -v h="$_pf_sha" '$2 == h {f = 1} END {exit !f}' "$_pf_f" 2>/dev/null; then _pf_why=pr-head
    else _pf_c=$_pf_d/pushfirst-cache.tsv; _pf_now=$(date +%s)
      _pf_v=$(awk -F'\t' -v h="$_pf_sha" -v t0="$(( _pf_now - 600 ))" '$1 == h && $2 >= t0 {v = $3} END {print v}' "$_pf_c" 2>/dev/null)
      if [ -z "$_pf_v" ]; then _pf_gh=$(command -v gh 2>/dev/null || echo /usr/bin/gh)
        _pf_o=$(timeout 20 "$_pf_gh" api "repos/ExampleOrg/sample_project/commits/$_pf_sha/pulls" -q ".[] | select(.state == \"open\" and .head.sha == \"$_pf_sha\") | .number" 2>&1); _pf_r1=$?
        if [ $_pf_r1 = 0 ] && [ -n "$_pf_o" ]; then _pf_v=pr-head-gh
        elif [ $_pf_r1 != 0 ] && [[ "$_pf_o" =~ \(HTTP\ (404|422)\) ]]; then _pf_v=refuse   # GitHub does not have the commit: never pushed
        elif [ $_pf_r1 != 0 ]; then _pf_v=fail-open-gh
        else _pf_s=$(timeout 20 "$_pf_gh" api "repos/ExampleOrg/sample_project/compare/main...$_pf_sha" -q .status 2>/dev/null)
          case "$_pf_s" in identical|behind) _pf_v=onmain;;
            ahead|diverged) _pf_s=$(timeout 20 "$_pf_gh" api "repos/ExampleOrg/sample_project/compare/integration/ExampleOrg-agents...$_pf_sha" -q .status 2>/dev/null)
              case "$_pf_s" in identical|behind) _pf_v=onmain;; ahead|diverged) _pf_v=refuse;; *) _pf_v=fail-open-gh;; esac;;
            *) _pf_v=fail-open-gh;; esac; fi
        [ "$_pf_v" != fail-open-gh ] && printf '%s\t%s\t%s\n' "$_pf_sha" "$_pf_now" "$_pf_v" >> "$_pf_c" 2>/dev/null; fi
      case "$_pf_v" in onmain) _pf_why=onmain; _pf_l ONMAIN;; pr-head-gh) _pf_why=pr-head-gh;; fail-open-gh) _pf_why=fail-open-gh; _pf_l FAIL-OPEN "gh error";;
        *) _pf_st=${_pf_h%% *}; _pf_ln=$(grep -oE '^l[0-9]+' <<< "$_pf_st"); _pf_why=would-refuse
           if [ -e "$_pf_d/PUSHFIRST-REFUSE-ON" ]; then _pf_l REFUSE "stem=$_pf_st lane=${_pf_ln:-?} purpose=$_pf_h : not an open PR head: push it, or tag PREPUSH-OK:<a|b|c> <reason>"; echo REFUSED-PUSHFIRST; exit 5
           else _pf_l WOULD-REFUSE "stem=$_pf_st lane=${_pf_ln:-?} sha=$_pf_sha purpose=$_pf_h : not an open PR head (log-only; placed)"; fi;; esac; fi; fi
  [ "${SLOTPICK_PUSHFIRST_ONLY:-}" = 1 ] && { echo "PUSHFIRST-PASS $_pf_why"; exit 0; }
fi
[ "${SLOTPICK_PUSHFIRST_ONLY:-}" = 1 ] && { echo "PUSHFIRST-PASS not-judged"; exit 0; }

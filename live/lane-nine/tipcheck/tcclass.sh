#!/bin/bash
# tcclass.sh (L9 14 Dec, observer ruling 14:09 AEDT via XO, recorded in MASTER_PLAN: lint is swept at cut points only).
# Sourced. tc_class "<TC-VERDICT line>" prints one word: GREEN, LINT-ONLY (a RED whose every red step is clippy-workspace),
# RED (any other red step), or OTHER (no verdict, could-not-look, disk guard, busy). Fail closed: an unreadable red list is RED.
# tc_reds "<TC-VERDICT line>" prints the red steps, space separated.
tc_reds() { case $1 in "TC-VERDICT RED"*" reds:"*) printf '%s' "${1##* reds:}" | xargs ;; *) printf '' ;; esac; }
tc_class() {
  case $1 in
    "TC-VERDICT GREEN"*) echo GREEN ;;
    "TC-VERDICT RED"*)
      local r w only=1; r=$(tc_reds "$1")
      [ -n "$r" ] || { echo RED; return; }
      for w in $r; do [ "$w" = clippy-workspace ] || only=0; done
      if [ $only = 1 ]; then echo LINT-ONLY; else echo RED; fi ;;
    *) echo OTHER ;;
  esac
}

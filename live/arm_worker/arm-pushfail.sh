# arm-pushfail.sh (sourced by hostselchain-par.sh; L6 3 Dec, XO GO): an arm that dies at push is NOT-RUN (relaunch), never
# silence or a stale result. arm_push_fail <n> <head40> <host> <reason>: prints "<n> PUSH-FAIL: <reason>" and
# "<n> ARM-NOT-RUN push-fail head=<sha12>: relaunch (<marker>)" through emit (so they land in run-<n>-par.log), and removes
# l6-<n>-res-<host>-par.json so an earlier arm's result for this PR on this host cannot stand in. <marker> = L9's
# push-refs.sh STOP file (${PUSHREFS_NOTRUN_DIR:-/var/tmp/lane-fleet/push-notrun}/<n>-<host>, older <n>) when it names this head, else "none".
# ARM_HA overrides the result dir (fixture).
arm_push_fail() {
  local n=$1 h=$2 host=$3 why=$4 nr=${PUSHREFS_NOTRUN_DIR:-/var/tmp/lane-fleet/push-notrun} mk=none
  local mf; for mf in "$nr/$n-$host" "$nr/$n"; do   # L9 3 Dec: <name>-<host> (was <name>)
    [ -s "$mf" ] && [ "$(awk '{print $2}' "$mf" 2>/dev/null)" = "$h" ] && { mk="$mf: $(cut -c1-200 "$mf")"; break; }; done
  rm -f "${ARM_HA:-/var/tmp/example-lane/arm_worker}/l6-$n-res-$host-par.json"
  printf '%s PUSH-FAIL: %s\n%s ARM-NOT-RUN push-fail head=%s: relaunch (%s)\n' "$n" "$why" "$n" "${h:0:12}" "$mk" | emit "$n"
}

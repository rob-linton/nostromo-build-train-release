# queue-l7-owned.sh <sha40>: L7 2 Dec, XO MAJOR (owned-local seed). Rows run in backend/ on the build host.
# Slot: slotdefault.sh (L6_SLOT unset -> slotpick, launch record, load-hold wait). Launch from a background call.
. /var/tmp/example-lane/rr/slotdefault.sh
(
set -u; cd /var/tmp/example-lane/rr
H=${1:?sha}; S=${L6_SLOT:?no slot picked}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
( . ./slot$S-q.sh; P="$P|^test |^test result|panicked|FAILED|^warning|^error|^ *--> |FMT-OK|GATE-|PASS|FAIL|VERDICT|== "
eval "$(declare -f q | sed 's/head -n 40/head -n 600/; s/grep -E -A4/grep -E -A12/; s/tail -n 8/tail -n 40/')"
F='-p sampleci-inference --features inference-engine'
q l7own-${H:0:8}-$S $H \
  "T:fmt|cargo fmt --check -p sampleci-inference && echo FMT-OK" \
  "T:clippy|cargo clippy --locked $F --all-targets -- -D warnings" \
  "T:failover|$TL cargo test --locked $F --test pr_2026_09_failover_to_owned --no-fail-fast -- --test-threads=1" \
  "T:cfgkeys|(cd .. && bash scripts/check-config-key-registry.sh && echo GATE-cfgkeys-OK && bash scripts/check-config-key-registry.sh --self-test && echo GATE-cfgkeys-st-OK)" \
  "T:apionly|(cd .. && bash scripts/check-api-only-build.sh && echo GATE-apionly-OK)" \
  "T:gov|(cd .. && bash scripts/governance-safety-battery.sh && echo GATE-gov-OK)"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|^l7own'
)

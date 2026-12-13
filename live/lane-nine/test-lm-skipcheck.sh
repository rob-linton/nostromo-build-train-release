#!/bin/bash
# test-lm-skipcheck.sh [lm-skipcheck.sh]: L9 13 Dec. Both ways, on a scratch rr/launch: SKIP (exit 0) when auto-one's
# marker names the label (brackets and commas in it) or the head is marked no-row; LAUNCH (exit 1) with no marker, a
# marker for another head, a marker naming only a prefix of the label, or a non-PLACED line naming it; exit 2 on bad args.
set -u; SC=${1:-/var/tmp/lane-nine/lm-skipcheck.sh}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0; n=0
mkdir -p "$T/launch"
t() { local want=$1 name=$2; shift 2; bash "$SC" "$@" >/dev/null 2>&1; local rc=$?; n=$((n + 1))
  if [ "$rc" -eq "$want" ]; then echo "PASS $name (rc=$rc)"; else echo "FAIL $name (rc=$rc, want $want)"; bad=1; fi; }
L='sampleci-inference[inference-engine,test-license-injection]'
t 1 "no-marker-launches" "$T" 14993 8564ccda "$L"
echo "PLACED 1797148273 T:rustfmt T:$L T:sampleci-nas[test-fakes]" > "$T/launch/.autoone-14993-8564ccda"
t 0 "marker-names-label-skips" "$T" 14993 8564ccda "$L"
t 0 "marker-names-second-label-skips" "$T" 14993 8564ccda 'sampleci-nas[test-fakes]'
t 1 "marker-other-label-launches" "$T" 14993 8564ccda 'sampleci-gss[test-support]'
t 1 "marker-prefix-only-launches" "$T" 14993 8564ccda 'sampleci-nas'
t 1 "marker-other-head-launches" "$T" 14993 aaaaaaaa "$L"
echo "WAITING 1797148273 T:sampleci-gss[test-support]" > "$T/launch/.autoone-15000-bbbbbbbb"
t 1 "non-placed-line-launches" "$T" 15000 bbbbbbbb 'sampleci-gss[test-support]'
echo "CONFLICTING" > "$T/launch/.autoone-skip-15001-cccccccc"
t 0 "no-row-head-skips" "$T" 15001 cccccccc 'sampleci-gss[test-support]'
t 2 "bad-h8-arg" "$T" 14993 756A70BF "$L"
t 2 "missing-arg" "$T" 14993 8564ccda
[ "$bad" -eq 0 ] && echo "TEST-LM-SKIPCHECK PASS ($n arms)" || echo "TEST-LM-SKIPCHECK FAIL"
exit $bad

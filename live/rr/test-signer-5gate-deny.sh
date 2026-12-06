#!/usr/bin/env bash
# test-signer-selftest-map.sh [signer.py]: the five SELFTEST_STRICT entries (XO 01:07 AEDT 5 Dec, observer conditional GO).
# GREEN controls: each gate's real final line at rc 0, src=repo, sbad=0 counts (>0).
# DENY controls (each must count 0): the real advisory FAIL line (cover15582g3307-31508546-u), findings=1, failed=1,
# arms=0, cases=0, targets=0, locks=0, src not repo, sbad=1, rc 1, a missing GATEEV-STRICT line, trailing junk after failed=0.
# Default signer: the copy under test (/tmp/l9dbg/fw-map.py); pass the live file after the swap.
set -u
SIGNER="${1:-/tmp/l9dbg/fw-map.py}"
exec python3 - "$SIGNER" <<'PY'
import sys, importlib.util
s = importlib.util.spec_from_file_location('sg', sys.argv[1]); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
LK, AD, FG = 'scripts/test-lakekeeper-pin-fires.sh', 'scripts/check-lockfile-only-advisories.py', 'scripts/check-lakekeeper-fips-graph.sh'
CW, FF = 'deploy/ExampleOrg-demo/test-build-deploy-chat-web.sh', 'scripts/check-web-font-fallback.py'
def ev(script, final, rc=0, src='repo', sbad=0, checks=0):
    return dict(script=script, rc=rc, src=src, checks=checks, bad=0, last='', tests=0, sbad=sbad, final=final)
FIPS = 'LAKEKEEPER-FIPS-GRAPH VERDICT=PASS targets=2 findings=0 banned=ring,openssl-sys,native-tls,rdkafka-sys,krb5-src,sasl2-sys fips=present tree=/x'
ADV = 'LOCKONLY-ADVISORIES VERDICT=PASS locks=1 findings=0 ignored=1 ids=[] yanked=checked'
GREEN = [
    ('pin-fires real', ev(LK, 'LAKEKEEPER PIN-FIRE TEST PASSED')),
    ('advisories real', ev(AD, ADV)),
    ('fips-graph real', ev(FG, FIPS)),
    ('chat-web real', ev(CW, 'TEST-BUILD-DEPLOY-CHAT-WEB VERDICT=PASS arms=17 failed=0', checks=17)),
    ('font-fallback real', ev(FF, 'check-web-font-fallback SELF-TEST VERDICT=PASS cases=17 failed=0', checks=17)),
]
DENY = [
    ('advisories REAL FAIL (#85582 -u)', ev(AD, 'LOCKONLY-ADVISORIES VERDICT=FAIL locks=1 findings=2 ignored=1 ids=[RUSTSEC-2026-0600,RUSTSEC-2026-0620] yanked=checked', rc=1)),
    ('advisories REAL FAIL line at rc 0', ev(AD, 'LOCKONLY-ADVISORIES VERDICT=FAIL locks=1 findings=2 ignored=1 ids=[RUSTSEC-2026-0600,RUSTSEC-2026-0620] yanked=checked')),
    ('advisories PASS findings=1', ev(AD, ADV.replace('findings=0', 'findings=1'))),
    ('advisories PASS locks=0', ev(AD, ADV.replace('locks=1', 'locks=0'))),
    ('fips-graph PASS findings=1', ev(FG, FIPS.replace('findings=0', 'findings=1'))),
    ('fips-graph PASS targets=0', ev(FG, FIPS.replace('targets=2', 'targets=0'))),
    ('chat-web PASS failed=1', ev(CW, 'TEST-BUILD-DEPLOY-CHAT-WEB VERDICT=PASS arms=17 failed=1', checks=17)),
    ('chat-web PASS arms=0', ev(CW, 'TEST-BUILD-DEPLOY-CHAT-WEB VERDICT=PASS arms=0 failed=0')),
    ('chat-web junk after failed=0', ev(CW, 'TEST-BUILD-DEPLOY-CHAT-WEB VERDICT=PASS arms=17 failed=0 but 3 skipped', checks=17)),
    ('font-fallback PASS failed=1', ev(FF, 'check-web-font-fallback SELF-TEST VERDICT=PASS cases=17 failed=1', checks=17)),
    ('font-fallback PASS cases=0', ev(FF, 'check-web-font-fallback SELF-TEST VERDICT=PASS cases=0 failed=0')),
    ('pin-fires FAILED', ev(LK, 'LAKEKEEPER PIN-FIRE TEST FAILED')),
    ('pin-fires src adhoc', ev(LK, 'LAKEKEEPER PIN-FIRE TEST PASSED', src='adhoc')),
    ('advisories src adhoc', ev(AD, ADV, src='adhoc')),
    ('pin-fires sbad=1', ev(LK, 'LAKEKEEPER PIN-FIRE TEST PASSED', sbad=1)),
    ('chat-web sbad=1', ev(CW, 'TEST-BUILD-DEPLOY-CHAT-WEB VERDICT=PASS arms=17 failed=0', sbad=1, checks=17)),
    ('fips-graph rc 1', ev(FG, FIPS, rc=1)),
    ('advisories no GATEEV-STRICT', ev(AD, ADV, sbad=None)),
]
bad = 0
for nm, e in GREEN:
    n, why = m.gate_evidence(e)
    ok = n > 0; bad += not ok; print(('ok  ' if ok else 'FAIL') + f' GREEN {nm}: {n} {why}')
for nm, e in DENY:
    n, why = m.gate_evidence(e)
    ok = n == 0; bad += not ok; print(('ok  ' if ok else 'FAIL') + f' DENY  {nm}: {n} {why}')
print(f'test-signer-selftest-map: {"PASS" if bad == 0 else "FAIL"} green={len(GREEN)} deny={len(DENY)} bad={bad} signer={sys.argv[1]}')
sys.exit(1 if bad else 0)
PY

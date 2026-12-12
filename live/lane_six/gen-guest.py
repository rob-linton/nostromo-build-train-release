import sys
SN=open('/var/tmp/example-lane/rr/l6-gateev.snip').read().rstrip('\n')
FL='export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | grep 3.44.2 > /dev/null || { echo NO-FLUTTER-3.44.2; exit 7; }'
def compile_(crates):
    ps=' '.join('-p '+c for c in crates)
    return f'T:compile|( cargo check --locked {ps} --tests > /tmp/l6cc.$$ 2>&1; r=$?; tail -n 30 /tmp/l6cc.$$; echo "-- errors"; grep -E "^error|^ *--> " /tmp/l6cc.$$ | head -n 40; rm -f /tmp/l6cc.$$; exit $r )'
def apitest(name,bar,feat='test-license-injection',crate='sample_project-api',lab=None):
    lab=lab or name
    f=f' --features {feat}' if feat else ''
    return (f'T:{lab}|( O=/tmp/l6at.$$; @TL@ cargo test --locked --no-fail-fast -p {crate}{f} --test {name} -- --test-threads=1 > $O 2>&1; r=$?; '
            f'grep -E "^ *Running |^test result:|panicked|FAILED$" $O | head -n 40; grep -qE "^test result: ok\\. {bar} passed; 0 failed" $O || {{ echo "BAR-MISS want {bar} passed"; r=1; }}; '
            f'echo "-- errors"; grep -E "^error|^ *--> " $O | head -n 20; rm -f $O; exit $r )')
def libtest(crate,lab):
    return (f'T:{lab}|( O=/tmp/l6lt.$$; @TL@ cargo test --locked --no-fail-fast -p {crate} --lib -- --test-threads=1 > $O 2>&1; r=$?; grep -E "^ *Running |^test result:|panicked|FAILED$" $O | head -n 40; '
            f'grep -qE "^test result: (ok|FAILED)\\. [1-9][0-9]* passed" $O || {{ echo LIB-ZERO-TESTS; r=1; }}; rm -f $O; exit $r )')
def analyze():
    return f'T:flutter-analyze|(set -o pipefail; {FL}; cd ../frontend/ && flutter pub get > /dev/null || exit 9; flutter analyze --no-fatal-infos)'
def analyze_core():
    return f'T:sampleci-core-analyze|(set -o pipefail; {FL}; cd ../packages/sampleci_core/ && flutter pub get > /dev/null || exit 9; flutter analyze --no-fatal-infos)'
def ftests(files,lab='frontend-named-tests',d='frontend',lock='--enforce-lockfile'):
    rel=' '.join(f[len(d)+1:] for f in files)
    return (f'T:{lab}|(set -o pipefail; {FL}; cd ../{d}/ && flutter pub get {lock} > /dev/null || exit 9; fo=$(mktemp); flutter test {rel} > $fo 2>&1; r=$?; '
            f'grep -a -A12 "\\[E\\]\\$" $fo | head -n 80; echo "-- end:"; tail -n 2 $fo; grep -qaE "All tests passed|\\+[1-9][0-9]*" $fo || {{ echo FLUTTER-ZERO-TESTS; r=1; }}; rm -f $fo; exit $r )').replace(' --enforce-lockfile > ',' --enforce-lockfile > ' if lock else ' > ')
def gate(lab,cmd,path):
    return f'T:{lab}|( o=$(mktemp); env -C .. {cmd} {path} > $o 2>&1; r=$?; cat $o; G={path}; {SN}; rm -f $o; exit $r )'
spec=sys.argv[1]
S={
'16298':[compile_(['sample_project-api','sample_project-db']),apitest('pr_2026_10_09_download_token_audit_tests',9),apitest('pr_2026_11_22_auditor_recycle_activity_label_zero_leak_tests',5),
 apitest('pr_2026_12_04_share_activity_accessor_email_tests',5),apitest('pr_2026_12_12_concurrent_rename_audit_chain_tests',1),apitest('pr_2026_12_12_permission_trace_auditor_bypass_tests',1),analyze()],
'16309':[compile_(['sample_project-api']),apitest('pr_2026_10_09_denial_target_tests',3),apitest('pr_2026_12_04_m365_licence_gate_tests',7),apitest('pr_2026_12_12_folder_ancestor_hints_13599_tests',1),analyze(),analyze_core()],
'16307':[compile_(['sample_project-api','sample_project-redis']),apitest('pr_2026_11_15_account_lock_rule_tests',8),apitest('pr_2026_12_12_dcc_access_change_13753_tests',3),libtest('sample_project-redis','sample_project-redis-lib'),analyze(),
 gate('test_customer_scrub.py','python3','docs/tools/test_customer_scrub.py'),gate('check-mdbook-builds','bash','scripts/check-mdbook-builds.sh')],
'16294':[compile_(['sample_project-api','sample_project-db']),apitest('pr_2026_04_27_deleted_items_tests',19),apitest('pr_2026_10_01_mfa_recovery_pr3_tests',16),apitest('pr_2026_11_24_s3_acl_view_owner_only_tests',1),apitest('pr_2026_12_09_share_outsider_dead_ends_tests',6),analyze()],
}[spec]
tests=[l for l in sys.argv[2:] if l]
fe=[t for t in tests if t.startswith('frontend/')]; core=[t for t in tests if t.startswith('packages/sampleci_core/')]
if fe: S.append(ftests(fe))
if core: S.append(ftests(core,'sampleci-core-named-tests','packages/sampleci_core',''))
print('\n'.join(S))

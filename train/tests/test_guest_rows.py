#!/usr/bin/env python3
"""test_guest_rows.py: the planner of a guest change's own test rows (train/bin/guest_rows.py).

No network, no live store, no live folder: every read goes to a temp folder made here. The file lists of the six guest
changes open on 9 Dec 2026 are kept below as GitHub returned them, and lane 6's hand-written launcher lines for four of
them (launchers 1475, 1483 and 1490) are kept byte for byte: they are the oracle.
GUEST_ROWS_UNDER_TEST names another copy of the program to test (the planted-fault runner uses it)."""
import importlib.util, io, json, os, sqlite3, subprocess, sys, tempfile, contextlib
HERE = os.path.dirname(os.path.abspath(__file__))
PROG = os.environ.get('GUEST_ROWS_UNDER_TEST') or os.path.join(HERE, '..', 'bin', 'guest_rows.py')
sys.dont_write_bytecode = True
os.environ.pop('TRAIN_FLEET_AUTHORS', None)          # the cases below expect the default fleet login
ENVT = tempfile.mkdtemp(prefix='test-guest-rows-env-')     # the shared library reads these once, at import: nothing live
os.environ.update(TRAIN_V3_STATE=os.path.join(ENVT, 'state'), TRAIN_ARM_WORKER=os.path.join(ENVT, 'arm_worker'), TRAIN_ARM_RED_ON_MAIN=os.path.join(ENVT, 'arm-red-on-main.tsv'))
spec = importlib.util.spec_from_file_location('guest_rows', PROG); G = importlib.util.module_from_spec(spec); spec.loader.exec_module(G)
G.GH = '/nonexistent/no-github-in-a-test'              # nothing below can reach GitHub: a read that tried would fail here
bad = 0


def check(name, cond):
    global bad
    print(('PASS ' if cond else 'FAIL ') + name)
    bad += 0 if cond else 1


def eq(got, want, name):
    check(name, got == want)
    if got != want:
        print('   got:  %r\n   want: %r' % (got, want))


# --- The oracle. File lists as GitHub returned them on 9 Dec 2026 ([status, path]); heads and bases of that day.
FILES = {
    '11839': [
        ('modified', 'frontend/lib/features/files/screens/library_list_screen.dart'),
        ('modified', 'frontend/lib/features/files/widgets/apply_library_label_dialog.dart'),
        ('added', 'frontend/test/features/files/widgets/apply_library_label_dialog_a11y_11311_test.dart'),
        ('modified', 'frontend/test/lint/no_doubled_semantics_label_test.dart'),
    ],
    '86075': [
        ('modified', 'frontend/test/features/admin/sso_directory_sync_no_mappings_confirm_test.dart'),
        ('modified', 'frontend/test/features/users/own_email_proof_dialog_test.dart'),
    ],
    '86078': [
        ('modified', '.flutter-pub-cache/.gitignore'),
        ('removed', '.flutter-pub-cache/hosted/pub.dev/node_preamble-2.0.2/yarn.lock'),
        ('modified', 'Documentation/presentations/sampleci-pitch-documentary/motion/package-lock.json'),
        ('modified', 'Documentation/presentations/sampleci-pitch-documentary/motion/package.json'),
        ('modified', 'bench/clearance-leak/guardrails/pyproject.toml'),
        ('modified', 'bench/clearance-leak/guardrails/uv.lock'),
        ('modified', 'frontend/test/features/admin/sso_directory_sync_no_mappings_confirm_test.dart'),
        ('modified', 'frontend/test/features/users/own_email_proof_dialog_test.dart'),
        ('modified', 'tests/embed/README.md'),
        ('modified', 'tests/embed/requirements.in'),
        ('modified', 'tests/embed/requirements.txt'),
        ('modified', 'tests/embed/run-parity.sh'),
    ],
    '86083': [
        ('modified', '.claude/skills/ScreenplayE2E/VisualConfirmation.md'),
        ('modified', '.claude/skills/ScreenplayE2E/Vocabulary.md'),
        ('added', 'MCP-chrome-testing/Evidence/current/sample_project/2026-12-09_share-creator-acl-ceiling_functional-tester/RESULT.md'),
        ('added', 'MCP-chrome-testing/Evidence/current/sample_project/2026-12-09_share-creator-acl-ceiling_functional-tester/screenshots/a0-deny-dialog.webp'),
        ('added', 'MCP-chrome-testing/Evidence/current/sample_project/2026-12-09_share-creator-acl-ceiling_functional-tester/screenshots/a1-anonymous-files-3.webp'),
        ('added', 'MCP-chrome-testing/Evidence/current/sample_project/2026-12-09_share-creator-acl-ceiling_functional-tester/screenshots/a8-same-link-files-7.webp'),
        ('added', 'MCP-chrome-testing/Evidence/current/sample_project/2026-12-09_share-creator-acl-ceiling_functional-tester/wire/a0-db.txt'),
        ('added', 'MCP-chrome-testing/Evidence/current/sample_project/2026-12-09_share-creator-acl-ceiling_functional-tester/wire/a1-a2.txt'),
        ('added', 'MCP-chrome-testing/Evidence/current/sample_project/2026-12-09_share-creator-acl-ceiling_functional-tester/wire/a3-a4.txt'),
        ('added', 'MCP-chrome-testing/Evidence/current/sample_project/2026-12-09_share-creator-acl-ceiling_functional-tester/wire/a4b.txt'),
        ('added', 'MCP-chrome-testing/Evidence/current/sample_project/2026-12-09_share-creator-acl-ceiling_functional-tester/wire/a6.txt'),
        ('added', 'MCP-chrome-testing/Evidence/current/sample_project/2026-12-09_share-creator-acl-ceiling_functional-tester/wire/a7-restore-a8.txt'),
        ('added', 'MCP-chrome-testing/Evidence/current/sample_project/2026-12-09_share-creator-acl-ceiling_functional-tester/wire/a7.txt'),
        ('added', 'MCP-chrome-testing/Evidence/current/sample_project/2026-12-09_share-creator-clearance-ceiling_functional-tester/RESULT.md'),
        ('added', 'MCP-chrome-testing/Evidence/current/sample_project/2026-12-09_share-creator-clearance-ceiling_functional-tester/screenshots/s1-clearance5-files-2.webp'),
        ('added', 'MCP-chrome-testing/Evidence/current/sample_project/2026-12-09_share-creator-clearance-ceiling_functional-tester/screenshots/s6-clearance5-files-4.webp'),
        ('added', 'MCP-chrome-testing/Evidence/current/sample_project/2026-12-09_share-creator-clearance-ceiling_functional-tester/wire/s0-s2.txt'),
        ('added', 'MCP-chrome-testing/Evidence/current/sample_project/2026-12-09_share-creator-clearance-ceiling_functional-tester/wire/s3-s4.txt'),
        ('added', 'MCP-chrome-testing/Evidence/current/sample_project/2026-12-09_share-creator-clearance-ceiling_functional-tester/wire/s5.txt'),
        ('added', 'MCP-chrome-testing/Evidence/current/sample_project/2026-12-09_share-creator-clearance-ceiling_functional-tester/wire/s6.txt'),
        ('modified', 'MCP-chrome-testing/RUN-REPORT.artifact.html'),
        ('modified', 'MCP-chrome-testing/RUN-REPORT.md'),
        ('modified', 'MCP-chrome-testing/TEST-CATALOG.artifact.html'),
        ('modified', 'MCP-chrome-testing/TEST-CATALOG.md'),
        ('added', 'MCP-chrome-testing/Tests/share-creator-acl-ceiling.md'),
        ('modified', 'MCP-chrome-testing/Tests/share-creator-clearance-ceiling.md'),
        ('added', 'MCP-chrome-testing/runlist-share-creator-acl-ceiling.yaml'),
        ('modified', 'MCP-chrome-testing/runlist-share-creator-clearance-ceiling.yaml'),
        ('modified', 'e2e/helpers/api.ts'),
        ('modified', 'e2e/standalone/CATALOG.md'),
        ('added', 'e2e/standalone/share-creator-acl.spec.ts'),
        ('modified', 'e2e/standalone/share-creator-clearance.spec.ts'),
    ],
    '86099': [
        ('modified', '.claude/skills/BackendTests/Harness.md'),
        ('modified', '.claude/skills/BackendTests/RunningTests.md'),
        ('modified', '.claude/skills/DatabaseIntegration/SchemaDesign.md'),
        ('modified', 'backend/crates/sample_project-arrow-flight/tests/issue_81627_fixture/mod.rs'),
        ('modified', 'backend/crates/sample_project-arrow-flight/tests/mcp_a5_query_engine_both_halves.rs'),
        ('modified', 'backend/crates/sample_project-arrow-flight/tests/pr_2026_06_20_b5_both_halves_real_engine.rs'),
        ('modified', 'backend/crates/sample_project-arrow-flight/tests/pr_2026_06_20_governance_resolver_tests.rs'),
        ('modified', 'backend/crates/sample_project-arrow-flight/tests/pr_2026_06_21_c4_governed_sql_both_halves.rs'),
        ('modified', 'backend/crates/sample_project-arrow-flight/tests/pr_2026_06_21_c4b_parquet_both_halves.rs'),
        ('modified', 'backend/crates/sample_project-arrow-flight/tests/pr_2026_06_21_gate8_live_type_repr_tests.rs'),
        ('modified', 'backend/crates/sample_project-arrow-flight/tests/pr_2026_06_26_e1_restricted_split.rs'),
        ('modified', 'backend/crates/sample_project-arrow-flight/tests/pr_2026_07_03_alias_impersonation_tests.rs'),
        ('modified', 'backend/crates/sample_project-arrow-flight/tests/pr_2026_07_03_governed_describe_tests.rs'),
        ('modified', 'backend/crates/sample_project-arrow-flight/tests/pr_2026_07_03_rag_extract_tests.rs'),
        ('modified', 'backend/crates/sample_project-arrow-flight/tests/pr_2026_07_05_scan_identity_both_halves.rs'),
        ('modified', 'backend/crates/sample_project-arrow-flight/tests/pr_2026_07_06_lever9_multistream.rs'),
        ('modified', 'backend/crates/sample_project-arrow-flight/tests/pr_2026_07_08_multitable_join_both_halves.rs'),
        ('modified', 'backend/crates/sample_project-arrow-flight/tests/pr_2026_08_29_datalake_arithmetic_and_parity_tests.rs'),
        ('modified', 'backend/crates/sample_project-arrow-flight/tests/pr_2026_10_04_lake_ext_rule_column_tests.rs'),
        ('modified', 'backend/crates/sample_project-arrow-flight/tests/pr_2026_10_05_delegated_sealed_column_tests.rs'),
        ('modified', 'backend/crates/sample_project-arrow-flight/tests/pr_2026_10_06_lake_coi_row_tests.rs'),
        ('modified', 'backend/crates/sample_project-arrow-flight/tests/pr_2026_10_10_assistant_row_labels_tests.rs'),
        ('modified', 'backend/crates/sample_project-arrow-flight/tests/pr_2026_10_12_secfix_10192_flight_policy_stream_tests.rs'),
        ('modified', 'backend/crates/sample_project-arrow-flight/tests/pr_2026_11_12_flight_waits_for_warehouse_tests.rs'),
        ('modified', 'backend/crates/sample_project-arrow-flight/tests/pr_2026_11_24_row_labels_mfa_tests.rs'),
        ('modified', 'backend/crates/sample_project-db/src/lib.rs'),
        ('modified', 'backend/crates/sample_project-db/src/pool.rs'),
        ('modified', 'backend/crates/sample_project-iceberg/tests/pr_2026_10_28_lgs_s2_6_iceberg_stream_max_len_tests.rs'),
        ('modified', 'backend/crates/sample_project-policy/tests/pr_2026_06_20_column_visibility_tests.rs'),
        ('modified', 'backend/crates/sample_project-policy/tests/pr_2026_06_20_row_policy_resolver_tests.rs'),
        ('added', 'scripts/check-test-migration-runner.py'),
        ('modified', 'scripts/local-gates.tsv'),
    ],
    '86105': [
        ('modified', '.claude/skills/DatabaseIntegration/SchemaDesign.md'),
        ('modified', '.claude/skills/sample_projectApi/AuthorizationGuide.md'),
        ('modified', '.claude/skills/sample_projectApi/EndpointReference.md'),
        ('modified', '.claude/skills/sample_projectApi/ErrorHandling.md'),
        ('added', 'Documentation/NIST-800-53/compliance-matrix.fragments/evidence-log/20261209-transfer-personal-library.md'),
        ('modified', 'Documentation/verification/modules/02-users-groups-onboarding/00-overview.md'),
        ('modified', 'Documentation/verification/modules/02-users-groups-onboarding/01-setup-and-run.md'),
        ('modified', 'Documentation/verification/modules/02-users-groups-onboarding/02-instrumentation.md'),
        ('modified', 'Documentation/verification/modules/02-users-groups-onboarding/03-logging.md'),
        ('modified', 'Documentation/verification/modules/02-users-groups-onboarding/04-api-endpoints.md'),
        ('modified', 'Documentation/verification/modules/02-users-groups-onboarding/05-rest-e2e-test-plan.md'),
        ('modified', 'Documentation/verification/modules/03-authorization-acl/00-overview.md'),
        ('modified', 'Documentation/verification/modules/03-authorization-acl/01-setup-and-run.md'),
        ('modified', 'Documentation/verification/modules/03-authorization-acl/02-instrumentation.md'),
        ('modified', 'Documentation/verification/modules/03-authorization-acl/03-logging.md'),
        ('modified', 'Documentation/verification/modules/03-authorization-acl/04-api-endpoints.md'),
        ('modified', 'Documentation/verification/modules/03-authorization-acl/05-rest-e2e-test-plan.md'),
        ('modified', 'Documentation/verification/site/public/modules-02-users-groups-onboarding-00-overview.html'),
        ('modified', 'Documentation/verification/site/public/modules-02-users-groups-onboarding-01-setup-and-run.html'),
        ('modified', 'Documentation/verification/site/public/modules-02-users-groups-onboarding-02-instrumentation.html'),
        ('modified', 'Documentation/verification/site/public/modules-02-users-groups-onboarding-03-logging.html'),
        ('modified', 'Documentation/verification/site/public/modules-02-users-groups-onboarding-04-api-endpoints.html'),
        ('modified', 'Documentation/verification/site/public/modules-02-users-groups-onboarding-05-rest-e2e-test-plan.html'),
        ('modified', 'Documentation/verification/site/public/modules-03-authorization-acl-00-overview.html'),
        ('modified', 'Documentation/verification/site/public/modules-03-authorization-acl-01-setup-and-run.html'),
        ('modified', 'Documentation/verification/site/public/modules-03-authorization-acl-02-instrumentation.html'),
        ('modified', 'Documentation/verification/site/public/modules-03-authorization-acl-03-logging.html'),
        ('modified', 'Documentation/verification/site/public/modules-03-authorization-acl-04-api-endpoints.html'),
        ('modified', 'Documentation/verification/site/public/modules-03-authorization-acl-05-rest-e2e-test-plan.html'),
        ('modified', 'backend/crates/sample_project-api/src/routes/ownership.rs'),
        ('modified', 'backend/crates/sample_project-api/src/routes/users.rs'),
        ('added', 'backend/crates/sample_project-api/tests/pr_2026_12_09_transfer_personal_library_tests.rs'),
        ('modified', 'backend/crates/sample_project-db/src/queries/ownership.rs'),
        ('modified', 'docs/admin-manual/src/security/offboarding.md'),
        ('modified', 'docs/api-manual/src/rest/users.md'),
        ('modified', 'docs/user-manual/src/administration/user-management.md'),
        ('modified', 'frontend/assets/i18n/de.json'),
        ('modified', 'frontend/assets/i18n/en.json'),
        ('modified', 'frontend/assets/i18n/it.json'),
        ('modified', 'frontend/assets/i18n/sv.json'),
        ('modified', 'frontend/test/core/i18n/delete_user_personal_library_copy_test.dart'),
    ],
}
HEAD = {11839: 'baaa36308767253855e2f46f1adc9e505527d7c2', 86075: 'a6f3186ecf1fe5f3094ae3c7a78c3cdfea436e57',
        86078: '2a4de11ad291fe9eef7e3c756988af542a693a9d', 86083: 'a2dc8717957aec49e768430eabcd0a466a92ee2f',
        86099: '82ba2a9ae35ab135d41f9d51dd2e83b54c4ddff9', 86105: 'b0155d53cb4ca06fb8cebe05c2aa7f3c8442552d'}
BASE = {11839: '962300f09c71497c5c7adab20f01c581845fff2b', 86075: 'e0164489bec0a351db47f2fc0da27a29f1bd7f8e',
        86078: 'e0164489bec0a351db47f2fc0da27a29f1bd7f8e', 86083: '050d51d9db944d668c7a87b2c917b7c9b4049451',
        86099: '1a5a5695dc78ae037686903bb5f2cc6550c09af4', 86105: 'd4faf847b019419ba3bbd576291e566bc44163bf'}
# Lane 6's own lines, byte for byte, from /tmp/lane_six/postcut-rows-1475.sh, -1483.sh and -1490.sh.
L1475_86075 = 'echo "gfe86075 file :: $(res "$(SLOTPICK_TAGHINT=\'gfe86075 #86075\' L6_FETAG=gfe86075 L6_FETEST=\'test/features/admin/sso_directory_sync_no_mappings_confirm_test.dart test/features/users/own_email_proof_dialog_test.dart\' L6_ENV_U=1 timeout 14400 bash queue-X-fe.sh file $H 2>&1 </dev/null)")"'
L1475_86078 = 'echo "gfe86078 file :: $(res "$(SLOTPICK_TAGHINT=\'gfe86078 #86078\' L6_FETAG=gfe86078 L6_FETEST=\'test/features/admin/sso_directory_sync_no_mappings_confirm_test.dart test/features/users/own_email_proof_dialog_test.dart\' L6_ENV_U=1 timeout 14400 bash queue-X-fe.sh file $H 2>&1 </dev/null)")"'
L1483_GATED = 'TP=gatedef; s=$(pick gatedef 86105 1); [ -n "$s" ] && echo "gatedef :: $(res "$(L6_GATED_ONLY="$EF" L6_TAGSFX=ef L6_SLOT=$s L6_ENV_U=1 timeout 300 bash queue-X-gated.sh $H $B 2>&1)")" &'
L1483_RUST = 'TP=a86105r; s=$(pick a86105r 86105 1); [ -n "$s" ] && echo "a86105r :: $(res "$(L6_SLOT=$s SLOTPICK_DB=1 L6_ENV_U=1 timeout 200 bash queue-X-l1-rows.sh a86105r $H \'T:a-transfer-personal-library|../scripts/test-lane.sh cargo test --locked -p sample_project-api --features s3,azure,test-license-injection,dev-mock-storage --no-fail-fast --test pr_2026_12_09_transfer_personal_library_tests -- --test-threads=1\' \'T:b-clippy-api-db|cargo clippy --locked -p sample_project-api -p sample_project-db --features s3,azure,test-license-injection,dev-mock-storage --all-targets -- -D warnings\' \'T:b-fmt-api-db|cargo fmt --check -p sample_project-api -p sample_project-db && echo FMT-OK\' 2>&1)")" &'
L1483_FE = '( TP=gfe86105; echo "gfe86105 file :: $(res "$(SLOTPICK_TAGHINT=\'gfe86105 #86105\' L6_FETAG=gfe86105 L6_FETEST=\'test/core/i18n\' L6_ENV_U=1 timeout 14400 bash queue-X-fe.sh file $H 2>&1 </dev/null)")" ) &'
L1483_TL = 'nltl 86105 $H a86105tls $B \'T:check-tests-lane|( cd .. && B=d4faf847b019419ba3bbd576291e566bc44163bf; P=$(mktemp -d); trap "rm -rf \\"$P\\"" EXIT; G=$(git rev-parse --absolute-git-dir); C=$(cd "$(git rev-parse --git-common-dir)" && pwd); git init -q --bare "$P" && git --git-dir="$P" config core.bare false && echo "$C/objects" > "$P/objects/info/alternates" && git rev-parse HEAD > "$P/HEAD" && cp "$G/index" "$P/index" && git --git-dir="$P" update-ref refs/remotes/origin/main $B || exit 2; echo "TL-PRIV real-origin/main-before=$(git rev-parse -q --verify refs/remotes/origin/main) private-origin/main=$(git --git-dir="$P" rev-parse origin/main) head=$(git --git-dir="$P" rev-parse HEAD)"; L=scripts/check-tests-lane; GIT_DIR="$P" GIT_WORK_TREE="$PWD" bash $L.sh; r=$?; echo "TL-PRIV real-origin/main-after=$(git rev-parse -q --verify refs/remotes/origin/main) rc=$r"; exit $r )\' &'
L1483_EF = "EF='^T:sample_project-api\\[embedded-frontend\\]$'"
L1490_86099 = 'H=82ba2a9ae35ab135d41f9d51dd2e83b54c4ddff9; TP=4a22be5; s=$(pick 4a22be5 86099 0); [ -n "$s" ] && echo "4a22be5 :: $(res "$(L6_SLOT=$s SLOTPICK_DB=0 L6_ENV_U=1 timeout 200 bash queue-X-l1-rows.sh 4a22be5 $H \'T:check-api-only-build-cargo|cargo check --locked -p sample_project-api --no-default-features\' \'T:iceberg-mint-failclosed-matrix|cargo test --locked -p sample_project-iceberg --lib cred_mint_proxy::tests::governed_write_requires_failclosed_matrix -- --exact\' \'T:iceberg-mint-warehouse-miss|cargo test --locked -p sample_project-iceberg --lib cred_mint_proxy::tests::warehouse_resolution_miss_fails_closed_on_governed_write -- --exact\' 2>&1)")" &'
EF = L1483_EF[len('EF='):]                           # the launcher header's EF='...' value, as the shell reads it
# What lane 6's gated calculator gave on 9 Dec (rr/gated-rows.py --labels): the test passes it in, as the program does.
GATED = {11839: [], 86075: [], 86078: [], 86083: [], 86099: ['sample_project-arrow-flight[engine]'], 86105: ['sample_project-api[embedded-frontend]']}
# The guest arm's results of 9 Dec, cut down to key, result and the cargo-blocked count (no tail text is kept here).
ARM = {86078: [{'key': 'scripts/check-gate-nonvacuity-floors.sh', 'rc': 0, 'cargo_blocked': 1, 'tail': ''},
               {'key': 'bench/clearance-leak/run.sh selftest', 'rc': 1, 'cargo_blocked': 0, 'tail': ''}],
       86099: [{'key': 'scripts/check-local-gate-parity.py', 'rc': 0, 'cargo_blocked': 0, 'tail': ''},
               {'key': 'scripts/check-bin-target-tests.sh', 'rc': 'NOT-RUN', 'cargo_blocked': 0, 'tail': ''},
               {'key': 'scripts/check-tests-lane.sh', 'rc': 'NOT-RUN', 'cargo_blocked': 0, 'tail': ''},
               {'key': 'scripts/check-vector-security-suites.sh', 'rc': 'NOT-RUN', 'cargo_blocked': 18, 'tail': ''},
               {'key': 'scripts/check-share-cap-guard.sh', 'rc': 'NOT-RUN', 'cargo_blocked': 1, 'tail': 'x L6-CARGO-BLOCKED x'},
               {'key': 'scripts/governance-safety-battery.sh', 'rc': 1, 'cargo_blocked': 2, 'tail': 'x L6-CARGO-BLOCKED x'},
               {'key': 'scripts/check-api-only-build.sh', 'rc': 1, 'cargo_blocked': 1, 'tail': 'x L6-CARGO-BLOCKED x'},
               {'key': 'L9:check-migration-order.sh', 'rc': 0, 'cargo_blocked': 0, 'tail': ''}]}


def is_doc(p):
    """A STAND-IN for lane 6's one definition, for these cases only. The program never holds a definition of its own:
    it loads lane 6's rr/docs_no_rows.py (the load_is_doc cases below prove that with a script made here)."""
    return p.startswith(('docs/', 'Documentation/')) and p.endswith(('.md', '.html', '.png', '.svg'))


ALL = []                                             # every plan made below, for the checks that must hold for all of them
H, B = 'a' * 40, 'b' * 40


def plan(files, pr=7001, head=H, base=B, **kw):
    kw.setdefault('is_doc', is_doc)
    rows, notes = G.plan(files, pr, head, base, **kw)
    ALL.append((rows, notes))
    return rows, notes


def real(pr, **kw):
    kw.setdefault('gated', GATED[pr])
    return plan([p for _, p in FILES[str(pr)]], pr, HEAD[pr], BASE[pr], removed=[p for s, p in FILES[str(pr)] if s == 'removed'], **kw)


def kinds(notes):
    return [n['kind'] for n in notes]


def text(notes, kind):
    return ' | '.join(n['text'] for n in notes if n['kind'] == kind)


def by(rows, name):
    return next((r for r in rows if r['name'] == name), None)


def steps(row):
    return row['argv'][6:]


# ---------------------------------------------------------------------------------------------------------------------
print('# the four changes lane 6 placed by hand')
rows, notes = real(86075)
eq([r['name'] for r in rows], ['gfe86075'], '#86075: one row, the Flutter file row gfe86075')
eq(rows[0]['env'].get('L6_FETEST'), 'test/features/admin/sso_directory_sync_no_mappings_confirm_test.dart test/features/users/own_email_proof_dialog_test.dart',
   '#86075: exactly the two changed test files, relative to frontend/, as lane 6 wrote them')
eq(rows[0]['argv'], ['timeout', '14400', 'bash', 'queue-X-fe.sh', 'file', HEAD[86075]], '#86075: the command is queue-X-fe.sh file <commit>, as a list')
eq(G.launcher_line(rows[0]), '( TP=gfe86075; ' + L1475_86075 + ' ) &',
   '#86075: the line is lane 6\'s launcher 1475 line byte for byte, inside "( TP=gfe86075; ... ) &" (a reasoned difference: 1475 set no TP, '
   'and the oracle says a line without TP writes a false NOT-LAUNCHED line; 1483 has the TP form)')
check('#86075: no note says a file has no row', 'no-row' not in kinds(notes))

rows, notes = real(86078, arm=ARM[86078])
eq([r['name'] for r in rows], ['gfe86078'], '#86078: one row, the Flutter file row gfe86078 (nothing for the lock and manifest files)')
eq(G.launcher_line(rows[0]), '( TP=gfe86078; ' + L1475_86078 + ' ) &', '#86078: lane 6\'s launcher 1475 line byte for byte, inside the TP form')
t = text(notes, 'not-run-on-train')
check('#86078: bench/, tests/embed and the lock and manifest files are NAMED as not run on the train',
      'bench/clearance-leak/guardrails/uv.lock' in t and 'tests/embed/requirements.txt' in t and 'package.json' in t and '.flutter-pub-cache/.gitignore' in t)
check('#86078: none of them is called unknown', 'no-row' not in kinds(notes))
check('#86078: the arm\'s red bench self-test is left for its author, as lane 6 left it; no row runs it again',
      'for its author' in text(notes, 'arm-failed') and 'bench/clearance-leak/run.sh selftest' in text(notes, 'arm-failed') and not by(rows, 'gcb86078'))

rows, notes = real(86083)
eq(rows, [], '#86083: no row (end-to-end, MCP-chrome-testing and .claude files only), as lane 6 placed none')
check('#86083: it says "nothing more runnable"', 'nothing more runnable' in text(notes, 'nothing'))
t = text(notes, 'not-run-on-train')
check('#86083: the three kinds of file are named', '(end-to-end)' in t and '(MCP-chrome-testing)' in t and '(.claude)' in t and 'no-row' not in kinds(notes))
eq(sum(len(n['files']) for n in notes if n['kind'] == 'not-run-on-train'), 32, '#86083: all 32 files are kept in the notes, none dropped')

rows, notes = real(86105)
eq(sorted(r['name'] for r in rows), ['a86105r', 'a86105tls', 'gatedef', 'gfe86105'], '#86105: the four rows lane 6 placed: gatedef, a86105r, gfe86105, a86105tls')
eq(G.launcher_line(by(rows, 'gfe86105')), L1483_FE, '#86105 gfe86105: lane 6\'s launcher 1483 line byte for byte (the folder test/core/i18n; the changed test in it is not named twice)')
eq(G.launcher_line(by(rows, 'a86105r')), L1483_RUST, '#86105 a86105r: lane 6\'s launcher 1483 line byte for byte (the new test alone, clippy and fmt for api and db)')
eq(G.launcher_line(by(rows, 'gatedef')), L1483_GATED.replace('"$EF"', EF), '#86105 gatedef: lane 6\'s launcher 1483 line byte for byte, with its $EF written out')
eq(G.launcher_line(by(rows, 'a86105tls')), L1483_TL, '#86105 a86105tls: lane 6\'s launcher 1483 nltl line byte for byte')
eq(by(rows, 'gatedef')['env'], {'L6_GATED_ONLY': '^T:sample_project-api\\[embedded-frontend\\]$', 'L6_TAGSFX': 'ef', 'L6_SLOT': None, 'L6_ENV_U': '1'}, '#86105 gatedef: the environment words')
eq(by(rows, 'a86105r')['pick'], {'tag': 'a86105r', 'pr': 86105, 'db': 1}, '#86105 a86105r: picked as "pick a86105r 86105 1"')
check('#86105 a86105r: needs a database (SLOTPICK_DB=1)', by(rows, 'a86105r')['needs_db'] and by(rows, 'a86105r')['env'].get('SLOTPICK_DB') == '1')
eq(by(rows, 'a86105tls')['argv'][:5], ['nltl', '86105', HEAD[86105], 'a86105tls', BASE[86105]], '#86105 a86105tls: nltl P H TAG B STEP')
check('#86105 a86105tls: the hint is expected capped (crates changed) and nltl is named as the one that decides', by(rows, 'a86105tls')['hint_expected'] == 'capped' and 'nltl decides' in by(rows, 'a86105tls')['reason'])
check('#86105: the documentation and .claude files get no row and are not called unknown', 'no-row' not in kinds(notes) and 'Documentation/' in text(notes, 'docs') and '(.claude)' in text(notes, 'not-run-on-train'))
check('#86105: no analyze row (no file under frontend/lib changed), as lane 6 placed none', not by(rows, 'gfa86105'))
rows, notes = real(86105, gated=None)
g = by(rows, 'gated86105')
check('#86105 without the gated read: a gated row that lets lane 6\'s command decide (no L6_GATED_ONLY), and it says so plainly',
      g is not None and 'L6_GATED_ONLY' not in g['env'] and g['argv'][3:] == ['queue-X-gated.sh', HEAD[86105], BASE[86105]]
      and 'gated rows: not known without the gated read; lane 6\'s command computes them at launch' in text(notes, 'gated'))

print('# the two changes with no hand oracle for their own rows')
rows, notes = real(86099, arm=ARM[86099])
eq([r['name'] for r in rows], ['a86099r', 'gated86099', 'a86099tls', 'gcb86099'], '#86099: a Rust row, a gated row, the scoped tests-lane row and the cargo-blocked gate row')
st = steps(by(rows, 'a86099r'))
eq(len([s for s in st if ' --test ' in s]), 24, '#86099 a86099r: one step for each of the 24 changed test programs')
check('#86099 a86099r: the helper tests/issue_81627_fixture/mod.rs is no test program: no step, and a note', not any('issue_81627' in s for s in st) and 'issue_81627_fixture/mod.rs' in text(notes, 'helper'))
check('#86099 a86099r: clippy and fmt over the four changed crates together',
      st[-2] == 'T:b-clippy-arrow-flight-db-iceberg-policy|cargo clippy --locked -p sample_project-arrow-flight -p sample_project-db -p sample_project-iceberg -p sample_project-policy --features engine --all-targets -- -D warnings'
      and st[-1] == 'T:b-fmt-arrow-flight-db-iceberg-policy|cargo fmt --check -p sample_project-arrow-flight -p sample_project-db -p sample_project-iceberg -p sample_project-policy && echo FMT-OK')
check('#86099: the crates with no feature list on record are named', 'sample_project-db, sample_project-iceberg, sample_project-policy' in text(notes, 'features'))
eq(text(notes, 'no-row'), 'files this step has no row for: scripts/check-test-migration-runner.py, scripts/local-gates.tsv', '#86099: the two scripts/ files are the ones with no row')
eq(G.launcher_line(by(rows, 'gcb86099')),
   'TP=gcb86099; s=$(pick gcb86099 86099 0); [ -n "$s" ] && echo "gcb86099 :: $(res "$(L6_SLOT=$s SLOTPICK_DB=0 L6_ENV_U=1 timeout 200 bash queue-X-gaterow.sh $H gcb86099 \'scripts/governance-safety-battery.sh scripts/check-api-only-build.sh\' 2>&1)")" &',
   '#86099 gcb86099: ONE gate row of exactly the two scripts the arm could not run (a reasoned difference from lane 6\'s hand row 4a22be5 of launcher 1490, '
   'which ran three cargo steps it picked out of those scripts by hand: a program cannot know which cargo calls a script makes)')
check('#86099: lane 6\'s hand line is a queue-X-l1-rows.sh row named 4a22be5, so the two differ in kind, not only in words', 'queue-X-l1-rows.sh 4a22be5' in L1490_86099 and 'queue-X-gaterow.sh' not in L1490_86099)
t = text(notes, 'arm-not-run')
check('#86099: the NOT-RUN checks are listed and not planned, also the two with cargo blocked',
      all(k in t for k in ('check-bin-target-tests.sh', 'check-tests-lane.sh', 'check-vector-security-suites.sh', 'check-share-cap-guard.sh'))
      and not any('check-share-cap-guard' in json.dumps(r) or 'check-vector-security' in json.dumps(r) for r in rows))

TREE = ['frontend/test/features/files/screens/library_list_screen_test.dart', 'frontend/test/features/files/widgets/a_test.dart',
        'frontend/test/features/files/widgets/b_test.dart', 'frontend/test/features/files/widgets/deep/c_test.dart',
        'frontend/test/features/files/widgets/helper.dart', 'frontend/test/core/i18n/catalogue_parity_test.dart']
rows, notes = real(11839, test_tree=TREE)
eq([r['name'] for r in rows], ['gfe11839', 'gfa11839'], '#81839: a Flutter file row and an analyze row')
eq(by(rows, 'gfe11839')['env']['L6_FETEST'].split(),
   ['test/features/files/widgets/apply_library_label_dialog_a11y_11311_test.dart', 'test/lint/no_doubled_semantics_label_test.dart', 'test/features/files/screens',
    'test/features/files/widgets/a_test.dart', 'test/features/files/widgets/b_test.dart'],
   '#81839: the two changed tests, the folder that mirrors lib/features/files/screens, and the tests DIRECTLY in the one that mirrors lib/features/files/widgets (one level)')
check('#81839: the sub-folder left out is said', 'sub-folders of test/features/files/widgets are left out' in text(notes, 'fe-left-out'))
eq(G.launcher_line(by(rows, 'gfa11839')), '( TP=gfa11839; echo "gfa11839 analyze :: $(res "$(SLOTPICK_TAGHINT=\'gfa11839 #81839\' L6_FETAG=gfa11839 L6_ENV_U=1 timeout 14400 bash queue-X-fe.sh analyze $H 2>&1 </dev/null)")" ) &',
   '#81839 gfa11839: the analyze line in the form of lane 6\'s l4nmcfa line (launcher 1490)')

# ---------------------------------------------------------------------------------------------------------------------
print('# Flutter rules')
rows, notes = plan(['frontend/lib/features/x/a.dart'], test_tree=['frontend/test/features/x/a_test.dart'])
eq([(r['name'], r['kind']) for r in rows], [('gfe7001', 'fe-file'), ('gfa7001', 'fe-analyze')], 'a lib change with no test file changed: the mirrored folder and an analyze row')
eq(rows[0]['env']['L6_FETEST'], 'test/features/x', 'the mirrored folder is passed as the folder, as lane 6 passed test/core/i18n')
rows, notes = plan(['frontend/lib/features/x/a.dart'], test_tree=None)
check('a lib change when the commit\'s file tree cannot be read: the folder is left out and named, the analyze row stays',
      [r['kind'] for r in rows] == ['fe-analyze'] and 'not known that test/features/x exists' in text(notes, 'fe-left-out'))
rows, notes = plan(['frontend/lib/features/x/a.dart'], test_tree=['frontend/test/other/a_test.dart'])
check('a lib change whose mirrored folder does not exist: nothing added for it, said; never a wider folder',
      [r['kind'] for r in rows] == ['fe-analyze'] and 'no test folder mirrors lib/features/x' in text(notes, 'fe-left-out'))
rows, notes = plan(['frontend/lib/features/x/a.dart'], test_tree=['frontend/test/features/x/deep/a_test.dart'])
check('a mirrored folder with tests only in its sub-folders: one level, nothing added', [r['kind'] for r in rows] == ['fe-analyze'] and 'only in its sub-folders' in text(notes, 'fe-left-out'))
rows, notes = plan(['frontend/lib/main.dart'], test_tree=['frontend/test/widget_test.dart'])
check('a file directly under frontend/lib: never the whole suite; analyze only, and a note', [r['kind'] for r in rows] == ['fe-analyze'] and 'whole suite' in text(notes, 'fe-left-out'))
rows, notes = plan(['frontend/assets/i18n/en.json'])
eq(rows[0]['env']['L6_FETEST'] if rows else None, 'test/core/i18n', 'an i18n catalogue change alone: the i18n tests folder')
check('an i18n catalogue change alone: no analyze row', [r['kind'] for r in rows] == ['fe-file'])
rows, notes = plan(['frontend/lib/core/i18n/localization_service.dart'], test_tree=['frontend/test/core/i18n/a_test.dart'])
eq(rows[0]['env']['L6_FETEST'], 'test/core/i18n', 'a lib file in an i18n folder: test/core/i18n once (the mirror and the i18n rule agree)')
rows, notes = plan(['frontend/test/a/x_test.dart', 'frontend/test/a/helper.dart', 'frontend/test/fixtures/data.json'])
check('a changed test helper or fixture is not a test file: it is not passed, and it is named as having no row',
      rows[0]['env']['L6_FETEST'] == 'test/a/x_test.dart' and 'frontend/test/a/helper.dart' in text(notes, 'no-row') and 'frontend/test/fixtures/data.json' in text(notes, 'no-row'))
rows, notes = plan(['frontend/test/a/x_test.dart', 'frontend/test/a/gone_test.dart'], removed=['frontend/test/a/gone_test.dart'])
check('a deleted test file is never asked to run, and is named', rows[0]['env']['L6_FETEST'] == 'test/a/x_test.dart' and 'gone_test.dart' in text(notes, 'removed'))
check('no Flutter row is ever the whole suite: the mode is file or analyze, never full',
      all(r['argv'][4] in ('file', 'analyze') for rs, _ in ALL for r in rs if r['kind'].startswith('fe-')))
many = ['frontend/test/m/t%02d_test.dart' % i for i in range(45)]
rows, notes = plan(many)
check('the cap on one Flutter row: 40 entries, and the 5 left out are named', len(rows[0]['env']['L6_FETEST'].split()) == 40 and '5 left out' in text(notes, 'cap') and 't44_test.dart' in json.dumps(notes))
rows, notes = plan(many, max_fe=3)
check('the cap can be set: 3 entries, 42 left out and kept in the note', len(rows[0]['env']['L6_FETEST'].split()) == 3 and len([n for n in notes if n['kind'] == 'cap'][0]['files']) == 42)

print('# Rust rules')
rows, notes = plan(['backend/crates/sample_project-api/tests/new_thing_tests.rs'])
r = by(rows, 'a7001r')
eq(steps(r), ['T:a-new-thing|../scripts/test-lane.sh cargo test --locked -p sample_project-api --features s3,azure,test-license-injection,dev-mock-storage --no-fail-fast --test new_thing_tests -- --test-threads=1',
              'T:b-clippy-api|cargo clippy --locked -p sample_project-api --features s3,azure,test-license-injection,dev-mock-storage --all-targets -- -D warnings',
              'T:b-fmt-api|cargo fmt --check -p sample_project-api && echo FMT-OK'], 'a new test program: one --test step with lane 6\'s flags and feature list, then clippy and fmt')
eq(r['argv'][:6], ['timeout', '200', 'bash', 'queue-X-l1-rows.sh', 'a7001r', H], 'the Rust row command: queue-X-l1-rows.sh <tag> <commit> <steps>')
rows, notes = plan(['backend/crates/sample_project-api/src/a.rs', 'backend/crates/sample_project-db/src/b.rs', 'backend/crates/sample_project-db/tests/q_test.rs'])
st = steps(by(rows, 'a7001r'))
check('two crates changed: clippy and fmt name both crates together, in one step each',
      st[-2].startswith('T:b-clippy-api-db|cargo clippy --locked -p sample_project-api -p sample_project-db ') and st[-1] == 'T:b-fmt-api-db|cargo fmt --check -p sample_project-api -p sample_project-db && echo FMT-OK' and len(st) == 3)
eq(st[0], 'T:a-q|../scripts/test-lane.sh cargo test --locked -p sample_project-db --no-fail-fast --test q_test -- --test-threads=1', 'a crate with no feature list on record: no --features word, default features')
check('and a note names that crate', 'sample_project-db' in text(notes, 'features') and 'sample_project-api' not in text(notes, 'features'))
rows, notes = plan(['backend/crates/sample_project-api/src/routes/users.rs'])
check('a src change with no test file: clippy and fmt only in the Rust row, plus the gated-decide row and the scoped tests-lane row',
      len(steps(by(rows, 'a7001r'))) == 2 and [r['kind'] for r in rows] == ['l1-rows', 'gated', 'scoped-tl'])
ALLSTEPS = [s for rs, _ in ALL for r in rs if r['kind'] == 'l1-rows' for s in steps(r)]
check('NEVER a crate-wide or workspace-wide test: no step holds --tests, --workspace, --all or --lib, and every cargo test step names one --test',
      ALLSTEPS and not any(w in (' ' + s + ' ') for s in ALLSTEPS for w in (' --tests ', ' --workspace ', ' --all ', ' --lib '))
      and all(s.count(' --test ') == 1 for s in ALLSTEPS if 'cargo test' in s))
rows, notes = plan(['backend/crates/sample_project-api/tests/pr_2026_01_01_same_tests.rs', 'backend/crates/sample_project-db/tests/same_test.rs'])
labs = [s.split('|')[0] for s in steps(by(rows, 'a7001r'))]
check('two test programs with the same short name get different step labels', len(set(labs)) == len(labs) and labs[0] == 'T:a-same' and labs[1] == 'T:a-same-db')
rows, notes = plan(['backend/crates/sample_project-api/tests/t%02d.rs' % i for i in range(43)])
check('the cap on test programs in the Rust row: 40, and the 3 left out are named', len([s for s in steps(by(rows, 'a7001r')) if ' --test ' in s]) == 40 and '3 left out' in text(notes, 'cap'))
rows, notes = plan(['backend/crates/sample_project-api/tests/gone.rs'], removed=['backend/crates/sample_project-api/tests/gone.rs'])
check('a deleted test program is not asked to run; its crate still gets clippy and fmt', len(steps(by(rows, 'a7001r'))) == 2 and 'gone.rs' in text(notes, 'removed'))
try:
    G.plan(['backend/crates/sample_project-api/src/a.rs'], 7001, H, B, features={'sample_project-api': 'x; rm -rf /'})
    check('a feature list with a shell character is refused', False)
except ValueError:
    check('a feature list with a shell character is refused', True)

print('# the scoped tests-lane row and the gated row')
rows, notes = plan(['backend/crates/sample_project-db/src/b.rs'], gated=[])
check('the gated read gave none: no gated row, and it is said', not any(r['kind'] == 'gated' for r in rows) and 'gave none' in text(notes, 'gated'))
tl = by(rows, 'a7001tls')
check('a backend crate file changed: the scoped tests-lane row, with the base commit in its step', tl is not None and ('B=%s;' % B) in tl['argv'][5] and '@BASE@' not in tl['argv'][5])
rows, notes = plan(['backend/crates/a-crate/src/x.rs'], gated=['a-crate[f1]', 'b-crate[f2,f3]'])
eq(by(rows, 'gated7001')['env']['L6_GATED_ONLY'], '^T:(a-crate\\[f1\\]|b-crate\\[f2,f3\\])$', 'two gated labels: one pattern that names both and nothing else; the tag suffix is the change number')
rows, notes = plan(['backend/crates/a-crate/src/x.rs'], gated=['a-crate[f1]', 'evil[$(id)]'])
check('a gated label that is not plain is left out with a note, never passed', '$(id)' not in json.dumps(rows) and 'gated label' in text(notes, 'unsafe-name') and by(rows, 'gated7001')['env']['L6_GATED_ONLY'] == '^T:a-crate\\[f1\\]$')
rows, notes = plan(['backend/crates/sample_project-api/src/a.rs'], base=None, gated=None)
check('no base commit known: the gated row and the scoped tests-lane row are left out, each with a note; the Rust row stays',
      [r['kind'] for r in rows] == ['l1-rows'] and 'needs the base commit' in text(notes, 'gated') and 'needs the base commit' in text(notes, 'tests-lane'))
rows, notes = plan(['backend/crates/sample_project-api/src/a.rs', 'backend/Cargo.lock'], gated=[])
check('backend/Cargo.lock changed: NO scoped tests-lane row (the script would run the whole backend), said, and the file is named as having no row',
      not by(rows, 'a7001tls') and 'WHOLE backend' in text(notes, 'tests-lane') and 'backend/Cargo.lock' in text(notes, 'no-row'))
rows, notes = plan(['backend/crates/sample_project-api/src/a.rs', 'backend/Cargo.toml'], gated=None)
check('backend/Cargo.toml changed: no gated row either (lane 6\'s command would run every gated row)', not any(r['kind'] in ('gated', 'scoped-tl') for r in rows) and 'EVERY feature-gated row' in text(notes, 'gated'))
eq(G.tl_hint_expected(['frontend/test/a_test.dart', 'docs/x.md']), 'tlscope=none', 'the hint expected from a file list with no backend crate: tlscope=none')
eq(G.tl_hint_expected(['backend/crates/x/src/a.rs']), 'capped', 'the hint expected when a backend crate file changed: capped')
rows, notes = plan(['frontend/test/a_test.dart'])
check('no backend crate file: no scoped tests-lane row, no gated row, no Rust row', [r['kind'] for r in rows] == ['fe-file'])

print('# what gets no row')
rows, notes = plan(['docs/a.md', 'Documentation/b.html'], docs_verdict=(True, 'DOCS-ONLY aaaaaaaa base=main'))
check('documentation only by lane 6\'s verdict: no row, and "documentation checks only"', rows == [] and 'documentation checks only' in text(notes, 'docs-only') and kinds(notes) == ['docs-only'])
rows, notes = plan(['docs/a.md', 'Documentation/b.html'])
check('documentation only by the file list, verdict not asked: no row, said that lane 6\'s rule was not asked', rows == [] and 'was not asked' in text(notes, 'docs-not-asked') and 'no-row' not in kinds(notes))
rows, notes = plan(['docs/a.md'], docs_verdict=(False, 'LAUNCH aaaaaaaa not link-safe'))
check('documentation files, but lane 6\'s verdict keeps its rows: the files are named as having no row (the warning note)', rows == [] and 'docs/a.md' in text(notes, 'no-row') and 'rows stay' in text(notes, 'docs-keeps-rows'))
rows, notes = plan(['docs/a.md', 'Documentation/b.html'], is_doc=None)
check('lane 6\'s definition not on hand: the program has no definition of its own, so the files are named as having no row', rows == [] and 'docs/a.md' in text(notes, 'no-row'))
rows, notes = plan(['docs/a.md'], docs_verdict=(True, 'x'), arm=[{'key': 'scripts/a.sh', 'rc': 1, 'cargo_blocked': 1, 'tail': ''}])
check('documentation only with a cargo-blocked check: still no row (lane 6\'s commands launch nothing for it), and it is said', rows == [] and 'scripts/a.sh' in text(notes, 'arm-blocked-docs'))
rows, notes = plan(['e2e/standalone/x.spec.ts', 'e2e/helpers/api.ts'])
check('end-to-end files only: no row, named, "nothing more runnable"', rows == [] and '(end-to-end)' in text(notes, 'not-run-on-train') and 'nothing' in kinds(notes) and 'no-row' not in kinds(notes))
for p, word in (('.claude/skills/a.md', '.claude'), ('bench/x/run.sh', 'bench'), ('tests/embed/run.sh', 'tests/embed'), ('MCP-chrome-testing/a.md', 'MCP-chrome-testing'),
                ('some/where/uv.lock', 'lock and manifest files'), ('x/package.json', 'lock and manifest files'), ('.flutter-pub-cache/a', 'lock and manifest files')):
    rows, notes = plan([p])
    check('named, no row: %s (%s)' % (p, word), rows == [] and ('(%s)' % word) in text(notes, 'not-run-on-train') and p in text(notes, 'not-run-on-train') and 'no-row' not in kinds(notes))
rows, notes = plan(['scripts/new-gate.sh', 'frontend/test/a_test.dart', 'chat/lib/x.ts'])
eq(text(notes, 'no-row'), 'files this step has no row for: scripts/new-gate.sh, chat/lib/x.ts', 'an unknown path: no row for it, and the note the watchdog will warn on names it')
check('the row for the known file is still planned', [r['name'] for r in rows] == ['gfe7001'])
for p in ('backend/migrations/0001_x.sql', 'backend/tests/x.rs', 'tools/sampleci-ner-sidecar/Cargo.toml', 'frontend/pubspec.lock', 'frontend/web/index.html', 'README.md'):
    rows, notes = plan([p], gated=[])
    check('no row and the warning note: %s' % p, rows == [] and p in text(notes, 'no-row'))
rows, notes = plan(['frontend/test/a_test.dart', 'frontend/lib/x/a.dart', 'backend/crates/sample_project-api/src/a.rs'], gated=None, test_tree=['frontend/test/x/a_test.dart'],
                   arm=[{'key': 'scripts/g%d.sh' % i, 'rc': 1, 'cargo_blocked': 1} for i in range(12)])
check('the cap on rows for one change: 6, and the 7th row is named in a note, never dropped unseen',
      len(rows) == 6 and [r['name'] for r in rows] == ['gfe7001', 'gfa7001', 'a7001r', 'gated7001', 'a7001tls', 'gcb7001'] and 'gcb7001b' in text(notes, 'cap'))
rows, notes = plan(['frontend/test/a_test.dart', 'backend/crates/sample_project-api/src/a.rs'], gated=None, max_rows=2)
check('the cap can be set: 2 rows, the others named', len(rows) == 2 and 'gated7001 (gated), a7001tls (scoped-tl)' in text(notes, 'cap'))

print('# hostile file names')
HOSTILE = ['frontend/test/a b_test.dart', 'frontend/test/$(touch pwned)_test.dart', "frontend/test/it's_test.dart", 'frontend/test/`id`_test.dart',
           'frontend/test/-rf_test.dart', 'frontend/test/../../etc/x_test.dart', 'frontend/test/a;b_test.dart', 'frontend/test/a\nb_test.dart',
           'frontend/lib/$(id)/a.dart', 'frontend/lib/a b/c.dart',
           'backend/crates/sample_project-api/tests/$(id).rs', 'backend/crates/sample_project-api/tests/-p.rs', 'backend/crates/sample_project-api/tests/a b.rs',
           "backend/crates/sample_project-api/tests/x';id;'.rs", 'backend/crates/$(id)/src/a.rs', 'backend/crates/-Zx/src/a.rs', 'backend/crates/a b/tests/t.rs']
rows, notes = plan(HOSTILE + ['frontend/test/ok_test.dart', 'backend/crates/sample_project-api/tests/ok_tests.rs'],
                   test_tree=['frontend/test/$(id)/a_test.dart', 'frontend/test/a b/c_test.dart'], gated=[])
blob = json.dumps([r['argv'] for r in rows]) + json.dumps([r['env'] for r in rows]) + ''.join(G.launcher_line(r) for r in rows)
check('no hostile name reaches a command, an environment word or a launcher line',
      not any(w in blob for w in ('$(id)', '$(touch', '`', 'a b_test', 'a b/', 'a b.rs', "it's", ';id', 'pwned', '-rf_test', 'etc/x', '-Zx', '--test -p', 'a;b', '\\n', '\n')))
eq(by(rows, 'gfe7001')['env']['L6_FETEST'], 'test/ok_test.dart', 'the safe Flutter test beside them is still passed, alone')
eq([s for s in steps(by(rows, 'a7001r')) if ' --test ' in s],
   ['T:a-ok|../scripts/test-lane.sh cargo test --locked -p sample_project-api --features s3,azure,test-license-injection,dev-mock-storage --no-fail-fast --test ok_tests -- --test-threads=1'],
   'the safe test program beside them is still passed, alone')
check('clippy and fmt name only the safe crate', all('-p sample_project-api' in s and s.count(' -p ') == 1 for s in steps(by(rows, 'a7001r'))[-2:]))
un = [n for n in notes if n['kind'] == 'unsafe-name']
left = set(f for n in un for f in n['files'])
check('every hostile name is LEFT OUT WITH A NOTE: all 17 are named in an unsafe-name note', left == set(HOSTILE))
check('every word of every command is a plain string in a list (nothing is a shell string to evaluate)',
      all(isinstance(r['argv'], list) and all(isinstance(x, str) for x in r['argv']) and isinstance(r['env'], dict) for rs, _ in ALL for r in rs))
check('L6_FETEST never holds a word that is not a plain test/ path', all(G.SAFE_FE.match(w) for rs, _ in ALL for r in rs if r['kind'] == 'fe-file' for w in r['env']['L6_FETEST'].split()))
for bad_arg, word in ((dict(pr='86105; id'), 'pr'), (dict(head='abc'), 'head'), (dict(head=H + ';id'), 'head'), (dict(base='$(id)'), 'base'), (dict(pr=True), 'pr')):
    kw = dict(pr=7001, head=H, base=B); kw.update(bad_arg)
    try:
        G.plan(['frontend/test/a_test.dart'], kw['pr'], kw['head'], kw['base'])
        check('a %s that is not a number or a full commit is refused: %r' % (word, list(bad_arg.values())[0]), False)
    except ValueError:
        check('a %s that is not a number or a full commit is refused: %r' % (word, list(bad_arg.values())[0]), True)

print('# the standard checks that need a build host (the gate row gcb<PR>)')
A = lambda key, rc, cb=0, tail='': {'key': key, 'rc': rc, 'secs': 1, 'cargo_blocked': cb, 'tail': tail}
# What became of each check is train/lib/guests.py's classify() (the page's rules; its own cases are in test_guests.py).
s = G.GU.arm_keys([A('scripts/a.sh', 1, 2), A('scripts/b.sh', 1, 0, 'x L6-CARGO-BLOCKED y'), A('scripts/c.sh', 3, 1, 'L6-CARGO-BLOCKED'), A('scripts/d.sh', 1), A('scripts/e.sh', 0),
                   A('scripts/f.sh', 0, 1), A('scripts/g.sh', 'NOT-RUN'), A('scripts/h.sh', 'NOT-RUN', 5, 'L6-CARGO-BLOCKED'), A('scripts/i.sh', 'weird'), A('scripts/j.sh', None), 'junk', {'rc': 1},
                   A('scripts/k.sh', True, 1), A('scripts/l.sh', 0, 0, 'L6-CARGO-BLOCKED'), A('scripts/m.sh', 2, '3')])
eq(s['blocked'], ['scripts/a.sh', 'scripts/b.sh', 'scripts/c.sh', 'scripts/m.sh'], 'cargo-blocked: a result that is not 0 with the count, with the marker alone, or with both (the page\'s rule: a count written as text counts too)')
eq(s['failed'], ['scripts/d.sh', ''], 'a result that is not 0 with no count and no marker is a real failure (the page\'s rule: also for an item with no key)')
eq(s['not_run'], ['scripts/g.sh', 'scripts/h.sh', 'scripts/i.sh', 'scripts/j.sh', 'scripts/k.sh'], 'NOT-RUN is not-run, also when cargo was blocked (the page\'s rule: so is any other word, no result, or true)')
eq(s['passed_blocked'], ['scripts/f.sh', 'scripts/l.sh'], 'result 0 with cargo blocked is kept apart')
eq(s['unread'], 1, 'an item that is not a {...} at all is counted as unread (the page\'s rule: every other item is in a class)')
rows, notes = plan(['docs/a.md', 'x.txt'], arm=[A('scripts/a.sh', 1, 2), A('scripts/b.py --check', 1, 1), A('scripts/d.sh', 1), A('scripts/g.sh', 'NOT-RUN'), A('scripts/f.sh', 0, 1)])
r = by(rows, 'gcb7001')
eq(r['argv'] if r else None, ['timeout', '200', 'bash', 'queue-X-gaterow.sh', H, 'gcb7001', 'scripts/a.sh scripts/b.py+--check'], 'ONE gate row of exactly the cargo-blocked scripts; a script\'s argument is joined with +')
eq((r['pick'], r['env'], r['needs_db']) if r else None, ({'tag': 'gcb7001', 'pr': 7001, 'db': 0}, {'L6_SLOT': None, 'SLOTPICK_DB': '0', 'L6_ENV_U': '1'}, False), 'picked and launched as lane 6 launches a gate row (pick <tag> <PR> 0, SLOTPICK_DB=0)')
check('the real failure is not run again: "failed in the standard checks; for its author"', 'failed in the standard checks; for its author: scripts/d.sh' in text(notes, 'arm-failed') and 'scripts/d.sh' not in json.dumps(rows))
check('the NOT-RUN check is not planned by this rule, and is listed', 'scripts/g.sh' in text(notes, 'arm-not-run') and 'scripts/g.sh' not in json.dumps(rows))
check('the check that passed with cargo blocked is named and not run again', 'scripts/f.sh' in text(notes, 'arm-passed-blocked') and 'scripts/f.sh' not in json.dumps(rows))
rows, notes = plan(['x.txt'], arm=[A('bench/clearance-leak/run.sh selftest', 1), A('scripts/d.sh', 1)], known={'bench/clearance-leak/run.sh selftest': 'being fixed on main'})
check('a failed check on the list of checks that fail on main too is said so, not charged to the author, and not run again',
      'bench/clearance-leak/run.sh selftest' in text(notes, 'arm-main-red') and 'not charged to this change' in text(notes, 'arm-main-red')
      and text(notes, 'arm-failed') == 'failed in the standard checks; for its author: scripts/d.sh' and rows == [])
rows, notes = plan(['x.txt'], arm=G.GU.classify([A('scripts/a.sh', 1, 1), A('scripts/d.sh', 1)]))
check('plan() takes the shared classifier\'s answer as well as the raw list', by(rows, 'gcb7001')['argv'][6] == 'scripts/a.sh' and 'scripts/d.sh' in text(notes, 'arm-failed'))
rows, notes = plan(['x.txt'], arm=[A('scripts/g%02d.sh' % i, 1, 1) for i in range(20)])
eq([(r['name'], len(r['argv'][6].split())) for r in rows], [('gcb7001', 9), ('gcb7001b', 9), ('gcb7001c', 2)], 'past nine scripts the gate row is split: 9, 9 and 2')
check('no script is lost or doubled in the split', sorted(w for r in rows for w in r['argv'][6].split()) == ['scripts/g%02d.sh' % i for i in range(20)])
rows, notes = plan(['x.txt'], arm=[A('scripts/a.sh', 1, 1), A('scripts/a.sh', 1, 1)])
eq(by(rows, 'gcb7001')['argv'][6], 'scripts/a.sh', 'the same key twice is one script in the row')
BADKEYS = ['scripts/a.sh; rm -rf /', 'scripts/$(id).sh', 'scripts/a.sh `id`', '-rf scripts/a.sh', '../scripts/a.sh', 'scripts/../../x.sh', '/etc/passwd.sh', 'scripts/a.sh  --two-spaces',
           'bench/clearance-leak/run.sh selftest', 'L9:check-migration-order.sh', 'scripts/a.sh --x=$(id)', 'scripts/a.sh\nscripts/b.sh', 'scripts/a', ' scripts/a.sh', "scripts/a.sh 'x'", 'scripts/a.sh a|b']
rows, notes = plan(['x.txt'], arm=[A(k, 1, 1) for k in BADKEYS] + [A('scripts/ok.sh --self-test', 1, 1)])
eq([r['argv'][6] for r in rows], ['scripts/ok.sh+--self-test'], 'hostile or odd arm keys: only the plain script path with plain arguments is passed')
check('each key that is not plain is left out WITH A NOTE, never passed', set([n for n in notes if n['kind'] == 'unsafe-name'][0]['files']) == set(BADKEYS))
for k in BADKEYS:
    check('gate_token refuses %r' % k, G.gate_token(k) is None)
eq([G.gate_token(k) for k in ('scripts/a.sh', 'scripts/b.py --check', 'Documentation/verification/check-anchors.py', 'scripts/c.sh+--self-test', 'scripts/train2.py --selftest x/y.z')],
   ['scripts/a.sh', 'scripts/b.py+--check', 'Documentation/verification/check-anchors.py', 'scripts/c.sh+--self-test', 'scripts/train2.py+--selftest+x/y.z'], 'gate_token: the arm\'s key as lane 6\'s gate command takes it')
rows, notes = plan(['x.txt'], arm=[A('scripts/a.sh', 1, 1, 'SECRET-TAIL-TEXT L6-CARGO-BLOCKED more'), A('scripts/d.sh', 1, 0, 'OTHER-TAIL-TEXT')])
check('tail text is never copied anywhere: not into a row, not into a note', 'TAIL-TEXT' not in json.dumps([rows, notes]) and by(rows, 'gcb7001') is not None)
rows, notes = plan(['x.txt'], arm=None)
check('no arm result at all: no gate row and no arm note', not any(r['kind'] == 'gate-cargo-blocked' for r in rows) and not any(k.startswith('arm-') for k in kinds(notes)))
rows, notes = plan(['x.txt'], arm=[A('scripts/a.sh', 1, 1)], max_gates=1)
check('every gate row passes lane 6\'s own allow-list for its three words (commit 40 hex, tag, script list)',
      all(G.SHA40.match(r['argv'][4]) and G.re.match(r'^[A-Za-z0-9_-]{1,64}$', r['argv'][5]) and all(G.GATE_SCRIPT.match(w.split('+')[0]) for w in r['argv'][6].split())
          for rs, _ in ALL for r in rs if r['kind'] == 'gate-cargo-blocked'))

# ---------------------------------------------------------------------------------------------------------------------
print('# eligibility')
OKC = {'pr': 86075, 'head': H, 'state': 'OPEN', 'draft': 0, 'labels': '["train"]', 'author': 'guest-contributor-SampleCompany', 'head_since': 1000}
ok, why = G.eligible(OKC, 2000, True, False)
check('an open guest change with the train label, ready, not held, admitted, standard checks newer than its commit, not launched: eligible', ok is True and 'not launched before' in why)
check('the label train2 counts as a train label', G.eligible(dict(OKC, labels='["train2"]'), 2000, True, False)[0])
check('labels as a list work as the store\'s JSON text does', G.eligible(dict(OKC, labels=['x', 'train']), 2000, True, False)[0])
for name, ch, args, word in (
        ('a merged change', dict(OKC, state='MERGED'), (2000, True, False), 'not open'),
        ('a closed change', dict(OKC, state='CLOSED'), (2000, True, False), 'not open'),
        ('a fleet author (demo-maintainer)', dict(OKC, author='demo-maintainer'), (2000, True, False), 'fleet'),
        ('a robot author (dependabot[bot])', dict(OKC, author='dependabot[bot]'), (2000, True, False), 'robot'),
        ('a robot author as the store writes it (app/dependabot)', dict(OKC, author='app/dependabot'), (2000, True, False), 'robot'),
        ('no author on record', dict(OKC, author=None), (2000, True, False), 'not known'),
        ('no train label', dict(OKC, labels='["bug"]'), (2000, True, False), 'no train label'),
        ('no label at all', dict(OKC, labels='[]'), (2000, True, False), 'no train label'),
        ('labels that are not JSON', dict(OKC, labels='train'), (2000, True, False), 'no train label'),
        ('a draft', dict(OKC, draft=1), (2000, True, False), 'draft'),
        ('a hold label', dict(OKC, labels='["train", "hold"]'), (2000, True, False), 'hold label'),
        ('a hold label with a word before it (train-hold)', dict(OKC, labels='["train", "train-hold"]'), (2000, True, False), 'hold label'),
        ('not admitted by guest intake at this commit', OKC, (2000, False, False), 'guest intake has not admitted'),
        ('no result of the standard checks', OKC, (None, True, False), 'no result yet'),
        ('a result of the standard checks older than the commit', OKC, (999, True, False), 'no result newer than this commit'),
        ('a result written in the same second as the commit appeared', OKC, (1000, True, False), 'no result newer than this commit'),
        ('no time on record for the commit', dict(OKC, head_since=None), (2000, True, False), 'no result newer than this commit'),
        ('already planned and launched at this commit', OKC, (2000, True, True), 'already planned and launched'),
        ('no commit on record', dict(OKC, head=''), (2000, True, False), 'commit is not known')):
    ok, why = G.eligible(ch, *args)
    check('not eligible, alone: %s -> "%s"' % (name, why), ok is False and word in why and ';' not in why)
RES = lambda when, head='', ok=True: dict({'ok': ok, 'when': when, 'head': head}, run=1, passed=1, failed=[], skipped=0)
check('the arm\'s own log decides when it names a commit: a result file OLDER than the commit counts when the log names this commit', G.eligible(OKC, RES(999, H[:8]), True, False)[0] is True)
ok, why = G.eligible(OKC, RES(2000, 'deadbeef'), True, False)
check('and a result file newer than the commit does NOT count when the log names another commit', ok is False and 'no result newer than this commit' in why)
ok, why = G.eligible(OKC, RES(2000, ok=False), True, False)
check('a result file that could not be read is not a result: not eligible, and it is said', ok is False and why == 'the record of its standard checks could not be read')
check('with the shared reader\'s answer and no log, the time decides as before', G.eligible(OKC, RES(2000), True, False)[0] is True and G.eligible(OKC, RES(1000), True, False)[0] is False)
ok, why = G.eligible(dict(OKC, draft=1, author='demo-maintainer'), None, False, True)
check('every failed condition is named, not only the first', ok is False and why.count(';') == 4)
check('the fleet list can be given: a second fleet login is not a guest', G.eligible(dict(OKC, author='Second-Fleet'), 2000, True, False, fleet=('demo-maintainer', 'second-fleet'))[0] is False
      and G.eligible(OKC, 2000, True, False, fleet=('demo-maintainer', 'second-fleet'))[0] is True)
r = subprocess.run([sys.executable, '-B', '-c', 'import importlib.util,sys\ns=importlib.util.spec_from_file_location("g",sys.argv[1]);g=importlib.util.module_from_spec(s);s.loader.exec_module(g)\n'
                    'print(g.eligible({"pr":1,"head":"a"*40,"state":"OPEN","draft":0,"labels":["train"],"author":"guest-contributor-SampleCompany","head_since":1},2,True,False)[0])', PROG],
                   capture_output=True, text=True, env=dict(os.environ, TRAIN_FLEET_AUTHORS='guest-contributor-SampleCompany'))
eq(r.stdout.strip(), 'False', 'TRAIN_FLEET_AUTHORS is read from the environment: an author named there is the fleet\'s own')

# ---------------------------------------------------------------------------------------------------------------------
print('# the command line and the reads, against temp folders only')
T = tempfile.mkdtemp()
r = subprocess.run([sys.executable, '-B', PROG, '--launch'], capture_output=True, text=True, env=dict(os.environ, TRAIN_V3_STATE=os.path.join(T, 'nowhere'), TRAIN_RR=os.path.join(T, 'nowhere')))
check('--launch refuses: not 0, and it says launching is not enabled and the observer says when', r.returncode != 0 and 'launching is not enabled in this build; the observer says when' in r.stderr and r.stdout == '')
r = subprocess.run([sys.executable, '-B', PROG, '--launch', '--dry', '--pr', '86105'], capture_output=True, text=True, env=dict(os.environ, TRAIN_V3_STATE=os.path.join(T, 'nowhere'), TRAIN_RR=os.path.join(T, 'nowhere')))
check('--launch refuses also beside --dry, before it reads anything', r.returncode != 0 and 'Nothing was launched' in r.stderr and r.stdout == '')
check('the program holds no call that could launch: no systemd-run, no ssh, no slotpick call, and it runs no queue-X script',
      not any(w in open(PROG).read() for w in ('systemd-run', 'ssh ', 'bh.sh', 'os.system', 'shell=True', "['bash'", 'Popen')))

RRT = os.path.join(T, 'rr'); os.makedirs(os.path.join(RRT, 'guest-state')); HA = os.path.join(T, 'arm_worker'); os.makedirs(HA); CACHE = os.path.join(T, 'cache'); os.makedirs(CACHE)
open(os.path.join(RRT, 'guest-state', 'armed-86105-%s' % HEAD[86105][:8]), 'w').write('worker_a\n')
check('admitted: guest intake\'s file for this change and commit is there', G.admitted(86105, HEAD[86105], RRT) is True)
check('admitted: no file for another commit of the same change, or for another change', G.admitted(86105, 'c' * 40, RRT) is False and G.admitted(86075, HEAD[86105], RRT) is False and G.admitted(86105, 'short', RRT) is False)
json.dump([{'key': 'scripts/old.sh', 'rc': 0}], open(os.path.join(HA, 'l6-86105-res-worker_a-par.json'), 'w')); os.utime(os.path.join(HA, 'l6-86105-res-worker_a-par.json'), (5000, 5000))
json.dump(ARM[86099], open(os.path.join(HA, 'l6-86105-res-worker_b-par.json'), 'w')); os.utime(os.path.join(HA, 'l6-86105-res-worker_b-par.json'), (6000, 6000))
json.dump([], open(os.path.join(HA, 'l6-861050-res-worker_a-par.json'), 'w'))
res = G.GU.read_arm_full(86105, HA)                  # the shared reader (train/lib/guests.py); the planner has none of its own
check('arm_result: the newest result file of the change, by when it was written', res['when'] == 6000 and [k for k, _ in res['checks']] == [x['key'] for x in ARM[86099]])
check('arm_result: none for a change with no file', G.GU.read_arm_full(86075, HA) is None)
open(os.path.join(HA, 'l6-7-res-x-par.json'), 'w').write('{not json')
check('arm_result: a file that cannot be parsed gives its time and no list', G.GU.read_arm_full(7, HA)['ok'] is False and G.GU.read_arm_full(7, HA)['when'] is not None)

calls = []


class R:
    def __init__(self, rc, out): self.returncode, self.stdout, self.stderr = rc, out, ''


def fake_gh(argv, **kw):
    calls.append(argv)
    return R(0, '\n'.join(json.dumps({'s': s, 'f': p}) for s, p in FILES['86078']) + '\n')


files, gone, src = G.file_list(86078, HEAD[86078], CACHE, gh=fake_gh)
check('file_list: one GitHub read, of the change\'s files only', len(calls) == 1 and calls[0][1:3] == ['api', 'repos/ExampleOrg/sample_project/pulls/86078/files'] and '--paginate' in calls[0] and src == 'GitHub')
check('file_list: the paths and the deleted ones', files == [p for _, p in FILES['86078']] and gone == {'.flutter-pub-cache/hosted/pub.dev/node_preamble-2.0.2/yarn.lock'})
files2, gone2, src2 = G.file_list(86078, HEAD[86078], CACHE, gh=fake_gh)
check('file_list: the second read comes from the cache, with no GitHub call', len(calls) == 1 and files2 == files and gone2 == gone and src2 == 'the cache')
check('file_list: GitHub unreadable is said, never an empty list', G.file_list(1, H, None, gh=lambda a, **k: R(1, ''))[0] is None and 'could not be read' in G.file_list(1, H, None, gh=lambda a, **k: R(1, ''))[2])
check('file_list: an answer that is not the expected lines is said', G.file_list(1, H, None, gh=lambda a, **k: R(0, 'not json\n'))[0] is None)
check('base_commit: a base name with odd characters is never given to git', G.base_commit(H, 'main; id', os.path.join(T, 'no-clone')) is None and G.base_commit(H, '../x', os.path.join(T, 'no-clone')) is None)
check('base_commit and test_tree: a clone that is not there gives None, not an error', G.base_commit(H, 'main', os.path.join(T, 'no-clone')) is None and G.test_tree(H, os.path.join(T, 'no-clone')) is None)
check('gated_read: no calculator on hand gives None and says so', G.gated_read(B, H, RRT, os.path.join(T, 'no-clone'))[0] is None)

check('load_is_doc: no script in the folder gives None', G.load_is_doc(os.path.join(T, 'nowhere')) is None)
open(os.path.join(RRT, 'docs_no_rows.py'), 'w').write('CALLS = []\ndef no_rows_files(files):\n    CALLS.append(list(files))\n    return bool(files) and all(f.startswith("manual/") for f in files)\n')
fn = G.load_is_doc(RRT)
check('load_is_doc: the answer is the SCRIPT\'s own function, asked one path at a time (a made-up rule here: only manual/ is documentation)',
      fn is not None and fn('manual/a.txt') is True and fn('docs/a.md') is False)
check('load_is_doc: the load leaves no __pycache__ in lane 6\'s folder', not os.path.exists(os.path.join(RRT, '__pycache__')))
open(os.path.join(RRT, 'docs_no_rows.py'), 'w').write('import sys\nprint("DOCS-ONLY " + sys.argv[1][:8] + " base=main" if sys.argv[1].startswith("a") else "LAUNCH " + sys.argv[1][:8] + " not link-safe")\nsys.exit(0 if sys.argv[1].startswith("a") else 1)\n')
check('docs_ask: the script\'s own exit code and line are the verdict', G.docs_ask('a' * 40, 7, RRT) == (True, 'DOCS-ONLY aaaaaaaa base=main') and G.docs_ask('c' * 40, 7, RRT) == (False, 'LAUNCH cccccccc not link-safe'))
check('docs_ask: no script is "rows stay", never "documentation only"', G.docs_ask('a' * 40, 7, os.path.join(T, 'nowhere'))[0] is False)
SRC = open(PROG).read()
check('the planner does not import the page\'s module any more: who is a guest and the arm\'s checks come from train/lib/guests.py',
      'live' not in sys.modules and "'live.py'" not in SRC and 'import live' not in SRC and 'import guests as GU' in SRC and G.GU.__file__.endswith(os.path.join('lib', 'guests.py')))
check('the planner holds no classifier and no reader of the arm\'s results of its own', 'L6-CARGO-BLOCKED' not in SRC and ".get('cargo_blocked')" not in SRC and ".get('rc')" not in SRC and 'l6-%d-res' not in SRC and 'def arm_' not in SRC)
check('the program holds no documentation pattern of its own (the one line that names Documentation is lane 6\'s allow-list of gate script folders)',
      [l for l in SRC.splitlines() if 'Documentation' in l and not l.startswith('GATE_SCRIPT = ')] == [] and 'docs-at-once' not in SRC and "'docs/'" not in SRC and 'DOCS_RE' not in SRC)

# The whole dry run against a temp store, temp folders and the cache: no network, nothing live.
ST = os.path.join(T, 'state'); os.makedirs(ST)
db = sqlite3.connect(os.path.join(ST, 'state.db'))
db.execute('create table changes (pr integer primary key, head text, base text, draft integer, state text, labels text, author text, head_since integer, first_seen integer)')
db.executemany('insert into changes values (?,?,?,?,?,?,?,?,?)', [
    (86105, HEAD[86105], 'main', 0, 'OPEN', '["train"]', 'guest-contributor-SampleCompany', 5500, 5500),
    (86078, HEAD[86078], 'main', 0, 'OPEN', '["train"]', 'guest-contributor-SampleCompany', 5500, 5500),
    (15000, 'd' * 40, 'main', 0, 'OPEN', '["train"]', 'demo-maintainer', 1, 1),
    (85001, 'e' * 40, 'main', 0, 'OPEN', '["train"]', 'app/dependabot', 1, 1),
    (85002, 'f' * 40, 'main', 0, 'MERGED', '["train"]', 'guest-contributor-SampleCompany', 1, 1)])
db.commit(); db.close()
open(os.path.join(CACHE, '86105-%s.files' % HEAD[86105][:8]), 'w').write('\n'.join(json.dumps({'s': s, 'f': p}) for s, p in FILES['86105']) + '\n')
open(os.path.join(RRT, 'docs_no_rows.py'), 'w').write('def no_rows_files(files):\n    return bool(files) and all(f.startswith(("docs/", "Documentation/")) for f in files)\n')
G.STATE, G.RR, G.ARM_WORKER, G.CLONE, G.GH_CWD = ST, RRT, HA, os.path.join(T, 'no-clone'), T
try:
    c = G.open_store(os.path.join(T, 'missing.db')); c.execute('select 1 from changes'); c.close(); opened = True
except sqlite3.Error:
    opened = False
check('the store is opened read-only: a store that is not there is an error, never a new file', opened is False and not os.path.exists(os.path.join(T, 'missing.db')))
c = G.open_store(os.path.join(ST, 'state.db'))
try:
    c.execute("update changes set state = 'CLOSED'"); wrote = True
except sqlite3.Error:
    wrote = False
c.close()
check('the store is opened read-only: a write through that handle is refused', wrote is False)
before = sorted(os.listdir(ST))
out = io.StringIO()
with contextlib.redirect_stdout(out):
    rc = G.main(['--dry', '--cache', CACHE, '--json', os.path.join(T, 'plan.json')])
o = out.getvalue()
check('the dry run ends 0 and says it launches nothing', rc == 0 and 'nothing is launched' in o.splitlines()[0])
check('the dry run lists the open guest changes only: not the fleet\'s, not a robot\'s, not a merged one', '#86105 ' in o and '#86078 ' in o and '#85000' not in o and '#85001' not in o and '#85002' not in o)
check('#86105 in the temp store is ELIGIBLE (admitted, and a result newer than its commit)', any(l.startswith('#86105 108af324 by guest-contributor-SampleCompany: ELIGIBLE:') for l in o.splitlines()))
check('#86078 in the temp store is NOT ELIGIBLE, and both reasons are said', any(l.startswith('#86078 ') and 'NOT ELIGIBLE' in l and 'guest intake has not admitted' in l and 'no result yet' in l for l in o.splitlines()))
check('it prints the size of the file list, the rows as launcher lines, and the notes', 'files changed: 41 (from the cache)' in o and L1483_FE in o and L1483_RUST in o and 'notes:' in o)
check('with no clone to read, it says the gated rows and the base are not known, and plans no row that needs the base',
      'base commit: not known here' in o and 'needs the base commit' in o and 'nltl 86105' not in o)
check('the dry run writes nothing into the store folder', sorted(os.listdir(ST)) == before)
J = json.load(open(os.path.join(T, 'plan.json')))
check('--json writes the plan: mode dry, each change with its eligibility, rows (argv as a list, env as a map) and notes',
      J['mode'] == 'dry' and [c['pr'] for c in J['changes']] == [86078, 86105] and J['changes'][1]['eligible'] is True
      and isinstance(J['changes'][1]['rows'][0]['argv'], list) and isinstance(J['changes'][1]['rows'][0]['env'], dict) and J['changes'][1]['notes'])
out = io.StringIO()
with contextlib.redirect_stdout(out):
    rc = G.main(['--pr', '15000', '--cache', CACHE])
check('--pr of a fleet change: shown as NOT ELIGIBLE with the reason; with no file list on hand and no GitHub here it says no plan',
      'NOT ELIGIBLE' in out.getvalue() and 'fleet' in out.getvalue() and 'no plan:' in out.getvalue())
out = io.StringIO()
with contextlib.redirect_stdout(out):
    rc = G.main(['--pr', '99999'])
check('--pr of a change the store does not hold: said', 'is not in the train\'s store' in out.getvalue())
a1, a2 = io.StringIO(), io.StringIO()
with contextlib.redirect_stdout(a1):
    G.main(['--pr', '86105', '--cache', CACHE])
with contextlib.redirect_stdout(a2):
    G.main(['--dry', '--pr', '86105', '--cache', CACHE])
check('--dry is the default: the same lines with and without the word', a1.getvalue() == a2.getvalue() and '#86105 ' in a1.getvalue())

print('%d failed' % bad if bad else 'all passed')
sys.exit(1 if bad else 0)

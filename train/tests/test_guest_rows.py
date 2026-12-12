#!/usr/bin/env python3
"""test_guest_rows.py: the planner of a guest change's own test rows (train/bin/guest_rows.py).

No network, no live store, no live folder: every read goes to a temp folder made here. The file lists of the six guest
changes open on 9 Dec 2026 are kept below as GitHub returned them, and lane 6's hand-written launcher lines for four of
them (launchers 1475, 1483 and 1490) are kept byte for byte: they are the oracle.
GUEST_ROWS_UNDER_TEST names another copy of the program to test (the planted-fault runner uses it)."""
import importlib.util, io, json, os, re, shlex, shutil, sqlite3, subprocess, sys, tempfile, contextlib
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
API_HAND = 's3,azure,test-license-injection,dev-mock-storage'             # lane 6's hand list in launcher 1483
# The product's OWN feature lists, as its scripts/check-tests-lane.sh --print-features gave them on 9 Dec 2026. The test
# passes them in, as the program's reads layer does; the program holds no table.
FEATS = {'sample_project-api': API_HAND + ',test-harness', 'sample_project-db': '', 'sample_project-arrow-flight': 'engine', 'sample_project-iceberg': '', 'sample_project-policy': ''}
# Lane 6's published tests-lane step (rr/nltl-step.txt): launcher 1483's step with the base written as @B@. Made HERE from
# the launcher line; the program keeps no copy of this text and gets it as an input.
NLTL = re.search(r"^nltl 86105 \$H a86105tls \$B '(.*)' &$", L1483_TL).group(1).replace(BASE[86105], '@B@')
T_LIB = 'a-sample_project-api.pr_2026_12_09_transfer_personal_library_tests'  # the step label of #86105's new test: crate and program


def plan(files, pr=7001, head=H, base=B, **kw):
    kw.setdefault('is_doc', is_doc)
    kw.setdefault('features', FEATS)
    kw.setdefault('tl_step', NLTL)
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


def labels(row):
    return [s.split('|', 1)[0] for s in steps(row)]


# ---------------------------------------------------------------------------------------------------------------------
print('# the four changes lane 6 placed by hand')
check('the published step made here is one line with the base once as @B@, and holds no commit', G.tl_step_ok(NLTL) and BASE[86105] not in NLTL and len(NLTL) == 814)
rows, notes = real(86075)
eq([r['name'] for r in rows], ['gfe86075'], '#86075: one row, the Flutter file row gfe86075')
eq(rows[0]['env'].get('L6_FETEST'), 'test/features/admin/sso_directory_sync_no_mappings_confirm_test.dart test/features/users/own_email_proof_dialog_test.dart',
   '#86075: exactly the two changed test files, relative to frontend/, as lane 6 wrote them')
eq(rows[0]['argv'], ['timeout', '14400', 'bash', 'queue-X-fe.sh', 'file', HEAD[86075]], '#86075: the command is queue-X-fe.sh file <commit>, as a list')
eq(G.launcher_line(rows[0]), '( H=%s; TP=gfe86075; ' % HEAD[86075] + L1475_86075 + ' ) &',
   '#86075: the line is lane 6\'s launcher 1475 line byte for byte, inside "( H=<commit>; TP=gfe86075; ... ) &" (a reasoned difference, by lane 6\'s answer 1: '
   'every Flutter line carries H and TP inside its parentheses; the bare 1475 form is retired, it wrote false NOT-LAUNCHED lines)')
check('#86075: no note says a file has no row', 'no-row' not in kinds(notes))

rows, notes = real(86078, arm=ARM[86078])
eq([r['name'] for r in rows], ['gfe86078'], '#86078: one row, the Flutter file row gfe86078 (nothing for the lock and manifest files)')
eq(G.launcher_line(rows[0]), '( H=%s; TP=gfe86078; ' % HEAD[86078] + L1475_86078 + ' ) &', '#86078: lane 6\'s launcher 1475 line byte for byte, inside the H and TP form')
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
check('#86083: the kinds of file are named: browser specs and helpers by the signer\'s own pattern, the note under e2e/, MCP-chrome-testing, .claude',
      '(end-to-end browser specs and helpers: no build-host row, by ruling): e2e/helpers/api.ts, e2e/standalone/share-creator-acl.spec.ts, e2e/standalone/share-creator-clearance.spec.ts' in t
      and '(notes under e2e/): e2e/standalone/CATALOG.md' in t and '(MCP-chrome-testing)' in t and '(.claude)' in t and 'no-row' not in kinds(notes) and 'e2e-other' not in kinds(notes))
eq(sum(len(n['files']) for n in notes if n['kind'] == 'not-run-on-train'), 32, '#86083: all 32 files are kept in the notes, none dropped')

rows, notes = real(86105)
eq(sorted(r['name'] for r in rows), ['a86105r', 'a86105tls', 'gated86105', 'gfe86105'], '#86105: the four rows lane 6 placed (gatedef, a86105r, gfe86105, a86105tls), the gated one under the name gated86105')
eq(G.launcher_line(by(rows, 'gfe86105')), '( H=%s; ' % HEAD[86105] + L1483_FE[len('( '):],
   '#86105 gfe86105: lane 6\'s launcher 1483 line byte for byte, with H= put inside the parentheses (lane 6\'s answer 1)')
eq(G.launcher_line(by(rows, 'gated86105')), L1483_GATED.replace('"$EF"', EF).replace('gatedef', 'gated86105').replace('L6_TAGSFX=ef', 'L6_TAGSFX=86105'),
   '#86105 gated86105: lane 6\'s launcher 1483 line with ONE reasoned difference: the name gated86105 (L6_TAGSFX=86105), not gatedef. Lane 9: the guest verdict writer finds a row '
   'only by a name that holds the change number; "gatedef-<commit>-<slot>" holds none and would never be shown to the guest')
eq(G.launcher_line(by(rows, 'a86105tls')), L1483_TL, '#86105 a86105tls: with lane 6\'s published step, the nltl line is launcher 1483\'s byte for byte')
eq(G.launcher_line(by(rows, 'a86105r')), L1483_RUST.replace('T:a-transfer-personal-library|', 'T:%s|' % T_LIB).replace(API_HAND, API_HAND + ',test-harness'),
   '#86105 a86105r: lane 6\'s launcher 1483 line with two reasoned differences and no other: the test step\'s label names the crate and the program '
   '(lane 9: one label for each test), and the feature list is the product\'s own, test-harness included (lane 6\'s answer 3)')
r2, _ = real(86105, features=dict(FEATS, **{'sample_project-api': API_HAND}))
eq(G.launcher_line(by(r2, 'a86105r')), L1483_RUST.replace('T:a-transfer-personal-library|', 'T:%s|' % T_LIB), '#86105 a86105r: given lane 6\'s hand feature list, only the label differs from launcher 1483')
eq(by(rows, 'gated86105')['env'], {'L6_GATED_ONLY': '^T:sample_project-api\\[embedded-frontend\\]$', 'L6_TAGSFX': '86105', 'L6_SLOT': None, 'L6_ENV_U': '1'}, '#86105 gated86105: the environment words')
eq(by(rows, 'a86105r')['pick'], {'tag': 'a86105r', 'pr': 86105, 'db': 1}, '#86105 a86105r: picked as "pick a86105r 86105 1"')
check('#86105 a86105r: needs a database (SLOTPICK_DB=1)', by(rows, 'a86105r')['needs_db'] and by(rows, 'a86105r')['env'].get('SLOTPICK_DB') == '1')
eq(by(rows, 'a86105tls')['argv'], ['nltl', '86105', HEAD[86105], 'a86105tls', BASE[86105], NLTL.replace('@B@', BASE[86105])], '#86105 a86105tls: nltl P H TAG B STEP, the step being the published text with the base put in')
check('#86105 a86105tls: the hint is expected capped (crates changed) and nltl is named as the one that decides', by(rows, 'a86105tls')['hint_expected'] == 'capped' and 'nltl decides' in by(rows, 'a86105tls')['reason'])
check('#86105: the documentation and .claude files get no row and are not called unknown', 'no-row' not in kinds(notes) and 'Documentation/' in text(notes, 'docs') and '(.claude)' in text(notes, 'not-run-on-train'))
check('#86105: no analyze row (no file under frontend/lib changed), as lane 6 placed none', not by(rows, 'gfa86105'))
check('#86105: no note about features: every list was read, and an empty list (sample_project-db) is default features with nothing to say', 'features' not in kinds(notes))
rows, notes = real(86105, gated=None)
g = by(rows, 'gated86105')
check('#86105 without the gated read: a gated row that lets lane 6\'s command decide (no L6_GATED_ONLY), and it says so plainly',
      g is not None and 'L6_GATED_ONLY' not in g['env'] and g['argv'][3:] == ['queue-X-gated.sh', HEAD[86105], BASE[86105]]
      and 'gated rows: not known without the gated read; lane 6\'s command computes them at launch' in text(notes, 'gated'))
rows, notes = real(86105, tl_step=None)
tl = by(rows, 'a86105tls')
check('#86105 when lane 6\'s step file is not published: the row is planned WITHOUT a step text and marked as not launchable, with a note',
      tl is not None and tl['argv'] == ['nltl', '86105', HEAD[86105], 'a86105tls', BASE[86105]] and tl['cannot_launch'] == 'lane 6\'s step file rr/nltl-step.txt is not published'
      and 'cannot be launched yet: lane 6\'s step file rr/nltl-step.txt is not published' in text(notes, 'tests-lane')
      and G.launcher_line(tl) == '# a86105tls cannot be launched yet: lane 6\'s step file rr/nltl-step.txt is not published')

print('# the two changes with no hand oracle for their own rows')
rows, notes = real(86099, arm=ARM[86099])
eq([r['name'] for r in rows], ['a86099r', 'gated86099', 'a86099tls', 'gcb86099'], '#86099: a Rust row, a gated row, the scoped tests-lane row and the cargo-blocked gate row')
st = steps(by(rows, 'a86099r'))
eq(labels(by(rows, 'a86099r')), ['T:a-sample_project-arrow-flight-tests', 'T:a-sample_project-iceberg.pr_2026_10_28_lgs_s2_6_iceberg_stream_max_len_tests',
                                'T:a-sample_project-policy.pr_2026_06_20_column_visibility_tests', 'T:a-sample_project-policy.pr_2026_06_20_row_policy_resolver_tests',
                                'T:b-clippy-arrow-flight-db-iceberg-policy', 'T:b-fmt-arrow-flight-db-iceberg-policy'],
   '#86099 a86099r: ONE step for sample_project-arrow-flight (21 changed test programs, over six: lane 6\'s answer 5), one step each for the three others, then clippy and fmt')
check('#86099 a86099r: the one step names all 21 programs with --test, keeps --no-fail-fast and the crate\'s own feature list',
      st[0].count(' --test ') == 21 and st[0].startswith('T:a-sample_project-arrow-flight-tests|../scripts/test-lane.sh cargo test --locked -p sample_project-arrow-flight --features engine --no-fail-fast --test mcp_a5_query_engine_both_halves --test ')
      and st[0].endswith(' --test pr_2026_11_24_row_labels_mfa_tests -- --test-threads=1'))
eq(sum(s.count(' --test ') for s in st), 24, '#86099 a86099r: all 24 changed test programs are in the row, each once')
check('#86099 a86099r: the helper tests/issue_81627_fixture/mod.rs is no test program: no step, and a note', not any('issue_81627' in s for s in st) and 'issue_81627_fixture/mod.rs' in text(notes, 'helper'))
check('#86099 a86099r: clippy and fmt over the four changed crates together',
      st[-2] == 'T:b-clippy-arrow-flight-db-iceberg-policy|cargo clippy --locked -p sample_project-arrow-flight -p sample_project-db -p sample_project-iceberg -p sample_project-policy --features engine --all-targets -- -D warnings'
      and st[-1] == 'T:b-fmt-arrow-flight-db-iceberg-policy|cargo fmt --check -p sample_project-arrow-flight -p sample_project-db -p sample_project-iceberg -p sample_project-policy && echo FMT-OK')
eq(text(notes, 'no-row'), 'files this step has no row for: scripts/check-test-migration-runner.py, scripts/local-gates.tsv', '#86099: the two scripts/ files are the ones with no row')
eq(G.launcher_line(by(rows, 'gcb86099')),
   'TP=gcb86099; s=$(pick gcb86099 86099 1); [ -n "$s" ] && echo "gcb86099 :: $(res "$(L6_SLOT=$s SLOTPICK_DB=1 L6_ENV_U=1 timeout 200 bash queue-X-gaterow.sh $H gcb86099 \'scripts/governance-safety-battery.sh scripts/check-api-only-build.sh\' 2>&1)")" &',
   '#86099 gcb86099: ONE gate row of exactly the two scripts the arm could not run, whole (lane 6\'s answer 8), with a database because the battery runs cargo tests against PostgreSQL (answer 7)')
check('#86099: lane 6\'s hand line 4a22be5 (launcher 1490) was a queue-X-l1-rows.sh row of three cargo steps: a hand shortcut, by lane 6\'s own word', 'queue-X-l1-rows.sh 4a22be5' in L1490_86099 and 'queue-X-gaterow.sh' not in L1490_86099)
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
eq(G.launcher_line(by(rows, 'gfa11839')), '( H=%s; TP=gfa11839; echo "gfa11839 analyze :: $(res "$(SLOTPICK_TAGHINT=\'gfa11839 #81839\' L6_FETAG=gfa11839 L6_ENV_U=1 timeout 14400 bash queue-X-fe.sh analyze $H 2>&1 </dev/null)")" ) &' % HEAD[11839],
   '#81839 gfa11839: the analyze line in the form of lane 6\'s l4nmcfa line (launcher 1490), which carries H inside its parentheses')

# ---------------------------------------------------------------------------------------------------------------------
print('# Flutter rules')
rows, notes = plan(['frontend/lib/features/x/a.dart'], test_tree=['frontend/test/features/x/a_test.dart'])
eq([(r['name'], r['kind']) for r in rows], [('gfe7001', 'fe-file'), ('gfa7001', 'fe-analyze')], 'a lib change with no test file changed: the mirrored folder and an analyze row')
eq(rows[0]['env']['L6_FETEST'], 'test/features/x', 'the mirrored folder is passed as the folder, as lane 6 passed test/core/i18n')
check('every Flutter line carries its own H and TP inside its parentheses', all(G.launcher_line(r).startswith('( H=%s; TP=%s; echo "' % (H, r['name'])) and G.launcher_line(r).endswith(' ) &') for r in rows))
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
rows, notes = plan(['frontend/integration_test/admin_shared_stepup_test.dart', 'frontend/test/a/x_test.dart', 'frontend/integration_test/helpers/pump.dart'])
check('frontend/integration_test/*_test.dart is NOT end-to-end (lane 6): it runs through the Flutter file row like any test file, by its path under frontend/',
      rows[0]['env']['L6_FETEST'] == 'integration_test/admin_shared_stepup_test.dart test/a/x_test.dart' and 'not-run-on-train' not in kinds(notes)
      and text(notes, 'no-row') == 'files this step has no row for: frontend/integration_test/helpers/pump.dart')
rows, notes = plan(['frontend/test/a/x_test.dart', 'frontend/test/a/gone_test.dart'], removed=['frontend/test/a/gone_test.dart'])
check('a deleted test file is never asked to run, and is named', rows[0]['env']['L6_FETEST'] == 'test/a/x_test.dart' and 'gone_test.dart' in text(notes, 'removed'))
check('no Flutter row is ever the whole suite: the mode is file or analyze, never full',
      all(r['argv'][4] in ('file', 'analyze') for rs, _ in ALL for r in rs if r['kind'].startswith('fe-')))
many = ['frontend/test/m/t%02d_test.dart' % i for i in range(45)]
rows, notes = plan(many)
check('the cap on one Flutter row: 40 entries, and the 5 left out are named', len(rows[0]['env']['L6_FETEST'].split()) == 40 and '5 left out' in text(notes, 'cap') and 't44_test.dart' in json.dumps(notes))
rows, notes = plan(many, max_fe=3)
check('the cap can be set: 3 entries, 42 left out and kept in the note', len(rows[0]['env']['L6_FETEST'].split()) == 3 and len([n for n in notes if n['kind'] == 'cap'][0]['files']) == 42)
rows, notes = plan(['frontend/test/%s_test.dart' % ('x' * 5000), 'frontend/test/%s/a_test.dart' % ('y' * 290), 'frontend/test/ok_test.dart'])
check('a path over 300 characters is left out and named (a 5,000-character name; one of 303), never passed', rows[0]['env']['L6_FETEST'] == 'test/ok_test.dart' and len([n for n in notes if n['kind'] == 'unsafe-name'][0]['files']) == 2)
longs = ['frontend/test/%s/t%02d_test.dart' % ('d' * 260, i) for i in range(40)]
rows, notes = plan(longs)
got = rows[0]['env']['L6_FETEST']
check('the joined Flutter list stays under 8,000 characters: what does not fit is left out and named (lane 6: it travels in the remote command line)',
      len(got) < 8000 and len(got.split()) == 28 and 'must stay under 8000 characters: 12 left out' in text(notes, 'cap') and len([n for n in notes if n['kind'] == 'cap'][0]['files']) == 12)
check('no Flutter list in any plan here is 8,000 characters or more', all(len(r['env']['L6_FETEST']) < 8000 for rs, _ in ALL for r in rs if r['kind'] == 'fe-file'))

print('# Rust rules')
rows, notes = plan(['backend/crates/sample_project-api/tests/new_thing_tests.rs'])
r = by(rows, 'a7001r')
eq(steps(r), ['T:a-sample_project-api.new_thing_tests|../scripts/test-lane.sh cargo test --locked -p sample_project-api --features s3,azure,test-license-injection,dev-mock-storage,test-harness --no-fail-fast --test new_thing_tests -- --test-threads=1',
              'T:b-clippy-api|cargo clippy --locked -p sample_project-api --features s3,azure,test-license-injection,dev-mock-storage,test-harness --all-targets -- -D warnings',
              'T:b-fmt-api|cargo fmt --check -p sample_project-api && echo FMT-OK'], 'a new test program: one --test step with lane 6\'s flags and the product\'s own feature list, then clippy and fmt')
eq(r['argv'][:6], ['timeout', '200', 'bash', 'queue-X-l1-rows.sh', 'a7001r', H], 'the Rust row command: queue-X-l1-rows.sh <tag> <commit> <steps>')
rows, notes = plan(['backend/crates/sample_project-api/src/a.rs', 'backend/crates/sample_project-db/src/b.rs', 'backend/crates/sample_project-db/tests/q_test.rs'])
st = steps(by(rows, 'a7001r'))
check('two crates changed: clippy and fmt name both crates together, in one step each',
      st[-2].startswith('T:b-clippy-api-db|cargo clippy --locked -p sample_project-api -p sample_project-db ') and st[-1] == 'T:b-fmt-api-db|cargo fmt --check -p sample_project-api -p sample_project-db && echo FMT-OK' and len(st) == 3)
eq(st[0], 'T:a-sample_project-db.q_test|../scripts/test-lane.sh cargo test --locked -p sample_project-db --no-fail-fast --test q_test -- --test-threads=1', 'a crate whose own list is empty: no --features word, default features')
check('an empty list needs no note (lane 6\'s answer 3)', 'features' not in kinds(notes))
check('../scripts/test-lane.sh stands in front of every cargo test step (lane 6\'s answer 4)', all('|../scripts/test-lane.sh cargo test ' in s for rs, _ in ALL for r in rs if r['kind'] == 'l1-rows' for s in steps(r) if 'cargo test' in s))
rows, notes = plan(['backend/crates/sample_project-api/tests/t_tests.rs', 'backend/crates/new-crate/tests/t_tests.rs'], features={'sample_project-api': 'x'})
st = steps(by(rows, 'a7001r'))
check('a crate whose feature list could not be read: no --features word for it, and a note names it and says so',
      st[0] == 'T:a-new-crate.t_tests|../scripts/test-lane.sh cargo test --locked -p new-crate --no-fail-fast --test t_tests -- --test-threads=1'
      and 'the product\'s own feature list could not be read for new-crate:' in text(notes, 'features') and 'sample_project-api' not in text(notes, 'features'))
rows, notes = plan(['backend/crates/sample_project-api/src/a.rs'], features=None)
check('no feature list read at all: no --features word anywhere in the row, and the note says so', not any('--features' in s for s in steps(by(rows, 'a7001r'))) and 'could not be read for sample_project-api' in text(notes, 'features'))
check('the program holds no feature table of its own', 'CRATE_FEATURES' not in open(PROG).read() and 'test-license-injection' not in open(PROG).read() and "'engine'" not in open(PROG).read())
rows, notes = plan(['backend/crates/sample_project-api/src/routes/users.rs'])
check('a src change with no test file: clippy and fmt only in the Rust row, plus the gated-decide row and the scoped tests-lane row',
      len(steps(by(rows, 'a7001r'))) == 2 and [r['kind'] for r in rows] == ['l1-rows', 'gated', 'scoped-tl'])
six = ['backend/crates/sample_project-api/tests/t%d_tests.rs' % i for i in range(6)]
rows, notes = plan(six)
eq(labels(by(rows, 'a7001r'))[:6], ['T:a-sample_project-api.t%d_tests' % i for i in range(6)], 'six changed test programs in a crate: one step each (lane 6\'s answer 5)')
rows, notes = plan(six + ['backend/crates/sample_project-api/tests/t6_tests.rs', 'backend/crates/sample_project-db/tests/d_tests.rs'])
st = steps(by(rows, 'a7001r'))
eq(st[0], 'T:a-sample_project-api-tests|../scripts/test-lane.sh cargo test --locked -p sample_project-api --features s3,azure,test-license-injection,dev-mock-storage,test-harness --no-fail-fast '
          + ' '.join('--test t%d_tests' % i for i in range(7)) + ' -- --test-threads=1',
   'seven in a crate: ONE step for that crate, labelled T:a-<crate>-tests, with --no-fail-fast and every --test <name>')
eq(labels(by(rows, 'a7001r')), ['T:a-sample_project-api-tests', 'T:a-sample_project-db.d_tests', 'T:b-clippy-api-db', 'T:b-fmt-api-db'], 'the other crate, with one program, keeps its own step')
ALLSTEPS = [s for rs, _ in ALL for r in rs if r['kind'] == 'l1-rows' for s in steps(r)]
check('NEVER a crate-wide or workspace-wide test: no step holds --tests, --workspace, --all or --lib, and every cargo test step names its programs with --test',
      ALLSTEPS and not any(w in (' ' + s + ' ') for s in ALLSTEPS for w in (' --tests ', ' --workspace ', ' --all ', ' --lib '))
      and all(s.count(' --test ') >= 1 and s.count(' -p ') == 1 for s in ALLSTEPS if 'cargo test' in s))
rows, notes = plan(['backend/crates/sample_project-api/tests/pr_2026_01_01_same_tests.rs', 'backend/crates/sample_project-api/tests/pr_2025_05_05_same_tests.rs', 'backend/crates/sample_project-api/tests/same_test.rs',
                    'backend/crates/sample_project-api/tests/same.rs', 'backend/crates/sample_project-db/tests/same_test.rs', 'backend/crates/sample_project-db/tests/pr_2026_01_01_same_tests.rs'])
labs = labels(by(rows, 'a7001r'))
check('labels are UNIQUE PER TEST (lane 9: the signer keeps only the newest result for a label): two crates with the same program name, and four programs that shorten to the same word, '
      'all get different labels, each naming its crate and its whole program name', len(set(labs)) == len(labs) == 8
      and labs[:6] == ['T:a-sample_project-api.pr_2025_05_05_same_tests', 'T:a-sample_project-api.pr_2026_01_01_same_tests', 'T:a-sample_project-api.same', 'T:a-sample_project-api.same_test',
                       'T:a-sample_project-db.pr_2026_01_01_same_tests', 'T:a-sample_project-db.same_test'])
rows, notes = plan(['backend/crates/a/tests/b-tests.rs', 'backend/crates/a-b/tests/tests.rs'] + ['backend/crates/a/tests/x%d.rs' % i for i in range(7)])
labs = labels(by(rows, 'a7001r'))
check('a crate\'s one step and another crate\'s test can never share a label either (crate "a" with over six programs; crate "a-b"; a program called "tests")', len(set(labs)) == len(labs) and 'T:a-a-tests' in labs and 'T:a-a-b.tests' in labs)
check('across EVERY row planned in this file, no two steps of a row share a label', all(len(set(labels(r))) == len(labels(r)) for rs, _ in ALL for r in rs if r['kind'] == 'l1-rows'))
rows, notes = plan(['backend/crates/sampleci-inference/tests/t.rs', 'backend/crates/sync-mo/tests/t.rs', 'backend/crates/sync-mo/src/a.rs'], features={'sampleci-inference': '', 'sync-mo': ''})
labs = labels(by(rows, 'a7001r'))
check('a derived label is never one of the names with rules of their own (lane 9): none begins sampleci-inference or sync-mo, none ends +self-test, also for crates of those names',
      labs == ['T:a-sampleci-inference.t', 'T:a-sync-mo.t', 'T:b-clippy-sampleci-inference-sync-mo', 'T:b-fmt-sampleci-inference-sync-mo'])
eq([G.safe_label(x) for x in ('sampleci-inference', 'sampleci-inference-x', 'sync-mo.t', 'a-x+self-test', 'a-ok', 'sync-mo+self-test')],
   ['g-sampleci-inference', 'g-sampleci-inference-x', 'g-sync-mo.t', 'a-x+self-test-x', 'a-ok', 'g-sync-mo+self-test-x'], 'safe_label: a label that would begin or end so is changed so that it cannot')
check('in EVERY row planned in this file no label begins T:sampleci-inference or T:sync-mo, or ends +self-test',
      not any(l.startswith(('T:sampleci-inference', 'T:sync-mo')) or l.endswith('+self-test') for rs, _ in ALL for r in rs if r['kind'] == 'l1-rows' for l in labels(r)))
rows, notes = plan(['backend/crates/sample_project-api/tests/t%02d.rs' % i for i in range(43)])
check('the cap on test programs in the Rust row: 40, and the 3 left out are named', sum(s.count(' --test ') for s in steps(by(rows, 'a7001r'))) == 40 and '3 left out' in text(notes, 'cap'))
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
check('a backend crate file changed: the scoped tests-lane row, with the base commit in its step', tl is not None and ('B=%s;' % B) in tl['argv'][5] and '@B@' not in tl['argv'][5] and 'cannot_launch' not in tl)
for what, bad_step in (('no step', None), ('an empty step', ''), ('the base written twice', NLTL + ' @B@'), ('no @B@ in it', NLTL.replace('@B@', 'x')), ('a line break inside', NLTL.replace('; ', ';\n', 1)),
                       ('more than 8 KB', NLTL + ' ' * 8200), ('not text', 7)):
    rows, notes = plan(['backend/crates/sample_project-db/src/b.rs'], gated=[], tl_step=bad_step)
    tl = by(rows, 'a7001tls')
    check('a step text that is not lane 6\'s published form (%s) is "not published": the row has no step and cannot be launched' % what, tl['argv'] == ['nltl', '7001', H, 'a7001tls', B] and 'cannot_launch' in tl and 'tests-lane' in kinds(notes))
check('the program carries no copy of the step text', 'TL-PRIV' not in open(PROG).read() and 'TL_STEP' not in open(PROG).read() and 'update-ref' not in open(PROG).read())
rows, notes = plan(['backend/crates/a-crate/src/x.rs'], gated=['a-crate[f1]', 'b-crate[f2,f3]'])
eq(by(rows, 'gated7001')['env']['L6_GATED_ONLY'], '^T:(a-crate\\[f1\\]|b-crate\\[f2,f3\\])$', 'two gated labels: one pattern that names both and nothing else; the tag suffix is the change number')
rows, notes = plan(['backend/crates/a-crate/src/x.rs'], gated=['a-crate[f1]', 'evil[$(id)]'])
check('a gated label that is not plain is left out with a note, never passed', '$(id)' not in json.dumps(rows) and 'gated label' in text(notes, 'unsafe-name') and by(rows, 'gated7001')['env']['L6_GATED_ONLY'] == '^T:a-crate\\[f1\\]$')
rows, notes = plan(['backend/crates/a-crate/src/x.rs'], gated=['a-crate[f1]', '', None, 'b-crate[f2]', ''])
eq(by(rows, 'gated7001')['env']['L6_GATED_ONLY'], '^T:(a-crate\\[f1\\]|b-crate\\[f2\\])$', 'an empty label in the gated read never becomes an empty alternative')
rows, notes = plan(['backend/crates/a-crate/src/x.rs'], gated=['', None])
check('only empty labels: no gated row at all, never the pattern ^T:()$', not any(r['kind'] == 'gated' for r in rows))
PATS = [r['env']['L6_GATED_ONLY'] for rs, _ in ALL for r in rs if r['kind'] == 'gated' and 'L6_GATED_ONLY' in r['env']]
check('NEVER an empty alternative in a gated pattern (lane 6: the box\'s grep errors on "(a|)"): none of the %d patterns planned in this file holds (|, |), || or ()' % len(PATS),
      len(PATS) >= 4 and not any(w in p for p in PATS for w in ('(|', '|)', '||', '()')) and all(re.fullmatch(r'\^T:(\([^()|]+(\|[^()|]+)+\)|[^()|]+)\$', p) for p in PATS))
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

print('# lock files of workspaces inside the build trees, the names lane 9\'s readers can find, and the limits on a step')
L8 = ['backend/fuzz/Cargo.lock', 'backend/vendor/arrow-ipc/Cargo.lock', 'backend/vendor/datafusion-execution/Cargo.lock', 'backend/vendor/parquet/Cargo.lock', 'portal-auth/Cargo.lock',
      'SampleCompany/ExampleOrg-support-gateway-diag-verify/Cargo.lock', 'tools/sampleci-console/Cargo.lock', 'tools/sampleci-ctl/Cargo.lock', 'tools/sampleci-ner-sidecar/Cargo.lock', 'tools/sampleci-vendor-key-delegate/Cargo.lock']
rows, notes = plan(L8, pr=86108, gated=['sampleci-ner-sidecar[provenance,gliner-onnx]'])
eq([(r['name'], r['kind']) for r in rows], [('gated86108', 'gated'), ('glk86108', 'lock-deny')], 'the ten lock files of #86108 (9 Dec): the gated row lane 6\'s read gives, and ONE lock row')
lk = by(rows, 'glk86108')
D10 = [f[:-len('/Cargo.lock')] for f in L8]
eq(steps(lk), ['T:l-deny-%s|cargo deny --manifest-path ../%s/Cargo.toml check advisories' % (d.replace('/', '-'), d) for d in D10]
   + ['T:l-meta-%s|cargo metadata --locked --format-version 1 --manifest-path ../%s/Cargo.toml > /dev/null && echo LOCKED-OK' % (d.replace('/', '-'), d) for d in D10 if d not in ('tools/sampleci-console', 'tools/sampleci-ctl')],
   'one advisories step for each of the TEN workspaces (the product security workflow\'s own form, security.yml line 358, which checks every folder that holds a Cargo.lock; and what lane 6\'s hand row '
   'yk86108g ran), and one locked-resolve step for each of the EIGHT that do not ship (lane 6\'s recorded command); the manifest is named from backend/, where lane 6\'s row command runs a step')
eq((lk['argv'][:6], lk['pick'], lk['env'], lk['needs_db']), (['timeout', '200', 'bash', 'queue-X-l1-rows.sh', 'glk86108', H], {'tag': 'glk86108', 'pr': 86108, 'db': 0}, {'L6_SLOT': None, 'SLOTPICK_DB': '0', 'L6_ENV_U': '1'}, False),
   'the lock row goes through lane 6\'s row command with NO database (lane 6\'s answer, 9 Dec, and its own hand row ran with SLOTPICK_DB=0)')
check('the launcher line of the lock row has the form of a row line', G.launcher_line(lk).startswith("TP=glk86108; s=$(pick glk86108 86108 0); [ -n \"$s\" ] && echo \"glk86108 :: $(res \"$(L6_SLOT=$s SLOTPICK_DB=0 L6_ENV_U=1 timeout 200 bash queue-X-l1-rows.sh glk86108 $H 'T:l-deny-backend-fuzz|"))
check('none of the ten is a file "this step has no row for", and none is called "nothing on the train runs these" any more', 'no-row' not in kinds(notes) and 'not-run-on-train' not in kinds(notes) and G.no_row_files(L8, rows, notes) == [])
t = text(notes, 'lock-not-planned')
check('what lane 6 ALSO runs by hand for the shipping tools is said as its answer, not verified here, with no exact command on record: NOT planned (a build, clippy and the tests)',
      'its answer of 9 Dec 2026: not verified here' in t and 'NOT planned' in t and t.endswith('tools/sampleci-console, tools/sampleci-ctl')
      and not any(w in ' '.join(steps(lk)) for w in ('clippy', 'cargo build', 'cargo test')))
eq(G.SHIPPING_TOOLS, ('tools/sampleci-ctl', 'tools/sampleci-console'), 'the shipping tools: lane 6\'s two, in one constant')
rows, notes = plan(['backend/fuzz/Cargo.lock'])
check('a workspace that does not ship: both steps, and no note about shipping tools', 'lock-not-planned' not in kinds(notes) and labels(by(rows, 'glk7001')) == ['T:l-deny-backend-fuzz', 'T:l-meta-backend-fuzz'])
rows, notes = plan(['tools/sampleci-ctl/Cargo.lock'], gated=[])
check('a shipping tool: the advisories step only, and the note', labels(by(rows, 'glk7001')) == ['T:l-deny-tools-sampleci-ctl'] and 'lock-not-planned' in kinds(notes))
rows, notes = plan(['tools/a b/Cargo.lock', 'tools/$(id)/Cargo.lock', 'backend/vendor/-x/Cargo.lock', 'tools/ok/Cargo.lock', 'backend/vendor/../../etc/Cargo.lock', 'tools/x;y/Cargo.lock', 'a/b/c/d/e/f/g/Cargo.lock'], gated=[])
check('a workspace folder whose name is not plain (or lies over six folders deep) is left out with a note, never put into a step', labels(by(rows, 'glk7001')) == ['T:l-deny-tools-ok', 'T:l-meta-tools-ok']
      and len([n for n in notes if n['kind'] == 'unsafe-name'][0]['files']) == 6)
rows, notes = plan(['x/target/debug/Cargo.lock', 'a/node_modules/b/Cargo.lock', '.claude/x/Cargo.lock', 'tests/embed/y/Cargo.lock', 'backend/Cargo.lock', 'Cargo.lock'], gated=[])
check('not a workspace to check: build output and fetched packages (the workflow leaves them out), folders nothing on the train runs, the backend\'s own lock (a row of its own kind would be the whole backend), a lock at the top',
      not any(r['kind'] == 'lock-deny' for r in rows))
rows, notes = plan(['tools/gone/Cargo.lock'], removed=['tools/gone/Cargo.lock'], gated=[])
check('a deleted lock file is not asked to be checked', rows == [] and 'tools/gone/Cargo.lock' in text(notes, 'removed'))
rows, notes = plan(['tools/t%02d/Cargo.lock' % i for i in range(23)], gated=[])
check('the cap on one lock row: 20 workspaces (two steps each), and the 3 left out are named', len(steps(by(rows, 'glk7001'))) == 40 and '3 left out' in text(notes, 'cap'))
rows, notes = plan(['backend/Cargo.lock', 'tools/sampleci-ctl/src/main.rs', 'backend/vendor/parquet/src/lib.rs', 'backend/fuzz/Cargo.toml'], gated=[])
check('only a Cargo.lock makes the lock row: the backend\'s own lock, a source file of a tool or of a vendored crate, a manifest: none here', not any(r['kind'] == 'lock-deny' for r in rows))
rows, notes = plan(['tools/sampleci-ctl/Cargo.lock'], green={'cmds': {'cargo deny --manifest-path ../tools/sampleci-ctl/Cargo.toml check advisories': 'glk7-aaaaaaaa-j'}}, gated=[])
check('an advisories check that is already green at the commit, word for word, is not run again', rows == [] and 'the advisories check of tools/sampleci-ctl (row glk7-aaaaaaaa-j)' in text(notes, 'already-green'))

# every row name the table can make must be one lane 9's readers can find (guests.row_stem_ok): letters, the change number, an optional letter-led suffix
EVERY = ['frontend/test/a_test.dart', 'frontend/lib/x/a.dart', 'backend/crates/sample_project-api/tests/t_tests.rs', 'tools/sampleci-ctl/Cargo.lock']
rows, notes = plan(EVERY, pr=86108, gated=['sample_project-api[embedded-frontend]'], test_tree=['frontend/test/x/a_test.dart'], arm=[{'key': 'scripts/g%02d.sh' % i, 'rc': 1, 'cargo_blocked': 1} for i in range(12)], max_rows=20)
eq(sorted((r['kind'], r['name']) for r in rows), [('fe-analyze', 'gfa86108'), ('fe-file', 'gfe86108'), ('gate-cargo-blocked', 'gcb86108'), ('gate-cargo-blocked', 'gcb86108b'), ('gated', 'gated86108'),
                                                   ('l1-rows', 'a86108r'), ('lock-deny', 'glk86108'), ('scoped-tl', 'a86108tls')], 'one plan with every row kind the table can produce')
check('EVERY row name the table makes passes the pattern of lane 9\'s readers for its change: letters, the change number, an optional letter-led suffix',
      all(G.GU.row_stem_ok(r['name'], 86108) and G.GU.row_seen('%s-%s-j' % (r['name'], H[:8]), 86108, H) for r in rows))
check('and so does every row name in every plan made in this file', all(G.GU.row_stem_ok(r['name'], int(re.search(r'\d+', r['name']).group(0))) for rs, _ in ALL for r in rs))
check('the name lane 6 used by hand for the embedded front-end, gatedef, does NOT pass (no change number): the planner never makes it', not G.GU.row_stem_ok('gatedef', 86105) and not any(r['name'] == 'gatedef' for rs, _ in ALL for r in rs))
ALLLAB = [l for rs, _ in ALL for r in rs if r['kind'] in ('l1-rows', 'lock-deny') for l in labels(r)]
check('no step label in any plan here holds a space or is over 120 characters after its T: (lane 9: the label is one field of the log line, and the guest writer cuts labels at 120)',
      ALLLAB and all(' ' not in l and len(l[2:]) <= 120 for l in ALLLAB))
LONGP = 'p' * 110
rows, notes = plan(['backend/crates/sample_project-api/tests/%s.rs' % LONGP, 'backend/crates/sample_project-api/tests/ok_tests.rs'], gated=[])
check('a test program whose label (crate and name) would be over 120 characters is left out with a note, and counts as a file with no row',
      [l for l in labels(by(rows, 'a7001r')) if l.startswith('T:a-')] == ['T:a-sample_project-api.ok_tests'] and LONGP in text(notes, 'too-long')
      and G.no_row_files(['backend/crates/sample_project-api/tests/%s.rs' % LONGP], rows, notes) == ['backend/crates/sample_project-api/tests/%s.rs' % LONGP])
ALLST = [s_ for rs, _ in ALL for r in rs if r['kind'] in ('l1-rows', 'lock-deny') for s_ in steps(r)]
check('no step the planner BUILDS holds a single quote or a double quote (lane 6 wraps a step in single quotes; lane 9\'s signer reads a command up to the first double quote)', not any("'" in s_ or '"' in s_ for s_ in ALLST))
check('lane 6\'s published tests-lane step holds no single quote either', "'" not in NLTL)
rows, notes = plan(['x.txt'], arm=[{'key': k, 'rc': 'NOT-RUN', 'cargo_blocked': 0} for k in ('scripts/check-consumer-workspaces-compile.sh', 'scripts/check-consumer-workspaces-test.sh',
                                                                                         'scripts/check-integration-targets-compile.sh', 'scripts/check-tests-lane.sh', 'scripts/check-bin-target-tests.sh')])
check('the three checks that run only on the merged result (the observer\'s ruling) are said to be NOT-RUN as expected, not listed as a gap; the others stay listed',
      text(notes, 'arm-not-run').endswith('scripts/check-tests-lane.sh, scripts/check-bin-target-tests.sh') and 'check-consumer' not in text(notes, 'arm-not-run')
      and 'as expected, not a gap' in text(notes, 'arm-union-only') and all(k in text(notes, 'arm-union-only') for k in G.UNION_ONLY))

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
check('end-to-end browser specs and helpers only: no row, named, "nothing more runnable"', rows == [] and '(end-to-end browser specs and helpers: no build-host row, by ruling)' in text(notes, 'not-run-on-train')
      and 'nothing' in kinds(notes) and 'no-row' not in kinds(notes) and 'e2e-other' not in kinds(notes))
check('the end-to-end pattern is the signer\'s own (lane 9, E2E_BROWSER_RE)', G.E2E_BROWSER.pattern == r'^e2e/(?:standalone|tests|tests-remote)/[^/]+\.spec\.ts$|^e2e/helpers/[^/]+\.ts$')
for p_, yes in (('e2e/standalone/a.spec.ts', True), ('e2e/tests/a.spec.ts', True), ('e2e/tests-remote/a.spec.ts', True), ('e2e/helpers/api.ts', True), ('e2e/standalone/deep/a.spec.ts', False),
                ('e2e/other/a.spec.ts', False), ('e2e/standalone/a.ts', False), ('e2e/helpers/deep/api.ts', False), ('e2e/playwright.config.ts', False), ('e2e/package.json', False), ('e2e/run.sh', False)):
    rows, notes = plan([p_])
    if yes:
        check('a browser spec or helper, no row by ruling: %s' % p_, rows == [] and kinds(notes) == ['not-run-on-train', 'nothing'])
    else:
        check('under e2e/ but not a browser spec or helper, named separately: %s' % p_, rows == [] and kinds(notes) == ['e2e-other', 'nothing']
              and text(notes, 'e2e-other') == 'under e2e/ but not a browser spec or helper: the signer has no rule for it, and this step has no row for it: ' + p_)
rows, notes = plan(['e2e/standalone/CATALOG.md', 'e2e/README.md'])
check('a note under e2e/ (the signer\'s own list counts any e2e/**.md with the browser specs): named, no row', rows == [] and '(notes under e2e/): e2e/standalone/CATALOG.md, e2e/README.md' in text(notes, 'not-run-on-train'))
for p, word in (('.claude/skills/a.md', '.claude'), ('bench/x/run.sh', 'bench'), ('tests/embed/run.sh', 'tests/embed'), ('MCP-chrome-testing/a.md', 'MCP-chrome-testing'),
                ('some/where/uv.lock', 'lock and manifest files'), ('x/package.json', 'lock and manifest files'), ('.flutter-pub-cache/a', 'lock and manifest files')):
    rows, notes = plan([p])
    check('named, no row: %s (%s)' % (p, word), rows == [] and ('(%s)' % word) in text(notes, 'not-run-on-train') and p in text(notes, 'not-run-on-train') and 'no-row' not in kinds(notes))
W_ = lambda files, **kw: G.why_nothing(plan(files, **kw)[1])
eq([W_(['e2e/standalone/x.spec.ts', '.claude/skills/a.md']), W_(['MCP-chrome-testing/a.md', 'e2e/helpers/api.ts', 'e2e/README.md', '.claude/x']), W_(['docs/a.md']), W_(['scripts/x.sh', 'README.md']),
    W_(['docs/a.md', 'scripts/x.sh']), W_(['bench/a', 'tests/embed/b', 'x/uv.lock']), W_(['e2e/run.sh']), W_(['frontend/test/gone_test.dart'], removed=['frontend/test/gone_test.dart']),
    W_(['frontend/test/a b_test.dart']), G.why_nothing([]), G.why_nothing(None)],
   ['instruction and end-to-end files only', 'instruction, MCP-chrome-testing and end-to-end files only', 'documentation files only', '2 files the planner has no row for',
    'documentation files; 1 file the planner has no row for', 'bench, lock and manifest and tests/embed files only', 'other e2e files only', '1 deleted test',
    '1 name left out as not safe to pass on', 'nothing the planner has a row for', 'nothing the planner has a row for'],
   'why_nothing: why a plan has no row, in a few words from its own notes (the watchdog prints it)')
NR = lambda files, **kw: G.no_row_files(files, *plan(files, **kw))
eq([NR(['e2e/standalone/x.spec.ts', '.claude/a.md', 'bench/b', 'tests/embed/c', 'MCP-chrome-testing/d', 'x/uv.lock', 'e2e/README.md', 'docs/a.md']), NR(['scripts/x.sh', '.claude/a.md', 'README.md']),
    NR(['frontend/test/a_test.dart', 'scripts/x.sh', 'docs/a.md', 'e2e/run.sh', 'frontend/test/a b_test.dart', 'backend/Cargo.lock']), NR(['frontend/test/a_test.dart', '.claude/a.md']),
    NR(['e2e/run.sh']), NR(['frontend/test/a b_test.dart']), NR(['frontend/test/gone_test.dart'], removed=['frontend/test/gone_test.dart']),
    NR(['frontend/test/a_test.dart', 'frontend/test/gone_test.dart'], removed=['frontend/test/gone_test.dart']), NR(['docs/a.md'], is_doc=None), NR(['backend/fuzz/Cargo.lock', 'x/Cargo.lock']), NR(['backend/Cargo.lock', 'x/uv.lock'], gated=[])],
   [[], ['scripts/x.sh', 'README.md'], ['scripts/x.sh', 'e2e/run.sh', 'frontend/test/a b_test.dart', 'backend/Cargo.lock'], [], ['e2e/run.sh'], ['frontend/test/a b_test.dart'],
    ['frontend/test/gone_test.dart'], [], ['docs/a.md'], [], ['backend/Cargo.lock']],
   'no_row_files: the files nobody has said how to test. None when every file is in a named class or has a row; with rows, the files the notes say got none; with NO row, every file outside a named class '
   '(a test that was only deleted too; documentation only by lane 6\'s rule)')
eq(G.no_row_files(['a', 'b', 'c'], [], [{'kind': 'not-run-on-train', 'files': ['a']}, {'kind': 'helper', 'files': ['c']}]), ['b', 'c'], 'no_row_files: with no row, a file NO note names, or one only another kind of note names, is not quietly forgotten')
eq(G.NAMED_NOT_RUN, ('not-run-on-train', 'docs', 'docs-not-asked', 'docs-only'), 'the note kinds that name a class as not run on the train; "no-row" is never one of them')
check('each "nothing on the train runs these" note carries its word for a program to read', all('word' in n for rs, ns_ in ALL for n in ns_ if n['kind'] == 'not-run-on-train'))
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
           'frontend/lib/$(id)/a.dart', 'frontend/lib/a b/c.dart', 'frontend/integration_test/$(id)_test.dart', 'frontend/integration_test/../x_test.dart',
           'backend/crates/sample_project-api/tests/$(id).rs', 'backend/crates/sample_project-api/tests/-p.rs', 'backend/crates/sample_project-api/tests/a b.rs',
           "backend/crates/sample_project-api/tests/x';id;'.rs", 'backend/crates/$(id)/src/a.rs', 'backend/crates/-Zx/src/a.rs', 'backend/crates/a b/tests/t.rs']
rows, notes = plan(HOSTILE + ['frontend/test/ok_test.dart', 'backend/crates/sample_project-api/tests/ok_tests.rs'],
                   test_tree=['frontend/test/$(id)/a_test.dart', 'frontend/test/a b/c_test.dart'], gated=[])
blob = json.dumps([r['argv'] for r in rows]) + json.dumps([r['env'] for r in rows]) + ''.join(G.launcher_line(r) for r in rows)
check('no hostile name reaches a command, an environment word or a launcher line',
      not any(w in blob for w in ('$(id)', '$(touch', '`', 'a b_test', 'a b/', 'a b.rs', "it's", ';id', 'pwned', '-rf_test', 'etc/x', '-Zx', '--test -p', 'a;b', '\\n', '\n')))
eq(by(rows, 'gfe7001')['env']['L6_FETEST'], 'test/ok_test.dart', 'the safe Flutter test beside them is still passed, alone')
eq([s for s in steps(by(rows, 'a7001r')) if ' --test ' in s],
   ['T:a-sample_project-api.ok_tests|../scripts/test-lane.sh cargo test --locked -p sample_project-api --features s3,azure,test-license-injection,dev-mock-storage,test-harness --no-fail-fast --test ok_tests -- --test-threads=1'],
   'the safe test program beside them is still passed, alone')
check('clippy and fmt name only the safe crate', all('-p sample_project-api' in s and s.count(' -p ') == 1 for s in steps(by(rows, 'a7001r'))[-2:]))
un = [n for n in notes if n['kind'] == 'unsafe-name']
left = set(f for n in un for f in n['files'])
check('every hostile name is LEFT OUT WITH A NOTE: all 19 are named in an unsafe-name note', left == set(HOSTILE) and len(HOSTILE) == 19)
check('every word of every command is a plain string in a list (nothing is a shell string to evaluate)',
      all(isinstance(r['argv'], list) and all(isinstance(x, str) for x in r['argv']) and isinstance(r['env'], dict) for rs, _ in ALL for r in rs))
check('L6_FETEST never holds a word that is not a plain test/ or integration_test/ path', all(G.SAFE_FE.match(w) for rs, _ in ALL for r in rs if r['kind'] == 'fe-file' for w in r['env']['L6_FETEST'].split()))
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
eq((r['pick'], r['env'], r['needs_db']) if r else None, ({'tag': 'gcb7001', 'pr': 7001, 'db': 0}, {'L6_SLOT': None, 'SLOTPICK_DB': '0', 'L6_ENV_U': '1'}, False), 'a gate row of scripts that use no database: pick <tag> <PR> 0, SLOTPICK_DB=0')
check('the real failure is not run again: "failed in the standard checks; for its author"', 'failed in the standard checks; for its author: scripts/d.sh' in text(notes, 'arm-failed') and 'scripts/d.sh' not in json.dumps(rows))
check('the NOT-RUN check is not planned by this rule, and is listed', 'scripts/g.sh' in text(notes, 'arm-not-run') and 'scripts/g.sh' not in json.dumps(rows))
check('the check that passed with cargo blocked is named and not run again', 'scripts/f.sh' in text(notes, 'arm-passed-blocked') and 'scripts/f.sh' not in json.dumps(rows))
eq(G.GATE_DB_SCRIPTS, ('governance-safety-battery.sh', 'check-vector-security-suites.sh', 'check-bin-target-tests.sh'), 'the scripts that run cargo tests against PostgreSQL: lane 6\'s list, in one constant')
for scr in G.GATE_DB_SCRIPTS:      # each moved to the release cut on 12 Dec: kept here by the exception (the change edits the script itself)
    rows, notes = plan(['x.txt', 'scripts/' + scr], arm=[A('scripts/a.sh', 1, 1), A('scripts/' + scr, 1, 1)])
    r = by(rows, 'gcb7001')
    check('a gate row that holds %s needs a database: pick <tag> <PR> 1 and SLOTPICK_DB=1 (lane 6\'s answer 7)' % scr,
          r['pick'] == {'tag': 'gcb7001', 'pr': 7001, 'db': 1} and r['env'] == {'L6_SLOT': None, 'SLOTPICK_DB': '1', 'L6_ENV_U': '1'} and r['needs_db'] is True
          and 's=$(pick gcb7001 7001 1);' in G.launcher_line(r) and 'SLOTPICK_DB=1 ' in G.launcher_line(r))
rows, notes = plan(['x.txt', 'scripts/governance-safety-battery.sh'], arm=[A('scripts/g%02d.sh' % i, 1, 1) for i in range(9)] + [A('scripts/governance-safety-battery.sh', 1, 1)])
eq([(r['name'], r['pick']['db']) for r in rows], [('gcb7001', 0), ('gcb7001b', 1)], 'the database is decided row by row: only the row that holds such a script gets one')
rows, notes = plan(['x.txt'], arm=[A('scripts/x/check.sh', 1, 1), A('deploy/check.sh', 1, 1), A('scripts/other.py', 1, 1), A('scripts/other.sh', 1, 1), A('scripts/check.sh --self-test', 1, 1)])
eq([r['argv'][6] for r in rows], ['scripts/x/check.sh scripts/other.py scripts/other.sh', 'deploy/check.sh', 'scripts/check.sh+--self-test'],
   'two scripts with the same base name would get the same label from lane 6\'s gate command (T:<base name, .sh removed, .py kept>): the second goes to another row; other.py and other.sh do not clash')
check('and a note says so, naming them', 'the second is put in another row: deploy/check.sh, scripts/check.sh+--self-test' in text(notes, 'gate-label'))
eq([G.gate_stem(t) for t in ('scripts/a.sh', 'scripts/b.py', 'Documentation/verification/check-anchors.py', 'scripts/c.sh+--self-test')], ['a', 'b.py', 'check-anchors.py', 'c'], 'gate_stem: the label lane 6\'s gate command writes, without its T:')
check('the planner invents no label for a gate row or a gated row: their commands carry scripts and a filter, never a T: label of the planner\'s',
      not any(x.startswith('T:') for rs, _ in ALL for r in rs if r['kind'] in ('gate-cargo-blocked', 'gated') for x in r['argv']))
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
print('# Captain 12 Dec: lint and the moved checks run at the release cut, not per change (the same rules as the fleet)')
CR = ['backend/crates/sample_project-api/tests/t_tests.rs', 'backend/crates/sample_project-api/src/a.rs']
rows_on, notes_on = plan(CR, clippy_at_cut=True)
rows_off, notes_off = plan(CR, clippy_at_cut=False)
check('a guest change to a crate while rr/CLIPPY-AT-CUT exists: NO clippy step; its test program and fmt stay',
      labels(by(rows_on, 'a7001r')) == ['T:a-sample_project-api.t_tests', 'T:b-fmt-api'] and not any('cargo clippy' in json.dumps(r) for r in rows_on))
check('the same change without the flag: the clippy step is back, as before',
      labels(by(rows_off, 'a7001r')) == ['T:a-sample_project-api.t_tests', 'T:b-clippy-api', 'T:b-fmt-api'] and 'at-cut' not in kinds(notes_off))
check('the plan says why, in its notes and in the Rust row\'s reason: "%s"' % G.AT_CUT_NOTE,
      G.AT_CUT_NOTE == 'lint and the moved checks run at the release cut (Captain 12 Dec)'
      and text(notes_on, 'at-cut').startswith(G.AT_CUT_NOTE + ': not planned per change: clippy for sample_project-api')
      and G.AT_CUT_NOTE in by(rows_on, 'a7001r')['reason'] and 'clippy' not in by(rows_on, 'a7001r')['reason'].split(';')[1])
rows, notes = plan(['backend/crates/sample_project-api/src/a.rs'], clippy_at_cut=True, gated=[])
eq(labels(by(rows, 'a7001r')), ['T:b-fmt-api'], 'a src change with no test while the flag exists: rustfmt alone in the Rust row')
rows, notes = plan(['backend/fuzz/Cargo.lock', 'frontend/test/a_test.dart'], clippy_at_cut=True)
check('the lock row (cargo deny, cargo metadata --locked) and the Flutter rows are not touched by the flag',
      [r['name'] for r in rows] == ['gfe7001', 'glk7001'] and 'at-cut' not in kinds(notes))
MOVED = ['scripts/check-vector-security-suites.sh', 'scripts/check-bin-target-tests.sh', 'scripts/governance-safety-battery.sh', 'scripts/check-api-only-build.sh',
         'scripts/check-share-cap-guard.sh', 'scripts/check-sampleci-package-manifest.sh', 'scripts/check-retrieval-eval.sh', 'scripts/check-full-surface-classification.sh',
         'scripts/check-vector-wire-conformance.sh', 'scripts/milvus-pymilvus-e2e.sh', 'scripts/test-sampleci-memory-dropin.sh']
eq(sorted(G.AT_CUT_GATES), sorted(MOVED), 'the moved checks are the Captain\'s eleven, in one table')
MAN = '# crate\tkind\tname\nsample_project-vector\ttest\tvec_suite_tests\n'
rows, notes = plan(['x.txt'], arm=[A(s, 1, 1) for s in MOVED] + [A('scripts/a.sh', 1, 1)], fgate={}, vector_manifest=MAN)
eq([r['argv'][6] for r in rows], ['scripts/a.sh'], 'every moved check the arm could not run is left for the release cut; a check that did not move still gets its gate row')
check('the at-cut note names each moved check', all(s in text(notes, 'at-cut') for s in MOVED) and text(notes, 'at-cut').startswith(G.AT_CUT_NOTE))
rows, notes = plan(['x.txt'], arm=[A(s, 1, 1) for s in MOVED])
eq([r['argv'][6] for r in rows], ['scripts/check-vector-security-suites.sh scripts/check-api-only-build.sh'],
   'fail closed, as the signer: with the vector manifest and the feature-gated code NOT read, the vector suite and the api-only build stay per change')
check('and a note says why each stayed', 'the manifest scripts/vector-security-suites.tsv at this commit was not read (fail closed)' in text(notes, 'per-pr')
      and 'feature-gated code was not read here (fail closed)' in text(notes, 'per-pr'))
for s in MOVED:
    rows, notes = plan(['x.txt', s], arm=[A(s, 1, 1)], fgate={}, vector_manifest=MAN)
    check('the exception: a change that edits %s itself still runs it per change, and the note says why' % s,
          [r['argv'][6] for r in rows] == [s] and ('the change edits its own file ' + s) in text(notes, 'per-pr') and 'at-cut' not in kinds(notes))
rows, notes = plan(['x.txt', 'scripts/test-check-share-cap-guard.sh', 'scripts/local-gates.tsv'], arm=[A('scripts/check-share-cap-guard.sh', 1, 1), A('scripts/governance-safety-battery.sh', 1, 1)], fgate={})
eq([r['argv'][6] for r in rows], ['scripts/check-share-cap-guard.sh scripts/governance-safety-battery.sh'], 'a check\'s own test, and a file the signer counts as the battery\'s own (local-gates.tsv), keep it per change too')
rows, notes = plan(['backend/crates/sample_project-vector/tests/vec_suite_tests.rs'], arm=[A('scripts/check-vector-security-suites.sh', 1, 18)], fgate={}, vector_manifest=MAN, gated=[])
check('the vector suite stays per change for a change to a test program its manifest runs (the signer\'s exception)',
      by(rows, 'gcb7001') is not None and 'a test program the suite runs' in text(notes, 'per-pr'))
rows, notes = plan(['x.txt'], arm=[A(s, 1, 1) for s in MOVED], fgate={}, vector_manifest=MAN, cut_keep='zero-leak fix #9')
eq(sorted(by(rows, 'gcb7001')['argv'][6].split()), sorted(G.CUT3_GATES), 'a change listed in rr/CUT3-KEEP.txt keeps the signer\'s five per change; the other moved checks still go to the cut')
check('the five are the signer\'s CUT3 list', G.CUT3_GATES == ('scripts/check-vector-security-suites.sh', 'scripts/check-bin-target-tests.sh', 'scripts/governance-safety-battery.sh',
                                                             'scripts/check-sampleci-package-manifest.sh', 'scripts/check-retrieval-eval.sh'))
rows, notes = plan(['x.txt'], arm=[A('scripts/check-share-cap-guard.sh --self-test', 1, 1)], fgate={})
eq(rows, [], 'a moved check with an argument is the same check: it goes to the cut')
API = 'backend/crates/sample_project-api/src/a.rs'
rows, notes = plan([API], arm=[A('scripts/check-api-only-build.sh', 1, 1)], fgate={'dir:backend/crates/sample_project-api': None}, gated=[])
check('the api-only build goes to the cut when the changed crate touches no feature-gated code', by(rows, 'gcb7001') is None and 'scripts/check-api-only-build.sh' in text(notes, 'at-cut'))
rows, notes = plan([API], arm=[A('scripts/check-api-only-build.sh', 1, 1)], fgate={'dir:backend/crates/sample_project-api': 'a.rs carries a cfg(feature) gate'}, gated=[])
check('and stays per change when it does', by(rows, 'gcb7001') is not None and 'a.rs carries a cfg(feature) gate' in text(notes, 'per-pr'))
rows, notes = plan(['backend/other/x.rs'], arm=[A('scripts/check-api-only-build.sh', 1, 1)], fgate={})
check('Rust outside a known crate keeps the api-only build per change (fail closed)', by(rows, 'gcb7001') is not None and 'changed Rust outside a known crate' in text(notes, 'per-pr'))
print('#   feature variants (crate[feature] rows)')
GL2 = ['sample_project-api[embedded-frontend]', 'sample_project-api[s3]']
rows, notes = plan([API], gated=GL2, fgate={'dir:backend/crates/sample_project-api': None, GL2[0]: None, GL2[1]: None})
check('no feature-gated code touched: no gated row; the note names the variants', by(rows, 'gated7001') is None and 'the feature variants sample_project-api[embedded-frontend], sample_project-api[s3]' in text(notes, 'at-cut'))
rows, notes = plan([API], gated=GL2, fgate={GL2[0]: None, GL2[1]: 'backend/crates/sample_project-api/src/a.rs carries a cfg(feature) gate'})
eq(by(rows, 'gated7001')['env']['L6_GATED_ONLY'] if by(rows, 'gated7001') else None, '^T:sample_project-api\\[s3\\]$', 'only the variant whose feature-gated code the change touches stays per change')
rows, notes = plan([API], gated=GL2, fgate={GL2[0]: None})
eq(by(rows, 'gated7001')['env']['L6_GATED_ONLY'] if by(rows, 'gated7001') else None, '^T:sample_project-api\\[s3\\]$', 'a variant with no answer stays (fail closed)')
rows, notes = plan([API], gated=GL2)
eq(by(rows, 'gated7001')['env']['L6_GATED_ONLY'] if by(rows, 'gated7001') else None, '^T:(sample_project-api\\[embedded-frontend\\]|sample_project-api\\[s3\\])$', 'feature-gated code not read at all: every variant stays (fail closed)')
rows, notes = plan([API], gated=None, fgate={'dir:backend/crates/sample_project-api': None})
check('no gated read and no feature-gated code touched: no gated-decide row either', by(rows, 'gated7001') is None and 'the feature variants of backend/crates/sample_project-api' in text(notes, 'at-cut'))
rows, notes = plan([API, 'backend/Cargo.lock'], gated=None, fgate={'dir:backend/crates/sample_project-api': None})
check('a gated need from the lock file is kept (the signer: a need that is not the crate\'s own files)', by(rows, 'gated7001') is not None and 'backend/Cargo.lock is not a crate\'s own file' in text(notes, 'per-pr'))
rows, notes = plan([API], gated=None, fgate={'dir:backend/crates/sample_project-api': 'the change edits x'})
check('no gated read and the crate touches feature-gated code: the gated-decide row stays', by(rows, 'gated7001') is not None)
print('#   fgate_touch: the signer\'s rules for "touches feature-gated code"')
D = 'backend/crates/c'
TX = {D + '/src/a.rs': ('fn a() {}', 'fn a() {}\n'), D + '/src/g.rs': ('', '#[cfg(feature = "x")]\nfn g() {}'), D + '/src/lib.rs': ('#[cfg(feature = "m")]\nmod m;\nmod n;', None),
      D + '/src/m/inner.rs': ('', 'fn i() {}'), D + '/src/n/inner.rs': ('', 'fn i() {}'), D + '/tests/rf.rs': ('', 'fn t() {}'), D + '/tests/plain.rs': ('', 'fn t() {}')}
ta = lambda p: TX.get(p)
CT = '[package]\nname = "c"\n[[test]]\nname = "rf"\nrequired-features = ["x"]\n'
eq(G.fgate_touch(D, '', [D + '/src/a.rs'], ta, CT), None, 'a plain source change touches no feature-gated code')
check('a cfg(feature) in the changed file', 'carries a cfg(feature) gate' in G.fgate_touch(D, '', [D + '/src/g.rs'], ta, CT))
check('a file in a module its parent declares under a cfg(feature)', 'sits in module m' in G.fgate_touch(D, '', [D + '/src/m/inner.rs'], ta, CT) and G.fgate_touch(D, '', [D + '/src/n/inner.rs'], ta, CT) is None)
check('a test target with required-features', 'required-features' in G.fgate_touch(D, '', [D + '/tests/rf.rs'], ta, CT) and G.fgate_touch(D, '', [D + '/tests/plain.rs'], ta, CT) is None)
check('the crate\'s Cargo.toml or build.rs, and backend/Cargo.toml', all(G.fgate_touch(D, '', f, ta, CT) for f in ([D + '/Cargo.toml'], [D + '/build.rs'], ['backend/Cargo.toml', D + '/src/a.rs'])))
check('a path naming the feature', 'own module' in G.fgate_touch(D, 'emb-front', [D + '/src/emb_front.rs'], lambda p: ('', ''), CT))
check('unreadable is kept (fail closed): a text, the file list, the crate folder',
      'unreadable' in G.fgate_touch(D, '', [D + '/src/zz.rs'], ta, CT) and 'unreadable' in G.fgate_touch(D, '', None, ta, CT) and 'unknown' in G.fgate_touch(None, '', [D + '/src/a.rs'], ta, CT))
check('a need from outside the crate\'s files is kept', 'not come from this crate' in G.fgate_touch(D, '', ['backend/Cargo.lock'], ta, CT))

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
check('the program holds no call that could launch: no systemd-run, no ssh, no slotpick call, and the one script it runs is the product\'s --print-features, in a throwaway folder',
      not any(w in open(PROG).read() for w in ('systemd-run', 'ssh ', 'bh.sh', 'os.system', 'shell=True', 'Popen'))
      and [l.strip().split(', capture_output')[0] for l in open(PROG).read().splitlines() if "['bash'" in l] == ["p = subprocess.run(['bash', os.path.join(tmp, 'scripts', 'check-tests-lane.sh'), '--print-features', c]"])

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
db.execute('create table rows (tag text primary key, sha8 text, state text, rc integer, steps text, ended_at integer, script text)')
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
check('it prints the size of the file list, the rows as launcher lines, and the notes',
      'files changed: 41 (from the cache)' in o and ('( H=%s; ' % HEAD[86105] + L1483_FE[2:]) in o and 'bash queue-X-l1-rows.sh a86105r $H \'T:%s|' % T_LIB in o and 'notes:' in o)
check('with no clone to read, it says the gated rows, the base and the feature lists are not known, and plans no row that needs the base',
      'base commit: not known here' in o and 'needs the base commit' in o and 'nltl 86105' not in o and 'feature lists: could not be read here' in o
      and 'the product\'s own feature list could not be read for sample_project-api, sample_project-db' in o and not any(' --features ' in l for l in o.splitlines() if 'queue-X-' in l))
check('with no cap file to read, it says so for each change, and that a refusal for the cap is "not yet"',
      o.count('the guest cap (rr/GUEST-CAPS) could not be read here') == 2 and 'a refusal for the cap is "not yet", to be tried again' in o)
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

print('# the new reads: lane 6\'s step file, the guest cap, the product\'s feature lists; all against temp folders')
check('nltl_step: no file is "not published"', G.nltl_step(RRT) is None)
open(os.path.join(RRT, 'nltl-step.txt'), 'w').write(NLTL + '\n')
eq(G.nltl_step(RRT), NLTL, 'nltl_step: lane 6\'s one line, with its closing line break taken off')
for what, body in (('two @B@', NLTL + ' @B@\n'), ('no @B@', NLTL.replace('@B@', 'x') + '\n'), ('a line break inside', NLTL.replace('; ', ';\n', 1) + '\n'), ('two lines', NLTL + '\n\n'), ('over 8 KB', NLTL + ' ' * 9000 + '\n'),
                   ('empty', ''), ('not text', b'\xff\xfe@B@')):
    open(os.path.join(RRT, 'nltl-step.txt'), 'wb').write(body if isinstance(body, bytes) else body.encode())
    check('nltl_step: %s is "not published"' % what, G.nltl_step(RRT) is None)
open(os.path.join(RRT, 'nltl-step.txt'), 'w').write(NLTL + '\n')
check('guest_caps: no file is "could not be read"', G.guest_caps(RRT) is None)
open(os.path.join(RRT, 'GUEST-CAPS'), 'w').write('# Program C caps (XO): inflight 3, rows 4 in a comment do not count\n# XO 9 Dec: inflight 8 / rows 12 (was 1 / 2)\ninflight 8\nrows 12\n')
eq(G.guest_caps(RRT), {'inflight': 8, 'rows': 12}, 'guest_caps: the two numbers, comments left out')
open(os.path.join(T, 'caps-short'), 'w').close(); os.makedirs(os.path.join(T, 'rr2')); open(os.path.join(T, 'rr2', 'GUEST-CAPS'), 'w').write('rows 2 # only one line\ninflight many\n')
eq(G.guest_caps(os.path.join(T, 'rr2')), {'inflight': 0, 'rows': 2}, 'guest_caps: a number that is not written counts 0, as lane 6\'s gate reads it')
eq(G.cap_words({'inflight': 8, 'rows': 12}, 4), 'the guest cap allows 12 rows running at once across all guests and 8 changes in flight; this plan has 4 rows: they would be launched a few at a time, '
   'and a refusal for the cap is "not yet", to be tried again', 'cap_words: the sentence the dry output prints for each change')
eq(G.cap_words({'inflight': 1, 'rows': 2}, 1), 'the guest cap allows 2 rows running at once across all guests and 1 change in flight; this plan has 1 row: '
   'a refusal for the cap is "not yet", to be tried again', 'cap_words: one row, one change')
check('cap_words: no row, and no cap file', G.cap_words({'inflight': 8, 'rows': 12}, 0).endswith('this plan has no row') and 'could not be read here' in G.cap_words(None, 2) and '"not yet"' in G.cap_words(None, 2))
out = io.StringIO()
with contextlib.redirect_stdout(out):
    G.main(['--pr', '86105', '--cache', CACHE])
check('the dry output says the cap for the change, from the file', 'the guest cap allows 12 rows running at once across all guests and 8 changes in flight; this plan has 3 rows: they would be launched a few at a time' in out.getvalue())

print('# the flag rr/CLIPPY-AT-CUT and the other cut reads, through the whole dry run (temp folders only)')
FLAG = os.path.join(RRT, 'CLIPPY-AT-CUT')
check('clippy_at_cut_now: no flag file, no cut', not os.path.exists(FLAG) and G.clippy_at_cut_now(RRT) is False)
o_off = io.StringIO()
with contextlib.redirect_stdout(o_off):
    G.main(['--pr', '86105', '--cache', CACHE])
open(FLAG, 'w').write('on 2026-12-12 optimiser: Captain option 1 (lint at cut)\n')
o_on = io.StringIO()
with contextlib.redirect_stdout(o_on):
    G.main(['--pr', '86105', '--cache', CACHE])
os.remove(FLAG)
o_back = io.StringIO()
with contextlib.redirect_stdout(o_back):
    G.main(['--pr', '86105', '--cache', CACHE])
check('#86105, a guest change to two crates: WITHOUT the flag its Rust row has the clippy step', "'T:b-clippy-api-db|cargo clippy --locked -p sample_project-api -p sample_project-db" in o_off.getvalue()
      and 'lint: per change (rr/CLIPPY-AT-CUT is absent)' in o_off.getvalue())
check('#86105 WITH the flag file in rr/: no clippy step, fmt and the test program stay, and the plan says lint runs at the release cut',
      'cargo clippy' not in o_on.getvalue() and "'T:b-fmt-api-db|cargo fmt --check" in o_on.getvalue() and "'T:%s|" % T_LIB in o_on.getvalue()
      and 'lint: at the release cut while rr/CLIPPY-AT-CUT exists' in o_on.getvalue() and G.AT_CUT_NOTE + ': not planned per change: clippy for sample_project-api, sample_project-db' in o_on.getvalue())
check('deleting the flag brings per-change clippy back, the same plan as before', o_back.getvalue() == o_off.getvalue())
check('cut_keep_read: no file, or no line for the change, is None', G.cut_keep_read(86105, RRT) is None)
open(os.path.join(RRT, 'CUT3-KEEP.txt'), 'w').write('# PR # why\n86105 # zero-leak fix of the share path\n861050\n')
check('cut_keep_read: the change\'s reason, as the signer reads the file; another number is not this change',
      G.cut_keep_read(86105, RRT) == 'zero-leak fix of the share path' and G.cut_keep_read(861050, RRT) == 'listed' and G.cut_keep_read(1610, RRT) is None)
os.remove(os.path.join(RRT, 'CUT3-KEEP.txt'))
check('vector_manifest_read and fgate_read: no clone is None (then the planner keeps the checks per change)',
      G.vector_manifest_read(H) is None and G.fgate_read(B, H, ['backend/crates/x/src/a.rs'], [], clone=os.path.join(T, 'no-clone')) is None and G.fgate_read(None, H, [], []) is None)

# A made-up product clone: the script on the BASE commit prints a crate's features from its Cargo.toml; the guest's commit
# changes the Cargo.toml (data) AND swaps the script for one that would leave a mark if it were ever run.
REPO2 = os.path.join(T, 'product'); os.makedirs(os.path.join(REPO2, 'scripts')); os.makedirs(os.path.join(REPO2, 'backend', 'crates', 'one')); os.makedirs(os.path.join(REPO2, 'backend', 'crates', 'two'))
MARK = os.path.join(T, 'GUEST-SCRIPT-RAN')
git = lambda *a: subprocess.run(['git', '-C', REPO2, '-c', 'user.name=t', '-c', 'user.email=t@example.invalid', '-c', 'commit.gpgsign=false'] + list(a), capture_output=True, text=True, check=True).stdout.strip()
git('init', '-q')
open(os.path.join(REPO2, 'scripts', 'check-tests-lane.sh'), 'w').write('#!/bin/bash\ncd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 2\n[ "$1" = --print-features ] || exit 2\n'
                                                                    '[ -f "backend/crates/$2/Cargo.toml" ] || exit 2\nsed -n "s/^features-for-test = //p" "backend/crates/$2/Cargo.toml"\n')
open(os.path.join(REPO2, 'backend', 'crates', 'one', 'Cargo.toml'), 'w').write('[package]\nname = "one"\nfeatures-for-test = base-a,base-b\n')
open(os.path.join(REPO2, 'backend', 'crates', 'two', 'Cargo.toml'), 'w').write('[package]\nname = "two"\n')
git('add', '-A'); git('commit', '-q', '-m', 'base'); B2 = git('rev-parse', 'HEAD')
open(os.path.join(REPO2, 'scripts', 'check-tests-lane.sh'), 'w').write('#!/bin/bash\ntouch %s\necho guest-wrote-this\n' % MARK)
open(os.path.join(REPO2, 'backend', 'crates', 'one', 'Cargo.toml'), 'w').write('[package]\nname = "one"\nfeatures-for-test = head-a,test-harness\n')
git('add', '-A'); git('commit', '-q', '-m', 'guest'); H2 = git('rev-parse', 'HEAD')
before = set(os.listdir(tempfile.gettempdir()))
got = G.crate_features(B2, H2, ['one', 'two', 'three', '$(id)'], clone=REPO2)
eq(got, {'one': 'head-a,test-harness', 'two': ''}, 'crate_features: each crate\'s list is the product script\'s own answer for the crate\'s Cargo.toml AT THE COMMIT; an empty answer is default features; '
   'a crate with no Cargo.toml there, or a name that is not plain, is left out (not read)')
check('crate_features: the script that runs is the BASE commit\'s; the guest\'s own copy of it is never run', not os.path.exists(MARK))
check('crate_features: the throwaway folder is removed again, and nothing is written into the clone', not [n for n in set(os.listdir(tempfile.gettempdir())) - before if n.startswith('guest-rows-features-')]
      and git('status', '--porcelain') == '' and git('rev-parse', 'HEAD') == H2)
FC = os.path.join(T, 'fcache')
eq(G.crate_features(B2, H2, ['one', 'two'], clone=REPO2, cache=FC, pr=9), {'one': 'head-a,test-harness', 'two': ''}, 'crate_features: with a cache folder the lists are kept for the change and commit')
eq(G.crate_features(B2, H2, ['one', 'two'], clone=os.path.join(T, 'no-clone'), cache=FC, pr=9), {'one': 'head-a,test-harness', 'two': ''}, 'crate_features: and the second read needs no clone at all')
check('crate_features: no clone, no base, or a base without the script is "could not be read" (None), never an empty list taken as default features',
      G.crate_features(B2, H2, ['one'], clone=os.path.join(T, 'no-clone')) is None and G.crate_features(None, H2, ['one'], clone=REPO2) is None and G.crate_features('c' * 40, H2, ['one'], clone=REPO2) is None)
check('crate_features: no crate asked for is nothing to read', G.crate_features(B2, H2, [], clone=REPO2) == {})
# fgate_read against the same made-up clone: crate "one" gains a cfg(feature) file at the guest's commit, crate "two" a plain one.
os.makedirs(os.path.join(REPO2, 'backend', 'crates', 'one', 'src')); os.makedirs(os.path.join(REPO2, 'backend', 'crates', 'two', 'src'))
open(os.path.join(REPO2, 'backend', 'crates', 'one', 'src', 'g.rs'), 'w').write('#[cfg(feature = "head-a")]\npub fn g() {}\n')
open(os.path.join(REPO2, 'backend', 'crates', 'two', 'src', 'p.rs'), 'w').write('pub fn p() {}\n')
open(os.path.join(REPO2, 'scripts', 'vector-security-suites.tsv'), 'w').write('one\ttest\tsuite_tests\n')
git('add', '-A'); git('commit', '-q', '-m', 'guest 2'); H3 = git('rev-parse', 'HEAD')
FF = ['backend/crates/one/src/g.rs', 'backend/crates/two/src/p.rs']
fg = G.fgate_read(B2, H3, FF, ['one[head-a]', 'two[z]', 'three[q]'], clone=REPO2, cache=FC, pr=9)
check('fgate_read: the crate whose changed file carries a cfg(feature) is kept per change, the plain one is not; a variant of a crate the change does not touch is kept',
      'carries a cfg(feature) gate' in (fg or {}).get('dir:backend/crates/one', '') and fg.get('dir:backend/crates/two', 'x') is None
      and fg.get('two[z]', 'x') is None and 'unknown' in (fg.get('three[q]') or ''))
check('fgate_read: a variant whose crate\'s Cargo.toml cannot be parsed (crate one\'s made-up line is not TOML) is kept, as the signer keeps it', 'unknown' in (fg.get('one[head-a]') or ''))
eq(G.fgate_read(B2, H3, FF, ['one[head-a]', 'two[z]', 'three[q]'], clone=os.path.join(T, 'no-clone'), cache=FC, pr=9), fg, 'fgate_read: kept in the cache for the change, commit and base')
open(os.path.join(REPO2, 'backend', 'crates', 'one', 'Cargo.toml'), 'w').write('[package]\nname = "one"\n')
git('add', '-A'); git('commit', '-q', '-m', 'guest 3'); H3 = git('rev-parse', 'HEAD')
fg = G.fgate_read(B2, H3, FF, ['one[head-a]', 'two[z]'], clone=REPO2)
check('fgate_read: with a Cargo.toml that parses, the variant one[head-a] is judged by its crate\'s files: kept, it carries a cfg(feature)', 'carries' in (fg.get('one[head-a]') or '') and fg.get('two[z]', 'x') is None)
check('fgate_read: nothing written into the clone', git('status', '--porcelain') == '' and git('rev-parse', 'HEAD') == H3)
eq(G.vector_manifest_read(H3, REPO2), 'one\ttest\tsuite_tests\n', 'vector_manifest_read: the manifest at the commit, by git show')

print('# rows already green at the commit: only exact proof skips anything')
LD = os.path.join(T, 'launch'); os.makedirs(LD)
S8 = H[:8]


def rec(tag, script, args, env=''):
    json.dump({'tag': tag, 'sha': H, 'script': script, 'args': args, 'env': env}, open(os.path.join(LD, tag + '.json'), 'w'))


Q = lambda *words: ' '.join(shlex.quote(w) for w in words) + ' '
RRQ, LANE_SIX = '/var/tmp/example-lane/rr/', '/tmp/lane_six/'
STEPS = lambda *pairs: json.dumps([[rc, lab] for rc, lab in pairs])
C_TEST = '../scripts/test-lane.sh cargo test --locked -p sample_project-api --features %s --no-fail-fast --test t_tests -- --test-threads=1' % FEATS['sample_project-api']
C_CLIP = 'cargo clippy --locked -p sample_project-api --features %s --all-targets -- -D warnings' % FEATS['sample_project-api']
C_FMT = 'cargo fmt --check -p sample_project-api && echo FMT-OK'
FL = 'export PATH=$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO; exit 7; }; cd ../frontend && flutter pub get --enforce-lockfile > /dev/null && '
rec('gfe9-file-%s-j' % S8, RRQ + 'queue-X-fe.sh', Q('file', H), Q('L6_FETAG=gfe9', 'L6_FETEST=test/a/x_test.dart test/core/i18n', 'SLOTPICK_TAGHINT=gfe9 #9', 'L6_ENV_U=1'))
rec('gfa9-analyze-%s-k' % S8, RRQ + 'queue-X-fe.sh', Q('analyze', H), Q('L6_FETAG=gfa9', 'L6_ENV_U=1'))
rec('gatedef-%s-t' % S8, RRQ + 'queue-X-gated-nx.sh', Q(H, B), Q('L6_TAGSFX=ef'))
rec('cover9g1-%s-t' % S8, RRQ + 'queue-X-gaterow.sh', Q(H, 'cover9g1', 'scripts/governance-safety-battery.sh scripts/b.py scripts/c.sh+--self-test'))
rec('a9r-%s-1c' % S8, RRQ + 'queue-X-l1-rows.sh', Q('a9r', H, 'T:a-x|' + C_TEST, 'T:b-clippy-api|' + C_CLIP, 'T:b-fmt-api|' + C_FMT))
rec('l8fe9-%s-t' % S8, LANE_SIX + 'queue-X-l1-rows-run.sh', Q('l8fe9', H, 'T:fe-analyze|( set -o pipefail; ' + FL + 'flutter analyze --no-fatal-infos 2>&1 | tail -n 30 )',
                                                         'T:fe-changed-tests|( set -o pipefail; ' + FL + 'flutter test --reporter expanded test/b/y_test.dart test/lint/ 2>&1 | tail -n 60 )'))
rec('a9tls-%s-4' % S8, LANE_SIX + 'queue-X-l1-rows-run.sh', Q('a9tls', H, NLTL.replace('@B@', B)))
ROWS = [('gfe9-file-%s-j' % S8, 'ended', 0, STEPS((0, 'T:pubget'), (0, 'T:file')), 100, RRQ + 'queue-X-fe.sh'),
        ('gfa9-analyze-%s-k' % S8, 'ended', 0, STEPS((0, 'T:pubget'), (0, 'T:analyze')), 101, RRQ + 'queue-X-fe.sh'),
        ('gatedef-%s-t' % S8, 'ended', 0, STEPS((0, 'T:sample_project-api[embedded-frontend]')), 102, RRQ + 'queue-X-gated-nx.sh'),
        ('cover9g1-%s-t' % S8, 'ended', 0, STEPS((0, 'T:governance-safety-battery'), (0, 'T:b.py'), (0, 'T:c')), 103, RRQ + 'queue-X-gaterow.sh'),
        ('a9r-%s-1c' % S8, 'ended', 0, STEPS((0, 'T:a-x'), (0, 'T:b-clippy-api'), (0, 'T:b-fmt-api')), 104, RRQ + 'queue-X-l1-rows.sh'),
        ('a9tls-%s-4' % S8, 'ended', 0, STEPS((0, 'T:check-tests-lane')), 105, LANE_SIX + 'queue-X-l1-rows-run.sh')]
g = G.green_at(ROWS, LD)
eq(g['fe'], {'test/a/x_test.dart': 'gfe9-file-%s-j' % S8, 'test/core/i18n': 'gfe9-file-%s-j' % S8}, 'a green Flutter file row: the paths of its launch record\'s L6_FETEST')
eq(g['analyze'], 'gfa9-analyze-%s-k' % S8, 'a green Flutter analyze row')
eq(g['gated'], {'sample_project-api[embedded-frontend]': 'gatedef-%s-t' % S8}, 'a green row of the gated command: its label T:<crate>[<features>]')
eq(g['gate'], {'scripts/governance-safety-battery.sh': 'cover9g1-%s-t' % S8, 'scripts/b.py': 'cover9g1-%s-t' % S8}, 'a green gate row: the scripts its launch record names, each with the label the gate command writes; '
   'a script run with arguments proves nothing about the plain script')
eq(g['cargo'], {'sample_project-api|%s|t_tests' % FEATS['sample_project-api']: 'a9r-%s-1c' % S8}, 'a green test step: crate, feature list and program, from its RECORDED command')
check('clippy, fmt and the tests-lane step are known by their recorded command, word for word', g['cmds'].get(C_CLIP) == g['cmds'].get(C_FMT) == 'a9r-%s-1c' % S8 and g['cmds'].get(NLTL.replace('@B@', B).split('|', 1)[1]) == 'a9tls-%s-4' % S8)
eq(g['unmapped'], [], 'nothing here that could not be read exactly')
g2 = G.green_at([('l8fe9-%s-t' % S8, 'ended', 0, STEPS((0, 'T:fe-analyze'), (0, 'T:fe-changed-tests')), 100, LANE_SIX + 'queue-X-l1-rows-run.sh')], LD)
eq((g2['analyze'], g2['fe']), ('l8fe9-%s-t' % S8, {'test/b/y_test.dart': 'l8fe9-%s-t' % S8, 'test/lint': 'l8fe9-%s-t' % S8}), 'another lane\'s hand row (the form of l8fe11839, 8 Dec): a recorded plain "flutter analyze" and "flutter test <paths>"')
EMPTY = {'gate': {}, 'gated': {}, 'fe': {}, 'analyze': None, 'cargo': {}, 'cmds': {}}
strip = lambda g_: {k: v for k, v in g_.items() if k != 'unmapped'}
for what, rows_ in (('a running row', [(r[0], 'running', None, None, None, r[5]) for r in ROWS]), ('a queued row', [(r[0], 'queued', None, None, None, r[5]) for r in ROWS]),
                    ('a row the store does not call ended, whatever its result and steps say', [(r[0], 'running', 0, r[3], r[4], r[5]) for r in ROWS]),
                    ('a row that ended with a result that is not 0', [(r[0], 'ended', 1, r[3], r[4], r[5]) for r in ROWS]),
                    ('a row that ended 0 with one step that is not 0', [(r[0], 'ended', 0, r[3].replace('[0, ', '[1, ', 1), r[4], r[5]) for r in ROWS]),
                    ('a row with no step on record', [(r[0], 'ended', 0, None, r[4], r[5]) for r in ROWS]), ('a notrun row', [(r[0], 'notrun', None, r[3], r[4], r[5]) for r in ROWS])):
    eq(strip(G.green_at(rows_, LD)), EMPTY, 'not green, so it proves nothing: %s' % what)
NOREC = [('gfe8-file-%s-j' % S8, 'ended', 0, STEPS((0, 'T:pubget'), (0, 'T:file')), 100, RRQ + 'queue-X-fe.sh'), ('cover8-%s-t' % S8, 'ended', 0, STEPS((0, 'T:governance-safety-battery')), 101, RRQ + 'queue-X-gaterow.sh'),
         ('a8r-%s-t' % S8, 'ended', 0, STEPS((0, 'T:a-x'), (0, 'T:b-clippy-api')), 102, RRQ + 'queue-X-l1-rows.sh')]
g3 = G.green_at(NOREC, LD)
check('a green row with NO launch record proves nothing by its labels alone (a Flutter row, a gate row, a test step), and the two that look like a planned kind are said',
      strip(g3) == EMPTY and len(g3['unmapped']) == 2 and 'a Flutter row with no launch record' in g3['unmapped'][0] and 'a gate row with no launch record' in g3['unmapped'][1])
rec('zz-%s-1' % S8, RRQ + 'queue-X-l1-rows.sh', Q('zz', H, 'T:file|echo hello', 'T:governance-safety-battery|echo fake', 'T:sample_project-api[embedded-frontend]|true', 'T:check-tests-lane|true', 'T:analyze|true'))
g4 = G.green_at([('zz-%s-1' % S8, 'ended', 0, STEPS((0, 'T:file'), (0, 'T:governance-safety-battery'), (0, 'T:sample_project-api[embedded-frontend]'), (0, 'T:check-tests-lane'), (0, 'T:analyze')), 100, RRQ + 'queue-X-l1-rows.sh')], LD)
check('a label that only LOOKS like a gate script, a gated build, a Flutter row or the tests-lane, on a row of another command, proves none of them', g4['gate'] == {} and g4['gated'] == {} and g4['fe'] == {} and g4['analyze'] is None)
rec('odd-%s-1' % S8, RRQ + 'queue-X-l1-rows.sh', Q('odd', H, 'T:lib|cargo test --locked -p sample_project-api --lib foo', 'T:two|cargo test -p a -p b --test t', 'T:flt|cd ../frontend && flutter test --reporter expanded', 'T:part|flutter analyze lib/x'))
g5 = G.green_at([('odd-%s-1' % S8, 'ended', 0, STEPS((0, 'T:lib'), (0, 'T:two'), (0, 'T:flt'), (0, 'T:part')), 100, RRQ + 'queue-X-l1-rows.sh')], LD)
check('a recorded command that is not whole test programs of one crate, a flutter test with no path list, or an analyze of part of the tree: not mapped, said, nothing proved',
      g5['cargo'] == {} and g5['fe'] == {} and g5['analyze'] is None and len(g5['unmapped']) == 3)
rec('one-%s-1' % S8, RRQ + 'queue-X-l1-rows.sh', Q('one', H, 'T:f|../scripts/test-lane.sh cargo test --locked -p sample_project-api --test t_tests -- --test-threads=1 only_this_test_function',
                                                 'T:e|cargo test --locked -p sample_project-api --test t_tests -- --exact one::name', 'T:n|cargo test --locked -p sample_project-api --test t_tests --no-run'))
g5b = G.green_at([('one-%s-1' % S8, 'ended', 0, STEPS((0, 'T:f'), (0, 'T:e'), (0, 'T:n')), 100, RRQ + 'queue-X-l1-rows.sh')], LD)
check('a green step that ran only ONE test function of a program (a name filter, --exact), or only built it (--no-run), does NOT prove the program green (lane 6\'s hand rows of earlier days have this form)',
      g5b['cargo'] == {} and len(g5b['unmapped']) == 1 and 'not whole test programs' in g5b['unmapped'][0])
LATER_RED = ROWS + [('gfe9b-file-%s-j' % S8, 'ended', 1, STEPS((0, 'T:pubget'), (1, 'T:file')), 200, RRQ + 'queue-X-fe.sh'), ('cover9g2-%s-t' % S8, 'ended', 1, STEPS((1, 'T:governance-safety-battery')), 201, RRQ + 'queue-X-gaterow.sh'),
                    ('a9rb-%s-1c' % S8, 'ended', 1, STEPS((1, 'T:a-x'), (0, 'T:b-clippy-api'), (0, 'T:b-fmt-api')), 202, RRQ + 'queue-X-l1-rows.sh'), ('gatedef2-%s-t' % S8, 'ended', 1, STEPS((1, 'T:sample_project-api[embedded-frontend]')), 203, RRQ + 'queue-X-gated-nx.sh')]
rec('gfe9b-file-%s-j' % S8, RRQ + 'queue-X-fe.sh', Q('file', H), Q('L6_FETEST=test/core/i18n'))
rec('cover9g2-%s-t' % S8, RRQ + 'queue-X-gaterow.sh', Q(H, 'cover9g2', 'scripts/governance-safety-battery.sh'))
rec('a9rb-%s-1c' % S8, RRQ + 'queue-X-l1-rows.sh', Q('a9rb', H, 'T:a-x|' + C_TEST, 'T:b-clippy-api|' + C_CLIP, 'T:b-fmt-api|' + C_FMT))
rec('gatedef2-%s-t' % S8, RRQ + 'queue-X-gated-nx.sh', Q(H, B), Q('L6_TAGSFX=ef'))
g6 = G.green_at(LATER_RED, LD)
check('a LATER row that ran the same thing red takes the green away again (the signer goes by the newest result): the i18n tests, the battery, the test program, the gated build; what it did not run red stays green',
      g6['fe'] == {'test/a/x_test.dart': 'gfe9-file-%s-j' % S8} and 'scripts/governance-safety-battery.sh' not in g6['gate'] and 'scripts/b.py' in g6['gate'] and g6['cargo'] == {} and g6['gated'] == {}
      and g6['cmds'].get(C_CLIP) == 'a9r-%s-1c' % S8)
g7 = G.green_at(list(reversed(LATER_RED)), LD)
check('the order the store hands the rows over in does not matter: they are taken by when they ended', strip(g7) == strip(g6))
g8 = G.green_at(ROWS + [('mystery-%s-1' % S8, 'ended', 1, STEPS((1, 'T:something')), 300, RRQ + 'queue-X-l1-rows.sh')], LD)
check('a later row that did not end green and has NO launch record: nobody knows what it ran, so nothing proved by a command stays green (labels of the gate and gated commands, which say what ran, do)',
      g8['fe'] == {} and g8['analyze'] is None and g8['cargo'] == {} and g8['cmds'] == {} and g8['gate'] == g['gate'] and g8['gated'] == g['gated'] and 'mystery-' in g8['unmapped'][0])
check('a row name that is not plain is never used to open a file', strip(G.green_at([('../../etc/passwd', 'ended', 0, STEPS((0, 'T:file')), 1, RRQ + 'queue-X-fe.sh')], LD)) == EMPTY)

FILES9 = ['frontend/test/a/x_test.dart', 'frontend/assets/i18n/en.json', 'frontend/lib/q/a.dart', 'backend/crates/sample_project-api/tests/t_tests.rs']
ARM9 = [A('scripts/governance-safety-battery.sh', 1, 1), A('scripts/b.py', 1, 1), A('scripts/c.sh --self-test', 1, 1), A('scripts/d.sh', 1, 1)]
rows0, notes0 = plan(FILES9, pr=9, gated=['sample_project-api[embedded-frontend]'], arm=ARM9, test_tree=['frontend/test/q/z_test.dart', 'frontend/test/core/i18n/a_test.dart'])
eq([r['name'] for r in rows0], ['gfe9', 'gfa9', 'a9r', 'gated9', 'a9tls', 'gcb9'], 'with nothing green yet: six rows')
rows, notes = plan(FILES9, pr=9, gated=['sample_project-api[embedded-frontend]'], arm=ARM9, test_tree=['frontend/test/q/z_test.dart', 'frontend/test/core/i18n/a_test.dart'], green=g)
eq([(r['name'], r['kind']) for r in rows], [('gfe9', 'fe-file'), ('gcb9', 'gate-cargo-blocked')], 'with those rows green at the commit: only what no green row covers is planned (lane 6: "or it pays twice")')
eq(by(rows, 'gfe9')['env']['L6_FETEST'], 'test/q', 'the Flutter row keeps only the folder no green row ran')
eq(by(rows, 'gcb9')['argv'][6], 'scripts/c.sh+--self-test scripts/d.sh', 'the gate row keeps only the scripts no green gate row ran (the self-test form was not proved by the plain script\'s neighbour)')
t = text(notes, 'already-green')
check('every skipped piece is named in a note with the row that covers it',
      all(w in t for w in ('the Flutter tests test/a/x_test.dart, test/core/i18n (row gfe9-file-%s-j)' % S8, 'Flutter analyze (row gfa9-analyze-%s-k)' % S8, 'the test program t_tests of sample_project-api (row a9r-%s-1c)' % S8,
                           'clippy for sample_project-api (row a9r-%s-1c)' % S8, 'fmt for sample_project-api (row a9r-%s-1c)' % S8, 'the gated tests sample_project-api[embedded-frontend] (row gatedef-%s-t)' % S8,
                           'the scoped tests-lane step, word for word (row a9tls-%s-4)' % S8, 'scripts/governance-safety-battery.sh (row cover9g1-%s-t)' % S8, 'scripts/b.py (row cover9g1-%s-t)' % S8))
      and len([n for n in notes if n['kind'] == 'already-green']) == 9)
rows, notes = plan(FILES9, pr=9, gated=['sample_project-api[embedded-frontend]'], arm=ARM9, test_tree=['frontend/test/q/z_test.dart', 'frontend/test/core/i18n/a_test.dart'], green=g, features=dict(FEATS, **{'sample_project-api': API_HAND}))
st = steps(by(rows, 'a9r'))
check('NOT certain, so NOT skipped: the green row ran the test program and clippy with ANOTHER feature list; the step is planned and a note says why (fmt, the same command, is still skipped)',
      len(st) == 2 and ' --test t_tests ' in st[0] and 'cargo clippy' in st[1] and 'not skipped: row a9r-%s-1c ran the test program t_tests of sample_project-api green, but with another feature list' % S8 in text(notes, 'not-mapped'))
rows, notes = plan(['backend/crates/sample_project-api/src/a.rs'], pr=9, gated=[], green=dict(EMPTY, unmapped=[], gate={'scripts/check-tests-lane.sh': 'cover9gX-%s-t' % S8}))
check('NOT certain, so NOT skipped: a gate row ran scripts/check-tests-lane.sh green; lane 6 cannot confirm that it stands for the scoped tests-lane row (lane 6, 9 Dec), and the note says so',
      by(rows, 'a9tls') is not None and 'not skipped: row cover9gX-%s-t ran scripts/check-tests-lane.sh green' % S8 in text(notes, 'not-mapped'))
rows, notes = plan(['frontend/test/a/x_test.dart'], pr=9, green=g3)
check('what could not be mapped is said in the plan, and skips nothing', by(rows, 'gfe9') is not None and 'a Flutter row with no launch record' in text(notes, 'not-mapped'))
rows, notes = plan(['frontend/test/a/x_test.dart', 'frontend/assets/i18n/en.json'], pr=9, green=g)
check('when every piece is already green: no row, and it says so (not "nothing runnable")', rows == [] and 'every row this step would plan is already green at this commit' in text(notes, 'nothing'))
rows, notes = plan(['frontend/test/core/i18n/deep/a_test.dart'], pr=9, green=g)
check('a test file inside a folder a green row ran is covered by it', rows == [] and 'already-green' in kinds(notes))
rows, notes = plan(['frontend/test/core/i18nx/a_test.dart'], pr=9, green=g)
check('a folder whose name only begins the same is not', by(rows, 'gfe9') is not None)
eq([G.step_facts(c)[0][1:] for c in (C_TEST, FL + 'flutter analyze --no-fatal-infos 2>&1 | tail -n 3', 'cd frontend && flutter test --reporter expanded test/a_test.dart integration_test/b_test.dart')],
   [[('cargo', 'sample_project-api', FEATS['sample_project-api'], 't_tests')], [('analyze',)], [('fe', 'test/a_test.dart'), ('fe', 'integration_test/b_test.dart')]], 'step_facts: what a recorded command proves')
check('step_facts: a command that cannot be parsed, or holds a hostile path, proves nothing', G.step_facts('cargo test "unclosed')[0] == [('cmd', 'cargo test "unclosed')] and G.step_facts('flutter test test/$(id)_test.dart')[0][1:] == [])

# the store read, and the whole dry run with rows in the store
db = sqlite3.connect(os.path.join(ST, 'state.db'))
db.execute("insert into rows values (?,?,?,?,?,?,?)", ('gfe86105-file-%s-b' % HEAD[86105][:8], HEAD[86105][:8], 'ended', 0, STEPS((0, 'T:pubget'), (0, 'T:file')), 500, RRQ + 'queue-X-fe.sh'))
db.execute("insert into rows values (?,?,?,?,?,?,?)", ('other-aaaaaaaa-b', 'aaaaaaaa', 'ended', 0, STEPS((0, 'T:file')), 500, RRQ + 'queue-X-fe.sh'))
db.commit(); db.close()
os.makedirs(os.path.join(RRT, 'launch'))
json.dump({'script': RRQ + 'queue-X-fe.sh', 'args': Q('file', HEAD[86105]), 'env': Q('L6_FETAG=gfe86105', 'L6_FETEST=test/core/i18n', 'L6_ENV_U=1')}, open(os.path.join(RRT, 'launch', 'gfe86105-file-%s-b.json' % HEAD[86105][:8]), 'w'))
c_ = G.open_store(os.path.join(ST, 'state.db'))
eq([r[0] for r in G.store_rows_at(c_, HEAD[86105])], ['gfe86105-file-%s-b' % HEAD[86105][:8]], 'store_rows_at: the rows at the commit, by its first 8 hex, and no other')
c_.close()
o1, o2 = io.StringIO(), io.StringIO()
with contextlib.redirect_stdout(o1):
    G.main(['--pr', '86105', '--cache', CACHE])
with contextlib.redirect_stdout(o2):
    G.main(['--pr', '86105', '--cache', CACHE, '--ignore-green'])
check('the dry run reads the store\'s rows at the commit: the Flutter row that is already green there is not planned again, and the note names the row',
      'TP=gfe86105;' not in o1.getvalue() and 'already green at this commit, so not run again: the Flutter tests test/core/i18n (row gfe86105-file-%s-b)' % HEAD[86105][:8] in o1.getvalue()
      and 'rows already green at this commit: 1 row in the store at this commit' in o1.getvalue())
check('--ignore-green plans as if nothing were green yet (to compare with a hand launcher)', 'TP=gfe86105;' in o2.getvalue() and 'so not run again' not in o2.getvalue() and 'rows already green at this commit: not read' in o2.getvalue())


print('%d failed' % bad if bad else 'all passed')
sys.exit(1 if bad else 0)

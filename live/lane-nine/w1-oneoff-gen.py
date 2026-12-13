#!/usr/bin/env python3
"""L9 14 Dec: W1 #86058 one-off line generator. Reads a pinned dry-read slice log, maps each why reason to its XO minute
(groups A-K of .draft-w1-oneoff-e8f55f2c.txt), prints the lines to install. Any reason with no group -> printed as
UNMAPPED and exit 1 (nothing is installed by this script; it only prints)."""
import json, re, sys
H = '41ec23ee1989865b292cb6ce9bc2964dd7571cc0'
log = open(sys.argv[1]).read()
i = log.find('{\n "16058"'); d, _ = json.JSONDecoder().raw_decode(log[i:]); r = d['16058']
assert r['head'] == H, r['head']
SHARD3 = ("XO 07:1x 14 Dec (shard-3 minute): the W1 N5 shard 3 trio fails only under the one-process recipe (lane_sixa red), passes "
          "under nextest (lane_sixn 26/26) and alone (l6wnc..r 2l), and C lane_sixc (without s132b) is green; cause s132b's MFA enrolment "
          "+ the harness repeat reset keeping users within one process (common/harness.rs reset_test_database); test isolation in "
          "int-origin test files, no product code; fix = L2's isolation PR after W1; the recipe moves to nextest (L6)")
G = {
 'A': SHARD3,
 'C': "XO 08:2x 14 Dec C: VOID: l6wcv ran test-sampleci-agent-package-dark bare (usage, rc=2, tested nothing; L6 placement error); its real form +self-test is GREEN at this head (l6wv616058-e8f55f2c-o)",
 'D': "XO 08:2x 14 Dec D: environmental: aws-lc-fips-sys CMake configure_file 'No such file or directory' in the shared 2h target; the same check is GREEN on a fresh target at this head (l6wk16058-e8f55f2c-l); the lock adds no aws-lc",
 'E': "XO 08:2x 14 Dec E: MAIN RED #10 (main's own): l6wy16058-e8f55f2c-m --no-fail-fast: 'Summary 54 tests run: 53 passed, 1 failed' (non-vacuous: 54 = every test of the 9 covered files + lib routes::activity at e8f55f2c, incl. admin_export 12, admin_export_event_prefix 3, zl_purged_rows 9, zl_purged_rows_bulk_cost 1, zl_link_export 1, activity_feed_label_leak 4); the one failure is a_purged_folder_above_an_audit_readers_clearance_is_not_named_in_the_feed (pr_2026_11_24_library_names_follow_labels_tests, byte-equal to main c5665846); also main's, not W1's: recycle_bin.emptied's purged_folder_ids visible to under-cleared auditors; both fixed in L5's MAIN RED #10 PR",
 'F': "XO 08:0x 14 Dec migration waiver (MET): check-sync-migration-order PASS 3b842d74->e8f55f2c (l6mr41: added 55, out_of_order 29, diff 0) and c5665846->e8f55f2c (l6mrm: added 54, out_of_order 54, diff 0); L9 non-vacuity: DB A applied = the added set (55/55, 54/54); data-order read 8/8 safe (L2 list, L9 checked)",
 'G': "XO 08:2x 14 Dec G: INT RED #16 inherited, CUT-OWNED: arm broken=3 = int l6dci-3e0bb10a exactly (citations=107); W1's 11-cross-cutting.md is not a doc the checker reads",
 'H': "XO 08:1x 14 Dec: sampleci-package-manifest --build (CB, cargo-blocked) CARRIES at e8f55f2c: inputs (deploy/sampleci/package-manifest.tsv, scripts/build-sampleci-package.sh, the checker) untouched by 3f9acb8a..e8f55f2c; owned at the cut",
 'I': "XO 08:1x 14 Dec (observer wording): CARRIES the 3f9acb8a evidence (L3's 53/62 live run) under the evidence-gap reason (the live eval needs a GPU host); at e8f55f2c the gate is NO-DATA (l6we16058-e8f55f2c-t rc=2, reason=no-evidence-matches-current-digests, evidence_files=45; --self-test 25/25): NOT a pass at e8f55f2c",
 'J': "carried as at c7692a97 (same reason): the IMDS guard test needs a CI runner; the train host cannot run it",
 'W': "XO 08:4x 14 Dec (observer 08:42, delegated): W1 does not wait on l6wm16058-e8f55f2c-o (still running). sampleci-package-manifest --build carries by XO minute 4 (08:1x: carries, owned at the cut, inputs untouched by the hop); l6wm is evidence only and is appended to the FINAL if it ends later.",
 'M': "XO 08:1x 14 Dec (observer 08:14, delegated): INT RED #13, the named gap: api_07 s14_8a fails at :747 (payload AGENT_STOPPED, not agent_paused; the safety asserts pass), deterministic, int-origin. Fixed on int by #86444 (26851930), which postdates W1's cut; it lands on main as L4's cherry-pick PR #86496 right after this merge (HOLD after #86058). The l6wz16058-e8f55f2c-w row is cited raw: '4 tests run: 3 passed, 1 failed, 226 skipped', FAIL s14_8a_a_run_whose_agent_is_paused_while_it_sleeps_wakes_stopped panicked at :747:5, left Null right Bool(true), finished payload {'error': 'AGENT_STOPPED'}, == rc=100 T:s148a-agent-wake-nextest; the asserts before :747 (Finished/Stopped, one model call, no tool result) pass",
 'K': "XO 08:2x 14 Dec K: CARRY by paths from 3f9acb8a (hop 3f9acb8a..e8f55f2c: 57 files = 38 byte-equal to main c5665846, tested by their main PRs, + 19 W1-own covered at e8f55f2c; lock package set identical to 3f9acb8a's); rows l6one16058-3f9acb8a-m 43/43, cover16058one-3f9acb8a-l, l6wv16058-3f9acb8a, l6n4, l6w1g, l6w1t, l6wr; gated compiles at e8f55f2c (l6wg + l6wk, l6wna); no in-process row cited for a feed/list/count test",
}
def group(w):
    if re.match(r'R: T:(w1-n5-c-api-tli-0|tli0-trio) newest rc=', w): return 'A'
    if w.startswith('R: T:test-sampleci-agent-package-dark newest rc='): return 'C'
    if w.startswith('R: T:check-sampleci-gss[test-support] newest rc='): return 'D'
    if w == 'R: still running/queued: l6wm16058-e8f55f2c-o.log': return 'W'
    if re.match(r'R: T:w1-zl-export-activity-nextest(-nff)? newest rc=', w): return 'E'
    if re.match(r'R: T:\S*s148a\S* newest rc=', w): return 'M'
    if w.startswith('A: arm bad L9:check-migration-order.sh'): return 'F'
    if w.startswith('A: arm bad scripts/check-chat-design-citations.py'): return 'G'
    if w.startswith('A: arm CB scripts/check-sampleci-package-manifest.sh'): return 'H'
    if w.startswith('A: arm bad scripts/check-routing-eval-evidence.sh'): return 'I'
    if w.startswith('R: T:check-routing-eval-evidence newest rc=2 (l6we16058-e8f55f2c-t.log): routing-eval NO-DATA'): return 'I'
    if w.startswith('C: CI NONE (CI-DISABLED: an IMDS guard input changed'): return 'J'
    if w.startswith(('T: unit ', 'T: scripts-only PR: ', 'G: gated row ')): return 'K'
    return None
def prefix(w):
    m = re.match(r'(R: T:\S+ newest rc=\d+)', w)
    if m: return m.group(1)
    for cut in (' (l6', ' [', ' (l6-'):
        k = w.find(cut)
        if k > 0: w = w[:k]
    return w.rstrip()
bad = 0; out = []
for w in r['why']:
    g = group(w)
    if g is None: print('UNMAPPED', w[:200]); bad = 1; continue
    out.append(f"16058 {H} {prefix(w)} # W1 ONE-OFF {g}: {G[g]}")
for l in out: print(l)
print(f'# {len(out)} lines, unmapped={bad}', file=sys.stderr)
sys.exit(bad)

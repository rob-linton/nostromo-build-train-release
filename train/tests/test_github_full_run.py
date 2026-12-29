"""train/github-full-run: the workflows it builds, and that a dry run pushes nothing. No network."""
import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import time
import shutil
import unittest

import yaml

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "github-full-run")
spec = importlib.util.spec_from_file_location("fullrun", os.path.join(D, "fullrun.py"))
fr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fr)
_p = importlib.util.spec_from_file_location("buildcheck_parts", os.path.join(D, "buildcheck_parts.py"))
parts = importlib.util.module_from_spec(_p)
_p.loader.exec_module(parts)


class Workflows(unittest.TestCase):
    def test_every_step_lands_in_exactly_one_group(self):
        groups = [x.split("\t") for x in fr.read("groups.tsv").splitlines()]
        for b in ("main", "int"):
            for line in fr.read(f"steps.{b}.txt").splitlines():
                if line.startswith("T:"):
                    label = line[2:].split("|")[0]
                    if label in ("whole", "api"):
                        continue
                    self.assertEqual(sum(bool(re.search(r, label)) for _g, r in groups), 1, f"{b} {label}")

    def test_debug_symbols_are_off_in_every_rust_job(self):
        for job, v in yaml.safe_load(fr.tests_workflow())["jobs"].items():
            if job.endswith("-tests"):
                self.assertIn("debuginfo=0 -C strip=symbols", v["env"]["RUSTFLAGS"], job)
                self.assertIn("symbols.sh target", str(v["steps"]), job)
        for want in ("CARGO_PROFILE_DEV_DEBUG=false", "CARGO_PROFILE_DEV_STRIP=symbols", "CARGO_PROFILE_TEST_DEBUG=false", "symbols.sh"):
            self.assertIn(want, fr.read("run.sh"))

    def test_named_jobs_only(self):
        d = yaml.safe_load(fr.tests_workflow(["shard4", "iceberg-tests"], swap=True, fresh_db=True))["jobs"]
        self.assertEqual(d["sample_project-api-tests"]["strategy"]["matrix"]["shard"], [4])
        self.assertIs(d["sample_storage-api-tests"]["if"], False)
        self.assertIsNot(d["iceberg-tests"]["if"], False)
        self.assertIn("FOLD_FRESH_DB", str(d["sample_project-api-tests"]))
        self.assertIn("swap-fr", str(d["iceberg-tests"]))

    def test_iceberg_takes_off_unused_tool_sets_and_says_swap_and_disk(self):
        d = yaml.safe_load(fr.tests_workflow(swap=True))["jobs"]
        for job, size in (("iceberg-tests", "8G"), ("sample_storage-api-tests", "8G"), ("sample_project-api-tests", "8G")):
            self.assertEqual(re.findall(r"fallocate -l (\w+) /swap-fr", str(d[job]["steps"])), [size], job)
        names = {job: [s.get("name") for s in d[job]["steps"]] for job in ("iceberg-tests", "sample_storage-api-tests")}
        off = "Take off tool sets this job never calls"
        self.assertEqual((names["iceberg-tests"].count(off), names["sample_storage-api-tests"].count(off)), (1, 0))
        room = [s for s in d["iceberg-tests"]["steps"] if s.get("name") == "Swap and disk, the two figures"]
        self.assertEqual([s["if"] for s in room], ["always()"])
        with tempfile.TemporaryDirectory() as tmp:
            open(os.path.join(tmp, "room"), "w").write("10 9000\n6100 4000\n50 5000\n")
            out = subprocess.run(["bash", "-ec", room[0]["run"].replace("/dev/shm/room", os.path.join(tmp, "room"))], capture_output=True, text=True)
        self.assertRegex(out.stdout, r"^ROOM iceberg: most swap used 6100 of \d+ MB; free disk at the end \d+ MB; least free disk 4000 MB; 3 readings$", out.stderr)
        self.assertNotIn("/dev/shm/room", str(yaml.safe_load(fr.tests_workflow())["jobs"]))

    def test_cluster_only_tests_are_not_daily_but_can_be_named(self):
        g = lambda f: yaml.safe_load(f[".github/workflows/full-run-rest.yml"][1])["jobs"]["rest"]["strategy"]["matrix"]["group"]
        self.assertNotIn("api-cluster", g(fr.rest_files("main")))
        self.assertEqual(len(g(fr.rest_files("main"))), 21)
        self.assertEqual(g(fr.rest_files("main", ["api-cluster"])), ["api-cluster"])

    def test_the_key_cache_option_is_asked_for_only_where_the_branch_has_it(self):
        t = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "github-full-run", "runner", "tests.yml")).read()
        self.assertNotIn('--features "$FEATURES,sample_project-crypto/test-short-key-cache"', t)
        self.assertIn("grep -q '^test-short-key-cache *=' crates/sample_project-crypto/Cargo.toml", t)

    def test_the_buildcheck_steps_carry_one_pin_and_match_the_cut(self):
        # 18 Dec 2026: L6 re-pinned the cut's buildcheck bundle a0c8e4da -> cf940004 (4 CodeQL waivers, XO); the template kept
        # the old pin, so the daily's security job would have shown the same 4 NEW-BLOCK again
        d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "github-full-run", "runner")
        got = {}
        for b in ("main", "int"):
            lines = [l for l in open(os.path.join(d, f"steps.{b}.txt")).read().split("\n") if l.startswith("T:buildcheck-")]
            self.assertEqual(len(lines), 15, b)
            pins = {m for l in lines for m in re.findall(r"opt/buildcheck/lib/([0-9a-f]{16})", l)}
            self.assertEqual(len(pins), 1, (b, pins))
            got[b] = lines
        self.assertEqual(got["main"], got["int"])
        live = "/var/tmp/example-lane/rr/lintcut/buildcheck-steps.txt"   # the cut's copy (lane 6): compared when this box has it
        if os.path.exists(live):
            cut = [l for l in open(live).read().split("\n") if l]
            self.assertEqual(got["main"], parts.parts(cut), "run buildcheck_parts.py --write: it makes these lines from rr/lintcut/buildcheck-steps.txt")
            old, new = parts.bundle(cut[0])[1], parts.bundle(got["main"][0])[1]
            self.assertEqual(old["codeql-baseline.tsv"], new["codeql-baseline.tsv"])   # the same waivers, to the byte

    def test_codeql_rust_is_three_jobs_and_one_verdict_job_that_always_runs(self):
        # 25 Dec 2026: one job for all three parts was near the 355 minutes a job may take
        wf = lambda f: yaml.safe_load(f[".github/workflows/full-run-rest.yml"][1])["jobs"]
        d = wf(fr.rest_files("main"))
        g = d["rest"]["strategy"]["matrix"]["group"]
        self.assertEqual([x for x in g if x.startswith("security")], ["security", "security-rust-1", "security-rust-2", "security-rust-3"])
        self.assertEqual((d["join"]["needs"], d["join"]["if"], d["join"]["strategy"]["matrix"]["group"]), ("rest", "${{ always() }}", ["security-verdict"]))
        self.assertNotIn("fail-fast", str(d["join"]["strategy"]))
        steps = {l[2:].split("|")[0]: l for l in fr.read("steps.main.txt").splitlines() if l.startswith("T:buildcheck-")}
        self.assertIn("BUILDCHECK_CODEQL_JOIN=$HOME/fr-parts bash $D/buildcheck.sh codeql)", steps["buildcheck-codeql"])
        for n in (1, 2, 3):
            self.assertIn(f"BUILDCHECK_CODEQL_PART={n} bash $D/buildcheck.sh codeqlpart)", steps[f"buildcheck-codeqlpart-{n}"])
        # a hand run of the security group gets the parts and the verdict; one of other groups gets neither; a part alone is refused
        h = wf(fr.rest_files("main", ["security"]))
        self.assertEqual(h["rest"]["strategy"]["matrix"]["group"], ["security", "security-rust-1", "security-rust-2", "security-rust-3"])
        self.assertIn("join", h)
        self.assertEqual(list(wf(fr.rest_files("main", ["light"]))), ["rest"])
        self.assertEqual(list(wf(fr.rest_files("main", steps=["one|cargo test a"]))), ["rest"])
        for bad in (["security-rust-2"], ["security-verdict"]):
            with self.assertRaises(SystemExit):
                fr.rest_files("main", bad)

    def test_a_run_with_no_codeql_verdict_line_is_red_by_name(self):
        part = "BUILDCHECK-VERDICT step=codeqlpart verdict=PASS executed=9 head=aaaaaaaa part=1 scanned, NOT GRADED: the verdict is step=codeql, in the job that joins the parts"
        good = "2026-12-25T01:02:03.1234567Z BUILDCHECK-VERDICT step=codeql verdict=PASS executed=9 head=aaaaaaaa rust-source-files=9"
        bad = "BUILDCHECK-VERDICT step=codeql verdict=FAIL executed=9 head=aaaaaaaa reason= part-2-missing"
        row = lambda i, n, st="completed", c="success": [str(i), n, st, c, "", ""]
        three = [row(1, "rest security")] + [row(n + 1, f"rest security-rust-{n}") for n in (1, 2, 3)]
        everywhere = lambda t: lambda jid: t if jid == "9" else part
        for jobs, text, want, words in (
                (three + [row(9, "rest security-verdict")], good, True, "GREEN"),
                (three, good, False, "the job rest security-verdict is not in the run"),                            # it never ran
                (three + [row(9, "rest security-verdict", c="cancelled")], "", False, "printed 0 lines"),           # cut off
                (three + [row(9, "rest security-verdict")], part, False, "printed 0 lines"),                        # a part's PASS is no verdict
                (three + [row(9, "rest security-verdict", "in_progress", "null")], good, False, "no verdict"),
                (three + [row(9, "rest security-verdict", c="failure")], bad, False, "part-2-missing"),
                (three + [row(9, "rest security-verdict", c="failure")], good, False, "but the job ended failure"),
                ([], "", False, "the job rest security is not in the run"),
                ([row(9, "rest security")], good, True, "GREEN")):                                                  # the runs before the split
            ok, line = fr.codeql_verdict(jobs, everywhere(text))
            self.assertIs(ok, want, line)
            self.assertIn(words, line)
            self.assertTrue(line.startswith("CODEQL GREEN" if want else "CODEQL RED"), line)

    def test_the_light_job_knows_the_verdict_job_too(self):
        # run.sh's own check that each step has exactly one job, on the workflow as built, and with the verdict job taken out
        body = re.search(r"(?ms)^every_step_has_a_job\(\) \{.*?^    if \(k!=1\).*?$", fr.read("run.sh"))[0]
        for cut_join, want in ((False, 0), (True, 1)):
            with tempfile.TemporaryDirectory() as t:
                files = fr.rest_files("main")
                for path, (_m, text) in files.items():
                    if cut_join and path.endswith("full-run-rest.yml"):
                        text = re.sub(r"\n  # JOIN-BEGIN.*?# JOIN-END", "", text, flags=re.S)
                    os.makedirs(os.path.dirname(os.path.join(t, path)), exist_ok=True)
                    with open(os.path.join(t, path), "w") as f:
                        f.write(text)
                r = subprocess.run(["bash", "-c", f"REPO={t}; H={t}/.github/full-run\n{body}\nevery_step_has_a_job"], capture_output=True, text=True)
                self.assertEqual(r.returncode, want, r.stdout[-400:] + r.stderr[-400:])
                self.assertEqual("buildcheck-codeql::this step is in 0 jobs" in r.stdout, cut_join)

    def test_main_runs_the_crypto_key_cache_files_in_the_gated_group(self):
        # 18 Dec 2026 look-back: pr_2026_12_16_kms_local_key_cache_tests compiled to nothing in every job (XO)
        d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "github-full-run", "runner")
        m = open(os.path.join(d, "steps.main.txt")).read()
        self.assertRegex(m, r"(?m)^T:gated-sample_project-crypto\[test-short-key-cache\]\|.*-p sample_project-crypto --features test-short-key-cache --tests ")
        self.assertNotIn("gated-sample_project-crypto", open(os.path.join(d, "steps.int.txt")).read())   # integration has no such feature yet

    def test_the_branch_commit_carries_no_ai_attribution_line(self):
        # the product repo's CLAUDE.md: no AI-attribution lines in commits (L6, 18 Dec 2026)
        t = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "github-full-run", "fullrun.py")).read()
        self.assertNotIn("Co-Authored-By", t)

    def test_the_key_cache_files_are_found_by_their_call_not_a_hand_list(self):
        # 18 Dec 2026: a hand list missed the third S18 file, so main's daily ran it without the option (XO)
        t = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "github-full-run", "runner", "tests.yml")).read()
        self.assertNotRegex(t, r"(?m)^ +SKC_STEMS: ")
        self.assertIn("grep -l 'allow_short_key_cache_for_tests' crates/sample_project-api/tests/*.rs", t)

    def test_billing_rounds_each_job_up_and_skips_jobs_without_a_machine(self):
        t = "2026-12-16T00:00:00Z"
        jobs = [["7", "success", t, "2026-12-16T00:01:01Z"], ["7", "success", t, "2026-12-16T00:00:05Z"], ["7", "skipped", t, t],
                ["0", "cancelled", t, "2026-12-16T00:09:00Z"], ["7", "null", t, "null"]]
        self.assertEqual(fr.billed_minutes(jobs, fr.epoch("2026-12-16T00:10:00Z")), 2 + 1 + 10)

    def test_the_monthly_limit_stops_a_push(self):
        with self.assertRaises(SystemExit):
            fr.check_limit(False, spent=fr.LIMIT_USD)
        fr.check_limit(False, spent=fr.LIMIT_USD - 1)
        fr.check_limit(True, spent=fr.LIMIT_USD * 2)
        real = fr.month_runs
        fr.month_runs = lambda m: (_ for _ in ()).throw(RuntimeError("no answer"))
        try:
            with self.assertRaises(SystemExit):
                fr.check_limit(False)
        finally:
            fr.month_runs = real

    def test_only_ended_old_or_read_throwaway_branches_can_go(self):
        self.assertTrue(fr.can_go("full-run/int-a", 8, True, set()))
        self.assertTrue(fr.can_go("full-run/int-a", 0, True, {"full-run/int-a"}))
        self.assertFalse(fr.can_go("full-run/int-a", 8, False, {"full-run/int-a"}))
        self.assertFalse(fr.can_go("full-run/int-a", 6, True, set()))
        self.assertFalse(fr.can_go("main", 99, True, {"main"}))

    def test_the_system_is_always_named_with_its_own_postgresql(self):
        for v, pg in (("24.04", "16"), ("26.04", "18")):
            for text in (fr.tests_workflow(), fr.rest_files("main")[".github/workflows/full-run-rest.yml"][1]):
                jobs = yaml.safe_load(fr.on_system(text, v))["jobs"].values()
                self.assertEqual({j["runs-on"] for j in jobs}, {f"ubuntu-{v}"})
                images = {j["services"]["postgres"]["image"] for j in jobs if "postgres" in j.get("services", {})}
                self.assertLessEqual(images, {f"postgres:{pg}-alpine"})
        with self.assertRaises(SystemExit):
            fr.main(["rest", "main", "a" * 40, "x", "--dry"])

    def test_unknown_names_are_refused(self):
        for f in (lambda: fr.tests_workflow(["iceberg"]), lambda: fr.rest_files("main", ["nope"]), lambda: fr.rest_files("main", steps=["no bar"])):
            with self.assertRaises(SystemExit):
                f()

    def test_only_runs_only_the_given_steps(self):
        f = fr.rest_files("main", steps=["one|cargo test a", "two|cargo test b"])
        self.assertEqual(yaml.safe_load(f[".github/workflows/full-run-rest.yml"][1])["jobs"]["rest"]["strategy"]["matrix"]["group"], ["only"])
        self.assertEqual(f[".github/full-run/steps.txt"][1], "T:one|cargo test a\nT:two|cargo test b\n")

    def test_api_groups_compile_one_at_a_time(self):
        line = next(x for x in fr.read("run.sh").splitlines() if "api-*" in x)
        for g, want in (("api-cluster", "1"), ("api-other", "1"), ("clippy", "1"), ("clippy-api", "1"), ("tools", "2")):
            self.assertEqual(subprocess.run(["bash", "-c", f"G={g}; J=2; {line}; echo $J"], capture_output=True, text=True).stdout.strip(), want)

    def test_the_folder_a_step_logs_to_is_made_first(self):
        # 16 Dec 2026: integration's chat-tests passed 7,082 tests and ended 1, because its log folder was missing
        self.assertIn("fsched/logs/$(basename", fr.read("steps.int.txt"))
        run = fr.read("run.sh")
        self.assertLess(run.index('mkdir -p "$HOME/fsched/logs/$(basename "$REPO")-$s8"'), run.index('step "$lab"'))

    def test_full_surface_runs_only_its_debug_half_and_says_so(self):
        # the XO, 16 Dec 2026: --debug-only daily, reported PARTIAL. The observer, 28 Dec 2026: the step's name and the job's last line say that the
        # release half did not run, and where it runs; the text said "at each cut", and it had not run since 19 Dec. 29 Dec 2026: three jobs, one part each
        for b in ("main", "int"):
            line = [x for x in fr.read(f"steps.{b}.txt").splitlines() if x.startswith("T:full-surface")]
            self.assertEqual([x.split("|", 1)[0] for x in line], [f"T:full-surface-debug-half-NOT-RUN-release-half-part-{k}" for k in (1, 2, 3)], b)
            for k, x in enumerate(line, 1):
                self.assertIn("--debug-only", x); self.assertIn("release:skipped", x); self.assertIn("PARTIAL", x); self.assertIn(f"FSL_PART={k}/3", x)
                self.assertNotIn("each cut", x)
        end = fr.read("run.sh").rstrip().splitlines()[-5:]
        self.assertIn("$G = full-surface-*", end[0]); self.assertIn("NOT RUN: release half", end[1]); self.assertEqual(end[-1], "exit $fail")

    def test_the_package_job_takes_lakekeeper_only_as_the_package_builds_it(self):
        """A353: the taken program must be built with the package's settings, and its FIPS module's flags checked where it is built.
        A358: the mark is made before the build and handed over with --since, so BOTH of its module's records are judged, not only the newest."""
        step = next(x for x in fr.read("steps.main.txt").splitlines() if x.startswith("T:build-lakekeeper|"))
        order = ["mk=$(mktemp)", "x86_baseline_c_env ours-v3", "build-lakekeeper.sh --arch x86_64", "check-fips-module-cflags.sh --since \"$mk\" tools/lakekeeper-src"]
        at = [step.find(x) for x in order]
        self.assertTrue(-1 not in at and at == sorted(at), step)
        y = fr.read("rest.yml")
        self.assertLess(y.index('"$b.fips-stamp" dist/'), y.index('mv "$b" dist/lakekeeper-bin-x86_64'), "the fingerprint first, then the program")
        self.assertIn("lakekeeper-for-package-", y)

    def test_a_hand_run_of_full_surface_gets_all_its_parts(self):
        for name in ("full-surface", "full-surface-2"):
            wf = yaml.safe_load(fr.rest_files("main", [name, "light"])[".github/workflows/full-run-rest.yml"][1])
            self.assertEqual(wf["jobs"]["rest"]["strategy"]["matrix"]["group"], ["light", "full-surface-1", "full-surface-2", "full-surface-3"])

    # the cut of the full-surface list (29 Dec 2026): a small repo with its own list, its own map of test files to programs and a lane that runs what it is given
    LIST = {"sample_project-api": 23, "sample_project-db": 4}

    def surface(self, d, prog="int(t[1:]) % 5", lane_drops=""):
        for p in ("scripts/classification-bench", "backend", ".github/full-run", "home/fr-out"):
            os.makedirs(os.path.join(d, p))
        w = lambda p, s: open(os.path.join(d, p), "w").write(s)
        w("scripts/classification-bench/full_surface.py", "import sys\nif sys.argv[1] != 'groups': print('OWN', *sys.argv[1:]); sys.exit(7)\n"
          "print('\\t'.join(['g00-sample_project-api', 'sample_project-api', 'x,y', 'test', ' '.join(f't{i}' for i in range(23))]))\n"
          "print('\\t'.join(['g01-sample_project-db', 'sample_project-db', '-', 'test', 'a b c d']))\nprint('\\t'.join(['g02-sample_project-api-lib', 'sample_project-api', '-', 'lib', '--lib']))\n")
        w("scripts/api-test-fold.py", f"import sys\nfor t in sys.argv[4:]: print(t, 'api_%d' % ({prog}), '-', '-', sep='\\t')\n")
        w("scripts/full-surface-classification-lane.sh", 'python3 "$FSL_HELPER" groups > g.tsv || exit 2\nn=$(cut -f5 g.tsv | wc -w); [ -n "' + lane_drops + '" ] && n=$((n-1))\n'
          'echo "TOTALS executed_binaries=$n executed_tests=99 failed_targets=[]"; echo "FULL-SURFACE VERDICT=PARTIAL arms=debug:pass,release:skipped"; exit 2\n')
        w(".github/full-run/fsl_part.py", fr.read("fsl_part.py"))
        return d

    def part(self, d, k, *a):
        return subprocess.run([sys.executable, os.path.join(d, ".github/full-run/fsl_part.py"), *a], env=dict(os.environ, FSL_PART=k), capture_output=True, text=True)

    def test_the_parts_of_full_surface_are_the_uncut_list(self):
        with tempfile.TemporaryDirectory() as d:
            self.surface(d)
            got, programs = [], []
            for k in ("1/3", "2/3", "3/3"):
                r = self.part(d, k, "groups"); self.assertEqual(r.returncode, 0, r.stderr)
                rows = [x.split("\t") for x in r.stdout.splitlines()]
                got += [(x[0], t) for x in rows for t in x[4].split()]
                programs.append({int(t[1:]) % 5 for x in rows if x[0].startswith("g00") for t in x[4].split()})
            self.assertEqual(sorted(got), sorted([("g00-sample_project-api", f"t{i}") for i in range(23)] + [("g01-sample_project-db", t) for t in "abcd"] + [("g02-sample_project-api-lib", "--lib")]))
            self.assertEqual(programs[0] & programs[1], set()); self.assertEqual(programs[2], set())   # a program is built on one machine only
            self.assertEqual(self.part(d, "1/3", "coverage", "--floor", "3").stdout, "OWN coverage --floor 3\n")   # everything else is the commit's own
            for bad in ("", "0/3", "4/3", "1/4"):
                self.assertNotEqual(self.part(d, bad, "groups").returncode, 0)

    def test_a_file_without_a_program_is_a_red_never_a_shorter_list(self):
        with tempfile.TemporaryDirectory() as d:
            self.surface(d); p = os.path.join(d, "scripts/api-test-fold.py"); s = open(p).read(); open(p, "w").write(s.replace("sys.argv[4:]", "sys.argv[5:]"))
            r = self.part(d, "1/3", "groups"); self.assertNotEqual(r.returncode, 0); self.assertEqual(r.stdout, "")

    def test_each_part_says_how_many_files_it_had_and_how_many_ran(self):
        for drops, want, words in (("", 0, "10 files ran of 10 files"), ("x", 1, "9 files ran of 10 files")):
            with tempfile.TemporaryDirectory() as d:
                self.surface(d, lane_drops=drops)
                line = next(x for x in fr.read("steps.main.txt").splitlines() if "part-1|" in x and "full-surface" in x).split("|", 1)[1]
                r = subprocess.run(["bash", "-c", line], cwd=os.path.join(d, "backend"), env=dict(os.environ, HOME=os.path.join(d, "home")), capture_output=True, text=True)
                self.assertEqual(r.returncode, want, r.stdout + r.stderr); self.assertIn(words, r.stdout); self.assertIn("the uncut list has 28", r.stdout)
                self.assertEqual(len(open(os.path.join(d, "home/fr-out/uncut.files")).read().split("\n")) - 1, 28)

    def test_only_the_runners_own_words_mean_a_lost_machine(self):
        apt = "After this operation, 647 MB of additional disk space will be used.\nthe usual cause is ENOSPC (No space left on device)"
        self.assertEqual(fr.machine_lost(apt, "Process completed with exit code 1."), "")
        self.assertIn("shutdown", fr.machine_lost("##[error]The runner has received a shutdown signal. This can", ""))
        self.assertIn("lost comm", fr.machine_lost("", "The hosted runner lost communication with the server. Any"))
        self.assertIn("disk", fr.machine_lost("##[warning]You are running out of disk space. The runner will stop", ""))

    def test_dry_builds_the_commit_and_pushes_nothing(self):
        with tempfile.TemporaryDirectory() as t:
            g = lambda *a: subprocess.run(["git", "-C", t + "/r", "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True, text=True).stdout.strip()
            subprocess.run(["git", "init", "-q", "--bare", t + "/o"], check=True); subprocess.run(["git", "init", "-q", t + "/r"], check=True)
            g("remote", "add", "origin", t + "/o"); g("config", "user.name", "t"); g("config", "user.email", "t@t"); g("commit", "-q", "--allow-empty", "-m", "x")
            sha, fr.REPO = g("rev-parse", "HEAD"), t + "/r"
            c = fr.push("main", sha, "x", {"a/b": ("100755", "hi\n")}, "t", True)
            self.assertEqual(g("rev-parse", c + "^"), sha)
            self.assertIn("a/b", g("ls-tree", "-r", "--name-only", c))
            self.assertEqual(subprocess.run(["git", "-C", t + "/o", "for-each-ref"], capture_output=True, text=True).stdout, "")
            with self.assertRaises(SystemExit):
                fr.push("main", "FETCH_HEAD", "x", {}, "t", True)


class SkipUnmoved(unittest.TestCase):
    # the Captain, /blockers 18 Dec 2026: a daily run is skipped when the branch tip is the commit its last daily pair ran on
    def test_last_daily_is_the_newest_complete_pairs_base(self):
        with tempfile.TemporaryDirectory() as t:
            def g(*a, cwd=t + "/r"):
                return subprocess.run(["git", "-C", cwd, *a], capture_output=True, text=True, check=True).stdout.strip()
            subprocess.run(["git", "init", "-q", "--bare", t + "/o"], check=True)
            subprocess.run(["git", "init", "-q", t + "/r"], check=True)
            g("remote", "add", "origin", t + "/o"); g("config", "user.name", "t"); g("config", "user.email", "t@t")
            g("commit", "-q", "--allow-empty", "-m", "a"); a = g("rev-parse", "HEAD")
            g("commit", "-q", "--allow-empty", "-m", "b"); b = g("rev-parse", "HEAD")
            old, fr.REPO = fr.REPO, t + "/r"
            try:
                self.assertIsNone(fr.last_daily("int"), "no daily yet: run")
                for sha, sfx in ((a, "daily-20261216"), (a, "daily-20261216r"), (b, "daily-20261217")):
                    fr.push("int", sha, sfx, {"x": ("100644", "1\n")}, "t", True)
                    c = g("commit-tree", g("write-tree"), "-p", sha, "-m", "run")
                    g("push", "-q", "origin", f"{c}:refs/heads/full-run/int-{sfx}")
                self.assertEqual(fr.last_daily("int"), a, "17 Dec has only its tests run: the 16 Dec pair counts")
                c = g("commit-tree", g("write-tree"), "-p", b, "-m", "run")
                g("push", "-q", "origin", f"{c}:refs/heads/full-run/int-daily-20261217r")
                self.assertEqual(fr.last_daily("int"), b, "the newest complete pair")
                self.assertIsNone(fr.last_daily("main"), "another branch's runs do not count")
                c = g("commit-tree", g("write-tree"), "-p", a, "-m", "run")
                g("push", "-q", "-f", "origin", f"{c}:refs/heads/full-run/int-daily-20261217r")
                self.assertIsNone(fr.last_daily("int"), "a pair on two commits: run")
            finally:
                fr.REPO = old

    def test_daily_sh_skips_an_unmoved_tip(self):
        s = open(os.path.join(D, "daily.sh")).read()
        self.assertIn('if [ "$last" = "$sha" ] && [ "${FULLRUN_DAILY_FORCE:-}" != 1 ]', s)
        self.assertLess(s.index("SKIPPED-UNMOVED"), s.index('fullrun.py" tests'))

    def test_daily_sh_not_twice_within_twelve_hours(self):
        # 26 Dec 2026: a pair started in the evening is not started again by the next morning's timer. 28 Dec 2026: a pair started 18 h before must
        # not stop it, though its name has the same UTC date (that morning main's run was skipped, and only the service's log said so).
        with tempfile.TemporaryDirectory() as t:
            g = lambda *a, **e: subprocess.run(["git", "-C", t + "/r", "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True, text=True, env=dict(os.environ, **e)).stdout.strip()
            subprocess.run(["git", "init", "-q", "--bare", t + "/o"], check=True); subprocess.run(["git", "init", "-q", "-b", "main", t + "/r"], check=True)
            g("remote", "add", "origin", t + "/o"); g("commit", "-q", "--allow-empty", "-m", "x"); g("push", "-q", "origin", "main")
            os.mkdir(t + "/d"); os.mkdir(t + "/tell")
            for f in ("daily.sh", "fullrun.py"):
                shutil.copy(os.path.join(D, f), t + "/d/real-" + f)
            shutil.copy(os.path.join(D, "daily.sh"), t + "/d/daily.sh")
            with open(t + "/d/fullrun.py", "w") as f:      # the real reading of the pairs; a start only says what it was asked to start
                f.write("import sys, os, runpy\nh = os.path.dirname(os.path.abspath(__file__))\nif sys.argv[1] in ('tests', 'rest'): print('START', sys.argv[1], sys.argv[4])\n"
                        "elif sys.argv[1] == 'recent-pair':\n    m = runpy.run_path(h + '/real-fullrun.py'); m['recent_pair'].__globals__['REPO'] = os.environ['FULLRUN_PRODUCT_REPO']\n"
                        "    print(m['recent_pair'](sys.argv[2], float(sys.argv[4])) or '')\n")
            utc = lambda h: time.strftime("%Y%m%d", time.gmtime(time.time() - h * 3600))

            def run(**env):
                r = subprocess.run(["bash", t + "/d/daily.sh", "main"], capture_output=True, text=True, env=dict(os.environ, FULLRUN_PRODUCT_REPO=t + "/r", FULLRUN_TELL_DIR=t + "/tell", **env))
                self.assertEqual(r.returncode, 0, r.stderr)
                return r.stdout.count("START"), "SKIPPED-HAS-RUN" in r.stdout, len(os.listdir(t + "/tell"))

            def branch(name, hours):
                at = f"@{int(time.time() - hours * 3600)} +0000"
                c = g("commit-tree", "HEAD^{tree}", "-p", "HEAD", "-m", "run", GIT_COMMITTER_DATE=at, GIT_AUTHOR_DATE=at)
                g("push", "-q", "-f", "origin", f"{c}:refs/heads/full-run/{name}")
            self.assertEqual(run(), (2, False, 0), "nothing yet: both start, nobody is told")
            for b in (f"main-daily-{utc(0)}", f"main-daily-{utc(0)}r"):
                branch(b, 18)
            self.assertEqual(run(), (2, False, 0), "28 Dec: today's UTC date in the name, but started 18 hours ago")
            for b in (f"main-daily-{utc(24)}n", f"main-daily-{utc(24)}nr"):
                branch(b, 23.7)
            self.assertEqual(run(), (2, False, 0), "yesterday's hand pair does not stop today's run")
            for b in (f"int-daily-{utc(0)}", f"int-daily-{utc(0)}r", f"main-daily-{utc(0)}n"):
                branch(b, 1)
            self.assertEqual(run(), (2, False, 0), "another branch, and half a pair, do not count")
            branch(f"main-daily-{utc(0)}nr", 1)
            self.assertEqual(run(), (0, True, 1), "a whole pair of an hour ago: skipped, and a page says so")
            self.assertEqual(run(FULLRUN_DAILY_FORCE="1"), (2, False, 1))


if __name__ == "__main__":
    unittest.main()

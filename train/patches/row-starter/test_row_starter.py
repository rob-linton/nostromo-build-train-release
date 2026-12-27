"""row_starter.py on a made-up product repo, handoff folder, store and launcher. Nothing outside the temporary folder is touched."""
import json, os, sqlite3, subprocess, sys, tempfile, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
GOOD = ['api:pr_2026_a_tests', 'lib:routes::files', 'lib:sample::tests::case_007', 'crate:sample_project-vector:-:lib:-', 'crate:sampleci-mcp:mcp-server:test:words_tests', 'fmt:sampleci-mcp']


def sh(*a, cwd=None):
    return subprocess.run(a, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class T(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory(prefix='rowstart-')
        t = self.t = self.td.name
        self.addCleanup(self.td.cleanup)
        for d in ('hand', 'rr/launch', 'src', 'state'):
            os.makedirs(f'{t}/{d}')
        s = f'{t}/src'
        sh('git', 'init', '-q', '-b', 'main', s)
        sh('git', '-C', s, 'config', 'user.email', 't@example.invalid'); sh('git', '-C', s, 'config', 'user.name', 't')
        for p, x in {'backend/crates/sample_project-api/Cargo.toml': '[features]\ns3 = []\n', 'backend/crates/sample_project-api/tests/pr_2026_a_tests.rs': '',
                     'backend/crates/sample_project-api/tests/pr_2026_12_04_s1325_guide_timing_tests.rs': '', 'backend/crates/sample_project-api/src/routes/files.rs': '', 'backend/crates/sample_project-api/src/lib.rs': '',
                     'backend/crates/sample_project-vector/Cargo.toml': '[features]\nqdrant = []\n', 'backend/crates/sampleci-mcp/Cargo.toml': '[features]\nmcp-server = []\n[dependencies]\nserde = "1"\n',
                     'backend/crates/sampleci-mcp/tests/words_tests.rs': '', 'backend/crates/sampleci-mcp/src/lib.rs': ''}.items():
            os.makedirs(os.path.dirname(f'{s}/{p}'), exist_ok=True)
            open(f'{s}/{p}', 'w').write(x)
        sh('git', '-C', s, 'add', '.'); sh('git', '-C', s, 'commit', '-qm', 'base')
        self.db = f'{t}/state.db'
        c = sqlite3.connect(self.db); c.execute('create table rows (tag, sha, state)'); c.commit(); c.close()
        self.launch = f'{t}/launch.py'
        open(self.launch, 'w').write(f'#!{sys.executable}\nimport json,sys\nopen({t + "/calls"!r},"a").write(json.dumps(sys.argv[1:])+"\\n")\nprint("ok slot 2a")\n')
        os.chmod(self.launch, 0o755)
        self.run_it()                     # the first pass: takes nothing

    def head(self, i):
        s = f'{self.t}/src'
        open(f'{s}/n{i}', 'w').write(str(i))
        sh('git', '-C', s, 'add', '.'); sh('git', '-C', s, 'commit', '-qm', f'c{i}')
        return sh('git', '-C', s, 'rev-parse', 'HEAD')

    def bundle(self, i, steps=GOOD, text=None, ready=True, age=600, head=None):
        h = self.head(i); b = f'{self.t}/hand/l9-x{i}-{h[:10]}.bundle'
        sh('git', '-C', f'{self.t}/src', 'branch', '-f', f'b{i}', h)
        sh('git', '-C', f'{self.t}/src', 'bundle', 'create', b, f'b{i}', f'^{h}~1')
        open(b + '.steps', 'w').write(text if text is not None else ''.join([f'head {head or h}\n'] + [f'step {s}\n' for s in steps]))
        if ready:
            open(b + '.READY', 'w').close()
        for x in (b, b + '.steps'):
            os.utime(x, (time.time() - age,) * 2)
        return h, b

    def run_it(self, *a, **env):
        e = dict(os.environ, ROWSTART_HANDOFF=self.t + '/hand', ROWSTART_RR=self.t + '/rr', ROWSTART_DB=self.db, ROWSTART_SRC=self.t + '/src',
                 ROWSTART_DIR=self.t + '/state', ROWSTART_LAUNCH=self.launch, **env)
        e.pop('ROWSTART_OFF', None)
        p = subprocess.run([sys.executable, '-B', HERE + '/row_starter.py', *a], capture_output=True, text=True, env=e)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def calls(self):
        try:
            return [json.loads(l) for l in open(self.t + '/calls')]
        except FileNotFoundError:
            return []

    def row(self, sha, state='running'):
        c = sqlite3.connect(self.db); c.execute('insert into rows values (?,?,?)', ('x', sha, state)); c.commit(); c.close()

    def test_a_finished_head_is_started_once_with_its_steps_as_arguments(self):
        h, b = self.bundle(1)
        self.assertIn('STARTED', self.run_it())
        self.run_it()
        self.assertEqual(self.calls(), [[h, b, *GOOD]])

    def test_a_command_in_a_step_is_never_started(self):
        bad = ['api:x;touch${IFS}y', 'api:$(id)', "crate:sampleci-mcp:-:test:words_tests'|id", 'lib:routes::files/)|id', 'crate:sampleci-mcp:mcp-server --help:lib:-',
               'cargo', 'all:sampleci-mcp:-', 'clippy:sampleci-mcp:-', 'crate:../x:-:lib:-', 'fmt:-p', 'api:../../x']
        for i, s in enumerate(bad):
            self.bundle(i, ['api:pr_2026_a_tests', s])
        out = self.run_it()
        self.assertEqual(self.calls(), []); self.assertEqual(out.count('LEFT-TO-L6'), len(bad), out)

    def test_a_name_that_is_not_in_the_head_is_left_to_lane_6(self):
        bad = ['api:pr_2026_b_tests', 'lib:routes::nothing', 'crate:nothing:-:lib:-', 'crate:sampleci-mcp:serde:lib:-', 'crate:sampleci-mcp:-:test:other', 'crate:sample_project-api:-:lib:-',
               'api:pr_2026_12_04_s1325_guide_timing_tests', 'lib:lib', 'crate:sampleci-mcp:-:lib:lib']
        for i, s in enumerate(bad):
            self.bundle(i, [s])
        self.assertEqual(self.run_it().count('LEFT-TO-L6'), len(bad)); self.assertEqual(self.calls(), [])

    def test_a_file_with_anything_else_in_it_is_left_to_lane_6(self):
        h = 'a' * 40
        for i, x in enumerate(['', 'step api:x\n', f'head {h}\n', f'head {h}\nrun id\n', f'head {h}\nstep api:x extra\n', f'head {h}\nhead {h}\nstep api:x\n', 'step\x00', 'é']):
            self.bundle(i, text=x)
        self.assertEqual(self.run_it().count('LEFT-TO-L6'), 8); self.assertEqual(self.calls(), [])

    def test_the_id_must_be_the_head_of_the_bundle(self):
        self.bundle(1, head='b' * 40)
        self.assertIn('not the head of this bundle', self.run_it()); self.assertEqual(self.calls(), [])

    def test_not_ready_replaced_or_still_being_written_waits(self):
        self.bundle(1, ready=False)
        _, b = self.bundle(2); open(b + '.SUPERSEDED', 'w').close()
        self.bundle(3, age=5)
        self.run_it(); self.assertEqual(self.calls(), [])

    def test_a_head_that_has_a_row_gets_no_second_one(self):
        h1, _ = self.bundle(1); self.row(h1, 'notrun')
        h2, _ = self.bundle(2); open(f'{self.t}/rr/launch/l9Aa-{h2[:8]}-2a.json', 'w').close()
        self.assertEqual(self.run_it().count('HAS-ROW'), 2); self.assertEqual(self.calls(), [])

    def test_no_start_when_the_slots_are_needed_and_the_head_keeps_its_turn(self):
        h, _ = self.bundle(1)
        for i in range(4):
            self.row(f'{i:040d}')
        self.assertIn('WAITS', self.run_it(ROWSTART_SLOTS='12')); self.assertEqual(self.calls(), [])
        self.run_it(); self.assertEqual(len(self.calls()), 1)

    def test_three_a_pass_and_the_oldest_first(self):
        hs = [self.bundle(i, age=5000 - i * 100)[0] for i in range(4)]
        self.run_it(); self.assertEqual([c[0] for c in self.calls()], hs[:3])
        self.run_it(); self.assertEqual([c[0] for c in self.calls()], hs)

    def test_the_off_file_stops_it(self):
        self.bundle(1); open(self.t + '/rr/ROW-STARTER-OFF', 'w').close()
        self.assertIn('OFF', self.run_it()); self.assertEqual(self.calls(), [])

    def test_what_lay_there_before_the_first_pass_stays_lane_6s(self):
        self.bundle(1); os.remove(self.t + '/state/seen.json')
        self.assertIn('FIRST-PASS 1', self.run_it()); self.run_it(); self.assertEqual(self.calls(), [])

    def test_a_launch_that_fails_is_said_and_not_repeated(self):
        self.bundle(1); open(self.launch, 'w').write('#!/bin/sh\necho no slot; exit 3\n')
        self.assertIn('LAUNCH-FAILED', self.run_it()); self.assertNotIn('LAUNCH-FAILED', self.run_it())

    def test_the_lane_sees_a_launch_that_failed(self):
        _, b = self.bundle(1); open(self.launch, 'w').write('#!/bin/sh\nexit 3\n'); self.run_it()
        self.assertIn('ended with 3', open(b + '.steps.REFUSED').read())
        _, b = self.bundle(2); os.remove(self.launch); self.run_it()
        self.assertIn('did not answer', open(b + '.steps.REFUSED').read())

    def test_the_lane_sees_a_refusal_in_one_plain_line_and_nothing_is_written_over(self):
        _, b = self.bundle(1, ['api:$(id)\x1b[31m']); _, c = self.bundle(2, ['api:nothing']); _, d = self.bundle(3, ['api:nothing']); _, e = self.bundle(4)
        os.symlink(self.t + '/victim', c + '.steps.REFUSED'); open(d + '.steps.REFUSED', 'w').write('older')
        self.run_it(); s = open(b + '.steps.REFUSED').read()
        self.assertEqual(s.count('\n'), 1); self.assertIn('not a step of the list', s); self.assertNotIn('\x1b', s)
        self.assertFalse(os.path.exists(self.t + '/victim')); self.assertEqual(open(d + '.steps.REFUSED').read(), 'older')
        self.assertFalse(os.path.exists(e + '.steps.REFUSED'))

    def test_the_store_is_emptied_after_seven_days_and_not_before(self):
        self.bundle(1); self.run_it(); born = self.t + '/state/objects.git/born'
        self.bundle(2); os.utime(born, (time.time() - 6 * 86400,) * 2); self.assertNotIn('STORE-EMPTIED', self.run_it())
        self.bundle(3); os.utime(born, (time.time() - 8 * 86400,) * 2); self.assertIn('STORE-EMPTIED', self.run_it())
        self.assertEqual(len(self.calls()), 3); self.assertLess(time.time() - os.stat(born).st_mtime, 60)

    def test_dry_starts_nothing_says_each_head_once_and_takes_none_from_the_real_program(self):
        self.run_it('--dry')              # its own first pass
        h, b = self.bundle(1); _, c = self.bundle(2, ['api:nothing']); before = sorted(os.listdir(self.t + '/hand')), open(self.t + '/state/seen.json').read()
        out = self.run_it('--dry'); self.assertIn('WOULD-START ' + h, out); self.assertIn('WOULD-REFUSE', out)
        self.assertNotIn('WOULD-', self.run_it('--dry')); self.assertEqual(self.calls(), [])
        self.assertEqual((sorted(os.listdir(self.t + '/hand')), open(self.t + '/state/seen.json').read()), before)
        self.run_it(); self.assertEqual([x[0] for x in self.calls()], [h])

    def test_the_product_repo_is_not_written(self):
        self.bundle(1); r = f'{self.t}/src'
        state = lambda: (sh('git', '-C', r, 'for-each-ref'), sh('git', '-C', r, 'count-objects', '-v'))
        b = state(); self.run_it(); self.assertEqual(state(), b); self.assertEqual(len(self.calls()), 1)


if __name__ == '__main__':
    unittest.main()

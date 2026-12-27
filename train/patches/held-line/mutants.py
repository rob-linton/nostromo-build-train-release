"""Takes one condition out of held_line.py at a time and runs the tests on it: every one must be caught."""
import subprocess, sys
s = open('held_line.py').read()
M = {'operator': ("if OPERATOR.search(w.holds.get(n, '')):", "if False:"), 'operator, last entry only': ("OPERATOR.search(w.holds.get(n, ''))", "OPERATOR.search(w.holds.get(n, '').split('Z L6')[-1])"),
     'captain': ("(operator|captain)", "(operator)"), 'no-arm said': ("{'ONLY-ROWS', 'NO-ARM'}", "{'ONLY-ROWS'}"), 'asks': ("L6: is the hold over? If not, please write", "L6: please lift it, or write"),
     'moved head': ("if not sha.startswith(h) or n in w.merged:", "if n in w.merged:"), 'landed': ("if not sha.startswith(h) or n in w.merged:", "if not sha.startswith(h):"),
     'hold of another head': ("if here and kinds.endswith('MET')", "if kinds.endswith('MET')"), # "and '=open' not in kinds" is not here: judge() never says MET while an order is open, so it is a second lock on the same door
    
     'running row on a met hold': ("if not rest and not running:\n                    add('HOLD-MET'", "if not rest:\n                    add('HOLD-MET'"),
     'red or clash on a met order': ("elif order and not any(re.match(r'[MDBP]: |R: T:|R: \\S+ ended', x) for x in rest):", "elif order:"),
     'met without an order': ("elif order and not any(", "elif not any("), 'others still open': ("and not others and", "and"), 'a join is wanted': ("and not re.search(r'\\bL\\d+ joins", "and not re.search(r'NEVER|\\bLx\\d+ joins"),
     'question unsigned': ("not re.search(r'OBSERVER|XO', kinds) and not rest and", "not re.search(r'OBSERVER|XO', kinds) and"), 'question on a play': ("and not pw.asks_for_a_play(last) and", "and"),
     'arm with a hold': ("if n not in w.held and arm and", "if arm and"), 'arm with more missing': ("and arm and not rest and", "and arm and"), 'arm, half an hour': (">= ARM_STAND:", ">= 0:"), 'arm, no row at all': ("and not running and rows and", "and not running and (rows or [('x', 0, 0)]) and"),
     'every red': ("if got and all(got.values()):", "if got and any(got.values()):"), 'red without a file': ("and all(redfiles.get(r) for r in reds)", ""), 'red with a clash': ("and not any(x.startswith('M: ') for x in why) and all", "and all"),
     'red, row running': ("if reds and not running and", "if reds and"), 'script without a test': ("if k and '--self-test' in w.git.text(sha, k[1]):", "if k:"), 'only lane rows': ("len(lane) == len(running) and", ""),
     'figure never said': ("if f[0] not in FIGURE and k not in said", "if k not in said"), 'ten minutes': ("and now - t >= STAND:", ":"), 'once': ("and k not in said and", "and"), 'starts again': ("        del seen[k]   # gone", "        pass   # gone"),
     'dry': ("    if write:\n", "    if True:\n"), 'own objects': ("GIT_OBJECT_DIRECTORY=self.tmp.name, ", ""), 'four rounds': ("rs[-ROUNDS:]", "rs"), 'keyword': ("if k and x.startswith('B: merge bar: '):", "if x.startswith('B: '):\n                    k = k or [0, 'x']")}
alive = 0
for k, (a, b) in M.items():
    if s.count(a) != 1: print('NOT APPLIED', k, s.count(a)); alive += 1; continue
    open('mut/held_line.py', 'w').write(s.replace(a, b)); r = subprocess.run([sys.executable, '-B', 'mut/test_held_line.py'], capture_output=True, text=True)
    if r.returncode == 0: print('SURVIVED', k); alive += 1
print('%d mutants, %d not caught' % (len(M), alive))

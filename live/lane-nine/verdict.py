#!/usr/bin/env python3
"""L9 15 Dec REVIEW-VERDICT writer (the ONLY writer of /var/tmp/lane-nine/review-verdicts.tsv; append-only).
usage: verdict.py <PR> <head40> CLEAN|HIGH <note words...>   [VERDICT_FILE=<path> for fixtures; VERDICT_NO_GH=1 skips the live check]
Refuses unless <head40> is the PR's live GitHub head right now, so a verdict can never name a head the PR does not have."""
import fcntl, json, os, re, subprocess, sys, time
FILE = os.environ.get('VERDICT_FILE', '/var/tmp/lane-nine/review-verdicts.tsv')
LINE = re.compile(r'([1-9][0-9]{0,6})\t([0-9a-f]{40})\t(CLEAN|HIGH)\t(20[0-9]{2}-[01][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]Z)\t([^\t]*)')
def die(m): print('VERDICT-REFUSED: ' + m, file=sys.stderr); sys.exit(1)
a = sys.argv[1:]
if len(a) < 4: die('usage: verdict.py <PR> <head40> CLEAN|HIGH <note words...>')
pr, head, v, note = a[0], a[1], a[2], ' '.join(a[3:]).strip()
if not re.fullmatch(r'[1-9][0-9]{0,6}', pr): die(f'PR {pr!r} is not a number')
if not re.fullmatch(r'[0-9a-f]{40}', head): die('head must be the full 40-hex sha')
if v not in ('CLEAN', 'HIGH'): die(f'verdict {v!r} is not CLEAN or HIGH')
if not note or len(note) > 300 or re.search(r'[\t\r\n\x00-\x1f]', note): die('note must be 1-300 printable characters, no tabs or newlines')
if os.environ.get('VERDICT_NO_GH') != '1':
    r = subprocess.run(['gh', 'pr', 'view', pr, '-R', 'ExampleOrg/sample_project', '--json', 'headRefOid,state'], capture_output=True, text=True, timeout=60)
    if r.returncode != 0: die(f'could not read PR #{pr} from GitHub (rc {r.returncode})')
    j = json.loads(r.stdout)
    if j.get('headRefOid') != head: die(f"#{pr}'s live head is {str(j.get('headRefOid'))[:8]}, not {head[:8]}: read the delta first")
    if j.get('state') != 'OPEN': die(f"#{pr} is {j.get('state')}, not OPEN")
utc = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
line = f'{pr}\t{head}\t{v}\t{utc}\t{note}'
if not LINE.fullmatch(line): die('internal: the line does not match the signer pattern')
fd = os.open(FILE, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
try:
    fcntl.flock(fd, fcntl.LOCK_EX)
    if os.fstat(fd).st_size:
        with open(FILE, 'rb') as fh: fh.seek(-1, 2); last = fh.read(1)
        if last != b'\n': die('the file does not end in a newline: fix it by hand (the signer is failing closed)')
    os.write(fd, (line + '\n').encode()); os.fsync(fd)
finally: os.close(fd)
print(f'VERDICT-WRITTEN #{pr} {head[:8]} {v} {utc}')

#!/usr/bin/env python3
"""squash-msg.py --git-dir G --base B --head H --pr N --title T --subject-out F1 --body-out F2

Compose the squash message merge-pinned.sh passes to `gh pr merge --squash` (XO 11 Dec, no-AI-trailer rule):
  subject = "<PR title> (#N)"  (GitHub's own default squash title shape)
  body    = every commit message in B..H, oldest first, each as "* <subject>" + its body, with every
            attribution trailer line removed: Co-Authored-By / Co-authored-by (any author), and
            "Generated with [Claude Code]" / "Generated with Claude" lines (any leading emoji).
Exit 0 and write both files; exit 1 (writing nothing usable) if the composed body still matches a trailer
pattern (fail closed) or the range has no commits; exit 2 on bad arguments or an unreadable range.
"""
import argparse, re, subprocess, sys

TRAILER = re.compile(r'^\s*(?:co-authored-by\s*:.*|\S*\s*generated with \[?claude(?: code)?\]?.*)$', re.I)

def strip_trailers(msg):
    """Pure. msg with every trailer line removed and runs of blank lines (and trailing blanks) collapsed."""
    out = [l for l in msg.splitlines() if not TRAILER.match(l)]
    txt = re.sub(r'\n{3,}', '\n\n', '\n'.join(out)).strip('\n')
    return txt

def compose(messages):
    """Pure. The body from commit messages (oldest first)."""
    parts = []
    for m in messages:
        m = strip_trailers(m)
        if not m: continue
        subj, _, rest = m.partition('\n')
        parts.append('* ' + subj + (('\n' + rest.strip('\n')) if rest.strip() else ''))
    return '\n\n'.join(parts) + ('\n' if parts else '')

def main():
    a = argparse.ArgumentParser()
    for k in ('git-dir', 'base', 'head', 'pr', 'title', 'subject-out', 'body-out'): a.add_argument('--' + k, required=True)
    o = a.parse_args()
    r = subprocess.run(['git', '--git-dir', o.git_dir, 'log', '--reverse', '--format=%B%x1e', f'{o.base}..{o.head}'],
                       capture_output=True, text=True)
    if r.returncode != 0: print('SQUASH-MSG COULD-NOT-LOOK: ' + r.stderr.strip()[:200], file=sys.stderr); return 2
    msgs = [m.strip('\n') for m in r.stdout.split('\x1e') if m.strip()]
    if not msgs: print('SQUASH-MSG STOP: no commits in range', file=sys.stderr); return 1
    title = strip_trailers(o.title).strip()
    subject = f'{title} (#{o.pr})'
    body = compose(msgs)
    if any(TRAILER.match(l) for l in (subject + '\n' + body).splitlines()):
        print('SQUASH-MSG STOP: a trailer survived composition', file=sys.stderr); return 1
    open(o.subject_out, 'w').write(subject + '\n'); open(o.body_out, 'w').write(body)
    print(f'SQUASH-MSG OK commits={len(msgs)} stripped={sum(sum(1 for l in m.splitlines() if TRAILER.match(l)) for m in msgs)}')
    return 0

if __name__ == '__main__': sys.exit(main())

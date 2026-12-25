#!/usr/bin/env python3
"""squash-msg.py --git-dir G --base B --head H --pr N --title T --subject-out F1 --body-out F2

Compose the squash message merge-pinned.sh passes to `gh pr merge --squash` (XO 11 Dec, no-AI-trailer rule):
  subject = "<PR title> (#N)"  (GitHub's own default squash title shape)
  body    = every commit message in B..H, oldest first, each as "* <subject>" + its body, with every
            AI attribution removed: a Co-Authored-By / Co-authored-by line naming an AI author (Claude, Anthropic,
            OpenAI/ChatGPT/GPT, Copilot, Gemini, or a noreply address of those) and "Generated with [Claude Code]" /
            "Generated with Claude" lines (any leading emoji). A PERSON's Co-authored-by trailer ("Name <email>") is
            KEPT: each distinct one once, as GitHub's trailer block at the end of the body (L9 20 Dec, XO ask: #87785's
            squash e098a08e dropped a SampleCompany engineer's credit). A malformed Co-authored-by line (no <email>) is dropped.
Exit 0 and write both files; exit 1 (writing nothing usable) if the composed body still matches a trailer
pattern (fail closed) or the range has no commits; exit 2 on bad arguments or an unreadable range.
"""
import argparse, os, re, subprocess, sys

TRAILER = re.compile(r'^\s*(?:co-authored-by\s*:.*|\S*\s*generated with \[?claude(?: code)?\]?.*)$', re.I)   # any trailer-shaped line
AI = re.compile(r'claude|anthropic|openai|chatgpt|\bgpt\b|copilot|gemini|\[bot\]', re.I)   # L9 20 Dec: an AI author, by name or address
HUMAN = re.compile(r'^\s*co-authored-by\s*:\s*([^<>@\n]*[^<>@\s])\s*<([^<>\s@]+@[^<>\s@]+\.[^<>\s@]+)>\s*$', re.I)
def is_ai(l):
    """Pure. True for a trailer line to strip: Generated-with, an AI co-author, or a malformed Co-authored-by."""
    if not TRAILER.match(l): return False
    m = HUMAN.match(l)
    return not m or bool(AI.search(l))
def humans(msgs):
    """Pure. Each distinct person's Co-authored-by trailer, normalised, in first-seen order."""
    seen, out = set(), []
    for msg in msgs:
        for l in msg.splitlines():
            m = HUMAN.match(l)
            if m and not AI.search(l):
                t = f'Co-authored-by: {m.group(1).strip()} <{m.group(2)}>'
                if t.lower() not in seen: seen.add(t.lower()); out.append(t)
    return out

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
    hs = humans(messages)
    return '\n\n'.join(parts + (['\n'.join(hs)] if hs else [])) + ('\n' if parts or hs else '')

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
    # L6 26 Dec (XO): a written squash text for an INTERNAL change: squash-text/<PR>.txt beside this script takes the place of the
    # commit messages (people's co-author trailers stay). A file that is there but empty or unreadable stops the merge: fail closed.
    own = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'squash-text', f'{o.pr}.txt')
    if os.path.lexists(own):
        try: txt = strip_trailers(open(own).read()).strip()
        except (OSError, UnicodeError) as e: print(f'SQUASH-MSG STOP: {own} unreadable: {e}', file=sys.stderr); return 1
        if not txt: print(f'SQUASH-MSG STOP: {own} is empty', file=sys.stderr); return 1
        hs = humans(msgs); body = txt + ('\n\n' + '\n'.join(hs) if hs else '') + '\n'; print(f'SQUASH-MSG own text for #{o.pr}')
    if any(is_ai(l) for l in (subject + '\n' + body).splitlines()) or any(TRAILER.match(l) for l in subject.splitlines()):
        print('SQUASH-MSG STOP: an AI trailer survived composition', file=sys.stderr); return 1
    tail = body.rstrip('\n').split('\n\n')[-1].splitlines() if body.strip() else []
    if any(TRAILER.match(l) for l in body.splitlines() if l not in tail) or (tail and any(TRAILER.match(l) for l in tail) and not all(HUMAN.match(l) for l in tail)):
        print('SQUASH-MSG STOP: a person trailer outside the final trailer block', file=sys.stderr); return 1
    open(o.subject_out, 'w').write(subject + '\n'); open(o.body_out, 'w').write(body)
    print(f'SQUASH-MSG OK commits={len(msgs)} stripped={sum(sum(1 for l in m.splitlines() if TRAILER.match(l)) for m in msgs)} kept-coauthors={len(humans(msgs))}')
    return 0

if __name__ == '__main__': sys.exit(main())

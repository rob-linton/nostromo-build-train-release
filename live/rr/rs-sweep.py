#!/usr/bin/env python3
"""rs-sweep.py <main40>: standing order (b) candidates. Prints "<PR>\t<cures>" per open ready main-base PR whose newest
ended row with a red step at its CURRENT head has a red step naming a stem from /var/tmp/lane-nine/main-red-cures.tsv
(column 1), when that stem's cure PR (column 2) is MERGED. <cures> = comma list "<stem>#<PR>@<merge commit40>".
A red step "names" a stem when the stem (extension dropped) appears in the step's label or in its command text from the
row's launch record (rr/launch/<tag>.json). rs-one.sh then checks the head lacks the cure, the merge is clean, and the skips.
In plain English: find PRs that are red only on something main has since fixed. Read-only; it pushes nothing.
"""
import csv, json, os, re, shlex, sqlite3, subprocess, sys

RR = '/var/tmp/example-lane/rr'
CURES = '/var/tmp/lane-nine/main-red-cures.tsv'
DB = 'file:/home/reviewer/train-v3/state.db?mode=ro'


def gh(args):
    try:
        return subprocess.run(['gh'] + args + ['-R', 'ExampleOrg/sample_project'], capture_output=True, text=True, timeout=60).stdout
    except Exception:
        return ''


def main():
    cures = []
    for r in csv.reader(open(CURES), delimiter='\t'):
        if not r or r[0].startswith('#') or len(r) < 2 or not r[1].strip().isdigit():
            continue
        stem = re.sub(r'\.(rs|dart|py|sh)$', '', r[0].strip())
        cures.append((r[0].strip(), stem, r[1].strip()))
    merged = {}
    for p in sorted({c[2] for c in cures}):
        out = gh(['pr', 'view', p, '--json', 'state,mergeCommit', '-q', '[.state,(.mergeCommit.oid//"")]|@tsv']).strip().split('\t')
        if len(out) == 2 and out[0] == 'MERGED' and re.fullmatch(r'[0-9a-f]{40}', out[1]):
            merged[p] = out[1]
    live = [c for c in cures if c[2] in merged]
    print(f'# cures: {len(cures)} listed, {len(live)} with a merged cure PR', file=sys.stderr)
    if not live:
        return
    prs = json.loads(gh(['pr', 'list', '--state', 'open', '--limit', '400', '--json', 'number,headRefOid,isDraft,baseRefName']) or '[]')
    db = sqlite3.connect(DB, uri=True)
    n_ok = 0
    for pr in prs:
        if pr['isDraft'] or pr['baseRefName'] != 'main':
            continue
        h8 = pr['headRefOid'][:8]
        rows = db.execute("select tag, steps from rows where sha8=? and state='ended' order by ended_at desc", (h8,)).fetchall()
        red = None
        for tag, steps in rows:
            try:
                st = json.loads(steps or '[]')
            except Exception:
                continue
            bad = [s[1] for s in st if s[0] not in (0, None)]
            if bad:
                red = (tag, bad)
                break
        if not red:
            continue
        tag, bad = red
        cmds = {}
        f = os.path.join(RR, 'launch', tag + '.json')
        if os.path.exists(f):
            try:
                for w in shlex.split(json.load(open(f)).get('args', '')):
                    if w.startswith('T:') and '|' in w:
                        lab, cmd = w.split('|', 1)
                        cmds[lab] = cmd
            except Exception:
                pass
        hit = []
        for full, stem, p in live:
            for lab in bad:
                # a short or source-file stem (pdf.rs, contract.rs, office.rs) names only a step whose label IS it
                # (T:clippy-workspace); a test stem (12+ chars) may also be found inside the label or the step's command
                if lab == 'T:' + stem or (len(stem) >= 12 and not re.search(r'\.rs$', full) and
                                          (stem in lab or stem.replace('_', '-') in lab or stem in cmds.get(lab, ''))):
                    hit.append(f'{stem}#{p}@{merged[p]}')
                    break
        if hit:
            n_ok += 1
            print(f"{pr['number']}\t{','.join(sorted(set(hit)))}\t{tag}")
    print(f'# candidates: {n_ok}', file=sys.stderr)


if __name__ == '__main__':
    main()

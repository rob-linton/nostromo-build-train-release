#!/usr/bin/env python3
"""qedit.py: the ONE writer for the automerge queue files (XO 2 Dec 07:52/07:56, after signed #85170 vanished).

Every write (signer append/withdraw, the timer's pruner, the runner's post-merge drop, every hand reorder) goes through
edit() here: it takes an exclusive flock on <queue>.lock, reads the file, applies the change, CHECKS the result, and only
then writes a temp file and renames it over the queue (never an in-place rewrite: a reader holding the old file keeps a
consistent copy). A result that fails its check is refused and the file is left as it was.

Checks: a reorder (front/after/dedup) must keep exactly the same set of lines, each once; an append adds exactly its
line; a drop removes exactly the named line(s) and nothing else.

HAND EDITS (XO ruling on review M4): a person or session reorders a queue ONLY with `qedit.py <queue> front <PR>` or
`qedit.py <queue> after <PR> <anchor PR>`, never with an editor, sed -i, `cat > file` or any other in-place rewrite: an
in-place rewrite truncates the file under a concurrent reader, and the lock only protects writers that take it.

CLI: qedit.py <queue> append "<p> <h40> <base>" | drop <p> <h40> | front <p> | after <p> <q> | dedup | show
Exit 0 = written (or nothing to do), 3 = refused (check failed), 2 = usage.
"""
import fcntl, os, sys


class Refused(Exception):
    pass


def _read(q):
    return open(q).read().splitlines() if os.path.exists(q) else []


def _move(lines, p, to_index_fn):
    m = [l for l in lines if l.split(' ', 1)[0] == p]
    if not m:
        return lines
    rest = [l for l in lines if l.split(' ', 1)[0] != p]
    i = to_index_fn(rest)
    return rest[:i] + m + rest[i:]


def edit(q, op, *args):
    """Apply op under the queue lock; returns (changed, lines). Raises Refused when the result fails its check."""
    with open(q + '.lock', 'a') as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        old = _read(q)
        if op == 'append':
            line = args[0]
            new = old if line in old else old + [line]
            ok = set(new) == set(old) | {line} and len(new) - len(old) in (0, 1)
        elif op == 'drop':
            p, h = args[0], args[1]
            new = [l for l in old if not l.startswith(f'{p} {h} ')]
            gone = [l for l in old if l not in new]
            ok = all(l.startswith(f'{p} {h} ') for l in gone) and len(new) + len(gone) == len(old)
        elif op in ('front', 'after', 'dedup'):
            new = []
            for l in old:
                if l not in new:
                    new.append(l)
            if op == 'front':
                new = _move(new, args[0], lambda r: 0)
            elif op == 'after':
                anchor = args[1]
                new = _move(new, args[0], lambda r: next((i + 1 for i, l in enumerate(r) if l.split(' ', 1)[0] == anchor), len(r)))
            if os.environ.get('QEDIT_MUTANT') == 'replace-with-neighbour' and len(new) > 2:
                new = new[:-2] + [new[-3]] + new[-1:]   # test-only: the lost-line bug shape, must be refused
            ok = set(new) == set(old) and len(new) == len(set(old))
        else:
            raise ValueError(op)
        if not ok:
            raise Refused(f'{op} {" ".join(args)}: result is not the same lines each once (before {len(old)}, after {len(new)})')
        if new == old:
            return False, old
        t = f'{q}.qedit{os.getpid()}'
        with open(t, 'w') as fh:
            fh.write(''.join(l + '\n' for l in new))
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(t, q)
        return True, new


def main(a):
    if len(a) < 2:
        print(__doc__)
        return 2
    q, op, args = a[0], a[1], a[2:]
    if op == 'show':
        print('\n'.join(_read(q)))
        return 0
    need = {'append': 1, 'drop': 2, 'front': 1, 'after': 2, 'dedup': 0}
    if op not in need or len(args) != need[op]:
        print(__doc__)
        return 2
    try:
        ch, _ = edit(q, op, *args)
    except Refused as e:
        print(f'QEDIT-REFUSED {e}')
        return 3
    print(f'QEDIT {"WROTE" if ch else "UNCHANGED"} {op} {" ".join(args)}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

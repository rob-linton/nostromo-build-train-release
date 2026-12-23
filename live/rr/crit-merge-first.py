#!/usr/bin/env python3
"""crit-merge-first.py order <queue file>   (L6 23 Dec, XO order: a CRIT PR that is SIGNED and QUEUED merges first)

Prints the merge queue with every line whose PR (field 1) is the first word of a non-comment line of rr/crit-prs.txt
moved to the front: CRIT lines in crit-prs.txt order, then the rest in arrival order. ORDER ONLY: the output is a
permutation of the input lines (comments and blanks keep their place among the rest), so holds, HOLD-SKIP, chain order
and stack-carry refusals in automerge-loop2.sh still apply to every line. Only lines whose base (field 3) is main move,
so a stacked line keeps its place. Any error exits non-zero and the caller reads the plain queue.
Off: rr/CRIT-MERGE-FIRST-OFF exists, or L6_CRIT_MERGE_FIRST=0 (prints the queue unchanged, rc 0).
Env: CRIT_MERGE_LIST (default <rr>/crit-prs.txt), CRIT_MERGE_OFF (default <rr>/CRIT-MERGE-FIRST-OFF)."""
import os, re, sys

RR = os.path.dirname(os.path.abspath(__file__))


def crit_order(path):
    order = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            w = s.split()[0]
            if re.fullmatch(r"[0-9]{4,6}", w) and w not in order:
                order.append(w)
    return order


def main(a):
    if len(a) != 2 or a[0] != "order":
        print(__doc__, file=sys.stderr)
        return 2
    with open(a[1], encoding="utf-8") as f:
        lines = f.read().splitlines(keepends=True)
    off = os.environ.get("CRIT_MERGE_OFF", os.path.join(RR, "CRIT-MERGE-FIRST-OFF"))
    if os.environ.get("L6_CRIT_MERGE_FIRST", "1") == "0" or os.path.exists(off):
        sys.stdout.write("".join(lines))
        return 0
    rank = {p: i for i, p in enumerate(crit_order(os.environ.get("CRIT_MERGE_LIST", os.path.join(RR, "crit-prs.txt"))))}
    front, rest = [], []
    for i, l in enumerate(lines):
        w = l.split()
        if len(w) >= 3 and w[0] in rank and w[2] == "main":
            front.append((rank[w[0]], i, l))
        else:
            rest.append(l)
    out = [l for _, _, l in sorted(front)] + rest
    if sorted(out) != sorted(lines):
        return 3
    sys.stdout.write("".join(out))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception as e:  # noqa: BLE001  any error: non-zero, caller reads the plain queue
        print("CRIT-MERGE-FIRST: %s" % type(e).__name__, file=sys.stderr)
        sys.exit(4)

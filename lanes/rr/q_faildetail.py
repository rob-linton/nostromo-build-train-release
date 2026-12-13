#!/usr/bin/env python3
"""q_faildetail.py: add a failure-detail block to the train's row step filter (the `q` function of rr/slot*-q.sh).

In plain English: a row's log keeps only a filtered view of each step's output. That view is cut by `head -n N`, so
when a test binary fails, the part that says WHY (libtest's failures block, printed at the END of the binary's output:
`---- name stdout ----`, `panicked at`, `left:`/`right:`) is the part that gets cut. Only `[test-lane] ERROR` lines are
kept, so the lane claim/reclaim lines that explain a collision are always dropped. This adds one block, run only when
the step exited non-zero AND its output shows a failure. It writes every `[test-lane]` line and each panic/assert with its
context, taken from the END (tail), to a file beside the gate logs (~/review_lane/raw/gate-logs/<tag>-fd-<label>-<HHMMSS>-<pid>.log; the pid keeps two same-second steps apart)
and prints ONE line, `FD-KEPT <path>`, the shape of GATE-LOG-KEPT. The detail never enters the row log itself, so the
signer's collector reads exactly what it read before (L9's dry-read: an inline copy re-counted panics and turned a
slot-DB refusal NOT-RUN into a red). A step that exits 0 is unchanged byte for byte, even if its output holds panic text (a gate's negative arm),
so the block can never move a passing step's last line or add a line the signer could credit.

Reads `declare -f q` on stdin, writes the patched function on stdout. If the anchor is not found exactly once it
writes the input unchanged and says FD-NOT-APPLIED on stderr, so a launch never breaks on it.
"""
import sys

# The text as it stands inside q's double-quoted step string (so \$\$ becomes $$ when q builds the command).
ANCHOR = 'rm -f /tmp/l6o.\\$\\$; echo \\"== rc=\\$r $lbl\\""'
BLOCK = (
    "if [ \\\"\\$r\\\" != 0 ] && grep -qE 'panicked at|test result: FAILED|^error: test failed|^ *(FAIL|SIGABRT|SIGSEGV|TIMEOUT) +\\[' "
    "/tmp/l6o.\\$\\$; then mkdir -p \\$HOME/review_lane/raw/gate-logs; "
    "fdk=\\$HOME/review_lane/raw/gate-logs/$tag-fd-${lbl//[^A-Za-z0-9._-]/_}-\\$(date -u +%H%M%S)-\\$\\$.log; "
    "{ grep -E '\\[test-lane\\]' /tmp/l6o.\\$\\$ | tail -n 200; "
    "grep -E -B3 -A15 'panicked at|^---- .* std(out|err) ----|^failures:|assertion|^ *(left|right):' "
    "/tmp/l6o.\\$\\$ | tail -n 800; } > \\$fdk 2>/dev/null; echo \\\"FD-KEPT \\$fdk\\\"; fi; "
)

def patch(text):
    n = text.count(ANCHOR)
    if n != 1:
        return text, n
    return text.replace(ANCHOR, BLOCK + ANCHOR), 1

if __name__ == "__main__":
    src = sys.stdin.read()
    out, n = patch(src)
    if n != 1:
        sys.stderr.write("FD-NOT-APPLIED: the q anchor was found %d time(s); q left unchanged\n" % n)
    sys.stdout.write(out)

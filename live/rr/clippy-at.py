#!/usr/bin/env python3
"""clippy-at.py: reads ONE row step ("T:<label>|<cmd>") on stdin, prints it with `--all-targets` added to every `cargo clippy`
call that lacks it (XO 5 Dec, L2 backlog read: 50 PRs blocked because the signer credits a clippy step only with
--all-targets). A call is the text from `cargo clippy` up to the next ; && || | or ) outside quotes is not parsed: the scan
stops at those characters, which is enough for the row steps L6 writes. Exit 0 always; prints the step unchanged when no
call needs it. With --self-test runs its cases."""
import re, sys

CALL = re.compile(r'cargo\s+clippy\b([^;&|)]*)')


def fix(step):
    def one(m):
        rest = m.group(1)
        if re.search(r'(^|\s)--all-targets(\s|$)', rest):
            return m.group(0)
        return 'cargo clippy --all-targets' + rest
    return CALL.sub(one, step)


def self_test():
    C = [
        ('T:c|cargo clippy --locked -p a -- -D warnings', 'T:c|cargo clippy --all-targets --locked -p a -- -D warnings'),
        ('T:c|cargo clippy --locked -p a --all-targets -- -D warnings', 'T:c|cargo clippy --locked -p a --all-targets -- -D warnings'),
        ('T:c|cargo clippy --locked -p a --tests -- -D warnings', 'T:c|cargo clippy --all-targets --locked -p a --tests -- -D warnings'),
        ('T:c|cargo clippy -p a -- -D warnings && cargo clippy -p b --all-targets -- -D warnings',
         'T:c|cargo clippy --all-targets -p a -- -D warnings && cargo clippy -p b --all-targets -- -D warnings'),
        ("T:c|bash -o pipefail -c 'cargo clippy --message-format short -p a -- -D warnings 2>&1 | $E'",
         "T:c|bash -o pipefail -c 'cargo clippy --all-targets --message-format short -p a -- -D warnings 2>&1 | $E'"),
        ('T:t|($TL cargo test --locked -p a --lib)', 'T:t|($TL cargo test --locked -p a --lib)'),
        ('T:fmt|cargo fmt --all --check', 'T:fmt|cargo fmt --all --check'),
        ('T:c|cargo clippy --manifest-path ../tools/x/Cargo.toml -- -D warnings',
         'T:c|cargo clippy --all-targets --manifest-path ../tools/x/Cargo.toml -- -D warnings'),
        ('T:c|cargo clippy --all-targets-x -p a', 'T:c|cargo clippy --all-targets --all-targets-x -p a'),
    ]
    bad = 0
    for i, (a, w) in enumerate(C, 1):
        g = fix(a)
        if g != w:
            bad += 1
            print(f'FAIL {i}: {a!r}\n  got  {g!r}\n  want {w!r}')
    # every generated clippy call carries --all-targets
    for a, _ in C:
        for m in CALL.finditer(fix(a)):
            if not re.search(r'(^|\s)--all-targets(\s|$)', m.group(1)) and not m.group(0).startswith('cargo clippy --all-targets'):
                bad += 1
                print(f'FAIL invariant: {m.group(0)!r}')
    print(f'self-test: {len(C) - (bad > 0)} cases, {bad} failed')
    return 1 if bad else 0


if __name__ == '__main__':
    if sys.argv[1:] == ['--self-test']:
        sys.exit(self_test())
    s = sys.stdin.read()
    if s.endswith('\n'):
        s = s[:-1]
    print(fix(s))

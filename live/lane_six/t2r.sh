#!/usr/bin/env bash
# train2-register.sh <pr> [--test "<cargo args>"]...: put a PR in the train2 queue that the AWS daemon reads (S8.9).
#
# In plain English: the train2 daemon runs in AWS and cannot see node_c's queue file, so the queue lives on GitHub. This
# adds the `train2` label to the PR and writes ONE line in its body, `TRAIN2-TESTS: [...]`, naming the extra tests the
# union runs for it (the standing suites always run). The daemon (TRAIN2_QUEUE_SOURCE=github) takes every open PR with
# the label, oldest label first, at the PR's LIVE head: pushing a new head needs no new registration. Run it again to
# change the tests; remove the label to leave the queue.
#
# Examples:
#   scripts/train2-register.sh 13312 --test "-p ExampleOrg-support-gateway-broker --test pr_2026_11_18_s412_gateway_alerts_tests"
#   scripts/train2-register.sh 13312            # no extra tests: TRAIN2-TESTS: []
# Every --test entry's `-p <crate>` must be a package of the workspace it runs in (backend/, or the one its
# --manifest-path names), read from the PR head when this clone has it (else this clone's HEAD). An entry that names
# any other crate is REFUSED with the fix, before the PR is touched: `-p sampleci-ctl` needs
# `--manifest-path ../tools/sampleci-ctl/Cargo.toml` (XO 20 Nov; the daemon checks the live body the same way).
# Exit 0 registered, 1 a GitHub call failed, 2 usage, 3 refused (a --test entry names a crate its workspace lacks).
# Needs gh signed in to the repo (GH_REPO, default ExampleOrg/sample_project).
set -euo pipefail
REPO="${GH_REPO:-ExampleOrg/sample_project}"
LABEL=train2
usage() { echo "usage: train2-register.sh <pr> [--test \"<cargo args>\"]..." >&2; exit 2; }
[ $# -ge 1 ] || usage
pr="$1"; shift
[[ $pr =~ ^[0-9]+$ ]] || usage
tests=()
while [ $# -gt 0 ]; do
    case "$1" in
        --test) [ $# -ge 2 ] && [ -n "$2" ] || usage; tests+=("$2"); shift 2 ;;
        *) usage ;;
    esac
done

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
head="$(gh pr view "$pr" --repo "$REPO" --json headRefOid -q .headRefOid)" || { echo "train2-register: cannot read #$pr" >&2; exit 1; }
if ! check="$(python3 "$here/train2-daemon.py" --check-tests --rev "$head" -- "${tests[@]+"${tests[@]}"}")"; then
    printf '%s\n' "$check" >&2
    echo "train2-register: REFUSED #$pr (nothing changed): fix the --test entries above and run it again" >&2
    exit 3
fi
line="TRAIN2-TESTS: $(python3 -c 'import json, sys; print(json.dumps(sys.argv[1:]))' "${tests[@]+"${tests[@]}"}")"
body="$(gh pr view "$pr" --repo "$REPO" --json body -q .body)" || { echo "train2-register: cannot read #$pr" >&2; exit 1; }
# Upsert: drop every old TRAIN2-TESTS line, then append the new one, so the body holds exactly one.
new="$(printf '%s\n' "$body" | python3 -c '
import re, sys
kept = [l for l in sys.stdin.read().splitlines() if not re.match(r"^TRAIN2-TESTS:", l)]
while kept and not kept[-1].strip():
    kept.pop()
print("\n".join(kept + ["", sys.argv[1]]))' "$line")"
printf '%s\n' "$new" | gh pr edit "$pr" --repo "$REPO" --body-file - >/dev/null \
    || { echo "train2-register: cannot write #$pr's body" >&2; exit 1; }
# The label is created once, on the first registration (an existing one is left as it is). grep reads the list without
# a pipe, so an early match cannot break gh's pipe under pipefail (scripts/test-pipe-grep-sweep.sh).
grep -qx "$LABEL" < <(gh label list --repo "$REPO" --search "$LABEL" --json name -q '.[].name') \
    || gh label create "$LABEL" --repo "$REPO" --description "In the train2 queue (scripts/train2-register.sh)" >/dev/null \
    || { echo "train2-register: cannot create the $LABEL label" >&2; exit 1; }
gh pr edit "$pr" --repo "$REPO" --add-label "$LABEL" >/dev/null \
    || { echo "train2-register: cannot add the $LABEL label to #$pr" >&2; exit 1; }
echo "TRAIN2 REGISTERED pr=$pr label=$LABEL $line"

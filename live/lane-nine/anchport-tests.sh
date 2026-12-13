#!/bin/bash
cd /var/tmp/l9-anchport || exit 9
for t in "python3 scripts/check-gate-flag-handling.py" "python3 scripts/claude-md-aside-audit.py" "bash scripts/test-claude-md-aside-audit.sh" "bash scripts/p4-claude-md-cross-link-validator.sh" "bash scripts/check-shell-exit-masking.sh" "python3 scripts/check-local-gate-parity.py" "python3 scripts/check-gate-trigger-coverage.py"; do
  echo "## $t"; $t > /tmp/l9ap-t.out 2>&1; rc=$?; tail -n 2 /tmp/l9ap-t.out | cut -c1-200; echo "== rc=$rc"
done

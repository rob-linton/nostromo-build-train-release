#!/bin/bash
# mkevalbase.sh <head40> <target-ref-or-sha>: one T:routing-eval-base-digests step (Captain GO 23 Dec, routing-eval: only the
# change itself). It runs the MERGE-BASE's own gate (git archive <mb>: scripts/, chat/, packages/; never the head's code) and
# prints exactly one "base digests at <mb40>: prompt=.. tools=.. cases=.. requests=.. (n=N)" line for the signer's own-diff arm.
# Prints the step line on stdout; mb is computed here (locally) and baked into the step.
set -euo pipefail; H=$1; T=$2; G=/home/reviewer/src/sample_project6
[[ $H =~ ^[0-9a-f]{40}$ ]] || { echo "bad head" >&2; exit 2; }
MB=$(git -C $G merge-base "$T" "$H"); [[ $MB =~ ^[0-9a-f]{40}$ ]] || { echo "no merge-base" >&2; exit 3; }
echo "T:routing-eval-base-digests|( MB=$MB; export PATH=\$HOME/opt/node-v24.22.3/bin:\$HOME/flutter/bin:\$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }; cd .. || exit 2; git cat-file -e \$MB^{commit} 2>/dev/null || { echo \"BASE-MISSING \$MB\"; exit 3; }; git merge-base --is-ancestor \$MB HEAD || { echo \"BASE-NOT-ANCESTOR \$MB\"; exit 3; }; X=\$(mktemp -d /var/tmp/reval-base.XXXXXX) || exit 4; git archive \$MB scripts chat packages | tar -x -C \$X || { rm -rf \$X; exit 5; }; o=\$(mktemp); bash \$X/scripts/check-routing-eval-evidence.sh > \$o 2>&1; r=\$?; rm -rf \$X; grep -vE '^current digests:' \$o | tail -n 6; l=\$(grep -E '^current digests: prompt=[0-9a-f]{12} tools=[0-9a-f]{12} cases=[0-9a-f]{12} requests=[0-9a-f]{12} \\(n=[0-9]+\\)\$' \$o | sort -u); rm -f \$o; n=\$(printf '%s\\n' \"\$l\" | grep -c .); echo \"base gate rc=\$r digest-lines=\$n at \$MB\"; [ \"\$n\" = 1 ] || exit 6; echo \"base digests at \$MB: \${l#current digests: }\"; exit 0 )"

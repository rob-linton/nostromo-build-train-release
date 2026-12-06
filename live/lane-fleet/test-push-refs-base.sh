#!/bin/bash
# test-push-refs-base.sh: XO 08:50 audit. push-refs.sh's MERGE-BASE is taken against the PR's OWN base branch: a main PR gets
# main's merge-base (not an old main commit integration last merged), an integration PR keeps integration's. Dry mode, temp repo.
set -u; P=${P:-/var/tmp/lane-fleet/push-refs.sh}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; pass=0; fail=0
ok() { pass=$((pass+1)); echo "PASS $1"; }; no() { fail=$((fail+1)); echo "FAIL $1"; }
cd $T; git init -q r; cd r; git config user.email t@t; git config user.name t
c() { echo "$1" > "$1.txt"; git add "$1.txt"; git commit -qm "$1"; git rev-parse HEAD; }
M0=$(c m0); git checkout -q -b int; I1=$(c i1); git checkout -q -; M1=$(c m1); M2=$(c m2)    # main moved on past what int has
git update-ref refs/remotes/origin/main $M2; git update-ref refs/remotes/origin/integration/ExampleOrg-agents $I1
git checkout -q -b mainpr $M2; MP=$(c mp); git checkout -q -b intpr $I1; IP=$(c ip)
printf '#!/bin/bash\ncase "$3" in 101) echo main;; 202) echo integration/ExampleOrg-agents;; *) exit 1;; esac\n' > $T/gh; chmod +x $T/gh
run() { PUSHREFS_DRY=1 PUSHREFS_R=$T/r PUSHREFS_GH=$T/gh bash $P worker_a "$@" 2>&1 | grep -m1 '^MERGE-BASE' | cut -d' ' -f2; }
[ "$(run $MP 101)" = "$M2" ] && ok "main PR: merge-base = main's ($M2), not the old commit integration has" || no "main PR got $(run $MP 101), want $M2 (old would be $M0)"
[ "$(run $IP 202)" = "$I1" ] && ok "integration PR: merge-base = integration's" || no "int PR got $(run $IP 202)"
[ "$(PUSHREFS_BASE=main run $MP xname)" = "$M2" ] && ok "PUSHREFS_BASE=main override" || no "override"
[ "$(run $IP xname)" = "$I1" ] && ok "no PR number, no override: integration (old default)" || no "default"
echo "test-push-refs-base: $pass passed, $fail failed"; [ $fail = 0 ]

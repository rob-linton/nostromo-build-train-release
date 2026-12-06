#!/bin/bash
# batch-preflight.sh <PR> <tail12>: XO 3 Dec batched train, review HIGH 1. Before the FIRST member of a PASS-BATCH batch merges,
# every LATER member of that batch (chain-integration.txt rows after <PR> up to the row whose tree starts <tail12>) must pass the
# runner's cheap item checks NOW: OPEN, not draft, base = integration, head = the chain's head, no hold label, a grading receipt,
# CI GREEN. All pass -> prints "BATCH-OK <n> <PRs>" and exit 0. Any fails -> prints "BATCH-BROKEN #<x> <why>" and exit 1 (the
# caller drops the batch's credits so the chain re-batches without landing any prefix). Unreadable chain file -> exit 2.
# Seams: UNION_DIR, AM_GH (gh), AM_CIGRADE (ci-grade.py), AM_OK_DIR (gated-ok).
set -u; P=${1:?pr}; TT=${2:?tail12}; U=${UNION_DIR:-/var/tmp/lane-nine/union}; GH=${AM_GH:-gh}
CI=${AM_CIGRADE:-/var/tmp/example-lane/rr/ci-grade.py}; OKD=${AM_OK_DIR:-/var/tmp/example-lane/gated-ok}; T=integration/ExampleOrg-agents
CF=$U/chain-integration.txt
# K0 MED-1 (XO 6 Dec): BATCH_BRANCH=main checks a MAIN batch (automerge.sh's PASS-BATCH arm, before its first prefix lands):
# the members come from union/chain-main.txt, the base must be main, and a route-B member (receipt DEFERRED its
# check-consumer-workspaces-test to the union) breaks the batch (K0 MED-3: it never rides a batch). Main has no migration
# landing rule, so the integration migration check is skipped there. Unset = integration, exactly as before.
[ "${BATCH_BRANCH:-integration}" = main ] && { T=main; CF=$U/chain-main.txt; }
[ -s "$CF" ] || { echo "BATCH-BROKEN chain file unreadable"; exit 2; }
mem=$(awk -v p="$P" -v t="$TT" 'f {print $1, $2; if (index($3, t) == 1) exit} $1 == p {f=1; if (index($3, t) == 1) exit}' "$CF")
awk -v t="$TT" 'index($3, t) == 1 {f=1} END {exit !f}' "$CF" || { echo "BATCH-BROKEN tail ${TT} is no longer in the chain"; exit 1; }
awk -v p="$P" '$1 == p {f=1} END {exit !f}' "$CF" || { echo "BATCH-BROKEN #$P is not in the chain"; exit 1; }
n=0; list=
while read -r q h <&3; do [ -n "$q" ] || continue;   # fd 3: gh must not eat the member list from stdin
  n=$((n + 1)); list="$list #$q"
  j=$($GH pr view "$q" --json state,isDraft,baseRefName,headRefOid,labels 2>/dev/null </dev/null) || { echo "BATCH-BROKEN #$q gh view failed"; exit 1; }
  why=$(python3 -c '
import json,sys; d=json.loads(sys.argv[1]); h,t=sys.argv[2],sys.argv[3]; b=[]
if d["state"]!="OPEN": b.append("state "+d["state"])
if d["isDraft"]: b.append("draft")
if d["baseRefName"]!=t: b.append("base "+d["baseRefName"])
if d["headRefOid"]!=h: b.append("head moved "+d["headRefOid"][:8])
L=[l["name"] for l in d.get("labels") or [] if "hold" in l["name"].lower()]
if L: b.append("hold label "+",".join(L))
print("; ".join(b))' "$j" "$h" "$T")
  [ -z "$why" ] || { echo "BATCH-BROKEN #$q $why"; exit 1; }
  [ -s "$OKD/$h" ] || { echo "BATCH-BROKEN #$q no grading receipt for ${h:0:12}"; exit 1; }
  [ "$T" = main ] && grep -q '^ *DEFERRED-TO-UNION: check-consumer-workspaces-test' "$OKD/$h" && { echo "BATCH-BROKEN #$q route B (deferred check-consumer-workspaces-test): needs its own single"; exit 1; }
  ci=$($GH pr view "$q" --json statusCheckRollup 2>/dev/null </dev/null | python3 "$CI" 2>/dev/null | tail -n 1)
  [ "$ci" = GREEN ] || { echo "BATCH-BROKEN #$q CI ${ci:-unreadable}"; exit 1; }
done 3<<< "$mem"
# XO 3 Dec migration landing rule (review HIGH): batch-migration-check.sh checks P and every later member, cumulatively,
# before ANY member lands (a BAD member's queue line is dropped there). Seam: AM_BATCHMIG.
[ "$T" = main ] && { echo "BATCH-OK $n${list}"; exit 0; }
ph=$(awk -v p="$P" '$1 == p {print $2; exit}' "$CF")
mo=$(printf '%s\n' "$mem" | bash ${AM_BATCHMIG:-/var/tmp/lane-nine/batch-migration-check.sh} "$P" "$ph" 2>&1 | tail -n 1)
[ "$mo" = MIG-OK ] || { echo "${mo:-BATCH-BROKEN migration check printed nothing}"; exit 1; }
echo "BATCH-OK $n${list}"

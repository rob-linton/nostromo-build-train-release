G=/var/tmp/lane-nine/dryG.git; export GIT_DIR=$G
git fetch -q /home/reviewer/src/sample_project3 fea98f93cfdced118b1ef77b1ba862f8c510c95d:refs/l9s/l3e 08809678d737c7fb0231ac7f52dbfc2ba9a28534:refs/l9s/l3a 90cbd67a43867e0f8951ca32344cac2329682ded:refs/l9s/l3b 62e85f401764797ab558e0bf1385848929613cd3:refs/l9s/l3c 49758ddca5a0ea27c2760b2f5a67d90b0f24d8fc:refs/l9s/l3d 2>&1 | tail -2
git fetch -q origin integration/ExampleOrg-agents 2>/dev/null; I=$(git rev-parse origin/integration/ExampleOrg-agents); echo "int ${I:0:8}"
OBJ=$(mktemp -d); export GIT_OBJECT_DIRECTORY=$OBJ GIT_ALTERNATE_OBJECT_DIRECTORIES=$G/objects
walk() { for c in $(git rev-list --topo-order $1 ^$2); do p=$(git rev-list --parents -n1 $c | cut -d' ' -f2-); np=$(echo $p | wc -w)
  if [ $np = 2 ]; then set -- $p; t=$(git merge-tree --write-tree $1 $2 2>/dev/null | head -1); [ "$t" = "$(git rev-parse $c^{tree})" ] && v="merge=auto" || v="MERGE!=AUTO"; else v="files: $(git diff --name-only $c^ $c | tr '\n' ' ' | cut -c1-120) $(git diff --numstat $c^ $c | awk '{a+=$1;d+=$2}END{print "+"a"-"d}')"; fi
  echo "  ${c:0:8} np=$np $v :: $(git log -1 --format=%s $c | cut -c1-70)"; done; }
echo "== #85451 129cee9e over 960a3ca6"; walk 129cee9e 960a3ca6
echo "== #85457 f5b2172e over 6164e554"; walk f5b2172e 6164e554
echo "== #85451 129cee9e over 960a3ca6"; walk 129cee9e 960a3ca6
echo "== #85457 f5b2172e over 6164e554"; walk f5b2172e 6164e554
echo "== #85464 46a66db8 over 46e30527"; walk 46a66db8 46e30527
echo "== #85968 e79768ae over 121f82d4 (old tip) trees vs ad252f28: $( [ $(git rev-parse e79768ae^{tree}) = $(git rev-parse ad252f28^{tree}) ] && echo SAME || echo DIFF)"
diff <(git log --format='%T|%an|%ae|%ad|%cn|%ce|%cd|%s' ad252f28 ^$I) <(git log --format='%T|%an|%ae|%ad|%cn|%ce|%cd|%s' e79768ae ^$I) | cut -c1-200
git log --format=%B ad252f28 ^$I > /tmp/l9b1; git log --format=%B e79768ae ^$I > /tmp/l9b2; diff /tmp/l9b1 /tmp/l9b2 | grep '^[<>]' | grep -iv 'cherry picked' | head; git log --format='%h %P' -n1 e79768ae
for h in 129cee9e f5b2172e 46a66db8; do echo "$h routes parity: $(git show $h:scripts/frontend-api-routes.json | wc -l) lines"; done
rm -rf $OBJ

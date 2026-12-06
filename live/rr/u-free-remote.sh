# runs ON ec2-buildnode_a via ssh bash -s: delete the test executables of FINISHED U shards (SHARD-RESULT present), as ci.yml
# does per pass (deps/<stem>-* except *.d). Dependency artefacts stay. Prints freed GiB per shard and free space.
H=a71c69d8ddccba63021ff86b02fe8006986cb912; L=$HOME/review_lane/ci-shard-logs; T=$HOME/review_lane-c/remote-target-l6/debug/deps
W=$(ls -d $HOME/review_lane-c/remote-wt/$H-* 2>/dev/null | tail -n 1); [ -d "$W/backend" ] || { echo "FREE: no U worktree"; exit 0; }
cd "$W/backend"; S=$(grep -m1 -E "^\s+SHARDS: '[0-9]+'" ../.github/workflows/ci.yml | grep -o '[0-9]\+')
mkdir -p $HOME/review_lane/u-freed; av(){ df --output=avail -BG / | tail -n 1 | tr -dc 0-9; }
for s in 3 4 5 6 7 8 9; do
  grep -q '^SHARD-RESULT' $L/run-$H-s$s.out 2>/dev/null || continue; [ -f $HOME/review_lane/u-freed/s$s ] && continue
  a0=$(av); n=0
  for f in crates/sample_project-api/tests/*.rs; do st=$(basename $f .rs); b=$(( $(printf '%s' "$st" | cksum | cut -d' ' -f1) % S )); [ $b -eq $s ] || continue
    for x in $T/$st-*; do [ -f "$x" ] && [ "${x%.d}" = "$x" ] && rm -f -- "$x" && n=$((n+1)); done; done
  touch $HOME/review_lane/u-freed/s$s; echo "FREED s$s files=$n avail ${a0}G -> $(av)G"
done

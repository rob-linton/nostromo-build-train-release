# parm.sh v2 (L9, S8.9, on a build host): run L6's remote-arm.sh for <name> in its own mount namespace with a private
# on-disk /tmp, AS THE SAME USER (map-current-user; caps kept only for the bind mount, then all dropped), so two arms can
# run at once without sharing /tmp. Result -> ~/l9-parm/<name>-res.json.   usage: parm.sh <name> <merge-base40>
set -u; n=$1; MB=$2; P=$HOME/l9-parm; T=$P/tmp-$n; rm -rf "$T"; mkdir -p "$T"; chmod 700 "$T"
unshare --map-current-user --keep-caps -m --propagation private bash -c \
  "mount --bind '$T' /tmp && exec setpriv --inh-caps=-all --ambient-caps=-all --bounding-set=-all -- bash -c 'bash $P/remote-arm.sh $n $MB && cp /tmp/l6-$n-res.json $P/$n-res.json'" > "$P/$n.log" 2>&1
echo "PARM-END $n rc=$? $(date -u +%TZ)" >> "$P/$n.log"

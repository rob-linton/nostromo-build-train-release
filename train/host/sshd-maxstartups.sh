#!/bin/bash
# sshd-maxstartups.sh apply|status|undo: runs ON a build host (needs passwordless sudo there).
# The train opens about 160 new ssh connections a minute to each build host (one per host read); sshd's default
# "MaxStartups 10:30:100" drops new connections once 10 are waiting to authenticate, which the client sees as
# "kex_exchange_identification: Connection reset" (6 Dec: 1,964 dropped on worker_b in 24 h, 187 on worker_a; one such
# drop made the signer refuse #85879). apply writes /etc/ssh/sshd_config.d/50-train-maxstartups.conf with
# "MaxStartups 200:30:400", checks the whole config with sshd -t (removing the file again if the check fails) and reloads
# the ssh service: a reload re-reads the config and does not touch open sessions. undo removes the file and reloads.
set -u; F=/etc/ssh/sshd_config.d/50-train-maxstartups.conf; LINE="MaxStartups 200:30:400"
eff() { sudo -n sshd -T 2>/dev/null | grep -i '^maxstartups ' ; }
drops() { sudo -n journalctl -u ssh --since "${1:-1 hour ago}" --no-pager 2>/dev/null | grep -oE '[0-9]+ connections dropped' | awk '{s+=$1} END {print s+0}'; }
case "${1:-status}" in
  status) echo "$(hostname) $(date -u +%TZ) effective: $(eff); file: $([ -e $F ] && cat $F || echo absent); dropped in the last hour: $(drops); since ${2:-10 minutes ago}: $(drops "${2:-10 minutes ago}")";;
  apply)
    sudo -n true || { echo "REFUSE: no passwordless sudo"; exit 1; }
    echo "before: $(eff); sessions open: $(who | wc -l)"
    printf '# build train v3 (ExampleOrg/build-train train/host/sshd-maxstartups.sh), %s: the train opens ~160 ssh connections a minute; the default 10:30:100 dropped them\n%s\n' "$(date -u +%FT%TZ)" "$LINE" | sudo -n tee $F >/dev/null
    sudo -n chmod 644 $F
    if ! sudo -n sshd -t; then sudo -n rm -f $F; echo "REFUSE: sshd -t failed; file removed, nothing reloaded"; exit 1; fi
    sudo -n systemctl reload ssh || { echo "reload failed (rc $?); the file is in place but not loaded"; exit 1; }
    sleep 2; echo "after: $(eff); sessions open: $(who | wc -l); ssh service: $(systemctl is-active ssh)"
    [ "$(eff | tr 'A-Z' 'a-z')" = "maxstartups 200:30:400" ] && echo "APPLIED $(hostname) $(date -u +%TZ)" || { echo "NOT-APPLIED: effective value is $(eff)"; exit 1; };;
  undo) sudo -n rm -f $F && sudo -n sshd -t && sudo -n systemctl reload ssh; sleep 2; echo "after undo: $(eff)";;
  *) echo "usage: $0 apply|status|undo"; exit 2;;
esac

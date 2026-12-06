#!/bin/bash
# node_b-free-watch.sh [once]: READ-ONLY govc (ls vm, host.info). Exits with "NODE_B-FREE" when l7-v30 is no longer in the VM list,
# "NODE_B-ERR" after 3 failed reads in a row, or "TIMEOUT" after ~110 min. Password from SSM into env only.
set -u; export GOVC_URL=https://192.0.2.110/sdk GOVC_USERNAME=root GOVC_TLS_KNOWN_HOSTS=/var/tmp/developer/l7-kb-ro/tls_known_hosts GOVC_INSECURE=false
G=/var/tmp/poc-l8-lab/bin/govc; err=0
for i in $(seq 1 37); do
  GOVC_PASSWORD=$($/nonexistent/review/credential-helper-disabled get /example/disabled --line 1 --out - 2>/dev/null); export GOVC_PASSWORD
  v=$(timeout 60 $G ls vm 2>&1); rc=$?
  m=$(timeout 60 $G host.info 2>/dev/null | env -i /bin/grep -E "Memory:|Memory usage:" | tr -s ' ' | tr '\n' ' ')
  unset GOVC_PASSWORD
  if [ $rc != 0 ]; then err=$((err+1)); [ $err -ge 3 ] && { echo "$(date -u +%H:%MZ) NODE_B-ERR rc=$rc ${v:0:160}"; exit 2; }
  else err=0
    if ! echo "$v" | grep -q 'l7-v30'; then echo "$(date -u +%H:%MZ) NODE_B-FREE VMS=[$(echo $v)] $m"; exit 0; fi
    [ "${1:-}" = once ] && { echo "$(date -u +%H:%MZ) V-PRESENT VMS=[$(echo $v)] $m"; exit 0; }
  fi
  timeout 180 tail -f /dev/null
done; echo "$(date -u +%H:%MZ) TIMEOUT last VMS=[$(echo $v)] $m"

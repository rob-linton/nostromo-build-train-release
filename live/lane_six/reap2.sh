cd /var/tmp/example-lane; for t in "$@"; do echo "== $t"; REAP_GRACE_S=10 timeout 50 bash rr/reap-pgid.sh worker_b $t by-hand-L6 2>&1 | tail -2 | cut -c1-200; done

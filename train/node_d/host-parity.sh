#!/bin/bash
# host-parity.sh: bring node_d buildnode_a to worker_b's parity for the scheduled loop's host-dependent steps (optimiser,
# 16 Dec 2026, on L6's read of main 2468bb61's reds via the XO). Run as builder on buildnode_a; user space only, no sudo.
# promtool 2.53.2 (config-safety-battery), redis-sentinel (gated-cluster-crates[cluster-mode]), Azurite 3.37.0 with a fresh
# loopback test CA (sample_project-storage[azurite-test-endpoint]). sched-loop.sh puts ~/opt/bin first on PATH.
# NOT here (sudo, observer YES 16 Dec 01:38 AEDT, done by hand): `sudo apt-get install chrony=4.5-1ubuntu4.2` (replaces
# systemd-timesyncd); `sudo -u postgres psql -c "ALTER SYSTEM SET max_connections = 1000"` then pg_reload_conf(): the loop
# restarts PostgreSQL at its next pass start (~/fsched/PG-RESTART-OK).
set -eu
cd ~; mkdir -p ~/opt/bin ~/opt/azurite-standin ~/opt/azurite-tls ~/opt/azurite-3.37.0; chmod 700 ~/opt/azurite-standin ~/opt/azurite-tls
# 1 promtool 2.53.2, the release worker_b runs; checked against the release's sha256sums and worker_b's binary
T=$(mktemp -d); cd $T
curl -sSfL -o p.tgz https://github.com/prometheus/prometheus/releases/download/v2.53.2/prometheus-2.53.2.linux-amd64.tar.gz
curl -sSfL -o sums https://github.com/prometheus/prometheus/releases/download/v2.53.2/sha256sums.txt
grep ' prometheus-2.53.2.linux-amd64.tar.gz$' sums | sha256sum -c --quiet && echo "TARBALL-SHA-OK"
tar -xzf p.tgz prometheus-2.53.2.linux-amd64/promtool; install -m 755 prometheus-2.53.2.linux-amd64/promtool ~/opt/bin/promtool
echo "promtool sha $(sha256sum ~/opt/bin/promtool | cut -c1-16) (worker_b 958f1f5e4db7bef2)"; cd ~; rm -rf $T
# 2 redis-sentinel: the same binary in sentinel mode, as worker_b's /usr/local/bin/redis-sentinel -> /usr/bin/redis-server
ln -sfn /usr/bin/redis-server ~/opt/bin/redis-sentinel
# 3 Azurite 3.37.0 in user space with the node the loop already uses
cd ~/opt/azurite-3.37.0; [ -f package.json ] || echo '{"dependencies":{"azurite":"3.37.0"}}' > package.json
PATH=$HOME/opt/node-v24.22.3/bin:$PATH npm install --no-audit --no-fund --loglevel=error >/dev/null
echo "azurite $(PATH=$HOME/opt/node-v24.22.3/bin:$PATH node -p "require('./node_modules/azurite/package.json').version")"; cd ~
# a fresh loopback test CA and leaf (never copied from another host), SANs as worker_b's leaf.ext
cd ~/opt/azurite-tls; if [ ! -s cert.pem ]; then umask 077
printf 'basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nsubjectAltName=IP:127.0.0.1,DNS:localhost\n' > leaf.ext
openssl req -x509 -newkey rsa:2048 -nodes -keyout ca.key -out ca.pem -days 3650 -subj "/CN=node_d azurite test CA" 2>/dev/null
openssl req -newkey rsa:2048 -nodes -keyout key.pem -out leaf.csr -subj "/CN=127.0.0.1" 2>/dev/null
openssl x509 -req -in leaf.csr -CA ca.pem -CAkey ca.key -CAcreateserial -out cert.pem -days 3650 -extfile leaf.ext 2>/dev/null
rm -f leaf.csr; chmod 644 ca.pem cert.pem; fi
openssl verify -CAfile ca.pem cert.pem; cd ~
# the harness itself (L6's, from worker_b ~/opt/azurite-standin: azure-gated-row.sh, token-standin.py) is copied in by the caller:
#   bh.sh worker_b run 'tar -C ~/opt/azurite-standin -cz azure-gated-row.sh token-standin.py | base64 -w0' | ... | bh.sh node_d-buildnode_a run 'base64 -d | tar -C ~/opt/azurite-standin -xz'
[ -x ~/opt/azurite-standin/azure-gated-row.sh ] || echo "HARNESS-MISSING: copy azure-gated-row.sh and token-standin.py from worker_b"
ls -la ~/opt/bin ~/opt/azurite-standin | cut -c1-100
~/opt/bin/promtool --version 2>&1 | head -1; ~/opt/bin/redis-sentinel --version | cut -c1-40

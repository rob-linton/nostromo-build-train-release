#!/bin/bash
# gatearm-tools.sh (L9 phase 2): ON a fleet host, after prep-host.sh. Expects node_c's promtool piped to /tmp/promtool first:
#   cat ~/.local/bin/promtool | bh.sh <h> run 'cat > /tmp/promtool'; bh.sh <h> run 'bash -s' < gatearm-tools.sh
set -e
sudo DEBIAN_FRONTEND=noninteractive apt-get -qq -o DPkg::Lock::Timeout=300 install -y shellcheck ripgrep gitleaks >/dev/null 2>&1 && echo apt-ok
d=$(mktemp -d); curl -fsSLo $d/sc.tar.xz https://github.com/koalaman/shellcheck/releases/download/v0.11.0/shellcheck-v0.11.0.linux.x86_64.tar.xz
echo "0000000000000000000000000000000000000000000000000000000000000000  $d/sc.tar.xz" | sha256sum -c --quiet && tar xJf $d/sc.tar.xz -C $d && sudo install -m 755 $d/shellcheck-v0.11.0/shellcheck /usr/local/bin/shellcheck; rm -rf $d
echo "0000000000000000000000000000000000000000000000000000000000000000  /tmp/promtool" | sha256sum -c --quiet && sudo install -m 755 /tmp/promtool /usr/local/bin/promtool && rm -f /tmp/promtool
[ -e /usr/local/bin/redis-sentinel ] || sudo ln -s /usr/bin/redis-server /usr/local/bin/redis-sentinel   # L6: sentinel_hard_failover test; symlink, no service
for b in node npm npx; do [ -e /usr/local/bin/$b ] || sudo ln -s /home/builduser/opt/node-v24.22.3/bin/$b /usr/local/bin/$b; done   # L6: node v24.22.3 on PATH
hash -r; echo "sentinel $(redis-sentinel --version | cut -c1-40) | shellcheck $(shellcheck --version | sed -n 2p) | $(promtool --version 2>&1 | head -1 | cut -c1-30) | $(rg --version | head -1) | gitleaks $(dpkg -l gitleaks | tail -1 | awk '{print $3}')"

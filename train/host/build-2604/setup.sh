#!/usr/bin/env bash
# setup.sh: make a stock Ubuntu 26.04 server a build host like worker_b. Safe to run again: each step leaves what is right alone.
#   sudo bash setup.sh root                as the image's own login (ubuntu)
#   bash setup.sh builder [slot id ...]    as builder, once ~/sample_project holds origin/main
#   bash setup.sh check                    as builder: prints CHECK lines, exits 1 when one is wrong
# In plain English: the packages, PostgreSQL 18 and Redis on this machine only, the builder login, Rust and Flutter at the
# product's own versions, the test database in memory with its guard, the compile limiter, the /tmp janitor and the slots.
# No secret is used or written. Nothing here registers the host with the signer, the launcher or the slot picker.
# NEVER copy a target folder or compile cache from a 24.04 host: cargo does not notice the change of system.
# 26.04 ships Rust rewrites of ls, date, mkdir and sudo: lock with flock, never with mkdir.
set -euo pipefail
U=builder; H=/home/$U; PGV=18; HERE=$(cd "$(dirname "$0")" && pwd)
SLOTS_DEFAULT="3a 3b 3c 3d 3e 3f 3g 3h 3i 3j"   # ten: a big compile takes 7 to 10 GB, the limiter keeps 24 GB free, the host has 92 GB
TOOLCHAINS="nightly-2026-04-12 1.92.0 1.94.0 1.99.0"   # what worker_b holds beside the product's own pin
# This host builds what customers install, so every download is pinned. Read from each publisher on 16 Dec 2026; node, nextest and Flutter
# are also byte for byte what worker_b runs. A new version needs a new sum here. rustup checks its toolchains and cargo its crates themselves.
RUSTUP=1.29.3;     RUSTUP_SHA=b1c8cb14e30889e7e2999e6b69e62d9e9b9ffc0f4df8180564d306d9680e6c55
NEXTEST=0.9.149;   NEXTEST_SHA=32d1d8c0567b7a80bee2bad8bb09125c846da96bc009b2de11ec08557290c770
DENY=0.19.7;       DENY_SHA=c59ad86eb8b545c4b7b9833c074094fce4a99886f741e4286adec15870c0a726
AUDIT=0.22.2;      AUDIT_SHA=7fb9497f8594b389e5fce5ef9b92db08432996895b2e0c5a0167a69ed445c428   # x86_64 musl; the nightly security row (cargo audit, check-lockfile-only-advisories.py)
NODE=v24.22.3;     NODE_SHA=4f2b175a6d53a5c617a80dba2676238a0688cef28c6da4eba35c7d844e66fcfb
FLUTTER=3.44.2;    FLUTTER_COMMIT=d88099420e362b8694b76d0fb8eca5dd8cfc25fc
say() { echo "== $(date -u +%TZ) $*"; }
die() { echo "STOP: $*" >&2; exit 1; }

# fetch <url> <sha256> <file>: keep the file only when its checksum is the pinned one
fetch() {
  curl --proto '=https' --tlsv1.2 -fsSL --retry 3 "$1" -o "$3"
  echo "$2  $3" | sha256sum -c --quiet || { rm -f "$3"; die "wrong checksum, deleted: $1"; }
}

PKGS="cmake golang clang libclang-dev pkg-config libssl-dev dpkg-dev build-essential ca-certificates rsync curl jq git time
 python3 python3-venv python3-jinja2 python3-jsonschema python3-yaml binutils util-linux coreutils postgresql-$PGV postgresql-$PGV-jit redis-server unzip zip ninja-build
 libgtk-3-dev libwebkit2gtk-4.1-dev libsecret-1-dev xvfb g++ poppler-utils tesseract-ocr tesseract-ocr-eng tesseract-ocr-fra tesseract-ocr-deu
 tesseract-ocr-spa tesseract-ocr-ita tesseract-ocr-nld tesseract-ocr-osd nginx-core softhsm2 libkrb5-dev libicu-dev libncurses-dev xorriso
 genisoimage luajit protobuf-compiler bubblewrap fuse3 gitleaks haproxy shellcheck ripgrep sysstat chrony eatmydata
 fonts-freefont-ttf fonts-ipafont-gothic fonts-liberation fonts-noto-color-emoji fonts-tlwg-loma-otf fonts-unifont fonts-wqy-zenhei
 libasound2t64 libatk-bridge2.0-0t64 libatk1.0-0t64 libatspi2.0-0t64 libcairo2 libcups2t64 libdbus-1-3 libdrm2 libfontconfig1 libfreetype6
 libgbm1 libnspr4 libnss3 libpango-1.0-0 libx11-6 libxcb1 libxcomposite1 libxdamage1 libxext6 libxfixes3 libxkbcommon0 libxrandr2
 xfonts-cyrillic xfonts-scalable"

phase_root() {
  [ "$(id -u)" = 0 ] || die "run the root phase with sudo"
  . /etc/os-release; [ "$VERSION_ID" = 26.04 ] || die "this is $PRETTY_NAME, not 26.04"
  say "quiet machine: no automatic upgrade may restart a server under a test"
  cloud-init status --wait >/dev/null 2>&1 || true
  systemctl disable --now apt-daily.timer apt-daily-upgrade.timer unattended-upgrades.service fwupd-refresh.timer >/dev/null 2>&1 || true
  hostnamectl set-hostname nostromo-build-2604
  echo 'preserve_hostname: true' > /etc/cloud/cloud.cfg.d/99-nostromo-hostname.cfg
  grep -q nostromo-build-2604 /etc/hosts || echo "127.0.1.1 nostromo-build-2604" >> /etc/hosts
  say "/tmp: never emptied at boot and not in memory; the janitor cleans it (15 Dec 2026: the clean-up at boot cost two hours)"
  systemctl mask tmp.mount >/dev/null 2>&1
  printf '# never empty /tmp or /var/tmp by age or at boot; tmp-janitor.sh cleans as work goes\nd /tmp 1777 root root -\nd /var/tmp 1777 root root -\n' > /etc/tmpfiles.d/tmp.conf
  echo 'kernel.apparmor_restrict_unprivileged_userns = 0' > /etc/sysctl.d/60-nostromo-userns.conf
  sysctl -q -p /etc/sysctl.d/60-nostromo-userns.conf
  say "packages"
  export DEBIAN_FRONTEND=noninteractive
  apt-get -o DPkg::Lock::Timeout=900 -y -qq update
  # shellcheck disable=SC2086
  apt-get -o DPkg::Lock::Timeout=900 -y -qq install --no-install-recommends $PKGS
  ! dpkg-query -W -f='${Status}' mdbook 2>/dev/null | grep -q 'install ok installed' || apt-get -y -qq purge mdbook
  systemctl disable --now nginx haproxy >/dev/null 2>&1 || true
  say "builder login: the image login's key, no password and no sudo (no test row uses sudo; root work goes through the ubuntu login)"
  id $U >/dev/null 2>&1 || useradd -m -s /bin/bash $U
  install -d -m 700 -o $U -g $U $H/.ssh
  # linger keeps builder's user manager up: without it logind deletes builder's /dev/shm files, the in-memory PostgreSQL's
  # data among them, when the last login ends (16 Dec 2026 on this host; worker_b has linger on)
  loginctl enable-linger $U
  install -m 600 -o $U -g $U /home/demo/.ssh/authorized_keys $H/.ssh/authorized_keys
  rm -f /etc/sudoers.d/90-build-user
  printf 'PasswordAuthentication no\nMaxStartups 200:30:400\n' > /etc/ssh/sshd_config.d/10-nostromo.conf; sshd -t; systemctl reload ssh
  say "Redis: this machine only, 64 databases, nothing kept on disk"
  local rc=/etc/redis/redis.conf
  sed -i -E 's/^bind .*/bind 127.0.0.1 -::1/; s/^databases .*/databases 64/; s/^appendonly .*/appendonly no/' $rc
  grep -q '^databases 64$' $rc || die "redis.conf has no databases line"
  grep -q '^save ""' $rc || echo 'save ""' >> $rc
  systemctl enable redis-server >/dev/null 2>&1; systemctl restart redis-server
  say "PostgreSQL $PGV: 1,000 connections, this machine only"
  printf "max_connections = 1000\nlisten_addresses = 'localhost'\n" > /etc/postgresql/$PGV/main/conf.d/nostromo.conf
  systemctl enable postgresql >/dev/null 2>&1; systemctl restart postgresql@$PGV-main
  for _ in $(seq 1 30); do pg_isready -q -h localhost && break; sleep 1; done
  runuser -u postgres -- psql -tAc "select 1 from pg_roles where rolname='$U'" | grep -q 1 || runuser -u postgres -- createuser --superuser $U
  # local test data only: the tests connect over TCP as builder without a password, as the in-memory server allows
  grep -q '^host all builder 127.0.0.0/8 trust' /etc/postgresql/$PGV/main/pg_hba.conf || \
    sed -i '1i host all builder 127.0.0.0/8 trust\nhost all builder ::1/128 trust' /etc/postgresql/$PGV/main/pg_hba.conf
  systemctl reload postgresql@$PGV-main
  say "node, promtool and redis-sentinel on every shell's path, as on worker_b (Ubuntu's shellcheck stands in for its 0.11.0)"
  local f; for f in node npm npx; do ln -sfn $H/opt/node-$NODE/bin/$f /usr/local/bin/$f; done
  ln -sfn /usr/bin/redis-server /usr/local/bin/redis-sentinel
  if [ -s "$HERE/host-tools/promtool" ]; then
    echo "64368ba986bc32db76171bd483f7512e7ea8c577ccb5b97892e3993408924412  $HERE/host-tools/promtool" | sha256sum -c --quiet || die "promtool has the wrong checksum"
    install -m 755 "$HERE/host-tools/promtool" /usr/local/bin/promtool
  fi
  say "root phase done"
}

line_in_bashrc() { grep -qF "$1" ~/.bashrc 2>/dev/null || { printf '%s\n' "$1" | cat - ~/.bashrc > ~/.bashrc.new; mv ~/.bashrc.new ~/.bashrc; }; }

phase_builder() {
  [ "$(id -un)" = $U ] || die "run the builder phase as $U"
  local C=~/sample_project pin fv f D; D=$(mktemp -d); git -C $C rev-parse -q --verify origin/main >/dev/null || die "$C has no origin/main: push it first"
  local tools=$HERE/host-tools; for f in setup-rampg.sh rampg-guard.sh rustc-sem.sh tmp-janitor.sh; do [ -s "$tools/$f" ] || die "$tools/$f is missing (bring.sh copies it)"; done
  say "Rust"
  pin=$(git -C $C show origin/main:rust-toolchain.toml | sed -n 's/^channel = "\(.*\)"$/\1/p'); [ -n "$pin" ] || die "no pinned Rust version"
  [ -x ~/.cargo/bin/rustup ] || { fetch https://static.rust-lang.org/rustup/archive/$RUSTUP/x86_64-unknown-linux-gnu/rustup-init $RUSTUP_SHA "$D/rustup-init"
    chmod +x "$D/rustup-init"; "$D/rustup-init" -y --profile minimal --default-toolchain none; }
  export PATH="$HOME/.cargo/bin:$PATH"
  for f in "$pin" $TOOLCHAINS; do rustup toolchain list | grep -q "^$f" || rustup toolchain install "$f" --profile minimal -c clippy -c rustfmt; done
  rustup default "$pin"
  line_in_bashrc '[ -f "$HOME/.cargo/env" ] && . "$HOME/.cargo/env"'
  say "cargo-nextest $NEXTEST, cargo-deny $DENY, cargo-audit $AUDIT, mdbook at the product's pin"
  cargo nextest --version 2>/dev/null | grep -q " $NEXTEST" || { fetch https://get.nexte.st/$NEXTEST/linux $NEXTEST_SHA "$D/nextest.tgz"; tar -xzf "$D/nextest.tgz" -C ~/.cargo/bin; }
  f=cargo-deny-$DENY-x86_64-unknown-linux-musl
  cargo-deny --version 2>/dev/null | grep -q " $DENY\$" || {
    fetch https://github.com/EmbarkStudios/cargo-deny/releases/download/$DENY/$f.tar.gz $DENY_SHA "$D/deny.tgz"; tar -xzf "$D/deny.tgz" -C ~/.cargo/bin --strip-components=1 $f/cargo-deny; }
  # The observer 20 Dec 2026: this machine was created on 19 Dec without cargo-audit, so the nightly deny+audit row's two audit
  # steps (cargo-audit-backend, lockfile-only-advisories) read NO DATA until it was put in by hand at 12:49:59Z.
  f=cargo-audit-x86_64-unknown-linux-musl-v$AUDIT
  cargo-audit --version 2>/dev/null | grep -q " $AUDIT\$" || {
    fetch https://github.com/rustsec/rustsec/releases/download/cargo-audit%2Fv$AUDIT/$f.tgz $AUDIT_SHA "$D/audit.tgz"; tar -xzf "$D/audit.tgz" -C ~/.cargo/bin --strip-components=1 $f/cargo-audit; }
  git -C $C show origin/main:scripts/ensure-mdbook.sh > ~/ensure-mdbook.sh; RUSTUP_TOOLCHAIN=$pin bash ~/ensure-mdbook.sh < /dev/null; rm ~/ensure-mdbook.sh
  say "Node $NODE and Flutter"
  mkdir -p ~/opt; [ -x ~/opt/node-$NODE/bin/node ] || { fetch https://nodejs.org/dist/$NODE/node-$NODE-linux-x64.tar.xz $NODE_SHA "$D/node.txz"; tar -xJf "$D/node.txz" -C ~/opt; mv ~/opt/node-$NODE-linux-x64 ~/opt/node-$NODE; }
  fv=$(git -C $C show origin/main:.github/workflows/ci.yml | sed -n "/flutter-version:/{s/.*'\([0-9.]*\)'.*/\1/p;q}"); [ -n "$fv" ] || die "no Flutter version in ci.yml"
  [ "$fv" = $FLUTTER ] || die "the product now asks for Flutter $fv; this script pins $FLUTTER: add its commit here"
  [ -x ~/flutter/bin/flutter ] || git clone -q --depth 1 --branch "$fv" https://github.com/flutter/flutter.git ~/flutter
  [ "$(git -C ~/flutter rev-parse HEAD)" = $FLUTTER_COMMIT ] || die "$HOME/flutter is not the pinned commit of $fv"
  ~/flutter/bin/flutter config --no-analytics >/dev/null; ~/flutter/bin/dart --disable-analytics >/dev/null; ~/flutter/bin/flutter precache --web --linux >/dev/null
  line_in_bashrc '[ -d "$HOME/flutter/bin" ] && export PATH="$HOME/flutter/bin:$PATH"'
  say "compile limiter, janitor, in-memory PostgreSQL $PGV and its guard"
  mkdir -p ~/locks ~/review_lane/tools ~/review_lane/raw ~/review_lane/detached
  install -m 755 "$tools/rustc-sem.sh" ~/locks/rustc-sem.sh
  install -m 755 "$tools/tmp-janitor.sh" ~/tmp-janitor.sh
  install -m 755 "$tools/rampg-guard.sh" ~/review_lane/tools/rampg-guard.sh
  sed "s#/usr/lib/postgresql/16/bin#/usr/lib/postgresql/$PGV/bin#" "$tools/setup-rampg.sh" > ~/review_lane/tools/setup-rampg.sh; chmod 755 ~/review_lane/tools/setup-rampg.sh
  # the in-memory server is gone after a reboot, so both start at boot too
  f=$(crontab -l 2>/dev/null | grep -vE 'tmp-janitor|setup-rampg|rampg-guard' || true)
  { [ -z "$f" ] || printf '%s\n' "$f"
    echo '17,47 * * * * /home/builduser/tmp-janitor.sh --apply >/dev/null 2>&1'
    echo '@reboot bash /home/builduser/review_lane/tools/setup-rampg.sh >/home/builduser/review_lane/raw/rampg-boot.log 2>&1; setsid bash /home/builduser/review_lane/tools/rampg-guard.sh 40 2 127.0.0.12 >/dev/null 2>&1 </dev/null &'; } | crontab -
  bash ~/review_lane/tools/setup-rampg.sh
  pgrep -f 'rampg-guard.sh 40 2' >/dev/null || setsid bash ~/review_lane/tools/rampg-guard.sh 40 2 127.0.0.12 >/dev/null 2>&1 </dev/null &
  say "slots"
  [ $# -gt 0 ] || read -ra f <<< "$SLOTS_DEFAULT"; [ $# -gt 0 ] || set -- "${f[@]}"
  for f in "$@"; do local L=~/locks/BUILD-VM-IN-USE-${f^^}.lock; [ -e "$L" ] || { : > "$L"; chmod 666 "$L"; }; mkdir -p ~/review_lane-"$f"/remote-wt; done
  rm -rf "$D"; say "builder phase done"
}

phase_check() {
  local bad=0; want() { local n=$1 w=$2 g; g=$(eval "$3" 2>&1 | head -1); case "$g" in *"$w"*) echo "CHECK ok   $n: $g" ;; *) echo "CHECK WRONG $n: got '$g', want '$w'"; bad=1 ;; esac; }
  export PATH="$HOME/.cargo/bin:$HOME/flutter/bin:$PATH"
  want system 26.04 '. /etc/os-release; echo $VERSION_ID'
  want "disk server" "$PGV|1000" "psql -h localhost -Atc \"select split_part(current_setting('server_version'),'.',1),current_setting('max_connections')\" postgres"
  want "memory server" "$PGV|3000|off" "psql -h 127.0.0.12 -Atc \"select split_part(current_setting('server_version'),'.',1),current_setting('max_connections'),current_setting('fsync')\" postgres"
  want "memory guard" rampg-guard 'pgrep -af "rampg-guard.sh 40 2"'
  want redis 64 'redis-cli config get databases | tail -1'
  want rust "$(git -C ~/sample_project show origin/main:rust-toolchain.toml | sed -n 's/^channel = "\(.*\)"$/\1/p')" 'rustc --version'
  want nextest $NEXTEST 'cargo nextest --version'
  want deny $DENY 'cargo-deny --version'
  want audit $AUDIT 'cargo-audit --version'
  want mdbook "$HOME/.cargo/bin/mdbook" 'command -v mdbook'
  want node $NODE 'node --version'
  want flutter Flutter 'flutter --version'
  want softhsm libsofthsm2.so 'find /usr/lib -name libsofthsm2.so'
  want "ocr languages" 6 'tesseract --list-langs 2>/dev/null | grep -cE "^(eng|fra|deu|spa|ita|nld)$"'
  want linger Linger=yes 'loginctl show-user '$U' -p Linger'
  want "/tmp on disk" "on disk" 'findmnt -n /tmp >/dev/null || echo "on disk"'
  want "boot leaves /tmp" "d /tmp 1777 root root -" 'grep "^d /tmp" /etc/tmpfiles.d/tmp.conf'
  want "no sudo" none 'sudo -n true 2>/dev/null && echo "builder has sudo" || echo none'
  want promtool promtool 'promtool --version'
  want sentinel redis-sentinel 'command -v redis-sentinel'
  want janitor tmp-janitor 'crontab -l | grep tmp-janitor'
  want "listens only locally" none 'x=$(ss -ltnH | awk "{print \$4}" | grep -vE "^(127\.|\[::1\]|.*:22$)"); echo ${x:-none}'
  return $bad
}

case "${1:-}" in
  root) phase_root ;;
  builder) shift; phase_builder "$@" ;;
  check) phase_check ;;
  *) echo "usage: sudo bash setup.sh root | bash setup.sh builder [slot ...] | bash setup.sh check" >&2; exit 2 ;;
esac

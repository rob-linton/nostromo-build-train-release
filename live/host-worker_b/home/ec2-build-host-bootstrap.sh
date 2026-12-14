#!/usr/bin/env bash
# ec2-build-host-bootstrap.sh: make a fresh Ubuntu 24.04 EC2 instance a build host to the node_d build-VM spec
# (Documentation/Development/Build-VM-node_d.md), for the build train and remote-run (BuildTrain skill,
# SharedBuildVMs.md). Written for nostromo-build-node_c (operator order OD-55, 2026-10-28); repeatable on a new host.
#
# In plain English: it installs the build tools, PostgreSQL 16 and Redis on loopback, creates the `builder` login
# the train uses, and puts the lock files the build-VM queue expects in place at every boot. A second run changes
# nothing that is already right.
#
# Two phases, run ON THE HOST:
#   sudo bash ec2-build-host-bootstrap.sh root [PGPW_FILE]   as root (sudo from the AMI's `ubuntu` login)
#   bash ec2-build-host-bootstrap.sh builder                 as `builder`, after the root phase and after the
#                                                            ~/sample_project seed clone exists (its rust-toolchain.toml
#                                                            names the toolchain)
# PGPW_FILE (optional): a 0600 file whose first line is the `builder` PostgreSQL role's password, already stored in
# SSM before use (CLAUDE.md section 38). The value is read with bash builtins and piped to psql, never put on argv.
# Without it the role is created without a password and `.pgpass` is left alone.
set -euo pipefail

BUILD_USER=${BUILD_USER:-builder}
CARGO_DENY_VERSION=0.19.7          # the node_d VMs' version (BuildTrain skill); the train's deny step needs it
REDIS_DATABASES=64                 # test-lane uses one Redis db per lane; buildnode_b runs 64 (Build-VM-node_d.md)
LOCKS="/tmp/BUILD-VM-IN-USE.lock /tmp/BUILD-VM-IN-USE.lock.edit"

phase_root() {
    [ "$(id -u)" = 0 ] || { echo "the root phase must run as root" >&2; exit 2; }
    # First boot: cloud-init and unattended-upgrades hold the dpkg lock for a while; wait instead of failing.
    cloud-init status --wait >/dev/null 2>&1 || true
    export DEBIAN_FRONTEND=noninteractive
    local apt=(apt-get -o DPkg::Lock::Timeout=900 -y -qq)
    "${apt[@]}" update
    # scripts/build-vm-provision.sh's list (the EC2 build host's), plus what the train runs on the host (python3,
    # binutils for the provenance scan's `strings`, util-linux flock, coreutils timeout), the test services, and the
    # unzip and zip Flutter's own SDK download needs.
    "${apt[@]}" install cmake golang clang libclang-dev pkg-config libssl-dev dpkg-dev build-essential \
        ca-certificates rsync curl jq git time python3 binutils util-linux coreutils \
        postgresql-16 redis-server unzip zip
    # A distro mdbook would shadow nothing on the train's PATH (~/.cargo/bin comes first) but misleads anyone who
    # runs the package build by hand; the builder phase installs the upstream one.
    if grep -q 'install ok installed' < <(dpkg-query -W -f='${Status}' mdbook 2>/dev/null); then
        "${apt[@]}" purge mdbook
    fi

    if ! id "$BUILD_USER" >/dev/null 2>&1; then useradd -m -s /bin/bash "$BUILD_USER"; fi
    local home; home=$(getent passwd "$BUILD_USER" | cut -d: -f6)
    install -d -m 700 -o "$BUILD_USER" -g "$BUILD_USER" "$home/.ssh"
    # The same key as the AMI login (one key per host, its private half in SSM).
    install -m 600 -o "$BUILD_USER" -g "$BUILD_USER" /home/demo/.ssh/authorized_keys "$home/.ssh/authorized_keys"
    # Passwordless sudo, as on the node_d VMs (Build-VM-node_d.md); the login itself is key-only.
    printf '%s ALL=(ALL) NOPASSWD:ALL\n' "$BUILD_USER" > /etc/sudoers.d/90-build-user
    chmod 440 /etc/sudoers.d/90-build-user
    visudo -cqf /etc/sudoers.d/90-build-user

    # Redis: loopback only, enough databases for the lanes, no persistence (test data only).
    local rc=/etc/redis/redis.conf
    # Only the active directives (the file's comments hold example `# bind ...` lines that must stay comments).
    sed -i -E "s/^bind .*/bind 127.0.0.1 -::1/; s/^databases .*/databases $REDIS_DATABASES/; \
s/^appendonly .*/appendonly no/" "$rc"
    grep -qE "^databases $REDIS_DATABASES\$" "$rc" || { echo "redis.conf has no active databases line" >&2; exit 1; }
    grep -qE '^save ""' "$rc" || printf 'save ""\n' >> "$rc"
    systemctl enable redis-server >/dev/null 2>&1
    systemctl restart redis-server

    # PostgreSQL 16: the noble package listens on localhost and uses SCRAM for host connections. `builder` is a
    # SUPERUSER so test-lane can create and drop its sample_project_test_l<N> databases.
    systemctl enable postgresql >/dev/null 2>&1
    systemctl start postgresql
    for _ in $(seq 1 30); do pg_isready -q -h localhost && break; sleep 2; done
    if ! grep -q 1 < <(runuser -u postgres -- psql -tAc "SELECT 1 FROM pg_roles WHERE rolname = '$BUILD_USER'"); then
        runuser -u postgres -- createuser --superuser "$BUILD_USER"
    fi
    if [ -n "${1:-}" ]; then
        local pw
        IFS= read -r pw < "$1"
        # Only [A-Za-z0-9] so no quoting is needed in SQL or .pgpass; refuse anything else.
        case "$pw" in ''|*[!A-Za-z0-9]*) echo "PGPW_FILE must hold one line of [A-Za-z0-9]" >&2; exit 2;; esac
        # log_min_error_statement defaults to ERROR, which would copy a failing statement (and so the password)
        # into the server log; turn it off for this one session.
        printf "SET log_min_error_statement = panic;\nALTER ROLE %s WITH LOGIN SUPERUSER PASSWORD '%s';\n" \
            "$BUILD_USER" "$pw" | runuser -u postgres -- psql -v ON_ERROR_STOP=1 -q -f -
        ( umask 077
          printf 'localhost:5432:*:%s:%s\n127.0.0.1:5432:*:%s:%s\n' "$BUILD_USER" "$pw" "$BUILD_USER" "$pw" \
              > "$home/.pgpass" )
        chown "$BUILD_USER:$BUILD_USER" "$home/.pgpass"
        pw=
    fi

    # The build-VM lock files. scripts/build-vm-queue.sh creates a missing one (0666) on first use, then opens it
    # read-only and rewrites its notice with `dd conv=nocreat`. Ubuntu empties /tmp at boot
    # (/usr/lib/tmpfiles.d/tmp.conf), so this rule puts them back at every boot, owned by the build login, before any
    # job runs: `vm-status` (read-only) then sees them, and their owner never depends on which login queued first.
    {
        echo "# nostromo build host: the build-VM queue's lock files (ec2-build-host-bootstrap.sh)"
        for f in $LOCKS; do echo "f $f 0666 $BUILD_USER $BUILD_USER -"; done
    } > /etc/tmpfiles.d/nostromo-build-vm.conf
    systemd-tmpfiles --create /etc/tmpfiles.d/nostromo-build-vm.conf
    # The legacy lock older runners take (build_train.py VM_LEGACY_DEFAULT); outside /tmp, so created once.
    [ -e "$home/.train.lock" ] || install -m 644 -o "$BUILD_USER" -g "$BUILD_USER" /dev/null "$home/.train.lock"
    echo "root phase done"
}

# Put one line at the TOP of ~/.bashrc, above its early return for non-interactive shells, once (keyed on a marker
# comment), keeping a copy of the file as it was.
bashrc_prepend() {
    local mark=$1 line=$2 backup=$3
    grep -qF "$mark" "$HOME/.bashrc" 2>/dev/null && return 0
    [ -f "$HOME/.bashrc" ] && cp -p "$HOME/.bashrc" "$backup"
    { printf '%s\n%s\n\n' "$mark" "$line"; cat "$backup" 2>/dev/null || true; } > "$HOME/.bashrc.new"
    mv "$HOME/.bashrc.new" "$HOME/.bashrc"
}

phase_builder() {
    [ "$(id -un)" = "$BUILD_USER" ] || { echo "the builder phase must run as $BUILD_USER" >&2; exit 2; }
    # rustup only; the toolchain itself comes from the clone's rust-toolchain.toml on the first cargo run
    # (the same steps as scripts/build-vm-provision.sh, whose apt step the root phase already ran).
    if [ ! -x "$HOME/.cargo/bin/rustup" ]; then
        curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs -o /tmp/rustup-init.sh
        sh /tmp/rustup-init.sh -y --profile minimal --default-toolchain none
        rm -f /tmp/rustup-init.sh
    fi
    export PATH="$HOME/.cargo/bin:$PATH"
    # A plain `ssh host cmd` runs ~/.bashrc, which returns early for a non-interactive shell, before the line rustup
    # appended; so cargo, cargo-deny and mdbook were not on PATH for remote jobs (DoD-4 run 7, 2026-10-28). Source
    # cargo's env ABOVE that return. The marker is the one L6 used by hand on this host, so the edit happens once.
    bashrc_prepend '# OD-55 (L6): cargo and ~/.cargo/bin (mdbook, cargo-deny) on PATH for non-interactive ssh jobs too' \
        '[ -f "$HOME/.cargo/env" ] && . "$HOME/.cargo/env"' "$HOME/.bashrc.pre-od55"
    # cargo install needs a toolchain; take the repo's pin from the seed clone so no second version is downloaded.
    local clone="$HOME/sample_project" tc
    tc=$(sed -n 's/^channel = "\(.*\)"$/\1/p' "$clone/rust-toolchain.toml" 2>/dev/null || true)
    [ -n "$tc" ] || { echo "no channel in $clone/rust-toolchain.toml: seed the clone first" >&2; exit 2; }
    grep -q "^$tc" < <(rustup toolchain list) || rustup toolchain install "$tc" --profile minimal
    if ! grep -q " $CARGO_DENY_VERSION\$" < <("$HOME/.cargo/bin/cargo-deny" --version 2>/dev/null); then
        cargo "+$tc" install --locked cargo-deny --version "$CARGO_DENY_VERSION"
    fi
    # A second lock slot's files live outside /tmp, so a reboot keeps them (OD-55 two-slot trial, L6: slot B uses
    # ~/locks/BUILD-VM-IN-USE-B.lock); the queue program creates the files there on first use.
    install -d -m 0755 "$HOME/locks"
    # The UPSTREAM mdbook the package build needs for the shipped manuals (build-sampleci-package.sh refuses to start
    # without one; Ubuntu's /usr/bin/mdbook writes pages that load files it never writes: Documentation skill). The
    # clone's ensure-mdbook.sh holds the only copy of the pin and installs into ~/.cargo/bin.
    RUSTUP_TOOLCHAIN="$tc" bash "$clone/scripts/ensure-mdbook.sh" < /dev/null
    # The train and remote-run source ~/.cargo/env before every step, which puts ~/.cargo/bin first on PATH. Check
    # what such a shell resolves, and fail if it is not the cargo-installed binary or a distro mdbook is installed.
    local mb
    mb=$(env -i HOME="$HOME" PATH=/usr/local/bin:/usr/bin:/bin bash -c '. "$HOME/.cargo/env" && command -v mdbook' || true)
    [ "$mb" = "$HOME/.cargo/bin/mdbook" ] || { echo "mdbook resolves to '${mb:-nothing}', not $HOME/.cargo/bin/mdbook" >&2; exit 1; }
    if grep -q 'install ok installed' < <(dpkg-query -W -f='${Status}' mdbook 2>/dev/null); then
        echo "a distro mdbook package is installed: remove it (sudo apt-get purge mdbook)" >&2; exit 1
    fi
    "$mb" --version
    # Function, not just presence: a good mdbook writes book.js and fonts/fonts.css (a distro one does not).
    local probe; probe=$(mktemp -d)
    ( cd "$probe" && "$mb" init --force --title probe . < /dev/null > /dev/null && "$mb" build > /dev/null )
    [ -f "$probe/book/book.js" ] && [ -f "$probe/book/fonts/fonts.css" ] \
        || { echo "mdbook probe book lacks book.js or fonts/fonts.css" >&2; rm -rf "$probe"; exit 1; }
    rm -rf "$probe"
    echo "mdbook probe book: book.js and fonts/fonts.css present"
    # Flutter, at CI's pin (the workflows hold it; ci.yml is read here): the package build runs `flutter build web`
    # for the frontend (build-single-binary.sh) and the /chat bundle (build-chat-appliance-bundle.sh), and the train's
    # chat steps run it. It lives at ~/flutter because build-on-vm.sh puts ~/flutter/bin on PATH.
    local fv
    fv=$(sed -n "/flutter-version:/{s/.*'\([0-9.]*\)'.*/\1/p;q}" "$clone/.github/workflows/ci.yml")
    [ -n "$fv" ] || { echo "no flutter-version in $clone/.github/workflows/ci.yml" >&2; exit 2; }
    if [ ! -x "$HOME/flutter/bin/flutter" ]; then
        nice -n 19 git clone -q --depth 1 --branch "$fv" https://github.com/flutter/flutter.git "$HOME/flutter"
    fi
    [ "$(git -C "$HOME/flutter" describe --tags --exact-match 2>/dev/null)" = "$fv" ] \
        || { echo "$HOME/flutter is not Flutter $fv" >&2; exit 1; }
    nice -n 19 "$HOME/flutter/bin/flutter" config --no-analytics > /dev/null
    nice -n 19 "$HOME/flutter/bin/dart" --disable-analytics > /dev/null
    nice -n 19 "$HOME/flutter/bin/flutter" precache --web > /dev/null
    bashrc_prepend '# OD-55 (L4): the Flutter SDK (~/flutter/bin) on PATH for non-interactive ssh jobs too' \
        '[ -d "$HOME/flutter/bin" ] && export PATH="$HOME/flutter/bin:$PATH"' "$HOME/.bashrc.pre-od55-flutter"
    # What an ssh-started shell sees: ~/.bashrc runs, and its preamble runs before the early return.
    local fl
    fl=$(env -i HOME="$HOME" PATH=/usr/local/bin:/usr/bin:/bin bash -c '. "$HOME/.bashrc"; command -v flutter' || true)
    [ "$fl" = "$HOME/flutter/bin/flutter" ] || { echo "flutter resolves to '${fl:-nothing}', not $HOME/flutter/bin/flutter" >&2; exit 1; }
    sed -n 1p < <("$fl" --version)
    pg_isready -h localhost
    redis-cli PING
    redis-cli config get databases
    ls -l $LOCKS "$HOME/.train.lock"
    echo "builder phase done"
}

case "${1:-}" in
    root) shift; phase_root "$@" ;;
    builder) phase_builder ;;
    *) echo "usage: $0 root [PGPW_FILE] | builder" >&2; exit 2 ;;
esac

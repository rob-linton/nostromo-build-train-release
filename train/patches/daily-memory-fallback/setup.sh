#!/usr/bin/env bash
# Make a GitHub runner look like node_d buildnode_a, so the full run's own step commands run unchanged (the Captain, 16 Dec 2026).
set -uo pipefail
echo "RUNNER-SIZE cpu=$(nproc) mem_gb=$(awk '/MemTotal/{printf "%d",$2/1048576}' /proc/meminfo) disk_free=$(df --output=avail -BG / | tail -1 | tr -dc 0-9)G"
sudo apt-get update -q
printf '#!/bin/sh\nexit 101\n' | sudo tee /usr/sbin/policy-rc.d >/dev/null; sudo chmod +x /usr/sbin/policy-rc.d
sudo apt-get install -y -q cmake golang clang libclang-dev pkg-config redis-server redis-tools postgresql postgresql-client softhsm2 libssl-dev libkrb5-dev \
  poppler-utils tesseract-ocr tesseract-ocr-{eng,fra,deu,spa,ita,nld} jq libicu-dev libncurses-dev python3-venv xorriso genisoimage luajit protobuf-compiler || exit 1
sudo rm -f /usr/sbin/policy-rc.d
# PostgreSQL as on buildnode_a: local trust, 1000 connections, the job's user a superuser
P=$(ls -d /etc/postgresql/*/main | sort -V | tail -1); V=$(basename "$(dirname "$P")")
printf 'local all all trust\nhost all all 127.0.0.1/32 trust\nhost all all ::1/128 trust\n' | sudo tee "$P/pg_hba.conf" >/dev/null
printf "max_connections = 1000\nshared_buffers = 256MB\nfsync = off\n" | sudo tee "$P/conf.d/full-run.conf" >/dev/null
sudo pg_ctlcluster "$V" main restart || sudo pg_ctlcluster "$V" main start
for i in $(seq 1 30); do pg_isready -q -h localhost && break; sleep 1; done
psql -h localhost -U postgres -d postgres -c "create role $(id -un) superuser login" -c "create database $(id -un) owner $(id -un)" -c "create database sample_project owner $(id -un)" || exit 1
echo "SYSTEM $(. /etc/os-release; echo "$PRETTY_NAME") | PostgreSQL $(psql -h localhost -U postgres -d postgres -Atc "show server_version") | $(openssl version)"
redis-server --daemonize yes --port 6379 --databases 256 --appendonly yes --save '' --dir "$(mktemp -d)" >/dev/null; sleep 1; redis-cli ping || exit 1
O=$HOME/opt; mkdir -p "$O/bin" "$HOME/fsched/logs" "$HOME/review_lane/raw" "$HOME/review_lane/keep"
curl -fsSL --retry 3 https://nodejs.org/dist/v24.22.3/node-v24.22.3-linux-x64.tar.xz | tar -xJ -C "$O" && ln -sfn node-v24.22.3-linux-x64 "$O/node-v24.22.3"
curl -fsSL --retry 3 https://github.com/prometheus/prometheus/releases/download/v2.53.2/prometheus-2.53.2.linux-amd64.tar.gz | tar -xz -C /tmp && cp /tmp/prometheus-2.53.2.linux-amd64/promtool "$O/bin/"
ln -sf "$(command -v redis-server)" "$O/bin/redis-sentinel"
mkdir -p "$HOME/.cargo/bin"
curl -fsSL --retry 3 https://get.nexte.st/0.9.149/linux | tar -xz -C "$HOME/.cargo/bin"
curl -fsSL --retry 3 https://github.com/rust-lang/mdBook/releases/download/v0.4.52/mdbook-v0.4.52-x86_64-unknown-linux-gnu.tar.gz | tar -xz -C "$HOME/.cargo/bin"
curl -fsSL --retry 3 https://github.com/EmbarkStudios/cargo-deny/releases/download/0.19.7/cargo-deny-0.19.7-x86_64-unknown-linux-musl.tar.gz | tar -xz -C /tmp && cp /tmp/cargo-deny-0.19.7-x86_64-unknown-linux-musl/cargo-deny "$HOME/.cargo/bin/"
# the security group's advisory scan (buildcheck audit) calls `cargo audit`, which a GitHub runner lacks (16 Dec: "no such command: `audit`"); worker_b has 0.22.2
curl -fsSL --retry 3 https://github.com/rustsec/rustsec/releases/download/cargo-audit%2Fv0.22.2/cargo-audit-x86_64-unknown-linux-musl-v0.22.2.tgz | tar -xz -C /tmp && cp /tmp/cargo-audit-x86_64-unknown-linux-musl-v0.22.2/cargo-audit "$HOME/.cargo/bin/"
# CodeQL on 2 cores and 7 GB: by default it gave the evaluator a 530 MiB heap and ran out (16 Dec, rust and js scans). 5632 MB gives a 2.3 GB heap
# plus 2.1 GB off-heap; the CLI reads options from this file for every command that takes them
mkdir -p "$HOME/.config/codeql" && printf -- '--ram 5632\n' > "$HOME/.config/codeql/config"
[ -n "${FLUTTER_ROOT:-}" ] && ln -sfn "$FLUTTER_ROOT" "$HOME/flutter"
# the product's pinned Rust, installed now: a first cargo call that installs it mixes rustup's lines into scripts that read cargo's output
( cd backend && { rustup toolchain install 2>&1 | tail -2; rustup component add clippy rustfmt 2>&1 | tail -1; cargo --version; } ) || exit 1
# 2 cores and 7 GB: 8 GB more swap, so two compile jobs fit; 16 GB more for the clippy and compile jobs, which filled it (25 Dec 2026)
S=8; case "${1:-}" in clippy|clippy-api|compile|compile-targets) S=16 ;; esac
sudo fallocate -l ${S}G /swap-fr && sudo chmod 600 /swap-fr && sudo mkswap -q /swap-fr >/dev/null && sudo swapon /swap-fr; free -g | sed -n 2,3p
git fetch -q --depth=1 origin main:refs/remotes/origin/main 2>/dev/null || true
for t in cargo-deny cargo-audit node promtool cargo-nextest mdbook tesseract pdftocairo redis-sentinel flutter; do printf 'TOOL %s %s\n' "$t" "$(PATH=$O/bin:$HOME/.cargo/bin:$O/node-v24.22.3/bin:$HOME/flutter/bin:$PATH command -v $t || echo MISSING)"; done

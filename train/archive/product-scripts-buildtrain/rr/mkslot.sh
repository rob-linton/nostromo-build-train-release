#!/bin/bash
# mkslot.sh (new in the repo): render slot<id>-q.sh from slot-q.template.sh.
#   mkslot.sh <id: 1 or 2 chars of [a-z0-9]> <worker_a|worker_b> [--jobs N] [--pg HOST] [--full-debug] [--out DIR]
# Defaults: jobs 12, PG 127.0.0.12 (the RAM PG of setup-rampg.sh, max_connections 3000; --pg 127.0.0.2 for the host's
# on-disk l6-pg2, whose max_connections 300 refused 1675 test connections on worker_b on 2 Dec 2026), --out $BT_SLOTS_DIR.
# Every slot is lean by default (2 Dec 2026, XO disk ruling: with full debug info a lettered slot linked test binaries at
# twice the size and filled both 3 TB hosts): debug info and symbols are dropped through the cargo profile
# (CARGO_PROFILE_{DEV,TEST}_DEBUG=0 and _STRIP=symbols) and
# unsets RUSTFLAGS: an exported RUSTFLAGS REPLACES a workspace's config rustflags (tools/sampleci-embed's +f16c, lakekeeper's
# --cfg tracing_unstable), so rows would test a different build from the one that ships (XO directive 3, 1 Dec).
# --full-debug keeps full debug info (CARGO_INCREMENTAL=0 only); --lean is still accepted and is the default.
# Live ids on 2 Dec 2026 (host: ids), the same map as slotpick.sh host_of():
#   worker_a: a b c d e f g h i j k p q r s x y z
#   worker_b: l m n o t u v w 0 1 2 3 4 5 6 7 8 9 and the 2-char 2b 2c 2d 2e 2f 2g
# A 2-char id pins its TARGET-GUARD to its own path (/home/builduser/review_lane-<id>/remote-target-l6); a 1-char id accepts any [a-z0-9] root.
# The per-id settings (jobs, PG, lean) are listed at the top of slot-q.template.sh. Writes only the one rendered file.
set -eu
BT_DIR=$(cd "$(dirname "${BT_SELF:-$0}")" && pwd); BT_ROOT=$(cd "$BT_DIR/.." && pwd)
BT_ENV=${BT_ENV:-$HOME/.config/buildtrain.env}
[ -r "$BT_ENV" ] || { echo "buildtrain: env file $BT_ENV not found; copy scripts/buildtrain/buildtrain.env.example there and edit it (or set BT_ENV)" >&2; exit 64; }
. "$BT_ENV"
shopt -u patsub_replacement 2>/dev/null || true
id=${1:?slot id (1-2 chars of a-z0-9)}; host=${2:?worker_a|worker_b}; shift 2
jobs=12; pg=127.0.0.12; lean=1; out=$BT_SLOTS_DIR
while [ $# -gt 0 ]; do case $1 in --jobs) jobs=${2:?}; shift 2;; --pg) pg=${2:?}; shift 2;; --lean) lean=1; shift;; --full-debug) lean=0; shift;; --out) out=${2:?}; shift 2;; *) echo "mkslot: unknown option $1" >&2; exit 2;; esac; done
[[ $id =~ ^[a-z0-9]{1,2}$ ]] || { echo "mkslot: slot id must be 1 or 2 characters of a-z0-9" >&2; exit 2; }
guard=$id; [ ${#id} = 1 ] && guard='[a-z0-9]'
case $host in worker_a|worker_b) ;; *) echo "mkslot: host must be worker_a or worker_b" >&2; exit 2;; esac
[[ $jobs =~ ^[0-9]+$ ]] || { echo "mkslot: --jobs must be a number" >&2; exit 2; }
[[ $pg =~ ^[0-9.]+$ ]] || { echo "mkslot: --pg must be an address" >&2; exit 2; }
cargoenv='export CARGO_INCREMENTAL=0'
[ $lean = 1 ] && cargoenv='export CARGO_INCREMENTAL=0 CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_TEST_DEBUG=0; unset RUSTFLAGS; export CARGO_PROFILE_DEV_STRIP=symbols CARGO_PROFILE_TEST_STRIP=symbols'
t=$(cat "$BT_DIR/slot-q.template.sh")
t=${t//@UC@/${id^^}}; t=${t//@GUARD@/$guard}; t=${t//@ID@/$id}; t=${t//@HOST_DASH@/${host/interim/interim-}}; t=${t//@HOST@/$host}; t=${t//@JOBS@/$jobs}
A=abcdefghijklmnopqrstuvwxyz0123456789; ix(){ local s=${A%%"$1"*}; echo ${#s}; }   # per-slot redis port: unique per id, 6400..7731
if [ ${#id} = 1 ]; then rport=$((6400 + $(ix "$id"))); else rport=$((6400 + 36 + $(ix "${id:0:1}") * 36 + $(ix "${id:1:1}"))); fi
t=${t//@RPORT@/$rport}; t=${t//@PGHOST@/$pg}; t=${t//@CARGOENV@/$cargoenv}; t=${t//@BT_ROOT@/$BT_ROOT}
mkdir -p "$out"; printf '%s\n' "$t" > "$out/slot$id-q.sh"; echo "wrote $out/slot$id-q.sh"

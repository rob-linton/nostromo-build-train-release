#!/bin/bash
# prep-host.sh (L9): runs ON an interim clone as builder:  bash -s -- <hostname> <slot letters...>  < prep-host.sh
# XO 01:2xZ checklist (b)(c)(e) + L6: hostname; stale queue state renamed *.ec2b1-snapshot (never deleted);
# locks for the new slots 0 bytes; warm slot dirs moved (largest first) into the new letters; t2 deleted (L6/XO).
set -uo pipefail; cd /home/builder; NEW="$1"; shift; TAG=ec2b1-snapshot
echo "== $(hostname) -> $NEW"; sudo hostnamectl set-hostname "$NEW"
echo 'preserve_hostname: true' | sudo tee /etc/cloud/cloud.cfg.d/99-nostromo-hostname.cfg >/dev/null
sudo sed -i '/^127\.0\.1\.1 nostromo-build/d' /etc/hosts; echo "127.0.1.1 $NEW" | sudo tee -a /etc/hosts >/dev/null; echo "hostname now $(hostname)"
# L6 1 Dec 20:2xZ (XO): toolchain packages every interim needs. Flutter desktop for chat/integration_test (desktop_webview_window
# needs webkit2gtk-4.1, flutter_secure_storage_linux needs libsecret-1) and the OCR deployment deps the full-surface lane
# requires (ocr_dod6 under SAMPLECI_REQUIRE_OCR_TOOLING). Versions proven on worker_a/2: /var/tmp/l6-buildtrain-setup.md.
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -q --no-install-recommends ninja-build libgtk-3-dev libwebkit2gtk-4.1-dev \
  libsecret-1-dev xvfb pkg-config clang cmake g++ poppler-utils tesseract-ocr tesseract-ocr-eng tesseract-ocr-fra tesseract-ocr-deu tesseract-ocr-spa tesseract-ocr-ita tesseract-ocr-nld tesseract-ocr-osd >/tmp/prep-host-apt.log 2>&1 \
  && echo "packages OK: $(tesseract --list-langs 2>/dev/null | tail -n +2 | tr '\n' ' ')webkit2gtk-4.1 $(pkg-config --modversion webkit2gtk-4.1 2>/dev/null)" \
  || { echo "PACKAGES-FAIL (see /tmp/prep-host-apt.log)"; tail -n 5 /tmp/prep-host-apt.log; }
# L9 2 Dec (#85170 arm NO-DATA): scripts/test-front-private-paths.py starts REAL nginx on the front configs; install the
# binary only, the distro service stays disabled and stopped (nothing listens on :80).
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -q nginx-core >/tmp/prep-host-nginx.log 2>&1 && sudo systemctl disable --now nginx >/dev/null 2>&1 \
  && echo "nginx OK: $(nginx -v 2>&1) service=$(systemctl is-enabled nginx 2>&1)" || { echo "NGINX-FAIL (see /tmp/prep-host-nginx.log)"; tail -n 5 /tmp/prep-host-nginx.log; }
# L9 2 Dec (L6, XO order): monitoring tools for test-install-monitoring-order.sh / the arm executor, as builder, no sudo.
# Each tarball must match BOTH upstream sha256sums.txt AND the repo pin (deploy/sampleci/monitoring/install-monitoring.sh pinned_sha256).
( set -e; T=/var/tmp/opsb/tools; mkdir -p $T/bin; cd $T
  for x in "prometheus 2.53.2 0000000000000000000000000000000000000000000000000000000000000000" "alertmanager 0.27.0 0000000000000000000000000000000000000000000000000000000000000000"; do
    set -- $x; n=$1; v=$2; pin=$3; f=$n-$v.linux-amd64.tar.gz; u=https://github.com/prometheus/$n/releases/download/v$v
    [ -d $n-$v.linux-amd64 ] && continue
    curl -fsSL -o $f.part $u/$f; curl -fsSL -o $n-$v.sums $u/sha256sums.txt
    up=$(awk -v f=$f '$2 == f {print $1}' $n-$v.sums); got=$(sha256sum $f.part | cut -d' ' -f1)
    [ "$got" = "$pin" ] && [ "$up" = "$pin" ] || { echo "MONITORING-SHA-MISMATCH $f got=$got upstream=$up pin=$pin"; rm -f $f.part; exit 1; }
    mv $f.part $f; tar -xzf $f; done
  ln -sf ../prometheus-2.53.2.linux-amd64/prometheus ../prometheus-2.53.2.linux-amd64/promtool bin/
  ln -sf ../alertmanager-0.27.0.linux-amd64/alertmanager ../alertmanager-0.27.0.linux-amd64/amtool bin/
  echo "monitoring OK: $(bin/promtool --version 2>&1 | head -1 | cut -c1-60) / $(bin/amtool --version 2>&1 | head -1 | cut -c1-60)" ) || echo "MONITORING-FAIL"
# (c) stale queue state aside
for d in review_lane/detached review_lane/raw; do [ -d "$d" ] && [ -n "$(ls -A "$d")" ] && [ ! -e "$d.$TAG" ] && mv "$d" "$d.$TAG" && mkdir -p "$d" && echo "renamed $d -> $d.$TAG (new empty $d)"; done
for L in locks/BUILD-VM-IN-USE-*.lock; do [ -e "$L" ] || continue
  if [ -s "$L" ] && [ ! -e "$L.$TAG" ]; then mv "$L" "$L.$TAG"; : > "$L"; chmod 666 "$L"; echo "lock $L had content ($(grep -c HOLDER "$L.$TAG") HOLDER) -> renamed .$TAG, recreated empty"; fi; done
for w in review_lane-*/remote-wt; do [ -d "$w" ] && [ -n "$(ls -A "$w")" ] && [ ! -e "$w.$TAG" ] && mv "$w" "$w.$TAG" && mkdir "$w" && echo "renamed $w -> .$TAG (mid-run worktrees)"; done
[ -d review_lane-t2 ] && rm -rf review_lane-t2 && echo "deleted review_lane-t2 (L6: dead weight)"
# (e) warm slot dirs: largest remote-target-l6 first -> the first letters given (the long-row slots)
WANT=" $* "; mapfile -t SRC < <(for d in review_lane-?; do s=${d#review_lane-}; [[ "$WANT" == *" $s "* ]] && continue; [ -d review_lane-$s/remote-target-l6 ] && echo "$(du -s review_lane-$s/remote-target-l6 | cut -f1) $s"; done | sort -rn | awk '{print $2}')
echo "warm sources by size: ${SRC[*]:-none}"; mkdir -p locks; n=0
for x in "$@"; do
  L=locks/BUILD-VM-IN-USE-${x^^}.lock; [ -e "$L" ] || { : > "$L"; chmod 666 "$L"; }
  s=${SRC[$n]:-none}; n=$((n+1)); mkdir -p review_lane-$x/remote-wt
  for d in remote-target-l6 remote-clone; do
    [ -e review_lane-$x/$d ] || { [ -e review_lane-$s/$d ] && mv review_lane-$s/$d review_lane-$x/$d && echo "slot $x: $d <- $s"; }
  done
done
echo "== locks"; for L in locks/BUILD-VM-IN-USE-*.lock; do echo "$L $(stat -c %s,%a "$L") holder=$(grep -c HOLDER "$L")"; done
echo "== services"; systemctl is-active postgresql redis-server | tr '\n' ' '; echo
echo "== pg max_connections $(psql -h 127.0.0.2 -U postgres -tAc 'show max_connections' 2>&1 | head -1)"
echo "== pg databases"; psql -h 127.0.0.2 -U postgres -tAc "select datname, pg_size_pretty(pg_database_size(datname)) from pg_database where not datistemplate order by 1" 2>&1 | tr '\n' ' '; echo
echo "== redis dbsize $(redis-cli dbsize 2>&1) sample keys: $(redis-cli --scan --count 100 2>/dev/null | head -10 | tr '\n' ' ')"
df -h / | tail -1
# (d) L6 01:2xZ: drop lane DBs ^sample_project_test_l[0-9]{1,2}$ with no session (test-lane.sh recreates them per acquisition)
Q="select datname from pg_database where datname ~ '^sample_project_test_l[0-9]{1,2}\$' and datname not in (select datname from pg_stat_activity where datname is not null)"
for db in $(psql -h 127.0.0.2 -U postgres -d postgres -Atc "$Q"); do psql -h 127.0.0.2 -U postgres -d postgres -qc "DROP DATABASE \"$db\"" && echo "dropped $db"; done
echo "== pg databases after"; psql -h 127.0.0.2 -U postgres -tAc "select datname from pg_database where not datistemplate order by 1" 2>&1 | tr '\n' ' '; echo

# (f) L6 01:5xZ: builder's l6-pg2 cluster on 127.0.0.2, max_connections 300 (not started at boot; ami-00000000 imaged before this ran)
d=/home/builduser/l6-pg2/data
if [ -f $d/postmaster.pid ]; then p=$(head -n1 $d/postmaster.pid); c=$(ps -o comm= -p "$p" 2>/dev/null)
  echo "stale pid $p -> '${c:-none}'"; [ -n "$c" ] && [ "$c" != postgres ] && mv $d/postmaster.pid $d/postmaster.pid.ec2b1-snapshot && echo "moved postmaster.pid aside"; fi
grep -qE "^max_connections = '(300|1000)'" $d/postgresql.auto.conf || echo "max_connections = '1000'" >> $d/postgresql.auto.conf
/usr/lib/postgresql/16/bin/pg_ctl -D $d -l /home/builduser/l6-pg2/pg.log -w start </dev/null >/home/builduser/l6-pg2/pgctl.out 2>&1; echo "pg_ctl rc=$?"; tail -2 /home/builduser/l6-pg2/pgctl.out
ss -ltn | grep 127.0.0.2:5432
echo "max_connections=$(psql -h 127.0.0.2 -d postgres -Atc 'show max_connections')"
Q="select datname from pg_database where datname ~ '^sample_project_test_l' and datname not in (select datname from pg_stat_activity where datname is not null)"
echo "before: $(psql -h 127.0.0.2 -d postgres -Atc 'select datname from pg_database order by 1' | tr '\n' ' ')"
for db in $(psql -h 127.0.0.2 -d postgres -Atc "$Q"); do psql -h 127.0.0.2 -d postgres -qc "DROP DATABASE \"$db\"" && echo "dropped $db"; done
echo "after: $(psql -h 127.0.0.2 -d postgres -Atc 'select datname from pg_database order by 1' | tr '\n' ' ')"

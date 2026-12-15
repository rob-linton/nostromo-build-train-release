# L5 self-skip census probe: read-only. Prints KEY=yes|no lines.
y(){ if ( eval "$2" ) >/dev/null 2>&1; then echo "$1=yes"; else echo "$1=no"; fi; }
echo "HOST=$(hostname) USER=$(id -un) UID=$(id -u) ARCH=$(uname -m) GROUPS=$(id -G | wc -w)"
A=$(uname -m)-linux-gnu
y softhsm2_so 'for p in /usr/lib/softhsm/libsofthsm2.so /usr/lib/$A/softhsm/libsofthsm2.so /usr/lib64/softhsm/libsofthsm2.so /usr/local/lib/softhsm/libsofthsm2.so /var/tmp/softhsm2-$(id -u)/libsofthsm2.so; do [ -e "$p" ] && exit 0; done; exit 1'
echo "softhsm2_env=${SAMPLECI_TEST_SOFTHSM2_MODULE:+set}"
y libcrypto3 "[ -e /usr/lib/$A/libcrypto.so.3 ]"
y libz1 "[ -e /usr/lib/$A/libz.so.1 ] || [ -e /lib/$A/libz.so.1 ]"
for c in openssl redis-server redis-cli mkfifo luajit tcpdump tesseract pdftocairo pg_dump losetup docker ollama unshare; do y "cmd_$c" "command -v $c"; done
y pg_server_bin 'command -v initdb && command -v pg_ctl || ls /usr/lib/postgresql/*/bin/initdb'
y pg_server_libssl 'for b in /usr/lib/postgresql/*/bin/postgres $(command -v postgres); do ldd "$b" 2>/dev/null | grep -q libssl && exit 0; done; exit 1'
y docker_usable 'timeout 5 docker info'
y ollama_11434 'timeout 3 curl -sf http://127.0.0.1:11434/api/tags'
y loop_control '[ -e /dev/loop-control ]'
y storaged_bin '[ -x "${SAMPLECI_STORAGED_BIN:-/usr/local/bin/sampleci-storaged}" ]'
y daemon_user 'getent passwd daemon'
y daemon_group 'getent group daemon'
y avx2 'grep -qw avx2 /proc/cpuinfo'
y userns_root 'timeout 3 unshare -r true'
y rung1_keytab 'ls ~/sample_project/test/ad/rung1/out/samplecinas.keytab'
y en_US_utf8 'locale -a | grep -qi "en_US.utf-\?8"'
for v in SAMPLECI_EMBED_URL SAMPLECI_CTL_PG_TEST_URL SAMPLECI_STORAGED_BIN SAMPLECI_TEST_REQUIRE_PREREQS DATABASE_URL; do echo "env_$v=${!v:+set}"; done

set -u; D=/home/builduser/opt/cloud-cli-aws2.31.35-az2.90.0; T=$(mktemp -d); export HOME=$T AZURE_CONFIG_DIR=$T/az
echo "id=$(id -un) aws=$($D/bin/aws --version 2>&1 | cut -c1-60)"
if unshare -rn true 2>/dev/null; then echo "NETNS: only loopback"; unshare -rn bash -c "ip link set lo up 2>/dev/null; ip -br addr; timeout 60 $D/bin/az version" ; echo "az rc=$?"; else echo NETNS-NOT-ALLOWED; fi
timeout 80 strace -f -e trace=connect,sendto -o $T/tr $D/bin/az version >/dev/null 2>&1; echo "strace az rc=$?"
echo "connects outside this machine: $(grep -E 'sa_family=AF_INET' $T/tr | grep -vE '127\.0\.0\.1|"::1"' | wc -l) of $(grep -c 'sa_family=AF_INET' $T/tr)"; grep -E 'sa_family=AF_INET' $T/tr | grep -oE 'sin6?_port=htons\([0-9]+\).*' | cut -c1-90 | sort | uniq -c | head -8
ls -a $T | tr '\n' ' '; rm -rf "${T:?}"

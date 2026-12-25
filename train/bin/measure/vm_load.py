#!/usr/bin/env python3
"""vm_load.py [hours]: how loaded the lane machines are. Read-only: ssh, sar, /proc and df.

The Captain, 25 Dec 2026: "measure the cpu load on the remote servers as well and find out the sizing on the remote server VM's".
One line a machine: processors, memory (used), CPU busy as the average and the busiest 10 minutes of the window (default 1 h), steal (time taken
by the physical server), average and highest load, processors' share of tasks waiting (PSI some, last 5 min), free disk. A machine that does not
answer is NOT READ, never idle. The physical servers have 6 cores / 12 threads and about 62 GiB: a VM cannot usefully be larger than 12 / 57,344 MB.
"""
import base64
import os
import subprocess
import sys

HOSTS = [("node_c", None), ("node_a", "192.0.2.43"), ("node_b", "192.0.2.138")]
PROBE = r"""
s=$(date -d "@$(( $(date +%s) - $1 * 3600 ))" +%H:%M:%S); [ "$s" \> "$(date +%H:%M:%S)" ] && s=00:00:01
echo "cpus $(nproc) $(awk '/MemTotal/{t=$2}/MemAvailable/{a=$2}END{printf "%.0f %.0f",t/1048576,(t-a)/1048576}' /proc/meminfo)"
LC_ALL=C sar -u -s $s 2>/dev/null | awk '$2=="all"&&!/Average/{b=100-$NF-$(NF-2);n++;t+=b;st+=$(NF-1);if(b>m)m=b}END{if(n)printf "busy %.0f %.0f %.1f\n",t/n,m,st/n}'
LC_ALL=C sar -q -s $s 2>/dev/null | awk '/^[0-9]/&&$2~/^[0-9]+$/{n++;t+=$4;if($4>m)m=$4}END{if(n)printf "load %.1f %.1f\n",t/n,m}'
awk '/some/{split($4,a,"=");print "psi",a[2]}' /proc/pressure/cpu
df -BG --output=avail,pcent / | tail -1 | tr -d 'G%' | sed 's/^/disk /'
"""


def parse(text):
    return {w[0]: w[1:] for w in (l.split() for l in text.splitlines()) if w}


def line(name, ip, d):
    head = "%-6s %-10s" % (name, ip or "local")
    if "cpus" not in d:
        return head + " NOT READ"
    c, b, l = d["cpus"], d.get("busy", ["?"] * 3), d.get("load", ["?"] * 2)
    return head + " %s cpus, %s GB (%s used) | busy %s%% (peak %s%%) steal %s%% | load %s (max %s) | waiting %s%% | disk %s GB free, %s%% used" % (
        c[0], c[1], c[2], b[0], b[1], b[2], l[0], l[1], d.get("psi", ["?"])[0], *(d.get("disk") or ["?", "?"]))


def read(ip, hours):
    cmd = "echo %s | base64 -d | bash -s %d" % (base64.b64encode(PROBE.encode()).decode(), hours)
    argv = ["bash", "-c", cmd] if ip is None else [
        "ssh", "-n", "-i", os.path.expanduser("~/.review-disabled/identity-unavailable"), "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes",
        "-o", "ConnectTimeout=8", "developer@" + ip, cmd]
    try:
        return parse(subprocess.run(argv, capture_output=True, text=True, timeout=45).stdout)
    except subprocess.TimeoutExpired:
        return {}


def main():
    hours = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    print("VM-LOAD, last %d h" % hours)
    for name, ip in HOSTS:
        print(line(name, ip, read(ip, hours)))


if __name__ == "__main__":
    main()

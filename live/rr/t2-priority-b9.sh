#!/bin/bash
# t2-priority-b9.sh [--go]: put B9's members first in the train2 priority file, in L1's oracle order, one PR per line.
# Backup first; python rewrite; verify with the daemon's own read_priority (PRIORITY_LINE_RE) on the result.
set -uo pipefail
GO=0; [ "${1:-}" = --go ] && GO=1
export SSH_AUTH_SOCK=/nonexistent/review/disabled-agent
S="ssh -o UserKnownHostsFile=/var/tmp/poc-l6-daemon-aws/known-hosts.pin -o BatchMode=yes contact-29366a@example.invalid"
ORDER="14833 14794 14835 14836 14837"
PY='import re,sys,os
p="/var/tmp/build-train/train2-daemon/priority.txt"; go=sys.argv[1]=="1"; order=sys.argv[2].split()
old=open(p).read()
head="# B9 (L6 29 Nov, XO GO observer 17:14): union order = L1 oracle\n"+"".join(n+"\n" for n in order)
rest="".join(l for l in old.splitlines(True) if l.strip() not in order and not l.startswith("# B9 (L6 29 Nov"))
new=head+rest
RE=re.compile(r"^#?(\d+)$")  # daemon PRIORITY_LINE_RE form (one PR per line)
def rp(t):
  out=[]
  for ln in t.splitlines():
    m=RE.match(ln.strip())
    if m and int(m.group(1)) not in out: out.append(int(m.group(1)))
  return out
print("BEFORE first 6:", rp(old)[:6]); print("AFTER  first 6:", rp(new)[:6])
assert rp(new)[:5]==[int(x) for x in order], "order check failed"
if go:
  import shutil,time; b=p+".bak-"+time.strftime("%Y%m%dT%H%M%SZ",time.gmtime())+"-l6-b9"; shutil.copy2(p,b); print("BACKUP",b)
  open(p+".tmp","w").write(new); os.replace(p+".tmp",p); print("WRITTEN"); print("READBACK first 5:", rp(open(p).read())[:5])'
timeout 60 $S "python3 -c '$PY' $GO '$ORDER'" </dev/null

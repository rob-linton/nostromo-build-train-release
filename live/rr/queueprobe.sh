#!/bin/bash
# L6 1 Dec: read-only queue probe on both interims: per host holders, waiters, oldest WAITING since_utc, plus per-slot counts.
set -u; K=/var/tmp/build-train/ec2/known_hosts-interim; D=$(mktemp -d /dev/shm/l6k.XXXX); chmod 700 $D; trap 'find "$D" -type f -exec shred -u {} +; rmdir "$D"' EXIT
{ SSH_AUTH_SOCK=/nonexistent/review/disabled-agent ssh-add -L > $D/k 2>/dev/null && export SSH_AUTH_SOCK=/nonexistent/review/disabled-agent; } || python3 /nonexistent/review/credential-helper-disabled get /example/disabled --out $D/k >/dev/null; chmod 600 $D/k
for ip in 198.51.100.66 198.51.100.142; do
ssh -i $D/k -o UserKnownHostsFile=$K -o StrictHostKeyChecking=yes -o BatchMode=yes builder@$ip 'python3 - <<"PY"
import glob,json,re,datetime,os
now=datetime.datetime.now(datetime.timezone.utc); h=w=0; oldest=None; per=[]
for f in sorted(glob.glob("/home/builduser/locks/BUILD-VM-IN-USE-*.lock")):
    s=os.path.basename(f)[16:-5].lower(); hh=ww=0
    for ln in open(f, errors="ignore"):
        m=re.match(r"(HOLDER|WAITING)\s+(\{.*\})",ln.strip())
        if not m: continue
        try: j=json.loads(m.group(2))
        except Exception: continue
        if m.group(1)=="HOLDER": hh+=1
        else:
            ww+=1; t=datetime.datetime.fromisoformat(j.get("since_utc","").replace("Z","+00:00")) if j.get("since_utc") else None
            if t and (oldest is None or t<oldest[0]): oldest=(t,s,j.get("purpose","")[:60])
    h+=hh; w+=ww; per.append(f"{s}:{hh}/{ww}")
o=f"{int((now-oldest[0]).total_seconds()//60)}min slot={oldest[1]} {oldest[2]}" if oldest else "none"
print(f"{os.uname().nodename} holders={h} waiting={w} oldest_wait={o}"); print("  "+" ".join(per))
PY'
done

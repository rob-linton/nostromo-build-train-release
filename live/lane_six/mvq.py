#!/usr/bin/env python3
# L6 24 Dec: mvq.py <old tag> <new slot>: a row that is only QUEUED behind a busy slot is stopped by exact tag and re-run with a new stem (old stem + m) on the free slot, from its own launch record.
import json,sys,shlex,subprocess
RR='/var/tmp/example-lane/rr'; tag,slot=sys.argv[1:3]; d=json.load(open(f'{RR}/launch/{tag}.json')); a=shlex.split(d['args']); st=a[0]+'m'
t=subprocess.run(['bash','/tmp/lane_six/rlog.sh',f'tail -n 1 {tag}.log | cut -c1-14'],capture_output=True,text=True).stdout.strip()
if t!='QUEUE HOLDER {': print('NOT-QUEUED',tag,t); sys.exit(1)
r=subprocess.run(['bash','reap-pgid.sh','worker_b',tag,'moved-to-free-slot-'+slot],cwd=RR,capture_output=True,text=True,env={**__import__('os').environ,'REAP_GRACE_S':'5'}); print(r.stdout.strip().splitlines()[-1][:90])
e={**__import__('os').environ,'L6_SLOT':slot,'SLOTPICK_DB':'1','L6_ENV_U':'1','SLOTPICK_CRIT':'1'}
p=subprocess.run(['timeout','200','bash',d['script'],st,*a[1:]],capture_output=True,text=True,env=e,cwd=RR); print(st,slot,(p.stdout+p.stderr).strip().splitlines()[-1][:120])

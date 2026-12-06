# fu-tunnel.sh up|down : localhost:13300 -> worker_a 127.0.0.1:3300 (host pinned, key from SSM in a private agent)
set -uo pipefail; umask 077; S=/var/tmp/developer/l9-tb/agent.sock; P=/var/tmp/developer/l9-tb/tunnel.pid; D=/var/tmp/lane-fleet/worker_a
if [ "$1" = down ]; then [ -s $P ] && kill "$(cat $P)"; SSH_AUTH_SOCK=$S ssh-agent -k >/dev/null 2>&1; pkill -f "ssh-agent -a $S" 2>/dev/null; rm -f $S $P; echo down; exit 0; fi
[ -S $S ] || ssh-agent -a $S >/dev/null
export SSH_AUTH_SOCK=$S
ssh-add -l >/dev/null 2>&1 || python3 -I $/nonexistent/review/credential-helper-disabled get /example/disabled --out - 2>/dev/null | ssh-add -q -
ssh -f -N -o ExitOnForwardFailure=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile=$D/known_hosts -o BatchMode=yes -o ServerAliveInterval=30 -L 127.0.0.1:13301:127.0.0.1:3301 builder@$(cat $D/ip)
pgrep -f "^ssh -f -N .*13301:127.0.0.1:3301" | head -1 > $P; echo "tunnel pid $(cat $P)"

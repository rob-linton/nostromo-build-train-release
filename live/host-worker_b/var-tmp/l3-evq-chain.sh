#!/usr/bin/env bash
# L3 24 Dec: the XO's eval queue, one at a time on worker_b. Each line: <pr> <sha40> <port>. Output per run: /var/tmp/l3-eval-q<pr>.out
set -u
while read -r p s port; do
  [ -n "$p" ] || continue
  echo "QUEUE START pr$p $s $(date -u +%FT%TZ)"
  bash /var/tmp/l3-evq-go.sh "$p" "$s" "$port" > /var/tmp/l3-eval-q$p.out 2>&1
  echo "QUEUE DONE pr$p $(tail -1 /var/tmp/l3-eval-q$p.out) $(date -u +%FT%TZ)"
done < /var/tmp/l3-evq.list
echo "QUEUE END $(date -u +%FT%TZ)"

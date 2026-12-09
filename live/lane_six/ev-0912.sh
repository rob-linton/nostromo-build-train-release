# ev-0912.sh: exit on the first event: a new line in postcut-rows-1601/1604/1605/1606/1589 .out, or an arm unit ending. Read-only.
f="$(ls /tmp/lane_six/postcut-rows-16[01][0-9].out | tr "\n" " ")"
n0=$(cat $f 2>/dev/null | wc -l)
for i in $(seq 1 50); do
  n=$(cat $f 2>/dev/null | wc -l)
  [ "$n" -gt "$n0" ] && { date -u +%TZ; for x in $f; do echo "== $x"; tail -n 4 $x | cut -c1-260; done; exit 0; }
  for u in l6-aa-16146-53a48500 l6-aa-16140-c766ed1a l6-garm3-15991-6ced7f33 l6-aa-16147-9f4755fc l6-aa-16148-bb96988e; do
    systemctl --user is-active -q $u || { date -u +%TZ; echo "ARM-END $u"; exit 0; }; done
  sleep 30
done; date -u +%TZ; echo TIMEOUT

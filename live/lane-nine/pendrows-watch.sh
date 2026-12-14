#!/bin/bash
# L9 14 Dec: exit when any awaited row ends (DETACHED-END on worker_b) or a new row for the watched PRs ends.
pat='^([a-z0-9]*16698-78021147|[a-z0-9]*16661-afb5181b|[a-z0-9]*16735-347719d5|[a-z0-9]*-44357077|[a-z0-9]*-f5dab4c2|[a-z0-9]*-5e1b56c1|[a-z0-9]*-9e847521|[a-z0-9]*-3e64603b|[a-z0-9]*16723-1cd0ccce|[a-z0-9]*16579-08643fe6|[a-z0-9]*16661-4ba9e5a6|[a-z0-9]*16612-4e645e7b|[a-z0-9]*16627-1a30a984|[a-z0-9]*16447-6a2f7ad4|[a-z0-9]*16735-cba2c1d8|[a-z0-9]*16736-97c9a9e0|[a-z0-9]*16668-92292a7b|[a-z0-9]*16579-26a28a15|l5wnx16726|l6one16726-8dd31d8c|[a-z0-9]*16726-8dd31d8c|[a-z0-9]*16668-38067db6|[a-z0-9]*16653-c71ed74e|[a-z0-9]*16604-944a6899|l6one14961-af051863|l2iw[a-z]*16723|l5pr[a-z]|l5pg[a-z]|l12sb16719|l6one16728|l4card16664|l1bnxc16707|l5wc[a-z]|l7dcga|kmipb16718|l10k[sg]16727|l12sb16719|kmip16718|l7tha16680|l1botd16713|cover16713one-1bb59a25|l5wc[a-z]16726|l5wcb|l1bota16713|l5fkc|l5fknc|l1g16717|l1d16717|l1bnxb16707|l6one16707|l2nx16687|kmip16709|l7slmg16652|l4smoa14961|l3cf16715|l3cfr|l11hsm16710|l7thj16680|l3zlx?16683|l2s102m|[a-z0-9]*16447-64081bd8|l6one16711-b5d8ba18|l6cel16447|l6sdp|l6yg16447|l6arl|l6ctub|l6one16660-d260d191|l[0-9a-z]*16686-2d500b20|l[0-9][a-z]*16711|l[0-9][a-z]*16652-7ae70dd4|l4smo14961|l4ssrd|l2tw[a-z]16687-13a2e284|l6one16687-13a2e284|l5mog16708|l5mor|l4dtq16039|l4dtr16039|l4dtpg16039-02fbf1e1|l6one16039-02fbf1e1|cover16039one-02fbf1e1|l6yh16447|l6yc16447|l6yf16447|l5lrg|l6ya16447|l6yb16447|l7th[a-z]16680-f436b435|l7thi16680|l7thd16680|l6sui16674|gated86679ag|l3fmt16679|gated86660ar|l4card16664|l1bid|l6w1t)'
echo "start $(date -u +%TZ)"
seen=""; first=1
while :; do
  ended=$(timeout 90 bash /var/tmp/lane-fleet/bh.sh worker_b run "cd ~/review_lane/detached && for f in \$(ls | grep -E '$pat' | grep '\.log\$'); do grep -q '^DETACHED-END' \$f && echo \$f; done" 2>/dev/null </dev/null | sort | tr '\n' ' ')
  if [ "$first" = 1 ]; then seen="$ended"; first=0; echo "already-ended: $ended"; fi
  [ "$ended" != "$seen" ] && { echo "$(date -u +%TZ) NEW-ENDED: $(comm -13 <(echo $seen | tr ' ' '\n' | sort) <(echo $ended | tr ' ' '\n' | sort) | tr '\n' ' ')"; exit 0; }
  sleep 120
done

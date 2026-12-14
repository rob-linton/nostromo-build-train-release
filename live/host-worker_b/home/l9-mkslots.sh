for x in 5 6 7; do
  [ -e ~/review_lane-$x ] && continue
  ionice -c2 -n7 nice -n 10 cp -a ~/review_lane-2 ~/review_lane-$x.tmp && mv ~/review_lane-$x.tmp ~/review_lane-$x && touch ~/locks/BUILD-VM-IN-USE-$x.lock && echo "slot $x ready $(date -u +%T)"
done

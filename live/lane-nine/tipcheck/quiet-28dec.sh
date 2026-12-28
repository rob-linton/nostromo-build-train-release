#!/bin/bash
# L9 28 Dec (XO 16:44): two sittings and a night play run on 192.0.2.43 from 20:00 to 24:00. No new pass of main's check begins between
# 18:25 and 00:00 (a pass takes up to 95 min). Only the timer is stopped and started; a pass that runs is never touched.
# UNDO by hand: systemctl --user start l9-tc2-node_a.timer
L=/var/tmp/lane-nine/tipcheck/loop-node_a.log; U=l9-tc2-node_a.timer; t(){ date -u +%H:%M:%SZ; }
case ${1:-} in
  stop)  systemctl --user stop "$U"; r=$?; echo "$(t) node_a main QUIET: no new pass until 00:00 AEDT (XO, 28 Dec); timer $(systemctl --user is-active "$U") rc=$r" >> "$L" ;;
  start) systemctl --user start "$U"; r=$?; systemctl --user start --no-block l9-tc2-node_a.service; echo "$(t) node_a main QUIET over: timer $(systemctl --user is-active "$U") rc=$r" >> "$L" ;;
  *) exit 2 ;;
esac

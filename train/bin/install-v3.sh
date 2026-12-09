#!/bin/bash
# install-v3.sh: install build train v3's own systemd USER units (docs/PLAN.md WP4). It touches exactly the unit
# files named below and no other unit: lane 6's train-* loop units and every l6-*/l9-* unit are left alone.
#
#   install-v3.sh                  copy the unit files to ~/.config/systemd/user and daemon-reload; starts nothing
#   install-v3.sh --enable <name>  the same, then enable and start ONE of: train-evlog train-watchdog train-reaper train-sched-guard
#                                  train-charge-watch train-floor-watch train-caphead-watch train-next-watch (the rule watches, 8 Dec 2026)
#                                  train-drift (train-drift enables its timer, which runs the service every 10 min)
#                                  train-load-sampler (the load sampler the charge watch reads, 9 Dec 2026)
#                                  train-live-page, train-live-serve (the build servers' page and its one-file web server, 9 Dec 2026)
#   install-v3.sh --status         is-active / is-enabled for each, and whether the installed file matches the repo
#
# Undo one: systemctl --user disable --now <unit>. Tests: TRAIN_V3_UNIT_DIR and TRAIN_V3_SYSTEMCTL replace the target
# folder and the systemctl command.
set -euo pipefail
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
SRC=$REPO/train/units
DST=${TRAIN_V3_UNIT_DIR:-$HOME/.config/systemd/user}
read -r -a SC <<< "${TRAIN_V3_SYSTEMCTL:-systemctl --user}"
FILES=(train-evlog.service train-watchdog.service train-reaper.service train-drift.service train-drift.timer train-sched-guard.service
       train-charge-watch.service train-floor-watch.service train-caphead-watch.service train-next-watch.service
       train-load-sampler.service train-live-page.service train-live-serve.service)
NAMES=(train-evlog train-watchdog train-reaper train-drift train-sched-guard train-charge-watch train-floor-watch train-caphead-watch train-next-watch
       train-load-sampler train-live-page train-live-serve)

unit_of() {   # the unit that is enabled for a name: the drift recorder is driven by its timer
  case $1 in train-drift) echo train-drift.timer;; *) echo "$1.service";; esac
}
is_transient() {   # started by hand with systemd-run under the same name: that copy outranks the installed file
  [ "$("${SC[@]}" show "$1" -p Transient --value 2>/dev/null || true)" = yes ]
}
copy_units() {
  local f
  for f in "${FILES[@]}"; do [ -f "$SRC/$f" ] || { echo "INSTALL-V3 missing $SRC/$f: nothing copied" >&2; exit 2; }; done
  mkdir -p "$DST"
  for f in "${FILES[@]}"; do
    if cmp -s "$SRC/$f" "$DST/$f"; then echo "same      $f"; else install -m 0644 "$SRC/$f" "$DST/$f"; echo "installed $f"; fi
  done
  "${SC[@]}" daemon-reload
}
status() {
  local n u f
  for n in "${NAMES[@]}"; do
    u=$(unit_of "$n")
    printf '%-22s active=%-10s enabled=%s%s\n' "$u" "$("${SC[@]}" is-active "$u" 2>/dev/null || true)" \
      "$("${SC[@]}" is-enabled "$u" 2>/dev/null || true)" \
      "$(is_transient "$u" && echo '  (TRANSIENT copy from systemd-run, not the installed file)' || true)"
  done
  for f in "${FILES[@]}"; do
    if [ ! -e "$DST/$f" ]; then echo "file $f: not installed"
    elif cmp -s "$SRC/$f" "$DST/$f"; then echo "file $f: installed, same as the repo"
    else echo "file $f: installed, DIFFERS from the repo (run install-v3.sh to update it)"; fi
  done
  echo "linger (units start at boot without a login): $(loginctl show-user "$(id -un)" -p Linger --value 2>/dev/null || echo unknown)"
}

case ${1:-} in
  '') copy_units; echo "INSTALL-V3 units copied; nothing enabled or started (use --enable <name>)";;
  --status) status;;
  --enable)
    name=${2:-}; ok=0
    for n in "${NAMES[@]}"; do [ "$n" = "$name" ] && ok=1; done
    [ $ok = 1 ] || { echo "INSTALL-V3 refuse: '--enable $name' is not one of: ${NAMES[*]}" >&2; exit 2; }
    [ $# -eq 2 ] || { echo "INSTALL-V3 refuse: --enable takes exactly one name" >&2; exit 2; }
    u=$(unit_of "$name")
    # enabling beside a transient copy would leave the hand-started one running and the installed file unused
    if is_transient "$u"; then
      echo "INSTALL-V3 refuse: $u is running as a transient unit (systemd-run). Stop that copy first" \
           "(systemctl --user stop $u), then run this again. Nothing was copied or enabled." >&2; exit 3
    fi
    copy_units
    "${SC[@]}" enable --now "$u"
    echo "INSTALL-V3 $u: active=$("${SC[@]}" is-active "$u" 2>/dev/null || true) enabled=$("${SC[@]}" is-enabled "$u" 2>/dev/null || true)";;
  *) sed -n '2,12p' "${BASH_SOURCE[0]}" >&2; exit 2;;
esac

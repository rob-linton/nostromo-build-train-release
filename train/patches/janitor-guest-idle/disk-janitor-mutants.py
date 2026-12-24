#!/usr/bin/env python3
"""disk-janitor-mutants.py: plant one fault at a time in a copy of the disk janitor (its plan, its host scripts, its unit
files) and require train/tests/test_disk_janitor.py to FAIL on each. A fault the tests do not catch is a check that
cannot fail. Works on a copy of the files in a temp folder; nothing live and nothing in the checkout is changed.

Where the janitor has two layers for one rule (a kept-* worktree is refused by the never pattern AND by the row-name
rule; a busy lock is refused by the first read AND the second), a fault in one layer alone is rightly harmless, so each
fault here is planted in a layer that stands alone, or in both.

Run: python3 train/tests/disk-janitor-mutants.py [name ...]     (exit 1 when a fault survives or the control fails)"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
SRC, TIMER, TEST = "train/bin/disk_janitor.py", "train/units/train-disk-janitor.timer", "train/tests/test_disk_janitor.py"
SERVICE = "train/units/train-disk-janitor.service"
FILES = (SRC, TIMER, SERVICE, TEST, "train/lib/trainlib.py", "docs/DISK-JANITOR.md")
PLAN, HOSTT = ["t_never_a_live_slot"], ["t_host_checks_again_before_acting"]

# name: (file, [(text as it is, text with the fault)], the tests that must fail)
M = {
    # ---- the plan's liveness (principle 1)
    "plan-ignores-the-slot-lock": (SRC, [('    if slot.get("lock1") != "idle" or slot.get("lock2") != "idle":\n        return False, ev, "the slot lock reads',
                                          '    if False:\n        return False, ev, "the slot lock reads')], PLAN),
    "plan-reads-the-lock-once": (SRC, [('    if slot.get("lock1") != "idle" or slot.get("lock2") != "idle":', '    if slot.get("lock1") != "idle":')], PLAN),
    "plan-ignores-processes": (SRC, [('    if slot.get("nproc") != 0:\n        return False, ev, "%s process(es) name the slot folder"',
                                      '    if False:\n        return False, ev, "%s process(es) name the slot folder"')], PLAN),
    "plan-ignores-queued-rows": (SRC, [('    if rows:\n        return False, ev, "row %s is %s on this slot"', '    if False:\n        return False, ev, "row %s is %s on this slot"')], PLAN),
    "plan-trusts-an-unread-store": (SRC, [('    if not references.get("rows_ok"):\n        return False, ev,', '    if False:\n        return False, ev,')], PLAN),
    "plan-ignores-recent-picks": (SRC, [('    if picked is not None:\n        return False, ev,', '    if False:\n        return False, ev,')], PLAN),
    "plan-acts-on-a-broken-inventory": (SRC, [('    if not inventory.get("complete") or not inventory.get("host"):', '    if not inventory.get("host"):')], PLAN),
    # ---- the host's own liveness check, just before it acts
    "host-ignores-processes": (SRC, [('  if [ "$NHIT" != 0 ]; then WHY="$NHIT process(es) name the slot folder"', '  if false; then WHY="$NHIT process(es) name the slot folder"')], HOSTT),
    "host-ignores-the-slot-lock": (SRC, [('  if [ "$LS" != idle ]; then jstr "$LL"; WHY="the slot lock is', '  if false; then jstr "$LL"; WHY="the slot lock is'),
                                          ('  if [ "$LS" != idle ]; then jstr "$LL"; WHY="the slot lock turned', '  if false; then jstr "$LL"; WHY="the slot lock turned')], HOSTT),
    "host-does-not-read-cargo-target-dir": (SRC, [("grep -azH '^CARGO_TARGET_DIR='", "grep -azH '^NO_SUCH_VARIABLE='")], ["t_host_inventory_reads_the_tree", "t_host_checks_again_before_acting"]),
    "host-does-not-read-command-lines": (SRC, [('    case "$c" in *"$ROOT/"*|*"$OFFDIR/"*) padd "$pid" cmd "$c";; esac', '    :')], ["t_host_inventory_reads_the_tree", "t_host_checks_again_before_acting"]),
    "host-does-not-read-cwds": (SRC, [('    case "$w/" in "$ROOT"/*) [ -n "${seen[c$w]:-}" ] || { seen[c$w]=1; padd "$pid" cwd "$w"; };; esac', '    :')], ["t_host_inventory_reads_the_tree", "t_host_checks_again_before_acting"]),
    "host-ignores-the-build-lock": (SRC, [('    { if flock -n 9; then rename_aside "$p" "$aside"; rc=$?; else rc=75; fi; } 9<"$bl"', '    rename_aside "$p" "$aside"; rc=$?')], HOSTT),
    "host-removes-any-worktree-name": (SRC, [('  [[ "$n" =~ $ROWWT_RE ]] || { refuse "not a row worktree name', '  [[ "$n" =~ $NAME_RE ]] || { refuse "not a row worktree name')], HOSTT),
    "host-family-ignores-processes": (SRC, [('  if [ "$NHIT" != 0 ]; then WHY="$NHIT process(es) name it"; EV=', '  if false; then WHY="$NHIT process(es) name it"; EV=')], HOSTT),
    "host-family-ignores-file-activity": (SRC, [('  if [ -z "$NEWEST" ] || [ $((NOW - NEWEST)) -lt "$STALE_S" ]; then', '  if false; then')], HOSTT),
    "host-family-ignores-the-never-list": (SRC, [('  [[ " $NEVER_TOP " == *" $n "* ]] && { refuse "on the never list"; return; }', '  :')], HOSTT),
    "host-ignores-the-restore-line": (SRC, [('  [ $((FREE * 100)) -lt $((TOTAL * RESTORE_FREE_PCT)) ] || { WHY="free space is back at the restore line', '  true || { WHY="free space is back at the restore line')], HOSTT),
    "host-ignores-the-load-ceiling": (SRC, [('load_ok() { load_now; [ "${LOAD1%.*}" -lt "$LOADMAX" ]; }', 'load_ok() { load_now; true; }')], ["t_host_inventory_reads_the_tree", "t_host_checks_again_before_acting"]),
    # ---- principle 2
    "worktree-by-rm-not-git": (SRC, [('left for a hand look"; return; }\n  out=$(timeout "$2" "${IDLE[@]}" git --git-dir="$common" worktree remove --force "$p" 2>&1 </dev/null); rc=$?',
                                      'left for a hand look"; return; }\n  out=$(rm -rf -- "$p" 2>&1 </dev/null); rc=$?')], ["t_apply_both_halves"]),
    "one-prune-a-removal-not-one-a-pass": (SRC, [("  PRUNE[$common]=1\n", '  timeout 60 git --git-dir="$common" worktree prune >/dev/null 2>&1 </dev/null; PRUNE[$common]=1\n')], ["t_apply_both_halves"]),
    "a-folder-git-does-not-know-is-rm": (SRC, [('  case "$GD" in */worktrees/*) ;; *) RESULT=failed; WHY="no .git file naming a parent clone: git does not know it as a worktree, so it is left for a hand look"; return;; esac',
                                                '  case "$GD" in */worktrees/*) ;; *) rm -rf -- "$p"; RESULT=removed; return;; esac')], HOSTT),
    "plan-plans-a-folder-git-does-not-know": (SRC, [('            if not why and "/worktrees/" not in (w.get("gitdir") or ""):', '            if False:')], ["t_worktrees", "t_apply_both_halves"]),
    # ---- a guest folder goes only after a day without a write (25 Dec 2026)
    "guest-age-not-asked-in-the-plan": (SRC, [('if not why and guest and now - last_used(t) < config["guest_idle_h"] * 3600:', 'if False:')], ["t_guest_target_only_after_a_day_without_a_write", "t_guest_target_is_dated_again_on_the_host"]),
    "guest-unread-time-counts-as-old": (SRC, [('                if not why and guest and last_used(t) is None:\n                    why = "its last write could not be read"\n                if not why and guest and now - last_used(t) <', '                if not why and guest and now - (last_used(t) or 0) <')], ["t_guest_target_only_after_a_day_without_a_write", "t_guest_target_is_dated_again_on_the_host"]),
    "guest-not-dated-again-on-the-host": (SRC, [('[ "$n" = remote-target-guest ] && [ "$GUEST_IDLE_S" -gt 0 ]', 'false')], ["t_guest_target_only_after_a_day_without_a_write", "t_guest_target_is_dated_again_on_the_host"]),
    "guest-deps-folder-not-read": (SRC, [(' "$1"/*/deps 2>/dev/null)', ' 2>/dev/null)')], ["t_guest_target_only_after_a_day_without_a_write", "t_guest_target_is_dated_again_on_the_host"]),
    "guest-hours-read-as-minutes": (SRC, [('config["guest_idle_h"] * 3600:', 'config["guest_idle_h"] * 60:')], ["t_guest_target_only_after_a_day_without_a_write", "t_guest_target_is_dated_again_on_the_host"]),
    "guest-does-not-go-first": (SRC, [('(0 if guest else 1, slot_last_used', '(1, slot_last_used')], ["t_guest_target_only_after_a_day_without_a_write", "t_guest_target_is_dated_again_on_the_host"]),
    # ---- principle 3: the one budget
    "budget-most-recently-used-first": (SRC, [("        for _, slot_used, used, _, _, t, ev in sorted(cands, key=lambda c: c[:5]):", "        for _, slot_used, used, _, _, t, ev in sorted(cands, key=lambda c: c[:5], reverse=True):")], ["t_budget_order_and_restore_line"]),
    "budget-by-the-target-alone-not-the-slot": (SRC, [("                    cands.append((0 if guest else 1, slot_last_used(s) or now, last_used(t) or now,", "                    cands.append((0 if guest else 1, last_used(t) or now, last_used(t) or now,")], ["t_budget_longest_idle_slot_first"]),
    "slot-last-use-ignores-its-lock-and-built-marks": (SRC, [('    v = max([int(slot.get("lock_mtime") or 0), int(slot.get("built") or 0)] + ', "    v = max([0] + ")], ["t_budget_longest_idle_slot_first"]),
    "budget-stops-at-the-floor": (SRC, [("            if projected >= restore:", "            if projected >= floor:")], ["t_budget_order_and_restore_line"]),
    "budget-cleans-under-50-percent-used": (SRC, [("    elif free >= lines[0]:", "    elif free >= lines[1]:")], ["t_budget_order_and_restore_line"]),
    "budget-in-fixed-gb-not-shares-of-the-disk": (SRC, [('    return tuple(total * (100 - cfg[k]) // 100 for k in ("start_used_pct", "restore_used_pct", "urgent_used_pct"))',
                                                         '    return (5000 * GB, 5500 * GB, 1500 * GB)')], ["t_budget_order_and_restore_line"]),
    "budget-starts-at-60-percent": (SRC, [('    "start_used_pct": 50,', '    "start_used_pct": 60,')], ["t_budget_order_and_restore_line"]),
    "budget-forgets-what-else-is-going": (SRC, [('        projected = free + sum(a["bytes"] or 0 for a in acts if a["act"])', "        projected = free")], ["t_budget_counts_everything_else_first"]),
    "budget-takes-busy-slots": (SRC, [('                if not why and not ok:\n                    why = "its slot is in use: " + whynot\n                if not why and t.get("bytes") is not None',
                                       '                if not why and t.get("bytes") is not None')], PLAN),
    # ---- principle 4: never touched
    "protect-file-ignored": (SRC, [("        if _protect_match(pat, path, root):", "        if False:")], ["t_protect_and_hold"]),
    "hold-files-ignored": (SRC, [("        if n in hold:", "        if False:")], ["t_protect_and_hold"]),
    "stale-family-removed-unasked": (SRC, [("        if allowed(f, config):", "        if True:")], ["t_stale_families"]),
    "family-by-age-alone-ignores-references": (SRC, [('        if not why and named(f["name"]):', "        if False:")], ["t_stale_families"]),
    "family-by-age-alone-ignores-processes": (SRC, [('        if not why and f.get("nproc") != 0:\n            why = "%s process(es) name it" % f.get("nproc")', '        if False:\n            why = ""')], ["t_stale_families"]),
    "worktree-of-any-age": (SRC, [("                if age <= limit:", "                if False:")], ["t_worktrees"]),
    "worktree-of-a-release-row": (SRC, [("            if not why and m.group(1)[:8] in rel_sha:", "            if False:")], ["t_worktrees"]),
    "leftovers-not-first": (SRC, [('    idle = {}\n    for name, s in inventory["slots"].items():', '    acts.reverse()\n    idle = {}\n    for name, s in inventory["slots"].items():'),
                                   ('    for r in sorted(inventory["reclaim"], key=lambda r: r["path"]):', '    for r in []:')], ["t_leftovers_first"]),
    "a-second-cleaner-is-not-noticed": (SRC, [("    if other:\n        rec[\"result\"] = \"error: another cleaner is running", "    if False:\n        rec[\"result\"] = \"error: another cleaner is running")], ["t_every_pass_leaves_its_mark"]),
    "dry-mode-acts": (SRC, [('    if mode == "dry":\n        if args and args.json:', '    if False:\n        if args and args.json:')], ["t_dry_writes_nothing"]),
    # ---- (A) back after a reboot, (B) the dead-man file
    "timer-not-persistent": (TIMER, [("Persistent=true\n", "")], ["t_units_come_back_after_a_reboot"]),
    "timer-not-wanted-by-timers-target": (TIMER, [("WantedBy=timers.target", "WantedBy=default.target")], ["t_units_come_back_after_a_reboot"]),
    "service-is-a-long-running-loop": (SERVICE, [("\nType=oneshot\n", "\nType=simple\n")], ["t_units_come_back_after_a_reboot"]),
    "service-runs-dry": (SERVICE, [("disk_janitor.py --apply\n", "disk_janitor.py --dry\n")], ["t_units_come_back_after_a_reboot"]),
    # ---- offload keys
    "offload-key-of-any-age": (SRC, [('        if not why and now - o["newest"] <= off_age:', "        if False:")], ["t_offload_keys"]),
    "offload-plan-ignores-processes": (SRC, [('        if not why and o.get("nproc") != 0:\n            why = "%s process(es) name the key', '        if False:\n            why = "%s process(es) name the key')], ["t_offload_keys"]),
    "offload-plan-ignores-the-run-lock": (SRC, [('        if not why and o.get("key") in locked:', "        if False:")], ["t_offload_keys"]),
    "offload-lock-not-taken-for-the-pass": (SRC, [("            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)\n            held[k] = fd", "            held[k] = fd")], ["t_offload_keys"]),
    "offload-waits-for-the-budget": (SRC, [("    # 2. dead offload keys: every pass the scope is on, whatever the free space, oldest first\n", "    # 2.\n    if isinstance(free, int) and budget_lines(host, config) and free >= budget_lines(host, config)[0]:\n        inventory = dict(inventory, offload=[])\n")], ["t_offload_keys"]),
    "offload-newest-first": (SRC, [('    for o in sorted(inventory.get("offload") or [], key=lambda o: (o.get("newest") or 0, o["path"])):', '    for o in sorted(inventory.get("offload") or [], key=lambda o: (-(o.get("newest") or 0), o["path"])):')], ["t_offload_keys"]),
    "offload-host-ignores-processes": (SRC, [('  if [ "$NHIT" != 0 ]; then WHY="$NHIT process(es) name the key"', '  if false; then WHY="$NHIT process(es) name the key"')], HOSTT),
    "offload-host-key-of-any-age": (SRC, [('  if [ -z "$KN" ] || [ $((NOW - KN)) -le "$OFF_AGE" ]; then', "  if false; then")], HOSTT),
    "offload-relative-names-not-seen": (SRC, [('    case "$c" in *"$ROOT/"*|*"$OFFDIR/"*) padd "$pid" cmd "$c";; esac', '    case "$c" in *"$ROOT/"*) padd "$pid" cmd "$c";; esac')], ["t_host_inventory_reads_the_tree", "t_host_checks_again_before_acting"]),
    "offload-wt-by-rm-not-git": (SRC, [('        out=$(timeout 120 "${IDLE[@]}" git --git-dir="$common" worktree remove --force "$p/wt" 2>&1 </dev/null); rc=$?',
                                         '        out=$(rm -rf -- "$p/wt" 2>&1 </dev/null); rc=$?')], ["t_apply_both_halves"]),
    "offload-ignores-names-in-scripts": (SRC, [('        if not why and named(o.get("key")):', "        if False:")], ["t_offload_keys"]),
    "offload-protect-prefix-ignored": (SRC, [('if "/" not in x and fnmatch.fnmatchcase(o.get("key") or "", x)), None)', 'if False), None)')], ["t_offload_keys"]),
    "offload-unnamed-without-the-grep": (SRC, [('            why = "the grep for references was not complete: no key is called unnamed"', "            why = None")], ["t_offload_keys"]),
    "lane-3-keys-unprotected-by-default": (SRC, [('    "offload_protect": "l3*",', '    "offload_protect": "",')], ["t_scopes"]),
    # ---- scopes
    "budget-scope-on-by-default": (SRC, [('    "scopes": "reclaim offload gatearm",', '    "scopes": "reclaim offload gatearm budget",')], ["t_scopes"]),
    "tmp-scope-on-by-default": (SRC, [('    "scopes": "reclaim offload gatearm",', '    "scopes": "reclaim offload gatearm tmp",')], ["t_scopes"]),
    "a-scope-that-is-off-still-plans": (SRC, [("        if scope not in on:                 # a scope that is off plans nothing; how much it would have planned is said", "        if False:")], ["t_scopes"]),
    "an-unknown-scope-word-is-skipped": (SRC, [("    if bad:\n        raise ValueError(\"not a scope:", "    if False:\n        raise ValueError(\"not a scope:")], ["t_scopes"]),
    "scopes-out-of-order": (SRC, [('SCOPES = ("reclaim", "offload", "gatearm", "worktrees", "owners", "budget", "tmp")', 'SCOPES = ("offload", "reclaim", "gatearm", "worktrees", "owners", "budget", "tmp")')], ["t_scopes"]),
    # ---- check-arm worktrees
    "gatearm-of-any-age": (SRC, [('        if not why and now - e["mtime"] <= ct_age:', "        if False:")], ["t_gatearm"]),
    "gatearm-plan-ignores-processes": (SRC, [('        if not why and e.get("nproc") != 0:\n            why = "%s process(es) have it as cwd, name it or hold a file open in it"', '        if False:\n            why = "%s process(es) have it as cwd, name it or hold a file open in it"')], ["t_gatearm"]),
    "gatearm-ignores-the-arm-unit": (SRC, [('        if not why and pr is not None and pr in (arms.get("units") or {}):', "        if False:")], ["t_gatearm"]),
    "gatearm-ignores-the-armed-marker": (SRC, [('        if not why and pr is not None and pr in (arms.get("markers") or {}):', "        if False:")], ["t_gatearm"]),
    "gatearm-goes-when-arms-are-unknown": (SRC, [('        if not why and not arms.get("ok"):', "        if False:")], ["t_gatearm"]),
    "gatearm-ignores-names-in-scripts": (SRC, [('        if not why and named(e.get("name")):', "        if False:")], ["t_gatearm"]),
    "gatearm-plans-a-folder-git-does-not-know": (SRC, [('        if not why and "/worktrees/" not in (e.get("gitdir") or ""):', "        if False:")], ["t_gatearm"]),
    "gatearm-old-markers-count": (SRC, [('        if m and age <= cfg["arm_marker_s"]:', "        if m:")], ["t_gatearm"]),
    "gatearm-inactive-units-count": (SRC, [('        if len(c) >= 4 and c[2] in ("active", "activating", "reloading", "deactivating"):', "        if len(c) >= 4:")], ["t_arm_units_are_read"]),
    "gatearm-host-ignores-processes": (SRC, [('  if [ "$NHIT" != 0 ]; then WHY="$NHIT process(es) have it as cwd, name it or hold a file open in it"', '  if false; then WHY="$NHIT process(es) have it as cwd, name it or hold a file open in it"')], HOSTT),
    "gatearm-host-of-any-age": (SRC, [('  if ! [[ "$m" =~ ^[0-9]+$ ]] || [ $((NOW - m)) -le "$CT_AGE" ]; then', "  if false; then")], HOSTT),
    "gatearm-by-rm-not-git": (SRC, [('left for a hand look"; return; }\n  out=$(timeout "$2" "${IDLE[@]}" git --git-dir="$common" worktree remove --force "$p" 2>&1 </dev/null); rc=$?\n  PRUNE[$common]=1\n  jstr "$common"; EV+=",\\"clone\\":\\"$J\\""\n  if [ ! -e "$p" ]; then RESULT=removed\n  else RESULT=failed; WHY="git worktree remove ended $rc: ${out:0:160}"; fi\n}\n\ndo_tmp',
                                      'left for a hand look"; return; }\n  out=$(rm -rf -- "$p" 2>&1 </dev/null); rc=$?\n  PRUNE[$common]=1\n  jstr "$common"; EV+=",\\"clone\\":\\"$J\\""\n  if [ ! -e "$p" ]; then RESULT=removed\n  else RESULT=failed; WHY="git worktree remove ended $rc: ${out:0:160}"; fi\n}\n\ndo_tmp')], ["t_apply_both_halves"]),
    "gatearm-a-folder-git-does-not-know-is-rm": (SRC, [('  case "$GD" in */worktrees/*) ;; *) RESULT=failed; WHY="no .git file naming a clone: git does not know it as a worktree, so it is left for a hand look"; return;; esac',
                                                        '  case "$GD" in */worktrees/*) ;; *) rm -rf -- "$p"; RESULT=removed; return;; esac')], HOSTT),
    "open-files-not-read": (SRC, [('      if (!(r in s)) { s[r] = 1; print pid "\\t" r } }\')', "      next }')")], ["t_host_inventory_reads_the_tree", "t_host_checks_again_before_acting"]),
    "an-open-file-makes-a-slot-busy": (SRC, [('    if [ "$2" = noself ] && { [ "${P_KIND[$i]}" = fd ] || [[', '    if [ "$2" = noself ] && { false || [[')], ["t_host_inventory_reads_the_tree", "t_apply_both_halves"]),
    # ---- REUSE-HOLD (lane 6's form: ~/review_lane/raw/reuse-hold/<tag>.hold)
    "reuse-hold-ignored": (SRC, [('  if reuse_held "$1"; then LS=busy; LL=${RH:0:160}; fi', "  :")], HOSTT),
    "expired-hold-still-holds": (SRC, [('      else H_WHY="expired: its row ended over $ttl s ago"; fi', '      else H_STATE=live; H_WHY="expired: its row ended over $ttl s ago"; fi')], HOSTT),
    "unstarted-hold-never-expires": (SRC, [('  else H_WHY="expired: written over $ttl s ago and its row has no log"; fi', '  else H_STATE=live; H_WHY="expired: written over $ttl s ago and its row has no log"; fi')], HOSTT),
    "hold-past-the-cap-still-holds": (SRC, [('  if [ "$now" -ge "$cap" ]; then H_WHY="past its', '  if false; then H_WHY="past its')], HOSTT),
    "hold-cap-field-is-trusted": (SRC, [('  [ "$cap" -le $((w + HOLD_CAP)) ] || cap=$((w + HOLD_CAP))\n', "")], HOSTT),
    "unreadable-hold-is-no-hold": (SRC, [('H_STATE=unreadable; H_WHY="cannot be read or does not parse: every slot is held', 'H_STATE=dead; H_WHY="cannot be read or does not parse: every slot is held')], HOSTT),
    "unreadable-hold-holds-for-ever": (SRC, [('    if [ $((now - m)) -lt "$HOLD_CAP" ]; then H_STATE=unreadable;', "    if true; then H_STATE=unreadable;")], HOSTT),
    "unreadable-hold-folder-is-no-hold": (SRC, [('RH="REUSE-HOLD: the hold folder cannot be read"; return 0; fi', 'return 1; fi')], HOSTT),
    "a-hold-on-one-slot-holds-every-slot": (SRC, [('      live) case "$H_TARGET" in "$1"/*)', '      live) case "$H_TARGET" in *)')], HOSTT),
    "a-running-row-does-not-hold": (SRC, [('    if [ -z "$e" ]; then H_STATE=live; H_WHY="its row is running"', '    if [ -z "$e" ]; then H_WHY="its row is running"')], HOSTT),
    # ---- the override of the load ceiling, and the idle prefix
    "override-not-on-the-log-line": (SRC, [('      OVERRIDE=",\\"override\\":\\"DISK-OVERRIDE\\"', '      : ",\\"override\\":\\"DISK-OVERRIDE\\"')], ["t_host_checks_again_before_acting", "t_override_is_logged_and_counted"]),
    "override-said-when-the-load-is-fine": (SRC, [('    if [ "${LOAD1%.*}" -ge "$LOADMAX" ]; then\n      u=', '    if true; then\n      u=')], ["t_host_checks_again_before_acting", "t_override_is_logged_and_counted"]),
    "override-dropped-from-the-json-line": (SRC, [('    if result.get("override"):      # the load ceiling was passed', '    if False:      # the load ceiling was passed')], ["t_override_is_logged_and_counted"]),
    "pass-does-not-count-overrides": (SRC, [('        rec["overrides"] += 1 if r.get("override") else 0', '        rec["overrides"] += 0')], ["t_override_is_logged_and_counted"]),
    "delete-without-the-idle-prefix": (SRC, [('  timeout "$2" "${IDLE[@]}" rm -rf --one-file-system -- "$1" 2>/dev/null; rc=$?', '  timeout "$2" rm -rf --one-file-system -- "$1" 2>/dev/null; rc=$?')], ["t_scripts_are_bash_and_take_only_safe_paths", "t_apply_both_halves"]),
    "arm-worktree-removed-without-the-idle-prefix": (SRC, [('  out=$(timeout "$2" "${IDLE[@]}" git --git-dir="$common" worktree remove --force "$p" 2>&1 </dev/null); rc=$?', '  out=$(timeout "$2" git --git-dir="$common" worktree remove --force "$p" 2>&1 </dev/null); rc=$?')], ["t_scripts_are_bash_and_take_only_safe_paths", "t_apply_both_halves"]),
    "temp-batch-without-the-idle-prefix": (SRC, [("timeout \"$2\" \"${IDLE[@]}\" xargs -d '\\n' -r -n 200 rm -rf", "timeout \"$2\" xargs -d '\\n' -r -n 200 rm -rf")], ["t_scripts_are_bash_and_take_only_safe_paths", "t_apply_both_halves"]),
    "idle-prefix-is-nice-alone": (SRC, [("command -v ionice >/dev/null 2>&1 && IDLE=(ionice -c3 nice -n19)", "command -v ionice >/dev/null 2>&1 && IDLE=(nice -n19)")], ["t_scripts_are_bash_and_take_only_safe_paths", "t_apply_both_halves"]),
    "gib-rounded-down": (SRC, [('"%dG" % -(-n // (1 << 30))', '"%dG" % (n // (1 << 30))')], ["t_dry_writes_nothing"]),
    "units-line-left-out": (SRC, [('    out.append("  units: GB = 10^9 bytes', '    str("  units: GB = 10^9 bytes')], ["t_dry_writes_nothing"]),
    # ---- pacing: any load for the three scopes, the IO-BRAKE, the scheduler, --max-actions
    "brake-never-looked-at": (SRC, [('    if ! io_brake "$idx"; then', "    if false; then")], ["t_pacing_any_load_and_the_io_brake"]),
    "brake-line-is-never-crossed": (SRC, [("  [ $((10#$i * 100 + 10#$f)) -gt $((BRAKE_AVG10 * 100)) ]", "  false")], ["t_pacing_any_load_and_the_io_brake"]),
    "brake-reads-the-full-line-not-some": (SRC, [("    case \"$l\" in some\\ *avg10=*)", "    case \"$l\" in full\\ *avg10=*)")], ["t_pacing_any_load_and_the_io_brake"]),
    "brake-gives-up-three-times-later": (SRC, [('    if [ "$waited" -ge "$BRAKE_MAX" ] ||', '    if [ "$waited" -ge $((BRAKE_MAX * 3)) ] ||')], ["t_pacing_any_load_and_the_io_brake"]),
    "pass-goes-on-after-the-brake-ended-it": (SRC, [('    if [ -n "$ended" ]; then waiting=$((waiting + 1)); continue; fi', '    if false; then waiting=$((waiting + 1)); continue; fi')], ["t_pacing_any_load_and_the_io_brake"]),
    "brake-not-counted": (SRC, [("    BRAKES=$((BRAKES + 1))\n", "")], ["t_pacing_any_load_and_the_io_brake"]),
    "brake-not-in-the-log": (SRC, [('    for b in start.get("brakes") or []:', "    for b in []:")], ["t_pacing_any_load_and_the_io_brake"]),
    "unreadable-pressure-and-no-ceiling": (SRC, [('  [ "$PSI_OK" = 1 ] && return 0\n  load_ok\n}', '  [ "$PSI_OK" = 1 ] && return 0\n  true\n}')], ["t_pacing_any_load_and_the_io_brake"]),
    "unreadable-pressure-read-as-no-pressure": (SRC, [("  if io_avg10; then jp=$PSI; else PSI_OK=0; jp=null; fi", "  if io_avg10; then jp=$PSI; else jp=null; fi")], ["t_pacing_any_load_and_the_io_brake"]),
    "the-three-scopes-wait-for-the-load": (SRC, [('  [ "$PSI_OK" = 1 ] && return 0\n  load_ok\n}', '  load_ok\n}')], ["t_pacing_any_load_and_the_io_brake"]),
    "the-whole-pass-skipped-for-load": (SRC, [(" and not any(a.get(\"scope\") in ANY_LOAD for a in doing):", ":")], ["t_pacing_any_load_and_the_io_brake"]),
    "offload-keys-wait-for-the-load": (SRC, [('ANY_LOAD = ("reclaim", "offload", "gatearm")', 'ANY_LOAD = ("reclaim", "gatearm")')], ["t_pacing_any_load_and_the_io_brake"]),
    "arm-worktrees-wait-for-the-load": (SRC, [('ANY_LOAD = ("reclaim", "offload", "gatearm")', 'ANY_LOAD = ("reclaim", "offload")')], ["t_pacing_any_load_and_the_io_brake"]),
    "leftovers-wait-for-the-load": (SRC, [('ANY_LOAD = ("reclaim", "offload", "gatearm")', 'ANY_LOAD = ("offload", "gatearm")')], ["t_pacing_any_load_and_the_io_brake"]),
    "the-budget-acts-at-any-load": (SRC, [('gate_load || { WHY="load1 $LOAD1 is at or over the ceiling $LOADMAX"; return; }', 'true || { WHY="load1 $LOAD1 is at or over the ceiling $LOADMAX"; return; }')], HOSTT),
    "row-worktrees-act-at-any-load": (SRC, [('load_ok || { WHY="load1 $LOAD1 is at or over the ceiling $LOADMAX"; return; }', 'true || { WHY="load1 $LOAD1 is at or over the ceiling $LOADMAX"; return; }')], ["t_pacing_any_load_and_the_io_brake"]),
    "ionice-always-called-effective": (SRC, [('  case "$SCHED" in bfq|cfq) IONICE_OK=true;; esac', "  IONICE_OK=true")], ["t_pacing_any_load_and_the_io_brake"]),
    "scheduler-is-the-first-word-not-the-bracketed-one": (SRC, [('*"["*"]"*) line=${line#*[}; SCHED=${line%%]*};;', '*"["*"]"*) SCHED=${line%% *};;')], ["t_pacing_any_load_and_the_io_brake"]),
    "scheduler-not-in-the-first-log-line": (SRC, [('"device": start.get("device"), "scheduler": start.get("scheduler"),', '"device": start.get("device"),')], ["t_pacing_any_load_and_the_io_brake"]),
    "max-actions-flag-ignored": (SRC, [('        cfg["max_actions"] = a.max_actions', "        pass")], ["t_max_actions_and_the_summary_line"]),
    "summary-without-the-difference": (SRC, [('        rec["freed_by_difference"] = rec["free_bytes"] - rec["free_before"]', '        rec["freed_by_difference"] = None')], ["t_max_actions_and_the_summary_line"]),
    "actions-not-counted-by-scope": (SRC, [('            rec["by_scope"][p.get("scope")] = rec["by_scope"].get(p.get("scope"), 0) + 1\n', "")], ["t_max_actions_and_the_summary_line", "t_pacing_any_load_and_the_io_brake"]),
    # ---- owners and kept worktrees
    "evidence-inside-the-row-logs-is-hidden": (SRC, [('        why = protected_reason(e["path"], config, references, listed=True)', '        why = protected_reason(e["path"], config, references)')], ["t_owners_and_kept_worktrees"]),
    "allow-reaches-inside-the-row-logs": (SRC, [('    if rel.split("/")[0] in config["never_top"].split() and not (listed and "/" in rel):', '    if rel.split("/")[0] in config["never_top"].split() and not listed and False:')], ["t_stale_families", "t_owners_and_kept_worktrees"]),
    # ---- the temp folders
    "tmp-ignores-open-files": (SRC, [("  { ls -l /proc/[0-9]*/cwd /proc/[0-9]*/fd 2>/dev/null | sed -n 's/.* -> //p'", "  { ls -l /proc/[0-9]*/cwd 2>/dev/null | sed -n 's/.* -> //p'")], ["t_host_inventory_reads_the_tree", "t_apply_both_halves"]),
    "tmp-ignores-cwds": (SRC, [("  { ls -l /proc/[0-9]*/cwd /proc/[0-9]*/fd 2>/dev/null | sed -n 's/.* -> //p'", "  { ls -l /proc/[0-9]*/fd 2>/dev/null | sed -n 's/.* -> //p'")], ["t_host_inventory_reads_the_tree", "t_apply_both_halves"]),
    "tmp-ignores-bound-sockets": (SRC, [("    awk '{ print $NF }' /proc/net/unix 2>/dev/null\n", "")], ["t_host_inventory_reads_the_tree", "t_apply_both_halves"]),
    "tmp-entry-of-any-age": (SRC, [('-mmin "+$TMP_MIN" -printf', '-mmin "+0" -printf')], ["t_host_inventory_reads_the_tree", "t_apply_both_halves"]),
    "tmp-ignores-the-keep-list": (SRC, [("      if ((name in k) || name ~ keep) { kept++; next }", "      if (name in k) { kept++; next }")], ["t_host_inventory_reads_the_tree", "t_apply_both_halves"]),
    "tmp-ignores-names-live-scripts-use": (SRC, [("      if ((name in k) || name ~ keep) { kept++; next }", "      if (name ~ keep) { kept++; next }")], ["t_host_inventory_reads_the_tree", "t_apply_both_halves"]),
    "tmp-takes-odd-names": (SRC, [("      if (name !~ /^[A-Za-z0-9_@+=-][A-Za-z0-9._@+=-]*$/) { odd++; next }", "      gsub(/ .*/, \"\", name)")], ["t_host_inventory_reads_the_tree", "t_apply_both_halves"]),
    "tmp-takes-dot-files": (SRC, [("      if (name !~ /^[A-Za-z0-9_@+=-][A-Za-z0-9._@+=-]*$/) { odd++; next }", "      if (name !~ /^[A-Za-z0-9._@+=-]+$/) { odd++; next }")], ["t_host_inventory_reads_the_tree", "t_apply_both_halves"]),
    "a-shared-scan-for-a-slot-target": (SRC, [('  scan_procs; hits "$1" noself\n  if [ "$NHIT" != 0 ]; then WHY="$NHIT process(es) name the slot folder"', '  scan_recent 100000; hits "$1" noself\n  if [ "$NHIT" != 0 ]; then WHY="$NHIT process(es) name the slot folder"')], ["t_each_slot_action_reads_proc_afresh"]),
    "tmp-batch-has-no-cap": (SRC, [('      if (mode == "list") { if (n <= cap) print name; next }', '      if (mode == "list") { print name; next }')], ["t_temp_batches_and_blind_passes"]),
    "tmp-cleaned-without-the-grep": (SRC, [("        keep = (names, prefixes) if keep_ok else None\n", "        keep = (names, prefixes)\n")], ["t_temp_batches_and_blind_passes"]),
    "tmp-built-prefixes-not-kept": (SRC, [("                    prefixes.add(n)         # the script builds the name: its fixed start is kept", "                    pass")], ["t_temp_folders", "t_apply_both_halves"]),
    "tmp-takes-lock-files": (SRC, [('      if (type == "s" || type == "p" || (type == "f" && tolower(name) ~ /lock/)) { special++; next }', '      if (type == "s" || type == "p") { special++; next }')], ["t_host_inventory_reads_the_tree", "t_apply_both_halves"]),
    "tmp-takes-sockets-and-fifos": (SRC, [('      if (type == "s" || type == "p" || (type == "f" && tolower(name) ~ /lock/)) { special++; next }', '      if (type == "f" && tolower(name) ~ /lock/) { special++; next }')], ["t_host_inventory_reads_the_tree", "t_apply_both_halves"]),
    "tmp-sizes-smallest-first": (SRC, [("xargs -d '\\n' -r -n 200 du -sx -B1 -- 2>/dev/null | sort -rn |", "xargs -d '\\n' -r -n 200 du -sx -B1 -- 2>/dev/null | sort -n |")], ["t_host_inventory_reads_the_tree"]),
    "tmp-sizes-in-apply-passes-too": (SRC, [('        TMP_SIZES=1 if size_families == "all" and "tmp" in scopes_on(cfg) and keep_names is not None else 0,', '        TMP_SIZES=1 if "tmp" in scopes_on(cfg) and keep_names is not None else 0,')], ["t_host_inventory_reads_the_tree"]),
    "tmp-batch-waits-behind-the-cap": (SRC, [('    doing = [a for a in acts if a["act"] and a["action"] != "clean-tmp"]', '    doing = [a for a in acts if a["act"]]')], ["t_temp_folders"]),
    "dev-shm-is-a-temp-folder": (SRC, [('NEVER_TMP = ("/", "/dev", "/dev/shm", "/proc", "/sys", "/run", "/home")', 'NEVER_TMP = ("/", "/proc", "/sys", "/run", "/home")')], ["t_temp_folders"]),
    "no-dead-man-file-when-nothing-was-done": (SRC, [('    if mode == "apply":\n        write_last(recs)', '    if mode == "apply" and any(r["actions"] for r in recs.values()):\n        write_last(recs)')], ["t_every_pass_leaves_its_mark"]),
    "off-switch-ignored": (SRC, [('    if mode == "apply" and os.path.exists(state_path("DISK-JANITOR-OFF")):', "    if False:")], ["t_every_pass_leaves_its_mark"]),
    "a-stopped-host-is-reached": (SRC, [("    if T.host_stopped(host):\n        rec.update(ok=True, result=\"skipped: the host is stopped", "    if False:\n        rec.update(ok=True, result=\"skipped: the host is stopped")], ["t_every_pass_leaves_its_mark"]),
}


def tree(tmp):
    for f in FILES:
        os.makedirs(os.path.dirname(os.path.join(tmp, f)), exist_ok=True)
        shutil.copy2(os.path.join(REPO, f), os.path.join(tmp, f))


def run(tmp, tests):
    r = subprocess.run([sys.executable, "-B", os.path.join(tmp, TEST)] + list(tests), capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL)
    return r.returncode, [x for x in r.stdout.splitlines() if x.startswith("FAIL ")], r.stdout[-400:] + r.stderr[-400:]


def main():
    want = sys.argv[1:]
    bad = 0
    tmp = tempfile.mkdtemp(prefix="disk-janitor-mutants-")
    try:
        tree(tmp)
        rc, f, tail = run(tmp, [])
        print(("PASS " if rc == 0 else "FAIL ") + "control: the unchanged copy passes every test (exit %d, %d FAIL)" % (rc, len(f)))
        if rc != 0:
            print(tail)
            return 1
        for name, (path, swaps, tests) in M.items():
            if want and name not in want:
                continue
            tree(tmp)
            text = open(os.path.join(tmp, path)).read()
            missing = [a for a, _ in swaps if text.count(a) < 1]
            if missing:
                print("FAIL %s: the text to change is not there: %r" % (name, missing[0][:70]))
                bad += 1
                continue
            for a, b in swaps:
                text = text.replace(a, b)
            open(os.path.join(tmp, path), "w").write(text)
            rc, f, tail = run(tmp, tests)
            caught = rc == 1 and len(f) > 0
            print(("PASS " if caught else "FAIL ") + "%s: %s" % (name, ("caught, %d check(s) fail, first: %s" % (len(f), f[0][5:95])) if caught
                                                           else "SURVIVED (exit %d, %d FAIL): the tests cannot see this fault\n%s" % (rc, len(f), tail)))
            bad += 0 if caught else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("MUTANTS %d, SURVIVED %d" % (len([n for n in M if not want or n in want]), bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

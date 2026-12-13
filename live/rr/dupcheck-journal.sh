#!/bin/bash
# dupcheck-journal.sh (optimiser 13 Dec 2026, dupcheck v3): write ONE rr/dupcheck-pending/<id>.pending entry from the CURRENT
# environment (same format as the slotdefault.sh hook writes) and print its path. Used by dupcheck-follow.sh's legacy form (a
# v2 hook still in a running launcher's memory) and for a hand recovery. Usage: dupcheck-journal.sh <tags> <script> <cwd> <args...>
rr=${DUPCHECK_RR:-/var/tmp/example-lane/rr}; pd=${DUPCHECK_PENDING_DIR:-$rr/dupcheck-pending}; mkdir -p "$pd" || exit 2
tags=$1; scr=$2; cwd=$3; shift 3
tg=${1:-}; case "$(basename "$scr")" in queue-X-gated*) tg="${L6_NX_TAGPFX:-gated}${L6_TAGSFX:-}";; esac
h=nohead; for a in "$@"; do [[ "$a" =~ ^[0-9a-f]{40}$ ]] && { h=${a:0:8}; break; }; done
id=$(printf '%s' "$tg-$h-$(date +%s)-$$" | tr -c 'A-Za-z0-9_.-' '_')
{ echo "DCP_UNIT=dupfollow-$id"; printf 'DCP_TAGS=%q\nDCP_SCRIPT=%q\nDCP_CWD=%q\nDCP_T0=%q\n' "$tags" "$scr" "$cwd" "${DCP_T0:-$(date +%s)}"
  printf 'DCP_ARGS=('; printf ' %q' "$@"; printf ' )\n'; printf 'export PATH=%q\n' "$PATH"
  for v in $(compgen -e | grep -E '^(L6_|SLOTPICK_|U_|DUPCHECK_)' | grep -vE '^(L6_SLOT|L6_LAUNCH_[A-Z_]*|L6_DUPCHECK_FOLLOWUP)$'); do printf 'export %s=%q\n' "$v" "${!v}"; done
} > "$pd/.$id.tmp" && mv -f "$pd/.$id.tmp" "$pd/$id.pending" && echo "$pd/$id.pending"

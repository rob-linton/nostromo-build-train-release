#!/bin/bash
# host-mirror.sh [--force]: copy the train scripts kept on the build and helper hosts (host-mirror.conf) to
# $HOST_MIRROR (default /var/tmp/bt-host-mirror/<host>/<subdir>/), so snapshot.py records them in live/host-<host>/.
# READ-ONLY on every host: one tar of the named files, streamed back as base64. A host that cannot be read keeps its
# last mirror (never emptied, so the recorder does not record a false removal). Runs from drift.sh at most once an hour
# (stamp $HOST_MIRROR/.stamp), or every time with --force. Made 14 Dec 2026 on the Captain's order (host-mirror.conf).
set -u
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
CONF=${HOST_MIRROR_CONF:-$HERE/host-mirror.conf}
M=${HOST_MIRROR:-/var/tmp/bt-host-mirror}
RCMD=${HOST_MIRROR_RCMD:-/var/tmp/example-lane/rr/rcmd-l6.sh}
SSHO=(-i "$HOME/.review-disabled/identity-unavailable" -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=15)
mkdir -p "$M" && chmod 700 "$M"
if [ "${1:-}" != --force ] && [ -e "$M/.stamp" ] && [ $(( $(date +%s) - $(stat -c %Y "$M/.stamp") )) -lt 3600 ]; then exit 0; fi
for host in $(grep -v '^#' "$CONF" | awk 'NF >= 5 {print $1}' | sort -u); do
  acc=$(awk -v h="$host" '!/^#/ && $1 == h {print $2; exit}' "$CONF")
  # the remote side: for each line, cd to the dir and list the glob's files; one tar with paths "<subdir>/<name>"
  rem='set -u; t=$(mktemp -d); trap "rm -rf $t" EXIT; '
  while read -r h a d g s; do
    # a glob with a slash (buildcheck's */*: one folder per bundle) keeps the folder in the name: <dir>--<file>
    rem+="mkdir -p \$t/$s; for f in $d/$g; do [ -f \"\$f\" ] && [ ! -L \"\$f\" ] && [ \$(stat -c %s \"\$f\") -le 1000000 ] && r=\${f#$d/} && cp -p \"\$f\" \"\$t/$s/\${r//\\//--}\"; done; "
  done < <(awk -v h="$host" '!/^#/ && $1 == h' "$CONF")
  rem+='tar czf - -C $t . | base64 -w0'
  tmp=$(mktemp -d -p "$M"); out="$tmp/b64"
  case "$acc" in
    rcmd:*) L6CMD="$rem" timeout 90 bash "$RCMD" "mirror-${acc#rcmd:}" > "$out" 2>/dev/null ;;
    ssh:*)  timeout 90 ssh -n "${SSHO[@]}" "${acc#ssh:}" "$rem" > "$out" 2>/dev/null ;;
    *) echo "HOST-MIRROR $host: unknown access $acc"; rm -rf "$tmp"; continue ;;
  esac
  rc=$?
  if [ "$rc" = 0 ] && mkdir -p "$tmp/x" && base64 -d < "$out" | tar xzf - -C "$tmp/x" 2>/dev/null; then
    rm -rf "$M/$host.old"; [ -d "$M/$host" ] && mv "$M/$host" "$M/$host.old"; mv "$tmp/x" "$M/$host"; rm -rf "$M/$host.old" "$tmp"
    echo "HOST-MIRROR $host: $(find "$M/$host" -type f | wc -l) files"
  else
    echo "HOST-MIRROR $host: could not read (rc $rc); the last mirror is kept"; rm -rf "$tmp"
  fi
done
touch "$M/.stamp"

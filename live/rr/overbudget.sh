# overbudget.sh (L6 11 Dec 14:2xZ; CAPTAIN ORDER 12 Dec 01:13 AEDT rule 4, relayed by observer-28; XO piece): sourced by every launch seam
# (rr/queue-X-gaterow.sh, rr/queue-X-gated.sh, rr/queue-X-chatfull.sh, /tmp/lane_six/queue-X-l1-rows-run.sh, tlhold_filter in rr/tlhold-int.sh).
# l6_overbudget <pr-or-empty> <tag-or-hint>: returns 0 (REFUSE) and prints "OVER-BUDGET <pr> n=<count>: XO decides" when the change has
# MORE THAN 40 launched jobs (state.db view change_launches: every row ever launched for that PR, all heads) and the XO has not allowed more.
# Returns 1 (allowed) otherwise. In plain English: a change that has already used 40 train jobs gets no more until the XO looks at it.
# PR: the first argument if numeric, else from the tag: cover<PR>, gated<PR> or gatednx<PR> followed by any non-digit or the end (L6 12 Dec, XO: was
# "<PR>g" only, so gatednx15679g1 from a direct queue-X-gated-nx.sh call, or gated85679a1, parsed no PR and passed), else "#<PR>" in the hint,
# else the stem's last 5 digits (a lane digit can precede the PR: l5g1 15871). No PR found still passes (release and lab rows carry none).
# Exempt (never refused): a tag starting "cr" (crall and the release pre-cut rows); a PR number or "tag:<stem>" line in rr/class-release.txt
# (the release claim, cut and release-path rows, L9's list); no PR found (release and lab rows carry none).
# XO decision record: rr/OVER-BUDGET-ALLOW, one line per decision: "<pr> <max-launches>  # XO <stamp> why" (allowed while n < max).
# Count unreadable (state.db locked or missing) = refused with n=? (the Captain: stop the train if you have to).
l6_overbudget() {
  local p=${1:-} t=${2:-} rr=/var/tmp/example-lane/rr n mx
  case "$t" in cr*) return 1;; esac
  if ! [[ "$p" =~ ^[0-9]{4,6}$ ]]; then
    if [[ "$t" =~ ^(cover|gated)(nx)?([0-9]{4,6})([^0-9]|$) ]]; then p=${BASH_REMATCH[3]}
    elif [[ "$t" =~ \#([0-9]{4,6}) ]]; then p=${BASH_REMATCH[1]}
    elif [[ "${t%%[ -]*}" =~ ([0-9]{5})[a-z]*$ ]]; then p=${BASH_REMATCH[1]}
    else return 1; fi
  fi
  if [ -r "$rr/class-release.txt" ]; then
    awk -v p="$p" -v t=" ${t%%[ -]*}" 'BEGIN{f=0} { k=$1; if (k==p) f=1; if (k ~ /^tag:./ && index(t, " " substr(k,5))==1) f=1 } END{exit !f}' "$rr/class-release.txt" && return 1
  fi
  n=$(python3 -I -c 'import sqlite3,sys
c=sqlite3.connect("file:/home/reviewer/train-v3/state.db?mode=ro",uri=True,timeout=20)
r=c.execute("select launches from change_launches where pr=?",(int(sys.argv[1]),)).fetchone()
print(r[0] if r else 0)' "$p" 2>/dev/null) || n=
  [[ "$n" =~ ^[0-9]+$ ]] || { echo "OVER-BUDGET $p n=?: launch count unreadable (state.db); XO decides"; return 0; }
  [ "$n" -gt 40 ] || return 1
  mx=$(awk -v p="$p" '$1==p {m=$2} END{print m+0}' "$rr/OVER-BUDGET-ALLOW" 2>/dev/null)
  [[ "$mx" =~ ^[0-9]+$ ]] && [ "$n" -lt "$mx" ] && return 1
  echo "OVER-BUDGET $p n=$n: XO decides"; return 0
}

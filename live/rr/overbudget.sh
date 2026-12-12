# overbudget.sh (L6 11 Dec 14:2xZ; CAPTAIN ORDER 12 Dec 01:13 AEDT rule 4, relayed by observer-28; XO piece): sourced by every launch seam
# (rr/queue-X-gaterow.sh, rr/queue-X-gated.sh, rr/queue-X-chatfull.sh, /tmp/lane_six/queue-X-l1-rows-run.sh, tlhold_filter in rr/tlhold-int.sh).
# l6_overbudget <pr-or-empty> <tag-or-hint>: returns 0 (REFUSE) and prints "OVER-BUDGET <pr> n=<count>: XO decides" when the change has
# MORE THAN 40 launched jobs (state.db view change_launches: every row ever launched for that PR, all heads) and the XO has not allowed more.
# Returns 1 (allowed) otherwise. In plain English: a change that has already used 40 train jobs gets no more until the XO looks at it.
# PR: the first argument if numeric, else from the tag: cover<PR>, gated<PR> or gatednx<PR> followed by any non-digit or the end (L6 12 Dec, XO: was
# "<PR>g" only, so gatednx15679g1 from a direct queue-X-gated-nx.sh call, or gated85679a1, parsed no PR and passed), else "#<PR>" in the hint,
# else the stem's last 5 digits (a lane digit can precede the PR: l5g1 15871). No PR found still passes (release and lab rows carry none).
# Exempt (never refused): a tag starting "cr" (crall and the release pre-cut rows); a union tag l9union* of a change SIGNED at its queued head; a PR number or "tag:<stem>" line in rr/class-release.txt
# (the release claim, cut and release-path rows, L9's list); no PR found (release and lab rows carry none).
# XO decision record: rr/OVER-BUDGET-ALLOW, one line per decision: "<pr> <max-launches>  # XO <stamp> why" (allowed while n < max).
# Count unreadable (state.db locked or missing) = refused with n=? (the Captain: stop the train if you have to).
l6_overbudget() {
  local p=${1:-} t=${2:-} rr=${OB_RR:-/var/tmp/example-lane/rr} n mx
  case "$t" in cr*) return 1;; esac
  if ! [[ "$p" =~ ^[0-9]{4,6}$ ]]; then
    if [[ "$t" =~ ^(cover|gated)(nx)?([0-9]{4,6})([^0-9]|$) ]]; then p=${BASH_REMATCH[3]}
    elif [[ "$t" =~ \#([0-9]{4,6}) ]]; then p=${BASH_REMATCH[1]}
    elif [[ "${t%%[ -]*}" =~ ([0-9]{5})[a-z]*$ ]]; then p=${BASH_REMATCH[1]}
    else return 1; fi
  fi
  # L6+L9 12 Dec (XO 06:1x, observer 06:11: FINAL "room 0" lines refused the pre-merge union row and stalled MAIN): a union row
  # (tag l9union*/l9unionc*) is exempt when its change is SIGNED at the head it is queued at, in either merge queue (state.db queue +
  # signer_last, looked up AT the queued head: signer_last keeps one row per graded head, signer_last.head is 8 hex, queue.head is 40).
  # As cr* rows are. Unreadable state.db = no exemption (the count below still decides). A main batch row is tagged by its last
  # member; every member is queued. In plain English: once a change is signed and waiting to merge, its last merge check is never
  # blocked by the job budget.
  case "$t" in l9union*)
    python3 -I -c 'import sqlite3,sys
pr=int(sys.argv[1]); c=sqlite3.connect("file:"+sys.argv[2]+"?mode=ro",uri=True,timeout=20)
q=[h for (h,) in c.execute("select head from queue where pr=?",(pr,)) if h]
ok=any((c.execute("select verdict from signer_last where pr=? and head=?",(pr,h[:8])).fetchone() or [""])[0].upper().startswith("SIGN") for h in q)
sys.exit(0 if ok else 1)' "$p" "${OB_DB:-/home/reviewer/train-v3/state.db}" 2>/dev/null && return 1;;
  esac
  if [ -r "$rr/class-release.txt" ]; then
    awk -v p="$p" -v t=" ${t%%[ -]*}" 'BEGIN{f=0} { k=$1; if (k==p) f=1; if (k ~ /^tag:./ && index(t, " " substr(k,5))==1) f=1 } END{exit !f}' "$rr/class-release.txt" && return 1
  fi
  # Optimiser 12 Dec (XO, L6 #85871: 4 autocovers passed a FINAL line at 17:48:32-57Z while state.db lagged the launches by ~1 min):
  # the count is state.db's change_launches PLUS this PR's launch records (rr/launch/<tag>.json, written at launch) from the last
  # 15 min whose tag state.db does not hold yet. The PR is read from the tag stem by the same rules as above (cover/gated<PR>g, else
  # the stem's last 5 digits), never by a bare digit match (a sha8 can hold the digits). Unreadable = refused, as before.
  # CAPTAIN 12 Dec 12:0xZ (via optimiser, verbatim "yes, count launches at the current commit"): n counts only this PR's launches
  # at its CURRENT head (state.db changes.head; rows with that sha8, not notrun), plus launch records of the last 15 min at that
  # head not yet in state.db. A new head starts at 0. Head unknown in state.db = the old whole-life count (fail-safe). Limit stays 40.
  n=$(python3 -I -c 'import sqlite3,sys,glob,os,re,time
pr=int(sys.argv[1]); c=sqlite3.connect("file:"+sys.argv[2]+"?mode=ro",uri=True,timeout=20)
h=(c.execute("select head from changes where pr=?",(pr,)).fetchone() or [None])[0]
h8=(h or "")[:8]
if h8:
    n=c.execute("select count(*) from rows where pr=? and sha8=? and coalesce(state,\"\")<>?",(pr,h8,"notrun")).fetchone()[0]
    known={t for (t,) in c.execute("select tag from rows where pr=? and sha8=?",(pr,h8))}
else:
    r=c.execute("select launches from change_launches where pr=?",(pr,)).fetchone(); n=r[0] if r else 0
    known={t for (t,) in c.execute("select tag from rows where pr=?",(pr,))}
def prof(tag):
    st=tag.split("-")[0]; m=re.match(r"^(cover|gated)([0-9]{4,6})g",st) or re.search(r"([0-9]{5})[a-z]*$",st)
    return int(m.group(m.lastindex)) if m else None
for f in glob.glob(os.path.join(sys.argv[3],"launch","*.json")):
    tag=os.path.basename(f)[:-5]
    if tag in known or prof(tag)!=pr or os.path.getmtime(f)<time.time()-900: continue
    if h8 and ("-"+h8) not in tag: continue
    n+=1
print(n)' "$p" "${OB_DB:-/home/reviewer/train-v3/state.db}" "$rr" 2>/dev/null) || n=
  [[ "$n" =~ ^[0-9]+$ ]] || { echo "OVER-BUDGET $p n=?: launch count unreadable (state.db); XO decides"; return 0; }
  [ "$n" -gt 40 ] || return 1
  mx=$(awk -v p="$p" '$1==p {m=$2} END{print m+0}' "$rr/OVER-BUDGET-ALLOW" 2>/dev/null)
  [[ "$mx" =~ ^[0-9]+$ ]] && [ "$n" -lt "$mx" ] && return 1
  echo "OVER-BUDGET $p n=$n: XO decides"; return 0
}

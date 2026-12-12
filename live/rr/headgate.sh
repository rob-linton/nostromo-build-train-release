# headgate.sh (L6 12 Dec; optimiser order, measured: 69 rows / 13.8 row-hours were launched more than 1 min after the same PR
# already had rows at a NEWER commit). Sourced by the row runners (/tmp/lane_six/queue-X-l1-rows-run.sh, rr/queue-X-gaterow.sh) AFTER
# rr/slotdefault.sh, so it runs after the slot pick and right before the launch.
# l6_headgate <PR-or-empty> <head40> <tagprefix>: returns 3 and prints ONE line "HEADGATE-REFUSED <tag> <sha8> #<PR>: head now
# <head8> <state>" when the row's sha is no longer the PR's current GitHub head (or the PR is MERGED/CLOSED). Returns 0 otherwise:
#   - rr/HEADGATE-OFF exists (kill switch; L6_HEADGATE_OFF_FILE overrides the path): everything passes, nothing printed;
#   - no numeric PR (PR-less rows: cr* cut/release rows, l6dnsched, the lr local-sha form): passes, nothing printed;
#   - the tag stem matches a line of rr/headgate-allow.txt (L6_HEADGATE_ALLOW overrides; one bash regex per line, # comments):
#     passes with "HEADGATE-ALLOW <tag> <sha8> (allowlist: <pattern>)" (named diagnostic and red-before stems);
#   - the head read fails (gh rc != 0, timeout, empty or not "<40 hex> <STATE>"): passes with "HEADGATE-LOOKFAIL ..." (fail open);
#   - head == sha and OPEN: passes silently.
# Only headRefOid is compared, never the base: a stacked child whose base branch moved but whose own head did not is NOT stale.
# Every refusal and every lookfail appends one line to rr/headgate.log (L6_HEADGATE_LOG overrides):
#   "<UTC> HEADGATE-REFUSED pr=<PR> tag=<tag> old=<sha8> new=<head8> state=<state>" / "<UTC> HEADGATE-LOOKFAIL pr= tag= old= why=".
# The head is read the way the launcher's cur() does: gh pr view from the sample_project6 clone, under `timeout 20`
# (L6_HEADGATE_TIMEOUT_S, L6_HEADGATE_CLONE and L6_HEADGATE_GH override, for tests).
# In plain English: just before a row starts, ask GitHub whether its commit is still the change's latest one; if not, do not run it.
l6_headgate() {
  local p=${1:-} h=${2:-} t=${3:-} rr=/var/tmp/example-lane/rr af pat o rc now st why
  local lg=${L6_HEADGATE_LOG:-$rr/headgate.log} stem=${t%%[ -]*}
  [ -e "${L6_HEADGATE_OFF_FILE:-$rr/HEADGATE-OFF}" ] && return 0
  [[ "$p" =~ ^[0-9]{1,6}$ ]] || return 0
  af=${L6_HEADGATE_ALLOW:-$rr/headgate-allow.txt}
  if [ -r "$af" ]; then
    while IFS= read -r pat || [ -n "$pat" ]; do
      pat=${pat%%[[:space:]]#*}; pat=${pat%"${pat##*[![:space:]]}"}; pat=${pat#"${pat%%[![:space:]]*}"}
      [ -n "$pat" ] && [[ "$pat" != \#* ]] || continue
      if [[ "$stem" =~ $pat ]]; then echo "HEADGATE-ALLOW $t ${h:0:8} (allowlist: $pat)"; return 0; fi
    done < "$af"
  fi
  o=$(cd "${L6_HEADGATE_CLONE:-/home/reviewer/src/sample_project6}" 2>/dev/null && timeout "${L6_HEADGATE_TIMEOUT_S:-20}" ${L6_HEADGATE_GH:-gh} pr view "$p" --json headRefOid,state -q '.headRefOid+" "+.state' 2>/dev/null </dev/null); rc=$?
  o=$(printf '%s' "$o" | head -n 1)
  if [ $rc != 0 ] || ! [[ "$o" =~ ^([0-9a-f]{40})\ (OPEN|MERGED|CLOSED)$ ]]; then
    why="gh rc=$rc answer '${o:0:60}'"; [ $rc = 124 ] && why="gh timeout ${L6_HEADGATE_TIMEOUT_S:-20} s"
    echo "HEADGATE-LOOKFAIL $t ${h:0:8} #$p: $why; launching as given"
    echo "$(date -u +%FT%TZ) HEADGATE-LOOKFAIL pr=$p tag=$t old=${h:0:8} why=$why" >> "$lg" 2>/dev/null
    return 0
  fi
  now=${BASH_REMATCH[1]}; st=${BASH_REMATCH[2]}
  [ "$now" = "$h" ] && [ "$st" = OPEN ] && return 0
  echo "HEADGATE-REFUSED $t ${h:0:8} #$p: head now ${now:0:8} $st"
  echo "$(date -u +%FT%TZ) HEADGATE-REFUSED pr=$p tag=$t old=${h:0:8} new=${now:0:8} state=$st" >> "$lg" 2>/dev/null
  return 3
}
# l6_headgate_pr <runner's _obp> "<tag> <hint>" <head40>: prints the PR the headgate checks, or nothing (PR-less row). The runners'
# own derivation (rule 4, overbudget.sh: L6_PLACE_PR, else L6_HEADCHECK word 1, else from the tag/hint) with three guards:
#   1. a tag stem starting "cr" or "l6dnsched" is PR-less BY DESIGN (cut, release, scheduled and deny-audit rows): nothing, whatever
#      digits the stem, the hint or the environment carry;
#   2. "-" (rawgate's L6_PLACE_PR) is an explicit "no PR": nothing;
#   3. an explicit PR whose companion head (L6_PLACE_HEAD for L6_PLACE_PR, word 2 of L6_HEADCHECK) names ANOTHER sha is a stale
#      export (okhead exports L6_PLACE_PR into the launcher's shell, so a later lr row inherits it): ignored, the tag rules decide.
# Tag rules, as overbudget.sh: cover<PR>/gated<PR>/gatednx<PR> then a non-digit or the end; else "#<PR>" in the hint; else the
# stem's last 5 digits (followed only by letters).
l6_headgate_pr() {
  local p=${1:-} t=${2:-} h=${3:-} tag stem ch
  tag=${t%%[ ]*}; stem=${tag%%-*}
  case "$stem" in cr*|l6dnsched*) return 0;; esac
  [ "$p" = - ] && return 0
  if [[ "$p" =~ ^[0-9]{4,6}$ ]]; then
    if [ -n "${L6_PLACE_PR:-}" ]; then ch=${L6_PLACE_HEAD:-}; else ch=${L6_HEADCHECK:-}; ch=${ch#* }; ch=${ch%% *}; [ "$ch" = "${L6_HEADCHECK:-}" ] && ch=; fi
    if [ -z "$ch" ] || [ "$ch" = "$h" ]; then echo "$p"; return 0; fi
  fi
  if [[ "$tag" =~ ^(cover|gated)(nx)?([0-9]{4,6})([^0-9]|$) ]]; then echo "${BASH_REMATCH[3]}"
  elif [[ "$t" =~ \#([0-9]{4,6}) ]]; then echo "${BASH_REMATCH[1]}"
  elif [[ "$stem" =~ ([0-9]{5})[a-z]*$ ]]; then echo "${BASH_REMATCH[1]}"
  fi
  return 0
}

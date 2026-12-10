gate_launched() { local p=$1 h8=$2 H=$3 g=$4 f a
  compgen -G "$RR/launch/cover${p}g$(printf '%s' "$g" | md5sum | cut -c1-4)-$h8-*.json" >/dev/null && return 0
  for f in "$RR"/launch/*-"$h8"-*.json; do [ -e "$f" ] || continue; grep -qF "\"sha\": \"$H\"" "$f" || continue
    a=$(grep -o '"args": "[^"]*"' "$f"); a=${a#\"args\": \"}; a=${a%\"}; a=${a//'\\ '/ }; case " $a " in *" $g "*) return 0;; esac
    # -54 10 Dec (XO; observer ruling): a v2 tests-lane row (queue-X-l1-rows-run.sh, tlg-v2: its args carry the step as
    # "T:check-tests-lane|<cmd>", JSON-escaped in the record: a backslash or the bar follows the label) runs the check-tests-lane gate at this head; it
    # credits that gate like a cover record, so a held marker stops re-queuing a whole-crate cover (#86119, #86170, #86124).
    if [ "$g" = scripts/check-tests-lane.sh ]; then case " $a " in *" T:check-tests-lane"['\|']*) return 0;; esac; fi; done; return 1; }

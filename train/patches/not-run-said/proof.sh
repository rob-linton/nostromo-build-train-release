#!/usr/bin/env bash
# proof.sh <runner dir old> <runner dir new>: the real run.sh and the real step, with a stand-in for the lane and for the disk and symbol helpers.
# Same exit code and same result code for every way the lane can end; the new one ends with the NOT RUN line.
set -u; bad=0
one() { # runner-dir lane-rc verdict -> "exit|step rc|last line"
  local t; t=$(mktemp -d); mkdir -p "$t/repo/scripts" "$t/repo/backend" "$t/repo/.github/full-run" "$t/repo/.github/workflows" "$t/home"
  cp -r "$1"/. "$t/repo/.github/full-run/"; cp "$1/steps.main.txt" "$t/repo/.github/full-run/steps.txt"; cp "$1/rest.yml" "$t/repo/.github/workflows/full-run-rest.yml"
  printf '#!/usr/bin/env bash\n:\n' > "$t/repo/.github/full-run/symbols.sh"
  printf '#!/usr/bin/env bash\necho "FULL-SURFACE VERDICT=%s"\nexit %s\n' "$3" "$2" > "$t/repo/scripts/full-surface-classification-lane.sh"
  git -C "$t/repo" init -q; git -C "$t/repo" -c user.name=x -c user.email=x@example.invalid commit -q --allow-empty -m x
  HOME=$t/home GITHUB_STEP_SUMMARY=$t/sum timeout 60 bash "$t/repo/.github/full-run/run.sh" full-surface > "$t/out" 2>&1 < /dev/null; local rc=$?
  printf '%s|%s|%s|%s\n' "$rc" "$(cut -f1 "$t/home/demo/res-full-surface.tsv" | tr '\n' ,)" "$(tail -n 1 "$t/out" | cut -c1-32)" "$(grep -c 'NOT RUN: release half' "$t/sum")"
}
while IFS='~' read -r lrc v; do
  o=$(one "$1" "$lrc" "$v"); n=$(one "$2" "$lrc" "$v"); same=no; [ "${o%%|*}" = "${n%%|*}" ] && [ "$(cut -d'|' -f2 <<< "$o")" = "$(cut -d'|' -f2 <<< "$n")" ] && same=yes
  [ $same = yes ] && [[ "$n" == *"|NOT RUN: release half"* ]] || bad=1
  echo "lane rc=$lrc ${v:0:46}: old $o  new $n  same result: $same"
done <<'X'
2~PARTIAL arms=debug:pass,release:skipped reason=debug-only
1~FAIL arms=debug:red(failing-target=x),release:skipped reason=x
2~HELD arms=debug:held,release:skipped reason=low-memory
0~PASS arms=debug:pass,release:pass
X
echo "PROOF $([ $bad = 0 ] && echo PASS || echo FAIL)"

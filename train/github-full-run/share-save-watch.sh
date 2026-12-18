#!/usr/bin/env bash
# Hand check until release 44 is cut (the observer's request, 18 Dec 2026 11:34 AEDT; the observer stops it at the cut).
# After a main merge that touches routes/files.rs, sampleci-nas writeback_stream.rs or the share-save test file itself, run that
# one sample_storage-api test file at main's tip as a one-step GitHub run (fullrun.py only, Ubuntu 26.04), and report each ended
# run once. It gates, holds and re-queues nothing. Called by the optimiser session every 15 min; prints lines for it to relay:
#   STARTED <tip> run <id> merges: <subjects since the last run>   RESULT <tip> run <id> GREEN|RED <n passed>/<n failed> ...
#   nothing when there is nothing to do. One run at a time: a newer tip waits for the running one, then runs at the newest.
# State: $SSW_STATE (default /var/tmp/optimiser-share-save): last (the tip last run or seen), run (id tip of the run going).
set -u
here=$(cd "$(dirname "$0")" && pwd); repo=${FULLRUN_PRODUCT_REPO:-/home/reviewer/src/sample_project6}
S=${SSW_STATE:-/var/tmp/optimiser-share-save}; mkdir -p "$S"
WATCH='backend/crates/sample_project-api/src/routes/files.rs backend/crates/sampleci-nas/src/writeback_stream.rs backend/crates/sample_storage-api/tests/pr_2026_12_18_share_save_of_a_waiting_file_tests.rs'
STEP='st-share-save|../scripts/test-lane.sh cargo test --locked -p sample_storage-api --features s3,azure,monoio-storage,block_compression_zstd,parquet-select,test-hooks --test pr_2026_12_18_share_save_of_a_waiting_file_tests --no-fail-fast -- --test-threads=1'
GH=ExampleOrg/sample_project
# 1. a run that has ended: report it once
if [ -s "$S/run" ]; then
  read -r id tip < "$S/run"
  st=$(gh run view "$id" -R $GH --json status,conclusion -q '"\(.status) \(.conclusion)"' 2>/dev/null) || exit 0
  case "$st" in completed*)
    j=$(gh run view "$id" -R $GH --json jobs -q '.jobs[0].databaseId' 2>/dev/null)
    log=$(gh run view -R $GH --job "$j" --log 2>/dev/null | sed 's/\x1b\[[0-9;]*m//g')
    tr=$(grep -m1 -oE 'test result: [A-Za-z]+\. [0-9]+ passed; [0-9]+ failed' <<<"$log")
    fl=$(awk '/failures:$/{buf=""; f=1; next} f&&/test result:/{f=0} f{buf=buf"\n"$0} END{print buf}' <<<"$log" | grep -oE ' {4}[a-z_0-9]+$' | tr -d ' ' | paste -sd ' ' -)   # the last failures: block (one or two print)
    v=RED; [[ "$tr" == *" 0 failed"* ]] && [[ "$st" == *success ]] && v=GREEN; [ -z "$tr" ] && v="NO-RESULT ($st)"
    echo "RESULT ${tip:0:10} run $id $v: ${tr:-no test result line}${fl:+; failed: $fl}"
    : > "$S/run";;
  *) exit 0;; esac
fi
# 2. a new tip that touches the watched files: start one run
git -C "$repo" fetch -q origin main || exit 0
tip=$(git -C "$repo" rev-parse origin/main); last=$(cat "$S/last" 2>/dev/null)
[ -n "$last" ] || { echo "$tip" > "$S/last"; echo "SEEDED ${tip:0:10}: the next touching merge starts a run"; exit 0; }
[ "$tip" = "$last" ] && exit 0
hits=$(git -C "$repo" log --format='%h %s' "$last..$tip" -- $WATCH | cut -c1-90 | paste -sd ';' -)
[ -n "$hits" ] || { echo "$tip" > "$S/last"; exit 0; }
[ -s "$S/run" ] && exit 0
o=$(python3 "$here/fullrun.py" only main "$tip" "ss-${tip:0:8}" --os 26.04 --step "$STEP" 2>&1 | grep -E '^PUSHED' | tail -1)
id=$(grep -oE 'run [0-9]+' <<<"$o" | awk '{print $2}')
[ -n "$id" ] || { echo "START-FAILED ${tip:0:10}: ${o:-fullrun.py gave no PUSHED line}"; exit 0; }
echo "$id $tip" > "$S/run"; echo "$tip" > "$S/last"
echo "STARTED ${tip:0:10} run $id merges touching the files since ${last:0:10}: $hits"

# bo.sh <sha8> <bundle> <branch> "<title>" <body> "<hold|->": fetch the bundle, open the PR (hold, or none with -). L6 26 Dec
cd /home/reviewer/src/sample_project6; L=$(git bundle list-heads "$2" | grep "^$1" | head -1); [ -n "$L" ] || { echo "NOT-IN-BUNDLE $1"; exit 1; }
timeout 60 git fetch -q --no-write-fetch-head "$2" "+${L#* }:refs/l6o/bo-$1" || exit 1; H=${L%% *}
sed -E 's/^TITLE: .*//' "$5" > /tmp/lane_six/bob-$1.md; grep -qiE 'claude|anthropic' <(grep -viE '\.claude/' /tmp/lane_six/bob-$1.md) && { echo "NAMES-AI $1:"; grep -niE 'claude|anthropic' /tmp/lane_six/bob-$1.md | cut -c1-200; exit 1; }
if [ "$6" = - ]; then bash /tmp/lane_six/opn.sh $H "$3" "$4" /tmp/lane_six/bob-$1.md; else bash /tmp/lane_six/o2.sh $H "$3" "$4" /tmp/lane_six/bob-$1.md "$6"; fi

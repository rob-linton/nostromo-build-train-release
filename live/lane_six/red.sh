# red.sh <tag> : failing tests and first panic lines of one row, short. L6 26 Dec
bash /tmp/lane_six/rlog.sh 'cd ~/review_lane/detached; grep -aE "^ +(FAIL|TIMEOUT) |^test .*FAILED|panicked at|^ +(left|right):|^ +assertion|^error(\[|:)|^   --> |^NOT-FINISHED|SECURITY:|HARNESS" '$1'.log | grep -v "^grep" | cut -c1-230 | awk "!s[\$0]++" | head -'${2:-25}

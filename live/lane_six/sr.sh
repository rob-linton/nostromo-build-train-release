sr () 
{ 
    for p in "$@";
    do
        ( cd /tmp;
        timeout 60 python3 /var/tmp/lane-nine/autosign-l9.py $p --json > /tmp/lane_six/as-$p.json 2> /dev/null ) &
    done;
    wait;
    for p in "$@";
    do
        echo "$p $(sed -n '/": {/,/"arm"\|"green"/p' /tmp/lane_six/as-$p.json | tr -d '\n' | tr -s ' ' | sed 's/.*"verdict"/"verdict"/' | cut -c1-520)";
    done
}

mk () 
{ 
    N=$1 P=$2 sha=$3 st=$4 sl=$5;
    F=postcut-rows-$N.sh;
    { 
        echo "# L6 $(date -u +%FT%TZ): $P";
        sed -n '2,/^export SLOTPICK_CRIT=1$/p' postcut-rows-11250.sh;
        echo "( mapfile -t S < /tmp/lane_six/s-$st-${sha:0:8}.txt; lrs $sha $st $sl \"\${S[@]}\" </dev/null ) &";
        echo wait
    } > $F;
    bash -n $F && systemd-run --user --collect --unit=l6-launch-$N bash -c "bash /tmp/lane_six/$F > /var/tmp/l6rd/launch-$N.log 2>&1"
}

ao () 
{ 
    systemd-run --user --collect -p KillMode=process --unit=l6-ao-$1-$(date +%s) bash -c "cd /var/tmp/example-lane/rr && bash auto-one.sh $1 $2 main > /tmp/lane_six/ao2.$1 2>&1" 2>&1 | cut -c1-60
}

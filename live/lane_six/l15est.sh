# estimate the time window of each lane-15 test-lane block from durations printed after it (cargo Finished / libtest finished in)
cd /home/builduser/review_lane/detached
for g in "$@"; do f=$g.log; end=$(stat -c %Y $f)
  awk -v end=$end -v g=$g '
  function dur(s,  m,t){t=0; if (match(s,/[0-9]+m [0-9]+s/)){split(substr(s,RSTART,RLENGTH),m,/m |s/); t=m[1]*60+m[2]} else if (match(s,/in [0-9.]+s/)){t=substr(s,RSTART+3,RLENGTH-4)+0} return t}
  {L[NR]=$0}
  /Finished .* in |test result: .*finished in /{D[NR]=dur($0)}
  /lane 15 torn down/{H[++h]=NR}
  END{ for(i=1;i<=h;i+=2){a=H[i]; b=H[i+1]; after=0; within=0
        for(n in D){ if(n+0>b) after+=D[n]; else if(n+0>a && n+0<=b) within+=D[n] }
        e=end-after; s=e-within; printf "%s block lines %d-%d est %s .. %s (durations after %ds, within %ds)\n", g,a,b,strftime("%H:%M:%SZ",s,1),strftime("%H:%M:%SZ",e,1),after,within } }' $f
done

cd /home/builduser/review_lane/detached
for g in "$@"; do f=$g.log; end=$(stat -c %Y $f)
  awk -v end=$end -v g=$g '
  function dur(s,  m,t){t=0; if (match(s,/[0-9]+m [0-9]+s/)){split(substr(s,RSTART,RLENGTH),m,/m |s/); t=m[1]*60+m[2]} else if (match(s,/in [0-9.]+s/)){t=substr(s,RSTART+3,RLENGTH-4)+0} return t}
  /Finished .* in /{F[NR]=dur($0)} /test result: .*finished in /{R[NR]=dur($0)}
  /lane 15 torn down/{H[++h]=NR}
  END{ for(i=2;i<=h;i+=2){b=H[i]; fa=0; ra=0; for(n in F) if(n+0>b) fa+=F[n]; for(n in R) if(n+0>b) ra+=R[n];
        e=end-fa-ra/2; printf "%s lane-15 run ending at line %d: end <= %s (cargo after %ds, tests after %ds/2)\n", g,b,strftime("%H:%M:%SZ",e,1),fa,ra } }' $f
done

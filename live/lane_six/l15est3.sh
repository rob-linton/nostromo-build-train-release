cd /home/builduser/review_lane/detached
while read -r g st; do f=$g.log; end=$(stat -c %Y $f)
  awk -v end=$end -v st=$st -v g=$g '
  function dur(s,  m,t){t=0; if (match(s,/[0-9]+m [0-9]+s/)){split(substr(s,RSTART,RLENGTH),m,/m |s/); t=m[1]*60+m[2]} else if (match(s,/in [0-9.]+s/)){t=substr(s,RSTART+3,RLENGTH-4)+0} return t}
  /Finished .* in /{if(!((stp,$0) in S)){S[stp,$0]=1; F[NR]=dur($0)}} /test result: .*finished in /{if(!((stp,$0) in S)){S[stp,$0]=1; R[NR]=dur($0)}}
  /^== rc=/{E[++e]=NR; stp++}
  /lane 15 torn down/{H[++h]=NR}
  END{ for(i=2;i<=h;i+=2){b=H[i]; p=0; for(j=1;j<=e;j++) if(E[j]<b) p=E[j];
        bf=0; af=0; for(n in F){ if(n+0<=p) bf+=F[n]; else if(n+0>b) af+=F[n] } br=0; ar=0; for(n in R){ if(n+0<=p) br+=R[n]; else if (n+0>b) ar+=R[n] }
        printf "%s lane-15 run (step after line %d): start >= %s, end <= %s\n", g,p,strftime("%H:%M:%SZ",st+bf+br,1),strftime("%H:%M:%SZ",end-af-ar,1) } }' $f
done

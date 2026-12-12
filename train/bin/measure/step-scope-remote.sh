cd ~/review_lane/detached || exit 1
find . -maxdepth 1 -name '*.log' -newermt '-26 hours' -printf '%f\n' | while read f; do
 awk -v tag="${f%.log}" '
  { if (seen[$0]++) next }
  /^test result:/ { for(i=1;i<=NF;i++){ if($(i+1) ~ /^passed;?$/) p+=$i; if($(i+1) ~ /^failed;?$/) fl+=$i; if($(i+1)=="filtered") ft+=$i } }
  /Finished `[a-z]+` profile.* in / { s=$NF; t=0; n=split($0,a," in "); x=a[n]; if (x ~ /m/) { split(x,b,"m"); t=b[1]*60; sub(/^ */,"",b[2]); sub(/s$/,"",b[2]); t+=b[2] } else { sub(/s$/,"",x); t=x+0 } ct+=t }
  /^ *Compiling / { nc++ }
  /^== rc=/ { lab=$3; printf "%s\t%s\t%d\t%d\t%d\t%.0f\t%d\n", tag, lab, p, fl, ft, ct, nc; p=0; fl=0; ft=0; ct=0; nc=0; delete seen }
 ' "$f"
done

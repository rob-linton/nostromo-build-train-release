cd ~/review_lane/detached || exit 1
grep -lE '^== rc=[1-9]' $(find . -maxdepth 1 -name '*.log' -newermt '-26 hours' -printf '%f\n') 2>/dev/null | while read f; do
 awk -v tag="${f%.log}" '
  { if (seen[$0]++) next }
  /^test .* \.\.\. FAILED$/ { n=$2; fails[n]=1 }
  /^---- .* stdout ----$/ { n=$2; fails[n]=1 }
  /^error(\[E[0-9]+\])?: / { e=$0; gsub(/\t/," ",e); errs[substr(e,1,90)]=1 }
  /^== rc=/ { rc=substr($2,4); lab=$3
     if (rc!="0") { o=""; for (k in fails) o=o k ","; x=""; for (k in errs) x=x k "|"; printf "%s\t%s\t%s\t%s\t%s\n", tag, lab, rc, o, x }
     delete fails; delete errs }
 ' "$f"
done

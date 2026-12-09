# grade-remote.sh: runs ON a build host via bh.sh; TAGS set by the caller. One line per tag, read only.
cd ~/review_lane/detached || exit 1
for t in $TAGS; do
  f=$t.log; [ -f "$f" ] || { echo "$t | NO-LOG"; continue; }
  e=$(grep -a '^DETACHED-END' "$f" | tail -n 1 | awk '{print $2}')
  [ -n "$e" ] || e=RUNNING
  end=$(grep -a '^DETACHED-END' "$f" | tail -n 1 | grep -oE 'utc=[0-9T:-]+' | cut -c16-23)
  bad=$(grep -a '^== rc=' "$f" | sort -u | grep -v '^== rc=0 ' | sed 's/^== //' | tr '\n' ' ')
  nok=$(grep -a '^== rc=0 ' "$f" | sort -u | wc -l)
  tr=$(grep -aE '^test result:' "$f" | sort -u | awk '{p+=$4; f+=$6} END {if (NR) printf "cargo p=%d f=%d", p, f}')
  fl=$(grep -aoE '\+[0-9]+( ~[0-9]+)?( -[0-9]+)?: (All tests passed!|Some tests failed\.)' "$f" | tail -n 1)
  an=$(grep -aoE '(No issues found!|[0-9]+ issues? found\.)' "$f" | tail -n 1)
  v=$(grep -aoE '(RED-SHOWN|RED-NOT-SHOWN|NAMES-PASSED|NAMES-MISSING) [a-z]+=[0-9/]+|NOT-(FAILED|ok) [a-z_0-9]+|NOFULL[^:]*|LAB-ONLY-STAYS-ON-HOST' "$f" | sort -u | tr '\n' ' ')
  gv=$(grep -a '^GATEEV-VERDICT' "$f" | sed 's/ last=.*//' | sort -u | awk '{for(i=1;i<=NF;i++){if($i~/^rc=/)r=$i}; if(r!="rc=0")b++; n++} END {if (n) printf "gates=%d nonzero=%d", n, b}')
  fr=$(grep -aE '\[floor\]' "$f" | sort -u | grep -c 'NOT-COVERED' ; true)
  fl2=$(grep -aE '\[floor\]' "$f" | sort -u | grep -vE ' 0 NOT-COVERED' | head -n 1 | cut -c1-80)
  echo "$t | $e $end | ok=$nok ${bad:+BAD: $bad}| $tr $fl $an $gv $v ${fl2:+FLOOR: $fl2}"
done

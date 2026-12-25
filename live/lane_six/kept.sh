cd ~/review_lane/keep/l4-move; mkdir -p ~/review_lane/keep/l4-move-read; OUT=~/review_lane/keep/l4-move-read/answers.txt; : > $OUT
tab(){ sed -n "/^COPY public\.$2 /,/^\\\\\./p" $1/database.sql; }
{ for e in l8cl-1-1 l8cl-1-4 l8cl-2-5; do echo "##### $e"; ls $e | head -20
 for x in $(head -2 /tmp/no-$e.txt); do d=$(dirname $x); k=$(basename $d); v=$(echo $k | sed -E 's/(.{8})(.{4})(.{4})(.{4})(.{12})/\1-\2-\3-\4-\5/')
  echo "== version $v  uri $d"; echo "-- files on disk"; find $e -path "*$k*" -type f -printf '%TH:%TM:%TS %s %p\n' | sort
  echo "-- file_versions"; tab $e file_versions | grep "$v" | cut -f1-3,4,10-13,20 
  echo "-- file"; f=$(tab $e file_versions | grep "^$v" | cut -f2); tab $e files | grep "^$f" | cut -c1-420
  echo "-- every table that names the version or uri"; awk -v a="$v" -v b="$k" '/^COPY public\./{t=$2} index($0,a)||index($0,b){n[t]++; if(n[t]<=2) print t": "substr($0,1,420)} END{for(t in n) print "count",t,n[t]}' $e/database.sql
 done; echo "-- tables with owed or delete or migration in the name:"; grep -aoE "^COPY public\.[a-z_]*(owed|delet|migrat|shard|chunk)[a-z_]* " $e/database.sql | while read a t r; do echo "$t rows $(( $(tab $e ${t#public.} | wc -l) - 2 ))"; done; tab $e library_migration_state; echo "-- generations in the placement table"; tab $e ec_shard_placement | sed '1d;$d' | awk -F'\t' '{n[$6" gen"$NF" "$13]++} END{for(i in n) print n[i],i}'
done; } >> $OUT 2>&1; wc -l $OUT; head -120 $OUT | cut -c1-430

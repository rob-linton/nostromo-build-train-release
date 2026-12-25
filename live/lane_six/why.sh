# why.sh <PR>... : ALL refusal lines of the last FULL signer read of each PR. L6 26 Dec
L=/var/tmp/lane-nine/autosign-timer.log
for p in "$@"; do echo "=== $p"; tail -n 20000 $L | tac | awk -v p="#$p " 'index($0,p)==1{if(buf ~ /unchanged since/ && !done1){done1=1} ; print buf $0; exit} /^#|^==|^GRADE-TIME/{buf="";next} {buf=$0 "\n" buf}' | grep -E "^   (T|R|A|M|P|N|H|L9|C|NX|FEATURE|\(cont)" | grep -v 'A-UNION' | cut -c1-330; done

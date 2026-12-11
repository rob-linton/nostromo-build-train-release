BEGIN{on=1}
/^-- tail$/ {on=0; next}
/^== rc=/ {printf "%s results=%d passed=%d nextest=%d/%d flutter=%d pyunit=%d\n", $0, n, p, nr, np, fl, py; n=0; p=0; nr=0; np=0; fl=0; py=0; on=1; next}
on && /^test result:/ {n++; p+=$4}
/Summary \[.*\] [0-9]+ tests? run: [0-9]+ passed/ {match($0,/[0-9]+ tests? run/); nr=substr($0,RSTART,RLENGTH)+0; match($0,/run: [0-9]+ passed/); np=substr($0,RSTART+5,RLENGTH-12)+0}
/\+[0-9]+: All tests passed!/ {match($0,/\+[0-9]+:/); v=substr($0,RSTART+1,RLENGTH-2)+0; if(v>fl)fl=v}
/^Ran [0-9]+ tests?/ {py=$2+0}

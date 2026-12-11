BEGIN{on=1}
/^-- tail$/ {on=0; next}
/^== rc=/ {printf "%s results=%d passed=%d\n", $0, n, p; n=0; p=0; on=1; next}
on && /^test result:/ {n++; p+=$4}

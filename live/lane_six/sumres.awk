/^-- tail$/ {on=0; next}
/^== rc=/ {print; on=1; next}
on && /^test result:/ {n++; p+=$4; f+=$6; if ($3!="ok.") bad++}
on && /Summary \[/ {print "  " $0}
END {printf "results=%d passed=%d failed=%d notok=%d\n", n, p, f, bad}

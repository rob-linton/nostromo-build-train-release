eval "$(sed -n '1,/^M=/p' /tmp/lane_six/pushes-0850.sh | grep -v '^M=')"; X=/var/tmp/xo-handoff; L=/tmp/lane_six; Z=$X/l2-mains-1224
be(){ local o; o=$(kw "$2"); [ "$o" = "kw=0 em=0" ] && gh pr edit $1 -R ExampleOrg/sample_project --body-file "$2" >/dev/null && echo "BODY #$1" || echo "BODY-REFUSED #$1 $o"; X=/var/tmp/xo-handoff; Z=$X/l2-mains-1224; }
nn(){ nd "$@"; X=/var/tmp/xo-handoff; Z=$X/l2-mains-1224; echo "NUM ${1:0:8}=$N"; }
eval "$(declare -f nn | sed "1s/nn/nn0/")"; nn(){ nn0 "$@"; gh pr ready $N -R ExampleOrg/sample_project 2>&1 | tail -1; }   # L6 25 Dec: a draft makes the launcher refuse chat and analyzer steps

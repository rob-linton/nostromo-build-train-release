cd /var/tmp/l6-joined; git add -A; git -c user.name=L6 -c user.email=l6@invalid -c core.hooksPath=/dev/null commit -q --no-verify -m "scratch joined tree: hand join"; git log -1 --format=%h

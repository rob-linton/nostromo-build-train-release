#!/bin/bash
# usage: test.sh <precheck-doclinks.sh>. A git stub counts the unpackings; the real repository is only read.
set -u; S=$(readlink -f "$1"); T=$(mktemp -d); export DOCLINKS_CACHE=$T/cache; mkdir -p $T/bin; G=$(command -v git); M=$($G -C /home/reviewer/src/sample_project6 ls-remote origin refs/heads/main | cut -f1)
cat > $T/bin/git <<X
#!/bin/bash
if [ "\$1" = archive ]; then echo x >> $T/n; [ -e $T/broken ] && { $G "\$@" | head -c 3000000; exit 1; }; fi
exec $G "\$@"
X
chmod +x $T/bin/git; f=0; ok(){ [ "$2" = "$3" ] && echo "  ok   $1" || { echo "  FAIL $1: got [$2] want [$3]"; f=1; }; }
r(){ : > $T/n; PATH=$T/bin:$PATH nice -n 19 bash $S 2>&1 | tail -1; }
touch $T/broken; x=$(r); ok "a half-unpacked tree gives no number" "$x" "COULD-NOT-LOOK main"; ok "and nothing is kept" "$(ls $T/cache 2>/dev/null | wc -l)" 0; rm $T/broken
a=$(r); na=$(wc -l < $T/n); b=$(r); nb=$(wc -l < $T/n)
[[ "$a" =~ ^DOCLINKS\ main\ [0-9a-f]{8}\ broken=[0-9]+$ ]] && ok "main is counted" y y || ok "main is counted" "$a" "a count"
ok "the first call unpacks once" "$na" 1; ok "the second call unpacks nothing" "$nb" 0; ok "and says the same" "${b##* }" "${a##* }"
t=$(ls $T/cache | head -1); echo "junk" > $T/cache/${t:-x}; c=$(r); ok "a kept line that is no number is looked at again" "$(wc -l < $T/n) ${c##* }" "1 ${a##* }"
rm -rf "${T:?}"; [ $f = 0 ] && echo PASS || { echo FAILED; exit 1; }

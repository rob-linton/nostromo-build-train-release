set -u; cd ~; date -u +%T
IDS="$*"
S=/home/builduser/review_lane-3/remote-target-l6
for i in $IDS; do r=/home/builduser/review_lane-$i; U=${i^^}; [ -e $r/remote-target-l6 ] && { echo "HAVE $i"; continue; }
 mkdir -p $r/remote-wt; touch $r/.remote-clone.lock; for l in ~/locks/BUILD-VM-IN-USE-$U.lock ~/locks/BUILD-VM-IN-USE-$U.lock.edit; do [ -e $l ] || { : > $l; chmod 666 $l; }; done
 [ -d $r/remote-clone ] || git clone -q --shared /home/builduser/sample_project $r/remote-clone || { echo "CLONE-FAIL $i"; continue; }
 t=$r/seed-tmp; rm -rf "$r/seed-tmp"; mkdir -p $t/debug/deps; cp -p $S/CACHEDIR.TAG $t/ 2>/dev/null
 cp -a $S/debug/build $S/debug/.fingerprint $t/debug/ || { echo "COPY-FAIL $i"; continue; }
 (cd $S/debug/deps && find . -maxdepth 1 -type f \( -name "*.rlib" -o -name "*.rmeta" -o -name "*.so" -o -name "*.d" \) -print0 | xargs -0 cp -a -t $t/debug/deps) || { echo "COPY-FAIL $i"; continue; }
 mv $t $r/remote-target-l6; echo "MADE $i $(du -sm $r | cut -f1)MB $(date -u +%T)"
done; date -u +%T; echo MK64-DONE

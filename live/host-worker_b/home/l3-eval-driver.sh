set -u
cd $HOME/l3-eval2b && timeout 10800 bash run.sh > run.log 2>&1; echo "2b rc=$? $(date -u +%H:%MZ)" >> $HOME/l3-eval-driver.log
cd $HOME/l3-evalwv && timeout 10800 bash run.sh > run.log 2>&1; echo "wv rc=$? $(date -u +%H:%MZ)" >> $HOME/l3-eval-driver.log

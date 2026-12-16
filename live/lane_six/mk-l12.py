import sys
G=sys.argv[1]; n={'browser_':int(sys.argv[2]),'tier':int(sys.argv[3]),'boundary_':int(sys.argv[4])}
M='pr_2026_12_16_chat_reads_level_sweep_tests::'
def step(name,filt,raw,bar,red=None):
    tail=(f'echo "PASSED=$n bar={bar}"; [ "$n" -ge {bar} ] || r=1; exit $r )' if red is None else
          f'f=$(grep -aE "^test result:" $R | grep -oE "[0-9]+ failed" | awk "{{s+=\\$1}} END {{print s+0}}"); echo "RED-EXPECTED passed=$n failed=$f want {bar}/{red}"; [ "$n" = {bar} ] && [ "$f" = {red} ] )')
    return (f'T:{name}|( D=$HOME/review_lane/raw/named; mkdir -p $D; R=$D/{raw}.out; export SAMPLECI_TEST_REQUIRE_PREREQS=1; @TL@ cargo test --locked --no-fail-fast -p sample_project-api --test api_23 -- {filt} --test-threads=1 > $R 2>&1; r=$?; echo "RAW=$R rc=$r"; '
     "grep -aE '^ *Running |^test result:|SELF-SKIP|OPT-IN|HARNESS|PREMISE|^    pr_2026' $R | cut -c1-240 | sort -u | head -n 60; grep -aE -A8 '^error' $R | cut -c1-220 | head -n 80; grep -aE -A14 'panicked at' $R | cut -c1-400 | head -n 160; "
     "n=$(grep -aE '^test result:' $R | grep -oE '[0-9]+ passed' | awk '{s+=$1} END {print s+0}'); "+tail)
g=G[:8]
open('/tmp/lane_six/s-lxga.txt','w').write('\n'.join([step('chat-reads-browser',M+'browser_',f'lxga-browser-{g}',n['browser_']),step('chat-reads-boundary',M+'boundary_',f'lxga-boundary-{g}',n['boundary_']),step('chat-reads-tier1-list',f'{M}tier1_ {M}the_list_',f'lxga-tier1-{g}',n['tier'])])+'\n')
open('/tmp/lane_six/s-lxra.txt','w').write('\n'.join([step('chat-reads-boundary-cut',M+'boundary_','lxra-boundary-fa4a08de',n['boundary_']),step('chat-reads-browser-red-expected',M+'browser_','lxra-browser-fa4a08de',n['browser_']-6,6)])+'\n')

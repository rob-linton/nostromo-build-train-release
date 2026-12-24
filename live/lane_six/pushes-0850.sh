cd /home/reviewer/src/sample_project6; . /tmp/lane_six/ff-lib.sh; X=/var/tmp/xo-handoff; RR=/var/tmp/example-lane/rr
p(){ ff $1 $2 $3; X=/var/tmp/xo-handoff; [ "$(gh pr view $1 -R ExampleOrg/sample_project --json headRefOid -q .headRefOid)" = $3 ] && { echo "$(date -u +%FT%TZ) L6: head now ${3:0:8} (XO GO). $4 reader: $5" >> $RR/HOLD-$1.txt; gh pr edit $1 -R ExampleOrg/sample_project --add-label hold >/dev/null; } || echo "HEAD-WRONG $1"; }
# nd <head> <bundle> <base> <branch> <title> <body> <hold words> <reader>: new DRAFT with hold file and label
nd(){ kw "$6"; git fetch -q --no-write-fetch-head "$2" "+refs/heads/*:refs/l2sim/nd-${1:0:8}/*"; bash /tmp/lane_six/open-draft.sh "$1" "$2" "$3" "$4" "$5" "$6" | grep -E 'merge-tree|FAIL|https|EM|CLOS|AI-|BRANCH'
 N=$(gh pr list -R ExampleOrg/sample_project --head "$4" --json number -q '.[0].number'); [ -n "$N" ] || { echo "NOT-OPENED $4"; return; }; gh pr edit $N -R ExampleOrg/sample_project --add-label hold >/dev/null && echo "HOLD #$N at ${1:0:8} ($(date -u +%FT%TZ), L6, XO GO; DRAFT): $7 reader: $8" > $RR/HOLD-$N.txt; echo "NEW $N ${1:0:8} $4"; }
M="MUST-CONTAIN; no register edit any more; the observer by name; first wave after the resize."
nd 6f8fe05f811855f8ef6294791bd84a338669cd05 $X/l2-mains-1224/census-picture-door.bundle main PR/chat-census-judges-the-picture-door "test(chat): the chat-reach census judges the picture-text door with a Level 3 picture whose words name her file" $X/l2-mains-1224/census-picture-door-pr-body.md "cure of main's census red (test only). L9 or L7 by content, the observer by name, its row green, then it merges." L9
p 19064 $X/l1-19064-73598830.bundle 5d667425d13c72d37a88bc29df28bf7460970fb1 "$M" L7
p 19091 $X/l1-19091-78a89078.bundle 390c4bcb580a7222319c9aae8d4338957098199d "$M After #89064." L7
p 19100 $X/l1-19100-7cca8a0d.bundle a0707cfe367d50752224ea9e3733a6712d880516 "$M After #89064." L7
p 19138 $X/l1-19138-e5f618d0.bundle f9c1a9bc703dfb7fb129f62e39ffad60f7a78c28 "$M After #89064." L7
p 19137 $X/l1-19137-82155dde.bundle c91d0d16e4f72abc37a176b1992abd9a5b562347 "$M After #89100 and #89138." L9
p 19403 $X/l1-19403-a1e17949.bundle b98749536d43728f907d24d50f78827de4f57724 "$M Conflicts with main since #89015; takes main in once after #89137." L9
nd f807ffd08844afa3dd42dbc4f54958277eef5f55 $X/l1-new-demote-hides-825a476b.bundle PR/bulk-answer-hides-by-every-gate PR/admin-hidden-libraries-demote "fix(admin): the refusal to take away the administrator role tells no count of hidden libraries" $X/l1-new-demote-hides.body.md "MUST-CONTAIN, on #89403, the last of the #88983 stack; one row now (l6gg); takes main in once after #89137." L9
p 19055 $X/l1-19055-0b0dc86b.bundle 274948a180422b6c1486908c3c02cc662416ff08 "After #88810 (the tool_destructive count: 128 then). One row at #89094." L9
p 19058 $X/l1-19058-87d1e0bf.bundle f063dc639d5ccfc2906219f502b4986a6ef78581 "After #89055." L9
p 19077 $X/l1-19077-130bb842.bundle 0b7a36fdddc2d81ff3c424c3b12c9bebc9fd24e2 "After #89055 and #89058." L9
p 19094 $X/l1-19094-68a9f1a3.bundle efe21d8013033931c5f44dfd6a4c92635382190c "After #89077; the one row for the four (l6gh)." L9
nd b39064d5f3acc1746843a1990a2dd30806473158 $X/l2-mains-1224/access-words-2.bundle main PR/access-words-reader-and-editor "fix(chat): a share or grant card names the access level in the permissions panel's words" $X/l2-mains-1224/access-words-pr-body.md "L7 has read it, the observer has the words and pictures; green row." L7
nd f02a5ad1c66c70455d30d84adfa17a7eb15edca8 $X/l11-catalogue/l11-catalogue-93ae84a0.bundle PR/skills-make-me-a-skill PR/skills-catalogue "feat(chat): the assistant knows which skills it can use (S28.8, the catalogue)" $X/l11-catalogue/l11-catalogue-PRBODY.md "on #89333 and #88778, after #88780 with #88790; its server tests have never run, one row; takes main in at the end." L9
nd 6bf518c856ef9ad7af4dc4ddffe76bbcad0ab863 $X/l18-cluster-wizard-activate-daemons/l18-cluster-wizard-activate-daemons.bundle PR/s23-l18-words-british-german PR/cluster-wizard-activate-daemons "fix(cluster): the wizard's last button opens Activate daemons, as it says" $X/l18-cluster-wizard-activate-daemons/PR-BODY.md "on #89398; the observer's words, L7, green row." L7
nd 87bb4a8e10fe9d88ee391679488213242e06fc08 $X/l18-s23-b42-iceberg-pages/l18-s23-b42-iceberg-pages.bundle main PR/s23-l18-b42-iceberg-pages "fix(s23): L18 batch 42, the Iceberg tables pages to the screen standard" $X/l18-s23-b42-iceberg-pages/PR-BODY.md "layout only, 23 lines; L7, the observer's pictures, green row." L7
p 19321 $X/l15-s28-pictures-tier2-main3-ff.bundle 70347354bc0d1e8285b95890445ba355a500e0ae "After #88769; a row for its Rust." L9
p 19154 $X/l16-19154-44ad26f8.bundle a28b6ca49df6b5739d66c1e210f4fcca72f2ff3d "15 inventory lines; L7; no row." L7
echo PUSHES-DONE

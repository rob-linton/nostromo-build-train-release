p='/tmp/lane_six/b19352.md'; s=open(p).read(); n=0
def r(a,b):
    global s,n
    assert s.count(a)==1,(s.count(a),a[:60]); s=s.replace(a,b); n+=1
r("2. **The review lists named another chat's files and folders** (#89003, for #88928).","2. **The review lists named another chat's files and folders** (#89003; #89359; found by the census work of PR #88928).")
r("3. **The review lists named a higher file to a chat without raising it** (#89352, found by the census of #88888).","3. **The review lists named a higher file to a chat without raising it** (#89360; found by the census of #88888).")
i=s.index('(written first; the red run'); j=s.index('\n',i); s=s[:i]+"(red on the source before the cure, twice: 09e6bb8233, 11 tests, 2 failed; 8aaaf0bdd3, 12 tests, 4 failed. Seven doors named the Level 3 item and the chat stayed at Level 0; a failed record was served as 200 instead of 503.)"+s[j:]; n+=1
i=s.index('- `a_review_finding_or_a_colleagues_words'); j=s.index('\n',i); s=s[:j]+" Red in 8aaaf0bdd3 for the spill (Level 0, not 3). The typed-words half has no red run: the test stops at the spill."+s[j:]; n+=1
i=s.index('- `a_review_door_never_names_a_library_or_folder'); j=s.index('\n',i); s=s[:j]+" No red run (the build machine was full)."+s[j:]; n+=1
s=s.replace("### Docs owed\nNone.","### Docs owed\nTwo lines from #89003, for the daily docs pass: sample_projectApi `AutoClassification.md` (a chat's review queue follows the chats rule) and the NIST AC-4 evidence for the review doors (the chats rule and the record).",1); n+=1
k=s.find('Not covered (no run yet)'); assert k>0; k=s.rfind('\n',0,k)+1; s=s[:k]+"(Out of date: the cross-library summary, her queue, one item's detail and the label-request list have taken the chats rule since. Five POST doors do not: see \"Known\" above.)\n\n"+s[k:]; n+=1
open(p,'w').write(s); print('edits',n)

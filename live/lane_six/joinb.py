#!/usr/bin/env python3
# joinb.py <batch numbers> : L20's batches of 30 Dec as one commit on main -> refs/l6o/in-<8>, texts m-/b0-<8>, prints the openlist command (opens nothing)
import subprocess,sys
G='/home/reviewer/src/sample_project6'
P={
12:('ff63b6cd',['"View CA certificate" on the Cluster page opens the certificate, and closing it leads back to the page. One that cannot be read says so.','My libraries as a list: the heading "Name" stands over the names on a phone and a tablet too.','Storage page: a part with nothing to show leaves no gap of its own.'],
 ['`cluster_info_dashboard_test.dart`: the certificate that opens and the one that cannot be read, inside an app frame.','`library_list_phone_test.dart`: the heading over the names at 390 and 1280, on a touch device and on a computer.','`s23_l16_b46_storage_pages_test.dart`: the gap round a hidden part.','`itde_walk_test.dart` asks for the names under their heading, with no offset (screen standard 6.4).'],'1.2 6.4'),
13:('d67fe6a9',['Sensitivity label and retention policy, new and edit: when Save is refused, the form shows the reason, which stands at its top; the same reason a second time too.','Tables, on a phone: every link of the path is at least 48 by 48.','Storage, "Libraries using erasure coding": the dot stands on the middle of the library\'s line, also with the text enlarged.'],
 ['`s23_label_and_retention_marks_on_the_first_line_test.dart`: both forms at 390 and 1280.','`s23_l18_b42_test.dart`: the width of every path link on a phone.','`s23_l16_b45_replication_test.dart`: the dot with the text at 100 % and 200 %.'],'1.6 10.4 10.5'),
14:('a7c33bf7',['Headings inside cards and windows have the colour of the other headings in the Microsoft look, not that of a link.'],
 ['`s23_headings_are_no_links_test.dart`: three of the places at 390 and 1280, and one look through the whole source of the web app for a heading in a link\'s colour.'],'4.2 9.1'),
15:('b71e75b2',['Webhooks: in New and Edit webhook the plus stands level with its box, the slider is as wide as the fields and the names look alike; the window with the new secret keeps its width, and the question before a deletion is as wide as the other questions.'],
 ['`s23_webhook_windows_test.dart`: the four windows at 390 and 1280, and the form at 200 % text.'],'1.2 1.5 2.2 2.8 3.8 5.1 6.2 10.4'),
16:('2cca5c78',['The sliders for the sampling ratio and for the declared device trust are as wide as the fields, and the device trust window has the frame of the other forms.'],
 ['`s23_sliders_as_wide_as_the_fields_test.dart`: a press on the rendered slider, at 390 and 1280.'],'2.2 5.1 6.2 10.4'),
17:('2f8e8b10',['Storage, Replication: every card heading has one look and the cards stand 24 apart, also with another location and with the "Since last view" card. Without traffic the chart no longer shows the same number on several lines of its axis; below four units it has one step for each whole unit.'],
 ['Two new files for the Replication page: eight page tests at 390 and 1280, and three for the scale of the chart.'],'4.2 5.1')}
def g(*a): 
    r=subprocess.run(['git','-C',G,*a],capture_output=True,text=True)
    if r.returncode: sys.exit('git '+' '.join(a)+'\n'+r.stdout+r.stderr)
    return r.stdout.strip()
import textwrap
N=[int(x) for x in sys.argv[1:]]; g('fetch','-q','--refmap=','--no-write-fetch-head','origin','+refs/heads/main:refs/l6o/mainnow'); r=t=g('rev-parse','refs/l6o/mainnow')
for n in N:
    h=g('rev-parse','refs/l6o/in-'+P[n][0]); x=g('merge-tree','--write-tree','--merge-base='+h+'~1',t,h).split('\n')[0]; t=g('commit-tree',x,'-p',r,'-m','joined')
k=t[:8]; g('update-ref','refs/l6o/in-'+k,t)
title='fix(web): forms, windows and headings of the admin pages follow the screen standard; the certificate window and the reason of a refused Save'
if len(title)>120: title='fix(web): the certificate window, the reason of a refused Save, and forms and headings after the screen standard'
pts=[p for n in N for p in P[n][1]]; tst=[p for n in N for p in P[n][2]]; rules=sorted({x for n in N for x in P[n][3].split()},key=lambda s:[int(i) for i in s.split('.')])
m=title+'\n\n'+'\n'.join(textwrap.fill(p,117,initial_indent='- ',subsequent_indent='  ') for p in pts)+'\n\nNo new word.\n'
b='## What a person gets\n\n'+'\n'.join('- '+p for p in pts)+'\n\nIn plain English: two buttons do what they say, and small places line up as the rest of the app does. No new word.\n\n## How it is checked\n\n'+'\n'.join('- '+p for p in tst)+'\n- All of `frontend/test/lint` and the files that open these pages.\n- Screen standard rules '+', '.join(rules[:-1])+' and '+rules[-1]+'.\n\n## Docs owed\n\n- none.\n'
open(f'/tmp/lane_six/m-{k}.txt','w').write(m); open(f'/tmp/lane_six/b0-{k}.md','w').write(b)
print(m); print(f'bash openlist.sh {k} PR/web-certificate-refused-save-and-forms /tmp/lane_six/m-{k}.txt /tmp/lane_six/b0-{k}.md "its web row and L9 line."')

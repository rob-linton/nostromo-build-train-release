import sys
f=sys.argv[1]; s=open(f).read()
a='''<<<<<<< HEAD
            maybeSentCalls: maybeSentToolCalls(_events),
            declinedCalls: declinedCalls) case final String text)
'''
i=s.index(a); j=s.index('>>>>>>> ',i); k=s.index('\n',j)+1
s=s[:i]+'''            maybeSentCalls: maybeSentToolCalls(_events),
            declinedCalls: declinedCalls,
            sentByTheRun: approvalsTheRunSends(_events)) case final String text)
'''+s[k:]
i=s.index('<<<<<<< HEAD\n/// answer could not be recorded'); j=s.index('>>>>>>> ',i); k=s.index('\n',j)+1
s=s[:i]+'''/// answer could not be recorded, [maybeSentCalls] those that got no answer and may have been sent, and [declinedCalls]
/// those the person declined. [sentByTheRun]: the approvals of [approvalsTheRunSends].
'''+s[k:]
assert '<<<<<<<' not in s and '>>>>>>>' not in s; open(f,'w').write(s)

#!/usr/bin/env python3
# mknx.py <head40> <stem-file-tag> <bin> <test-stem> <bar>  -> prints one nx step line (from the api_08 template in s-lane_six7d-4d344d5d.txt)
import sys,re
h,tag,b,stem,bar=sys.argv[1:6]
t=[l for l in open('/tmp/lane_six/s-lane_six7d-4d344d5d.txt').read().split('\n') if l.startswith('T:api-chat_outside_text_mark-nx|')][0]
short=stem.replace('_tests','')
short=re.sub(r'^pr_\d{4}_\d{2}_\d{2}_','',short)
x=t.replace('T:api-chat_outside_text_mark-nx','T:api-'+short+'-nx')
x=x.replace('4d344d5d-bn-chat_outside_text_mark-XXXXXX.out',f'{h[:8]}-bn-{short[:30]}-XXXXXX.out')
x=x.replace('--test api_08',f'--test {b}').replace('binary(=api_08)',f'binary(={b})').replace('pr_2026_12_22_chat_outside_text_mark_tests::',stem+'::')
x=x.replace('bar=2','bar='+bar)
assert '4d344d5d' not in x and 'api_08' not in x and stem in x
print(x)

# queue-X-gated-nx.sh applies this to the slot's q(): after the tail of a step's log, print the first nextest PASS line of every test
# program (the program is the word before the test name). Nothing else of the row changes.
s#tail -n 12 /tmp/l6o\.\\\$\\\$;#& awk '/^ *PASS \\\\[/ \&\& !s[\\$(NF-1)]++' /tmp/l6o.\\$\\$;#

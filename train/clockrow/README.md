# The clock row: named backend tests on another day

`clockrow.sh "2027-01-01 10:57" ["2027-01-01 12:00" ...]`, run from a checkout's `backend/` folder on the build machine, inside a row.

It builds with the ordinary clock, runs the files of `groups.tsv` once today as the control, then once for each given hour with the test
programs, a PostgreSQL and the Redis servers of the row's own on that hour (`wallclock.c`, preloaded). Nobody's clock is changed and nothing is
installed. The last line says whether anything fell ONLY at the other hours; `NO RESULT` means that a group ran no test.

Used on 30 December 2026 for 3 January 2027, 11:05 AEDT: 1,207 tests and two gaps closed afterwards, nothing fell only on that day. `wallclock.c` is lane 12's.

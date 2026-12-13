#!/usr/bin/env python3
"""a5-ended.py <db> <sha8> <stem>...: print the stems with NO state.db row at sha8 whose ended_at is set (not found = not ended)."""
import sqlite3, sys
db, sha8, stems = sys.argv[1], sys.argv[2], sys.argv[3:]
c = sqlite3.connect("file:%s?mode=ro" % db, uri=True, timeout=30)
print(" ".join(s for s in stems if not c.execute(
    "select count(*) from rows where stem=? and sha8=? and ended_at is not null and ended_at <> ''", (s, sha8)).fetchone()[0]))

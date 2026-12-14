S8.9 green-to-merge measure (L1, 14 Dec 2026). Run from a dir holding the inputs:
  heads.json   gh pr list -R ExampleOrg/sample_project --state merged --search "merged:>=<from>" --limit 400 --json number,headRefOid,mergedAt,baseRefName
  h8.txt       space-separated head8 list from heads.json
  rows.txt     worker_b ~/review_lane/detached: "<h8> <log> DETACHED-END rc=N utc=..." per *-<h8>-*.log (node_d-buildnode_a not read)
  first.txt    "<h8> <stat %W birth> <log>" earliest row log per head (stands in for the push)
  timeline.json GraphQL timelineItems (LabeledEvent/UnlabeledEvent/ReadyForReviewEvent) per PR, keyed by number, + mergedAt
g2m.py: green = last rc=0 row end at merged head before mergedAt; green->merge, first-row->green, first-row->merge.
g2m_mark.py: marks STACKED (base not main/int), HELD (hold label on in window), HELD-FILE (int holds; only overlap minutes
  subtracted, NET>=60 stays TRAIN). HOLD_FILE periods are hand-entered from L9 CHANGES.md + ~/train-v3/ALERTS.jsonl.
m2.py: GitHub-only cross-check (open->merge, ready->merge).

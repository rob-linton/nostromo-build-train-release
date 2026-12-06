#!/usr/bin/env python3
"""Export the markdown tables in the out-*.txt files as CSV files (header row first) into the white-paper data folder."""
import sys, os, csv
S = os.path.dirname(os.path.abspath(__file__)); D = sys.argv[1]
def grab(out, marker, nth=1):
    L = open(f"{S}/{out}").read().split("\n"); i = next(k for k, l in enumerate(L) if marker in l)
    seen = 0
    while True:
        while not L[i].startswith("|"): i += 1
        seen += 1; j = i
        while j < len(L) and L[j].startswith("|"): j += 1
        if seen == nth: break
        i = j
    rows = [[c.strip() for c in l.strip().strip("|").split("|")] for l in L[i:j]]
    return [rows[0]] + rows[2:]
EXP = [
 ("merges_per_day.csv", "out-a-throughput.txt", "### per day (AEDT)", 1),
 ("merges_per_week.csv", "out-a-throughput.txt", "### per week", 1),
 ("merge_gaps_over_3h.csv", "out-a-throughput.txt", "### gaps between consecutive merges", 1),
 ("merge_gaps_per_week.csv", "out-a-throughput.txt", "### gaps per week", 1),
 ("lead_time_all.csv", "out-c-leadtime.txt", "### all (base main)", 1),
 ("lead_time_by_week.csv", "out-c-leadtime.txt", "### by week", 1),
 ("lead_time_by_change_type.csv", "out-c-leadtime.txt", "### by change type (base main, whole window)", 1),
 ("change_type_share_and_size.csv", "out-c-leadtime.txt", "change-type share and size", 1),
 ("lead_time_by_change_type_and_period.csv", "out-c-leadtime.txt", "### by change type by period", 1),
 ("lead_time_by_merge_route.csv", "out-c-leadtime.txt", "### by merge route", 1),
 ("lead_time_by_route_and_period.csv", "out-c-leadtime.txt", "route x era:", 1),
 ("lead_time_integration_branch.csv", "out-c-leadtime.txt", "### integration branch", 1),
 ("rework_signals_by_week.csv", "out-c-leadtime.txt", "### rework signals", 1),
 ("merge_loop_main_events_per_day.csv", "out-d1-merge.txt", "## MAIN merge loop", 1),
 ("merge_loop_main_refusal_reasons.csv", "out-d1-merge.txt", "## MAIN merge loop", 2),
 ("merge_loop_main_stop_reasons.csv", "out-d1-merge.txt", "## MAIN merge loop", 3),
 ("merge_loop_main_log_silences.csv", "out-d1-merge.txt", "## MAIN merge loop", 4),
 ("merge_loop_main_timings.csv", "out-d1-merge.txt", "## MAIN merge loop", 5),
 ("signed_to_merged_main_by_day.csv", "out-d1-merge.txt", "## MAIN merge loop", 6),
 ("signed_to_merged_main_by_change_type.csv", "out-d1-merge.txt", "## MAIN merge loop", 7),
 ("merge_loop_integration_events_per_day.csv", "out-d1-merge.txt", "## INTEGRATION merge loop", 1),
 ("merge_loop_integration_refusal_reasons.csv", "out-d1-merge.txt", "## INTEGRATION merge loop", 2),
 ("merge_loop_integration_timings.csv", "out-d1-merge.txt", "## INTEGRATION merge loop", 5),
 ("signed_to_merged_integration_by_day.csv", "out-d1-merge.txt", "## INTEGRATION merge loop", 6),
 ("union_outcomes_by_kind.csv", "out-d2-union.txt", "outcome of each union launch", 1),
 ("union_outcomes_by_day.csv", "out-d2-union.txt", "by day of launch", 1),
 ("union_launch_to_pass_minutes.csv", "out-d2-union.txt", "launch → PASS written", 1),
 ("union_chain_main_events_per_day.csv", "out-d2-union.txt", "main chain (union/chain-main.log)", 1),
 ("union_chain_integration_events_per_day.csv", "out-d2-union.txt", "integration chain (union/chain.log)", 1),
 ("row_outcomes.csv", "out-d3-rows.txt", "## A1 row outcomes", 1),
 ("row_outcomes_by_kind.csv", "out-d3-rows.txt", "outcome by row kind", 1),
 ("row_queue_wait_minutes_by_kind.csv", "out-d3-rows.txt", "## A2 queue wait", 1),
 ("row_run_minutes_by_kind.csv", "out-d3-rows.txt", "## A2 queue wait", 2),
 ("slot_hours_by_category.csv", "out-d3-rows.txt", "## A3 slot-hours by row kind", 1),
 ("slot_hours_by_what_tested.csv", "out-d3-rows.txt", "## A4 slot-hours by what", 1),
 ("launches_per_day_by_kind.csv", "out-d3-rows.txt", "## B1 rows launched per day", 1),
 ("launches_by_what_tested.csv", "out-d3-rows.txt", "## B3 launches by what", 1),
 ("launches_superseded_share_by_day.csv", "out-d3-rows.txt", "## B3 launches by what", 2),
 ("launch_files_per_week_by_family.csv", "out-d3-rows.txt", "## B5 launch.out files", 1),
 ("utilisation_by_day_observer_checks.csv", "out-d4-util.txt", "## observer checks.jsonl", 1),
 ("slot_mover_events_per_day.csv", "out-d4-util.txt", "## slot-mover.log", 1),
 ("cover_launcher_events_per_day.csv", "out-d4-util.txt", "## autocover.log", 1),
 ("main_tip_guard_events_per_day.csv", "out-d4-util.txt", "## main-tip-guard.log", 1),
 ("signer_rounds_by_day.csv", "out-d4-util.txt", "## signer rounds", 1),
 ("signed_to_merged_main_never_held_by_day.csv", "out-e-extra.txt", "b) main loop", 1),
 ("main_merges_by_day_24nov_6dec.csv", "out-e-extra.txt", "d) base main", 1),
 ("periods_before_after.csv", "out-e-extra.txt", "e) periods", 1),
]
for name, out, marker, nth in EXP:
    rows = grab(out, marker, nth)
    with open(os.path.join(D, name), "w", newline="") as f: csv.writer(f).writerows(rows)
    print(name, len(rows) - 1, "rows")

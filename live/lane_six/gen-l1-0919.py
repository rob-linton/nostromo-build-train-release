import sys
def mk(label, raw, h8, args, filt, bar, env="", aof=False):
    tl = "@TL@ --aof-redis " if aof else "@TL@ "
    return (f"T:{label}|( D=$HOME/review_lane/raw/named; mkdir -p $D; R=$D/{raw}-{h8}.out; export SAMPLECI_TEST_REQUIRE_PREREQS=1; {env}"
            f"{tl}cargo test --locked --no-fail-fast {args} -- {filt}--test-threads=1 > $R 2>&1; r=$?; echo \"RAW=$R rc=$r\"; "
            "grep -aE 'MEASURE|OPT-IN' $R | cut -c1-500; grep -aE '^test .*(FAILED|ok)$' $R | head -n 40; "
            "grep -aE -A4 'panicked at' $R | cut -c1-600 | head -n 80; grep -aE '^error' -A14 $R | head -n 40; "
            "grep -aE '^test result:|SELF-SKIP|OPT-IN:' $R | cut -c1-300; "
            "n=$(grep -aE '^test result:' $R | grep -oE '[0-9]+ (passed|failed)' | awk '{s+=$1} END {print s+0}'); "
            f"echo \"RAN=$n bar={bar} rc=$r\"; [ \"$n\" -ge {bar} ] || exit 5; "
            "grep -aqE \"^test result:.* [1-9][0-9]* failed\" $R && exit 6; exit $r )")
F = "pr_2026_12_17_replica_second_location_repro_tests::"
API = "-p sample_project-api --features test-license-injection --test "
SD = "-p sample_storage-api --features test-hooks --test "
FMT = "T:rustfmt|cargo fmt --all -- --check"
def write(path, lines):
    open(path, "w").write("\n".join(lines) + "\n"); print(path, len(lines))
if len(sys.argv) == 1:
    # A RED 4e2df4a7
    h = "4e2df4a7"
    write("/tmp/lane_six/s-l1ro17700-4cda.txt", [FMT,
      mk("sample_project-api-api_22-r7-first-location-refused-RED", "l1ro-r7", h, API + "api_22", F + "r7_a_copy_the_first_location_refused_is_never_recorded_present_there --exact --nocapture ", 1)])
    # A GREEN 2e114056
    h = "2e114056"
    write("/tmp/lane_six/s-l1rp17700-2a68.txt", [FMT,
      mk("sample_project-api-api_22-replica-second-location-repro", "l1rp-a22", h, API + "api_22", F + " --nocapture ", 8),
      mk("sample_project-api-api_09-replica-sync-storage-uri", "l1rp-rs", h, API + "api_09", "pr_2026_10_02_replica_sync_storage_uri_tests:: ", 8),
      mk("sample_storage-api-s3-saves-recorded-for-every-location", "l1rp-s3", h, "-p sample_storage-api --test pr_2026_12_19_s3_saves_recorded_for_every_location_tests", "--nocapture ", 4, aof=True),
      mk("sample_storage-api-part-try-after-finish-cells-late-part", "l1rp-pt", h, SD + "pr_2026_12_18_part_try_after_finish_tests --test pr_2026_12_18_part_try_cells_tests --test pr_2026_12_18_late_part_tests", "", 11, aof=True),
      mk("sample_project-api-api_04-refuse-removing-shared-location", "l1rp-rr", h, API + "api_04", "pr_2026_12_17_refuse_removing_shared_location_tests:: ", 5),
      mk("sample_project-api-api_17-default-install-keeps-one-copy", "l1rp-dk", h, API + "api_17", "pr_2026_12_17_default_install_keeps_one_copy_tests:: ", 1),
      mk("sample_project-storage-construction-lib", "l1rp-sc", h, "-p sample_project-storage-construction --lib", "", 10),
      mk("sample_project-db-lib-replica_journal", "l1rp-db", h, "-p sample_project-db --lib", "replica_journal:: ", 7),
      mk("sample_project-api-api_22-c1-measure-confirm-1000", "l1rp-c1", h, API + "api_22", F + "c1_measure_the_confirm_cost_per_thousand_saves --exact --nocapture ", 1, env="export SAMPLECI_MEASURE_CONFIRM_SAVES=1000; "),
      mk("sample_project-api-api_22-t1-measure-save-timing-200", "l1rp-t1", h, API + "api_22", F + "t1_measure_save_latency --exact --nocapture ", 1, env="export SAMPLECI_MEASURE_SAVE_TIMING=200; ")])
    # B 71f4fce9
    h = "71f4fce9"
    write("/tmp/lane_six/s-l1rq17708-e7c1.txt", [FMT,
      mk("sample_project-db-lib-replica_journal", "l1rq-db", h, "-p sample_project-db --lib", "replica_journal:: ", 7),
      mk("sample_project-storage-construction-lib", "l1rq-sc", h, "-p sample_project-storage-construction --lib", "", 10),
      mk("sample_project-api-api_22-replica-second-location-repro", "l1rq-a22", h, API + "api_22", F + " --nocapture ", 16),
      mk("sample_project-api-api_22-b9-measure-sweep-1000", "l1rq-b9", h, API + "api_22", F + "b9_measure_the_sweep_cost_per_thousand_versions --exact --nocapture ", 1, env="export SAMPLECI_MEASURE_SWEEP_VERSIONS=1000; "),
      mk("sample_project-api-api_04-refuse-removing-shared-location", "l1rq-rr", h, API + "api_04", "pr_2026_12_17_refuse_removing_shared_location_tests:: ", 5),
      mk("sample_project-api-api_09-replica-sync-storage-uri", "l1rq-rs", h, API + "api_09", "pr_2026_10_02_replica_sync_storage_uri_tests:: ", 8),
      mk("sample_project-api-api_17-default-install-keeps-one-copy", "l1rq-dk", h, API + "api_17", "pr_2026_12_17_default_install_keeps_one_copy_tests:: ", 1),
      mk("sample_storage-api-s3-saves-recorded-for-every-location", "l1rq-s3", h, "-p sample_storage-api --test pr_2026_12_19_s3_saves_recorded_for_every_location_tests", "--nocapture ", 4, aof=True),
      mk("sample_project-api-api_22-c1-measure-confirm-1000", "l1rq-c1", h, API + "api_22", F + "c1_measure_the_confirm_cost_per_thousand_saves --exact --nocapture ", 1, env="export SAMPLECI_MEASURE_CONFIRM_SAVES=1000; ")])
if len(sys.argv) > 1 and sys.argv[1] == "c":
    h = "040bba8c"
    write("/tmp/lane_six/s-l1ru17718-59a9.txt", [FMT,
      mk("sample_project-api-api_22-s2-c2-c3-RED", "l1ru-sc", h, API + "api_22",
         F + "s2_cancelling_the_removal_brings_saving_back " + F + "c2_a_location_holding_the_only_checked_copy_is_removed_only_once_another_has_one " + F + "c3_saves_racing_a_removal_never_end_with_their_only_copy_on_the_removed_location --exact --nocapture ", 3)])
    h = "ff08aeab"; L = []
    for t, n in [("pr_2026_12_18_writeback_earlier_version_tests", 9), ("pr_2026_11_21_s3_list_versions_paging_tests", 4), ("pr_2026_06_08_list_object_versions_flat_key_tests", 7), ("pr_2026_06_08_marker_versioned_delete_roundtrip_tests", 8), ("pr_2026_11_22_s3_delete_marker_restores_tests", 2)]:
        L.append(mk("sample_storage-api-" + t, "l5vl-" + t.split("_tests")[0][-22:].strip("_"), h, "-p sample_storage-api --test " + t, "", n, aof=True))
    write("/tmp/lane_six/s-l5vl-e081.txt", [FMT] + L)
if len(sys.argv) > 1 and sys.argv[1] == "e":
    h = "617e3f6e"
    write("/tmp/lane_six/s-l1mx-8465.txt", [FMT,
      mk("sample_project-api-api_22-m1x-jobs-run-until-records-stop", "l1mx-m1x", h, API + "api_22", F + "m1x_the_jobs_run_until_the_records_stop_changing --exact --nocapture ", 1),
      mk("sample_project-api-api_22-m2b-drop-only-copy-with-confirmation", "l1mx-m2b", h, API + "api_22", F + "m2b_dropping_the_only_copy_with_the_confirmation_the_server_asks_for --exact --nocapture ", 1)])
    write("/tmp/lane_six/s-l1mt-8465.txt", [FMT,
      mk("sample_project-api-api_22-t1-measure-save-timing-200-main", "l1mt-t1", h, API + "api_22", F + "t1_measure_save_latency --exact --nocapture ", 1, env="export SAMPLECI_MEASURE_SAVE_TIMING=200; ")])
    h = "9fcace8c"
    write("/tmp/lane_six/s-l1mc-bbf8.txt", [FMT,
      mk("sample_project-api-api_22-c3-race-RED-evidence", "l1mc-c3", h, API + "api_22", F + "c3_saves_racing_a_removal_never_end_with_their_only_copy_on_the_removed_location --exact --nocapture ", 1)])
if len(sys.argv) > 1 and sys.argv[1] == "w":
    h = "1735bd6c"; L = []
    for t, n, r in [("pr_2026_12_17_s3_write_only_if_absent_tests", 8, "wia"), ("pr_2026_12_17_s3_copy_conditions_tests", 4, "cc"), ("pr_2026_12_18_s3_archived_file_writes_tests", 14, "afw")]:
        L.append(mk("sample_storage-api-" + t, "l1cw-" + r, h, "-p sample_storage-api --test " + t, "", n, aof=True))
    write("/tmp/lane_six/s-l1cw17496-3232.txt", [FMT] + L)
if len(sys.argv) > 1 and sys.argv[1] == "f":
    h = "b413403b"
    write("/tmp/lane_six/s-l1my-ae10.txt", [FMT,
      mk("sample_project-api-api_22-m1x-jobs-run-until-records-stop", "l1my-m1x", h, API + "api_22", F + "m1x_the_jobs_run_until_the_records_stop_changing --exact --nocapture ", 1),
      mk("sample_project-api-api_22-m2b-drop-only-copy-with-confirmation", "l1my-m2b", h, API + "api_22", F + "m2b_dropping_the_only_copy_with_the_confirmation_the_server_asks_for --exact --nocapture ", 1)])
    write("/tmp/lane_six/s-l1mt-ae10.txt", [FMT,
      mk("sample_project-api-api_22-t1-measure-save-timing-200-main", "l1mt-t1", h, API + "api_22", F + "t1_measure_save_latency --exact --nocapture ", 1, env="export SAMPLECI_MEASURE_SAVE_TIMING=200; ")])
    h = "4a7db495"
    write("/tmp/lane_six/s-l1rv17718-fd11.txt", [FMT,
      mk("sample_project-api-api_22-replica-second-location-repro", "l1rv-a22", h, API + "api_22", F + " --nocapture ", 19),
      mk("sample_project-api-api_04-refuse-removing-shared-location", "l1rv-rr", h, API + "api_04", "pr_2026_12_17_refuse_removing_shared_location_tests:: ", 5),
      mk("sample_project-api-api_09-replica-sync-storage-uri", "l1rv-rs", h, API + "api_09", "pr_2026_10_02_replica_sync_storage_uri_tests:: ", 8)])
if len(sys.argv) > 1 and sys.argv[1] == "x":
    h = "1735bd6c"
    write("/tmp/lane_six/s-l1cx17496-3232.txt", [FMT,
      mk("sample_storage-api-pr_2026_12_17_s3_write_only_if_absent_tests", "l1cx-wia", h, "-p sample_storage-api --test pr_2026_12_17_s3_write_only_if_absent_tests", "", 7, aof=True)])
if len(sys.argv) > 1 and sys.argv[1] == "m2c":
    h = "cc7c3bfa"
    write("/tmp/lane_six/s-l1mz-b13d.txt", [FMT,
      mk("sample_project-api-api_22-m2c-drop-only-copy-matching-setting-no-confirm", "l1mz-m2c", h, API + "api_22", F + "m2c_dropping_the_only_copy_from_a_matching_setting_without_confirmation --exact --nocapture ", 1)])
if len(sys.argv) > 1 and sys.argv[1] == "cc":
    h = "cbadf089"; LD = "echo LOAD-AT-START $(cut -d' ' -f1-3 /proc/loadavg) utc=$(date -u +%H:%M:%SZ); "
    write("/tmp/lane_six/s-l1mq-410a.txt", [FMT,
      mk("sample_project-api-api_22-c1-confirm-1000x1MiB", "l1mq-c1m", h, API + "api_22", F + "c1_measure_the_confirm_cost_per_thousand_saves --exact --nocapture ", 1, env=LD + "export SAMPLECI_MEASURE_CONFIRM_SAVES=1000 SAMPLECI_MEASURE_CONFIRM_BODY_BYTES=1048576; "),
      mk("sample_project-api-api_22-c1-confirm-100x16MiB", "l1mq-c16", h, API + "api_22", F + "c1_measure_the_confirm_cost_per_thousand_saves --exact --nocapture ", 1, env=LD + "export SAMPLECI_MEASURE_CONFIRM_SAVES=100 SAMPLECI_MEASURE_CONFIRM_BODY_BYTES=16777216; ")])
if len(sys.argv) > 1 and sys.argv[1] == "kr":
    h = "43d5e799"
    write("/tmp/lane_six/s-l1kr-bf2c.txt", [FMT,
      mk("sample_project-api-api_23-storage-setting-keeps-replica-with-files-RED", "l1kr-a23", h, API + "api_23", "pr_2026_12_19_storage_setting_keeps_replica_with_files_tests:: --nocapture ", 5)])
if len(sys.argv) > 1 and sys.argv[1] == "kg":
    h = "84552442"
    write("/tmp/lane_six/s-l1kg17738-e717.txt", [FMT,
      mk("sample_project-api-api_23-storage-setting-keeps-replica-with-files", "l1kg-a23", h, API + "api_23", "pr_2026_12_19_storage_setting_keeps_replica_with_files_tests:: --nocapture ", 5),
      mk("sample_project-api-api_04-refuse-removing-shared-location", "l1kg-rr", h, API + "api_04", "pr_2026_12_17_refuse_removing_shared_location_tests:: ", 4),
      mk("sample_project-api-api_07-storage-slot-verbs-authz", "l1kg-sv", h, API + "api_07", "pr_2026_10_12_storage_slot_verbs_authz_tests:: ", 3)])
if len(sys.argv) > 1 and sys.argv[1] == "kr2":
    h = "b06ca113"
    write("/tmp/lane_six/s-l1kx-48b5.txt", [FMT,
      mk("sample_project-api-api_23-storage-setting-keeps-replica-with-files-RED2", "l1kx-a23", h, API + "api_23", "pr_2026_12_19_storage_setting_keeps_replica_with_files_tests:: --nocapture ", 7)])
if len(sys.argv) > 1 and sys.argv[1] == "kg2":
    h = "09a6c74b"
    write("/tmp/lane_six/s-l1kh17738-9a0d.txt", [FMT,
      mk("sample_project-api-api_23-storage-setting-keeps-replica-with-files", "l1kh-a23", h, API + "api_23", "pr_2026_12_19_storage_setting_keeps_replica_with_files_tests:: --nocapture ", 7),
      mk("sample_project-api-api_10-edit-container-parity", "l1kh-ec", h, API + "api_10", "pr_edit_container_parity_tests:: ", 15),
      mk("sample_project-api-api_02-storage17-redundancy-class", "l1kh-rc", h, API + "api_02", "pr_2026_08_29_storage17_redundancy_class_tests:: ", 3),
      mk("sample_project-api-api_04-refuse-removing-shared-location", "l1kh-rr", h, API + "api_04", "pr_2026_12_17_refuse_removing_shared_location_tests:: ", 4),
      mk("sample_project-api-api_07-storage-slot-verbs-authz", "l1kh-sv", h, API + "api_07", "pr_2026_10_12_storage_slot_verbs_authz_tests:: ", 3)])

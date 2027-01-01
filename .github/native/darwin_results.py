# Copyright 2026 TOS Network
"""Account for the intended native tests and explicitly unavailable facilities."""

import json
import re
import sys
from pathlib import Path

from revision import REV

EXPECTED = {
    "modules": {
        "a_child_spelled_like_the_library_covers_it_whether_or_not_it_can_be_had",
        "a_name_that_cannot_be_read_by_eye_is_an_error_not_a_skip",
        "a_path_goes_down_behind_each_of_several_rows",
    },
    "core": {"a_print_that_cannot_be_written_is_no_yes"},
    "export": {
        "nothing_is_replaced_that_the_command_did_not_write",
        "its_own_output_is_replaced",
        "the_exit_statuses_are_as_the_page_says",
        "natives_go_by_the_flag",
        "the_header_names_what_is_unfoldable",
        "a_part_has_the_marks_of_signatures",
        "a_library_is_given_by_its_source_root",
        "a_dependencys_modules_are_in_the_file",
        "a_session_with_an_axiom_is_written_and_says_so",
        "a_directory_that_cannot_be_exported_is_said_in_words",
    },
    "streams": {
        "no_command_panics_where_standard_output_cannot_be_written",
        "no_command_panics_where_standard_error_cannot_be_written",
        "a_file_that_is_refused_after_the_reader_has_gone_still_counts",
        "the_language_server_goes_on_where_its_log_cannot_be_written",
    },
    "trust": {
        "a_damaged_record_pack_installs_nothing",
        "a_files_own_records_install_on_trust",
        "a_name_with_two_readings_has_one_answer",
        "a_report_opens_the_imports_by_need",
        "an_import_re_elaborated_has_its_installed_groups_counted_and_marked",
        "an_imports_groups_installed_on_trust_alone_are_said_to_be_on_trust",
        "an_installed_open_is_elaboration_from_the_cache",
        "an_open_installed_alone_is_not_nothing",
        "nf_and_type_say_that_a_blocks_definition_is_printed_for_the_top_level",
        "nf_and_type_say_what_their_answer_rests_on",
        "nf_loads_by_need_and_prints_the_same",
        "nf_walks_a_chain_of_bodies_once",
        "the_print_of_a_type_loads_by_need",
        "type_loads_by_need_and_prints_the_same",
        "type_says_that_the_constant_of_an_unfold_cannot_be_written",
    },
    "identity": {"a_report_names_its_build_and_the_cache_files_carry_that_stamp"},
    "memory": {
        "a_process_that_holds_more_than_its_limit_ends_with_one_line_and_status_3",
        "threads_are_held_to_the_limit_together",
        "a_congruence_along_a_long_list_fits",
        "under_its_limit_a_run_is_as_ever_and_a_size_that_cannot_be_read_is_a_usage_error",
        "a_refused_motive_over_shared_parts_fits",
        "the_ways_to_join_many_occurrences_fit",
        "many_places_along_a_list_fit",
        "a_long_search_for_a_premise_has_room_for_its_pairs",
    },
    "meter": {
        "a_number_is_found_after_a_long_line_and_across_the_read_buffer",
        "short_reads_keep_the_first_matching_line_and_all_its_digits",
        "missing_samples_warn_once_and_a_later_excess_still_stops_the_work",
        "missing_samples_let_the_worker_finish_but_zero_is_a_reading",
        "no_limit_needs_no_reading",
        "the_default_is_nine_tenths_of_physical_memory",
        "what_is_touched_is_seen_and_what_is_reserved_is_not",
    },
}


def check_suite(group, text):
    if group in ("meter", "memory") and not re.search(
        r"Finished `release` profile \[optimized", text
    ):
        raise ValueError(f"{group} requires an optimized release build")
    names = [
        name.split("::")[-1]
        for name in re.findall(r"^test (\S+) \.\.\. ok$", text, re.MULTILINE)
    ]
    summary = re.findall(
        r"^test result: ok\. (\d+) passed; 0 failed; 0 ignored; 0 measured;",
        text,
        re.MULTILINE,
    )
    if summary != [str(len(names))] or len(names) != len(set(names)):
        raise ValueError(f"{group} has an incomplete or inconsistent test log")
    missing = EXPECTED[group].difference(names)
    if missing:
        raise ValueError(f"{group} missing {sorted(missing)}")
    return sorted(names)


def check_meter(data, host):
    if not isinstance(data, dict) or data.get("os") != host:
        raise ValueError("meter probe ran on the wrong host")
    if not all(
        type(data.get(k)) is int and data[k] > 0
        for k in ("before", "limit", "touched", "over")
    ):
        raise ValueError("missing or invalid RSS sample")
    if (
        data["limit"] != data["before"] + (32 << 20)
        or data["touched"] < data["before"] + (48 << 20)
        or data["over"] <= data["limit"]
    ):
        raise ValueError("meter probe did not establish a crossing")
    return data


def check_recovery(folder, host):
    warning = (
        b"warning: cannot read resident memory. The --process-memory limit "
        b"cannot be enforced until a reading succeeds.\n"
    )
    if (folder / "meter-probe.err").read_bytes():
        raise ValueError("unexpected warning during the normal meter probe")
    if (folder / "meter-recovery.err").read_bytes() != warning:
        raise ValueError("expected exactly one unavailable RSS warning")
    return check_meter(json.loads((folder / "meter-recovery.json").read_text()), host)


def review(folder):
    logs = {k: (folder / f"{k}.log").read_text() for k in (*EXPECTED, "floor", "host")}
    host = logs["host"].splitlines()
    if not host[0].startswith("Darwin ") or REV not in host:
        raise ValueError("expected a Darwin run of the pinned revision")

    def choice(a, b):
        matches = [x for x in host if x in (a, b)]
        if len(matches) != 1:
            raise ValueError(f"expected exactly one of {a}, {b}")
        return matches[0]

    tests = {k: check_suite(k, logs[k]) for k in EXPECTED}
    device = choice("device-present", "device-absent")
    for group in ("core", "streams", "trust"):
        if ("no /dev/full on this host" in logs[group]) != (device == "device-absent"):
            raise ValueError(f"{group} and /dev/full probe disagree")
    omitted = "the case killed-namelessly is left out: this system has no signal 40"
    signal = choice("signal40-present", "signal40-absent")
    if (omitted in logs["floor"]) != (signal == "signal40-absent") or not logs[
        "floor"
    ].rstrip().endswith("its own cases pass"):
        raise ValueError("nesting-floor results and signal probe disagree")
    return {
        "revision": REV,
        "tests": tests,
        "filesystem": choice("case-insensitive", "case-sensitive"),
        "non_utf8": "creation refused (EILSEQ)"
        if "filesystem refused non-UTF-8 filename:" in logs["modules"]
        else "directory entry tested",
        "dev_full": "unavailable" if device == "device-absent" else "tested",
        "signal_40": "omitted" if signal == "signal40-absent" else "tested",
        "linux_only_excluded": [
            "a_running_antt_gets_no_huge_pages",
            "a_full_arena_is_said_in_words",
            "no_room_for_the_working_thread_is_said_in_words",
        ],
        "meter_callback": check_meter(
            json.loads((folder / "meter-probe.json").read_text()), "macos"
        ),
        "meter_recovery_after_two_injected_failures": check_recovery(folder, "macos"),
        "native_query_failure": "not induced",
    }


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    print(json.dumps(review(folder), indent=2))

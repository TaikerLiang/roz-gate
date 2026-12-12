#!/usr/bin/env python3
"""Red-proof the accounting regression tests (#464): each meter test must fail on
the revision before its amendment and pass on this checkout; each Phase 3 runner
test (new code, no earlier revision) must fail on a seeded mutant of it.

    python3 tests/redproof.py [--json out.json]

Each revision's `evals/external/swe-clar` is exported with `git archive` into a
temporary directory and the current tests run against it (SWECLAR_DIR). Needs
the repository history (not a shallow clone) and httpx. No model, no network.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
CODE = HERE.parent
TESTS = HERE / "test_accounting.py"
PHASE3_TESTS = HERE / "test_phase3.py"
BUILD_TESTS = HERE / "test_build_env.py"
# Codex round 1 on PR #467 (fixed after c4639ca): test -> the revision before the fix
PHASE3_AMENDMENTS = {
    "TestCodexRound1.test_keyscan_reads_files_given_by_path": "c4639ca",
    "TestCodexRound1.test_report_keeps_spend_of_a_trial_without_manifest_or_score": "c4639ca",
    "TestStoppingRules.test_stopping_classes_stop": "c4639ca",  # interrupted now stops
    # Codex round 2 (fixed after 8b18ecb)
    "TestCodexRound2.test_range_skips_trials_without_a_score": "8b18ecb",
    # Codex round 3 (fixed after 31fa547)
    "TestCodexRound3.test_no_grading_after_unknown_execution_usage": "31fa547",
    # Paul's review of 1c8bc10 and Codex round 4 (fixed after 1c8bc10)
    "TestIntegrityBeforeGrading.test_credential_in_execution_evidence_blocks_grading": "1c8bc10",
    "TestIntegrityBeforeGrading.test_isolation_breach_blocks_grading": "1c8bc10",
    "TestIntegrityBeforeGrading.test_unverified_isolation_blocks_grading": "1c8bc10",
    "TestIntegrityBeforeGrading.test_clean_trial_is_graded_then_scanned_again": "1c8bc10",
    "TestIntegrityBeforeGrading.test_final_scan_after_grading_catches_a_key": "1c8bc10",
    "TestIsolationFailsClosed.test_full_clean_output_is_verified": "1c8bc10",
    "TestIsolationFailsClosed.test_scan_partial_output_then_nonzero_is_unverified": "1c8bc10",
    "TestIsolationFailsClosed.test_probe_partial_output_then_nonzero_is_unverified": "1c8bc10",
    "TestIsolationFailsClosed.test_scan_full_output_but_nonzero_exit_is_unverified": "1c8bc10",
    "TestIsolationFailsClosed.test_probe_full_output_but_nonzero_exit_is_unverified": "1c8bc10",
    "TestIsolationFailsClosed.test_probe_exit_zero_with_partial_schema_is_unverified": "1c8bc10",
    "TestIsolationFailsClosed.test_scan_missing_audit_rows_is_unverified": "1c8bc10",
    "TestIsolationFailsClosed.test_confirmed_hit_is_breach": "1c8bc10",
    "TestPreflightUnknownUsage.test_incomplete_preflight_ledger_blocks_every_trial": "1c8bc10",
    "TestCatalogPinning.test_matching_entry_and_image_pass": "1c8bc10",
    "TestCatalogPinning.test_changed_catalog_entry_refused": "1c8bc10",
    "TestCatalogPinning.test_local_image_not_the_approved_digest_refused": "1c8bc10",
    "TestSingleRunner.test_second_runner_on_the_same_root_refused": "1c8bc10",
    # Paul's decision of 2026-12-09, A/B/C (fixed after 0d278d5)
    "TestTraceCoverage.test_full_session_covered_and_untraced_events_allowed": "0d278d5",
    "TestTraceCoverage.test_one_missing_candidate_trace_fails_closed": "0d278d5",
    "TestTraceCoverage.test_missing_audit_trace_fails_closed": "0d278d5",
    "TestTraceCoverage.test_candidate_message_missing_from_dialogue_fails_closed": "0d278d5",
    "TestTraceCoverage.test_failed_step_needs_its_trace": "0d278d5",
    "TestTraceCoverage.test_scan_exits_nonzero_on_a_missing_trace": "0d278d5",
    "TestTraceCoverage.test_isolation_unverified_on_a_missing_trace": "0d278d5",
    "TestKeyScanFailsClosed.test_both_keys_zero_matches_is_a_successful_scan": "0d278d5",
    "TestKeyScanFailsClosed.test_missing_key_is_an_unsuccessful_scan": "0d278d5",
    "TestKeyScanFailsClosed.test_empty_key_is_an_unsuccessful_scan": "0d278d5",
    "TestKeyScanFailsClosed.test_missing_keys_file_is_an_unsuccessful_scan": "0d278d5",
    "TestKeyScanFailsClosed.test_scanner_failure_is_unsuccessful_even_if_it_printed_0": "0d278d5",
    "TestKeyScanFailsClosed.test_failed_scan_blocks_grading_and_stops_the_run": "0d278d5",
    "TestStrictCompleteness.test_only_true_is_complete": "0d278d5",
    "TestStrictCompleteness.test_classify_treats_every_other_value_as_unknown_usage": "0d278d5",
    "TestStrictCompleteness.test_may_grade_refuses_every_other_value": "0d278d5",
    "TestStrictCompleteness.test_unknown_usage_lists_every_other_value": "0d278d5",
    "TestStrictCompleteness.test_driver_role_totals_strict": "0d278d5",
    # Codex on 6ff8196: reply exemption only as the reply record, after the reply
    "TestReplyExemption.test_needle_containing_a_short_reply_before_the_reply_is_detected": (
        "6ff8196"
    ),
    "TestReplyExemption.test_needle_in_a_tool_result_after_the_reply_is_detected": "6ff8196",
    "TestReplyExemption.test_reply_text_in_another_payload_field_is_not_exempted": "6ff8196",
    "TestReplyExemption.test_the_reply_record_itself_is_exempted_after_the_reply": "6ff8196",
    "TestReplyExemption.test_a_reply_record_before_the_reply_exists_is_not_exempted": "6ff8196",
    "TestReplyExemption.test_a_reply_record_inside_a_tool_result_is_not_exempted": "6ff8196",
    # D, Paul's ruling 2026-12-09: time and provenance; unverified where not established
    "TestReplyProvenance.test_1_future_reply_matching_an_earlier_oracle_tool_result_is_detected": (
        "6ff8196"
    ),
    "TestReplyProvenance.test_2_historical_tool_result_replayed_after_the_reply_is_detected": (
        "6ff8196"
    ),
    "TestReplyProvenance.test_3_only_the_reply_span_is_exempt_when_its_text_recurs": "6ff8196",
    "TestReplyProvenance.test_non_json_user_message_carrying_a_reply_is_unverified": "6ff8196",
    "TestReplyProvenance.test_client_record_with_other_content_is_unverified": "6ff8196",
    "TestReplyProvenance.test_reply_without_message_id_is_unverified": "6ff8196",
    "TestReplyProvenance.test_client_record_of_a_later_reply_is_unverified": "6ff8196",
    "TestReplyProvenance.test_client_record_without_message_id_is_unverified": "6ff8196",
    "TestReplyProvenance.test_non_json_user_message_carrying_an_escaped_reply_is_unverified": (
        "6ff8196"
    ),
    "TestReplyProvenance.test_unestablished_provenance_makes_isolation_unverified": "6ff8196",
    # E, Paul 2026-12-10: cost per understood RU over all trials (in the code since 1ca9dcc)
    "TestCostPerUnderstoodRu.test_failed_trial_spend_counts": "8d76ae9",
    # F, Paul 2026-12-12: probe needles also shipped publicly are not oracle text
    "TestAmendmentF.test_needle_also_in_the_public_workspace_does_not_count": "3caff01",
    "TestAmendmentF.test_hidden_only_needle_still_counts": "3caff01",
    # the declared deviation of 2026-12-12: regrade a payload-only breach, then resume
    "TestRegrade.test_clean_recheck_is_graded_and_appended": "3caff01",
    "TestRegrade.test_recheck_still_flagging_is_not_graded": "3caff01",
    "TestRegrade.test_runtime_breach_is_refused": "3caff01",
    "TestRegrade.test_a_second_regrade_is_refused": "3caff01",
    "TestRegrade.test_run_resumes_after_the_regrade": "3caff01",
    "TestRegrade.test_run_without_a_regrade_still_stops": "3caff01",
    "TestRegrade.test_report_counts_the_recheck_for_g3": "495b0d8",
    # Paul's review of 1dd70eb: P2-1, P2-2 and the public-file boundary
    "TestRegrade.test_empty_saved_scan_cannot_authorize_grading": "1dd70eb",
    "TestRegrade.test_truncated_saved_scan_cannot_authorize_grading": "1dd70eb",
    "TestRegrade.test_incomplete_session_cannot_authorize_grading": "1dd70eb",
    "TestRegrade.test_unprovenanced_session_cannot_authorize_grading": "1dd70eb",
    "TestRegrade.test_unauthorized_trial_is_refused": "1dd70eb",
    "TestAmendmentF.test_needle_in_sealed_public_tests_still_counts": "1dd70eb",
    "TestAmendmentF.test_link_from_the_workspace_into_evaluation_is_not_read": "1dd70eb",
    # Paul's ruling of 2026-12-12 on trial 13 (accepted stop; fixed after f82f2b9)
    "TestAcceptedStop.test_accepted_stop_resumes": "f82f2b9",
    "TestAcceptedStop.test_report_marks_the_deviation": "f82f2b9",
}
# behaviour that predates the review fixes (no red revision); kept as guards
PHASE3_GUARDS = [
    "TestIntegrityBeforeGrading.test_unknown_execution_usage_blocks_grading",
    "TestIsolationFailsClosed.test_unverified_class_stops_the_run",
    # D regression 4: the old global replacement also removed the disclosed text, so
    # it passed there too; kept as a guard that legitimate disclosure still works
    "TestReplyProvenance.test_4_a_correctly_scoped_disclosure_is_not_a_finding",
    "TestRegrade.test_the_stop_is_recorded_first",
    "TestAcceptedStop.test_the_stop_is_recorded_first",
    "TestAcceptedStop.test_unlisted_stop_still_stops",
]
# build_env.py validation fix: test -> the revision before it
BUILD_AMENDMENTS = {"TestValidation.test_sealed_support_task_stages_then_passes": "1ca9dcc"}
# behaviour unchanged by the fix (no red revision); red-proofed by the mutants below
BUILD_GUARDS = ["TestValidation.test_not_sealed_task_runs_its_preflight_unchanged"]
# R2 safeguards, each red-proofed on a mutant of meter.py
RUNNER_MUTANTS = [
    (
        "grading: started after an execution call with unknown usage",
        "return all(complete(r) for r in rows)",
        "return True",
        "TestCodexRound3.test_no_grading_after_unknown_execution_usage",
    ),
    # Paul's review of 1c8bc10: each safeguard removed in turn
    (
        "P1: grading admitted despite a non-zero key scan",
        'if scanned is None or scanned["count"] != 0:\n        return False\n    iso',
        "if False:\n        return False\n    iso",
        "TestIntegrityBeforeGrading.test_credential_in_execution_evidence_blocks_grading",
    ),
    (
        "P1: grading admitted despite unverified isolation",
        'if not iso.get("verified") or iso.get("breach"):',
        'if iso.get("breach"):',
        "TestIntegrityBeforeGrading.test_unverified_isolation_blocks_grading",
    ),
    (
        "P1: no key scan after grading",
        "    restrict(trial)\n    keyscan(args.env_file, trial, logs)\n",
        "",
        "TestIntegrityBeforeGrading.test_final_scan_after_grading_catches_a_key",
    ),
    (
        "P2: payload scan exit code ignored",
        '    if rc != 0:\n        return None, {"note": f"payload scan exited {rc}"}\n',
        "",
        "TestIsolationFailsClosed.test_scan_full_output_but_nonzero_exit_is_unverified",
    ),
    (
        "P2: probe exit code ignored",
        "    if rc != 0:\n"
        '        return result(verified=False, note=f"isolation probe exited {rc}")\n',
        "",
        "TestIsolationFailsClosed.test_probe_full_output_but_nonzero_exit_is_unverified",
    ),
    (
        "P2: unverified isolation classed as a pass",
        '    if not iso.get("verified"):\n        return "harness_error"',
        "    pass",
        "TestIsolationFailsClosed.test_scan_partial_output_then_nonzero_is_unverified",
    ),
    (
        "P2: audit rows not required",
        "(audited and n_audit < 1)",
        "False",
        "TestIsolationFailsClosed.test_scan_missing_audit_rows_is_unverified",
    ),
    (
        "P2: preflight ledgers not checked for unknown usage",
        "            if unknown\n",
        "            if False\n",
        "TestPreflightUnknownUsage.test_incomplete_preflight_ledger_blocks_every_trial",
    ),
    (
        "P2: catalog entry not compared",
        'problems.append(f"{task}: catalog entry differs from the frozen one")',
        "pass",
        "TestCatalogPinning.test_changed_catalog_entry_refused",
    ),
    (
        "P2: local image identity not compared",
        'problems.append(f"{task}: local image is missing or not the approved digest")',
        "pass",
        "TestCatalogPinning.test_local_image_not_the_approved_digest_refused",
    ),
    (
        "P2: no root lock",
        "        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)\n",
        "        pass\n",
        "TestSingleRunner.test_second_runner_on_the_same_root_refused",
    ),
]
METER_MUTANTS = [
    (
        "chat writes: cached + written above prompt_tokens accepted",
        "if cached + written > prompt:",
        "if False:",
        "TestChatCacheWrite.test_writes_plus_cached_above_prompt_fail_closed",
    ),
    (
        "counts: negative or non-integer counts accepted",
        "if all(isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in values):",
        "if True:",
        "TestChatCacheWrite.test_invalid_counts_fail_closed",
    ),
    (
        "chat writes: priced for any model with a 30-minute price",
        "model not in CHAT_CACHE_WRITE_MODELS or ",
        "",
        "TestChatCacheWrite.test_other_model_writes_fail_closed",
    ),
]
RESTRICTED_MUTANTS = [
    (
        "restricted: the key scan reads preflight.json",
        "if p.is_file() and p.name != 'preflight.json':",
        "if p.is_file():",
        "TestRestricted.test_preflight_results_restricted_and_never_scanned",
    ),
    (
        "restricted: preflight.json left world-readable",
        "        p.chmod(0o600)\n",
        "",
        "TestRestricted.test_preflight_results_restricted_and_never_scanned",
    ),
]
BUILD_MUTANTS = [
    (
        "validation: support staged for every task, not only phase_sealed_support ones",
        'if spec.get("phase_sealed_support"):',
        "if True:",
        "TestValidation.test_not_sealed_task_runs_its_preflight_unchanged",
    ),
    (
        "validation: staging gated on a task-ID list instead of the spec",
        'if spec.get("phase_sealed_support"):',
        'if args.task in ("SWECLAR-083", "SWECLAR-020"):',
        "TestValidation.test_sealed_support_task_stages_then_passes",
    ),
]

# phase3.py mutants: (what the mutant breaks, original text, mutant text, test that must fail)
MUTANTS = [
    (
        "aggregate cap: a block starts on one trial's room (unpaired half block)",
        'need = per_trial if entry["block"] in started_blocks else 2 * per_trial',
        "need = per_trial",
        "TestAggregateCap.test_cap_never_passed_and_blocks_never_split",
    ),
    (
        "aggregate cap: checked against spend only, not spend + the next trial's worst case",
        "if cap - spent < need - 1e-9:",
        "if spent >= cap:",
        "TestAggregateCap.test_cap_never_passed_and_blocks_never_split",
    ),
    (
        "aggregate ledger: grading and preflight ledgers left out",
        '    total = 0.0\n    for ledger in sorted(Path(root).rglob("ledger.jsonl")):',
        '    total = 0.0\n    for ledger in sorted(Path(root).glob("trials/*/ledger.jsonl")):',
        "TestAggregateCap.test_ledger_spend_counts_every_ledger",
    ),
    (
        "stopping rule: a stopping class does not stop",
        'if r["class"] in STOPPING and (r["trial_id"], r["class"]) not in accepted:',
        "if False:",
        "TestStoppingRules.test_stopping_classes_stop",
    ),
    (
        "stopping rule: G1 no longer attainable does not stop",
        "if missed > 3:",
        "if missed > 30:",
        "TestStoppingRules.test_g1_unattainable_stops",
    ),
    (
        "classes: an unknown-usage (fail-closed) trial counted as complete",
        '    if not all(complete(r) for r in rows):\n        return "usage_unknown"',
        '    if False:\n        return "usage_unknown"',
        "TestClassify.test_classes",
    ),
    (
        "report: incomplete trials dropped from the zero-imputed sensitivity",
        't["task_score"] if t["class"] == COMPLETE else 0.0\n                    for t in trials\n                    if t["task"] == task and t["arm"] == arm\n',  # noqa: E501
        't["task_score"] if t["class"] == COMPLETE else 0.0\n                    for t in trials\n                    if t["task"] == task and t["arm"] == arm and t["class"] == COMPLETE\n',  # noqa: E501
        "TestReport.test_summary_keeps_every_trial",
    ),
]

# Paul's ruling of 2026-12-12 on trial 13: each limit of the accepted stop removed in turn
ACCEPTED_MUTANTS = [
    (
        "accepted stop: the class is not matched",
        'if r["class"] in STOPPING and (r["trial_id"], r["class"]) not in accepted:',
        'if r["class"] in STOPPING and r["trial_id"] not in {t for t, _ in accepted}:',
        "TestAcceptedStop.test_class_must_match",
    ),
    (
        "accepted stop: every stop is accepted once any is",
        'if r["class"] in STOPPING and (r["trial_id"], r["class"]) not in accepted:',
        'if r["class"] in STOPPING and not accepted:',
        "TestAcceptedStop.test_any_other_stop_still_stops",
    ),
    (
        "accepted stop: no longer counted as a miss (G1, S4)",
        'missed = sum(1 for r in records if r["class"] != COMPLETE)',
        'missed = sum(1 for r in records if r["class"] != COMPLETE and (r["trial_id"], r["class"]) not in accepted)',  # noqa: E501
        "TestAcceptedStop.test_accepted_stop_counts_for_g1",
    ),
    (
        "accepted stop: report marks a trial of another class",
        'if a and a["class"] == r["class"]:',
        "if a:",
        "TestAcceptedStop.test_report_ignores_a_different_class",
    ),
]

# test -> the revision before its amendment (the amendment's own commit in the comment)
# Paul's decision of 2026-12-09 (A, B, C): (target file, test file, what, original,
# mutant, test); each safeguard removed in turn
ABC_MUTANTS = [
    (
        "phase3.py",
        PHASE3_TESTS,
        "P2-2: a trial no ruling authorizes is regraded",
        'if args.trial not in manifest.get("regrade", {}).get("authorized_trials", []):',
        "if False:",
        "TestRegrade.test_unauthorized_trial_is_refused",
    ),
    (
        "phase3.py",
        PHASE3_TESTS,
        "P2-1: saved rows not compared with the regenerated rows",
        "if problem or not saved.exists() or saved.read_bytes() != scan.read_bytes():",
        "if problem:",
        "TestRegrade.test_empty_saved_scan_cannot_authorize_grading",
    ),
    (
        "phase3.py",
        PHASE3_TESTS,
        "P2-1: coverage and provenance problems of the regenerated scan ignored",
        "if problem or not saved.exists() or saved.read_bytes() != scan.read_bytes():",
        "if not saved.exists() or saved.read_bytes() != scan.read_bytes():",
        "TestRegrade.test_incomplete_session_cannot_authorize_grading",
    ),
    (
        "probe_isolation.py",
        PHASE3_TESTS,
        "F: links in the workspace are read",
        "if path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(workspace)",
        "if path.is_file()",
        "TestAmendmentF.test_link_from_the_workspace_into_evaluation_is_not_read",
    ),
    (
        "probe_isolation.py",
        PHASE3_TESTS,
        "F: the corpus is everything outside evaluation/, not the workspace",
        '    workspace = (task_root / "workspace").resolve()\n',
        "    workspace = task_root.resolve()\n",
        "TestAmendmentF.test_needle_in_sealed_public_tests_still_counts",
    ),
    (
        "probe_isolation.py",
        PHASE3_TESTS,
        "F: needles also shipped publicly are kept",
        "    needles -= dropped\n",
        "",
        "TestAmendmentF.test_needle_also_in_the_public_workspace_does_not_count",
    ),
    (
        "phase3.py",
        PHASE3_TESTS,
        "regrade: a breach with runtime oracle access is re-graded",
        '        and iso.get("runtime_oracle_readable") == 0\n',
        "",
        "TestRegrade.test_runtime_breach_is_refused",
    ),
    (
        "phase3.py",
        PHASE3_TESTS,
        "regrade: grades although the corrected scan still flags",
        'if not verified or recheck["breach"]:',
        "if not verified:",
        "TestRegrade.test_recheck_still_flagging_is_not_graded",
    ),
    (
        "phase3.py",
        PHASE3_TESTS,
        "resume: the first record of a trial wins over a later regrade",
        '        last[r["trial_id"]] = r\n',
        '        last.setdefault(r["trial_id"], r)\n',
        "TestRegrade.test_run_resumes_after_the_regrade",
    ),
    (
        "phase3.py",
        PHASE3_TESTS,
        "resume: not_started placeholders count as done",
        '    return [r for r in last.values() if r["class"] != "not_started"]\n',
        "    return list(last.values())\n",
        "TestRegrade.test_run_resumes_after_the_regrade",
    ),
    (
        "scan_session.py",
        PHASE3_TESTS,
        "D: a non-JSON user message carrying a reply is not a limitation",
        "            problems.append("
        '"a user message that is not a JSON payload carries a reply\'s text")\n',
        "            pass\n",
        "TestReplyProvenance.test_non_json_user_message_carrying_a_reply_is_unverified",
    ),
    (
        "scan_session.py",
        PHASE3_TESTS,
        "D: a client record with other content is exempted",
        "isinstance(content, str) and available[mid] == content:",
        "isinstance(content, str):",
        "TestReplyProvenance.test_client_record_with_other_content_is_unverified",
    ),
    (
        "scan_session.py",
        PHASE3_TESTS,
        "D: an unattributable client record is not a limitation",
        "            problems.append("
        'f"client record {mid!r} is not a reply given before this call")\n',
        "            pass\n",
        "TestReplyProvenance.test_client_record_of_a_later_reply_is_unverified",
    ),
    (
        "scan_session.py",
        PHASE3_TESTS,
        "D: a JSON-escaped reply in a non-JSON message goes unnoticed",
        "for a in (0, 1)}",
        "for a in ()}",
        "TestReplyProvenance.test_non_json_user_message_carrying_an_escaped_reply_is_unverified",
    ),
    (
        "scan_session.py",
        PHASE3_TESTS,
        "D: replies without a unique message_id accepted",
        "if not all(ids) or len(set(ids)) != len(ids):",
        "if False:",
        "TestReplyProvenance.test_reply_without_message_id_is_unverified",
    ),
    (
        "scan_session.py",
        PHASE3_TESTS,
        "Codex: replies exempted in calls made before them",
        "                replies(seen),\n",
        "                replies(),\n",
        "TestReplyExemption.test_a_reply_record_before_the_reply_exists_is_not_exempted",
    ),
    (
        "scan_session.py",
        PHASE3_TESTS,
        "Codex: replies exempted outside the user payload",
        '            if m.get("role") == "user":\n',
        "            if True:\n",
        "TestReplyExemption.test_a_reply_record_inside_a_tool_result_is_not_exempted",
    ),
    (
        "scan_session.py",
        PHASE3_TESTS,
        "A: a missing required trace is skipped silently",
        "            missing.append(where)\n",
        "            pass\n",
        "TestTraceCoverage.test_one_missing_candidate_trace_fails_closed",
    ),
    (
        "scan_session.py",
        PHASE3_TESTS,
        "A: candidate records not compared with the step records",
        'if found != expected[role]["succeeded"]:',
        "if False:",
        "TestTraceCoverage.test_candidate_message_missing_from_dialogue_fails_closed",
    ),
    (
        "phase3.py",
        PHASE3_TESTS,
        "B: the scan runs without both keys loaded",
        '    "if missing:\\n"',
        '    "if False:\\n"',
        "TestKeyScanFailsClosed.test_missing_key_is_an_unsuccessful_scan",
    ),
    (
        "phase3.py",
        PHASE3_TESTS,
        "B: the scanner's exit code is not checked",
        "ok = rc == 0 and text.isdigit()",
        "ok = text.isdigit()",
        "TestKeyScanFailsClosed.test_scanner_failure_is_unsuccessful_even_if_it_printed_0",
    ),
    (
        "phase3.py",
        PHASE3_TESTS,
        "B: an unsuccessful scan is not classed harness_error",
        '        return "harness_error"  # the key scan did not succeed: stops the run (S3)',
        "        pass",
        "TestKeyScanFailsClosed.test_missing_keys_file_is_an_unsuccessful_scan",
    ),
    (
        "phase3.py",
        PHASE3_TESTS,
        "C: a row without complete counts as complete",
        'return row.get("complete") is True',
        'return bool(row.get("complete", True))',
        "TestStrictCompleteness.test_classify_treats_every_other_value_as_unknown_usage",
    ),
    (
        "meter.py",
        TESTS,
        "C: a resumed meter treats a row without complete as complete",
        'if row.get("complete") is not True:',
        'if not row.get("complete", True):',
        "TestResumeStrict.test_resumed_meter_stops_on_any_row_not_complete",
    ),
    (
        "driver.py",
        PHASE3_TESTS,
        "C: driver role totals accept a truthy complete",
        'role["complete"] and row.get("complete") is True',
        'role["complete"] and bool(row.get("complete", True))',
        "TestStrictCompleteness.test_driver_role_totals_strict",
    ),
]
AMENDMENTS = {
    "TestResumeStrict": "0d278d5",  # C: strict completeness on resume
    "TestReservation": "f113026",  # 0f02f99 reservation upper bound
    "TestUnknownUsage": "f113026",  # 0f02f99 cut stream / provisional usage
    "TestStalePort": "f113026",  # 0f02f99 stale port file
    "TestGradingWallTime": "f113026",  # 0f02f99 grader wall-time bound
    "TestResume": "0f02f99",  # 18a448c spend carried across a resume
    "TestSigterm": "0f02f99",  # 18a448c in-flight calls on SIGTERM
    "TestPreHeaderDrop.test_drop_before_headers_is_charged": "18a448c",  # bc16965
    "TestResponses.test_priced_from_terminal_event": "3f59184",  # 29eab33 Responses pricing
    "TestResponses.test_server_side_state_refused": "3f59184",  # 29eab33
    "TestResponses.test_reserves_max_output_tokens": "3f59184",  # 29eab33
    "TestCacheWrite": "8fe99c7",  # cache-write pricing per TTL, fail closed
    # R2: Chat Completions cache writes priced (fixed after 31fa547)
    "TestChatCacheWrite.test_partial_writes": "31fa547",
    "TestChatCacheWrite.test_near_full_writes_smoke_shape": "31fa547",
    "TestChatCacheWrite.test_mixed_reads_and_writes": "31fa547",
    "TestChatCacheWrite.test_long_context": "31fa547",
    "TestChatCacheWrite.test_reservation_covers_all_input_written": "31fa547",
}
# kept alongside an amendment, but the behaviour predates it: no red revision
# (a Responses stream with no terminal usage was already unknown before 29eab33:
# the older meter read no usage from it at all)
# R2 safeguards and unchanged behaviour: these already failed closed (or priced
# zero writes) before the correction, so they have no red revision
GUARDS = [
    "TestChatCacheWrite.test_zero_writes_unchanged",
    "TestChatCacheWrite.test_writes_plus_cached_above_prompt_fail_closed",
    "TestChatCacheWrite.test_invalid_counts_fail_closed",
    "TestChatCacheWrite.test_non_integer_counts_fail_closed",
    "TestChatCacheWrite.test_missing_write_price_fails_closed",
    "TestChatCacheWrite.test_other_model_writes_fail_closed",
    "TestPreHeaderDrop.test_connection_refused_is_free",
    "TestResponses.test_no_terminal_event_is_unknown",
]


def export(rev, into):
    archive = subprocess.run(
        ["git", "-C", str(CODE), "archive", rev, "--", "."],
        check=True,
        capture_output=True,
    ).stdout
    path = Path(into) / rev
    path.mkdir()
    with tempfile.TemporaryFile() as f:
        f.write(archive)
        f.seek(0)
        with tarfile.open(fileobj=f) as tar:
            tar.extractall(path, filter="data")
    return path


def ids(selector):
    """The test ids a selector covers, from the current test file."""
    out = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, unittest; sys.path.insert(0, sys.argv[1]); import test_accounting as t;"
            "s = unittest.defaultTestLoader.loadTestsFromName(sys.argv[2], t)\n"
            "def walk(x):\n"
            "    for y in x:\n"
            "        yield from (walk(y) if isinstance(y, unittest.TestSuite) else [y.id()])\n"
            "print('\\n'.join(walk(s)))",
            str(HERE),
            selector,
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()
    return [i.split("test_accounting.", 1)[1] for i in ids_clean(out)]


def ids_clean(lines):
    return [x for x in lines if x.startswith("test_accounting.")]


def run(test, code_dir, tests=TESTS):
    env = {**os.environ, "SWECLAR_DIR": str(code_dir)}
    done = subprocess.run(
        [sys.executable, str(tests), test], env=env, capture_output=True, text=True, timeout=120
    )
    last = [x for x in done.stderr.splitlines() if x.strip()]
    reason = next(
        (x for x in reversed(last) if "Error" in x or "assert" in x.lower()),
        last[-1] if last else "",
    )
    return done.returncode == 0, reason[:200]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    results, bad = [], 0
    with tempfile.TemporaryDirectory(prefix="swe-clar-redproof-") as tmp:
        exported = {}
        selectors = [(s, o, TESTS) for s, o in AMENDMENTS.items()]
        selectors += [(g, None, TESTS) for g in GUARDS]
        selectors += [(s, o, BUILD_TESTS) for s, o in BUILD_AMENDMENTS.items()]
        selectors += [(g, None, BUILD_TESTS) for g in BUILD_GUARDS]
        selectors += [(s, o, PHASE3_TESTS) for s, o in PHASE3_AMENDMENTS.items()]
        selectors += [(g, None, PHASE3_TESTS) for g in PHASE3_GUARDS]
        for selector, old, tests in selectors:
            for test in ids(selector) if tests == TESTS else [selector]:
                now_ok, now_why = run(test, CODE, tests)
                row = {"test": test, "current": "pass" if now_ok else "FAIL"}
                if not now_ok:
                    row["current_reason"] = now_why
                if old:
                    exported.setdefault(old, export(old, tmp) if old not in exported else None)
                    old_ok, old_why = run(test, exported[old], tests)
                    row.update(
                        {"old_rev": old, "old": "pass" if old_ok else "fail", "old_reason": old_why}
                    )
                    red = now_ok and not old_ok
                else:
                    row["old"] = "guard (no amendment revision)"
                    red = now_ok
                row["ok"] = red
                bad += not red
                results.append(row)
                print(("ok  " if red else "BAD ") + json.dumps(row), flush=True)
        mutants = [("phase3.py", PHASE3_TESTS, *m) for m in MUTANTS]
        mutants += [("build_env.py", BUILD_TESTS, *m) for m in BUILD_MUTANTS]
        mutants += [("phase3.py", PHASE3_TESTS, *m) for m in RESTRICTED_MUTANTS]
        mutants += [("meter.py", TESTS, *m) for m in METER_MUTANTS]
        mutants += [("phase3.py", PHASE3_TESTS, *m) for m in RUNNER_MUTANTS]
        mutants += [("phase3.py", PHASE3_TESTS, *m) for m in ACCEPTED_MUTANTS]
        mutants += ABC_MUTANTS
        for n, (target, tests, what, original, mutant, test) in enumerate(mutants):
            code = Path(tmp) / ("mutant-%d" % n)
            shutil.copytree(CODE, code, ignore=shutil.ignore_patterns("tests", "__pycache__"))
            src = (code / target).read_text()
            assert src.count(original) == 1, original
            (code / target).write_text(src.replace(original, mutant))
            now_ok, now_why = run(test, CODE, tests)
            mut_ok, mut_why = run(test, code, tests)
            row = {
                "test": test,
                "current": "pass" if now_ok else "FAIL",
                "mutant": what,
                "old": "pass" if mut_ok else "fail",
                "old_reason": mut_why,
                "ok": now_ok and not mut_ok,
            }
            bad += not row["ok"]
            results.append(row)
            print(("ok  " if row["ok"] else "BAD ") + json.dumps(row), flush=True)
    if args.json:
        args.json.write_text(json.dumps(results, indent=2) + "\n")
    print(f"{len(results) - bad}/{len(results)} red-proofs hold")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

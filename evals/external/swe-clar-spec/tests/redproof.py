#!/usr/bin/env python3
"""Red-proof the adapter and manifest tests (#479): each test must pass on this
checkout and fail on a seeded mutant of the code it guards.

    python3 tests/redproof.py [--json out.json]

A mutant is this directory copied to a temporary one with one piece of text
replaced; the test runs against the copy (SPEC_EVAL_DIR). A test with no
mutant must be listed in GUARDS with the reason, or the run is BAD.
No model, no network, no git history.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
CODE = HERE.parent
sys.path.insert(0, str(HERE))

# (file mutated, what the mutant breaks, original text, mutant text, test file,
# the tests that must fail on it)
MUTANTS = [
    # ---- proc.py: the bounded process, the raw file, the environment ----
    (
        "proc.py",
        "raw events: the CLI's stdout is not written to the raw file",
        "stdout=out,",
        "stdout=subprocess.PIPE,",
        "test_cli",
        [
            "TestRawEvents.test_claude_raw_events_kept_byte_for_byte",
            "TestRawEvents.test_codex_raw_events_kept_byte_for_byte",
        ],
    ),
    (
        "proc.py",
        "raw events: an existing raw file is overwritten",
        'open(raw_path, "xb")',
        'open(raw_path, "wb")',
        "test_cli",
        ["TestRawEvents.test_an_existing_raw_file_is_never_written_again"],
    ),
    (
        "proc.py",
        "stderr is dropped",
        "stderr=err,",
        "stderr=subprocess.DEVNULL,",
        "test_cli",
        ["TestRawEvents.test_stderr_is_kept_beside_the_events"],
    ),
    (
        "proc.py",
        "timeout: the process is given longer than the limit",
        "child.communicate(prompt.encode(), timeout=timeout)",
        "child.communicate(prompt.encode(), timeout=timeout + 5)",
        "test_cli",
        [
            "TestTimeout.test_claude_timeout_kills_the_process_tree",
            "TestTimeout.test_codex_timeout_kills_the_process_tree",
        ],
    ),
    (
        "proc.py",
        "tree kill: only the CLI process is signalled, not its group",
        "os.killpg(pid, sig)",
        "os.kill(pid, sig)",
        "test_cli",
        [
            "TestTimeout.test_claude_timeout_kills_the_process_tree",
            "TestTimeout.test_codex_timeout_kills_the_process_tree",
            "TestTimeout.test_a_tree_that_ignores_sigterm_is_killed",
            "TestTimeout.test_a_child_left_behind_by_a_finished_call_is_killed",
        ],
    ),
    (
        "proc.py",
        "the prompt is not sent on stdin",
        "child.communicate(prompt.encode(), timeout=timeout)",
        'child.communicate(b"", timeout=timeout)',
        "test_cli",
        ["TestSession.test_the_prompt_goes_in_on_stdin_and_not_in_argv"],
    ),
    (
        "proc.py",
        "credential isolation: the child inherits the whole environment",
        "env = {k: os.environ[k] for k in (*BASE_ENV, *allow) if k in os.environ}",
        "env = dict(os.environ)",
        "test_cli",
        [
            "TestCredentialIsolation.test_the_child_inherits_nothing_but_the_allow_list",
            "TestCredentialIsolation.test_only_the_named_credential_variable_is_passed",
        ],
    ),
    (
        "proc.py",
        "credential isolation: the named credential variable is not passed",
        "for k in (*BASE_ENV, *allow) if",
        "for k in BASE_ENV if",
        "test_cli",
        ["TestCredentialIsolation.test_only_the_named_credential_variable_is_passed"],
    ),
    (
        "proc.py",
        "telemetry: a field the CLI did not report reads as a measured zero",
        'return label(None, "unavailable")',
        'return label(0, "measured")',
        "test_cli",
        ["TestTelemetry.test_a_field_the_cli_did_not_report_is_unavailable_not_zero"],
    ),
    # ---- cli_claude.py ----
    (
        "cli_claude.py",
        "session: a new session is asked for with --resume",
        'argv += ["--resume", session_id] if resume else ["--session-id", session_id]',
        'argv += ["--resume", session_id]',
        "test_cli",
        ["TestSession.test_claude_creates_a_session_under_its_own_id"],
    ),
    (
        "cli_claude.py",
        "session: a continued session is started as a new one",
        'argv += ["--resume", session_id] if resume else ["--session-id", session_id]',
        'argv += ["--session-id", session_id]',
        "test_cli",
        ["TestSession.test_claude_continues_a_session"],
    ),
    (
        "cli_claude.py",
        "session_mismatch: a claude call in another session passes as a good call",
        "elif set(sessions) - {session_id}:",
        "elif False:",
        "test_cli",
        [
            "TestSession.test_claude_resume_into_another_session_is_a_mismatch",
            "TestSession.test_claude_new_session_under_another_id_is_a_mismatch",
        ],
    ),
    (
        "cli_claude.py",
        "session_mismatch: only the first reported session id is looked at",
        "elif set(sessions) - {session_id}:",
        "elif set(sessions[:1]) - {session_id}:",
        "test_cli",
        ["TestSession.test_claude_session_mismatch_in_a_later_event"],
    ),
    (
        "cli_claude.py",
        "session: the reported id is recorded as the requested one",
        '"requested_session_id": session_id,',
        '"requested_session_id": sessions[0] if sessions else session_id,',
        "test_cli",
        ["TestSession.test_claude_resume_into_another_session_is_a_mismatch"],
    ),
    (
        "cli_claude.py",
        "session: the requested id is recorded as reported when none is",
        'proc.reported({"id": sessions[0] if sessions else None}, "id")',
        'proc.reported({"id": sessions[0] if sessions else session_id}, "id")',
        "test_cli",
        ["TestSession.test_claude_session_id_not_reported_is_unavailable_not_a_mismatch"],
    ),
    (
        "cli_claude.py",
        "session: a reported id is not recorded",
        'proc.reported({"id": sessions[0] if sessions else None}, "id")',
        'proc.reported({}, "id")',
        "test_cli",
        ["TestSession.test_claude_requested_and_reported_session_ids_are_recorded_apart"],
    ),
    (
        "cli_claude.py",
        "session_mismatch: an unreported session id is a mismatch",
        "elif set(sessions) - {session_id}:",
        "elif set(sessions) != {session_id}:",
        "test_cli",
        ["TestSession.test_claude_session_id_not_reported_is_unavailable_not_a_mismatch"],
    ),
    (
        "cli_claude.py",
        "session_mismatch: ranked below timeout",
        '    elif set(sessions) - {session_id}:\n        error = "session_mismatch"\n'
        '    elif done["timed_out"]:\n        error = "timeout"\n',
        '    elif done["timed_out"]:\n        error = "timeout"\n'
        '    elif set(sessions) - {session_id}:\n        error = "session_mismatch"\n',
        "test_cli",
        ["TestSession.test_session_mismatch_ranks_after_model_mismatch_and_before_timeout"],
    ),
    (
        "cli_codex.py",
        "session_mismatch: a codex resume into another session passes as a good call",
        "elif set(sessions) - {session_id}:",
        "elif False:",
        "test_cli",
        [
            "TestSession.test_codex_resume_into_another_session_is_a_mismatch",
            "TestSession.test_codex_two_session_ids_in_one_call_is_a_mismatch",
        ],
    ),
    (
        "cli_codex.py",
        "session: the reported id replaces the resumed one",
        "session_id = resume or (sessions[0] if sessions else None)",
        "session_id = (sessions[0] if sessions else None) or resume",
        "test_cli",
        ["TestSession.test_codex_resume_into_another_session_is_a_mismatch"],
    ),
    (
        "cli_codex.py",
        "session_mismatch: an unreported session id on a resume is a mismatch",
        "elif set(sessions) - {session_id}:",
        "elif set(sessions) != {session_id}:",
        "test_cli",
        ["TestSession.test_codex_session_id_not_reported_on_resume_is_unavailable_not_a_mismatch"],
    ),
    (
        "cli_claude.py",
        "model: a fallback model is passed",
        '"--model", model]',
        '"--model", model, "--fallback-model", "another"]',
        "test_cli",
        ["TestSession.test_the_model_is_explicit_and_there_is_no_fallback"],
    ),
    (
        "cli_claude.py",
        "the CLI version is not recorded",
        "version = proc.cli_version(cli, env)",
        "version = None",
        "test_cli",
        ["TestSession.test_the_cli_version_is_recorded"],
    ),
    (
        "cli_claude.py",
        "structured output is not captured",
        '"structured": result.get("structured_output") if result else None,',
        '"structured": None,',
        "test_cli",
        ["TestOutput.test_claude_final_text_and_structured_output"],
    ),
    (
        "cli_claude.py",
        "errors: the exit code is compared with the wrong value",
        'elif done["exit_code"] != 0:',
        'elif done["exit_code"] != 1:',
        "test_cli",
        ["TestErrors.test_success_has_no_error"],
    ),
    (
        "cli_claude.py",
        "errors: a missing CLI is not classified",
        'if done["missing"]:',
        "if False:",
        "test_cli",
        ["TestErrors.test_cli_missing"],
    ),
    (
        "cli_claude.py",
        "errors: a non-zero exit is not classified",
        'elif done["exit_code"] != 0:',
        "elif False:",
        "test_cli",
        ["TestErrors.test_nonzero_exit"],
    ),
    (
        "cli_claude.py",
        "errors: malformed or truncated output passes as a good call",
        "elif malformed or not result:",
        "elif False:",
        "test_cli",
        ["TestErrors.test_claude_malformed_output"],
    ),
    (
        "cli_claude.py",
        "model_unreported: a call with no model identity passes as a good call",
        "elif not identified:",
        "elif False:",
        "test_cli",
        ["TestErrors.test_claude_no_model_identity_reported_is_not_a_good_call"],
    ),
    (
        "cli_claude.py",
        "model_unreported: an empty or non-string model counts as an identity",
        "return value if isinstance(value, str) and value else None",
        "return value",
        "test_cli",
        ["TestErrors.test_claude_no_model_identity_reported_is_not_a_good_call"],
    ),
    (
        "cli_claude.py",
        "model_unreported: one init event with an identity covers the others",
        'identified = bool(inits) and all(name(e.get("model")) for e in inits)',
        'identified = bool(inits) and any(name(e.get("model")) for e in inits)',
        "test_cli",
        ["TestErrors.test_claude_a_later_init_event_without_a_model_identity"],
    ),
    (
        "cli_claude.py",
        "model_unreported: outranks timeout, a non-zero exit and malformed output",
        "    elif malformed or not result:",
        "    elif not identified:\n"
        '        error = "model_unreported"\n'
        "    elif malformed or not result:",
        "test_cli",
        ["TestErrors.test_claude_no_model_identity_does_not_hide_another_class"],
    ),
    (
        "cli_claude.py",
        "errors: a failed result passes as a good call",
        'elif result.get("is_error") or result.get("subtype") != "success":',
        "elif False:",
        "test_cli",
        ["TestErrors.test_error_result"],
    ),
    (
        "cli_claude.py",
        "model_mismatch: a different reported model is accepted (a silent fallback)",
        'models = {e["model"] for e in inits if name(e.get("model"))}',
        "models = set()",
        "test_cli",
        ["TestErrors.test_claude_model_mismatch"],
    ),
    (
        "cli_claude.py",
        "model_mismatch: another model in an assistant message is accepted",
        'models |= {m["model"] for m in messages if name(m.get("model"))}',
        "pass",
        "test_cli",
        ["TestErrors.test_claude_model_mismatch_in_an_assistant_message"],
    ),
    (
        "cli_claude.py",
        "model_mismatch: only the first init event's model is looked at",
        'models = {e["model"] for e in inits if name(e.get("model"))}',
        'models = {e["model"] for e in inits[:1] if name(e.get("model"))}',
        "test_cli",
        ["TestErrors.test_claude_model_mismatch_in_a_later_init_event"],
    ),
    (
        "cli_claude.py",
        "model_mismatch: another model in the result's modelUsage is accepted",
        'models |= set((result or {}).get("modelUsage") or {})',
        "pass",
        "test_cli",
        ["TestErrors.test_claude_model_mismatch_in_the_result_s_model_usage"],
    ),
    (
        "cli_claude.py",
        "telemetry: the CLI's cost estimate is labelled measured",
        'cost, "derived" if cost is not None else "unavailable"',
        'cost, "measured" if cost is not None else "unavailable"',
        "test_cli",
        ["TestTelemetry.test_claude_usage_and_timing_are_labelled"],
    ),
    (
        "cli_claude.py",
        "telemetry: the usage of a call cut short is labelled measured",
        'proc.label(sum(seen), "partial")',
        'proc.label(sum(seen), "measured")',
        "test_cli",
        ["TestTelemetry.test_claude_usage_of_a_call_cut_short_is_partial"],
    ),
    # ---- cli_codex.py ----
    (
        "cli_codex.py",
        "session: the new session id is not read from the events",
        'e.get("thread_id") for',
        'e.get("session_id") for',
        "test_cli",
        ["TestSession.test_codex_reads_the_new_session_id_from_the_events"],
    ),
    (
        "cli_codex.py",
        "session: the most recent session is continued, not the named one",
        'argv += ["resume", resume]',
        'argv += ["resume", "--last"]',
        "test_cli",
        ["TestSession.test_codex_continues_a_session"],
    ),
    (
        "cli_codex.py",
        "sandbox: the evaluator may write",
        '"-s", "read-only"]',
        '"-s", "workspace-write"]',
        "test_cli",
        ["TestSession.test_codex_runs_read_only_in_its_own_directory"],
    ),
    (
        "cli_codex.py",
        "a relative raw path is left relative: the child writes the final message elsewhere",
        "raw_path = Path(raw_path).resolve()",
        "raw_path = Path(raw_path)",
        "test_cli",
        ["TestOutput.test_codex_relative_raw_path_with_another_working_directory"],
    ),
    (
        "cli_codex.py",
        "an existing final-message file is read as this call's answer",
        "if last_path.exists():",
        "if False:",
        "test_cli",
        ["TestOutput.test_codex_existing_final_message_file_is_never_read_or_written"],
    ),
    (
        "cli_codex.py",
        "structured output is not parsed",
        "if schema and last_text is not None:",
        "if False:",
        "test_cli",
        ["TestOutput.test_codex_final_message_and_structured_output"],
    ),
    (
        "cli_codex.py",
        "structured output that is not JSON passes as a good call",
        "            malformed += 1",
        "            pass",
        "test_cli",
        ["TestOutput.test_codex_structured_output_that_is_not_json_is_malformed"],
    ),
    (
        "cli_codex.py",
        "errors: output with no completed turn, final message or session passes",
        'elif malformed or not seen["completed"] or last_text is None or not session_id:',
        "elif malformed:",
        "test_cli",
        ["TestErrors.test_codex_malformed_output"],
    ),
    (
        "cli_codex.py",
        "errors: an authentication failure is not classified",
        'AUTH = re.compile(r"(?i)not logged in|unauthorized|invalid api key|codex login")',
        'AUTH = re.compile(r"(?!)")',
        "test_cli",
        ["TestErrors.test_auth"],
    ),
    (
        "cli_codex.py",
        "model_mismatch: a different reported model is accepted (a silent fallback)",
        'elif set(seen["models"]) - {model}:',
        "elif False:",
        "test_cli",
        ["TestErrors.test_codex_model_mismatch"],
    ),
    (
        "cli_codex.py",
        "model_mismatch: only the first reported model is looked at",
        'elif set(seen["models"]) - {model}:',
        'elif set(seen["models"][:1]) - {model}:',
        "test_cli",
        ["TestErrors.test_codex_model_mismatch_in_a_later_event"],
    ),
    (
        "cli_codex.py",
        "model: the requested model is assumed when the CLI reports none",
        'proc.label(first, "measured" if first else "unavailable")',
        'proc.label(first or model, "measured")',
        "test_cli",
        ["TestErrors.test_codex_model_not_reported_is_unavailable_never_assumed"],
    ),
    (
        "cli_codex.py",
        "telemetry: the usage of a call cut short is labelled measured",
        'cls = "measured" if seen["completed"] and not done["timed_out"] else "partial"',
        'cls = "measured"',
        "test_cli",
        ["TestTelemetry.test_codex_usage_of_a_call_cut_short_is_partial"],
    ),
    # ---- spec_eval.py: check ----
    (
        "spec_eval.py",
        "check: an installed CLI is reported as missing",
        "for name, v in versions.items() if v is None]",
        "for name, v in versions.items() if v is not None]",
        "test_manifest",
        ["TestCheck.test_the_fixture_passes"],
    ),
    (
        "spec_eval.py",
        "check: a changed frozen file passes",
        "if sha256(base / name) != digest:",
        "if False:",
        "test_manifest",
        ["TestCheck.test_a_changed_frozen_file"],
    ),
    (
        "spec_eval.py",
        "check: changed limits pass",
        'if limits_sha256(limits) != manifest["limits"]["sha256_without_approved_by"]:',
        "if False:",
        "test_manifest",
        ["TestCheck.test_a_changed_limit"],
    ),
    (
        "spec_eval.py",
        "limits hash: approved_by is part of the frozen hash",
        'if k != "approved_by"}',
        'if k != "_note"}',
        "test_manifest",
        ["TestCheck.test_approval_is_the_one_change_allowed_after_the_freeze"],
    ),
    (
        "spec_eval.py",
        "pins: a plugin commit this repository does not have passes",
        "if shown.returncode != 0:",
        'if shown.returncode != 0:\n        pass\n    elif plugin["commit"] == "1" * 40:',
        "test_manifest",
        ["TestCheck.test_plugin_pin_not_a_commit_of_the_repository"],
    ),
    (
        "spec_eval.py",
        "pins: the plugin commit may carry another version",
        'elif json.loads(shown.stdout)["version"] != plugin["version"]:',
        "elif False:",
        "test_manifest",
        ["TestCheck.test_plugin_pin_at_another_version"],
    ),
    (
        "spec_eval.py",
        "pins: an abbreviated commit id passes",
        'if not SHA1.fullmatch(pin["commit"]):',
        "if False:",
        "test_manifest",
        ["TestCheck.test_an_abbreviated_upstream_pin"],
    ),
    (
        "spec_eval.py",
        "check: a missing CLI passes",
        "for name, v in versions.items() if v is None]",
        "for name, v in versions.items() if False]",
        "test_manifest",
        ["TestCheck.test_cli_not_installed"],
    ),
    (
        "spec_eval.py",
        "generate: starts on a CLI at another version than the manifest records",
        "if version not in (None, recorded):",
        "if False:",
        "test_manifest",
        ["TestCheck.test_cli_at_another_version_refuses_generate_but_keeps_the_protocol_freeze"],
    ),
    # ---- spec_eval.py: the task selection and the schedule ----
    (
        "spec_eval.py",
        "task selection: an absent selection is not reported",
        "    if not path.exists():\n        return [",
        "    if not path.exists():\n        return []\n    if False:\n        return [",
        "test_manifest",
        ["TestTaskSelection.test_absent"],
    ),
    (
        "spec_eval.py",
        "task selection: an unapproved selection passes",
        'if not selection.get("approved_by"):',
        "if False:",
        "test_manifest",
        ["TestTaskSelection.test_not_approved"],
    ),
    (
        "spec_eval.py",
        "task selection: a selection changed after the freeze passes",
        'if sha256(path) != d["task_selection"]["sha256"]:',
        "if False:",
        "test_manifest",
        ["TestTaskSelection.test_changed_after_the_freeze"],
    ),
    (
        "spec_eval.py",
        "task selection: a task named twice passes",
        'if len(ids) != d["tasks_count"] or len(set(ids)) != len(ids):',
        'if len(ids) != d["tasks_count"]:',
        "test_manifest",
        ["TestTaskSelection.test_not_three_distinct_tasks"],
    ),
    (
        "spec_eval.py",
        "task selection: a selection at another upstream commit passes",
        'if selection.get("upstream_commit") != manifest["pins"]["upstream"]["commit"]:',
        "if False:",
        "test_manifest",
        ["TestTaskSelection.test_at_another_upstream_commit"],
    ),
    (
        "spec_eval.py",
        "freeze: the schedule is frozen over an unapproved selection",
        'if path.exists() and json.loads(path.read_text()).get("approved_by"):',
        "if path.exists():",
        "test_manifest",
        ["TestTaskSelection.test_freeze_does_not_freeze_over_an_unapproved_selection"],
    ),
    (
        "spec_eval.py",
        "schedule: the seed is ignored",
        '":".join([seed, *map(str, parts)])',
        '":".join(map(str, parts))',
        "test_manifest",
        [
            "TestSchedule.test_twelve_runs_every_task_under_every_arm_once",
            "TestSchedule.test_frozen_schedule_of_the_fixture",
        ],
    ),
    (
        "spec_eval.py",
        "schedule: the arm order is the caller's, not the seed's",
        'for arm in sorted(arms, key=lambda a: h("arm", task, rep, a)):',
        "for arm in arms:",
        "test_manifest",
        ["TestSchedule.test_the_order_is_the_seed_s_not_the_selection_file_s"],
    ),
    (
        "spec_eval.py",
        "schedule: a schedule that does not reproduce passes",
        'if hashlib.sha256(canonical(plan)).hexdigest() != d["schedule_sha256"]:',
        "if False:",
        "test_manifest",
        ["TestSchedule.test_a_changed_seed_does_not_reproduce"],
    ),
    (
        "spec_eval.py",
        "schedule: a reordered or truncated recorded schedule passes",
        'if d["schedule"] != [e["run_id"] for e in plan]:',
        "if False:",
        "test_manifest",
        ["TestSchedule.test_a_reordered_or_truncated_recorded_schedule"],
    ),
    # ---- spec_eval.py: the judgment scope ----
    (
        "spec_eval.py",
        "judgment scope: an entry for a task outside the selection passes",
        'if entry.get("task") not in ids:',
        "if False:",
        "test_manifest",
        ["TestJudgmentScope.test_an_entry_for_a_task_that_is_not_selected"],
    ),
    (
        "spec_eval.py",
        "judgment scope: any kind passes",
        'if entry.get("kind") not in KINDS:',
        "if False:",
        "test_manifest",
        ["TestJudgmentScope.test_a_kind_outside_the_closed_set"],
    ),
    (
        "spec_eval.py",
        "judgment scope: a known tension may be relaxed, an undefined behaviour judged",
        'elif entry.get("judgment") != KINDS[entry["kind"]]:',
        "elif False:",
        "test_manifest",
        ["TestJudgmentScope.test_a_judgment_that_is_not_its_kind_s"],
    ),
    (
        "spec_eval.py",
        "judgment scope: an entry need not say what it narrows",
        'for k in ("unit", "scope", "reason"):',
        'for k in ("unit", "reason"):',
        "test_manifest",
        ["TestJudgmentScope.test_an_entry_without_its_unit_scope_or_reason"],
    ),
    (
        "spec_eval.py",
        "judgment scope: a blank field counts as given",
        "if not (isinstance(entry.get(k), str) and entry[k].strip()):",
        "if entry.get(k) is None:",
        "test_manifest",
        ["TestJudgmentScope.test_an_entry_without_its_unit_scope_or_reason"],
    ),
    (
        "spec_eval.py",
        "judgment scope: a selection that declares none passes",
        "if not isinstance(scope, list):",
        "if False:",
        "test_manifest",
        ["TestJudgmentScope.test_a_selection_without_a_judgment_scope"],
    ),
    (
        "spec_eval.py",
        "judgment scope: an empty declaration is refused",
        "if not isinstance(scope, list):",
        "if not scope:",
        "test_manifest",
        ["TestJudgmentScope.test_an_empty_judgment_scope_is_a_declaration_too"],
    ),
    # ---- spec_eval.py: an approval does not survive a protocol change ----
    (
        "spec_eval.py",
        "freeze: runs over an approved execution freeze and keeps the approval",
        'if execution["state"] == "established" or execution["approved_by"] or limits.get(',
        "if False and limits.get(",
        "test_manifest",
        ["TestApprovalDoesNotSurviveAChange.test_freeze_refuses_over_an_approved_execution_freeze"],
    ),
    (
        "spec_eval.py",
        "freeze: an established state with no approver does not stop it",
        'if execution["state"] == "established" or execution["approved_by"] or limits.get(',
        'if execution["approved_by"] or limits.get(',
        "test_manifest",
        ["TestApprovalDoesNotSurviveAChange.test_each_standing_approval_alone_refuses_freeze"],
    ),
    (
        "spec_eval.py",
        "freeze: an approver on a state not yet established does not stop it",
        'if execution["state"] == "established" or execution["approved_by"] or limits.get(',
        'if execution["state"] == "established" or limits.get(',
        "test_manifest",
        ["TestApprovalDoesNotSurviveAChange.test_each_standing_approval_alone_refuses_freeze"],
    ),
    (
        "spec_eval.py",
        "freeze: approved limits do not stop it",
        'or execution["approved_by"] or limits.get(',
        'or execution["approved_by"] or {}.get(',
        "test_manifest",
        ["TestApprovalDoesNotSurviveAChange.test_each_standing_approval_alone_refuses_freeze"],
    ),
    (
        "spec_eval.py",
        "generate: an approval for another protocol digest counts",
        'elif execution["protocol_digest"] != digest:',
        "elif False:",
        "test_manifest",
        ["TestApprovalDoesNotSurviveAChange.test_an_approval_with_a_stale_digest_refuses_generate"],
    ),
    (
        "spec_eval.py",
        "digest: the frozen files are left out",
        '"frozen_files": {name: sha256(base / name) for name in manifest["frozen_files"]},',
        '"frozen_files": None,',
        "test_manifest",
        [
            "TestApprovalDoesNotSurviveAChange.test_the_digest_moves_with_everything_the_protocol_freeze_fixes"
        ],
    ),
    (
        "spec_eval.py",
        "digest: the limits are left out",
        '"limits": limits_sha256(limits),',
        '"limits": None,',
        "test_manifest",
        [
            "TestApprovalDoesNotSurviveAChange.test_the_digest_moves_with_everything_the_protocol_freeze_fixes"
        ],
    ),
    (
        "spec_eval.py",
        "digest: the task selection is left out",
        '"task_selection": sha256(path) if selection else None,',
        '"task_selection": None,',
        "test_manifest",
        [
            "TestApprovalDoesNotSurviveAChange.test_the_digest_moves_with_everything_the_protocol_freeze_fixes"
        ],
    ),
    (
        "spec_eval.py",
        "digest: the schedule is left out",
        '"schedule": planned(manifest, selection) if selection else None,',
        '"schedule": None,',
        "test_manifest",
        [
            "TestApprovalDoesNotSurviveAChange.test_the_digest_moves_with_everything_the_protocol_freeze_fixes"
        ],
    ),
    (
        "spec_eval.py",
        "digest: the protocol revision is left out",
        'fixed = {\n        "protocol_revision": manifest["protocol_freeze"]["protocol_revision"],',
        'fixed = {\n        "protocol_revision": None,',
        "test_manifest",
        [
            "TestApprovalDoesNotSurviveAChange.test_the_digest_moves_with_everything_the_protocol_freeze_fixes"
        ],
    ),
    (
        "spec_eval.py",
        "digest: the limits' approval is part of it",
        '"limits": limits_sha256(limits),',
        '"limits": canonical(limits).decode(),',
        "test_manifest",
        ["TestApprovalDoesNotSurviveAChange.test_the_digest_does_not_move_with_an_approval"],
    ),
    (
        "spec_eval.py",
        "check: a revision raised with no freeze passes",
        'if not problems and digest != manifest["protocol_freeze"]["protocol_digest"]:',
        "if False:",
        "test_manifest",
        [
            "TestApprovalDoesNotSurviveAChange.test_a_revision_raised_without_a_freeze_is_a_check_problem"
        ],
    ),
    # ---- spec_eval.py: the generate refusal ----
    (
        "spec_eval.py",
        "generate: starts with no execution manifest freeze",
        'if execution["state"] != "established" or not execution["approved_by"]:',
        "if False:",
        "test_manifest",
        ["TestGenerateRefusal.test_no_execution_freeze_refuses_generate"],
    ),
    (
        "spec_eval.py",
        "generate: an execution freeze nobody approved counts",
        'if execution["state"] != "established" or not execution["approved_by"]:',
        'if execution["state"] != "established":',
        "test_manifest",
        ["TestGenerateRefusal.test_no_execution_freeze_refuses_generate"],
    ),
    (
        "spec_eval.py",
        "generate: an execution freeze for an older protocol revision counts",
        'elif execution["protocol_revision"] != manifest["protocol_freeze"]["protocol_revision"]:',
        "elif False:",
        "test_manifest",
        [
            "TestGenerateRefusal.test_an_execution_freeze_for_another_protocol_revision_refuses_generate"
        ],
    ),
    (
        "spec_eval.py",
        "freeze: the protocol freeze establishes the execution manifest freeze",
        "    manifest_path.write_text(json.dumps(manifest, indent=2)",
        '    manifest["execution_freeze"]["state"] = "established"\n'
        "    manifest_path.write_text(json.dumps(manifest, indent=2)",
        "test_manifest",
        ["TestGenerateRefusal.test_the_protocol_freeze_never_establishes_the_execution_freeze"],
    ),
    (
        "spec_eval.py",
        "generate: an approved, confirmed manifest gets no answer",
        "if not (problems or refused):",
        "if False:",
        "test_manifest",
        ["TestGenerateRefusal.test_approved_and_confirmed_is_not_refused_but_not_implemented"],
    ),
    (
        "spec_eval.py",
        "generate: starts with unapproved limits",
        'if not limits.get("approved_by"):',
        "if False:",
        "test_manifest",
        ["TestGenerateRefusal.test_unapproved_limits_refuse_generate"],
    ),
    (
        "spec_eval.py",
        "generate: starts with a limit that has no value",
        'if v is None and k != "approved_by":',
        "if False:",
        "test_manifest",
        ["TestGenerateRefusal.test_a_limit_with_no_value_refuses_generate"],
    ),
    (
        "spec_eval.py",
        "generate: any truthy `confirmed` counts as a confirmed model",
        'if not m["model_id"] or m["confirmed"] is not True:',
        'if not m["model_id"] or not m["confirmed"]:',
        "test_manifest",
        ["TestGenerateRefusal.test_an_unconfirmed_model_refuses_generate"],
    ),
    (
        "spec_eval.py",
        "generate: starts with a model that has no identifier",
        'if not m["model_id"] or m["confirmed"] is not True:',
        'if m["confirmed"] is not True:',
        "test_manifest",
        ["TestGenerateRefusal.test_a_model_with_no_id_refuses_generate"],
    ),
    (
        "spec_eval.py",
        "generate: a failed check is not a reason to refuse",
        "for line in problems + refused:",
        "for line in refused:",
        "test_manifest",
        ["TestGenerateRefusal.test_a_failed_check_refuses_generate"],
    ),
]
# tests with no mutant: they read the committed manifest and limits, which are
# data, not code a mutant can break
GUARDS = [
    "test_manifest.TestCommittedManifest.test_frozen_files_and_limits_match",
    "test_manifest.TestCommittedManifest.test_design_is_three_tasks_four_arms_once",
    "test_manifest.TestCommittedManifest.test_nothing_in_it_is_approved_or_confirmed",
    "test_manifest.TestCommittedManifest.test_the_protocol_is_frozen_and_the_execution_manifest_is_not",
    "test_manifest.TestCommittedManifest.test_the_task_selection_is_approved_and_frozen_over",
]


def all_tests():
    def walk(suite):
        for x in suite:
            yield from walk(x) if isinstance(x, unittest.TestSuite) else [x.id()]

    names = ["test_cli", "test_manifest"]
    return sorted(walk(unittest.defaultTestLoader.loadTestsFromNames(names)))


def run(module, test, code_dir):
    env = {**os.environ, "SPEC_EVAL_DIR": str(code_dir)}
    done = subprocess.run(
        [sys.executable, str(HERE / (module + ".py")), test],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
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
    results, bad, proved = [], 0, set(GUARDS)
    with tempfile.TemporaryDirectory(prefix="spec-eval-redproof-") as tmp:
        for n, (target, what, original, mutant, module, tests) in enumerate(MUTANTS):
            code = Path(tmp) / ("mutant-%d" % n)
            shutil.copytree(CODE, code, ignore=shutil.ignore_patterns("tests", "__pycache__"))
            src = (code / target).read_text()
            assert src.count(original) == 1, original
            (code / target).write_text(src.replace(original, mutant))
            for test in tests:
                now_ok, now_why = run(module, test, CODE)
                mut_ok, mut_why = run(module, test, code)
                row = {
                    "test": f"{module}.{test}",
                    "current": "pass" if now_ok else "FAIL",
                    "mutant": what,
                    "on_mutant": "pass" if mut_ok else "fail",
                    "reason": mut_why if now_ok else now_why,
                    "ok": now_ok and not mut_ok,
                }
                proved.add(row["test"])
                bad += not row["ok"]
                results.append(row)
                print(("ok  " if row["ok"] else "BAD ") + json.dumps(row), flush=True)
    for test in all_tests():
        if test not in proved:
            bad += 1
            results.append({"test": test, "ok": False, "mutant": None})
            print("BAD " + json.dumps({"test": test, "reason": "no mutant and not a guard"}))
    if args.json:
        args.json.write_text(json.dumps(results, indent=2) + "\n")
    print(f"{len(results) - bad}/{len(results)} red-proofs hold")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

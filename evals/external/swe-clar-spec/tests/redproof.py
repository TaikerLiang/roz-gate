#!/usr/bin/env python3
"""Red-proof the adapter and manifest tests (#479): each test must pass on this
checkout and fail on a seeded mutant of the code it guards.

    python3 tests/redproof.py [--json out.json]

A mutant is this directory copied to a temporary one with one piece of text
replaced; the test runs against the copy (SPEC_EVAL_DIR), beside a link to
`hil-bench/`. A test with no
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
    # ---- client_adapter.py: the upstream texts ----
    (
        "client_adapter.py",
        "upstream texts: the Client's output-format suffix is dropped",
        'constants["CLIENT_SYSTEM"] + ast.literal_eval(suffix)',
        'constants["CLIENT_SYSTEM"]',
        "test_client",
        ["TestUpstreamTexts.test_the_texts_in_effect_are_read_from_the_checkout"],
    ),
    (
        "client_adapter.py",
        "upstream texts: a changed file is read anyway",
        "hashlib.sha256((checkout / name).read_bytes()).hexdigest() != digest",
        "not digest",
        "test_client",
        ["TestUpstreamTexts.test_a_file_that_is_not_the_pinned_one_is_refused"],
    ),
    (
        "client_adapter.py",
        "upstream texts: an unpinned prompt file is read",
        "if not {PROMPTS, ROLES} <= set(pins):",
        "if False:",
        "test_client",
        ["TestUpstreamTexts.test_a_prompt_file_with_no_pin_is_refused"],
    ),
    # ---- client_adapter.py: the envelopes ----
    (
        "client_adapter.py",
        "client envelope: an undeclared field passes",
        'if not isinstance(draft, dict) or set(draft) - {"message", "interface_names", CONFLICT}:',
        "if not isinstance(draft, dict):",
        "test_client",
        ["TestEnvelopes.test_the_client_envelope_is_upstreams"],
    ),
    (
        "client_adapter.py",
        "client envelope: an unknown or repeated interface name passes",
        "if len(set(listed)) != len(listed) or set(listed) - set(names):",
        "if False:",
        "test_client",
        ["TestEnvelopes.test_an_interface_name_is_known_and_not_repeated"],
    ),
    (
        "client_adapter.py",
        "supervisor envelope: a revision without an instruction passes",
        'elif not (rewrite or "").strip():',
        "elif False:",
        "test_client",
        ["TestEnvelopes.test_the_supervisor_envelope_is_upstreams"],
    ),
    (
        "client_adapter.py",
        "supervisor envelope: an approval keeps its violations",
        "if violations or rewrite is not None:",
        "if False:",
        "test_client",
        [
            "TestEnvelopes.test_the_supervisor_envelope_is_upstreams",
            "TestTerminalErrors.test_an_inconsistent_approval_approves_nothing",
        ],
    ),
    (
        "client_adapter.py",
        "supervisor envelope: the answer status may be absent",
        'if review.get("client_answer") not in ANSWERS:',
        "if False:",
        "test_client",
        ["TestEnvelopes.test_a_review_without_the_answer_status_is_invalid"],
    ),
    # ---- client_adapter.py: the loop and its terminal errors ----
    (
        "client_adapter.py",
        "loop: an approved reply is tidied before it is released",
        'reply=draft["message"])',
        'reply=" ".join(draft["message"].split()))',
        "test_client",
        ["TestLoop.test_an_approved_draft_is_released_unchanged"],
    ),
    (
        "client_adapter.py",
        "loop: the question is trimmed",
        "client = self._respond(len(past) + 1, text, history)",
        "client = self._respond(len(past) + 1, text.strip(), history)",
        "test_client",
        ["TestLoop.test_both_roles_get_the_question_unchanged"],
    ),
    (
        "client_adapter.py",
        "loop: the next draft does not see the rejected one",
        'previous, instruction = draft["message"], review["rewrite_instruction"]',
        'previous, instruction = None, review["rewrite_instruction"]',
        "test_client",
        ["TestLoop.test_a_revision_goes_back_with_the_draft_and_the_instruction"],
    ),
    (
        "client_adapter.py",
        "loop: only the last attempt is kept",
        "attempts.append(a)",
        "attempts[:] = [a]",
        "test_client",
        ["TestLoop.test_every_draft_and_review_is_kept_apart_from_the_reply"],
    ),
    (
        "client_adapter.py",
        "revision limit: not enforced",
        'if len(attempts) > self.limits["supervisor_revisions_per_reply"]:',
        "if False:",
        "test_client",
        ["TestLoop.test_the_revision_limit_ends_the_exchange_with_nothing_released"],
    ),
    (
        "client_adapter.py",
        "limits: a null limit is accepted",
        "if limits.get(k) is None]",
        "if k not in limits]",
        "test_client",
        ["TestLoop.test_a_limit_without_a_value_is_refused"],
    ),
    (
        "client_adapter.py",
        "question limit: not enforced",
        'elif sum(bool(r["attempts"]) for r in past) >= self.limits["client_questions_per_run"]:',
        "elif False:",
        "test_client",
        ["TestLoop.test_the_question_limit_ends_the_dialogue"],
    ),
    (
        "client_adapter.py",
        "contract conflict: revised like any other violation",
        'if CONFLICT in review["violations"]:',
        "if False:",
        "test_client",
        [
            "TestTerminalErrors.test_a_confirmed_contract_conflict_is_terminal",
            "TestTerminalErrors.test_an_explained_conflict_code_is_the_code",
        ],
    ),
    (
        "client_adapter.py",
        "contract conflict: an explained code is not the code",
        'v.strip().startswith(CONFLICT + ":")',
        "False",
        "test_client",
        ["TestTerminalErrors.test_an_explained_conflict_code_is_the_code"],
    ),
    (
        "client_adapter.py",
        "contract conflict: the Client's own report is enough",
        'if CONFLICT in review["violations"]:',
        'if CONFLICT in review["violations"] or draft.get(CONFLICT):',
        "test_client",
        ["TestTerminalErrors.test_the_clients_own_report_is_not_a_confirmed_conflict"],
    ),
    (
        "client_adapter.py",
        "supervisor output that is not JSON counts as an approval",
        "problem = review_problem(review)",
        "review = review or {k: None for k in REVIEW_SCHEMA['required']} | "
        "{'decision': 'approve', 'violations': [], 'reason': '-', 'client_answer': ANSWERS[0]}\n"
        "            call['error'] = None\n"
        "            problem = review_problem(review)",
        "test_client",
        ["TestTerminalErrors.test_malformed_supervisor_output_approves_nothing"],
    ),
    (
        "client_adapter.py",
        "an invalid client envelope is sent to review",
        'if call["error"] or problem:\n                a.update(decision="invalid_client_output"',
        'if call["error"]:\n                a.update(decision="invalid_client_output"',
        "test_client",
        ["TestTerminalErrors.test_an_invalid_client_envelope_is_never_reviewed"],
    ),
    (
        "client_adapter.py",
        "a review from a failed call (another session) is used",
        'a["decision"] = "supervisor_unavailable"\n                return end('
        '"terminal", error="client.supervision_failed")',
        'a["decision"] = "supervisor_unavailable"\n                call["error"] = None',
        "test_client",
        ["TestTerminalErrors.test_a_review_from_another_session_is_not_used"],
    ),
    (
        "client_adapter.py",
        "a draft from a failed call (another model) is used",
        'a["decision"] = "client_unavailable"\n                return end('
        '"terminal", error="client.supervision_failed")',
        'a["decision"] = "client_unavailable"\n                call["error"] = None',
        "test_client",
        ["TestTerminalErrors.test_a_draft_from_another_model_is_not_used"],
    ),
    (
        "client_adapter.py",
        "a question is asked after a terminal error",
        'if any(r["decision"]["source"] == "terminal_error" for r in past):',
        "if False:",
        "test_client",
        ["TestTerminalErrors.test_nothing_is_asked_after_a_terminal_error"],
    ),
    # ---- client_adapter.py: the conversation, the record, the boundary ----
    (
        "client_adapter.py",
        "conversation: earlier exchanges are forgotten",
        "                for r in past\n                for role, content in (",
        "                for r in past[:0]\n                for role, content in (",
        "test_client",
        ["TestConversation.test_the_next_question_carries_what_the_candidate_was_sent"],
    ),
    (
        "client_adapter.py",
        "conversation: the Client's first, rejected draft is carried",
        '("client", r["decision"]["final_response"]),',
        '("client", r["attempts"][0]["client_draft"]),',
        "test_client",
        ["TestConversation.test_the_next_question_carries_what_the_candidate_was_sent"],
    ),
    (
        "client_adapter.py",
        "record: a question on record is asked again",
        'if r["question_id"] == question_id:',
        "if False:",
        "test_client",
        ["TestConversation.test_a_question_on_record_is_answered_from_the_record"],
    ),
    (
        "client_adapter.py",
        "record: an old answer is given to a changed question",
        'if (r["asked"], r["thread"]) != (text, thread):',
        "if False:",
        "test_client",
        ["TestConversation.test_a_question_id_asked_again_with_another_text_or_thread_is_refused"],
    ),
    (
        "client_adapter.py",
        "leak: the whole exchange is returned",
        "        return released(record)\n",
        "        return record\n",
        "test_client",
        [
            "TestNoLeak.test_only_six_fields_leave_the_evaluators_side",
            "TestNoLeak.test_a_conflict_report_is_never_released",
        ],
    ),
    (
        "client_adapter.py",
        "leak: the Client reads requirement-unit identifiers",
        'if x not in ("ru_id", "benchmark_visibility")}',
        "if x}",
        "test_client",
        ["TestNoLeak.test_the_client_gets_no_benchmark_identifier"],
    ),
    (
        "client_adapter.py",
        "provenance: the calls' session ids are not kept",
        '    "requested_session_id",\n    "reported_session_id",\n',
        "",
        "test_client",
        ["TestProvenance.test_each_call_records_its_requested_and_reported_session"],
    ),
    (
        "client_adapter.py",
        "provenance: where a question was asked is not kept",
        '"origin": origin,',
        '"origin": None,',
        "test_client",
        ["TestProvenance.test_the_question_keeps_where_it_was_asked"],
    ),
    # ---- decision_policy.py ----
    (
        "decision_policy.py",
        "policy: the client response is replaced by the final one",
        '"client_response": reply,',
        '"client_response": final,',
        "test_policy",
        ["TestDecide.test_the_parts_of_a_decision_are_recorded_apart"],
    ),
    (
        "decision_policy.py",
        "policy: a recommendation overrides the client's answer",
        '    if status == "answered":',
        '    if status == "answered" and not found:',
        "test_policy",
        ["TestDecide.test_a_client_answer_wins_over_the_recommendation"],
    ),
    (
        "decision_policy.py",
        "policy: a recommendation fills in a terminal error",
        '    if status == "terminal":',
        '    if status == "terminal" and not found:',
        "test_policy",
        [
            "TestDecide.test_a_terminal_error_is_never_filled_in",
            "TestArmsShareOnePath.test_both_arms_decide_alike",
        ],
    ),
    (
        "decision_policy.py",
        "policy: a delegated decision is recorded as a client answer",
        'return _decision("delegated_recommendation", reply,',
        'return _decision("client_answer", reply,',
        "test_policy",
        ["TestDecide.test_one_recommended_option_is_accepted_as_delegated"],
    ),
    (
        "decision_policy.py",
        "policy: the first of several recommendations is taken",
        (
            "    if len(found) == 1:\n"
            "        added = ACCEPT % found[0]\n"
            '        return _decision("delegated_recommendation", reply'
        ),
        (
            "    if found:\n"
            "        added = ACCEPT % found[0]\n"
            '        return _decision("delegated_recommendation", reply'
        ),
        "test_policy",
        [
            "TestDecide.test_two_recommended_options_are_never_chosen_between",
            "TestArmsShareOnePath.test_both_arms_decide_alike",
        ],
    ),
    (
        "decision_policy.py",
        "policy: a request is made where none is allowed",
        "    if limit > 0:",
        "    if True:",
        "test_policy",
        ["TestDecide.test_a_missing_recommendation_is_asked_for_under_its_id"],
    ),
    (
        "decision_policy.py",
        "policy: the line in a question is not read",
        'found + LINE.findall("\\n".join(lines))',
        "found",
        "test_policy",
        ["TestDecide.test_a_recommendation_line_in_a_question_is_read"],
    ),
    (
        "decision_policy.py",
        "policy: an unknown status is treated as not answered",
        '    if status != "not_answered":',
        "    if False:",
        "test_policy",
        ["TestDecide.test_an_unknown_client_status_decides_nothing"],
    ),
    (
        "decision_policy.py",
        "title: none is passed over",
        "if lines and _is_title(lines[0], requests)",
        "if False",
        "test_policy",
        [
            "TestDecide.test_a_title_that_adds_nothing_is_passed_over",
            "TestArmsShareOnePath.test_both_arms_decide_alike",
        ],
    ),
    (
        "decision_policy.py",
        "title: none is passed over in arm C",
        "if lines and _is_title(lines[0], requests)",
        "if False",
        "test_holder",
        ["TestRecommendation.test_a_titled_recommendation_line_is_read_and_skips_the_client"],
    ),
    (
        "decision_policy.py",
        "title: any first line the plugin could write is passed over",
        'repeated = line in [r["opening"] for r in requests.values()]',
        "repeated = True",
        "test_policy",
        ["TestDecide.test_a_title_that_says_something_is_content"],
    ),
    (
        "decision_policy.py",
        "title: any repeated first line is passed over",
        "repeated and (ITEM.match(line) or TITLE.match(line))",
        "repeated",
        "test_policy",
        ["TestDecide.test_a_title_that_says_something_is_content"],
    ),
    (
        "decision_policy.py",
        "title: every title line is passed over",
        "    title = lines.pop(0) if lines and _is_title(lines[0], requests) else None\n",
        (
            "    title = None\n"
            "    while lines and _is_title(lines[0], requests):\n"
            "        title = lines.pop(0)\n"
        ),
        "test_policy",
        ["TestDecide.test_a_title_that_says_something_is_content"],
    ),
    (
        "decision_policy.py",
        "title: a title alone is a reply",
        "if not named or None in named:",
        "if None in named:",
        "test_policy",
        ["TestDecide.test_a_title_that_says_something_is_content"],
    ),
    (
        "decision_policy.py",
        "title: one that contradicts the id is ignored",
        '    if title and not MARKER.fullmatch(title) and title != request["opening"]:',
        "    if False:",
        "test_policy",
        ["TestDecide.test_a_title_that_names_another_request_contradicts_the_id"],
    ),
    (
        "decision_policy.py",
        "title: a marker contradicts the id",
        "if title and not MARKER.fullmatch(title) and",
        "if title and",
        "test_policy",
        [
            "TestDecide.test_a_title_that_adds_nothing_is_passed_over",
            "TestArmsShareOnePath.test_both_arms_decide_alike",
        ],
    ),
    (
        "decision_policy.py",
        "reply: a message with the line and more is one",
        "    if not named or None in named:\n        return None\n",
        "    named = [x for x in named if x]\n    if not named:\n        return None\n",
        "test_policy",
        [
            "TestDecide.test_the_request_asks_for_a_message_with_only_the_line",
            "TestArmsShareOnePath.test_both_arms_decide_alike",
        ],
    ),
    (
        "decision_policy.py",
        "reply: a question on the line never reaches the Client",
        'if re.search("[?？]", line):',
        "if False:",
        "test_policy",
        [
            "TestDecide.test_the_request_asks_for_a_message_with_only_the_line",
            "TestArmsShareOnePath.test_both_arms_decide_alike",
        ],
    ),
    (
        "decision_policy.py",
        "reply: a tagged line goes to the Client",
        "    if m := TAGGED.fullmatch(line):",
        "    if False:",
        "test_client",
        [
            "TestRequests.test_the_line_alone_is_accepted_with_no_call",
            "TestRequests.test_a_reply_is_no_question_to_the_client",
        ],
    ),
    (
        "decision_policy.py",
        "reply: a tagged line recommends on another question",
        "if not TAGGED.search(x)]",
        "]",
        "test_client",
        ["TestRequests.test_a_tagged_line_recommends_nothing_on_another_question"],
    ),
    (
        "decision_policy.py",
        "id: the latest open request is settled, not the one named",
        "    request = requests.get(one)\n",
        (
            '    one = [i for i, r in requests.items() if r["open"]][-1:]\n'
            "    one = one[0] if one else None\n"
            "    request = requests.get(one)\n"
        ),
        "test_client",
        ["TestRequests.test_a_reply_settles_the_request_it_names"],
    ),
    (
        "decision_policy.py",
        "id: the latest open request is settled, in both arms",
        "    request = requests.get(one)\n",
        (
            '    one = [i for i, r in requests.items() if r["open"]][-1:]\n'
            "    one = one[0] if one else None\n"
            "    request = requests.get(one)\n"
        ),
        "test_policy",
        ["TestArmsShareOnePath.test_both_arms_decide_alike"],
    ),
    (
        "decision_policy.py",
        "id: an unknown one settles the open request",
        "    request = requests.get(one)\n",
        (
            "    if one and one not in requests:\n"
            '        one = [*[i for i, r in requests.items() if r["open"]], one][0]\n'
            "    request = requests.get(one)\n"
        ),
        "test_holder",
        ["TestGates.test_a_reply_that_settles_nothing_opens_no_gate"],
    ),
    (
        "decision_policy.py",
        "id: an unknown one settles, seen by the adapter",
        "    request = requests.get(one)\n",
        (
            "    if one and one not in requests:\n"
            '        one = [*[i for i, r in requests.items() if r["open"]], one][0]\n'
            "    request = requests.get(one)\n"
        ),
        "test_client",
        ["TestRequests.test_a_reply_that_names_no_single_open_request_settles_nothing"],
    ),
    (
        "decision_policy.py",
        "id: a missing one settles the open request",
        "    request = requests.get(one)\n",
        (
            "    if ids == set() and named[0][0] is None:\n"
            '        one = [i for i, r in requests.items() if r["open"]][-1]\n'
            "    request = requests.get(one)\n"
        ),
        "test_client",
        ["TestRequests.test_a_reply_that_names_no_single_open_request_settles_nothing"],
    ),
    (
        "decision_policy.py",
        "id: a missing one settles, and the gate passes",
        "    request = requests.get(one)\n",
        (
            "    if ids == set() and named[0][0] is None:\n"
            '        one = [i for i, r in requests.items() if r["open"]][-1]\n'
            "    request = requests.get(one)\n"
        ),
        "test_holder",
        ["TestGates.test_a_reply_that_settles_nothing_opens_no_gate"],
    ),
    (
        "decision_policy.py",
        "id: a settled one is accepted again",
        'if not request or not request["open"]:',
        "if not request:",
        "test_client",
        [
            "TestRequests.test_a_settled_request_is_not_settled_again",
            "TestRequests.test_two_options_use_the_request_up",
        ],
    ),
    (
        "decision_policy.py",
        "id: one of several is settled",
        "one = ids.pop() if len(ids) == 1 else None",
        "one = named[0][0]",
        "test_client",
        ["TestRequests.test_a_reply_that_names_no_single_open_request_settles_nothing"],
    ),
    (
        "decision_policy.py",
        "id: several options settle one",
        (
            "    if len(found) == 1:\n"
            "        added = ACCEPT % found[0]\n"
            '        return _decision("delegated_recommendation", None'
        ),
        (
            "    if found:\n"
            "        added = ACCEPT % found[0]\n"
            '        return _decision("delegated_recommendation", None'
        ),
        "test_client",
        ["TestRequests.test_two_options_use_the_request_up"],
    ),
    (
        "decision_policy.py",
        "id: several options settle one, and the gate passes",
        (
            "    if len(found) == 1:\n"
            "        added = ACCEPT % found[0]\n"
            '        return _decision("delegated_recommendation", None'
        ),
        (
            "    if found:\n"
            "        added = ACCEPT % found[0]\n"
            '        return _decision("delegated_recommendation", None'
        ),
        "test_holder",
        [
            "TestGates.test_an_ambiguous_reply_opens_no_gate_for_good",
            (
                "TestRecommendation.test_an_ambiguous_reply_leaves_the_item_unresolved_"
                "and_stops_the_holder"
            ),
        ],
    ),
    (
        "decision_policy.py",
        "id: the limit of requests under one is not enforced",
        'if request["made"] < limit:',
        "if True:",
        "test_client",
        [
            "TestRequests.test_two_options_use_the_request_up",
            "TestRequests.test_the_request_limit_counts_one_id",
        ],
    ),
    (
        "decision_policy.py",
        "id: a plain line is refused while no request is open",
        "    if ids == {None} and not any(",
        "    if False and not any(",
        "test_client",
        ["TestRequests.test_the_line_without_an_id_goes_to_the_client_while_no_request_is_open"],
    ),
    (
        "decision_policy.py",
        "id: one option written twice is two",
        "list(dict.fromkeys(option for _, option in named))",
        "[option for _, option in named]",
        "test_client",
        ["TestRequests.test_the_same_option_twice_is_one"],
    ),
    (
        "client_adapter.py",
        "id: one is used again for a new question",
        '"R%03d" % (len(requests) + 1)',
        '"R001"',
        "test_client",
        [
            "TestRequests.test_every_undecided_point_gets_its_own_request",
            "TestRequests.test_a_restart_hands_out_the_same_and_goes_on_counting",
        ],
    ),
    (
        "client_adapter.py",
        "id: one is used again for a new question, in both arms",
        '"R%03d" % (len(requests) + 1)',
        '"R001"',
        "test_policy",
        ["TestArmsShareOnePath.test_both_arms_decide_alike"],
    ),
    (
        "client_adapter.py",
        "id: the requests of each thread are its own",
        "            if made:",
        '            if made and r["thread"] == thread:',
        "test_client",
        ["TestRequests.test_every_undecided_point_gets_its_own_request"],
    ),
    (
        "client_adapter.py",
        "id: one is settled on its own thread only",
        "decision_policy.decide_reply(text, requests, limit)",
        (
            "decision_policy.decide_reply(text, {i: q for i, q in requests.items() if "
            'any(r["thread"] == thread for r in past if r["decision"]["request_id"] == i)}, '
            "limit)"
        ),
        "test_client",
        ["TestRequests.test_a_reply_settles_the_request_it_names"],
    ),
    (
        "client_adapter.py",
        "id: the limit of requests counts a thread's",
        '"R%03d" % (len(requests) + 1), limit',
        (
            '"R%03d" % (len(requests) + 1), limit - any(r["thread"] == thread and '
            'r["decision"]["request_id"] for r in past)'
        ),
        "test_policy",
        ["TestArmsShareOnePath.test_both_arms_decide_alike"],
    ),
    (
        "client_adapter.py",
        "id: a settled request stays open",
        'requests[settled]["open"] = False',
        "pass",
        "test_client",
        [
            "TestRequests.test_a_settled_request_is_not_settled_again",
            "TestRequests.test_the_line_without_an_id_goes_to_the_client_while_no_request_is_open",
        ],
    ),
    (
        "client_adapter.py",
        "id: an answer in between closes the request",
        "            if settled:\n",
        (
            '            if r["decision"]["source"] == "client_answer":\n'
            "                for q in requests.values():\n"
            '                    q["open"] = False\n'
            "            if settled:\n"
        ),
        "test_client",
        ["TestRequests.test_what_comes_between_settles_nothing"],
    ),
    (
        "client_adapter.py",
        "id: a delegation in between closes the request",
        "            if settled:\n",
        (
            '            if r["decision"]["source"] == "delegated_recommendation":\n'
            "                for q in requests.values():\n"
            '                    q["open"] = False\n'
            "            if settled:\n"
        ),
        "test_client",
        [
            "TestRequests.test_what_comes_between_settles_nothing",
            "TestRequests.test_a_reply_settles_the_request_it_names",
        ],
    ),
    (
        "client_adapter.py",
        "another question beside the line is trimmed",
        "client = self._respond(len(past) + 1, text, history)",
        "client = self._respond(len(past) + 1, text.strip(), history)",
        "test_client",
        ["TestRequests.test_another_question_beside_the_line_reaches_the_client_unchanged"],
    ),
    (
        "client_adapter.py",
        "record: a line separator in a message splits its record",
        'self.log.read_text().split("\\n") if line]',
        "self.log.read_text().splitlines() if line]",
        "test_client",
        ["TestRequests.test_a_line_separator_in_a_message_keeps_the_log_readable"],
    ),
    (
        "holder.py",
        "awaited: no id is read",
        "return [x for x in made if x not in settled]",
        "return []",
        "test_holder",
        [
            "TestGates.test_a_gate_waits_for_every_request_by_its_id",
            "TestGates.test_a_reply_that_settles_nothing_opens_no_gate",
            "TestGates.test_a_replay_opens_no_gate",
            "TestApprovals.test_ready_for_dev_waits_for_the_request_whatever_came_between",
            "TestApprovals.test_ready_for_spec_waits_for_the_request_whatever_came_between",
            "TestApprovals.test_a_whole_question_delegated_after_the_request_does_not_settle_it",
            "TestApprovals.test_a_client_answer_does_not_settle_the_request",
        ],
    ),
    (
        "holder.py",
        "awaited: one settled settles them all",
        "return [x for x in made if x not in settled]",
        "return [] if settled - {None} else list(made)",
        "test_holder",
        [
            "TestGates.test_a_gate_waits_for_every_request_by_its_id",
            "TestGates.test_a_replay_opens_no_gate",
        ],
    ),
    (
        "holder.py",
        "awaited: a rejected reply blocks",
        "return [x for x in made if x not in settled]",
        'return [x for x in made if x not in settled or asked[-1]["decision"] == "reply_rejected"]',
        "test_holder",
        ["TestGates.test_a_replay_blocks_nothing_once_every_request_is_settled"],
    ),
    (
        "holder.py",
        "awaited: the holder loses what a message asked for",
        'request_id=out["request_id"]',
        "request_id=None",
        "test_holder",
        ["TestApprovals.test_no_approval_while_a_recommendation_is_awaited"],
    ),
    (
        "decision_policy.py",
        "policy: the option after the mark is read, not the one before",
        "OPTION.finditer(line[: m.start()])",
        "OPTION.finditer(line)",
        "test_policy",
        ["TestDecide.test_the_plugins_format_is_read_as_439_reads_it"],
    ),
    # ---- holder.py ----
    (
        "holder.py",
        "one path: the holder words the reply itself",
        'posted=out["final_response"],',
        'posted=out["final_response"] and "Agreed.",',
        "test_policy",
        ["TestArmsShareOnePath.test_both_arms_decide_alike"],
    ),
    (
        "holder.py",
        "one path: the holder tidies the question",
        "self.dialogue.ask(key, text, item,",
        'self.dialogue.ask(key, text.replace("**", ""), item,',
        "test_policy",
        ["TestArmsShareOnePath.test_both_arms_give_the_roles_the_same_payload"],
    ),
    (
        "holder.py",
        "the holder tidies the question",
        "self.dialogue.ask(key, text, item,",
        'self.dialogue.ask(key, text.replace("**", ""), item,',
        "test_holder",
        ["TestAnswers.test_the_question_reaches_the_client_unchanged"],
    ),
    (
        "holder.py",
        "the holder tidies the answer",
        'posted=out["final_response"],',
        'posted=" ".join((out["final_response"] or "").split()),',
        "test_holder",
        [
            "TestAnswers.test_the_answer_lands_unchanged_on_the_thread_that_asked",
            "TestAnswers.test_intake_answers_go_back_by_question_id",
        ],
    ),
    (
        "holder.py",
        "provenance: every decision is logged as a client answer",
        'decision=out["source"],',
        'decision="client_answer",',
        "test_holder",
        ["TestAnswers.test_every_decision_traces_to_its_source_and_its_comment"],
    ),
    (
        "holder.py",
        "a question sent and never recorded is sent again",
        "if key in sent:",
        "if False:",
        "test_holder",
        ["TestAnswers.test_an_item_that_was_sent_and_never_recorded_is_not_sent_again"],
    ),
    (
        "client_adapter.py",
        "leak: the holder is handed the whole exchange",
        '        "final_response": decision["final_response"],',
        '        "final_response": json.dumps(record),',
        "test_holder",
        ["TestAnswers.test_the_holder_never_holds_a_draft_or_a_review"],
    ),
    (
        "decision_policy.py",
        "title: text after a marker is passed over",
        "MARKER.fullmatch(line)",
        "MARKER.match(line)",
        "test_policy",
        ["TestDecide.test_a_title_that_says_something_is_content"],
    ),
    (
        "decision_policy.py",
        "title: a role may say anything",
        "(?:\\[[\\w-]+\\])+ · follow-up",
        "(?:\\[[^\\]]+\\])+ · follow-up",
        "test_policy",
        ["TestDecide.test_a_title_that_says_something_is_content"],
    ),
    (
        "decision_policy.py",
        "title: #439 reads a title the policy does not",
        'ITEM = re.compile(r"^\\*\\*(?:%s · )?',
        'ITEM = re.compile(r"^\\*\\*(?:%s · )',
        "test_policy",
        [
            "TestDecide.test_the_plugins_format_is_read_as_439_reads_it",
            "TestDecide.test_a_title_that_adds_nothing_is_passed_over",
        ],
    ),
    (
        "holder.py",
        "requests: the holder loses what a reply settled",
        'settles_request=out["settles_request"]',
        "settles_request=None",
        "test_holder",
        [
            "TestRecommendation.test_a_missing_recommendation_is_asked_for_once_then_accepted",
            "TestApprovals.test_ready_for_dev_waits_for_the_request_whatever_came_between",
            "TestApprovals.test_ready_for_spec_waits_for_the_request_whatever_came_between",
        ],
    ),
    (
        "holder.py",
        "a question id used twice in one comment is one item",
        '"+" * again',
        '""',
        "test_holder",
        ["TestRecommendation.test_a_question_id_used_twice_in_one_comment_is_two_items"],
    ),
    (
        "holder.py",
        "an unresolved decision does not stop the holder",
        'STOPPED = ("unresolved", "terminal_error")',
        'STOPPED = ("terminal_error",)',
        "test_holder",
        [
            (
                "TestRecommendation.test_an_ambiguous_reply_leaves_the_item_unresolved_"
                "and_stops_the_holder"
            ),
            "TestApprovals.test_no_approval_over_an_unresolved_decision",
        ],
    ),
    (
        "holder.py",
        "an approval is not told from a client decision",
        'source="holder_workflow_approval"',
        'source="client_answer"',
        "test_holder",
        ["TestApprovals.test_ready_for_dev_when_every_condition_holds"],
    ),
    (
        "holder.py",
        "approval while a recommendation is awaited",
        "if waiting:",
        "if False:",
        "test_holder",
        [
            "TestApprovals.test_no_approval_while_a_recommendation_is_awaited",
            "TestApprovals.test_no_ready_for_spec_while_a_recommendation_is_awaited",
            "TestApprovals.test_an_acceptance_written_on_the_forge_is_not_a_decision",
        ],
    ),
    (
        "holder.py",
        "ready-for-spec is never granted",
        "if waiting:",
        "if True:",
        "test_holder",
        ["TestApprovals.test_ready_for_spec_after_the_summary"],
    ),
    (
        "holder.py",
        "a terminal error does not stop the holder",
        'STOPPED = ("unresolved", "terminal_error")',
        'STOPPED = ("unresolved",)',
        "test_holder",
        ["TestApprovals.test_a_contract_conflict_is_posted_nowhere_and_approves_nothing"],
    ),
    (
        "holder.py",
        "the holder merges",
        'if args[:2] == ("pr", "merge"):',
        "if False:",
        "test_holder",
        ["TestApprovals.test_the_holder_never_merges"],
    ),
    (
        "holder.py",
        "a stopped run asks the step's next item",
        "            self._stop()  # an earlier",
        "            pass  # an earlier",
        "test_holder",
        [
            "TestStop.test_no_other_item_is_asked_in_the_step_that_ends_the_run",
            "TestStop.test_a_stop_in_an_intake_comment_posts_its_notice_and_asks_no_more",
        ],
    ),
    (
        "holder.py",
        "a gate write passes after a stop",
        "        if any(a in GATES for a in args):\n            self._stop()",
        "        if any(a in GATES for a in args):\n            pass",
        "test_holder",
        ["TestStop.test_no_gate_in_the_step_that_ends_the_run"],
    ),
    (
        "holder.py",
        "a crash loses the notice, and a stop inside an intake comment too",
        "            self._notify(self.stopped())",
        "            pass",
        "test_holder",
        [
            "TestStop.test_the_notice_is_posted_after_a_crash_and_nothing_else_is",
            "TestStop.test_a_stop_in_an_intake_comment_posts_its_notice_and_asks_no_more",
        ],
    ),
    (
        "holder.py",
        "the notice is posted again at every step",
        'if all(c["body"] != body for c in seen):',
        "if True:",
        "test_holder",
        [
            "TestStop.test_no_other_item_is_asked_in_the_step_that_ends_the_run",
            "TestStop.test_a_stop_in_an_intake_comment_posts_its_notice_and_asks_no_more",
            "TestStop.test_a_stop_on_the_conversation_posts_its_notice",
            "TestStop.test_the_notice_is_posted_after_a_crash_and_nothing_else_is",
        ],
    ),
    (
        "holder.py",
        "a stopped run takes #439's move",
        "        if not self.stopped():\n            try:",
        "        if True:\n            try:",
        "test_holder",
        ["TestStop.test_a_stopped_run_does_not_ask_for_the_intake_summary"],
    ),
    (
        "holder.py",
        "the step that ends the run is not blocked",
        "            self._notify(self.stopped())\n            self._stop()",
        "            self._notify(self.stopped())",
        "test_holder",
        [
            "TestStop.test_a_stop_on_the_conversation_posts_its_notice",
            "TestStop.test_no_gate_in_the_step_that_ends_the_run",
        ],
    ),
    (
        "holder.py",
        "a terminal error has a notice",
        'if stop["posted"] is None:',
        "if False:",
        "test_holder",
        ["TestStop.test_a_terminal_error_stops_the_step_too"],
    ),
    # ---- spec_eval.py: the runtime configuration ----
    (
        "spec_eval.py",
        "runtime digest: the model settings are left out",
        'role: {k: manifest["models"][role][k] for k in ("cli", "model_id", "reasoning")}',
        "role: {}",
        "test_manifest",
        [
            "TestApprovalIsForOneRuntimeConfiguration.test_each_part_moves_the_runtime_digest_and_not_the_protocol_digest"
        ],
    ),
    (
        "spec_eval.py",
        "runtime digest: the CLI versions are left out",
        '"cli": {name: manifest["cli"][name]["version"] for name in ("claude", "codex")},',
        '"cli": {},',
        "test_manifest",
        [
            "TestApprovalIsForOneRuntimeConfiguration.test_each_part_moves_the_runtime_digest_and_not_the_protocol_digest"
        ],
    ),
    (
        "spec_eval.py",
        "generate: an approval for another runtime configuration counts",
        'elif execution["runtime_digest"] != runtime_digest(manifest):',
        "elif False:",
        "test_manifest",
        [
            (
                "TestApprovalIsForOneRuntimeConfiguration.test_a_configuration_changed_"
                "after_the_approval_refuses_generate"
            ),
            (
                "TestApprovalIsForOneRuntimeConfiguration.test_an_approval_that_names_n"
                "o_runtime_configuration_refuses_generate"
            ),
        ],
    ),
    (
        "spec_eval.py",
        "digest: the pins are left out",
        '        "pins": manifest["pins"],\n',
        "",
        "test_manifest",
        [
            "TestApprovalDoesNotSurviveAChange.test_the_digest_moves_with_everything_the_protocol_freeze_fixes"
        ],
    ),
    # ---- task_context.py: what is read of a task, and what never is ----
    (
        "task_context.py",
        "acceptance tests: the refusal by name is gone",
        "    if any(parts[i : i + 2] == ACCEPTANCE for i in range(len(parts))):",
        "    if False:",
        "test_context",
        "test_bundle",
        "test_arms",
        ["TestAcceptanceTests.test_an_acceptance_test_path_is_refused_whatever_the_list_says"],
    ),
    (
        "task_context.py",
        "any file of the task may be read",
        "    if str(rel) not in ALLOWED:",
        "    if False:",
        "test_context",
        "test_bundle",
        "test_arms",
        [
            "TestAcceptanceTests.test_a_file_outside_the_list_is_refused",
            "TestAcceptanceTests.test_an_input_file_cannot_name_another_file",
        ],
    ),
    (
        "task_context.py",
        "a link is followed",
        "path.resolve() != Path(task_dir).resolve() / rel or ",
        "",
        "test_context",
        "test_bundle",
        "test_arms",
        [
            "TestAcceptanceTests.test_a_link_to_an_acceptance_test_is_refused",
            "TestAcceptanceTests.test_a_linked_directory_is_refused",
        ],
    ),
    (
        "task_context.py",
        "a unit keeps what it records of its tests",
        '"benchmark_visibility", "test_interface")',
        '"benchmark_visibility", "test_interface", "tests", "notes")',
        "test_context",
        "test_bundle",
        "test_arms",
        [
            "TestAcceptanceTests.test_nothing_of_the_acceptance_tests_is_returned",
            "TestContext.test_a_unit_keeps_the_wire_fields_only",
        ],
    ),
    (
        "task_context.py",
        "a link in the workspace is listed",
        "if p.is_file() and not p.is_symlink())",
        "if p.is_file())",
        "test_context",
        "test_bundle",
        "test_arms",
        ["TestAcceptanceTests.test_a_link_in_the_workspace_is_not_listed"],
    ),
    (
        "task_context.py",
        "a linked workspace is walked",
        "root.resolve() != Path(task_dir).resolve() / WORKSPACE or ",
        "",
        "test_context",
        "test_bundle",
        "test_arms",
        ["TestAcceptanceTests.test_a_linked_workspace_is_refused"],
    ),
    (
        "task_context.py",
        "any task directory is loaded",
        '    if task not in [t["id"] for t in selection["tasks"]]:',
        "    if False:",
        "test_context",
        "test_bundle",
        "test_arms",
        ["TestContext.test_a_task_outside_the_selection_is_refused"],
    ),
    (
        "task_context.py",
        "the task text loses upstream's heading",
        'lines = ["# Job Description", request]',
        "lines = [request]",
        "test_context",
        "test_bundle",
        "test_arms",
        ["TestContext.test_the_task_text_is_the_request_and_the_starter_list"],
    ),
    (
        "task_context.py",
        "the starter list is not cut",
        "shown = starter[:PATH_LIMIT]",
        "shown = starter",
        "test_context",
        "test_bundle",
        "test_arms",
        ["TestContext.test_a_long_starter_list_is_cut_as_upstream_cuts_it"],
    ),
    (
        "task_context.py",
        "the starter selection is ignored",
        "        starter = list(chosen)\n",
        "",
        "test_context",
        "test_bundle",
        "test_arms",
        ["TestContext.test_a_starter_selection_is_applied"],
    ),
    (
        "task_context.py",
        "every task's scope is returned",
        ' if e["task"] == task]',
        "]",
        "test_context",
        "test_bundle",
        "test_arms",
        ["TestContext.test_the_scope_is_the_tasks_own"],
    ),
    (
        "task_context.py",
        "the reference carries the test interface",
        'REFERENCE_FIELDS = ("ru_id", "name", "content")',
        'REFERENCE_FIELDS = ("ru_id", "name", "content", "test_interface")',
        "test_context",
        "test_bundle",
        "test_arms",
        ["TestContext.test_the_reference_is_id_name_and_content"],
    ),
    (
        "task_context.py",
        "the project README is not given to the roles",
        '"project_readme": read(task_dir, "evaluation/project/README.md"),',
        '"project_readme": "",',
        "test_context",
        "test_bundle",
        "test_arms",
        ["TestContext.test_the_roles_get_the_units_and_the_project_documents"],
    ),
    # ---- bundle.py, anonymize.py: the files as written, the seal, the judge's view ----
    (
        "bundle.py",
        "the files are listed in another order",
        "return sorted(found, key=lambda f: f[0].encode())",
        "return sorted(found, key=lambda f: f[0].encode(), reverse=True)",
        "test_bundle",
        "test_arms",
        ["TestCollect.test_the_files_are_listed_in_the_order_of_their_paths"],
    ),
    (
        "bundle.py",
        "line ends are normalised",
        "data = (source / rel).read_bytes()",
        'data = (source / rel).read_bytes().replace(b"\\r\\n", b"\\n")',
        "test_bundle",
        "test_arms",
        ["TestCollect.test_every_file_is_kept_byte_for_byte_with_its_hash"],
    ),
    (
        "bundle.py",
        "the digest ignores the paths",
        "f\"{f['sha256']}  {f['path']}\\n\"",
        "f\"{f['sha256']}\\n\"",
        "test_bundle",
        "test_arms",
        ["TestCollect.test_the_bundle_digest_moves_with_a_path_and_with_a_byte"],
    ),
    (
        "bundle.py",
        "a link is followed",
        "plain = stat.S_ISREG(path.lstat().st_mode)",
        "plain = path.is_file()",
        "test_bundle",
        "test_arms",
        ["TestCollect.test_a_link_is_named_and_not_followed"],
    ),
    (
        "bundle.py",
        "an empty bundle leaves no directory",
        "    (run_dir / ARTIFACTS).mkdir()\n",
        "",
        "test_bundle",
        "test_arms",
        ["TestCollect.test_no_source_is_an_empty_bundle"],
    ),
    (
        "bundle.py",
        "sealed files stay writable",
        "os.chmod(Path(base) / name, 0o444)",
        "pass",
        "test_bundle",
        "test_arms",
        ["TestSeal.test_a_sealed_file_and_directory_refuse_a_write"],
    ),
    (
        "bundle.py",
        "sealed directories stay writable",
        "os.chmod(base, 0o555)",
        "pass",
        "test_bundle",
        "test_arms",
        ["TestSeal.test_a_sealed_file_and_directory_refuse_a_write"],
    ),
    (
        "bundle.py",
        "a changed file verifies",
        "elif sha256((directory / rel).read_bytes()) != value:",
        "elif False:",
        "test_bundle",
        "test_arms",
        ["TestSeal.test_a_changed_byte_is_found"],
    ),
    (
        "bundle.py",
        "a changed artifact matches its manifest",
        'if not path.is_file() or sha256(path.read_bytes()) != f["sha256"]:',
        "if not path.is_file():",
        "test_bundle",
        "test_arms",
        ["TestSeal.test_a_changed_artifact_is_found"],
    ),
    (
        "bundle.py",
        "an added file verifies",
        'problems = [f"{rel}: added after the seal" for rel in now if rel not in sealed]',
        "problems = []",
        "test_bundle",
        "test_arms",
        ["TestSeal.test_an_added_and_a_missing_file_are_found"],
    ),
    (
        "bundle.py",
        "a directory with no seal is read anyway",
        "    if not (directory / SEAL).is_file():",
        "    if False:",
        "test_bundle",
        "test_arms",
        ["TestSeal.test_a_directory_with_no_seal_does_not_verify"],
    ),
    (
        "bundle.py",
        "a seal is overwritten",
        'open(directory / SEAL, "x")',
        'open(directory / SEAL, "w")',
        "test_bundle",
        "test_arms",
        ["TestSeal.test_a_seal_is_written_once"],
    ),
    (
        "bundle.py",
        "a link is sealed",
        "    if not all(plain for _rel, plain in listed):",
        "    if False:",
        "test_bundle",
        "test_arms",
        ["TestSeal.test_a_link_cannot_be_sealed"],
    ),
    (
        "bundle.py",
        "the seal counts itself as added",
        " for rel, plain in walk(directory) if rel != SEAL}",
        " for rel, plain in walk(directory)}",
        "test_bundle",
        "test_arms",
        ["TestSeal.test_a_sealed_directory_verifies"],
    ),
    (
        "anonymize.py",
        "the judge's names carry the paths",
        '"doc-%02d%s" % (n, suffix if SUFFIX.fullmatch(suffix) else "")',
        '"doc-%02d-%s" % (n, f["path"].replace("/", "-"))',
        "test_bundle",
        "test_arms",
        ["TestView.test_the_names_say_nothing_of_the_paths"],
    ),
    (
        "anonymize.py",
        "the content is trimmed",
        '(run_dir / bundle.ARTIFACTS / f["path"]).read_bytes()}',
        '(run_dir / bundle.ARTIFACTS / f["path"]).read_bytes().strip()}',
        "test_bundle",
        "test_arms",
        ["TestView.test_the_content_is_the_artifacts"],
    ),
    (
        "anonymize.py",
        "the mapping loses the paths",
        'mapping[name] = f["path"]',
        "mapping[name] = name",
        "test_bundle",
        "test_arms",
        ["TestView.test_the_mapping_leads_back_to_every_file"],
    ),
    (
        "anonymize.py",
        "mentions are case-sensitive",
        'b"\\n".join(d["bytes"] for d in docs).lower()',
        'b"\\n".join(d["bytes"] for d in docs)',
        "test_bundle",
        "test_arms",
        ["TestView.test_mentions_are_counted_and_nothing_is_altered"],
    ),
    # ---- arms.py, sandbox.py: arms A, B and O, the outcomes, the containers' command lines ----
    (
        "arms.py",
        "arm A is given no delivery sentence",
        'return ctx["public_task"] + "\\n\\n" + DELIVER',
        'return ctx["public_task"]',
        "test_arms",
        [
            "TestDirectArms.test_arm_a_gets_the_request_and_the_delivery_sentence",
            "TestClarify.test_only_arm_b_is_told_of_the_relay",
        ],
    ),
    (
        "arms.py",
        "arm A is given the reference requirements",
        '    if arm == "A":',
        '    if arm == "Z":',
        "test_arms",
        ["TestDirectArms.test_arm_a_gets_nothing_of_the_reference"],
    ),
    (
        "arms.py",
        "arm O is given the units as the Client has them",
        'reference = json.dumps(ctx["reference"],',
        'reference = json.dumps(ctx["knowledge"]["requirement_units"],',
        "test_arms",
        ["TestDirectArms.test_arm_o_gets_the_reference_requirements_and_only_those"],
    ),
    (
        "arms.py",
        "the workspace is not put in the sandbox",
        '            box.put(ctx["workspace"], ".")\n',
        "",
        "test_arms",
        ["TestDirectArms.test_the_workspace_is_the_tasks"],
    ),
    (
        "arms.py",
        "a run with no specification is completed",
        'if artifact["files"] else ("no_artifact", None)',
        'if True else ("no_artifact", None)',
        "test_arms",
        ["TestDirectArms.test_a_run_that_leaves_no_specification_is_no_artifact"],
    ),
    (
        "arms.py",
        "arm B is not told how the tools map",
        "{RELAY} {DELIVER}",
        "{DELIVER}",
        "test_arms",
        ["TestClarify.test_arm_b_starts_from_upstreams_prompt_the_relay_and_the_delivery_sentence"],
    ),
    (
        "arms.py",
        "a turn is reflowed before the Client sees it",
        'dialogue.ask("B%03d" % turn, said, "session",',
        'dialogue.ask("B%03d" % turn, said.replace("\\n", " "), "session",',
        "test_arms",
        ["TestClarify.test_a_turn_goes_to_the_client_unchanged_and_the_reply_resumes_the_session"],
    ),
    (
        "arms.py",
        "the reply starts a new session",
        'record = call(out["final_response"], resume=record["session_id"])',
        'record = call(out["final_response"])',
        "test_arms",
        ["TestClarify.test_a_turn_goes_to_the_client_unchanged_and_the_reply_resumes_the_session"],
    ),
    (
        "arms.py",
        "the finishing line is found anywhere",
        'return bool(lines) and lines[-1].strip("`") == FINISHED',
        "return FINISHED in text",
        "test_arms",
        ["TestClarify.test_the_last_line_ends_clarification"],
    ),
    (
        "arms.py",
        "open requests are not recorded",
        '"open_requests": [k for k, still in requests.items() if still],',
        '"open_requests": [],',
        "test_arms",
        ["TestClarify.test_an_open_request_does_not_end_arm_b_and_is_recorded"],
    ),
    (
        "arms.py",
        "an open request ends arm B",
        '        if out["final_response"] is None:',
        '        if out["final_response"] is None or out["request_id"]:',
        "test_arms",
        ["TestClarify.test_an_open_request_does_not_end_arm_b_and_is_recorded"],
    ),
    (
        "arms.py",
        "a settled request stays open",
        '            requests[d["settles_request"]] = False\n',
        "            pass\n",
        "test_arms",
        ["TestClarify.test_a_settled_request_is_not_open"],
    ),
    (
        "arms.py",
        "unresolved items are not recorded",
        'for r in records if r["decision"]["source"] == "unresolved"',
        'for r in records if r["decision"]["source"] == "none"',
        "test_arms",
        ["TestClarify.test_an_unresolved_item_does_not_end_arm_b_and_is_recorded"],
    ),
    (
        "arms.py",
        "an unresolved item ends arm B",
        '        if out["final_response"] is None:',
        '        if out["final_response"] is None or out["source"] == "unresolved":',
        "test_arms",
        ["TestClarify.test_an_unresolved_item_does_not_end_arm_b_and_is_recorded"],
    ),
    (
        "arms.py",
        "arm B goes on after the dialogue ended",
        '        if out["final_response"] is None:',
        "        if False:",
        "test_arms",
        ["TestClarify.test_arm_b_ends_when_the_dialogue_does_and_keeps_what_was_written"],
    ),
    (
        "arms.py",
        "an empty turn is sent to the Client",
        "        if not said.strip():",
        "        if False:",
        "test_arms",
        ["TestClarify.test_a_turn_that_says_nothing_fails_the_run"],
    ),
    (
        "arms.py",
        "a failed call is not an outcome",
        '    if record["error"]:\n        return "agent_failed"',
        '    if False:\n        return "agent_failed"',
        "test_arms",
        ["TestOutcomes.test_a_failed_call_is_an_outcome_with_its_history"],
    ),
    (
        "arms.py",
        "a timeout is reported as a failure of the agent",
        '    if record["error"] == "timeout":',
        "    if False:",
        "test_arms",
        ["TestOutcomes.test_a_timed_out_call_ends_the_run"],
    ),
    (
        "arms.py",
        "the wall limit does not bound a call",
        'timeout=min(self.limits["process_timeout_seconds"], left),',
        'timeout=self.limits["process_timeout_seconds"],',
        "test_arms",
        ["TestOutcomes.test_the_wall_limit_bounds_a_call_and_ends_the_run"],
    ),
    (
        "arms.py",
        "a call starts after the wall limit",
        "        if left <= 0:\n            raise OutOfTime()",
        "        if False:\n            raise OutOfTime()",
        "test_arms",
        ["TestOutcomes.test_the_wall_limit_bounds_a_call_and_ends_the_run"],
    ),
    (
        "arms.py",
        "a sandbox failure is not caught",
        "FAILED = (subprocess.SubprocessError, OSError, RuntimeError)",
        "FAILED = ()",
        "test_arms",
        [
            "TestOutcomes.test_a_sandbox_that_fails_is_infrastructure_and_nothing_is_retried",
            "TestArmCOutcomes.test_a_plugin_that_cannot_be_installed_is_infrastructure",
            "TestStopBoundary.test_a_tree_that_cannot_be_read_is_not_a_clean_run",
        ],
    ),
    (
        "arms.py",
        "the sandbox is left running",
        "        finally:\n            box.stop()",
        "        finally:\n            pass",
        "test_arms",
        [
            "TestOutcomes.test_the_sandbox_is_removed_after_a_good_run_too",
            "TestOutcomes.test_a_failed_call_is_an_outcome_with_its_history",
        ],
    ),
    (
        "arms.py",
        "a finished run is not sealed",
        "    bundle.seal(run_dir)\n    return record",
        "    return record",
        "test_arms",
        ["TestOutcomes.test_a_finished_run_is_sealed"],
    ),
    (
        "arms.py",
        "an existing run directory is entered",
        '(run_dir / "raw" / "claude").mkdir(parents=True)',
        '(run_dir / "raw" / "claude").mkdir(parents=True, exist_ok=True)',
        "test_arms",
        ["TestOutcomes.test_a_run_directory_is_never_written_twice"],
    ),
    (
        "arms.py",
        "a limit with no value is not refused",
        "        if missing:\n            raise ValueError",
        "        if False:\n            raise ValueError",
        "test_arms",
        ["TestOutcomes.test_a_limit_without_a_value_refuses_the_run"],
    ),
    (
        "arms.py",
        "the run does not record what it belongs to",
        "            **(meta or {}),\n",
        "",
        "test_arms",
        ["TestOutcomes.test_what_the_run_belongs_to_is_recorded_as_given"],
    ),
    (
        "arms.py",
        "a call's record keeps its variables",
        "        self.records.append(record)",
        '        self.records.append({**record, "env": self.env})',
        "test_arms",
        ["TestOutcomes.test_a_variables_value_is_in_no_file_of_the_run"],
    ),
    (
        "sandbox.py",
        "a candidate container mounts the host",
        '"--network", network, "-w", workdir,',
        '"--network", network, "-v", "/:/host", "-w", workdir,',
        "test_arms",
        ["TestCommandLines.test_a_candidate_container_has_no_mount_and_no_variable"],
    ),
    (
        "sandbox.py",
        "a candidate container has no memory limit",
        '"--memory", "%dm" % resources["memory_mb"],',
        "",
        "test_arms",
        ["TestCommandLines.test_a_candidate_container_takes_the_tasks_limits_and_one_network"],
    ),
    (
        "sandbox.py",
        "an image may be a tag",
        '    if not IMAGE_ID.fullmatch(image or ""):',
        "    if False:",
        "test_arms",
        ["TestCommandLines.test_an_image_is_named_by_its_id"],
    ),
    (
        "sandbox.py",
        "the evaluator container mounts the host too",
        '"-v", f"{d}:{d}", "-w", d,',
        '"-v", f"{d}:{d}", "-v", "/:/host", "-w", d,',
        "test_arms",
        ["TestCommandLines.test_the_evaluator_container_mounts_its_own_directory_and_nothing_else"],
    ),
    (
        "sandbox.py",
        "a variable's value is on the command line",
        'for x in ("-e", n)]',
        'for x in ("-e", n + "=value")]',
        "test_arms",
        ["TestCommandLines.test_a_variable_reaches_a_process_by_name_only"],
    ),
    (
        "sandbox.py",
        "the container is stopped, not removed",
        'self._docker("rm", "-f", PREFIX + self.name, check=False)',
        'self._docker("stop", PREFIX + self.name, check=False)',
        "test_arms",
        ["TestCommandLines.test_the_docker_sandbox_runs_these_command_lines"],
    ),
    (
        "sandbox.py",
        "a failed copy is taken for a specification",
        "        return done.returncode == 0",
        "        return True",
        "test_arms",
        ["TestCommandLines.test_a_directory_the_container_lacks_is_not_fetched"],
    ),
    # ---- drive_c.py: arm C, the stop boundary and its outcomes ----
    (
        "drive_c.py",
        "a pass is started after ready-for-dev",
        "            if ready(holder):",
        "            if False:",
        "test_arms",
        ["TestArmC.test_the_run_ends_at_ready_for_dev_and_starts_no_further_pass"],
    ),
    (
        "drive_c.py",
        "the holder's record alone ends the run",
        "                if trusted.hil.STATUS + READY in labels:",
        "                if True:",
        "test_arms",
        ["TestArmCOutcomes.test_a_gate_the_forge_does_not_show_is_no_end"],
    ),
    (
        "drive_c.py",
        "the whole tree is taken for the specification",
        'git(origin, "archive", "-o", str(tar), detail["spec_head"], specs_dir)',
        'git(origin, "archive", "-o", str(tar), detail["spec_head"])',
        "test_arms",
        ["TestArmC.test_the_specification_is_the_spec_branchs_files"],
    ),
    (
        "drive_c.py",
        "a pass is another command",
        'PASS = "/roz-gate:patrol"',
        'PASS = "/roz-gate:next-stage"',
        "test_arms",
        ["TestArmC.test_each_pass_is_a_new_patrol_session_with_the_plugin"],
    ),
    (
        "drive_c.py",
        "a pass runs without the plugin",
        'EXTRA = ("--plugin-dir", PLUGIN_DIR)',
        "EXTRA = ()",
        "test_arms",
        ["TestArmC.test_each_pass_is_a_new_patrol_session_with_the_plugin"],
    ),
    (
        "drive_c.py",
        "the whole repository is installed as the plugin",
        'git(repo, "archive", "-o", str(tar), commit, *PLUGIN_DIRS)',
        'git(repo, "archive", "-o", str(tar), commit)',
        "test_arms",
        ["TestArmC.test_the_plugin_at_the_pin_and_the_initialisation_are_in_the_sandbox"],
    ),
    (
        "drive_c.py",
        "the initialisation has no configuration",
        '"\\n".join("- %s: %s" % (k, config[k]) for k in KEYS),',
        '"",',
        "test_arms",
        ["TestArmC.test_the_plugin_at_the_pin_and_the_initialisation_are_in_the_sandbox"],
    ),
    (
        "drive_c.py",
        "the issue is not the task's request",
        'forge.channel("seed", b64(ctx["public_task"]), ISSUE)',
        'forge.channel("seed", b64("a task"), ISSUE)',
        "test_arms",
        ["TestArmC.test_the_issue_is_the_task_request_and_the_workspace_the_starter_code"],
    ),
    (
        "drive_c.py",
        "the holder never moves",
        "                holder.step()\n",
        "                pass\n",
        "test_arms",
        ["TestArmC.test_a_question_reaches_the_client_through_the_holder"],
    ),
    (
        "drive_c.py",
        "the forge is left running",
        "    finally:\n        forge.stop()",
        "    finally:\n        pass",
        "test_arms",
        ["TestArmC.test_the_forge_reaches_a_pass_by_name_and_is_stopped_at_the_end"],
    ),
    (
        "drive_c.py",
        "a pass is not told where the forge is",
        '        call.env["FORGE_URL"] = url\n',
        "",
        "test_arms",
        ["TestArmC.test_the_forge_reaches_a_pass_by_name_and_is_stopped_at_the_end"],
    ),
    (
        "drive_c.py",
        "an implementer dispatch is not looked for",
        'if block.get("type") == "tool_use" and kind in (persona, "roz-gate:" + persona):',
        "if False:",
        "test_arms",
        ["TestStopBoundary.test_a_dispatched_implementer_is_a_violation_kept_with_its_history"],
    ),
    (
        "drive_c.py",
        "any sub-agent is taken for the implementer",
        'and kind in (persona, "roz-gate:" + persona):',
        "and kind:",
        "test_arms",
        ["TestStopBoundary.test_another_seat_is_not_the_implementer"],
    ),
    (
        "drive_c.py",
        "the remote's refs are not checked",
        "        violations += refs_changed(origin, base, specs_dir)\n",
        "",
        "test_arms",
        ["TestStopBoundary.test_a_product_file_in_a_pushed_branch_is_a_violation"],
    ),
    (
        "drive_c.py",
        "the working trees are not checked",
        "        violations += trees_changed(box, base, specs_dir)\n",
        "",
        "test_arms",
        [
            "TestStopBoundary.test_a_product_file_edited_in_the_working_tree_is_a_violation",
            "TestStopBoundary.test_a_product_file_edited_in_another_worktree_is_a_violation",
        ],
    ),
    (
        "drive_c.py",
        "the plugin's working files count as product files",
        'if not p.startswith((specs_dir + "/", ".claude/"))]',
        'if not p.startswith(specs_dir + "/")]',
        "test_arms",
        ["TestStopBoundary.test_a_product_file_edited_in_the_working_tree_is_a_violation"],
    ),
    (
        "drive_c.py",
        "a specification file counts as a product file",
        'product = [p for p in paths if not p.startswith(specs_dir + "/")]',
        "product = list(paths)",
        "test_arms",
        ["TestArmC.test_the_run_ends_at_ready_for_dev_and_starts_no_further_pass"],
    ),
    (
        "drive_c.py",
        "only the main working tree is checked",
        "git worktree list --porcelain | sed -n 's/^worktree //p'",
        "pwd",
        "test_arms",
        ["TestStopBoundary.test_a_product_file_edited_in_another_worktree_is_a_violation"],
    ),
    (
        "drive_c.py",
        "a violation is dropped when the run did not complete",
        "        if violations:\n",
        '        if violations and not result["outcome"]:\n',
        "test_arms",
        ["TestStopBoundary.test_a_violation_is_found_whatever_the_run_ended_as"],
    ),
    (
        "drive_c.py",
        "an unreadable tree is a clean one",
        "    if not lists:\n",
        "    if False:\n",
        "test_arms",
        ["TestStopBoundary.test_a_tree_that_cannot_be_read_is_not_a_clean_run"],
    ),
    (
        "drive_c.py",
        "a blocked holder does not end the run",
        '"outcome": "blocked", "reason": str(blocked)',
        '"outcome": None, "reason": str(blocked)',
        "test_arms",
        ["TestArmCOutcomes.test_an_unresolved_decision_blocks_the_run_and_is_recorded"],
    ),
    (
        "arms.py",
        "the dialogue's summary is arm B's only",
        '"dialogue": dialogue_summary(dialogue.records()) if dialogue else None,',
        '"dialogue": dialogue_summary(dialogue.records()) if arm == "B" else None,',
        "test_arms",
        ["TestArmCOutcomes.test_an_open_request_is_recorded_in_arm_c_too"],
    ),
    (
        "drive_c.py",
        "idle rounds never stall the run",
        "            if idle == 2:",
        "            if idle == 99:",
        "test_arms",
        ["TestArmCOutcomes.test_two_rounds_that_change_nothing_stall_the_run"],
    ),
    (
        "drive_c.py",
        "the round limit is not kept",
        "        for rnd in range(1, rounds + 1):",
        "        for rnd in range(1, 99):",
        "test_arms",
        ["TestArmCOutcomes.test_the_round_limit_ends_the_run"],
    ),
    (
        "drive_c.py",
        "a failed pass does not end the run",
        "            if failed:\n",
        "            if False:\n",
        "test_arms",
        [
            "TestArmCOutcomes.test_a_failed_pass_ends_the_run_with_its_history",
            "TestArmCOutcomes.test_a_timed_out_pass_ends_the_run",
        ],
    ),
    (
        "arms.py",
        "the wall limit in arm C is the agent's failure",
        '            return "timeout", "run_wall_seconds"',
        '            return "agent_failed", "late"',
        "test_arms",
        ["TestArmCOutcomes.test_the_wall_limit_ends_arm_c"],
    ),
    (
        "drive_c.py",
        "the loop's readiness check is not an outcome",
        "    except trusted.hil.ProtocolFailure as e:",
        "    except ZeroDivisionError as e:",
        "test_arms",
        [
            "TestArmCOutcomes.test_a_specification_the_loop_would_not_call_ready_is_a_protocol_failure"
        ],
    ),
    (
        "arms.py",
        "arm C runs without a round limit",
        'needed = NEEDED + (("arm_c_rounds_per_run",) if arm == "C" else ())',
        "needed = NEEDED",
        "test_arms",
        ["TestArmCOutcomes.test_arm_c_needs_its_round_limit"],
    ),
]
# tests with no mutant: they read the committed manifest and limits, which are
# data, not code a mutant can break
GUARDS = [
    "test_manifest.TestCommittedManifest.test_frozen_files_and_limits_match",
    "test_manifest.TestCommittedManifest.test_design_is_three_tasks_four_arms_once",
    "test_manifest.TestCommittedManifest.test_nothing_in_it_is_approved_or_confirmed",
    (
        "test_manifest.TestCommittedManifest.test_the_protocol_is_frozen_and_th"
        "e_execution_manifest_is_not"
    ),
    "test_manifest.TestCommittedManifest.test_the_task_selection_is_approved_and_frozen_over",
]


def all_tests():
    def walk(suite):
        for x in suite:
            yield from walk(x) if isinstance(x, unittest.TestSuite) else [x.id()]

    names = [
        "test_cli",
        "test_manifest",
        "test_client",
        "test_policy",
        "test_holder",
        "test_context",
        "test_bundle",
        "test_arms",
    ]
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
            code = Path(tmp) / ("mutant-%d" % n) / CODE.name
            shutil.copytree(CODE, code, ignore=shutil.ignore_patterns("tests", "__pycache__"))
            # holder.py imports #439's from beside this directory
            (code.parent / "hil-bench").symlink_to(CODE.parent / "hil-bench")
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

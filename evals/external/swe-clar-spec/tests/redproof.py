#!/usr/bin/env python3
"""Red-proof the adapter and manifest tests (#479): each test must pass on this
checkout and fail on a seeded mutant of the code it guards.

    python3 tests/redproof.py [--json out.json] [--jobs N]

A mutant is this directory copied to a temporary one with one piece of text
replaced; the test runs against the copy (SPEC_EVAL_DIR), beside a link to
`hil-bench/`. A test with no
mutant must be listed in GUARDS with the reason, or the run is BAD.
A test runs once on the code as it is, and `--jobs` tries that many mutants
at a time: the rows and the verdicts are the same at any number.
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
from concurrent.futures import ThreadPoolExecutor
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
        '    elif limited:\n        error = "usage_limit"\n'
        '    elif done["timed_out"]:\n        error = "timeout"\n',
        '    elif limited:\n        error = "usage_limit"\n'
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
        "{k for k in usage if name(k)} if isinstance(usage, (dict, list)) else models",
        "set() if isinstance(usage, (dict, list)) else models",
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
        'for arm in sorted(own, key=lambda a: h("arm", task, rep, a)):',
        "for arm in own:",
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
            (
                "TestApprovalDoesNotSurviveAChange.test_the_diges"
                "t_moves_with_everything_the_protocol_freeze_fixes"
            )
        ],
    ),
    (
        "spec_eval.py",
        "digest: the limits are left out",
        '"limits": limits_sha256(limits),',
        '"limits": None,',
        "test_manifest",
        [
            (
                "TestApprovalDoesNotSurviveAChange.test_the_diges"
                "t_moves_with_everything_the_protocol_freeze_fixes"
            )
        ],
    ),
    (
        "spec_eval.py",
        "digest: the task selection is left out",
        '"task_selection": sha256(path) if selection else None,',
        '"task_selection": None,',
        "test_manifest",
        [
            (
                "TestApprovalDoesNotSurviveAChange.test_the_diges"
                "t_moves_with_everything_the_protocol_freeze_fixes"
            )
        ],
    ),
    (
        "spec_eval.py",
        "digest: the schedule is left out",
        '"schedule": planned(manifest, selection) if selection else None,',
        '"schedule": None,',
        "test_manifest",
        [
            (
                "TestApprovalDoesNotSurviveAChange.test_the_diges"
                "t_moves_with_everything_the_protocol_freeze_fixes"
            )
        ],
    ),
    (
        "spec_eval.py",
        "digest: the protocol revision is left out",
        'fixed = {\n        "protocol_revision": manifest["protocol_freeze"]["protocol_revision"],',
        'fixed = {\n        "protocol_revision": None,',
        "test_manifest",
        [
            (
                "TestApprovalDoesNotSurviveAChange.test_the_diges"
                "t_moves_with_everything_the_protocol_freeze_fixes"
            )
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
            (
                "TestApprovalDoesNotSurviveAChange.test_a_revis"
                "ion_raised_without_a_freeze_is_a_check_problem"
            )
        ],
    ),
    # ---- spec_eval.py: the generate refusal ----
    (
        "spec_eval.py",
        "generate: starts with no execution manifest freeze",
        '    if execution["state"] != "established":\n        reasons.append(',
        "    if False:\n        reasons.append(",
        "test_manifest",
        ["TestGenerateRefusal.test_no_execution_freeze_refuses_generate"],
    ),
    (
        "spec_eval.py",
        "generate: an execution freeze nobody approved counts",
        '        if not execution["approved_by"]:',
        "        if False:",
        "test_manifest",
        ["TestGenerateRefusal.test_no_execution_freeze_refuses_generate"],
    ),
    (
        "spec_eval.py",
        "generate: an execution freeze for an older protocol revision counts",
        (
            '        if execution["protocol_revision"] != '
            'manifest["protocol_freeze"]["protocol_revision"]:'
        ),
        "        if False:",
        "test_manifest",
        [
            (
                "TestGenerateRefusal.test_an_execution_freeze_"
                "for_another_protocol_revision_refuses_generate"
            )
        ],
    ),
    (
        "spec_eval.py",
        "generate: the digests of a freeze nobody approved are not checked",
        '"execution manifest freeze is for another protocol revision")\n        elif',
        '"execution manifest freeze is for another protocol revision")\n'
        '        elif not execution["approved_by"]:\n            pass\n        elif',
        "test_manifest",
        ["TestGenerateRefusal.test_no_execution_freeze_refuses_generate"],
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
        "generate: an approved, confirmed manifest starts without the pinned checkout",
        "        late = upstream(args, manifest, tasks)",
        "        late = None",
        "test_manifest",
        ["TestGenerateRefusal.test_approved_and_confirmed_still_needs_the_pinned_checkout"],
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
        "for line in problems + refused + ([late] if late else []):",
        "for line in refused + ([late] if late else []):",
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
        'raise QuotaExhausted("supervisor")\n                return end('
        '"terminal", error="client.supervision_failed")',
        'raise QuotaExhausted("supervisor")\n                call["error"] = None',
        "test_client",
        ["TestTerminalErrors.test_a_review_from_another_session_is_not_used"],
    ),
    (
        "client_adapter.py",
        "a draft from a failed call (another model) is used",
        'raise QuotaExhausted("client")\n                return end('
        '"terminal", error="client.supervision_failed")',
        'raise QuotaExhausted("client")\n                call["error"] = None',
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
        '"origin": origin,\n            "asked": text,\n            "client"',
        '"origin": None,\n            "asked": text,\n            "client"',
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
        'log.read_text().split("\\n") if line]',
        "log.read_text().splitlines() if line]",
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
            (
                "TestApprovalIsForOneRuntimeConfiguration.test_each_par"
                "t_moves_the_runtime_digest_and_not_the_protocol_digest"
            )
        ],
    ),
    (
        "spec_eval.py",
        "runtime digest: the CLI versions are left out",
        '"cli": {name: manifest["cli"][name]["version"] for name in ("claude", "codex")},',
        '"cli": {},',
        "test_manifest",
        [
            (
                "TestApprovalIsForOneRuntimeConfiguration.test_each_par"
                "t_moves_the_runtime_digest_and_not_the_protocol_digest"
            )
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
        '        "pins": manifest["pins"],\n        "task_selection"',
        '        "task_selection"',
        "test_manifest",
        [
            (
                "TestApprovalDoesNotSurviveAChange.test_the_diges"
                "t_moves_with_everything_the_protocol_freeze_fixes"
            )
        ],
    ),
    # ---- task_context.py: what is read of a task, and what never is ----
    (
        "task_context.py",
        "acceptance tests: the refusal by name is gone",
        "    if any(parts[i : i + 2] == ACCEPTANCE for i in range(len(parts))):",
        "    if False:",
        "test_context",
        ["TestAcceptanceTests.test_an_acceptance_test_path_is_refused_whatever_the_list_says"],
    ),
    (
        "task_context.py",
        "any file of the task may be read",
        "    if str(rel) not in ALLOWED:",
        "    if False:",
        "test_context",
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
        ["TestAcceptanceTests.test_a_link_in_the_workspace_is_not_listed"],
    ),
    (
        "task_context.py",
        "a linked workspace is walked",
        "root.resolve() != Path(task_dir).resolve() / WORKSPACE or ",
        "",
        "test_context",
        ["TestAcceptanceTests.test_a_linked_workspace_is_refused"],
    ),
    (
        "task_context.py",
        "any task directory is loaded",
        '    if task not in [t["id"] for t in selection["tasks"]]:',
        "    if False:",
        "test_context",
        ["TestContext.test_a_task_outside_the_selection_is_refused"],
    ),
    (
        "task_context.py",
        "the task text loses upstream's heading",
        'lines = ["# Job Description", request]',
        "lines = [request]",
        "test_context",
        ["TestContext.test_the_task_text_is_the_request_and_the_starter_list"],
    ),
    (
        "task_context.py",
        "the starter list is not cut",
        "shown = starter[:PATH_LIMIT]",
        "shown = starter",
        "test_context",
        ["TestContext.test_a_long_starter_list_is_cut_as_upstream_cuts_it"],
    ),
    (
        "task_context.py",
        "the starter selection is ignored",
        "        starter = list(chosen)\n",
        "",
        "test_context",
        ["TestContext.test_a_starter_selection_is_applied"],
    ),
    (
        "task_context.py",
        "every task's scope is returned",
        ' if e["task"] == task]',
        "]",
        "test_context",
        ["TestContext.test_the_scope_is_the_tasks_own"],
    ),
    (
        "task_context.py",
        "the reference carries the test interface",
        'REFERENCE_FIELDS = ("ru_id", "name", "content")',
        'REFERENCE_FIELDS = ("ru_id", "name", "content", "test_interface")',
        "test_context",
        ["TestContext.test_the_reference_is_id_name_and_content"],
    ),
    (
        "task_context.py",
        "the project README is not given to the roles",
        '"project_readme": read(task_dir, "evaluation/project/README.md"),',
        '"project_readme": "",',
        "test_context",
        ["TestContext.test_the_roles_get_the_units_and_the_project_documents"],
    ),
    # ---- bundle.py, anonymize.py: the files as written, the seal, the judge's view ----
    (
        "bundle.py",
        "the files are listed in another order",
        "return sorted(found, key=lambda f: f[0].encode())",
        "return sorted(found, key=lambda f: f[0].encode(), reverse=True)",
        "test_bundle",
        ["TestCollect.test_the_files_are_listed_in_the_order_of_their_paths"],
    ),
    (
        "bundle.py",
        "line ends are normalised",
        "data = (source / rel).read_bytes()",
        'data = (source / rel).read_bytes().replace(b"\\r\\n", b"\\n")',
        "test_bundle",
        ["TestCollect.test_every_file_is_kept_byte_for_byte_with_its_hash"],
    ),
    (
        "bundle.py",
        "the digest ignores the paths",
        "f\"{f['sha256']}  {f['path']}\\n\"",
        "f\"{f['sha256']}\\n\"",
        "test_bundle",
        ["TestCollect.test_the_bundle_digest_moves_with_a_path_and_with_a_byte"],
    ),
    (
        "bundle.py",
        "a link is followed",
        "plain = stat.S_ISREG(path.lstat().st_mode)",
        "plain = path.is_file()",
        "test_bundle",
        ["TestCollect.test_a_link_is_named_and_not_followed"],
    ),
    (
        "bundle.py",
        "an empty bundle leaves no directory",
        "    (run_dir / ARTIFACTS).mkdir()\n",
        "",
        "test_bundle",
        ["TestCollect.test_no_source_is_an_empty_bundle"],
    ),
    (
        "bundle.py",
        "sealed files stay writable",
        "os.chmod(Path(base) / name, 0o444)",
        "pass",
        "test_bundle",
        ["TestSeal.test_a_sealed_file_and_directory_refuse_a_write"],
    ),
    (
        "bundle.py",
        "sealed directories stay writable",
        "os.chmod(base, 0o555)",
        "pass",
        "test_bundle",
        ["TestSeal.test_a_sealed_file_and_directory_refuse_a_write"],
    ),
    (
        "bundle.py",
        "a changed file verifies",
        "elif sha256((directory / rel).read_bytes()) != value:",
        "elif False:",
        "test_bundle",
        ["TestSeal.test_a_changed_byte_is_found"],
    ),
    (
        "bundle.py",
        "a changed artifact matches its manifest",
        'if not path.is_file() or sha256(path.read_bytes()) != f["sha256"]:',
        "if not path.is_file():",
        "test_bundle",
        ["TestSeal.test_a_changed_artifact_is_found"],
    ),
    (
        "bundle.py",
        "an added file verifies",
        'problems = [f"{rel}: added after the seal" for rel in now if rel not in sealed]',
        "problems = []",
        "test_bundle",
        ["TestSeal.test_an_added_and_a_missing_file_are_found"],
    ),
    (
        "bundle.py",
        "a directory with no seal is read anyway",
        "    if not (directory / SEAL).is_file():",
        "    if False:",
        "test_bundle",
        ["TestSeal.test_a_directory_with_no_seal_does_not_verify"],
    ),
    (
        "bundle.py",
        "a seal is overwritten",
        "    if (directory / SEAL).exists():\n        raise FileExistsError(directory / SEAL)\n",
        "",
        "test_bundle",
        ["TestSeal.test_a_seal_is_written_once"],
    ),
    (
        "bundle.py",
        "a link is sealed",
        "    if not all(plain for _rel, plain in listed):",
        "    if False:",
        "test_bundle",
        ["TestSeal.test_a_link_cannot_be_sealed"],
    ),
    (
        "bundle.py",
        "the seal counts itself as added",
        " for rel, plain in walk(directory) if rel != SEAL}",
        " for rel, plain in walk(directory)}",
        "test_bundle",
        ["TestSeal.test_a_sealed_directory_verifies"],
    ),
    (
        "anonymize.py",
        "the judge's names carry the paths",
        '"doc-%02d%s" % (n, suffix if SUFFIX.fullmatch(suffix) else "")',
        '"doc-%02d-%s" % (n, f["path"].replace("/", "-"))',
        "test_bundle",
        ["TestView.test_the_names_say_nothing_of_the_paths"],
    ),
    (
        "anonymize.py",
        "the content is trimmed",
        '(run_dir / bundle.ARTIFACTS / f["path"]).read_bytes()}',
        '(run_dir / bundle.ARTIFACTS / f["path"]).read_bytes().strip()}',
        "test_bundle",
        ["TestView.test_the_content_is_the_artifacts"],
    ),
    (
        "anonymize.py",
        "the mapping loses the paths",
        'mapping[name] = f["path"]',
        "mapping[name] = name",
        "test_bundle",
        ["TestView.test_the_mapping_leads_back_to_every_file"],
    ),
    (
        "anonymize.py",
        "mentions are case-sensitive",
        'b"\\n".join(d["bytes"] for d in docs).lower()',
        'b"\\n".join(d["bytes"] for d in docs)',
        "test_bundle",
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
        'dialogue.ask(prefix + "%03d" % turn, said, thread, origin)',
        'dialogue.ask(prefix + "%03d" % turn, said.replace("\\n", " "), thread, origin)',
        "test_arms",
        [
            "TestClarify.test_a_turn_goes_to_the_client_unchanged_and_the_reply_resumes_the_session",
            "TestArmC.test_intake_then_spec_completes_and_every_turn_but_the_last_reaches_the_client",
        ],
    ),
    (
        "arms.py",
        "the reply starts a new session",
        'record = call(out["final_response"], resume=record["session_id"], extra=extra)',
        'record = call(out["final_response"], extra=extra)',
        "test_arms",
        [
            "TestClarify.test_a_turn_goes_to_the_client_unchanged_and_the_reply_resumes_the_session",
            "TestArmC.test_each_command_is_a_new_session_with_the_plugin_and_its_turns_resume_it",
        ],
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
        "        except Exception as error:",
        "        except () as error:",
        "test_arms",
        [
            "TestOutcomes.test_a_sandbox_that_fails_is_infrastructure_and_nothing_is_retried",
            "TestArmC.test_a_plugin_that_cannot_be_installed_is_infrastructure",
        ],
    ),
    (
        "arms.py",
        "the sandbox is left running",
        "        finally:\n            left = box.stop() or []",
        "        finally:\n            left = []",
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
        "a started container is not inspected",
        "        if problems:\n            raise ContainerMismatch",
        "        if False:\n            raise ContainerMismatch",
        "test_arms",
        [
            "TestCommandLines.test_a_container_that_is_not_the_one_asked_for_is_a_mismatch",
            (
                "TestContainerMismatch.test_a_candidate_contain"
                "er_that_is_not_the_one_asked_for_makes_no_call"
            ),
        ],
    ),
    (
        "sandbox.py",
        "a mount is not a mismatch",
        '    if container.get("Mounts") or host.get("Binds"):',
        "    if False:",
        "test_arms",
        ["TestCommandLines.test_a_container_that_is_not_the_one_asked_for_is_a_mismatch"],
    ),
    (
        "sandbox.py",
        "a privileged container is not a mismatch",
        '    if host.get("Privileged"):',
        "    if False:",
        "test_arms",
        ["TestCommandLines.test_a_container_that_is_not_the_one_asked_for_is_a_mismatch"],
    ),
    (
        "sandbox.py",
        "the user is not compared",
        '    return {"image": image, "user": value("--user"),',
        '    return {"image": image,',
        "test_arms",
        ["TestCommandLines.test_a_container_that_is_not_the_one_asked_for_is_a_mismatch"],
    ),
    (
        "arms.py",
        "a container mismatch is an ordinary infrastructure failure",
        "        except sandbox.ContainerMismatch as error:",
        "        except ZeroDivisionError as error:",
        "test_arms",
        [
            (
                "TestContainerMismatch.test_a_candidate_contain"
                "er_that_is_not_the_one_asked_for_makes_no_call"
            ),
            (
                "TestContainerMismatch.test_an_evaluator_contai"
                "ner_that_is_not_the_one_asked_for_makes_no_call"
            ),
        ],
    ),
    (
        "proc.py",
        "a container mismatch is not an integrity class",
        '"session_mismatch", "container_mismatch")',
        '"session_mismatch")',
        "test_arms",
        [
            (
                "TestContainerMismatch.test_a_candidate_contain"
                "er_that_is_not_the_one_asked_for_makes_no_call"
            )
        ],
    ),
    (
        "sandbox.py",
        "a candidate runs as the image's user (root)",
        '        "--user", CANDIDATE_USER,\n',
        "",
        "test_arms",
        ["TestCommandLines.test_a_candidate_container_takes_the_tasks_limits_and_one_network"],
    ),
    (
        "sandbox.py",
        "a directory outside the workspace is made as the container's user",
        '        root = ["-u", "0"] if dest.startswith("/") else []',
        "        root = []",
        "test_arms",
        ["TestCommandLines.test_the_docker_sandbox_runs_these_command_lines"],
    ),
    (
        "sandbox.py",
        "every directory is made by root, the workspace's too",
        '        root = ["-u", "0"] if dest.startswith("/") else []',
        '        root = ["-u", "0"]',
        "test_arms",
        ["TestCommandLines.test_the_docker_sandbox_runs_these_command_lines"],
    ),
    (
        "drive_c.py",
        "the plugin goes where uid 1000 cannot read it",
        'PLUGIN_DIR = "/opt/spec479/roz-gate"',
        'PLUGIN_DIR = "/root/.claude/plugins/roz-gate"',
        "test_arms",
        ["TestArmC.test_the_plugin_and_the_implementer_persona_and_no_config_are_in_the_sandbox"],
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
        "the evaluator container mounts a host directory",
        '"-w", EVALUATOR_DIR, pinned(image), "sleep"',
        '"-v", "/tmp/d:/work", "-w", EVALUATOR_DIR, pinned(image), "sleep"',
        "test_arms",
        [
            (
                "TestCommandLines.test_the_evaluator_containe"
                "r_has_no_mount_and_works_in_work_as_uid_1000"
            )
        ],
    ),
    (
        "sandbox.py",
        "the evaluator container runs as the image's user",
        '"--user", EVALUATOR_USER, "-w", EVALUATOR_DIR, pinned(image), "sleep"',
        '"-w", EVALUATOR_DIR, pinned(image), "sleep"',
        "test_arms",
        [
            (
                "TestCommandLines.test_the_evaluator_containe"
                "r_has_no_mount_and_works_in_work_as_uid_1000"
            )
        ],
    ),
    (
        "sandbox.py",
        "the evaluator's directory is not emptied",
        '"find", self.workdir, "-mindepth", "1", "-delete")',
        '"find", self.workdir, "-mindepth", "1")',
        "test_arms",
        ["TestCommandLines.test_the_evaluator_files_go_in_and_out_by_copy"],
    ),
    (
        "sandbox.py",
        "a file is probed as a directory",
        '"sh", "-c", HAS, "sh", kind,',
        '"sh", "-c", HAS, "sh", "-d",',
        "test_arms",
        ["TestCommandLines.test_the_evaluator_files_go_in_and_out_by_copy"],
    ),
    (
        "sandbox.py",
        "a file is copied in under its host name",
        'self._docker("cp", str(source), f"{PREFIX}{self.name}:{self.path(name)}")',
        'self._docker("cp", str(source), f"{PREFIX}{self.name}:{self.workdir}")',
        "test_arms",
        ["TestCommandLines.test_the_evaluator_files_go_in_and_out_by_copy"],
    ),
    (
        "sandbox.py",
        "a failed copy in is let pass",
        'self._docker("cp", str(source), f"{PREFIX}{self.name}:{self.path(name)}")',
        'self._docker("cp", str(source), f"{PREFIX}{self.name}:{self.path(name)}", check=False)',
        "test_arms",
        [
            (
                "TestCommandLines.test_a_file_that_cannot_be_"
                "copied_is_a_failure_and_an_absent_one_is_not"
            )
        ],
    ),
    (
        "cli_codex.py",
        "the evaluator's directory keeps what the last call left",
        "        place.clear()\n",
        "",
        "test_client",
        ["TestEvaluatorPlace.test_the_working_directory_is_emptied_between_calls"],
    ),
    (
        "cli_codex.py",
        "the schema is not copied in",
        "            place.put_file(schema, SCHEMA_NAME)",
        "            pass",
        "test_client",
        [
            "TestEvaluatorPlace.test_the_working_directory_is_emptied_between_calls",
            "TestEvaluatorPlace.test_a_copy_in_that_fails_starts_no_process",
        ],
    ),
    (
        "cli_codex.py",
        "no copy in comes before the call",
        "        if schema:\n"
        "            place.put_file(schema, SCHEMA_NAME)\n"
        "        inside = place.path(SCHEMA_NAME) if schema else None\n",
        "        inside = place.path(SCHEMA_NAME) if schema else None\n",
        "test_arms",
        ["TestEvaluatorPlace.test_a_copy_in_that_fails_ends_the_run_before_any_evaluator_call"],
    ),
    (
        "sandbox.py",
        "a message the CLI never wrote is a failed copy",
        "            if not self.path(path).is_file():\n                return False",
        "            if not self.path(path).is_file():\n                raise OSError(path)",
        "test_client",
        ["TestEvaluatorPlace.test_a_message_the_cli_never_wrote_is_no_message"],
    ),
    (
        "cli_codex.py",
        "a failed copy out reads as no message",
        "            unretrieved = True\n",
        "            pass\n",
        "test_client",
        [
            "TestEvaluatorPlace."
            "test_a_copy_out_that_fails_is_not_taken_for_no_message_and_the_call_is_kept"
        ],
    ),
    (
        "cli_codex.py",
        "the process is pointed at the host's directory",
        "argv = command(cli, model, place.workdir, place.path(LAST_NAME), resume, effort, inside)",
        "argv = command(cli, model, cwd, place.path(LAST_NAME), resume, effort, inside)",
        "test_arms",
        ["TestEvaluatorPlace.test_nothing_a_role_sees_names_the_run_the_arm_or_the_user"],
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
        '            self._docker("rm", "-f", name, check=False)',
        '            self._docker("stop", name, check=False)',
        "test_arms",
        ["TestCommandLines.test_the_docker_sandbox_runs_these_command_lines"],
    ),
    (
        "sandbox.py",
        "a failed copy is taken for a specification",
        "        if copy.returncode:",
        "        if False:",
        "test_arms",
        ["TestCommandLines.test_a_directory_that_cannot_be_fetched_is_a_failure_not_an_absence"],
    ),
    # ---- drive_c.py: arm C, the stop boundary and its outcomes ----
    (
        "drive_c.py",
        "a turn runs without the plugin",
        'EXTRA = ("--plugin-dir", PLUGIN_DIR)',
        "EXTRA = ()",
        "test_arms",
        ["TestArmC.test_each_command_is_a_new_session_with_the_plugin_and_its_turns_resume_it"],
    ),
    (
        "drive_c.py",
        "the whole repository is installed as the plugin",
        'native.git(repo, "archive", "-o", str(tar), commit, *PLUGIN_DIRS)',
        'native.git(repo, "archive", "-o", str(tar), commit)',
        "test_arms",
        ["TestArmC.test_the_plugin_and_the_implementer_persona_and_no_config_are_in_the_sandbox"],
    ),
    (
        "drive_c.py",
        "an implementer dispatch is not looked for",
        'if block.get("type") == "tool_use" and kind in (persona, "roz-gate:" + persona):',
        "if False:",
        "test_arms",
        [
            "TestStopBoundary.test_a_dispatched_implementer_is_recorded_and_is_no_violation",
            "TestStopBoundary.test_a_product_file_changed_is_a_violation_whatever_the_run_ended_as",
        ],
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
        "arms.py",
        "the dialogue's summary is arm B's only",
        "dialogue_summary(dialogue.records(), dialogue.partial()) if dialogue else None,",
        'dialogue_summary(dialogue.records(), dialogue.partial()) if arm == "B" else None,',
        "test_arms",
        [
            "TestArmCOutcomes.test_a_spec_that_stops_before_its_draft_blocks_the_run",
            "TestArmC.test_intake_then_spec_completes_and_every_turn_but_the_last_reaches_the_client",
        ],
    ),
    (
        "arms.py",
        "arm C runs without a round limit",
        '"C": ("arm_c_rounds_per_run",)}',
        "}",
        "test_arms",
        ["TestArmCOutcomes.test_arm_c_needs_its_turn_limit"],
    ),
    (
        "arms.py",
        "arm B runs without a turn limit",
        '{"B": ("arm_b_turns_per_run",), "C"',
        '{"C"',
        "test_arms",
        ["TestClarify.test_arm_b_needs_its_turn_limit"],
    ),
    (
        "arms.py",
        "arm B's turn limit allows one turn more",
        "if len(call.records) >= call.limits[limit]:",
        "if len(call.records) > call.limits[limit]:",
        "test_arms",
        [
            "TestClarify.test_arm_b_ends_before_a_turn_past_its_limit_and_keeps_what_was_written",
            "TestArmCOutcomes.test_one_turn_limit_spans_both_sessions",
        ],
    ),
    (
        "arms.py",
        "arm B's turn limit ends a run that finished on its last turn",
        "            return failed\n        if not said.strip():",
        (
            '            return failed if len(call.records) < 2 else ("round_limit", "x")\n'
            "        if not said.strip():"
        ),
        "test_arms",
        ["TestClarify.test_a_run_that_finishes_on_its_last_allowed_turn_is_complete"],
    ),
    # ---- judge.py: validation, blindness, re-judgment, what is judged ----
    (
        "judge.py",
        "the rubric's hash is not recorded",
        '"sha256": bundle.sha256(rubric),',
        '"sha256": "",',
        "test_judge",
        ["TestJudgment.test_a_valid_judgment_is_recorded_with_what_it_rests_on"],
    ),
    (
        "judge.py",
        "an excerpt must match byte for byte",
        '            elif flat(e["excerpt"]) and flat(e["excerpt"]) in flat(texts[e["doc"]]):',
        "            elif False:",
        "test_judge",
        ["TestJudgment.test_an_excerpt_may_differ_in_white_space_only"],
    ),
    (
        "judge.py",
        "an excerpt that occurs nowhere is accepted",
        '                problems.append({"code": "excerpt_not_in_bundle", '
        '"where": unit["ru_id"]})',
        "                pass",
        "test_judge",
        ["TestJudgment.test_an_excerpt_that_is_not_in_the_bundle_is_invalid_and_kept"],
    ),
    (
        "judge.py",
        "an excerpt may come from any document",
        'e["excerpt"].strip() and e["excerpt"] in texts[e["doc"]]:',
        'e["excerpt"].strip() and any(e["excerpt"] in t for t in texts.values()):',
        "test_judge",
        ["TestJudgment.test_an_excerpt_must_be_in_the_document_it_names"],
    ),
    (
        "judge.py",
        "a unit may be left out or judged twice",
        "    if sorted(given) != sorted(expected):",
        "    if set(given) - set(expected):",
        "test_judge",
        ["TestJudgment.test_the_units_judged_are_the_tasks_each_once"],
    ),
    (
        "judge.py",
        "a verdict needs no evidence",
        '        if not missing and not unit["evidence"]:',
        "        if False:",
        "test_judge",
        ["TestJudgment.test_evidence_goes_with_every_verdict_but_missing"],
    ),
    (
        "judge.py",
        "a missing unit may carry evidence",
        '        if missing and unit["evidence"]:',
        "        if False:",
        "test_judge",
        ["TestJudgment.test_evidence_goes_with_every_verdict_but_missing"],
    ),
    (
        "judge.py",
        "a score field is accepted",
        'if not isinstance(obj, dict) or set(obj) != {"units", "observations"}:',
        'if not isinstance(obj, dict) or not {"units", "observations"} <= set(obj):',
        "test_judge",
        ["TestJudgment.test_an_output_outside_the_schema_is_invalid"],
    ),
    (
        "judge.py",
        "a reply that is not JSON is a failed call",
        '    if call["error"] == "malformed_output" and call["output"]["text"] is not None:\n'
        "        status",
        "    if False:\n        status",
        "test_judge",
        ["TestJudgment.test_a_reply_that_is_not_json_is_invalid"],
    ),
    (
        "judge.py",
        "a failed call is an invalid judgment",
        '        status = "failed"',
        '        status = "invalid"',
        "test_judge",
        ["TestJudgment.test_a_failed_call_is_failed_and_never_a_judgment"],
    ),
    (
        "judge.py",
        "nothing that could tell the arm is counted",
        '"content_mentions": anonymize.mentions(docs, TELLS),',
        '"content_mentions": anonymize.mentions(docs, ()),',
        "test_judge",
        ["TestJudgment.test_what_could_tell_the_arm_is_counted_and_left_in_place"],
    ),
    (
        "judge.py",
        "the rubric is not in the prompt",
        "        rubric.strip(),\n",
        '        "",\n',
        "test_judge",
        ["TestBlindness.test_the_prompt_is_the_rubric_the_task_the_reference_and_the_documents"],
    ),
    (
        "judge.py",
        "the run's outcome is in the prompt",
        "    text = prompt(ctx, docs, rubric.decode(), boundary)\n",
        "    text = prompt(ctx, docs, rubric.decode(), boundary) + json.dumps(outcome)\n",
        "test_judge",
        ["TestBlindness.test_the_prompt_names_nothing_of_the_run"],
    ),
    (
        "judge.py",
        "the starter code is in the prompt",
        '+ "\\n".join(f"- {path}" for path in ctx["materials"]),',
        '+ "\\n".join(Path(ctx["workspace"], path).read_text() for path in ctx["materials"]),',
        "test_judge",
        ["TestBlindness.test_the_judge_is_not_shown_the_starter_code"],
    ),
    (
        "judge.py",
        "a scope note carries its reason",
        'for k in ("unit", "kind", "judgment", "scope")}',
        'for k in ("unit", "kind", "judgment", "scope", "reason")}',
        "test_judge",
        ["TestBlindness.test_a_scope_note_reaches_the_judge_as_declared_and_no_more"],
    ),
    (
        "judge.py",
        "a point judged normally is pointed out to the judge",
        'excluded = [e for e in ctx["scope"] if e["judgment"] == "excluded"]',
        'excluded = ctx["scope"]',
        "test_judge",
        ["TestBlindness.test_a_point_judged_normally_is_not_pointed_out_to_the_judge"],
    ),
    (
        "judge.py",
        "the prompt is kept in the judge's directory",
        '    write(record / "prompt.txt", text)',
        '    write(work / "prompt.txt", text)',
        "test_judge",
        ["TestBlindness.test_the_judges_directory_holds_its_schema_and_its_own_output"],
    ),
    (
        "judge.py",
        "earlier judgments are named in the prompt",
        "    text = prompt(ctx, docs, rubric.decode(), boundary)\n",
        "    text = prompt(ctx, docs, rubric.decode(), boundary) + "
        '" ".join(p.name for p in Path(out_root).glob("J-*"))\n',
        "test_judge",
        ["TestBlindness.test_an_earlier_judgment_is_not_shown_to_a_later_one"],
    ),
    (
        "judge.py",
        "the boundary is a fixed word",
        "    boundary = secrets.token_hex(16)\n    while",
        '    boundary = "0" * 32\n    while',
        "test_judge",
        ["TestBlindness.test_a_document_cannot_close_its_own_block"],
    ),
    (
        "judge.py",
        "a judgment is written inside the run",
        "    directory = Path(out_root) / name\n",
        "    directory = run_dir / name\n",
        "test_judge",
        ["TestRejudgment.test_judging_again_leaves_the_first_judgment_and_the_run_byte_identical"],
    ),
    (
        "judge.py",
        "an existing judgment directory is entered",
        "    os.mkdir(directory)\n",
        "    os.makedirs(directory, exist_ok=True)\n",
        "test_judge",
        ["TestRejudgment.test_a_judgment_directory_is_never_written_again"],
    ),
    (
        "judge.py",
        "a judgment's file is overwritten",
        '    with open(path, "x") as f:',
        '    with open(path, "w") as f:',
        "test_judge",
        ["TestRejudgment.test_a_file_of_a_judgment_is_written_once"],
    ),
    (
        "judge.py",
        "a judgment is not sealed",
        "    bundle.seal(directory)\n    return directory",
        "    return directory",
        "test_judge",
        ["TestRejudgment.test_a_judgment_is_sealed"],
    ),
    (
        "judge.py",
        "judging imports the arms",
        "import anonymize\n",
        "import anonymize\nimport arms  # noqa: F401\n",
        "test_judge",
        ["TestRejudgment.test_judging_imports_nothing_that_generates"],
    ),
    (
        "judge.py",
        "a changed run is judged",
        "    if changed:\n",
        "    if False:\n",
        "test_judge",
        ["TestWhatIsJudged.test_a_run_that_changed_after_its_seal_is_refused"],
    ),
    (
        "judge.py",
        "any run with a specification is judged",
        '    if outcome["outcome"] != "completed" and not explicit:',
        "    if False:",
        "test_judge",
        ["TestWhatIsJudged.test_a_run_that_did_not_complete_is_judged_only_when_named"],
    ),
    (
        "judge.py",
        "a run with no specification is judged",
        '    if not outcome["artifact_files"]:',
        "    if False:",
        "test_judge",
        ["TestWhatIsJudged.test_a_run_with_no_specification_is_never_judged"],
    ),
    (
        "judge.py",
        "a boundary violation is judged",
        '    if outcome["outcome"] == "boundary_violation":',
        "    if False:",
        "test_judge",
        ["TestWhatIsJudged.test_a_boundary_violation_is_never_judged"],
    ),
    (
        "judge.py",
        "a judgment runs with no time limit",
        '    if limits.get("judgment_timeout_seconds") is None:',
        "    if False:",
        "test_judge",
        ["TestWhatIsJudged.test_the_judgment_limit_must_have_a_value"],
    ),
    # ---- spec_eval.py: generate and judge, the containers ----
    (
        "spec_eval.py",
        "any checkout is taken for the pinned one",
        '    if git("rev-parse", "HEAD").stdout.strip() != manifest["pins"]["upstream"]["commit"]:',
        "    if False:",
        "test_manifest",
        ["TestGenerateRefusal.test_approved_and_confirmed_still_needs_the_pinned_checkout"],
    ),
    (
        "spec_eval.py",
        "judge skips the refusal's reasons",
        '        print(f"{args.cmd} refused: {line}", file=sys.stderr)',
        '        print(f"generate refused: {line}", file=sys.stderr)',
        "test_manifest",
        ["TestGenerateRefusal.test_judge_refuses_as_generate_does"],
    ),
    (
        "spec_eval.py",
        "a container setting may be null",
        '            if manifest["containers"][role][k] is None:',
        "            if False:",
        "test_manifest",
        ["TestGenerateRefusal.test_a_container_setting_with_no_value_refuses"],
    ),
    (
        "spec_eval.py",
        "a task may have no image",
        '        if task not in images and f"no candidate image for {task}" not in reasons:',
        "        if False:",
        "test_manifest",
        ["TestGenerateRefusal.test_a_scheduled_task_with_no_image_refuses"],
    ),
    (
        "spec_eval.py",
        "the containers are outside the runtime digest",
        '        "containers": {\n            role: {k: manifest["containers"][role][k] for k in keys}\n            for role, keys in CONTAINER.items()\n        },\n',  # noqa: E501
        "",
        "test_manifest",
        [
            (
                "TestApprovalIsForOneRuntimeConfiguration.test_each_par"
                "t_moves_the_runtime_digest_and_not_the_protocol_digest"
            ),
        ],
    ),
    (
        "spec_eval.py",
        "the candidate's container mounts the run directory",
        (
            '            name, create, task["workdir"], cand["cli"], '
            'egress=doors(manifest, "candidate")'
        ),
        '            name, [*create[:2], "-v", f"{run_dir}:/run", *create[2:]], task["workdir"], cand["cli"], egress=doors(manifest, "candidate")',  # noqa: E501
        "test_manifest",
        ["TestEntryPoints.test_a_candidate_container_is_the_manifests_and_mounts_nothing"],
    ),
    (
        "spec_eval.py",
        "the evaluator's container works in the run's directory",
        '            sandbox.EVALUATOR_DIR, ev["cli"],',
        '            str(d), ev["cli"],',
        "test_manifest",
        ["TestEntryPoints.test_the_evaluator_roles_get_their_own_container_and_directory"],
    ),
    (
        "spec_eval.py",
        "the evaluator roles' calls are not placed in their container",
        '            "place": made["evaluator"],\n',
        "",
        "test_manifest",
        ["TestEntryPoints.test_the_evaluator_roles_get_their_own_container_and_directory"],
    ),
    (
        "spec_eval.py",
        "the judge's call is not placed in its container",
        '                "place": box,\n',
        "",
        "test_manifest",
        ["TestEntryPoints.test_the_judges_container_has_no_mount_and_is_removed"],
    ),
    (
        "spec_eval.py",
        "the candidate's credential is on the command line",
        '            "extra": cand["extra_args"],',
        '            "extra": [*cand["extra_args"], environ[cand["credential_env"]]],',
        "test_manifest",
        [
            "TestEntryPoints.test_a_credential_travels_by_name_only",
            "TestEntryPoints.test_a_candidate_container_is_the_manifests_and_mounts_nothing",
        ],
    ),
    (
        "spec_eval.py",
        "arm C runs the working tree's plugin",
        '"commit": manifest["pins"]["plugin"]["commit"]}',
        '"commit": "HEAD"}',
        "test_manifest",
        ["TestEntryPoints.test_arm_c_runs_the_pinned_plugin"],
    ),
    (
        "spec_eval.py",
        "the judge's container is left running",
        "            left = box.stop()\n            if left:\n",
        "            left = []\n            if left:\n",
        "test_manifest",
        ["TestEntryPoints.test_the_judges_container_has_no_mount_and_is_removed"],
    ),
    (
        "spec_eval.py",
        "the schedule is run sorted",
        "    for entry in planned(manifest, selection):\n        run, seen = entry, set()",
        '    for entry in sorted(planned(manifest, selection), key=lambda e: e["arm"]):\n        run, seen = entry, set()',  # noqa: E501
        "test_manifest",
        ["TestEntryPoints.test_generate_runs_the_schedule_in_its_order"],
    ),
    (
        "spec_eval.py",
        "a sealed run is run again",
        "        if (run_dir / bundle.SEAL).is_file():",
        "        if False:",
        "test_manifest",
        ["TestEntryPoints.test_a_sealed_run_is_never_run_again"],
    ),
    (
        "spec_eval.py",
        "an unsealed run directory is run over",
        "        if run_dir.exists():\n",
        "        if False:\n",
        "test_manifest",
        ["TestEntryPoints.test_a_run_directory_that_is_not_sealed_stops_generation"],
    ),
    (
        "spec_eval.py",
        "a named run need not be the next scheduled one",
        '        if args.run not in (None, entry["run_id"]):',
        "        if False:",
        "test_manifest",
        ["TestEntryPoints.test_a_named_run_that_is_not_the_next_is_refused"],
    ),
    (
        "spec_eval.py",
        "the evaluator's container outlives a broken run",
        'teardown=made["evaluator"].stop if made["evaluator"] else None,',
        "teardown=lambda: [],",
        "test_manifest",
        [
            "TestEntryPoints.test_the_evaluators_container_is_removed_when_a_run_breaks",
            "TestEntryPoints.test_generate_runs_the_schedule_in_its_order",
        ],
    ),
    (
        "spec_eval.py",
        "judge takes a --local switch",
        '            s.add_argument("--run-dir", type=Path, required=True, help="a sealed run")',
        '            s.add_argument("--run-dir", type=Path, required=True, help="a sealed run")\n            s.add_argument("--local", action="store_true")',  # noqa: E501
        "test_manifest",
        ["TestEntryPoints.test_the_entry_points_have_no_switch_for_a_scripted_cli"],
    ),
    # ---- the run's wall limit bounds the evaluator's calls ----
    (
        "client_adapter.py",
        "an evaluator call starts after the run's limit",
        "            if left <= 0:\n                raise OutOfTime()",
        "            if False:\n                raise OutOfTime()",
        "test_client",
        [
            "TestRunLimit.test_no_call_starts_after_the_runs_limit",
            "TestRunLimit.test_a_supervisor_is_not_started_after_the_limit_and_nothing_is_logged",
        ],
    ),
    (
        "client_adapter.py",
        "an evaluator call gets its full limit near the run's end",
        "            timeout = min(timeout, left)",
        "            pass",
        "test_client",
        ["TestRunLimit.test_a_call_gets_the_time_that_is_left_when_that_is_less"],
    ),
    (
        "client_adapter.py",
        "an evaluator call gets all the run has left",
        "            timeout = min(timeout, left)",
        "            timeout = left",
        "test_client",
        ["TestRunLimit.test_a_call_keeps_its_own_limit_when_more_is_left"],
    ),
    (
        "client_adapter.py",
        "a dialogue with no run limit cannot call",
        "        if self.deadline is not None:",
        "        if True:",
        "test_client",
        ["TestRunLimit.test_with_no_run_limit_a_call_has_its_own"],
    ),
    (
        "arms.py",
        "the dialogue is not given the run's deadline",
        "        dialogue.deadline = call.deadline\n",
        "        pass\n",
        "test_arms",
        ["TestOutcomes.test_the_dialogue_has_the_runs_deadline"],
    ),
    (
        "arms.py",
        "a cut exchange is reported as the dialogue's end",
        "            if time.monotonic() >= call.deadline:",
        "            if False:",
        "test_arms",
        ["TestOutcomes.test_the_wall_limit_bounds_the_clients_call_in_arm_b"],
    ),
    # ---- manifest.json: the frozen set is closed over what its modules import ----
    (
        "manifest.json",
        "a module a frozen file imports is not frozen",
        '    "native.py": "',
        '    "native.txt": "',
        "test_manifest",
        ["TestCommittedManifest.test_every_module_a_frozen_file_imports_from_beside_it_is_frozen"],
    ),
    # ---- spec_eval.py: the selected tasks' directories are the pinned tree ----
    (
        "spec_eval.py",
        "a changed task directory is taken",
        "if status.returncode or status.stdout.strip() or not entries.stdout or flagged:",
        "if not entries.stdout or flagged:",
        "test_manifest",
        ["TestGenerateRefusal.test_a_task_that_differs_from_the_pin_is_refused_by_its_name_only"],
    ),
    (
        "spec_eval.py",
        "an index flag hides a changed task file",
        "or not entries.stdout or flagged:",
        "or not entries.stdout:",
        "test_manifest",
        ["TestGenerateRefusal.test_a_task_that_differs_from_the_pin_is_refused_by_its_name_only"],
    ),
    (
        "spec_eval.py",
        "a task directory that is not there is taken",
        "or not entries.stdout or flagged:",
        "or flagged:",
        "test_manifest",
        ["TestGenerateRefusal.test_a_task_the_checkout_does_not_have_is_refused"],
    ),
    (
        "spec_eval.py",
        "an ignored file in a task directory is not looked for",
        '"--untracked-files=all", "--ignored", "--", path)',
        '"--untracked-files=all", "--", path)',
        "test_manifest",
        ["TestGenerateRefusal.test_a_task_that_differs_from_the_pin_is_refused_by_its_name_only"],
    ),
    (
        "spec_eval.py",
        "the whole checkout must be clean, not the tasks",
        '"--untracked-files=all", "--ignored", "--", path)',
        '"--untracked-files=all", "--ignored")',
        "test_manifest",
        ["TestGenerateRefusal.test_a_checkout_whose_tasks_are_the_pinned_tree_is_taken"],
    ),
    # ---- judge.py: a run is judged under the upstream pin it was generated under ----
    (
        "judge.py",
        "a run of another upstream pin is judged",
        '    if not upstream or generated.get("upstream") != upstream:',
        "    if not upstream:",
        "test_judge",
        ["TestWhatIsJudged.test_a_run_generated_under_another_upstream_pin_is_refused"],
    ),
    (
        "judge.py",
        "a run with no pin is judged when none is given",
        '    if not upstream or generated.get("upstream") != upstream:',
        '    if generated.get("upstream") != upstream:',
        "test_judge",
        ["TestWhatIsJudged.test_a_run_that_records_no_pin_is_refused"],
    ),
    (
        "judge.py",
        "only the commit of the pin is compared",
        '    if not upstream or generated.get("upstream") != upstream:',
        '    if not upstream or (generated.get("upstream") or {}).get("commit") != upstream["commit"]:',  # noqa: E501
        "test_judge",
        ["TestWhatIsJudged.test_a_run_generated_under_another_upstream_pin_is_refused"],
    ),
    (
        "judge.py",
        "the plugin's pin must match too",
        'generated.get("upstream") != upstream:',
        'generated != (meta or {}).get("pins"):',
        "test_judge",
        ["TestWhatIsJudged.test_another_rubric_model_or_revision_is_no_reason_to_refuse"],
    ),
    (
        "judge.py",
        "the task's context is read before the pin is compared",
        '    generated = json.loads((run_dir / "manifest.json").read_text()).get("pins") or {}\n',
        '    ctx = context(outcome["task"])\n    generated = json.loads((run_dir / "manifest.json").read_text()).get("pins") or {}\n',  # noqa: E501
        "test_judge",
        [
            "TestWhatIsJudged.test_a_run_generated_under_another_upstream_pin_is_refused",
            "TestWhatIsJudged.test_a_run_that_records_no_pin_is_refused",
        ],
    ),
    (
        "judge.py",
        "the pin is read before the seal is verified",
        "    changed = bundle.verify(run_dir)\n    if changed:",
        '    json.loads((run_dir / "manifest.json").read_text())["pins"]\n    changed = bundle.verify(run_dir)\n    if changed:',  # noqa: E501
        "test_judge",
        ["TestWhatIsJudged.test_a_run_that_changed_is_refused_before_its_pin_or_task_is_read"],
    ),
    # ---- an integrity violation is recorded and stops the schedule ----
    (
        "proc.py",
        "another model is an ordinary failure",
        '("model_mismatch", "model_unreported", "session_mismatch", "container_mismatch")',
        '("model_unreported", "session_mismatch", "container_mismatch")',
        "test_arms",
        [
            "TestOutcomes.test_a_candidate_call_that_is_not_the_approved_instrument_is_an_integrity_violation",
            "TestOutcomes.test_an_evaluator_call_that_is_not_the_approved_instrument_is_one_too",
            "TestArmCOutcomes.test_an_evaluator_integrity_violation_reaches_arm_c_through_the_relay",
        ],
    ),
    (
        "proc.py",
        "another model is an ordinary failure of the judge",
        '("model_mismatch", "model_unreported", "session_mismatch", "container_mismatch")',
        '("model_unreported", "session_mismatch", "container_mismatch")',
        "test_judge",
        ["TestJudgment.test_a_failed_call_says_whether_it_was_an_integrity_violation"],
    ),
    (
        "proc.py",
        "an unreported model is an ordinary failure",
        '("model_mismatch", "model_unreported", "session_mismatch", "container_mismatch")',
        '("model_mismatch", "session_mismatch", "container_mismatch")',
        "test_arms",
        [
            (
                "TestOutcomes.test_a_candidate_call_that_is_not_t"
                "he_approved_instrument_is_an_integrity_violation"
            )
        ],
    ),
    (
        "proc.py",
        "another session is an ordinary failure",
        '("model_mismatch", "model_unreported", "session_mismatch", "container_mismatch")',
        '("model_mismatch", "model_unreported", "container_mismatch")',
        "test_arms",
        ["TestOutcomes.test_every_call_of_a_run_is_read_for_integrity"],
    ),
    (
        "arms.py",
        "every failed candidate call is an integrity violation",
        '        if r["error"] in proc.INTEGRITY\n',
        '        if r["error"]\n',
        "test_arms",
        [
            "TestOutcomes.test_an_ordinary_failure_and_a_good_run_list_no_integrity_violation",
            "TestOutcomes.test_every_call_of_a_run_is_read_for_integrity",
        ],
    ),
    (
        "arms.py",
        "the evaluator's calls are not read for integrity",
        '        for role in ("client", "supervisor")\n',
        "        for role in ()\n",
        "test_arms",
        [
            "TestOutcomes.test_an_evaluator_call_that_is_not_the_approved_instrument_is_one_too",
            "TestArmCOutcomes.test_an_evaluator_integrity_violation_reaches_arm_c_through_the_relay",
        ],
    ),
    (
        "arms.py",
        "the Supervisor's calls are not read for integrity",
        '        for role in ("client", "supervisor")\n',
        '        for role in ("client",)\n',
        "test_arms",
        [
            "TestOutcomes.test_an_evaluator_call_that_is_not_the_approved_instrument_is_one_too",
            "TestOutcomes.test_every_call_of_a_run_is_read_for_integrity",
        ],
    ),
    (
        "arms.py",
        "the outcome lists no integrity violation",
        '"integrity_violations": integrity(',
        '"integrity_violations": [] and integrity(',
        "test_arms",
        [
            (
                "TestOutcomes.test_a_candidate_call_that_is_not_t"
                "he_approved_instrument_is_an_integrity_violation"
            ),
            "TestOutcomes.test_an_evaluator_call_that_is_not_the_approved_instrument_is_one_too",
        ],
    ),
    (
        "spec_eval.py",
        "the schedule goes on after an integrity violation",
        '        if record["integrity_violations"]:',
        "        if False:",
        "test_manifest",
        ["TestEntryPoints.test_an_integrity_violation_stops_the_schedule"],
    ),
    (
        "spec_eval.py",
        "judge exits zero on an integrity violation",
        '    if record["integrity_violation"]:',
        "    if False:",
        "test_manifest",
        ["TestEntryPoints.test_judge_exits_non_zero_on_an_integrity_violation"],
    ),
    (
        "judge.py",
        "a judgment never says integrity",
        '"integrity_violation": call["error"] in proc.INTEGRITY,',
        '"integrity_violation": False,',
        "test_judge",
        ["TestJudgment.test_a_failed_call_says_whether_it_was_an_integrity_violation"],
    ),
    (
        "judge.py",
        "every failed judge call is an integrity violation",
        '"integrity_violation": call["error"] in proc.INTEGRITY,',
        '"integrity_violation": bool(call["error"]),',
        "test_judge",
        ["TestJudgment.test_a_failed_call_says_whether_it_was_an_integrity_violation"],
    ),
    # ---- an artifact that is absent is not one that could not be fetched ----
    (
        "sandbox.py",
        "a probe that failed reads as an absent directory",
        '        if probe.returncode == 0 and probe.stdout == "absent\\n":',
        '        if probe.returncode == 0 or probe.stdout == "absent\\n":',
        "test_arms",
        ["TestCommandLines.test_a_directory_that_cannot_be_fetched_is_a_failure_not_an_absence"],
    ),
    (
        "sandbox.py",
        "an absent directory is a failure",
        '        if probe.returncode == 0 and probe.stdout == "absent\\n":',
        "        if False:",
        "test_arms",
        ["TestCommandLines.test_a_directory_the_container_lacks_is_not_fetched"],
    ),
    (
        "sandbox.py",
        "a failed probe is followed by a copy",
        '        if probe.returncode or probe.stdout != "present\\n":\n            raise',
        "        if False:\n            raise",
        "test_arms",
        ["TestCommandLines.test_a_directory_that_cannot_be_fetched_is_a_failure_not_an_absence"],
    ),
    (
        "arms.py",
        "a half-copied directory is the artifact",
        'box.get(DELIVERY_DIR, Path(tmp) / "partial"):',
        "box.get(DELIVERY_DIR, fetched) and False:",
        "test_arms",
        [
            (
                "TestOutcomes.test_a_specification_that_cannot"
                "_be_fetched_is_infrastructure_with_no_artifact"
            )
        ],
    ),
    (
        "arms.py",
        "a run that did not complete loses its specification",
        "            if box.get(DELIVERY_DIR,",
        "            if not failed and box.get(DELIVERY_DIR,",
        "test_arms",
        [
            "TestOutcomes.test_a_run_that_did_not_complete_keeps_the_specification_it_left",
            "TestArmCOutcomes.test_a_draft_spec_blocks_the_run_and_keeps_what_it_wrote",
        ],
    ),
    # ---- spec_eval.py: the frozen execution order ----
    (
        "spec_eval.py",
        "a named run is followed by the rest of the schedule",
        "        if args.run:\n            return 0",
        "        if False:\n            return 0",
        "test_manifest",
        ["TestEntryPoints.test_the_next_scheduled_run_can_be_named_and_only_it_runs"],
    ),
    (
        "spec_eval.py",
        "naming a run when all are sealed succeeds",
        "    if args.run:\n        print(",
        "    if False:\n        print(",
        "test_manifest",
        ["TestEntryPoints.test_a_named_run_that_is_not_the_next_is_refused"],
    ),
    (
        "spec_eval.py",
        "a sealed run is passed over unverified",
        '    if changed:\n        return f"generate stopped',
        '    if False:\n        return f"generate stopped',
        "test_manifest",
        ["TestEntryPoints.test_a_sealed_run_is_verified_before_it_is_passed_over"],
    ),
    (
        "spec_eval.py",
        "a sealed run with an integrity violation is passed over",
        "    if found and not usage_violation(run_dir, outcome):\n        return stopped",
        "    if False:\n        return stopped",
        "test_manifest",
        ["TestEntryPoints.test_a_sealed_run_with_an_integrity_violation_still_stops_the_schedule"],
    ),
    (
        "spec_eval.py",
        "a directory that holds another run is passed over",
        '    if outcome.get("run_id") != run_id:',
        "    if False:",
        "test_manifest",
        ["TestEntryPoints.test_a_directory_that_holds_another_run_stops_the_schedule"],
    ),
    # ---- spec_eval.py: a sealed run belongs to the configuration in force ----
    (
        "spec_eval.py",
        "a sealed run of another configuration is passed over",
        "    if not held and any(",
        "    if False and any(",
        "test_manifest",
        [
            "TestEntryPoints.test_a_sealed_run_of_another_configuration_stops_the_schedule",
            "TestEntryPoints.test_a_sealed_run_with_no_manifest_stops_the_schedule",
        ],
    ),
    (
        "spec_eval.py",
        "the runtime digest of a sealed run is not compared",
        '    keys = ("protocol_revision", "protocol_digest", "runtime_digest")',
        '    keys = ("protocol_revision", "protocol_digest")',
        "test_manifest",
        ["TestEntryPoints.test_a_sealed_run_of_another_configuration_stops_the_schedule"],
    ),
    (
        "spec_eval.py",
        "the protocol digest of a sealed run is not compared",
        '    keys = ("protocol_revision", "protocol_digest", "runtime_digest")',
        '    keys = ("protocol_revision", "runtime_digest")',
        "test_manifest",
        ["TestEntryPoints.test_a_sealed_run_of_another_configuration_stops_the_schedule"],
    ),
    (
        "spec_eval.py",
        "the protocol revision of a sealed run is not compared",
        '    keys = ("protocol_revision", "protocol_digest", "runtime_digest")',
        '    keys = ("protocol_digest", "runtime_digest")',
        "test_manifest",
        ["TestEntryPoints.test_a_sealed_run_of_another_configuration_stops_the_schedule"],
    ),
    (
        "spec_eval.py",
        "a sealed run with no manifest crashes generate",
        "    recorded = json.loads(path.read_text()) if path.is_file() else {}",
        "    recorded = json.loads(path.read_text())",
        "test_manifest",
        ["TestEntryPoints.test_a_sealed_run_with_no_manifest_stops_the_schedule"],
    ),
    # ---- PR 4: partial exchanges, every run sealed ----
    (
        "client_adapter.py",
        "an exchange the limit stops leaves no record",
        'f.write(json.dumps(cut, ensure_ascii=False) + "\\n")',
        "pass",
        "test_client",
        ["TestRunLimit.test_an_exchange_the_limit_stops_between_two_calls_is_kept_apart"],
    ),
    (
        "client_adapter.py",
        "an exchange the limit stops is logged as an exchange",
        'with open(self.cut, "a") as f:',
        'with open(self.log, "a") as f:',
        "test_client",
        ["TestRunLimit.test_an_exchange_the_limit_stops_between_two_calls_is_kept_apart"],
    ),
    (
        "client_adapter.py",
        "an exchange the limit stops loses its attempts",
        '"attempts": self.attempts,',
        '"attempts": [],',
        "test_client",
        ["TestRunLimit.test_an_exchange_the_limit_stops_between_two_calls_is_kept_apart"],
    ),
    (
        "client_adapter.py",
        "an exchange the limit stops reads as one that ended",
        '+ "\\n")\n                raise\n',
        '+ "\\n")\n                return None\n',
        "test_client",
        ["TestRunLimit.test_an_exchange_the_limit_stops_between_two_calls_is_kept_apart"],
    ),
    (
        "arms.py",
        "a defect's traceback is not kept",
        "f.write(traceback.format_exc())",
        'f.write("")',
        "test_arms",
        ["TestOutcomes.test_a_defect_ends_the_run_sealed_with_its_traceback"],
    ),
    (
        "arms.py",
        "only a known failure of the sandbox is sealed",
        "        except Exception as error:",
        "        except OSError as error:",
        "test_arms",
        ["TestOutcomes.test_a_defect_ends_the_run_sealed_with_its_traceback"],
    ),
    (
        "arms.py",
        "a traceback is written for every run",
        (
            '            with open(run_dir / ERROR, "x") as f:\n'
            "                f.write(traceback.format_exc())\n"
            "        finally:\n            left = box.stop() or []"
        ),
        (
            "        finally:\n            left = box.stop() or []\n"
            "            (run_dir / ERROR).write_text('')"
        ),
        "test_arms",
        ["TestOutcomes.test_a_run_that_ends_on_no_exception_has_no_traceback"],
    ),
    (
        "arms.py",
        "the exchanges the limit stopped are not counted",
        '"partial_exchanges": len(partial),',
        '"partial_exchanges": 0,',
        "test_arms",
        ["TestOutcomes.test_an_exchange_the_wall_limit_stops_between_two_calls_is_kept"],
    ),
    (
        "arms.py",
        "the evaluator's usage is not kept",
        "                *evaluator_calls(made),\n",
        "",
        "test_arms",
        ["TestOutcomes.test_the_usage_of_every_call_of_a_run_is_kept_with_its_role"],
    ),
    (
        "arms.py",
        "the calls of a stopped exchange are not in the usage",
        "made = exchanges + dialogue.partial() if dialogue else []",
        "made = exchanges",
        "test_arms",
        ["TestOutcomes.test_an_exchange_the_wall_limit_stops_between_two_calls_is_kept"],
    ),
    (
        "arms.py",
        "a usage line does not say whose call it was",
        '{"role": role, "call": where, **{k: r[k] for k in kept}}',
        "{k: r[k] for k in kept}",
        "test_arms",
        ["TestOutcomes.test_the_usage_of_every_call_of_a_run_is_kept_with_its_role"],
    ),
    (
        "arms.py",
        "the setup's dialogue is not the run's",
        "                dialogue = setup()",
        "                setup()",
        "test_arms",
        ["TestOutcomes.test_the_dialogue_a_setup_returns_is_the_runs"],
    ),
    (
        "arms.py",
        "the setup runs outside the run's failure handling",
        "        try:\n            if setup:\n                dialogue = setup()",
        "        if setup:\n            dialogue = setup()\n        try:",
        "test_arms",
        ["TestOutcomes.test_a_setup_that_fails_ends_the_run_sealed_before_any_call"],
    ),
    (
        "spec_eval.py",
        "an infrastructure outcome does not end the invocation",
        'if record["outcome"] == "infrastructure":',
        "if False:",
        "test_manifest",
        [
            (
                "TestEntryPoints.test_an_infrastructure_outcom"
                "e_ends_the_invocation_and_a_later_one_goes_on"
            )
        ],
    ),
    (
        "spec_eval.py",
        "the evaluator is started outside the run",
        '        setup=evaluator if made["evaluator"] else None,\n',
        "",
        "test_manifest",
        [
            "TestEntryPoints.test_the_dialogue_is_made_by_the_runs_setup",
            "TestEntryPoints.test_generate_runs_the_schedule_in_its_order",
        ],
    ),
    (
        "spec_eval.py",
        "the evaluator's container is not started",
        '        made["evaluator"].start()\n        return client_adapter.Dialogue',
        "        return client_adapter.Dialogue",
        "test_manifest",
        ["TestEntryPoints.test_generate_runs_the_schedule_in_its_order"],
    ),
    # ---- PR 4: a dialogue nothing stopped ----
    (
        "client_adapter.py",
        "every dialogue has a partial log",
        'self.cut = self.dir / "partial.jsonl"\n',
        'self.cut = self.dir / "partial.jsonl"\n        self.cut.touch()\n',
        "test_client",
        ["TestRunLimit.test_a_dialogue_nothing_stopped_has_no_partial_exchange"],
    ),
    (
        "client_adapter.py",
        "the attempt the limit stopped is kept as a failed call",
        '                    "attempts": self.attempts,',
        (
            '                    "attempts": [{**a, "client_call": {"error": "timeout"}}'
            " for a in self.attempts],"
        ),
        "test_client",
        ["TestRunLimit.test_a_partial_exchange_never_holds_a_call_that_failed"],
    ),
    (
        "client_adapter.py",
        "a call the limit cut short is taken as the limit stopping the exchange",
        "        return record, {k: record[k] for k in CALL_KEYS}",
        (
            '        if record["error"] == "timeout" and self.deadline is not None:\n'
            "            raise OutOfTime()\n"
            "        return record, {k: record[k] for k in CALL_KEYS}"
        ),
        "test_client",
        ["TestRunLimit.test_a_call_gets_the_time_that_is_left_when_that_is_less"],
    ),
    # ---- PR 4: the starting repository (initial_git_state_2026_12_19) ----
    (
        "native.py",
        "the workspace's .git is compared too",
        '        dirs[:] = [d for d in dirs if d != ".git"]\n',
        "",
        "test_arms",
        [
            (
                "TestNativeWorkspace.test_the_images_workspace_"
                "is_the_pinned_starter_in_its_native_repository"
            )
        ],
    ),
    (
        "native.py",
        "a mode is not compared",
        "oct(stat.S_IMODE(st.st_mode))",
        '""',
        "test_arms",
        ["TestNativeWorkspace.test_a_mode_that_differs_from_the_starter_is_a_mismatch"],
    ),
    (
        "native.py",
        "a content is not compared",
        "hashlib.sha256(data).hexdigest()",
        '""',
        "test_arms",
        ["TestNativeWorkspace.test_a_file_that_differs_from_the_starter_is_a_mismatch"],
    ),
    (
        "native.py",
        "an added path is not found",
        '            found.append({"path": path, "change": "added"})\n',
        "            pass\n",
        "test_arms",
        [
            "TestNativeWorkspace.test_a_file_that_differs_from_the_starter_is_a_mismatch",
            "TestDirectArms.test_a_file_written_outside_the_specification_is_a_boundary_violation",
        ],
    ),
    (
        "native.py",
        "a removed path is not found",
        '            found.append({"path": path, "change": "removed"})\n',
        "            pass\n",
        "test_arms",
        ["TestDirectArms.test_a_product_file_changed_or_removed_is_a_boundary_violation_too"],
    ),
    (
        "native.py",
        "another HEAD is the native one",
        'if seen["head"] != sha:',
        "if False:",
        "test_arms",
        ["TestNativeWorkspace.test_a_repository_that_is_not_the_native_one_is_a_mismatch"],
    ),
    (
        "native.py",
        "another branch is master",
        'if seen["branch"] != "refs/heads/" + BRANCH:',
        "if False:",
        "test_arms",
        ["TestNativeWorkspace.test_a_repository_that_is_not_the_native_one_is_a_mismatch"],
    ),
    (
        "native.py",
        "another ref is allowed",
        'if seen["ref"] != ["refs/heads/" + BRANCH]:',
        "if False:",
        "test_arms",
        ["TestNativeWorkspace.test_a_repository_that_is_not_the_native_one_is_a_mismatch"],
    ),
    (
        "native.py",
        "a status that is not clean is allowed",
        'if seen["status"]:',
        "if False:",
        "test_arms",
        ["TestNativeWorkspace.test_a_workspace_that_is_not_clean_is_a_mismatch"],
    ),
    (
        "native.py",
        "the native commit is not upstream's",
        '"GIT_AUTHOR_DATE": "2000-01-01T00:00:00Z"',
        '"GIT_AUTHOR_DATE": "2000-01-02T00:00:00Z"',
        "test_arms",
        [
            "TestNativeWorkspace.test_the_images_workspace_is_the_pinned_starter_in_its_native_repository"
        ],
    ),
    (
        "arms.py",
        "an image that differs is run in",
        "            if problems:\n                name = sandbox.PREFIX",
        "            if False:\n                name = sandbox.PREFIX",
        "test_arms",
        [
            "TestNativeWorkspace.test_a_file_that_differs_from_the_starter_is_a_mismatch",
            "TestNativeWorkspace.test_a_mode_that_differs_from_the_starter_is_a_mismatch",
            "TestNativeWorkspace.test_a_repository_that_is_not_the_native_one_is_a_mismatch",
            "TestNativeWorkspace.test_a_workspace_that_is_not_clean_is_a_mismatch",
        ],
    ),
    (
        "arms.py",
        "the starter is copied over the image again",
        '            try:\n                if arm == "C":',
        (
            '            box.put(ctx["workspace"], ".")\n           '
            ' try:\n                if arm == "C":'
        ),
        "test_arms",
        [
            (
                "TestNativeWorkspace.test_the_images_workspace_"
                "is_the_pinned_starter_in_its_native_repository"
            )
        ],
    ),
    (
        "arms.py",
        "a workspace change is not looked for",
        'moved = native.changed(box, ctx["workspace"], kept)',
        "moved = []",
        "test_arms",
        [
            "TestDirectArms.test_a_file_written_outside_the_specification_is_a_boundary_violation",
            "TestDirectArms.test_a_product_file_changed_or_removed_is_a_boundary_violation_too",
            "TestStopBoundary.test_a_product_file_changed_is_a_violation_whatever_the_run_ended_as",
        ],
    ),
    (
        "arms.py",
        "the specification is a workspace change",
        'kept = drive_c.KEPT if arm == "C" else (DELIVERY_DIR,)',
        'kept = drive_c.KEPT if arm == "C" else ()',
        "test_arms",
        ["TestDirectArms.test_git_and_the_specification_are_not_a_workspace_change"],
    ),
    (
        "arms.py",
        "what the run would have ended as is lost",
        '                    "ended_as": ended,\n',
        "",
        "test_arms",
        [
            "TestDirectArms.test_a_file_written_outside_the_specification_is_a_boundary_violation",
            "TestDirectArms.test_a_product_file_changed_or_removed_is_a_boundary_violation_too",
        ],
    ),
    (
        "arms.py",
        "a run with no specification ended as completed",
        'ended = failed[0] if failed else "completed" if fetched.is_dir() else "no_artifact"',
        'ended = failed[0] if failed else "completed"',
        "test_arms",
        ["TestDirectArms.test_a_file_written_outside_the_specification_is_a_boundary_violation"],
    ),
    (
        "drive_c.py",
        "an unreadable plugin file is not found",
        "-type f ! -perm -0444 -print",
        "-type f -name nothing -print",
        "test_arms",
        [
            "TestArmC.test_what_the_candidates_user_cannot_read_is_a_mismatch",
            "TestArmC.test_a_plugin_the_candidates_user_cannot_read_ends_the_run_before_any_call",
        ],
    ),
    (
        "drive_c.py",
        "an unreadable plugin directory is not found",
        "-type d ! -perm -0555 -print",
        "-type d -name nothing -print",
        "test_arms",
        ["TestArmC.test_what_the_candidates_user_cannot_read_is_a_mismatch"],
    ),
    (
        "sandbox.py",
        "a copy outside the workspace keeps the host's modes",
        '            self._docker("exec", *root, PREFIX + self.name, "chmod", "-R", "a+rX,go-w",',
        '            self._docker("exec", *root, PREFIX + self.name, "true", "-R", "a+rX,go-w",',
        "test_arms",
        ["TestCommandLines.test_the_docker_sandbox_runs_these_command_lines"],
    ),
    (
        "sandbox.py",
        "the tests' stand-in runs a script anywhere",
        "        if not (root.is_relative_to(temp) and root != temp and cwd.is_relative_to(root)):",
        "        if False:",
        "test_arms",
        ["TestArmC.test_the_tests_stand_in_runs_a_script_only_in_its_box_under_the_temp_dir"],
    ),
    (
        "sandbox.py",
        "the temp dir itself is a box",
        " and root != temp and ",
        " and ",
        "test_arms",
        ["TestArmC.test_the_tests_stand_in_runs_a_script_only_in_its_box_under_the_temp_dir"],
    ),
    (
        "sandbox.py",
        "a working directory may leave its box",
        " and cwd.is_relative_to(root)):",
        "):",
        "test_arms",
        ["TestArmC.test_the_tests_stand_in_runs_a_script_only_in_its_box_under_the_temp_dir"],
    ),
    # ---- PR 4: Langfuse payload files ----
    (
        "langfuse_payloads.py",
        "a candidate call is not a generation",
        "            spans.append(s)\n",
        "",
        "test_export",
        ["TestPayloadFiles.test_a_runs_trace_holds_its_calls_and_exchanges_in_order"],
    ),
    (
        "langfuse_payloads.py",
        "the Client's and Supervisor's calls are dropped",
        "            spans += inner\n",
        "",
        "test_export",
        ["TestPayloadFiles.test_a_runs_trace_holds_its_calls_and_exchanges_in_order"],
    ),
    (
        "langfuse_payloads.py",
        "a call under an exchange hangs from the root",
        "g, t = generation(lf, trace_id, gid, name, t, a[role], sid, given, said)",
        "g, t = generation(lf, trace_id, gid, name, t, a[role], root, given, said)",
        "test_export",
        ["TestPayloadFiles.test_a_runs_trace_holds_its_calls_and_exchanges_in_order"],
    ),
    (
        "langfuse_payloads.py",
        "spans start at the same time",
        "            s, t = generation(",
        "            s, _ = generation(",
        "test_export",
        ["TestPayloadFiles.test_a_runs_trace_holds_its_calls_and_exchanges_in_order"],
    ),
    (
        "langfuse_payloads.py",
        "the Client's texts leave as text",
        "                    said = json.dumps({k: sealed(v) for k, v in only.items()})",
        "                    said = json.dumps(only)",
        "test_export",
        ["TestPayloadFiles.test_evaluator_only_text_leaves_as_its_hash_and_length"],
    ),
    (
        "langfuse_payloads.py",
        "the judge's prompt leaves as text",
        'json.dumps({"prompt": sealed(only["prompt"])}),',
        'json.dumps({"prompt": only["prompt"]}),',
        "test_export",
        ["TestPayloadFiles.test_evaluator_only_text_leaves_as_its_hash_and_length"],
    ),
    (
        "langfuse_payloads.py",
        "the judge's output leaves as text",
        'json.dumps({"output": sealed(only["output"])}),',
        'json.dumps({"output": only["output"]}),',
        "test_export",
        ["TestPayloadFiles.test_evaluator_only_text_leaves_as_its_hash_and_length"],
    ),
    (
        "langfuse_payloads.py",
        "the length is of characters, not bytes",
        '    return {"sha256": hashlib.sha256(data).hexdigest(), "length": len(data)}',
        '    return {"sha256": hashlib.sha256(data).hexdigest(), "length": len(text) + 1}',
        "test_export",
        ["TestPayloadFiles.test_evaluator_only_text_leaves_as_its_hash_and_length"],
    ),
    (
        "langfuse_payloads.py",
        "a judgment is not tied to its run's trace",
        (
            '("langfuse.trace.metadata.run_trace_id", lf.hid(32,'
            ' "spec479", "run", run.get("run_id"))),'
        ),
        '("langfuse.trace.metadata.run_trace_id", None),',
        "test_export",
        ["TestPayloadFiles.test_one_trace_per_run_and_per_judgment"],
    ),
    (
        "langfuse_payloads.py",
        "judgments are not exported",
        (
            '    traces += [("judgment", j["judgment_id"],'
            ' judgment_trace(lf, j)) for j in h["judgments"]]\n'
        ),
        "",
        "test_export",
        [
            "TestPayloadFiles.test_one_trace_per_run_and_per_judgment",
            "TestPayloadFiles.test_evaluator_only_text_leaves_as_its_hash_and_length",
        ],
    ),
    (
        "langfuse_payloads.py",
        "the run's scores are not given",
        '        score(lf, trace_id, "calls", outcome.get("calls", 0), "NUMERIC"),\n',
        "",
        "test_export",
        ["TestPayloadFiles.test_a_runs_trace_holds_its_calls_and_exchanges_in_order"],
    ),
    (
        "langfuse_payloads.py",
        "an existing directory is written into",
        "    dest.mkdir(parents=True, exist_ok=False)",
        "    dest.mkdir(parents=True, exist_ok=True)",
        "test_export",
        ["TestPayloadFiles.test_a_changed_run_or_an_existing_directory_writes_nothing"],
    ),
    (
        "langfuse_payloads.py",
        "the history is read after the directory is made",
        (
            "    h = history.read(out, run=run)  # refuses before"
            " anything is written\n    lf = exporter()\n"
        ),
        (
            "    Path(dest).mkdir(parents=True, exist_ok=True)\n    h = history.read(out,"
            " run=run)  # refuses before anything is written\n    lf = exporter()\n"
        ),
        "test_export",
        ["TestPayloadFiles.test_a_changed_run_or_an_existing_directory_writes_nothing"],
    ),
    (
        "langfuse_payloads.py",
        "the ids are not the history's",
        '    trace_id = lf.hid(32, "spec479", "run", run["run_id"])',
        '    trace_id = lf.hid(32, "spec479", "run", run["run_id"], id(run))',
        "test_export",
        [
            "TestPayloadFiles.test_the_same_history_gives_the_same_files",
            "TestPayloadFiles.test_one_trace_per_run_and_per_judgment",
        ],
    ),
    (
        "langfuse_payloads.py",
        "the exporter's copy is not recorded",
        "    copy = hashlib.sha256(REPLAY_EXPORTER.read_bytes()).hexdigest()",
        '    copy = ""',
        "test_export",
        ["TestPayloadFiles.test_one_trace_per_run_and_per_judgment"],
    ),
    (
        "langfuse_payloads.py",
        "a file is not what replay's exporter sends",
        (
            '        body = {"trace_id": trace_id, "payloads":'
            ' lf.otlp_batches(spans), "scores": scores}'
        ),
        (
            '        body = {"trace_id": trace_id, "payloads":'
            ' lf.otlp_batches(spans[:1]) + lf.otlp_batches(spans[1:]), "scores": scores}'
        ),
        "test_export",
        ["TestLoopback.test_the_files_are_what_the_replay_exporter_sends"],
    ),
    (
        "spec_eval.py",
        "a changed run is exported",
        (
            "        except (ledger.Unreadable, FileExistsError) as"
            ' refused:\n            print(f"export refused'
        ),
        '        except FileExistsError as refused:\n            print(f"export refused',
        "test_manifest",
        ["TestEntryPoints.test_the_export_writes_files_without_a_model_and_refuses_a_changed_run"],
    ),
    # ---- PR 4: end to end ----
    (
        "history.py",
        "a judgment is not tied to its run (end to end)",
        '            by_id[j["run"]["run_id"]]["judgments"].append(j["judgment_id"])',
        "            pass",
        "test_e2e",
        [
            "TestArms.test_four_arms_run_judged_and_read_back_consistently",
            "TestEntryPoints.test_the_whole_pilot_through_the_entry_points",
        ],
    ),
    (
        "langfuse_payloads.py",
        "judgments are not exported (end to end)",
        (
            '    traces += [("judgment", j["judgment_id"], judgment_trace(lf, j))'
            ' for j in h["judgments"]]\n'
        ),
        "",
        "test_e2e",
        [
            "TestArms.test_four_arms_run_judged_and_read_back_consistently",
            "TestEntryPoints.test_the_whole_pilot_through_the_entry_points",
        ],
    ),
    (
        "report.py",
        "no ordinal table is written (end to end)",
        "    for n in range(1, max(map(len, nth.values()), default=0) + 1):",
        "    for n in range(1, 1):",
        "test_e2e",
        [
            "TestArms.test_four_arms_run_judged_and_read_back_consistently",
            "TestEntryPoints.test_the_whole_pilot_through_the_entry_points",
        ],
    ),
    # ---- PR 4: end to end through the entry points ----
    (
        "spec_eval.py",
        "the report entry point has no report module (end to end)",
        "import proc\nimport report\n",
        "import proc\n",
        "test_e2e",
        ["TestEntryPoints.test_the_whole_pilot_through_the_entry_points"],
    ),
    (
        "spec_eval.py",
        "generate runs a named run that is not the next (end to end)",
        '        if args.run not in (None, entry["run_id"]):',
        "        if False:",
        "test_e2e",
        ["TestEntryPoints.test_the_whole_pilot_through_the_entry_points"],
    ),
    (
        "spec_eval.py",
        "a sealed run is generated again (end to end)",
        (
            "        if problem:\n                print(problem, file=sys.stderr)\n"
            "                return 1\n            continue\n"
        ),
        (
            "        if problem:\n                print(problem, file=sys.stderr)\n"
            "                return 1\n"
        ),
        "test_e2e",
        ["TestEntryPoints.test_the_whole_pilot_through_the_entry_points"],
    ),
    (
        "spec_eval.py",
        "an integrity violation does not stop the invocation (end to end)",
        '        if record["integrity_violations"]:',
        "        if False:",
        "test_e2e",
        ["TestEntryPoints.test_an_integrity_violation_stops_the_schedule_now_and_later"],
    ),
    (
        "spec_eval.py",
        "a sealed integrity violation is passed over (end to end)",
        "    if found and not usage_violation(run_dir, outcome):\n        return stopped(",
        "    if False:\n        return stopped(",
        "test_e2e",
        ["TestEntryPoints.test_an_integrity_violation_stops_the_schedule_now_and_later"],
    ),
    (
        "spec_eval.py",
        "the pilot's limits are not asked before a run (end to end)",
        '        problem = budget(args.out, entry["arm"], limits)',
        "        problem = None",
        "test_e2e",
        ["TestEntryPoints.test_a_pilot_limit_reached_refuses_the_next_run_and_starts_nothing"],
    ),
    (
        "spec_eval.py",
        "a switch selects a scripted CLI",
        '            s.add_argument("--codex", default="codex", help="the codex executable")\n',
        '            s.add_argument("--codex", default="codex", help="the codex executable")\n'
        '            s.add_argument("--fake-cli", help="a scripted CLI")\n',
        "test_e2e",
        [
            "TestEntryPoints.test_no_switch_and_no_manifest_field_selects_a_scripted_cli_or_a_local_box"
        ],
    ),
    (
        "manifest.json",
        "a manifest field selects a local box",
        '  "containers": {\n',
        '  "containers": {\n    "local_box": null,\n',
        "test_e2e",
        [
            "TestEntryPoints.test_no_switch_and_no_manifest_field_selects_a_scripted_cli_or_a_local_box"
        ],
    ),
    (
        "spec_eval.py",
        "the entry points' code names sandbox.Local",
        "import sandbox\n",
        "import sandbox\nfrom sandbox import Local  # noqa: F401\n",
        "test_e2e",
        [
            "TestEntryPoints.test_no_switch_and_no_manifest_field_selects_a_scripted_cli_or_a_local_box"
        ],
    ),
    (
        "spec_eval.py",
        "the entry points' code names the fake CLIs",
        'RESOLVED = "cleanup-resolved.json"\n',
        'RESOLVED = "cleanup-resolved.json"\nFAKES = "fake_cli/claude"\n',
        "test_e2e",
        [
            "TestEntryPoints.test_no_switch_and_no_manifest_field_selects_a_scripted_cli_or_a_local_box"
        ],
    ),
    # ---- PR 4: judgments tallied only under the current conditions (Paul's review) ----
    (
        "report.py",
        "a judgment with no recorded condition matches no approval",
        "now.get(k) is not None and ",
        "",
        "test_report",
        ["TestReport.test_a_judgment_under_other_conditions_is_exploratory_and_in_no_tally"],
    ),
    (
        "report.py",
        "a judgment under other conditions is tallied",
        '    held = [j for j in h["judgments"] if current(j, now)]\n',
        '    held = list(h["judgments"])\n',
        "test_report",
        ["TestReport.test_a_judgment_under_other_conditions_is_exploratory_and_in_no_tally"],
    ),
    (
        "report.py",
        "a judgment row does not state its conditions",
        ', *(j["conditions"][k] for k in CONDITIONS)',
        "",
        "test_report",
        ["TestReport.test_each_judgment_states_its_conditions"],
    ),
    (
        "report.py",
        "a tally does not state its conditions",
        '            "",\n            stated,\n',
        "",
        "test_report",
        ["TestReport.test_each_judgment_states_its_conditions"],
    ),
    (
        "history.py",
        "a judgment's protocol digest is not read",
        '            "protocol_digest": record.get("protocol_digest"),\n',
        '            "protocol_digest": None,\n',
        "test_report",
        ["TestReport.test_each_judgment_states_its_conditions"],
    ),
    (
        "spec_eval.py",
        "a withdrawn approval's digests are current",
        '        approved["state"] != "established"\n        or not approved["approved_by"]\n',
        "        False\n        or False\n",
        "test_manifest",
        ["TestEntryPoints.test_the_reports_current_conditions_are_the_approved_ones"],
    ),
    (
        "spec_eval.py",
        "an approval for another runtime configuration is current",
        '        or approved["runtime_digest"] != runtime_digest(manifest)\n',
        "        or False\n",
        "test_manifest",
        ["TestEntryPoints.test_the_reports_current_conditions_are_the_approved_ones"],
    ),
    (
        "spec_eval.py",
        "an approval for another protocol digest is current",
        '        or approved["protocol_digest"] != digest\n',
        "        or False\n",
        "test_manifest",
        ["TestEntryPoints.test_the_reports_current_conditions_are_the_approved_ones"],
    ),
    (
        "spec_eval.py",
        "an approval for another protocol revision is current",
        '        or approved["protocol_revision"] != manifest["protocol_freeze"]'
        '["protocol_revision"]\n',
        "        or False\n",
        "test_manifest",
        ["TestEntryPoints.test_the_reports_current_conditions_are_the_approved_ones"],
    ),
    # ---- PR 4: container lifecycle (Paul's review) ----
    (
        "sandbox.py",
        "a container or network that is still there is not reported",
        "            if seen.returncode == 0:\n                left.append",
        "            if False:\n                left.append",
        "test_arms",
        ["TestCommandLines.test_what_a_stop_leaves_is_reported"],
    ),
    (
        "sandbox.py",
        "a check that could not be made reads as gone",
        '            elif "no such" not in said.lower() and "not found" not in said.lower():\n',
        "            elif False:\n",
        "test_arms",
        ["TestCommandLines.test_what_a_stop_leaves_is_reported"],
    ),
    (
        "sandbox.py",
        "a network that is gone reads as could not be checked",
        ' and "not found" not in said.lower():\n',
        ":\n",
        "test_arms",
        ["TestCommandLines.test_a_startup_that_fails_at_any_step_is_removed_whole"],
    ),
    (
        "sandbox.py",
        "a stop removes no door",
        "        containers = [PREFIX + name for name in [self.name, *self.doors]]\n",
        "        containers = [PREFIX + self.name]\n",
        "test_arms",
        ["TestCommandLines.test_a_startup_that_fails_at_any_step_is_removed_whole"],
    ),
    (
        "spec_eval.py",
        "the judge's container is started outside the try that stops it",
        "        try:\n            box.start()\n            yield {",
        "        box.start()\n        try:\n            yield {",
        "test_manifest",
        [
            "TestEntryPoints.test_a_judge_container_whose_start_fails_is_removed_and_what_is_left_recorded"
        ],
    ),
    (
        "spec_eval.py",
        "what the judge's container left is not recorded",
        "            left = box.stop()\n            if left:\n",
        "            left = box.stop()\n            if False:\n",
        "test_manifest",
        [
            "TestEntryPoints.test_a_judge_container_whose_start_fails_is_removed_and_what_is_left_recorded"
        ],
    ),
    (
        "arms.py",
        "the evaluator is not torn down by the run",
        "            if teardown:\n                left += teardown() or []\n",
        "",
        "test_arms",
        [
            "TestDirectArms.test_an_evaluator_whose_start_fails_is_torn_down_too",
            "TestDirectArms.test_what_a_cleanup_left_is_sealed_with_the_run",
        ],
    ),
    (
        "arms.py",
        "what a cleanup left is not sealed with the run",
        '        files[CLEANUP] = {"left": left}\n',
        "        pass\n",
        "test_arms",
        ["TestDirectArms.test_what_a_cleanup_left_is_sealed_with_the_run"],
    ),
    (
        "spec_eval.py",
        "generate gives the run no teardown",
        'teardown=made["evaluator"].stop if made["evaluator"] else None,',
        "teardown=None,",
        "test_manifest",
        [
            "TestEntryPoints.test_generate_runs_the_schedule_in_its_order",
            "TestEntryPoints.test_the_evaluators_container_is_removed_when_a_run_breaks",
        ],
    ),
    (
        "spec_eval.py",
        "a failed cleanup does not refuse the next run",
        "    failed = uncleaned(out)\n    if failed:\n        return failed\n",
        "",
        "test_manifest",
        ["TestEntryPoints.test_a_cleanup_that_failed_refuses_generate_and_judge_until_resolved"],
    ),
    (
        "spec_eval.py",
        "a resolved cleanup still refuses",
        "        if rel not in done and path",
        "        if True and path",
        "test_manifest",
        ["TestEntryPoints.test_a_cleanup_that_failed_refuses_generate_and_judge_until_resolved"],
    ),
    (
        "spec_eval.py",
        "a judgment's failed cleanup is not seen",
        'out.glob("judgments/*/record/" + arms.CLEANUP)',
        'out.glob("judgments/*/none/" + arms.CLEANUP)',
        "test_manifest",
        ["TestEntryPoints.test_a_cleanup_that_failed_refuses_generate_and_judge_until_resolved"],
    ),
    # ---- PR 4: a reservation holds the grace of a call cut at its limit (Codex P2) ----
    (
        "ledger.py",
        "a judgment reserves its timeout without the grace",
        '        wall = limits["judgment_timeout_seconds"] + grace\n',
        '        wall = limits["judgment_timeout_seconds"]\n',
        "test_ledger",
        [
            "TestRefusal.test_wall_time_is_reserved_with_the_grace_of_a_call_cut_at_its_limit",
            "TestWorstCase.test_a_judgment_is_one_call_within_its_timeout",
        ],
    ),
    (
        "ledger.py",
        "a run reserves its wall limit without the grace",
        '        wall = limits["run_wall_seconds"] + grace\n',
        '        wall = limits["run_wall_seconds"]\n',
        "test_ledger",
        [
            "TestRefusal.test_wall_time_is_reserved_with_the_grace_of_a_call_cut_at_its_limit",
            "TestWorstCase.test_a_direct_run_is_one_candidate_call_within_the_runs_wall_limit",
        ],
    ),
    (
        "ledger.py",
        "a refusal does not show the grace it reserved",
        '{**{k: limits[k] for k in names}, "grace_seconds": grace}',
        "{k: limits[k] for k in names}",
        "test_ledger",
        [
            "TestWorstCase.test_arm_c_makes_one_candidate_call_a_round",
            "TestRefusal.test_a_count_is_reserved_before_the_run",
        ],
    ),
    # ---- PR 4: a FIFO is never opened, a check never hangs (Codex P2) ----
    (
        "native.py",
        "the walk opens every file but a directory or a link",
        "        elif stat.S_ISREG(st.st_mode):\n",
        "        elif True:\n",
        "test_arms",
        ["TestDirectArms.test_a_fifo_in_the_workspace_is_a_change_and_never_opened"],
    ),
    (
        "native.py",
        "a special file reads as an empty regular file",
        '            kind, data = stat.filemode(st.st_mode)[0], b""\n',
        '            kind, data = "f", b""\n',
        "test_arms",
        ["TestNativeWorkspace.test_a_special_file_is_its_kind_and_mode_never_an_empty_file"],
    ),
    (
        "sandbox.py",
        "a check in a container is not bounded",
        "check=check,\n            timeout=SH_TIMEOUT,\n        )  # fmt: skip\n\n    def put(",
        "check=check,\n        )  # fmt: skip\n\n    def put(",
        "test_arms",
        ["TestCommandLines.test_a_check_in_a_container_is_bounded"],
    ),
    (
        "sandbox.py",
        "a check in the tests' stand-in is not bounded",
        "capture_output=True, text=True,\n            timeout=SH_TIMEOUT,\n",
        "capture_output=True, text=True,\n",
        "test_arms",
        ["TestDirectArms.test_a_check_that_hangs_ends_the_run_sealed"],
    ),
    (
        "sandbox.py",
        "a FIFO in a fetched directory is left out",
        "        os.mkfifo(dest)\n",
        "        pass\n",
        "test_arms",
        ["TestDirectArms.test_a_fifo_in_the_specification_is_fetched_unopened_and_not_kept"],
    ),
    # ---- PR 4: every call that ran is accounted for (Codex P2) ----
    (
        "cli_codex.py",
        "a failed copy out raises and loses the call",
        "        except (subprocess.CalledProcessError, OSError):\n",
        "        except ():\n",
        "test_cli",
        [
            "TestCodexCopyOut.test_a_call_whose_message_cannot_be_copied_out_is_recorded_with_its_usage"
        ],
    ),
    (
        "cli_codex.py",
        "a failed copy out raises and loses the dialogue's call",
        "        except (subprocess.CalledProcessError, OSError):\n",
        "        except ():\n",
        "test_client",
        [
            "TestEvaluatorPlace."
            "test_a_copy_out_that_fails_is_not_taken_for_no_message_and_the_call_is_kept"
        ],
    ),
    (
        "cli_codex.py",
        "a failed copy out raises and leaves the judgment unsealed",
        "        except (subprocess.CalledProcessError, OSError):\n",
        "        except ():\n",
        "test_judge",
        ["TestJudgment.test_a_call_whose_output_cannot_be_copied_out_is_failed_sealed_and_counted"],
    ),
    (
        "cli_codex.py",
        "a failed copy out raises and the run's call is not in usage.json",
        "        except (subprocess.CalledProcessError, OSError):\n",
        "        except ():\n",
        "test_arms",
        ["TestClarify.test_an_evaluator_call_whose_output_is_lost_ends_arm_b_and_is_counted"],
    ),
    (
        "cli_codex.py",
        "an unretrieved message is classed malformed_output",
        '    elif unretrieved:\n        error = "output_unretrieved"\n',
        "",
        "test_cli",
        [
            "TestCodexCopyOut.test_a_call_whose_message_cannot_be_copied_out_is_recorded_with_its_usage"
        ],
    ),
    (
        "cli_codex.py",
        "an unretrieved message comes before an integrity violation",
        '    if done["missing"]:\n        error = "cli_missing"\n',
        '    if unretrieved:\n        error = "output_unretrieved"\n'
        '    elif done["missing"]:\n        error = "cli_missing"\n',
        "test_cli",
        ["TestCodexCopyOut.test_an_integrity_violation_still_comes_first"],
    ),
    (
        "cli_codex.py",
        "what a failed copy left is read as the answer",
        " if last_path.exists() and not unretrieved else None",
        " if last_path.exists() else None",
        "test_cli",
        [
            "TestCodexCopyOut.test_a_call_whose_message_cannot_be_copied_out_is_recorded_with_its_usage"
        ],
    ),
    (
        "client_adapter.py",
        "an exchange stopped by an error other than the limit leaves no partial record",
        "            except Exception as error:\n",
        "            except OutOfTime as error:\n",
        "test_client",
        [
            "TestEvaluatorPlace.test_a_call_made_before_a_copy_in_that_fails_is_kept",
            "TestEvaluatorPlace.test_a_copy_in_that_fails_starts_no_process",
        ],
    ),
    (
        "client_adapter.py",
        "an exchange stopped by an error other than the limit drops its calls from usage.json",
        "            except Exception as error:\n",
        "            except OutOfTime as error:\n",
        "test_arms",
        ["TestClarify.test_an_evaluator_call_before_a_failed_copy_in_is_counted"],
    ),
    (
        "client_adapter.py",
        "a partial exchange says the limit stopped it whatever did",
        "                    else type(error).__name__,\n",
        '                    else "run_wall_seconds",\n',
        "test_client",
        [
            "TestEvaluatorPlace.test_a_call_made_before_a_copy_in_that_fails_is_kept",
            "TestEvaluatorPlace.test_a_copy_in_that_fails_starts_no_process",
        ],
    ),
    (
        "ledger.py",
        "a run with unaccounted calls is read",
        "                if missing:\n",
        "                if False:\n",
        "test_ledger",
        ["TestCalls.test_a_run_whose_raw_calls_outnumber_its_usage_is_refused"],
    ),
    (
        "ledger.py",
        "one unaccounted call is let through",
        "if raw > listed]",
        "if raw > listed + 1]",
        "test_ledger",
        ["TestCalls.test_a_run_whose_raw_calls_outnumber_its_usage_is_refused"],
    ),
    (
        "ledger.py",
        "a run whose calls are all accounted for is refused",
        "if raw > listed]",
        "if raw >= listed]",
        "test_ledger",
        ["TestCalls.test_a_run_whose_raw_calls_are_all_in_its_usage_is_read"],
    ),
    (
        "ledger.py",
        "a candidate's stderr is counted as a call",
        '(run_dir / "raw" / "claude").glob("*.jsonl")',
        '(run_dir / "raw" / "claude").glob("*")',
        "test_ledger",
        ["TestCalls.test_a_run_whose_raw_calls_are_all_in_its_usage_is_read"],
    ),
    (
        "ledger.py",
        "an evaluator's final message is counted as a call",
        '(run_dir / "dialogue" / "raw").glob("*.jsonl")',
        '(run_dir / "dialogue" / "raw").glob("*")',
        "test_ledger",
        ["TestCalls.test_a_run_whose_raw_calls_are_all_in_its_usage_is_read"],
    ),
    (
        "ledger.py",
        "a Supervisor call is not counted as listed",
        'roles.count("client") + roles.count("supervisor")',
        'roles.count("client")',
        "test_ledger",
        ["TestCalls.test_a_run_whose_raw_calls_are_all_in_its_usage_is_read"],
    ),
    # ---- PR 4: the doors (4c) ----
    (
        "sandbox.py",
        "a container that is gone reads as an absent path",
        '        if probe.returncode == 0 and probe.stdout == "absent\\n":',
        '        if probe.returncode == 1 or probe.stdout == "absent\\n":',
        "test_arms",
        ["TestCommandLines.test_a_directory_that_cannot_be_fetched_is_a_failure_not_an_absence"],
    ),
    (
        "sandbox.py",
        "a file put in the working directory keeps the host's mode",
        (
            '        self._docker("exec", "-u", "0", PREFIX + self.name, "chmod", "a+r,go-w", '
            "self.path(name))\n"
        ),
        "",
        "test_arms",
        ["TestCommandLines.test_the_evaluator_files_go_in_and_out_by_copy"],
    ),
    (
        "sandbox.py",
        "no internal network is made",
        '            self._docker("network", "create", "--internal", internal(self.name))\n',
        "",
        "test_arms",
        ["TestCommandLines.test_a_container_with_doors_runs_these_command_lines"],
    ),
    (
        "sandbox.py",
        "a door is not put on the internal network",
        "        if door:\n            self._docker(",
        "        if False:\n            self._docker(",
        "test_arms",
        [
            "TestCommandLines.test_a_container_with_doors_runs_these_command_lines",
            (
                "TestCommandLines.test_a_door_or_a_container_on_other_networks_is_a_mismatch_and_all_is_removed"
            ),
        ],
    ),
    (
        "sandbox.py",
        "a container on other networks passes",
        "    if set(found) != set(want):",
        "    if False:",
        "test_arms",
        [
            "TestCommandLines.test_a_door_or_a_container_on_other_networks_is_a_mismatch_and_all_is_removed"
        ],
    ),
    (
        "sandbox.py",
        "a door without its name passes",
        '            if a and a not in ((found[n] or {}).get("Aliases") or [])]',
        "            if False]",
        "test_arms",
        [
            "TestCommandLines.test_a_door_or_a_container_on_other_networks_is_a_mismatch_and_all_is_removed"
        ],
    ),
    (
        "sandbox.py",
        "the CLI is not given the proxy",
        "        if self.egress:\n            given =",
        "        if False:\n            given =",
        "test_arms",
        ["TestCommandLines.test_a_container_with_doors_runs_these_command_lines"],
    ),
    (
        "sandbox.py",
        "a container's doors are left behind",
        "        for name in containers:\n",
        "        for name in containers[:1]:\n",
        "test_arms",
        [
            "TestCommandLines.test_a_container_with_doors_runs_these_command_lines",
            (
                "TestCommandLines.test_a_door_or_a_container_on_other_networks_is_a_mismatch_and_all_is_removed"
            ),
        ],
    ),
    (
        "sandbox.py",
        "a container's network is left behind",
        '            self._docker("network", "rm", name, check=False)\n',
        "            pass\n",
        "test_arms",
        [
            "TestCommandLines.test_a_container_with_doors_runs_these_command_lines",
            (
                "TestCommandLines.test_a_door_or_a_container_on_other_networks_is_a_mismatch_and_all_is_removed"
            ),
        ],
    ),
    (
        "sandbox.py",
        "a door is used before it listens",
        '        self._docker("exec", PREFIX + name, "python3", "-I", "-c", READY % port)\n',
        "",
        "test_arms",
        ["TestCommandLines.test_a_container_with_doors_runs_these_command_lines"],
    ),
    (
        "sandbox.py",
        "a door's relay listens on its own loopback",
        '    argv += ["--listen", "0.0.0.0:%d" % PROXY_PORT]',
        '    argv += ["--listen", "127.0.0.1:%d" % PROXY_PORT]',
        "test_arms",
        [
            "TestCommandLines.test_a_door_is_egress_py_on_the_outside_network_with_no_mount_and_no_variable"
        ],
    ),
    (
        "sandbox.py",
        "the forge door gets an allow-list",
        '    return argv + ["--forward", "%d=%s:%d" % (FORGE_PORT, HOST, forward)]',
        (
            '    return argv + ["--allow", "%s:%d" % (HOST, forward), "--forward", "%d=%s:%d" % '
            "(FORGE_PORT, HOST, forward)]"
        ),
        "test_arms",
        [
            (
                "TestCommandLines.test_a_door_is_egress_py_on_the_outside_network_with_no_mount_and_no_variable"
            ),
        ],
    ),
    (
        "spec_eval.py",
        "a run's candidate container is named for the run",
        "    name = sandbox.opaque()\n    create = sandbox.candidate_create(",
        "    name = run_id\n    create = sandbox.candidate_create(",
        "test_manifest",
        ["TestEntryPoints.test_a_candidate_container_is_the_manifests_and_mounts_nothing"],
    ),
    (
        "spec_eval.py",
        "a run's evaluator container is named for the run",
        '        name = sandbox.opaque()\n        made["evaluator"]',
        '        name = "eval-" + run_id\n        made["evaluator"]',
        "test_manifest",
        ["TestEntryPoints.test_the_evaluator_roles_get_their_own_container_and_directory"],
    ),
    (
        "spec_eval.py",
        "the candidate's container is on the outside network",
        '        sandbox.internal(name), task["workdir"],',
        '        cand["network"], task["workdir"],',
        "test_manifest",
        ["TestEntryPoints.test_a_candidate_container_is_the_manifests_and_mounts_nothing"],
    ),
    (
        "spec_eval.py",
        "the candidate's container has no doors",
        (
            '            name, create, task["workdir"], cand["cli"], egress=doors(manifest, '
            '"candidate")'
        ),
        '            name, create, task["workdir"], cand["cli"]',
        "test_manifest",
        ["TestEntryPoints.test_a_candidate_container_is_the_manifests_and_mounts_nothing"],
    ),
    (
        "spec_eval.py",
        "the judge's container has no doors",
        (
            '            egress=doors(manifest, "evaluator"),\n'
            "        )  # fmt: skip\n        try:\n            box.start()"
        ),
        "        )  # fmt: skip\n        try:\n            box.start()",
        "test_manifest",
        ["TestEntryPoints.test_the_judges_container_has_no_mount_and_is_removed"],
    ),
    (
        "spec_eval.py",
        "a role's doors allow nothing",
        '            "allow": c[role]["allow"]}',
        '            "allow": []}',
        "test_manifest",
        [
            "TestEntryPoints.test_a_candidate_container_is_the_manifests_and_mounts_nothing",
            "TestEntryPoints.test_the_evaluator_roles_get_their_own_container_and_directory",
            "TestEntryPoints.test_the_judges_container_has_no_mount_and_is_removed",
        ],
    ),
    (
        "spec_eval.py",
        "the doors' settings are not required",
        '    "candidate": ("images", "cli", "extra_args", "network", "allow", "credential_env"),',
        '    "candidate": ("images", "cli", "extra_args", "network", "credential_env"),',
        "test_manifest",
        ["TestCommittedManifest.test_the_container_settings_are_the_accepted_ones"],
    ),
    (
        "spec_eval.py",
        "the entry points build a container with no doors (end to end)",
        (
            '            name, create, task["workdir"], cand["cli"], egress=doors(manifest, '
            '"candidate")'
        ),
        '            name, create, task["workdir"], cand["cli"]',
        "test_e2e",
        ["TestEntryPoints.test_the_whole_pilot_through_the_entry_points"],
    ),
    # ---- PR 4: the report ----
    (
        "bundle.py",
        "a changed run is read into the report",
        '            problems.append(f"{rel}: changed after the seal")',
        "            pass",
        "test_report",
        ["TestReport.test_a_run_that_is_not_as_it_was_sealed_is_refused"],
    ),
    (
        "report.py",
        "the judgments are taken last first",
        ('    for j in sorted(held, key=lambda j: (j["started"] or "", j["judgment_id"])):'),
        (
            "    for j in reversed(sorted(held, key=lambda j:"
            ' (j["started"] or "", j["judgment_id"]))):'
        ),
        "test_report",
        ["TestReport.test_a_run_judged_twice_counts_once_in_each_ordinals_table"],
    ),
    (
        "report.py",
        "an invalid judgment takes an ordinal",
        '        if j["status"] == "valid":\n            nth',
        "        if True:\n            nth",
        "test_report",
        ["TestReport.test_an_invalid_judgment_is_listed_and_not_counted"],
    ),
    (
        "report.py",
        "every table counts the first judgment",
        "js[n - 1] for _, js in sorted(nth.items())",
        "js[0] for _, js in sorted(nth.items())",
        "test_report",
        ["TestReport.test_a_run_judged_twice_counts_once_in_each_ordinals_table"],
    ),
    (
        "report.py",
        "the runs a table covers are miscounted",
        '" (to the second, then by judgment id)." % len(runs),',
        '" (to the second, then by judgment id)." % len(nth),',
        "test_report",
        ["TestReport.test_a_run_judged_twice_counts_once_in_each_ordinals_table"],
    ),
    (
        "report.py",
        "an unset limit prints as None",
        '"unset" if r["limit"] is None else r["limit"]',
        'r["limit"]',
        "test_report",
        [
            (
                "TestReport.test_the_ledger_and_each_calls_us"
                "age_are_shown_and_nothing_unobserved_is_zero"
            )
        ],
    ),
    (
        "report.py",
        "the ledger is left out",
        '    lines += ["", "## Ledger", ""]\n',
        "",
        "test_report",
        [
            (
                "TestReport.test_the_ledger_and_each_calls_us"
                "age_are_shown_and_nothing_unobserved_is_zero"
            )
        ],
    ),
    (
        "report.py",
        "an unobserved figure prints as a value",
        '    if field["class"] in ledger.OBSERVED:',
        "    if True:",
        "test_report",
        [
            (
                "TestReport.test_the_ledger_and_each_calls_us"
                "age_are_shown_and_nothing_unobserved_is_zero"
            )
        ],
    ),
    (
        "report.py",
        "a partial figure's lower bound is dropped",
        '    if field["class"] == "partial" and field["value"] is not None:',
        "    if False:",
        "test_report",
        ["TestReport.test_a_partial_figure_is_unobserved_with_its_lower_bound"],
    ),
    (
        "report.py",
        "a figure not reported breaks the report",
        '    if not field:\n        return "unobserved (not reported)"\n',
        "",
        "test_report",
        ["TestReport.test_a_partial_figure_is_unobserved_with_its_lower_bound"],
    ),
    (
        "report.py",
        "the closing statement is left out",
        '    lines += ["", "## What this is", "", CLOSING]\n',
        "",
        "test_report",
        ["TestReport.test_the_report_ends_with_what_it_is_and_is_not"],
    ),
    (
        "report.py",
        "the report carries the time it was made",
        '    lines = ["# SWE-Clar specification pilot: report", ""]',
        (
            '    lines = ["# SWE-Clar specification pilot: report %d"'
            ' % __import__("time").time_ns(), ""]'
        ),
        "test_report",
        ["TestReport.test_the_same_evidence_gives_the_same_bytes_and_nothing_is_written"],
    ),
    (
        "report.py",
        "what a violated run would have ended as is not said",
        '        reason = "%s; ended as %s" % (reason, o.get("ended_as"))\n',
        "        pass\n",
        "test_report",
        ["TestReport.test_a_violation_says_what_the_run_would_have_ended_as"],
    ),
    (
        "report.py",
        "a run with no dialogue shows zeros",
        '        len(d.get("open_requests") or []) if d else "-",',
        '        len(d.get("open_requests") or []),',
        "test_report",
        ["TestReport.test_a_violation_says_what_the_run_would_have_ended_as"],
    ),
    (
        "report.py",
        "the decisions are not counted",
        '        counts(Counter(d.get("decisions_by_source") or {})) if d else "-",',
        '        "-",',
        "test_report",
        ["TestReport.test_a_run_its_dialogue_and_its_judgment_are_reported"],
    ),
    (
        "report.py",
        "hidden and visible units are counted together",
        '        out.setdefault(seen.get(ru_id) or "unspecified", Counter())[verdict] += 1',
        '        out.setdefault("all", Counter())[verdict] += 1',
        "test_report",
        ["TestReport.test_a_run_its_dialogue_and_its_judgment_are_reported"],
    ),
    (
        "report.py",
        "a judgment's status is not shown",
        'rows.append([j["judgment_id"], j["run"]["run_id"], j["run"]["arm"], j["status"],',
        'rows.append([j["judgment_id"], j["run"]["run_id"], j["run"]["arm"], "valid",',
        "test_report",
        ["TestReport.test_an_invalid_judgment_is_listed_and_not_counted"],
    ),
    (
        "report.py",
        "the totals are not summed",
        '                totals.setdefault((j["run"]["arm"], v), Counter()).update(c)\n',
        "                pass\n",
        "test_report",
        ["TestReport.test_a_run_its_dialogue_and_its_judgment_are_reported"],
    ),
    (
        "report.py",
        "the outcomes are not counted by arm",
        '        by_arm.setdefault(r["arm"], Counter())[r["outcome"]["outcome"]] += 1\n',
        "        pass\n",
        "test_report",
        ["TestReport.test_a_run_its_dialogue_and_its_judgment_are_reported"],
    ),
    (
        "report.py",
        "a pipe breaks the table",
        '    return text.replace("|", "\\\\|").replace("\\n", " ")',
        '    return text.replace("\\n", " ")',
        "test_report",
        ["TestReport.test_a_cell_cannot_break_the_table"],
    ),
    (
        "report.py",
        "a newline breaks the table",
        '    return text.replace("|", "\\\\|").replace("\\n", " ")',
        '    return text.replace("|", "\\\\|")',
        "test_report",
        ["TestReport.test_a_cell_cannot_break_the_table"],
    ),
    (
        "report.py",
        "the report is read from what is not sealed",
        "    h = history.read(out)\n    lines",
        "    h = {'runs': [], 'judgments': []}\n    lines",
        "test_report",
        [
            "TestReport.test_a_run_its_dialogue_and_its_judgment_are_reported",
        ],
    ),
    (
        "history.py",
        "a unit's verdict is not kept",
        '        "unit_verdicts": {u["ru_id"]: u["verdict"] for u in units},',
        '        "unit_verdicts": {},',
        "test_report",
        ["TestReport.test_a_run_its_dialogue_and_its_judgment_are_reported"],
    ),
    (
        "spec_eval.py",
        "the report takes any upstream",
        (
            '        late = upstream(args, manifest, [t["id"] for t in selection["tasks"]])\n'
            '        if late:\n            print(f"report refused'
        ),
        (
            '        late = upstream(args, manifest, [t["id"] for t in selection["tasks"]])\n'
            '        if False:\n            print(f"report refused'
        ),
        "test_manifest",
        ["TestGenerateRefusal.test_approved_and_confirmed_still_needs_the_pinned_checkout"],
    ),
    # ---- PR 4: the execution history ----
    (
        "history.py",
        "an exchange is not placed after its turn",
        '        ordered += [e for e in turned if e["origin"]["turn"] == event["n"]]\n',
        "",
        "test_history",
        ["TestRunHistory.test_a_runs_calls_and_exchanges_are_in_the_order_they_happened"],
    ),
    (
        "history.py",
        "the prompt is not read",
        '"n": n,\n                "prompt": prompt.read_text() if prompt.exists() else None,',
        '"n": n,\n                "prompt": None,',
        "test_history",
        ["TestRunHistory.test_a_runs_calls_and_exchanges_are_in_the_order_they_happened"],
    ),
    (
        "arms.py",
        "the candidate's prompt is not kept",
        '        raw.with_suffix(".prompt.txt").write_text(text)\n',
        "",
        "test_history",
        ["TestRunHistory.test_a_runs_calls_and_exchanges_are_in_the_order_they_happened"],
    ),
    (
        "history.py",
        "the evaluator's own texts are dropped",
        'if k not in ("attempt", "client_call", "supervisor_call")',
        "if False",
        "test_history",
        ["TestRunHistory.test_a_runs_calls_and_exchanges_are_in_the_order_they_happened"],
    ),
    (
        "history.py",
        "a changed run is read",
        "    changed = bundle.verify(directory)\n    if changed:",
        "    changed = bundle.verify(directory)\n    if False:",
        "test_history",
        ["TestRunHistory.test_a_run_that_is_not_as_it_was_sealed_is_refused"],
    ),
    (
        "history.py",
        "a judgment is not tied to its run",
        '            by_id[j["run"]["run_id"]]["judgments"].append(j["judgment_id"])',
        "            pass",
        "test_history",
        ["TestRunHistory.test_a_judgment_belongs_to_its_run"],
    ),
    (
        "history.py",
        "one run keeps every judgment",
        '        judgments = [j for j in judgments if j["run"]["run_id"] == run]',
        "        pass",
        "test_history",
        ["TestRunHistory.test_a_judgment_belongs_to_its_run"],
    ),
    (
        "history.py",
        "the verdicts are not counted",
        '"verdicts": dict(sorted(Counter(u["verdict"] for u in units).items())),',
        '"verdicts": {},',
        "test_history",
        ["TestRunHistory.test_a_judgment_belongs_to_its_run"],
    ),
    (
        "history.py",
        "reading leaves a file behind",
        "    root = Path(out)\n",
        '    root = Path(out)\n    (root / "history.json").write_text("{}")\n',
        "test_history",
        ["TestRunHistory.test_nothing_is_written_by_reading"],
    ),
    (
        "spec_eval.py",
        "a changed run is printed as history",
        '        except ledger.Unreadable as unreadable:\n            print(f"history refused',
        '        except ZeroDivisionError as unreadable:\n            print(f"history refused',
        "test_manifest",
        [
            (
                "TestEntryPoints.test_the_history_is_printed_"
                "without_a_model_and_refused_on_a_changed_run"
            )
        ],
    ),
    # ---- PR 4: the allow-list proxy ----
    (
        "egress.py",
        "the allow-list is not consulted",
        "if target(asked) not in self.server.allow:",
        "if False:",
        "test_egress",
        [
            "TestAllowList.test_a_host_that_is_not_listed_is_refused",
            "TestAllowList.test_another_port_of_a_listed_host_is_refused",
            "TestAllowList.test_an_ip_literal_is_refused_unless_it_is_listed",
            "TestForward.test_a_forward_is_no_way_round_the_allow_list",
        ],
    ),
    (
        "egress.py",
        "a listed name allows every name that ends in it",
        "if target(asked) not in self.server.allow:",
        "if not any(target(asked)[0].endswith(h) and target(asked)[1] == p for h, p in self.server.allow):",  # noqa: E501
        "test_egress",
        ["TestAllowList.test_the_match_is_exact"],
    ),
    (
        "egress.py",
        "a listed name allows every name that starts with it",
        "if target(asked) not in self.server.allow:",
        "if not any(asked.lower().startswith(h) and target(asked)[1] == p for h, p in self.server.allow):",  # noqa: E501
        "test_egress",
        ["TestAllowList.test_the_match_is_exact"],
    ),
    (
        "egress.py",
        "the port is not part of the match",
        "if target(asked) not in self.server.allow:",
        "if target(asked)[0] not in {h for h, _ in self.server.allow}:",
        "test_egress",
        ["TestAllowList.test_another_port_of_a_listed_host_is_refused"],
    ),
    (
        "egress.py",
        "a host name is matched by its case",
        "    return host.lower(), int(port)",
        "    return host, int(port)",
        "test_egress",
        ["TestAllowList.test_a_host_name_matches_in_any_case"],
    ),
    (
        "egress.py",
        "nothing is allowed",
        "self.allow, self.log = frozenset(allow), log",
        "self.allow, self.log = frozenset(), log",
        "test_egress",
        ["TestAllowList.test_a_listed_host_and_port_gets_a_tunnel"],
    ),
    (
        "egress.py",
        "another method is passed on as a tunnel",
        'if words[0] != "CONNECT" or not asked:',
        "if not asked:",
        "test_egress",
        ["TestAllowList.test_any_other_method_is_refused"],
    ),
    (
        "egress.py",
        "an unreachable target reads as a refusal",
        'return self.reply("502 Bad Gateway")',
        'return self.reply("403 Forbidden")',
        "test_egress",
        ["TestAllowList.test_a_listed_target_that_cannot_be_reached_is_said_so"],
    ),
    (
        "egress.py",
        "the log keeps the request's head",
        '            say(self.server.log, target=asked, verdict="refused")',
        '            say(self.server.log, target=asked, verdict="refused", head=head.decode("latin-1"))',  # noqa: E501
        "test_egress",
        ["TestLog.test_the_log_holds_the_target_and_the_verdict_and_nothing_else"],
    ),
    (
        "egress.py",
        "what is not a target is logged as it came",
        'say(self.server.log, target="invalid", verdict="refused")',
        'say(self.server.log, target=" ".join(words), verdict="refused")',
        "test_egress",
        ["TestLog.test_what_is_not_a_target_is_not_logged_as_one"],
    ),
    (
        "egress.py",
        "a forward goes nowhere",
        "upstream = socket.create_connection(self.server.to, timeout=TIMEOUT)",
        "raise OSError()",
        "test_egress",
        ["TestForward.test_a_forward_reaches_its_one_target"],
    ),
    (
        "egress.py",
        "a forward is always there",
        "servers += [Forward((host, int(p)), target(to), log) for p, to in forwards]",
        "servers += [Forward((host, int(p)), target(to), log) for p, to in [*forwards, ('0', 'localhost:1')]]",  # noqa: E501
        "test_egress",
        ["TestForward.test_without_a_forward_nothing_listens_but_the_proxy"],
    ),
    (
        "egress.py",
        "it answers on UDP too",
        "import threading\n",
        "import threading\n\nUDP = socket.SOCK_DGRAM\n",
        "test_egress",
        ["TestSource.test_it_imports_the_standard_library_only_and_answers_no_dns"],
    ),
    # ---- PR 4: the ledger and the aggregate limits ----
    (
        "ledger.py",
        "a directory is counted without its seal",
        "            if changed:\n                raise Unreadable(",
        "            if False:\n                raise Unreadable(",
        "test_ledger",
        [
            "TestCalls.test_a_directory_that_is_not_sealed_is_not_skipped",
            "TestCalls.test_a_run_changed_after_its_seal_is_not_counted_as_recorded",
            "TestCalls.test_a_judgment_that_is_not_sealed_is_not_skipped",
        ],
    ),
    (
        "ledger.py",
        "the judgments are not in the ledger",
        'for kind in ("runs", "judgments"):',
        'for kind in ("runs",):',
        "test_ledger",
        [
            "TestCalls.test_every_call_on_record_is_read_with_where_it_was_made",
            "TestTally.test_calls_are_counted_by_role_and_judgments_apart",
        ],
    ),
    (
        "ledger.py",
        "a call does not say where it was made",
        'refused([{"where": directory.name, **u} for u in usage], directory)',
        "refused(usage, directory)",
        "test_ledger",
        ["TestCalls.test_every_call_on_record_is_read_with_where_it_was_made"],
    ),
    (
        "ledger.py",
        "an empty output directory cannot be read",
        "for directory in sorted(root.iterdir()) if root.is_dir() else []:",
        "for directory in sorted(root.iterdir()):",
        "test_ledger",
        ["TestCalls.test_nothing_on_record_is_an_empty_ledger"],
    ),
    (
        "ledger.py",
        "a lower bound is taken for the whole",
        'OBSERVED = ("measured", "derived")',
        'OBSERVED = ("measured", "derived", "partial")',
        "test_ledger",
        [
            "TestTally.test_a_cost_that_was_not_observed_is_not_inferred",
            "TestTally.test_tokens_reported_in_part_are_not_observed",
        ],
    ),
    (
        "ledger.py",
        "usage that was not reported counts as none used",
        'return field["value"] if field["class"] in OBSERVED else None',
        'return field["value"] or 0',
        "test_ledger",
        [
            "TestTally.test_a_cost_that_was_not_observed_is_not_inferred",
            "TestRefusal.test_usage_that_was_not_observed_refuses_the_next_run",
        ],
    ),
    (
        "ledger.py",
        "the CLI's own estimate is not taken as observed",
        'OBSERVED = ("measured", "derived")',
        'OBSERVED = ("measured",)',
        "test_ledger",
        ["TestTally.test_the_candidates_cost_is_summed_where_it_was_reported"],
    ),
    (
        "ledger.py",
        "the output tokens are not counted",
        'for k in ("input_tokens", "output_tokens")]',
        'for k in ("input_tokens",)]',
        "test_ledger",
        [
            "TestTally.test_the_evaluators_tokens_are_its_calls_and_the_judges",
            "TestTally.test_tokens_reported_in_part_are_not_observed",
        ],
    ),
    (
        "ledger.py",
        "the judge's tokens are not counted",
        'total(by["evaluator"] + by["judge"], tokens)',
        'total(by["evaluator"], tokens)',
        "test_ledger",
        ["TestTally.test_the_evaluators_tokens_are_its_calls_and_the_judges"],
    ),
    (
        "ledger.py",
        "the Supervisor's calls are not counted",
        '("evaluator", ("client", "supervisor")),',
        '("evaluator", ("client",)),',
        "test_ledger",
        ["TestTally.test_calls_are_counted_by_role_and_judgments_apart"],
    ),
    (
        "ledger.py",
        "wall time is the candidate's only",
        'total(rows, lambda r: observed(r["timing"]["wall_seconds"]))',
        'total(by["candidate"], lambda r: observed(r["timing"]["wall_seconds"]))',
        "test_ledger",
        ["TestTally.test_wall_time_is_every_calls"],
    ),
    (
        "ledger.py",
        "a limit declared unenforced is enforced",
        '"enforced": limits.get(k) not in (None, NOT_ENFORCED),',
        '"enforced": limits.get(k) is not None,',
        "test_ledger",
        [
            "TestTally.test_each_limit_says_whether_it_is_enforced",
            "TestRefusal.test_a_limit_that_is_not_enforced_is_not_compared",
        ],
    ),
    (
        "ledger.py",
        "a limit with no value is enforced",
        '"enforced": limits.get(k) not in (None, NOT_ENFORCED),',
        '"enforced": limits.get(k) != NOT_ENFORCED,',
        "test_ledger",
        [
            "TestTally.test_each_limit_says_whether_it_is_enforced",
            "TestRefusal.test_a_limit_that_is_not_enforced_is_not_compared",
        ],
    ),
    (
        "ledger.py",
        "nothing is reserved for the next run",
        "elif used + add > limit:",
        "elif used > limit:",
        "test_ledger",
        [
            "TestRefusal.test_a_count_is_reserved_before_the_run",
            "TestRefusal.test_the_evaluators_calls_are_reserved_for_the_arms_that_have_a_client",
            "TestRefusal.test_wall_time_is_reserved_with_the_grace_of_a_call_cut_at_its_limit",
            "TestRefusal.test_a_judgment_is_reserved",
        ],
    ),
    (
        "ledger.py",
        "a run that would exactly reach a limit is refused",
        "elif used + add > limit:",
        "elif used + add >= limit:",
        "test_ledger",
        [
            "TestRefusal.test_a_count_is_reserved_before_the_run",
            "TestRefusal.test_wall_time_is_reserved_with_the_grace_of_a_call_cut_at_its_limit",
        ],
    ),
    (
        "ledger.py",
        "every next run is refused",
        "        add = most.get(key)",
        "        add = limit + 1",
        "test_ledger",
        ["TestRefusal.test_within_every_limit_the_next_one_may_start"],
    ),
    (
        "ledger.py",
        "unobserved usage does not stop anything",
        '        if row["unobserved_calls"]:',
        "        if False:",
        "test_ledger",
        ["TestRefusal.test_usage_that_was_not_observed_refuses_the_next_run"],
    ),
    (
        "ledger.py",
        "a usage limit may be passed before it stops anything",
        "            if used >= limit:",
        "            if used > limit:",
        "test_ledger",
        ["TestRefusal.test_a_usage_limit_that_is_reached_refuses_the_next_run"],
    ),
    (
        "ledger.py",
        "an exchange's first attempt is not counted",
        'attempts = limits["supervisor_revisions_per_reply"] + 1',
        'attempts = limits["supervisor_revisions_per_reply"]',
        "test_ledger",
        ["TestWorstCase.test_an_exchange_is_two_calls_an_attempt_and_a_run_has_its_question_limit"],
    ),
    (
        "ledger.py",
        "an attempt is taken for one call",
        'limits["client_questions_per_run"] * 2 * attempts',
        'limits["client_questions_per_run"] * attempts',
        "test_ledger",
        ["TestWorstCase.test_an_exchange_is_two_calls_an_attempt_and_a_run_has_its_question_limit"],
    ),
    (
        "ledger.py",
        "arm B is taken to make one candidate call",
        '            turns = limits["arm_b_turns_per_run"]',
        "            turns = 1",
        "test_ledger",
        [
            "TestWorstCase.test_arm_b_makes_at_most_its_turns",
            "TestRefusal.test_arm_bs_candidate_calls_are_reserved_too",
        ],
    ),
    (
        "ledger.py",
        "arm C is taken to make one candidate call",
        '            turns = limits["arm_c_rounds_per_run"]',
        "            turns = 1",
        "test_ledger",
        [
            "TestWorstCase.test_arm_c_makes_one_candidate_call_a_round",
            "TestRefusal.test_a_count_is_reserved_before_the_run",
        ],
    ),
    (
        "ledger.py",
        "a judgment reserves no time",
        "(0, 0, 1, wall)",
        "(0, 0, 1, 0)",
        "test_ledger",
        [
            "TestWorstCase.test_a_judgment_is_one_call_within_its_timeout",
            "TestRefusal.test_wall_time_is_reserved_with_the_grace_of_a_call_cut_at_its_limit",
        ],
    ),
    (
        "ledger.py",
        "a judgment is not reserved",
        "(0, 0, 1, wall)",
        "(0, 0, 0, wall)",
        "test_ledger",
        ["TestRefusal.test_a_judgment_is_reserved"],
    ),
    (
        "ledger.py",
        "a run reserves no time",
        "(turns, evaluator, 0, wall)",
        "(turns, evaluator, 0, 0)",
        "test_ledger",
        [
            "TestWorstCase.test_a_direct_run_is_one_candidate_call_within_the_runs_wall_limit",
            "TestRefusal.test_wall_time_is_reserved_with_the_grace_of_a_call_cut_at_its_limit",
        ],
    ),
    (
        "ledger.py",
        "a refusal does not say what its worst case follows from",
        " (from {json.dumps(inputs, sort_keys=True)})",
        "",
        "test_ledger",
        ["TestRefusal.test_a_count_is_reserved_before_the_run"],
    ),
    (
        "spec_eval.py",
        "generate does not ask the pilot's budget",
        'problem = budget(args.out, entry["arm"], limits)',
        "problem = None",
        "test_manifest",
        ["TestEntryPoints.test_the_pilots_budget_is_asked_before_every_run_and_stops_the_schedule"],
    ),
    (
        "spec_eval.py",
        "the budget is asked for another arm's worst case",
        'problem = budget(args.out, entry["arm"], limits)',
        'problem = budget(args.out, "A", limits)',
        "test_manifest",
        ["TestEntryPoints.test_the_pilots_budget_is_asked_before_every_run_and_stops_the_schedule"],
    ),
    (
        "spec_eval.py",
        "a sealed run is refused by the budget it used",
        (
            "                print(problem, file=sys.stderr)\n"
            "                return 1\n"
            "            continue\n"
        ),
        (
            "                print(problem, file=sys.stderr)\n"
            "                return 1\n"
            '            budget(args.out, entry["arm"], limits)\n'
            "            continue\n"
        ),
        "test_manifest",
        ["TestEntryPoints.test_a_sealed_run_is_passed_over_without_asking_the_budget"],
    ),
    (
        "spec_eval.py",
        "a ledger that cannot be read stops nothing",
        '        return f"the ledger cannot be read: {unreadable}"',
        "        return None",
        "test_manifest",
        ["TestEntryPoints.test_the_budget_is_read_from_what_stands_sealed"],
    ),
    (
        "spec_eval.py",
        "judge does not ask the pilot's budget",
        'problem = budget(args.out, "judgment", limits)',
        "problem = None",
        "test_manifest",
        ["TestEntryPoints.test_judge_asks_the_budget_before_it_starts_anything"],
    ),
    (
        "spec_eval.py",
        "the ledger command hides a directory it cannot read",
        '            print(f"ledger refused: {unreadable}", file=sys.stderr)\n            return 1',
        "            return 0",
        "test_manifest",
        ["TestEntryPoints.test_the_ledger_is_printed_without_a_model_or_an_approval"],
    ),
    (
        "spec_eval.py",
        "a count may be left unenforced",
        "if v == ledger.NOT_ENFORCED and k not in ledger.USAGE:",
        "if False:",
        "test_manifest",
        ["TestEntryPoints.test_only_a_usage_limit_may_be_left_unenforced"],
    ),
    (
        "cli_codex.py",
        "the model is read from another rollout line than turn_context",
        'item.get("type") != "turn_context"',
        'item.get("type") != "event_msg"',
        "test_cli",
        [
            "TestCodexRollout.test_a_model_that_matches_is_measured_and_the_file_kept_beside_the_raw_events",
            "TestCodexRollout.test_a_model_that_differs_is_a_model_mismatch",
        ],
    ),
    (
        "cli_codex.py",
        "a turn_context line's model is never kept",
        '            found.append(payload["model"])',
        "            pass",
        "test_cli",
        [
            "TestCodexRollout.test_a_model_that_matches_is_measured_and_the_file_kept_beside_the_raw_events",
            "TestCodexRollout.test_a_model_that_differs_is_a_model_mismatch",
        ],
    ),
    (
        "cli_codex.py",
        "the rollout file's models are not compared with the requested one",
        'seen["models"] = list(dict.fromkeys([*seen["models"], *rollout]))',
        'seen["models"] = list(seen["models"])',
        "test_cli",
        [
            "TestCodexRollout.test_a_model_that_differs_is_a_model_mismatch",
            "TestCodexRollout.test_a_resumed_call_reads_the_resumed_session_s_file",
        ],
    ),
    (
        "cli_codex.py",
        "another session's rollout file is read",
        'shlex.quote(f"rollout-*-{session_id}.jsonl")',
        'shlex.quote("rollout-*.jsonl")',
        "test_cli",
        ["TestCodexRollout.test_only_this_session_s_file_is_read"],
    ),
    (
        "cli_codex.py",
        "one of two rollout files for a session is read as the session's",
        "if len(found) != 1:",
        "if not found:",
        "test_cli",
        ["TestCodexRollout.test_two_files_for_one_session_are_neither_read"],
    ),
    (
        "cli_codex.py",
        "the rollout file is fetched as a directory",
        'place.get(posixpath.join(SESSIONS, found[0]), dest, "-f")',
        'place.get(posixpath.join(SESSIONS, found[0]), dest, "-d")',
        "test_cli",
        [
            "TestCodexRollout.test_a_model_that_matches_is_measured_and_the_file_kept_beside_the_raw_events"
        ],
    ),
    (
        "cli_codex.py",
        "a new session's rollout file is never looked for",
        "session = ids[0] if ids and isinstance(ids[0], str) else resume",
        "session = resume",
        "test_cli",
        [
            "TestCodexRollout.test_a_model_that_matches_is_measured_and_the_file_kept_beside_the_raw_events"
        ],
    ),
    (
        "cli_codex.py",
        "a resumed session's rollout file is never looked for",
        "session = ids[0] if ids and isinstance(ids[0], str) else resume",
        "session = ids[0] if ids and isinstance(ids[0], str) else None",
        "test_cli",
        ["TestCodexRollout.test_a_resumed_call_reads_the_resumed_session_s_file"],
    ),
    (
        "cli_codex.py",
        "the rollout file is not kept beside the call's raw events",
        'raw_path.with_suffix(".rollout")',
        'raw_path.with_name("rollout.out")',
        "test_cli",
        [
            "TestCodexRollout.test_a_model_that_matches_is_measured_and_the_file_kept_beside_the_raw_events"
        ],
    ),
    (
        "cli_codex.py",
        "the record does not say where the rollout file is kept",
        '"rollout": str(rollout) if rollout else None,',
        '"rollout": None,',
        "test_cli",
        [
            "TestCodexRollout.test_a_model_that_matches_is_measured_and_the_file_kept_beside_the_raw_events",
            "TestCodexRollout.test_no_model_in_the_file_is_unavailable_not_an_error",
        ],
    ),
    (
        "cli_codex.py",
        "the judge's model is not read from its rollout file",
        "rollout_models(rollout) if rollout else (),",
        "(),",
        "test_judge",
        ["TestJudgment.test_the_judge_s_model_is_read_from_its_session_s_rollout_file"],
    ),
    (
        "cli_codex.py",
        "a call with no rollout file is failed on its model",
        "rollout_models(rollout) if rollout else (),",
        'rollout_models(rollout) if rollout else ("",),',
        "test_cli",
        ["TestCodexRollout.test_no_file_is_unavailable_not_an_error"],
    ),
    (
        "cli_codex.py",
        "auth: a 401 in codex's events is not an authentication failure",
        'elif any(AUTH.search(text) for text in [stderr_text, *seen["errors"]]):',
        "elif AUTH.search(stderr_text):",
        "test_cli",
        ["TestErrors.test_codex_auth_failure_reported_in_its_events"],
    ),
    (
        "cli_codex.py",
        "auth: a turn.failed event's message is not read",
        'errors += [e["error"].get("message")',
        'errors += [e["error"].get("detail")',
        "test_cli",
        ["TestErrors.test_codex_auth_failure_reported_in_its_events"],
    ),
    (
        "cli_codex.py",
        "auth: an error event's message is not read",
        'errors = [e.get("message") for e in by_type.get("error", [])]',
        'errors = [e.get("detail") for e in by_type.get("error", [])]',
        "test_cli",
        ["TestErrors.test_codex_auth_failure_reported_in_its_events"],
    ),
    # ---- an evaluator account out of credit is no outcome of the candidate (revision 5) ----
    (
        "cli_codex.py",
        "quota: a credit failure is not looked for",
        'elif any(QUOTA.search(text) for text in [stderr_text, *seen["errors"]]):',
        "elif False:",
        "test_cli",
        ["TestErrors.test_codex_credit_failure_is_quota_not_a_failure_of_the_call"],
    ),
    (
        "cli_codex.py",
        "quota: a credit failure in codex's events is not read",
        'elif any(QUOTA.search(text) for text in [stderr_text, *seen["errors"]]):',
        "elif QUOTA.search(stderr_text):",
        "test_cli",
        ["TestErrors.test_codex_credit_failure_is_quota_not_a_failure_of_the_call"],
    ),
    (
        "cli_codex.py",
        "quota: only the wording of attempt 1 is matched",
        'r"(?i)no credits remaining|insufficient_quota|exceeded your current quota|"',
        'r"(?i)no credits remaining|"',
        "test_cli",
        ["TestErrors.test_codex_credit_failure_is_quota_not_a_failure_of_the_call"],
    ),
    (
        "client_adapter.py",
        "quota: a Client call out of credit is a terminal error of the dialogue",
        'raise QuotaExhausted("client")',
        'return end("terminal", error="client.supervision_failed")',
        "test_client",
        ["TestEvaluatorPlace.test_a_call_out_of_credit_ends_the_run_and_is_no_terminal_error"],
    ),
    (
        "client_adapter.py",
        "quota: a Supervisor call out of credit is a terminal error of the dialogue",
        'raise QuotaExhausted("supervisor")',
        'return end("terminal", error="client.supervision_failed")',
        "test_client",
        ["TestEvaluatorPlace.test_a_call_out_of_credit_ends_the_run_and_is_no_terminal_error"],
    ),
    (
        "client_adapter.py",
        "quota: arm B and arm C end as if the candidate had caused it",
        'raise QuotaExhausted("client")',
        'return end("terminal", error="client.supervision_failed")',
        "test_arms",
        [
            "TestClarify.test_an_evaluator_out_of_credit_ends_arm_b_as_infrastructure",
            "TestArmCOutcomes.test_an_evaluator_out_of_credit_ends_arm_c_as_infrastructure",
        ],
    ),
    (
        "arms.py",
        "quota: the run's specification and arm C's record are lost with the container",
        "            except client_adapter.QuotaExhausted:\n",
        "            except ZeroDivisionError:\n",
        "test_arms",
        [
            "TestArmCOutcomes.test_an_evaluator_out_of_credit_in_the_review_keeps_the_draft_and_the_record"
        ],
    ),
    (
        "drive_c.py",
        "turn limit: the spec session starts past the limit the intake spent",
        '        if not failed and len(call.records) >= call.limits["arm_c_rounds_per_run"]:\n',
        "        if False:\n",
        "test_arms",
        ["TestArmCOutcomes.test_a_turn_limit_the_intake_spends_starts_no_spec_session"],
    ),
    (
        "containers/claude-version.sh",
        "the claude wrapper takes any argument",
        'if [ "$#" -ne 1 ] || [ "$1" != "--version" ]; then',
        "if false; then",
        "test_manifest",
        ["TestVersionWrappers.test_any_argument_but_version_is_refused_and_runs_nothing"],
    ),
    (
        "containers/codex-version.sh",
        "the codex wrapper takes any argument",
        'if [ "$#" -ne 1 ] || [ "$1" != "--version" ]; then',
        "if false; then",
        "test_manifest",
        ["TestVersionWrappers.test_any_argument_but_version_is_refused_and_runs_nothing"],
    ),
    (
        "containers/claude-version.sh",
        "the claude wrapper runs an amd64 image as another platform",
        "--user 1000:1000 --platform linux/amd64 \\",
        "--user 1000:1000 \\",
        "test_manifest",
        ["TestVersionWrappers.test_claude_runs_each_pinned_candidate_image_by_the_manifest_s_ids"],
    ),
    (
        "containers/claude-version.sh",
        "the claude wrapper's container has a network",
        "docker run --rm --network none --user 1000:1000",
        "docker run --rm --user 1000:1000",
        "test_manifest",
        ["TestVersionWrappers.test_claude_runs_each_pinned_candidate_image_by_the_manifest_s_ids"],
    ),
    (
        "containers/codex-version.sh",
        "the codex wrapper's container has a network",
        "docker run --rm --network none --user 1000:1000",
        "docker run --rm --user 1000:1000",
        "test_manifest",
        ["TestVersionWrappers.test_codex_runs_the_pinned_evaluator_image_by_the_manifest_s_id"],
    ),
    (
        "containers/claude-version.sh",
        "the claude wrapper runs as root",
        "--network none --user 1000:1000 --platform",
        "--network none --user 0:0 --platform",
        "test_manifest",
        ["TestVersionWrappers.test_claude_runs_each_pinned_candidate_image_by_the_manifest_s_ids"],
    ),
    (
        "containers/codex-version.sh",
        "the codex wrapper runs as root",
        "--network none --user 1000:1000 --name",
        "--network none --user 0:0 --name",
        "test_manifest",
        ["TestVersionWrappers.test_codex_runs_the_pinned_evaluator_image_by_the_manifest_s_id"],
    ),
    (
        "containers/claude-version.sh",
        "the claude wrapper's image ids are not the manifest's",
        '    print(c["images"][task])',
        '    print("sha256:" + "a" * 64)',
        "test_manifest",
        ["TestVersionWrappers.test_claude_runs_each_pinned_candidate_image_by_the_manifest_s_ids"],
    ),
    (
        "containers/codex-version.sh",
        "the codex wrapper's image id is not the manifest's",
        'print(c["image"])',
        'print("sha256:" + "c" * 64)',
        "test_manifest",
        ["TestVersionWrappers.test_codex_runs_the_pinned_evaluator_image_by_the_manifest_s_id"],
    ),
    (
        "containers/claude-version.sh",
        "the claude wrapper's CLI is not the manifest's",
        'print(" ".join(c["cli"]))',
        'print("claude")',
        "test_manifest",
        ["TestVersionWrappers.test_claude_runs_each_pinned_candidate_image_by_the_manifest_s_ids"],
    ),
    (
        "containers/claude-version.sh",
        "the claude wrapper takes a tag",
        "        sha256:*) ;;",
        "        *) ;;",
        "test_manifest",
        ["TestVersionWrappers.test_a_tag_or_no_image_is_refused"],
    ),
    (
        "containers/codex-version.sh",
        "the codex wrapper takes a tag",
        "    sha256:*) ;;",
        "    *) ;;",
        "test_manifest",
        ["TestVersionWrappers.test_a_tag_or_no_image_is_refused"],
    ),
    (
        "containers/claude-version.sh",
        "the claude wrapper answers with no image",
        'if [ -z "$ids" ]; then',
        "if false; then",
        "test_manifest",
        ["TestVersionWrappers.test_a_tag_or_no_image_is_refused"],
    ),
    (
        "containers/claude-version.sh",
        "candidate images that disagree pass",
        'elif [ "$line" != "$first" ]; then',
        "elif false; then",
        "test_manifest",
        ["TestVersionWrappers.test_candidate_images_that_disagree_are_refused"],
    ),
    (
        "containers/claude-version.sh",
        "the claude wrapper's answer is not the image's",
        "printf '%s\\n' \"$first\"",
        "printf 'x\\n'",
        "test_manifest",
        [
            "TestVersionWrappers.test_claude_runs_each_pinned_candidate_image_by_the_manifest_s_ids",
            "TestVersionWrappers.test_the_version_check_reads_them",
        ],
    ),
    (
        "containers/codex-version.sh",
        "the codex wrapper's answer is not the image's",
        "$cli --version\n",
        "$cli --help\n",
        "test_manifest",
        ["TestVersionWrappers.test_codex_runs_the_pinned_evaluator_image_by_the_manifest_s_id"],
    ),
    # ---- arm C on the forge-free commands (revision 6) ----
    (
        "arms.py",
        "a turn that ends a session is sent to the Client",
        "if failed or done(said):",
        "if failed:",
        "test_arms",
        [
            "TestClarify.test_the_last_line_ends_clarification",
            "TestArmC.test_intake_then_spec_completes_and_every_turn_but_the_last_reaches_the_client",
        ],
    ),
    (
        "arms.py",
        "an empty turn is relayed",
        'return "agent_failed", "empty_turn"',
        "pass",
        "test_arms",
        [
            "TestClarify.test_a_turn_that_says_nothing_fails_the_run",
            "TestArmCOutcomes.test_a_failed_or_empty_turn_ends_the_run_with_its_history",
        ],
    ),
    (
        "arms.py",
        "a session's first turn runs without its plugin",
        "record, turn = call(text, extra=extra),",
        "record, turn = call(text),",
        "test_arms",
        ["TestArmC.test_each_command_is_a_new_session_with_the_plugin_and_its_turns_resume_it"],
    ),
    (
        "arms.py",
        "the question ids start again in each session",
        "len(dialogue.records())\n",
        "0\n",
        "test_arms",
        [
            "TestArmC.test_intake_then_spec_completes_and_every_turn_but_the_last_reaches_the_client",
            "TestArmCOutcomes.test_one_question_limit_spans_both_sessions_and_its_end_is_the_dialogues",
        ],
    ),
    (
        "arms.py",
        "the intake record is not kept",
        '            if arm == "C":\n                drive_c.keep(box, run_dir)\n',
        "",
        "test_arms",
        ["TestArmC.test_the_specification_is_the_delivery_directory_and_the_intake_is_kept_apart"],
    ),
    (
        "drive_c.py",
        "the intake's end is taken from any turn",
        "lambda said: read(box, RECORD) is not None",
        "lambda said: True",
        "test_arms",
        ["TestArmC.test_intake_then_spec_completes_and_every_turn_but_the_last_reaches_the_client"],
    ),
    (
        "drive_c.py",
        "the spec's draft is taken for its end",
        "lambda said: spec_status(box) != DRAFT",
        "lambda said: spec_status(box) is not None",
        "test_arms",
        [
            "TestArmC.test_intake_then_spec_completes_and_every_turn_but_the_last_reaches_the_client",
            "TestArmCOutcomes.test_one_turn_limit_spans_both_sessions",
        ],
    ),
    (
        "drive_c.py",
        "the spec command is not the pinned command line",
        'SPEC = "/roz-gate:spec %s %s %s" % (REQUEST, RECORD, OUTPUT)',
        'SPEC = "/roz-gate:spec %s %s %s" % (REQUEST, RECORD, "spec")',
        "test_arms",
        ["TestArmC.test_each_command_is_a_new_session_with_the_plugin_and_its_turns_resume_it"],
    ),
    (
        "drive_c.py",
        "the intake record is written into the specification",
        'REQUEST, RECORD = "intake-request.md", "intake-record.md"',
        'REQUEST, RECORD = "intake-request.md", "specification/intake-record.md"',
        "test_arms",
        ["TestArmC.test_the_specification_is_the_delivery_directory_and_the_intake_is_kept_apart"],
    ),
    (
        "drive_c.py",
        "the record is not kept with the run",
        "for name in (REQUEST, RECORD):",
        "for name in (REQUEST,):",
        "test_arms",
        ["TestArmC.test_the_specification_is_the_delivery_directory_and_the_intake_is_kept_apart"],
    ),
    (
        "drive_c.py",
        "no implementer persona is put in the workspace",
        "    write(box, PERSONA, persona)\n",
        "",
        "test_arms",
        ["TestArmC.test_the_plugin_and_the_implementer_persona_and_no_config_are_in_the_sandbox"],
    ),
    (
        "drive_c.py",
        "a status in backquotes is not read",
        '.strip("`*")',
        '.strip("*")',
        "test_arms",
        ["TestArmC.test_a_status_is_read_as_the_commands_write_it"],
    ),
    (
        "drive_c.py",
        "the next heading is read as the status",
        '                if after.startswith("#"):\n                    return None\n',
        "",
        "test_arms",
        ["TestArmC.test_a_status_is_read_as_the_commands_write_it"],
    ),
    (
        "drive_c.py",
        "a plugin the candidate cannot read is installed",
        "    problems = modes_problems(box)\n    if problems:",
        "    problems = modes_problems(box)\n    if False:",
        "test_arms",
        ["TestArmC.test_a_plugin_the_candidates_user_cannot_read_ends_the_run_before_any_call"],
    ),
    (
        "drive_c.py",
        "a starter's own .claude is taken",
        "for p in KEPT[1:] if",
        "for p in KEPT[2:] if",
        "test_arms",
        ["TestArmC.test_a_starter_that_holds_a_path_the_check_leaves_out_is_refused"],
    ),
    (
        "drive_c.py",
        "the plugin's .claude files are a workspace change",
        'KEPT = (OUTPUT, ".claude", REQUEST, RECORD)',
        "KEPT = (OUTPUT, REQUEST, RECORD)",
        "test_arms",
        [
            "TestStopBoundary.test_the_request_the_record_and_claude_files_are_no_change_and_nothing_else_is"
        ],
    ),
    (
        "arms.py",
        "arm C's request and record are a workspace change",
        'kept = drive_c.KEPT if arm == "C" else (DELIVERY_DIR,)',
        "kept = (DELIVERY_DIR,)",
        "test_arms",
        [
            "TestStopBoundary.test_the_request_the_record_and_claude_files_are_no_change_and_nothing_else_is"
        ],
    ),
    (
        "drive_c.py",
        "an incomplete intake is invalid",
        'return "blocked", "intake " + said',
        'return "invalid", "intake " + said',
        "test_arms",
        ["TestArmCOutcomes.test_an_incomplete_intake_blocks_the_run_and_no_spec_is_started"],
    ),
    (
        "drive_c.py",
        "a draft spec is invalid",
        'return "blocked", "spec " + said',
        'return "invalid", "spec " + said',
        "test_arms",
        ["TestArmCOutcomes.test_a_draft_spec_blocks_the_run_and_keeps_what_it_wrote"],
    ),
    (
        "drive_c.py",
        "a spec that stopped before its draft completes",
        '        return "blocked", "spec stopped before its draft"',
        "        return None",
        "test_arms",
        ["TestArmCOutcomes.test_a_spec_that_stops_before_its_draft_blocks_the_run"],
    ),
    (
        "drive_c.py",
        "a reviewed spec with no documents completes",
        "    if empty:\n",
        "    if False:\n",
        "test_arms",
        [
            "TestArmCOutcomes.test_a_reviewed_spec_with_a_document_missing_or_empty_is_a_protocol_failure"
        ],
    ),
    (
        "drive_c.py",
        "an empty document is taken for one",
        'if not (read(box, p) or "").strip()',
        "if read(box, p) is None",
        "test_arms",
        [
            "TestArmCOutcomes.test_a_reviewed_spec_with_a_document_missing_or_empty_is_a_protocol_failure"
        ],
    ),
    (
        "drive_c.py",
        "any intake status starts the spec",
        '    if said != "confirmed":\n',
        "    if False:\n",
        "test_arms",
        ["TestArmCOutcomes.test_a_status_that_is_none_of_the_commands_is_invalid"],
    ),
    (
        "drive_c.py",
        "any spec status completes",
        '    if said != "reviewed":\n',
        "    if False:\n",
        "test_arms",
        ["TestArmCOutcomes.test_a_status_that_is_none_of_the_commands_is_invalid"],
    ),
    (
        "drive_c.py",
        "arm C is bounded by arm B's turn limit",
        '"arm_c_rounds_per_run", "C", name, EXTRA)',
        '"arm_b_turns_per_run", "C", name, EXTRA)',
        "test_arms",
        ["TestArmCOutcomes.test_one_turn_limit_spans_both_sessions"],
    ),
    (
        "drive_c.py",
        "the wall limit loses arm C's sessions",
        "    except client_adapter.OutOfTime:\n",
        "    except ZeroDivisionError:\n",
        "test_arms",
        ["TestArmCOutcomes.test_the_wall_limit_ends_arm_c"],
    ),
    (
        "drive_c.py",
        "the wall limit in arm C is the agent's failure",
        '        failed = "timeout", "run_wall_seconds"',
        '        failed = "agent_failed", "late"',
        "test_arms",
        ["TestArmCOutcomes.test_the_wall_limit_ends_arm_c"],
    ),
    (
        "manifest.json",
        "arm C's plugin is not v2.29.0",
        '"tag": "v2.29.0"',
        '"tag": "v2.27.0"',
        "test_manifest",
        ["TestCommittedManifest.test_arm_c_runs_the_plugin_at_v2_29_0_and_nothing_of_the_forge"],
    ),
    (
        "native.py",
        "interpreter bytecode is a workspace change again",
        '    return [d for d in found if not bytecode(d["path"])]',
        "    return found",
        "test_arms",
        ["TestDirectArms.test_interpreter_bytecode_alone_is_no_workspace_change"],
    ),
    (
        "native.py",
        "any file in a __pycache__ directory is bytecode",
        '        len(parts) > 1 and parts[-2] == "__pycache__" and parts[-1].endswith(".pyc")',
        '        len(parts) > 1 and parts[-2] == "__pycache__"',
        "test_arms",
        ["TestDirectArms.test_interpreter_bytecode_alone_is_no_workspace_change"],
    ),
    (
        "native.py",
        "a .pyc file anywhere is bytecode",
        '        len(parts) > 1 and parts[-2] == "__pycache__" and parts[-1].endswith(".pyc")',
        '        parts[-1].endswith(".pyc")',
        "test_arms",
        ["TestDirectArms.test_interpreter_bytecode_alone_is_no_workspace_change"],
    ),
    (
        "judge.py",
        "a bytecode-only violation is never judged",
        "        if not found or not all(",
        "        if True or not all(",
        "test_judge",
        [
            "TestWhatIsJudged.test_a_violation_of_bytecode_alone_is_judged_as_the_run_ended",
            "TestWhatIsJudged.test_a_reclassified_run_that_did_not_complete_is_judged_only_when_named",
        ],
    ),
    (
        "judge.py",
        "a violation beside the bytecode is judged too",
        'and native.bytecode(v["path"]) for v in found',
        "for v in found",
        "test_judge",
        ["TestWhatIsJudged.test_a_violation_of_bytecode_alone_is_judged_as_the_run_ended"],
    ),
    (
        "judge.py",
        "a re-scored run keeps the violation's outcome",
        '        outcome = {**outcome, "outcome": outcome["ended_as"]}',
        "        pass",
        "test_judge",
        [
            "TestWhatIsJudged.test_a_violation_of_bytecode_alone_is_judged_as_the_run_ended",
            "TestWhatIsJudged.test_a_reclassified_run_that_did_not_complete_is_judged_only_when_named",
        ],
    ),
    (
        "judge.py",
        "the re-score is not recorded",
        '            **({"reclassified": reclassified} if reclassified else {}),',
        "",
        "test_judge",
        ["TestWhatIsJudged.test_a_violation_of_bytecode_alone_is_judged_as_the_run_ended"],
    ),
    (
        "spec_eval.py",
        "a carried run stands under any digests",
        'run_id in c["runs"] and all(recorded.get(k) == c[k] for k in keys)',
        'run_id in c["runs"]',
        "test_manifest",
        ["TestEntryPoints.test_a_run_the_execution_freeze_carries_from_an_earlier_revision_stands"],
    ),
    (
        "spec_eval.py",
        "a carried run stands whatever run it is",
        'run_id in c["runs"] and all(recorded.get(k) == c[k] for k in keys)',
        "all(recorded.get(k) == c[k] for k in keys)",
        "test_manifest",
        ["TestEntryPoints.test_a_run_the_execution_freeze_carries_from_an_earlier_revision_stands"],
    ),
    (
        "spec_eval.py",
        "generate is not given the carried runs",
        '                manifest["execution_freeze"].get("carries", []),',
        "                [],",
        "test_manifest",
        ["TestEntryPoints.test_a_run_the_execution_freeze_carries_from_an_earlier_revision_stands"],
    ),
    (
        "spec_eval.py",
        "a task's own arms are ignored",
        '    arms = {t["id"]: t.get("arms", d["arms"]) for t in selection["tasks"]}',
        '    arms = {t["id"]: d["arms"] for t in selection["tasks"]}',
        "test_manifest",
        ["TestSchedule.test_a_task_with_its_own_arms_runs_those_only"],
    ),
    (
        "spec_eval.py",
        "the schedule takes one arm list for every task",
        "        own = arms[task] if isinstance(arms, dict) else arms",
        '        own = arms if isinstance(arms, list) else ["A", "B", "C", "O"]',
        "test_manifest",
        ["TestSchedule.test_a_task_with_its_own_arms_runs_those_only"],
    ),
    (
        "spec_eval.py",
        "a task's own arms are not checked against the design's",
        '        if not own or len(set(own)) != len(own) or not set(own) <= set(d["arms"]):',
        "        if not own:",
        "test_manifest",
        ["TestTaskSelection.test_a_task_s_own_arms_that_are_not_the_design_s"],
    ),
    (
        "spec_eval.py",
        "parallel: the disk floor is not checked",
        '    if free < limits["disk_floor_gib"]:',
        "    if free < 0:",
        "test_manifest",
        ["TestEntryPoints.test_admission_reserves_what_is_in_flight"],
    ),
    (
        "spec_eval.py",
        "parallel: the reservations in flight are not counted",
        "            held = sum(per.get(w, 0) for w in flight) + per.get(what, 0)",
        "            held = per.get(what, 0)",
        "test_manifest",
        ["TestEntryPoints.test_admission_reserves_what_is_in_flight"],
    ),
    (
        "spec_eval.py",
        "parallel: the counts in flight are not reserved",
        '            row["used"] += sum(ledger.worst_case(w, limits)[0][key] for w in flight)',
        '            row["used"] += 0',
        "test_manifest",
        ["TestEntryPoints.test_admission_reserves_what_is_in_flight"],
    ),
    (
        "ledger.py",
        "parallel: a run in flight is not passed over",
        '            if kind == "runs" and directory.name in running:',
        "            if False:",
        "test_manifest",
        ["TestEntryPoints.test_admission_reserves_what_is_in_flight"],
    ),
    (
        "ledger.py",
        "parallel: a judgment in flight is not passed over",
        'if kind == "judgments" and judging and not',
        'if kind == "judgments" and False and not',
        "test_manifest",
        ["TestEntryPoints.test_admission_reserves_what_is_in_flight"],
    ),
    (
        "ledger.py",
        "parallel: any number of unsealed judgments is passed over",
        "                judging -= 1",
        "                judging += 0",
        "test_manifest",
        ["TestEntryPoints.test_admission_reserves_what_is_in_flight"],
    ),
    (
        "spec_eval.py",
        "parallel: one more run than the workers is started",
        '            while not stop and pending and len(runs) < limits["workers"]:',
        '            while not stop and pending and len(runs) <= limits["workers"]:',
        "test_manifest",
        ["TestEntryPoints.test_workers_start_the_runs_in_the_schedule_s_order_and_judge_each"],
    ),
    (
        "spec_eval.py",
        "parallel: every run is judged --explicit",
        'explicit=record["outcome"] != "completed", meta=meta(manifest, digest),',
        "explicit=True, meta=meta(manifest, digest),",
        "test_manifest",
        ["TestEntryPoints.test_workers_start_the_runs_in_the_schedule_s_order_and_judge_each"],
    ),
    (
        "spec_eval.py",
        "parallel: a boundary violation is sent to the judge",
        'if result["outcome"] == "boundary_violation" or not',
        'if result["outcome"] == "never" or not',
        "test_manifest",
        ["TestEntryPoints.test_workers_start_the_runs_in_the_schedule_s_order_and_judge_each"],
    ),
    (
        "spec_eval.py",
        "parallel: workers are ignored",
        '        if not args.run and limits.get("workers", 1) > 1:',
        "        if False:",
        "test_manifest",
        ["TestEntryPoints.test_workers_start_the_runs_in_the_schedule_s_order_and_judge_each"],
    ),
    (
        "spec_eval.py",
        "parallel: starts are not recorded",
        '                note("start", entry["run_id"])',
        "                pass",
        "test_manifest",
        ["TestEntryPoints.test_workers_start_the_runs_in_the_schedule_s_order_and_judge_each"],
    ),
    (
        "spec_eval.py",
        "parallel: an infrastructure run does not stop",
        '                    stop = stop or f"generate stopped: {why}"',
        "                    why = why",
        "test_manifest",
        ["TestEntryPoints.test_a_stop_condition_admits_nothing_more_and_lets_the_flight_finish"],
    ),
    (
        "spec_eval.py",
        "parallel: a run not admitted does not stop",
        "                    stop = f\"generate stopped before {entry['run_id']}: {why}\"",
        "                    stop = None",
        "test_manifest",
        ["TestEntryPoints.test_a_run_not_admitted_stops_the_schedule"],
    ),
    (
        "spec_eval.py",
        "carries are not in the protocol digest",
        '            for c in manifest.get("execution_freeze", {}).get("carries", [])',
        "            for c in []",
        "test_manifest",
        [
            "TestApprovalDoesNotSurviveAChange.test_the_digest_moves_with_a_carried_run_or_its_digests"
        ],
    ),
    (
        "spec_eval.py",
        "a carried protocol digest is not in the protocol digest",
        '"protocol_digest", "runtime_digest", "runs")}',
        '"runtime_digest", "runs")}',
        "test_manifest",
        [
            "TestApprovalDoesNotSurviveAChange.test_the_digest_moves_with_a_carried_run_or_its_digests"
        ],
    ),
    (
        "spec_eval.py",
        "a carried run is not in the protocol digest",
        '"protocol_digest", "runtime_digest", "runs")}',
        '"protocol_digest", "runtime_digest")}',
        "test_manifest",
        [
            "TestApprovalDoesNotSurviveAChange.test_the_digest_moves_with_a_carried_run_or_its_digests"
        ],
    ),
    (
        "spec_eval.py",
        "parallel: workers are ignored, end to end",
        '        if not args.run and limits.get("workers", 1) > 1:',
        "        if False:",
        "test_e2e",
        ["TestEntryPoints.test_the_pilot_in_parallel_through_the_entry_points"],
    ),
    (
        "bundle.py",
        "a seal is written in place, read half written",
        '    part = Path(path).with_name(Path(path).name + ".part")',
        "    part = Path(path)",
        "test_manifest",
        ["TestEntryPoints.test_a_seal_being_written_is_never_read_half_written"],
    ),
    (
        "spec_eval.py",
        "a run in flight is read for its cleanup",
        "        if rel not in done and path.parent.name not in running:",
        "        if rel not in done:",
        "test_manifest",
        ["TestEntryPoints.test_a_seal_being_written_is_never_read_half_written"],
    ),
    (
        "spec_eval.py",
        "revision 10: a run failed by a limit outside it is not re-run",
        '                why = cause(Path(out).resolve() / "runs" / run["run_id"])',
        "                why = None",
        "test_manifest",
        ["TestEntryPoints.test_a_run_ended_on_a_limit_outside_it_is_run_again_once_and_no_other"],
    ),
    (
        "spec_eval.py",
        "revision 10: generate walks the schedule without its re-runs",
        "    for entry in walked(manifest, selection, args.out):",
        "    for entry in planned(manifest, selection):",
        "test_manifest",
        ["TestEntryPoints.test_a_run_ended_on_a_limit_outside_it_is_run_again_once_and_no_other"],
    ),
    (
        "spec_eval.py",
        "revision 10: a provider out of credit is no limit outside the run",
        '    if outcome.get("reason") == "QuotaExhausted":\n        return EVALUATOR_QUOTA\n',
        "",
        "test_manifest",
        ["TestEntryPoints.test_a_run_ended_on_a_limit_outside_it_is_run_again_once_and_no_other"],
    ),
    (
        "spec_eval.py",
        "revision 10: any failed docker command is taken for the network pool",
        '    if outcome.get("reason") == "CalledProcessError" and NETWORK_CREATE in last:',
        '    if outcome.get("reason") == "CalledProcessError":',
        "test_manifest",
        ["TestEntryPoints.test_a_run_ended_on_a_limit_outside_it_is_run_again_once_and_no_other"],
    ),
    (
        "spec_eval.py",
        "revision 10: the network pool is no limit outside the run",
        '    if outcome.get("reason") == "CalledProcessError" and NETWORK_CREATE in last:\n'
        "        return NETWORK_POOL\n",
        "",
        "test_manifest",
        ["TestEntryPoints.test_a_run_ended_on_a_limit_outside_it_is_run_again_once_and_no_other"],
    ),
    (
        "spec_eval.py",
        "revision 10: judgments in flight are not capped",
        'queued and len(flying) - len(runs) < limits["judgments_in_flight"]:',
        "queued:",
        "test_manifest",
        ["TestEntryPoints.test_judgments_in_flight_are_capped_and_the_rest_wait_their_turn"],
    ),
    (
        "spec_eval.py",
        "revision 10: waiting judgments are taken last first",
        "                entry, record = queued.pop(0)",
        "                entry, record = queued.pop()",
        "test_manifest",
        ["TestEntryPoints.test_judgments_in_flight_are_capped_and_the_rest_wait_their_turn"],
    ),
    (
        "spec_eval.py",
        "parallel: a judgment starts after a stop",
        "while not stop and queued and len",
        "while queued and len",
        "test_manifest",
        ["TestEntryPoints.test_a_stop_condition_admits_nothing_more_and_lets_the_flight_finish"],
    ),
    (
        "ledger.py",
        "revision 11: a refused call is not inferred",
        '        return row["inferred"]["tokens"]',
        "        return None",
        "test_ledger",
        ["TestTally.test_a_call_refused_for_credit_is_inferred_to_use_no_tokens"],
    ),
    (
        "ledger.py",
        "revision 11: an exchange that ended otherwise is inferred",
        '        if exchange.get("ended") != "QuotaExhausted":\n            continue\n',
        "",
        "test_ledger",
        ["TestTally.test_nothing_else_is_inferred"],
    ),
    (
        "ledger.py",
        "revision 11: a call that is no quota error is inferred",
        'if made.get("error") != "quota" or not raw.is_file():',
        "if not raw.is_file():",
        "test_ledger",
        ["TestTally.test_nothing_else_is_inferred"],
    ),
    (
        "ledger.py",
        "revision 11: a call without the provider's message is inferred",
        "if not cli_codex.QUOTA.search(raw.read_text()):",
        "if False:",
        "test_ledger",
        ["TestTally.test_nothing_else_is_inferred"],
    ),
    (
        "ledger.py",
        "revision 11: a call with tokens is inferred too",
        'if r["role"] == role and r["call"] == where and tokens(r) is None:',
        'if r["role"] == role and r["call"] == where:',
        "test_ledger",
        ["TestTally.test_a_call_refused_for_credit_is_inferred_to_use_no_tokens"],
    ),
    # ---- revision 13: the candidate's usage limit, one re-run per cause (2026-12-30) ----
    (
        "cli_claude.py",
        "revision 13: the usage limit is never recognised",
        "    limited = usage_limited(events, model)",
        "    limited = False",
        "test_cli",
        ["TestErrors.test_claude_usage_limit_is_a_limit_outside_the_run_not_a_mismatch"],
    ),
    (
        "cli_claude.py",
        "revision 13: the usage limit is taken beside a real other model",
        "if models_in(events) - {model} != {SYNTHETIC}:",
        "if SYNTHETIC not in models_in(events):",
        "test_cli",
        ["TestErrors.test_claude_usage_limit_beside_a_real_other_model_is_a_mismatch"],
    ),
    (
        "cli_claude.py",
        "revision 13: any synthetic message is taken for the usage limit",
        "said.append(any(isinstance(t, str) and USAGE_LIMIT in t for t in texts))",
        "said.append(True)",
        "test_cli",
        ["TestErrors.test_claude_usage_limit_beside_a_real_other_model_is_a_mismatch"],
    ),
    (
        "cli_claude.py",
        "revision 13: the usage limit hides a session mismatch",
        '    elif models - {model} and not limited:\n        error = "model_mismatch"\n    elif set(sessions) - {session_id}:\n        error = "session_mismatch"\n    elif limited:\n        error = "usage_limit"\n',  # noqa: E501
        '    elif limited:\n        error = "usage_limit"\n    elif models - {model}:\n        error = "model_mismatch"\n    elif set(sessions) - {session_id}:\n        error = "session_mismatch"\n',  # noqa: E501
        "test_cli",
        ["TestErrors.test_claude_usage_limit_beside_a_real_other_model_is_a_mismatch"],
    ),
    (
        "cli_claude.py",
        "revision 13: a synthetic message whose content is a string is not read",
        "blocks = content if isinstance(content, list) else [content]",
        "blocks = content if isinstance(content, list) else []",
        "test_cli",
        ["TestErrors.test_claude_usage_limit_is_a_limit_outside_the_run_not_a_mismatch"],
    ),
    (
        "cli_claude.py",
        "revision 13: a modelUsage list is not read",
        "if isinstance(usage, (dict, list)) else models",
        "if isinstance(usage, dict) else models",
        "test_manifest",
        ["TestEntryPoints.test_odd_candidate_calls_are_no_usage_limit_and_never_raise"],
    ),
    (
        "arms.py",
        "revision 13: a candidate at its usage limit is an agent failure",
        '    if record["error"] == "usage_limit":\n',
        "    if False:\n",
        "test_arms",
        ["TestOutcomes.test_a_candidate_at_its_usage_limit_ends_infrastructure_with_no_violation"],
    ),
    (
        "spec_eval.py",
        "revision 13: a sealed run that hit the usage limit is not re-run",
        "    if usage_violation(run_dir, outcome):\n        return CANDIDATE_LIMIT\n",
        "",
        "test_manifest",
        ["TestEntryPoints.test_a_run_whose_last_call_hit_the_usage_limit_is_run_again_once"],
    ),
    (
        "spec_eval.py",
        "revision 13: a run sealed UsageLimit is not re-run",
        '    if outcome.get("reason") == "UsageLimit":\n        return CANDIDATE_LIMIT\n',
        "",
        "test_manifest",
        ["TestEntryPoints.test_a_run_ended_on_a_limit_outside_it_is_run_again_once_and_no_other"],
    ),
    (
        "spec_eval.py",
        "revision 13: a cause is re-run more than once",
        "            if why is None or why in seen:",
        "            if why is None:",
        "test_manifest",
        ["TestEntryPoints.test_each_attempt_is_run_once_more_for_each_outside_cause_and_no_other"],
    ),
    (
        "spec_eval.py",
        "revision 13: an attempt that ended on no outside limit is re-run",
        "            if why is None or why in seen:",
        "            if why in seen:",
        "test_manifest",
        ["TestEntryPoints.test_each_attempt_is_run_once_more_for_each_outside_cause_and_no_other"],
    ),
    (
        "spec_eval.py",
        "revision 13: the usage limit's violation still stops the walk",
        "    if found and not usage_violation(run_dir, outcome):",
        "    if found:",
        "test_manifest",
        ["TestEntryPoints.test_a_run_whose_last_call_hit_the_usage_limit_is_run_again_once"],
    ),
    (
        "spec_eval.py",
        "revision 13: any violation beside the usage limit is passed over",
        '    return shape == ("agent_failed", "model_mismatch", [last]) and usage_limited(run_dir)',
        "    return usage_limited(run_dir)",
        "test_manifest",
        [
            "TestEntryPoints.test_a_real_second_model_beside_the_usage_limit_still_stops_the_schedule"
        ],
    ),
    (
        "spec_eval.py",
        "revision 13: the first candidate call is read, not the last",
        "    events, _ = proc.read_events(calls[-1])",
        "    events, _ = proc.read_events(calls[0])",
        "test_manifest",
        [
            "TestEntryPoints.test_a_run_whose_last_call_hit_the_usage_limit_is_run_again_once",
            "TestEntryPoints.test_a_real_second_model_beside_the_usage_limit_still_stops_the_schedule",
        ],
    ),
    (
        "spec_eval.py",
        "revision 13: a candidate model of another type is read",
        "    if not isinstance(model, str) or not calls or asked is None:",
        "    if not calls or asked is None:",
        "test_manifest",
        ["TestEntryPoints.test_odd_candidate_calls_are_no_usage_limit_and_never_raise"],
    ),
    (
        "cli_claude.py",
        "revision 13: one synthetic usage-limit message is enough beside another",
        "    return bool(said) and all(said)",
        "    return any(said)",
        "test_cli",
        ["TestErrors.test_claude_usage_limit_beside_a_real_other_model_is_a_mismatch"],
    ),
    (
        "cli_claude.py",
        "revision 13: a synthetic model with no synthetic message is the limit",
        "    return bool(said) and all(said)",
        "    return all(said)",
        "test_cli",
        ["TestErrors.test_claude_usage_limit_beside_a_real_other_model_is_a_mismatch"],
    ),
    (
        "spec_eval.py",
        "revision 13: a sealed call in another session is the limit",
        "    return named <= {asked} and cli_claude.usage_limited(events, model)",
        "    return cli_claude.usage_limited(events, model)",
        "test_manifest",
        [
            "TestEntryPoints.test_a_real_second_model_beside_the_usage_limit_still_stops_the_schedule",
            "TestEntryPoints.test_odd_candidate_calls_are_no_usage_limit_and_never_raise",
        ],
    ),
    (
        "spec_eval.py",
        "revision 13: a sealed call with no session asked is the limit",
        "    if not isinstance(model, str) or not calls or asked is None:",
        "    if not isinstance(model, str) or not calls:",
        "test_manifest",
        ["TestEntryPoints.test_odd_candidate_calls_are_no_usage_limit_and_never_raise"],
    ),
    (
        "spec_eval.py",
        "revision 13: a calls record of another count is read",
        "if not isinstance(records, list) or len(records) != count or not count:",
        "if not isinstance(records, list) or not records:",
        "test_manifest",
        ["TestEntryPoints.test_odd_candidate_calls_are_no_usage_limit_and_never_raise"],
    ),
    (
        "spec_eval.py",
        "revision 13: a call record that is no object is read",
        '    asked = last.get("requested_session_id") if isinstance(last, dict) else None',
        '    asked = last.get("requested_session_id")',
        "test_manifest",
        ["TestEntryPoints.test_odd_candidate_calls_are_no_usage_limit_and_never_raise"],
    ),
    (
        "spec_eval.py",
        "revision 13: a calls record not JSON raises",
        '        records = json.loads((run_dir / "calls.json").read_bytes())\n    except (OSError, ValueError):',  # noqa: E501
        '        records = json.loads((run_dir / "calls.json").read_bytes())\n    except OSError:',
        "test_manifest",
        ["TestEntryPoints.test_odd_candidate_calls_are_no_usage_limit_and_never_raise"],
    ),
    (
        "spec_eval.py",
        "revision 13: a calls record missing raises",
        '        records = json.loads((run_dir / "calls.json").read_bytes())\n    except (OSError, ValueError):',  # noqa: E501
        '        records = json.loads((run_dir / "calls.json").read_bytes())\n    except ValueError:',  # noqa: E501
        "test_manifest",
        ["TestEntryPoints.test_odd_candidate_calls_are_no_usage_limit_and_never_raise"],
    ),
    (
        "spec_eval.py",
        "revision 13: the spend limit is granted for any outcome",
        '    if shape == ("dialogue_ended", "terminal_error") and spent(run_dir):',
        "    if spent(run_dir):",
        "test_manifest",
        ["TestEntryPoints.test_a_boundary_violation_is_never_re_run_whatever_its_cause"],
    ),
    (
        "spec_eval.py",
        "revision 13: the usage limit is granted from the raw events alone",
        "    if usage_violation(run_dir, outcome):\n        return CANDIDATE_LIMIT\n",
        "    if usage_limited(run_dir):\n        return CANDIDATE_LIMIT\n",
        "test_manifest",
        ["TestEntryPoints.test_a_boundary_violation_is_never_re_run_whatever_its_cause"],
    ),
    (
        "spec_eval.py",
        "revision 13: the usage limit's violation is waived for any outcome",
        '    return shape == ("agent_failed", "model_mismatch", [last]) and usage_limited(run_dir)',
        "    return shape[2] == [last] and usage_limited(run_dir)",
        "test_manifest",
        ["TestEntryPoints.test_a_boundary_violation_is_never_re_run_whatever_its_cause"],
    ),
    (
        "spec_eval.py",
        "revision 13: a run set aside is set aside though sealed in --out",
        '            if run["run_id"] in aside and not (Path(out) / "runs" / run["run_id"]).exists():',  # noqa: E501
        '            if run["run_id"] in aside:',
        "test_manifest",
        ["TestEntryPoints.test_a_boundary_violation_is_never_re_run_whatever_its_cause"],
    ),
    # ---- revision 12: the API key's spend limit, runs set aside (2026-12-30) ----
    (
        "spec_eval.py",
        "revision 12: a raw event line that is no JSON object is not skipped",
        "            events, _ = proc.read_events(raw)",
        '            events = [json.loads(x) for x in raw.read_bytes().split(b"\\n") if x.strip()]',
        "test_manifest",
        ["TestEntryPoints.test_a_raw_event_line_that_is_no_json_object_is_skipped"],
    ),
    (
        "spec_eval.py",
        "revision 12: an exchange log with a line no object is read",
        "    last = rows[-1] if rows and not malformed else {}",
        "    last = rows[-1] if rows else {}",
        "test_manifest",
        ["TestEntryPoints.test_odd_sealed_content_is_no_outside_limit_and_never_raises"],
    ),
    (
        "spec_eval.py",
        "revision 12: a client that is no object is read",
        '    if not isinstance(client, dict) or client.get("status") != "terminal":',
        '    if client.get("status") != "terminal":',
        "test_manifest",
        ["TestEntryPoints.test_odd_sealed_content_is_no_outside_limit_and_never_raises"],
    ),
    (
        "spec_eval.py",
        "revision 12: attempts that are no list of objects are read",
        "not isinstance(attempts, list) or not attempts or not isinstance(attempts[-1], dict)",
        "not attempts",
        "test_manifest",
        ["TestEntryPoints.test_odd_sealed_content_is_no_outside_limit_and_never_raises"],
    ),
    (
        "spec_eval.py",
        "revision 12: a call that is no object, or names no raw file, is read",
        'if not isinstance(made, dict) or not isinstance(made.get("raw_events"), str):',
        "if not made:",
        "test_manifest",
        ["TestEntryPoints.test_odd_sealed_content_is_no_outside_limit_and_never_raises"],
    ),
    (
        "spec_eval.py",
        "revision 12: a sealed file that is no object is read",
        "    return value if isinstance(value, dict) else {}",
        "    return value",
        "test_manifest",
        ["TestEntryPoints.test_odd_sealed_content_is_no_outside_limit_and_never_raises"],
    ),
    (
        "spec_eval.py",
        "revision 12: a sealed file that is not JSON raises",
        "    except (OSError, ValueError):\n        return {}",
        "    except OSError:\n        return {}",
        "test_manifest",
        ["TestEntryPoints.test_odd_sealed_content_is_no_outside_limit_and_never_raises"],
    ),
    (
        "spec_eval.py",
        "revision 12: a sealed file missing raises",
        "    except (OSError, ValueError):\n        return {}",
        "    except ValueError:\n        return {}",
        "test_manifest",
        ["TestEntryPoints.test_odd_sealed_content_is_no_outside_limit_and_never_raises"],
    ),
    (
        "spec_eval.py",
        "revision 12: an empty error raises",
        '    last = lines[-1] if lines else ""',
        "    last = lines[-1]",
        "test_manifest",
        ["TestEntryPoints.test_odd_sealed_content_is_no_outside_limit_and_never_raises"],
    ),
    (
        "spec_eval.py",
        "revision 12: an exchange is split at U+2028 inside a string",
        "rows, malformed = proc.read_events(path) if path.is_file()",
        "rows, malformed = [json.loads(x) for x in path.read_text().splitlines()], 0",
        "test_manifest",
        ["TestEntryPoints.test_a_dialogue_ended_on_the_key_s_spend_limit_is_run_again_once"],
    ),
    (
        "spec_eval.py",
        "revision 12: a raw event is split at U+2028 inside a string",
        "            events, _ = proc.read_events(raw)",
        "            events = [json.loads(x) for x in raw.read_text().splitlines() if x.strip()]",
        "test_manifest",
        ["TestEntryPoints.test_a_dialogue_ended_on_the_key_s_spend_limit_is_run_again_once"],
    ),
    (
        "cli_codex.py",
        "revision 12: the key's spend limit is no quota error",
        '|"\n    + re.escape(SPEND_LIMIT)\n)',
        '"\n)',
        "test_cli",
        ["TestErrors.test_codex_spend_limit_is_quota"],
    ),
    (
        "spec_eval.py",
        "revision 12: a dialogue ended on the spend limit is not re-run",
        '    if shape == ("dialogue_ended", "terminal_error") and spent(run_dir):\n'
        "        return EVALUATOR_QUOTA\n",
        "",
        "test_manifest",
        ["TestEntryPoints.test_a_dialogue_ended_on_the_key_s_spend_limit_is_run_again_once"],
    ),
    (
        "spec_eval.py",
        "revision 12: the spend limit is read in any event, not an error",
        'e.get("type") in ("error", "turn.failed") and cli_codex.SPEND_LIMIT',
        "cli_codex.SPEND_LIMIT",
        "test_manifest",
        ["TestEntryPoints.test_a_dialogue_ended_on_the_key_s_spend_limit_is_run_again_once"],
    ),
    (
        "spec_eval.py",
        "revision 12: a turn that failed on the spend limit is not read",
        'in ("error", "turn.failed") and',
        'in ("error",) and',
        "test_manifest",
        ["TestEntryPoints.test_a_dialogue_ended_on_the_key_s_spend_limit_is_run_again_once"],
    ),
    (
        "spec_eval.py",
        "revision 12: a dialogue that did not end on the call is read",
        '    if not isinstance(client, dict) or client.get("status") != "terminal":',
        "    if not isinstance(client, dict):",
        "test_manifest",
        ["TestEntryPoints.test_a_dialogue_ended_on_the_key_s_spend_limit_is_run_again_once"],
    ),
    (
        "spec_eval.py",
        "revision 12: only the Supervisor's call is read",
        '    for role in ("client_call", "supervisor_call"):\n        made = attempts[-1]',
        '    for role in ("supervisor_call",):\n        made = attempts[-1]',
        "test_manifest",
        ["TestEntryPoints.test_a_dialogue_ended_on_the_key_s_spend_limit_is_run_again_once"],
    ),
    (
        "spec_eval.py",
        "revision 12: a call that did not fail is read",
        '        if made.get("error") and raw.is_file():\n            events',
        "        if raw.is_file():\n            events",
        "test_manifest",
        ["TestEntryPoints.test_a_dialogue_ended_on_the_key_s_spend_limit_is_run_again_once"],
    ),
    (
        "spec_eval.py",
        "revision 12: a run set aside is run again under its own id",
        '            if run["run_id"] in aside and not (Path(out) / "runs" / run["run_id"]).exists():',  # noqa: E501
        "            if False:",
        "test_manifest",
        ["TestEntryPoints.test_a_run_set_aside_is_run_once_more_under_the_next_id"],
    ),
    (
        "spec_eval.py",
        "revision 12: a re-run set aside is run again under its own id",
        '            if run["run_id"] in aside and not (Path(out) / "runs" / run["run_id"]).exists():',  # noqa: E501
        '            if run["run_id"] in aside and run is entry and not (Path(out) / "runs" / run["run_id"]).exists():',  # noqa: E501
        "test_manifest",
        ["TestEntryPoints.test_a_run_set_aside_is_run_once_more_under_the_next_id"],
    ),
    (
        "spec_eval.py",
        "revision 12: the runs set aside are not in the digest",
        '        "set_aside": sorted(set_aside(manifest)),\n',
        "",
        "test_manifest",
        ["TestApprovalDoesNotSurviveAChange.test_the_digest_moves_with_a_run_set_aside"],
    ),
]
# tests with no mutant: they read the committed manifest and limits, which are
# data, not code a mutant can break
GUARDS = [
    "test_manifest.TestCommittedManifest.test_frozen_files_and_limits_match",
    "test_manifest.TestCommittedManifest.test_design_is_ten_tasks_thirty_one_runs_once",
    "test_manifest.TestCommittedManifest.test_the_limits_are_approved",
    "test_manifest.TestCommittedManifest.test_the_execution_freeze_is_established_and_approved",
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
        "test_judge",
        "test_egress",
        "test_ledger",
        "test_history",
        "test_export",
        "test_report",
        "test_e2e",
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
    parser.add_argument(
        "--jobs", type=int, default=1, help="mutants tried at once; each has its own copy"
    )
    args = parser.parse_args()
    results, bad, proved = [], 0, set(GUARDS)
    with (
        tempfile.TemporaryDirectory(prefix="spec-eval-redproof-") as tmp,
        ThreadPoolExecutor(args.jobs) as pool,
    ):
        # the manifest freezes the replay forge stub by its path from here
        (Path(tmp) / "replay").symlink_to(CODE.parents[1] / "replay")
        # a test is run on the code as it is once, whatever the number of its mutants
        wanted = sorted({(m[4], test) for m in MUTANTS for test in m[5]})
        current = dict(zip(wanted, pool.map(lambda w: run(*w, CODE), wanted)))
        # one that failed beside the others is run again alone: under load a
        # timing test can fail for the load's sake, and a row is BAD only
        # when its test fails on this code by itself
        current.update({w: run(*w, CODE) for w, (ok, _why) in current.items() if not ok})

        def tried(numbered):
            n, (target, what, original, mutant, module, tests) = numbered
            code = Path(tmp) / ("mutant-%d" % n) / CODE.name
            shutil.copytree(CODE, code, ignore=shutil.ignore_patterns("tests", "__pycache__"))
            # holder.py imports #439's from beside this directory
            (code.parent / "hil-bench").symlink_to(CODE.parent / "hil-bench")
            src = (code / target).read_text()
            assert src.count(original) == 1, original
            (code / target).write_text(src.replace(original, mutant))
            rows = []
            for test in tests:
                now_ok, now_why = current[module, test]
                mut_ok, mut_why = run(module, test, code)
                rows.append(
                    {
                        "test": f"{module}.{test}",
                        "current": "pass" if now_ok else "FAIL",
                        "mutant": what,
                        "on_mutant": "pass" if mut_ok else "fail",
                        "reason": mut_why if now_ok else now_why,
                        "ok": now_ok and not mut_ok,
                    }
                )
            return rows

        for rows in pool.map(tried, enumerate(MUTANTS)):
            for row in rows:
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

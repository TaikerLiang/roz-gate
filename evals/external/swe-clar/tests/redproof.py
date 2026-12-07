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
}
# build_env.py validation fix: test -> the revision before it
BUILD_AMENDMENTS = {"TestValidation.test_sealed_support_task_stages_then_passes": "1ca9dcc"}
# behaviour unchanged by the fix (no red revision); red-proofed by the mutants below
BUILD_GUARDS = ["TestValidation.test_not_sealed_task_runs_its_preflight_unchanged"]
# R2 safeguards, each red-proofed on a mutant of meter.py
RUNNER_MUTANTS = [
    (
        "grading: started after an execution call with unknown usage",
        'return all(r.get("complete", True) for r in rows)',
        "return True",
        "TestCodexRound3.test_no_grading_after_unknown_execution_usage",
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
        'Path(root).rglob("ledger.jsonl")',
        'Path(root).glob("trials/*/ledger.jsonl")',
        "TestAggregateCap.test_ledger_spend_counts_every_ledger",
    ),
    (
        "stopping rule: a stopping class does not stop",
        'if r["class"] in STOPPING:',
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
        'if any(not r.get("complete", True) for r in rows):',
        "if False:",
        "TestClassify.test_classes",
    ),
    (
        "report: incomplete trials dropped from the zero-imputed sensitivity",
        't["task_score"] if t["class"] == COMPLETE else 0.0\n                    for t in trials\n                    if t["task"] == task and t["arm"] == arm\n',  # noqa: E501
        't["task_score"] if t["class"] == COMPLETE else 0.0\n                    for t in trials\n                    if t["task"] == task and t["arm"] == arm and t["class"] == COMPLETE\n',  # noqa: E501
        "TestReport.test_summary_keeps_every_trial",
    ),
]

# test -> the revision before its amendment (the amendment's own commit in the comment)
AMENDMENTS = {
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

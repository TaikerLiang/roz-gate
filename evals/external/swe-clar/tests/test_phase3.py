#!/usr/bin/env python3
"""Phase 3 schedule, aggregate cap, stopping rules and trial classes (#464).

    python3 tests/test_phase3.py

No model, no network, no container: synthetic ledgers and trial directories.
"""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CODE = Path(os.environ.get("SWECLAR_DIR") or Path(__file__).resolve().parents[1])
sys.path.insert(0, str(CODE))
import phase3  # noqa: E402

TASKS = ["SWECLAR-011", "SWECLAR-005", "SWECLAR-068", "SWECLAR-083", "SWECLAR-020"]
SEED = "roz-464-phase3:2026-12-07"


class TestSchedule(unittest.TestCase):
    def test_blocks_balanced_and_reproducible(self):
        a = phase3.schedule(SEED, TASKS, ["U", "R"], 3)
        self.assertEqual(a, phase3.schedule(SEED, TASKS, ["U", "R"], 3))
        self.assertEqual(len(a), 30)
        for n in range(1, 16):
            block = [e for e in a if e["block"] == n]
            self.assertEqual(sorted(e["arm"] for e in block), ["R", "U"])
            self.assertEqual(len({(e["task"], e["rep"]) for e in block}), 1)
            self.assertEqual(abs(block[0]["pos"] - block[1]["pos"]), 1)
        for t in TASKS:
            for arm in "UR":
                self.assertEqual(
                    sorted(e["rep"] for e in a if e["task"] == t and e["arm"] == arm), [1, 2, 3]
                )
        self.assertNotEqual(a, phase3.schedule(SEED + "x", TASKS, ["U", "R"], 3))

    def test_frozen_sha(self):
        plan = phase3.schedule(SEED, TASKS, ["U", "R"], 3)
        self.assertEqual(
            hashlib.sha256(phase3.canonical(plan)).hexdigest(),
            "6e606a43f3cdd9ef8955e6ed0af0daa50df78419c70e3f0051538238daf8265a",
        )


def simulate(cost_per_trial, cap=25.0, per_trial=2.5):
    """Run the gate over the frozen schedule with every trial costing the same."""
    plan = phase3.schedule(SEED, TASKS, ["U", "R"], 3)
    spent, started, ran = 0.0, set(), []
    for e in plan:
        if phase3.gate(
            e,
            spent,
            cap,
            per_trial,
            started,
            [{"trial_id": x["trial_id"], "class": "complete"} for x in ran],
        ):
            break
        started.add(e["block"])
        spent += cost_per_trial
        ran.append(e)
    return spent, ran


class TestAggregateCap(unittest.TestCase):
    def test_worst_case_trials_stop_under_cap_on_a_block_boundary(self):
        spent, ran = simulate(2.5)
        self.assertLessEqual(spent, 25.0)
        self.assertEqual(len(ran), 10)
        self.assertEqual(len(ran) % 2, 0)  # no unpaired half block

    def test_cap_never_passed_and_blocks_never_split(self):
        for cost in (2.5, 2.4999, 2.4, 2.2, 2.0, 1.3, 1.0, 0.5, 0.06):
            spent, ran = simulate(cost)
            self.assertLessEqual(spent, 25.0 + 1e-9, cost)
            self.assertEqual(len(ran) % 2, 0, cost)

    def test_typical_cost_runs_everything(self):
        spent, ran = simulate(0.25)
        self.assertEqual(len(ran), 30)

    def test_second_arm_of_a_started_block_needs_one_trial(self):
        plan = phase3.schedule(SEED, TASKS, ["U", "R"], 3)
        self.assertIsNone(phase3.gate(plan[1], 22.5, 25.0, 2.5, {1}, []))
        self.assertIn("aggregate cap", phase3.gate(plan[2], 20.01, 25.0, 2.5, {1}, []))

    def test_ledger_spend_counts_every_ledger(self):
        root = Path(tempfile.mkdtemp())
        for rel, costs in {
            "trials/01/ledger.jsonl": [0.1, 0.2],
            "trials/01/grading/ledger.jsonl": [0.05],
            "trials/02/ledger.jsonl": [1.0],
            "preflight/1/ledger.jsonl": [0.01],
        }.items():
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(
                "".join(json.dumps({"cost_usd": c, "complete": c != 1.0}) + "\n" for c in costs)
            )
        self.assertAlmostEqual(phase3.ledger_spend(root), 1.36)


class TestStoppingRules(unittest.TestCase):
    def test_stopping_classes_stop(self):
        plan = phase3.schedule(SEED, TASKS, ["U", "R"], 3)
        for cls in (
            "interrupted",
            "credential_in_evidence",
            "isolation_breach",
            "usage_unknown",
            "harness_error",
            "grading_failed",
        ):
            self.assertIn(
                "stopping rule",
                phase3.gate(plan[2], 0.0, 25.0, 2.5, {1}, [{"trial_id": "x", "class": cls}]),
            )
        for cls in ("budget_limited", "time_limited"):
            self.assertIsNone(
                phase3.gate(plan[2], 0.0, 25.0, 2.5, {1}, [{"trial_id": "x", "class": cls}])
            )

    def test_g1_unattainable_stops(self):
        plan = phase3.schedule(SEED, TASKS, ["U", "R"], 3)
        three = [{"trial_id": str(i), "class": "budget_limited"} for i in range(3)]
        self.assertIsNone(phase3.gate(plan[4], 0.0, 25.0, 2.5, {1, 2}, three))
        self.assertIn(
            "G1",
            phase3.gate(
                plan[4],
                0.0,
                25.0,
                2.5,
                {1, 2},
                three + [{"trial_id": "4", "class": "time_limited"}],
            ),
        )


def trial_dir(
    ledger=(),
    grading=(),
    stop="stage_stop: audit complete, coding not started",
    score=None,
    breach=False,
):
    t = Path(tempfile.mkdtemp())
    (t / "grading").mkdir()
    (t / "ledger.jsonl").write_text("".join(json.dumps(r) + "\n" for r in ledger))
    (t / "grading" / "ledger.jsonl").write_text("".join(json.dumps(r) + "\n" for r in grading))
    if stop is not None:
        (t / "manifest.json").write_text(json.dumps({"stop": stop}))
    if score is not None:
        (t / "grading" / "score.json").write_text(json.dumps(score))
    (t / "isolation.json").write_text(json.dumps({"breach": breach}))
    (t / "keyscan.txt").write_text("0\n")
    return t


OK_ROW = {"cost_usd": 0.01, "complete": True}
SCORE = {"rus": 2, "scored": 2, "reference_conflicts": [], "failures": [], "task_score": 0.75}


class TestClassify(unittest.TestCase):
    def test_classes(self):
        c = phase3.classify
        self.assertEqual(c(trial_dir([OK_ROW], [OK_ROW], score=SCORE)), "complete")
        leaked = trial_dir([OK_ROW], [OK_ROW], score=SCORE)
        (leaked / "keyscan.txt").write_text("1\n")
        self.assertEqual(c(leaked), "credential_in_evidence")
        (leaked / "keyscan.txt").unlink()
        self.assertEqual(c(leaked), "credential_in_evidence")
        self.assertEqual(
            c(trial_dir([OK_ROW], [OK_ROW], score=SCORE, breach=True)), "isolation_breach"
        )
        self.assertEqual(
            c(trial_dir([{"cost_usd": 0.2, "complete": False}], score=SCORE)), "usage_unknown"
        )
        refused = {"cost_usd": 0.0, "complete": True, "refused": "trial cost limit: spent 1.9 ..."}
        self.assertEqual(c(trial_dir([OK_ROW, refused], stop="error")), "budget_limited")
        self.assertEqual(
            c(trial_dir([OK_ROW], [refused], score={**SCORE, "scored": 1})), "budget_limited"
        )
        late = {"cost_usd": 0.0, "complete": True, "refused": "trial wall-time limit reached"}
        self.assertEqual(c(trial_dir([OK_ROW, late], stop="error")), "time_limited")
        self.assertEqual(c(trial_dir([OK_ROW], stop="driver error: boom")), "harness_error")
        self.assertEqual(
            c(trial_dir([OK_ROW], [OK_ROW], score={**SCORE, "scored": 1})), "grading_failed"
        )
        conflict = {**SCORE, "scored": 1, "reference_conflicts": [{"ru_id": "RU-2"}]}
        self.assertEqual(c(trial_dir([OK_ROW], [OK_ROW], score=conflict)), "complete")


class TestReport(unittest.TestCase):
    def test_summary_keeps_every_trial(self):
        plan = phase3.schedule(SEED, TASKS, ["U", "R"], 3)
        trials = []
        for e in plan:
            cls = "complete" if e["pos"] != 7 else "budget_limited"
            trials.append(
                {
                    **e,
                    "class": cls,
                    "task_score": 0.5 if e["arm"] == "U" else 0.7,
                    "per_ru": [{"ru_id": "RU-1", "score": 0.5 if e["arm"] == "U" else 1.0}],
                    "candidate_usd": 0.02,
                    "measurement_usd": 0.05,
                    "grading_usd": 0.01,
                    "execution_seconds": 100,
                    "grading_seconds": 20,
                }
            )
        s = phase3.summarize(trials, {"tasks": TASKS, "arms": ["U", "R"]})
        self.assertEqual(s["classes"], {"complete": 29, "budget_limited": 1})
        self.assertEqual(len(s["not_complete"]), 1)
        self.assertEqual(s["paired_summary"]["R_higher"], 5)
        self.assertEqual(s["requirement_level"]["improved"], 5)
        self.assertTrue(s["gates"]["G1_met"])
        self.assertLess(
            s["by_arm"][plan[6]["arm"]]["score_mean_over_tasks_incomplete_as_zero"],
            s["by_arm"][plan[6]["arm"]]["score_mean_over_tasks"],
        )


class TestCodexRound1(unittest.TestCase):
    """Codex review of PR #467, round 1."""

    def test_keyscan_reads_files_given_by_path(self):
        tmp = Path(tempfile.mkdtemp())
        env = tmp / "keys.env"
        env.write_text("OPENAI_API_KEY=sk-test-not-a-key\n")
        log = tmp / "driver.log"
        log.write_text("x sk-test-not-a-key y\n")
        out = tmp / "count.txt"
        phase3.with_keys(env, [sys.executable, "-c", phase3.KEYSCAN, str(log)], out)
        self.assertEqual(out.read_text().strip(), "1")

    def test_report_keeps_spend_of_a_trial_without_manifest_or_score(self):
        root = Path(tempfile.mkdtemp())
        d = {"seed": SEED, "tasks": ["SWECLAR-011"], "arms": ["U", "R"], "repetitions": 1}
        plan = phase3.schedule(SEED, d["tasks"], d["arms"], 1)
        manifest = root / "manifest.json"
        manifest.write_text(json.dumps({"design": d}))
        t = root / "trials" / plan[0]["trial_id"]
        (t / "grading").mkdir(parents=True)
        (t / "ledger.jsonl").write_text(
            json.dumps({"role": "candidate", "cost_usd": 0.1, "complete": True})
            + "\n"
            + json.dumps({"role": "client", "cost_usd": 0.2, "complete": False})
            + "\n"
        )
        (t / "grading" / "ledger.jsonl").write_text(
            json.dumps({"role": "grader", "cost_usd": 0.05, "complete": False}) + "\n"
        )
        (root / "records.jsonl").write_text(json.dumps({**plan[0], "class": "interrupted"}) + "\n")
        done = subprocess.run(
            [
                sys.executable,
                str(CODE / "phase3.py"),
                "report",
                "--manifest",
                str(manifest),
                "--root",
                str(root),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        row = json.loads(done.stdout)["trials"][0]
        self.assertEqual(
            (row["candidate_usd"], row["measurement_usd"], row["grading_usd"]), (0.1, 0.2, 0.05)
        )


class TestCodexRound2(unittest.TestCase):
    def test_range_skips_trials_without_a_score(self):
        trials = []
        for e in phase3.schedule(SEED, TASKS, ["U", "R"], 3):
            score = None if (e["task"], e["arm"], e["rep"]) == ("SWECLAR-011", "U", 1) else 0.5
            trials.append(
                {
                    **e,
                    "class": "complete",
                    "task_score": score,
                    "per_ru": [],
                    "execution_seconds": 1,
                    "grading_seconds": 1,
                }
            )
        s = phase3.summarize(trials, {"tasks": TASKS, "arms": ["U", "R"]})
        self.assertEqual(s["per_task"]["SWECLAR-011"]["U"]["range"], 0.0)


class TestCodexRound3(unittest.TestCase):
    def test_no_grading_after_unknown_execution_usage(self):
        ok = trial_dir([OK_ROW])
        self.assertTrue(phase3.may_grade(ok))
        unknown = trial_dir([OK_ROW, {"cost_usd": 0.1, "complete": False}])
        self.assertFalse(phase3.may_grade(unknown))
        self.assertFalse(phase3.may_grade(trial_dir([OK_ROW], stop=None)))


class TestRestricted(unittest.TestCase):
    """Paul's ruling 2026-12-07: upstream's preflight.json files are restricted."""

    def test_preflight_results_restricted_and_never_scanned(self):
        tmp = Path(tempfile.mkdtemp())
        trial = tmp / "trial"
        runtime = trial / "probe" / "probe-state" / "workdirs" / "x"
        runtime.mkdir(parents=True)
        secret = runtime / "preflight.json"
        secret.write_text("sk-test-not-a-key restricted")
        (trial / "other.txt").write_text("nothing")
        rows = phase3.restrict(trial)
        self.assertEqual(secret.stat().st_mode & 0o777, 0o600)
        self.assertEqual(runtime.stat().st_mode & 0o777, 0o700)
        self.assertEqual([r["path"] for r in rows], ["probe/probe-state/workdirs/x/preflight.json"])
        self.assertEqual(rows[0]["bytes"], len("sk-test-not-a-key restricted"))
        listed = json.loads((trial / "restricted.json").read_text())
        self.assertNotIn('restricted"', json.dumps(listed).replace('"restricted.json"', ""))
        env = tmp / "keys.env"
        env.write_text("OPENAI_API_KEY=sk-test-not-a-key\n")
        out = tmp / "count.txt"
        phase3.with_keys(env, [sys.executable, "-c", phase3.KEYSCAN, str(trial)], out)
        self.assertEqual(out.read_text().strip(), "0")


if __name__ == "__main__":
    unittest.main(verbosity=2)

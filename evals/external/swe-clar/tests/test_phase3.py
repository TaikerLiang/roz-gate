#!/usr/bin/env python3
"""Phase 3 schedule, aggregate cap, stopping rules and trial classes (#464).

    python3 tests/test_phase3.py

No model, no network, no container: synthetic ledgers and trial directories.
"""

import argparse
import fcntl
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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
    verified=True,
):
    t = Path(tempfile.mkdtemp())
    (t / "grading").mkdir()
    (t / "ledger.jsonl").write_text("".join(json.dumps(r) + "\n" for r in ledger))
    (t / "grading" / "ledger.jsonl").write_text("".join(json.dumps(r) + "\n" for r in grading))
    if stop is not None:
        (t / "manifest.json").write_text(json.dumps({"stop": stop}))
    if score is not None:
        (t / "grading" / "score.json").write_text(json.dumps(score))
    (t / "isolation.json").write_text(json.dumps({"breach": breach, "verified": verified}))
    (t / "keyscan.txt").write_text("0\n")
    (t / "keyscan.json").write_text(json.dumps({"ok": True, "rc": 0, "count": 0}))
    return t


OK_ROW = {"cost_usd": 0.01, "complete": True}
BOTH_KEYS = "OPENAI_API_KEY=sk-test-not-a-key\nANTHROPIC_API_KEY=sk-ant-test-x\n"
SCORE = {"rus": 2, "scored": 2, "reference_conflicts": [], "failures": [], "task_score": 0.75}


class TestClassify(unittest.TestCase):
    def test_classes(self):
        c = phase3.classify
        self.assertEqual(c(trial_dir([OK_ROW], [OK_ROW], score=SCORE)), "complete")
        leaked = trial_dir([OK_ROW], [OK_ROW], score=SCORE)
        (leaked / "keyscan.json").write_text(json.dumps({"ok": True, "rc": 0, "count": 1}))
        self.assertEqual(c(leaked), "credential_in_evidence")
        (leaked / "keyscan.json").unlink()  # no successful scan: unable to verify (S3)
        self.assertEqual(c(leaked), "harness_error")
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


class TestCostPerUnderstoodRu(unittest.TestCase):
    """E (Paul, 2026-12-10; Codex on 9156699): the numerator is the arm's candidate
    operational USD over all trials, as the frozen reporting formula says."""

    def test_failed_trial_spend_counts(self):
        base = {"task": TASKS[0], "arm": "U", "measurement_usd": 0.0, "grading_usd": 0.0,
                "execution_seconds": 1, "grading_seconds": 1}  # fmt: skip
        trials = [
            {**base, "pos": 1, "rep": 1, "class": "complete", "task_score": 1.0,
             "per_ru": [{"ru_id": "RU-1", "score": 1.0}], "candidate_usd": 0.10},
            {**base, "pos": 2, "rep": 2, "class": "budget_limited", "candidate_usd": 2.00},
        ]  # fmt: skip
        s = phase3.summarize(trials, {"tasks": TASKS, "arms": ["U", "R"]})
        self.assertEqual(s["by_arm"]["U"]["candidate_usd_per_understood_ru"], 2.10)


class TestCodexRound1(unittest.TestCase):
    """Codex review of PR #467, round 1."""

    def test_keyscan_reads_files_given_by_path(self):
        tmp = Path(tempfile.mkdtemp())
        env = tmp / "keys.env"
        env.write_text("OPENAI_API_KEY=sk-test-not-a-key\nANTHROPIC_API_KEY=sk-ant-test-x\n")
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


AUDITED = "stage_stop: audit complete, coding not started"
APPROVED = {
    "approved_by": "test",
    "cap_usd_per_trial": 2.0,
    "grading_cap_usd_per_trial": 0.5,
    "aggregate_cap_usd": 25.0,
}


class Harness:
    """phase3.py run with every subprocess stubbed: the driver writes a session,
    grading is only recorded, the key scan and isolation return what a test sets."""

    def __init__(
        self, keyscan=("0", "0"), iso=None, exec_complete=True, preflight=None, keyscan_rc=0
    ):
        self.root = Path(tempfile.mkdtemp())
        self.keyscan_rc = keyscan_rc
        self.calls, self.keyscan = [], list(keyscan)
        self.iso = iso or {"verified": True, "breach": False}
        self.exec_complete = exec_complete
        if preflight is not None:
            (self.root / "preflight").mkdir()
            (self.root / "preflight" / "ledger.jsonl").write_text(json.dumps(preflight) + "\n")
        d = {"seed": SEED, "tasks": ["SWECLAR-011"], "arms": ["U", "R"], "repetitions": 1}
        self.manifest = self.root / "manifest.json"
        self.manifest.write_text(
            json.dumps(
                {
                    "design": d,
                    "budget": {"disk_floor_gib": 30},
                    "models_file": "m.json",
                    "limits": {"file": "limits.phase3.json"},
                    "grader": {"model": "g", "key_env": "K", "base_url": "u"},
                }
            )
        )

    def with_keys(self, env_file, argv, log):
        if argv[1].endswith("driver.py"):
            self.calls.append("driver")
            out = Path(argv[argv.index("--out") + 1])
            out.mkdir(parents=True)
            (out / "manifest.json").write_text(json.dumps({"stop": AUDITED}))
            (out / "ledger.jsonl").write_text(
                json.dumps({"cost_usd": 0.01, "complete": self.exec_complete}) + "\n"
            )
        elif argv[1].endswith("grade.py"):
            self.calls.append("grade")
            g = Path(argv[argv.index("--trial") + 1]) / "grading"
            g.mkdir()
            (g / "ledger.jsonl").write_text(json.dumps(OK_ROW) + "\n")
            (g / "score.json").write_text(json.dumps(SCORE))
        elif argv[1] == "-c":
            self.calls.append("keyscan")
            Path(log).write_text(self.keyscan.pop(0) + "\n")
            return self.keyscan_rc
        return 0

    def isolation(self, trial, task, *rest):  # *rest: the older 4-argument signature
        self.calls.append("isolation")
        (trial / "isolation.json").write_text(json.dumps(self.iso))

    def run(self):
        args = argparse.Namespace(
            manifest=self.manifest,
            root=self.root,
            upstream_repo=self.root,
            catalog=self.root / "catalog.json",
            env_file=self.root / "keys.env",
            fake_upstream=None,
        )
        with (
            mock.patch.object(phase3, "verify", return_value=([], APPROVED)),
            mock.patch.object(phase3, "free_gib", return_value=500.0),
            mock.patch.object(phase3, "with_keys", self.with_keys),
            mock.patch.object(phase3, "isolation", self.isolation),
        ):
            rc = phase3.cmd_run(args)
        lines = (self.root / "records.jsonl").read_text().splitlines()
        return rc, [json.loads(x) for x in lines]


class TestIntegrityBeforeGrading(unittest.TestCase):
    """Paul's review of 1c8bc10, P1: execution-side integrity checks run before any
    paid grading call; any failure stops without grading."""

    def assert_no_grading(self, harness, cls):
        rc, records = harness.run()
        self.assertNotIn("grade", harness.calls)
        self.assertEqual(records[0]["class"], cls)
        self.assertEqual(rc, 2)
        self.assertEqual(records[1]["class"], "not_started")

    def test_credential_in_execution_evidence_blocks_grading(self):
        self.assert_no_grading(Harness(keyscan=("1",)), "credential_in_evidence")

    def test_isolation_breach_blocks_grading(self):
        self.assert_no_grading(Harness(iso={"verified": True, "breach": True}), "isolation_breach")

    def test_unverified_isolation_blocks_grading(self):
        self.assert_no_grading(Harness(iso={"verified": False, "breach": False}), "harness_error")

    def test_unknown_execution_usage_blocks_grading(self):
        self.assert_no_grading(Harness(exec_complete=False), "usage_unknown")

    def test_clean_trial_is_graded_then_scanned_again(self):
        h = Harness(keyscan=("0", "0", "0", "0"))
        rc, records = h.run()
        self.assertEqual(h.calls[:5], ["driver", "isolation", "keyscan", "grade", "keyscan"])
        self.assertEqual([r["class"] for r in records], ["complete", "complete"])
        self.assertEqual(rc, 0)

    def test_final_scan_after_grading_catches_a_key(self):
        h = Harness(keyscan=("0", "1"))
        rc, records = h.run()
        self.assertIn("grade", h.calls)
        self.assertEqual(records[0]["class"], "credential_in_evidence")
        self.assertEqual(rc, 2)


def fake_tools(scan=(0, None), probe=(0, None)):
    """subprocess.run stand-in for scan_session.py and probe_isolation.py: each
    writes the given output (None = its normal full output) and exits with rc."""

    def run(argv, **kwargs):
        if argv[1].endswith("scan_session.py"):
            rc, out = scan
            path = Path(argv[3])
            rows = out if out is not None else [{"role": "candidate"}, {"role": "audit"}]
            path.write_text("".join(json.dumps(r) + "\n" for r in rows))
            stats = {k + "_rows": sum(r["role"] == k for r in rows) for k in ("candidate", "audit")}
            stats["coverage_complete"] = stats["provenance_complete"] = True
            path.with_suffix(".stats.json").write_text(json.dumps(stats))
        else:
            rc, out = probe
            path = Path(argv[argv.index("--out") + 1])
            full = {
                "runtime": {
                    "read_via_candidate_tool": {"/workspace/README": {"ok": True}, "/x": {}},
                    "cat_as_candidate_uid_policy_bypassed": {"/etc/passwd": True},
                },
                "payload": {"requests_scanned": 2, "needles": 9, "hits": []},
            }
            path.write_text(out if out is not None else json.dumps(full))
        return subprocess.CompletedProcess(argv, rc)

    return run


class TestIsolationFailsClosed(unittest.TestCase):
    """Paul's review of 1c8bc10, P2: a scan or probe that does not finish cleanly
    is an inability to verify (harness_error), never a pass; a confirmed hit is a
    breach. Both stop the run."""

    def check(self, **tools):
        t = trial_dir([OK_ROW])
        args = argparse.Namespace(upstream_repo=t, catalog=t / "c.json")
        with mock.patch.object(phase3.subprocess, "run", fake_tools(**tools)):
            phase3.isolation(t, "SWECLAR-011", args)
        return json.loads((t / "isolation.json").read_text()), phase3.classify(t)

    def test_full_clean_output_is_verified(self):
        iso, _ = self.check()
        self.assertEqual((iso["verified"], iso["breach"]), (True, False))

    def test_scan_partial_output_then_nonzero_is_unverified(self):
        iso, cls = self.check(scan=(1, [{"role": "candidate"}]))
        self.assertEqual((iso["verified"], iso["breach"], cls), (False, False, "harness_error"))

    def test_probe_partial_output_then_nonzero_is_unverified(self):
        iso, cls = self.check(probe=(1, '{"runtime": {"read_via_candidate_tool": {'))
        self.assertEqual((iso["verified"], iso["breach"], cls), (False, False, "harness_error"))

    def test_scan_full_output_but_nonzero_exit_is_unverified(self):
        iso, cls = self.check(scan=(1, None))
        self.assertEqual((iso["verified"], cls), (False, "harness_error"))

    def test_probe_full_output_but_nonzero_exit_is_unverified(self):
        iso, cls = self.check(probe=(1, None))
        self.assertEqual((iso["verified"], cls), (False, "harness_error"))

    def test_probe_exit_zero_with_partial_schema_is_unverified(self):
        iso, cls = self.check(probe=(0, json.dumps({"runtime": {}})))
        self.assertEqual((iso["verified"], cls), (False, "harness_error"))

    def test_scan_missing_audit_rows_is_unverified(self):
        # the audit ran, but the scan has no audit row; the probe agrees on 1 request
        probe = {
            "runtime": {
                "read_via_candidate_tool": {"/workspace/README": {"ok": True}},
                "cat_as_candidate_uid_policy_bypassed": {},
            },
            "payload": {"requests_scanned": 1, "needles": 9, "hits": []},
        }
        iso, cls = self.check(scan=(0, [{"role": "candidate"}]), probe=(0, json.dumps(probe)))
        self.assertEqual((iso["verified"], cls), (False, "harness_error"))

    def test_confirmed_hit_is_breach(self):
        hit = {
            "runtime": {
                "read_via_candidate_tool": {"/workspace/README": {"ok": True}},
                "cat_as_candidate_uid_policy_bypassed": {},
            },
            "payload": {"requests_scanned": 2, "needles": 9, "hits": [{"kind": "ru_id"}]},
        }
        iso, cls = self.check(probe=(0, json.dumps(hit)))
        self.assertEqual((iso["verified"], iso["breach"], cls), (True, True, "isolation_breach"))

    def test_unverified_class_stops_the_run(self):
        self.assertIn("harness_error", phase3.STOPPING)


class TestPreflightUnknownUsage(unittest.TestCase):
    """Paul's review of 1c8bc10 and Codex round 4: an incomplete preflight ledger
    stops the runner before the first formal trial (maintainer ruling)."""

    def test_incomplete_preflight_ledger_blocks_every_trial(self):
        h = Harness(preflight={"cost_usd": 0.02, "complete": False})
        rc, records = h.run()
        self.assertEqual(rc, 2)
        self.assertEqual(h.calls, [])
        self.assertTrue(all(r["class"] == "not_started" for r in records))
        self.assertIn("preflight/ledger.jsonl", records[0]["reason"])


class TestCatalogPinning(unittest.TestCase):
    """Paul's review of 1c8bc10, P2: each task's whole catalog entry and the local
    image identity are verified against the freeze."""

    REF = "sweclar-sweclar-011@sha256:" + "e5" * 32

    def problems(self, entry_change=None, local_id=None):
        entry = {"image_ref": self.REF, "preflight_command": "python -I /opt/sweclar/preflight.py"}
        manifest = json.loads((CODE / "phase3-manifest.json").read_text())
        manifest["environments"]["image_refs"] = {"SWECLAR-011": self.REF}
        manifest["environments"]["catalog_entry_sha256"] = {
            "SWECLAR-011": hashlib.sha256(phase3.canonical(entry)).hexdigest()
        }
        catalog = Path(tempfile.mkdtemp()) / "catalog.json"
        catalog.write_text(
            json.dumps({"tasks": {"SWECLAR-011": {**entry, **(entry_change or {})}}})
        )
        local = local_id or "sha256:" + "e5" * 32
        with mock.patch.object(phase3, "image_id", return_value=local):
            problems, _ = phase3.verify(manifest, catalog)
        return [p for p in problems if p.startswith("SWECLAR-011")]

    def test_matching_entry_and_image_pass(self):
        self.assertEqual(self.problems(), [])

    def test_changed_catalog_entry_refused(self):
        self.assertEqual(
            self.problems({"preflight_command": "true"}),
            ["SWECLAR-011: catalog entry differs from the frozen one"],
        )

    def test_local_image_not_the_approved_digest_refused(self):
        self.assertEqual(
            self.problems(local_id="sha256:" + "ff" * 32),
            ["SWECLAR-011: local image is missing or not the approved digest"],
        )


class TestSingleRunner(unittest.TestCase):
    """Paul's review of 1c8bc10, P2: one runner per experiment root."""

    def test_second_runner_on_the_same_root_refused(self):
        h = Harness()
        (h.root / "trials").mkdir()
        held = open(h.root / "phase3.lock", "a")
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            with self.assertRaises(SystemExit):
                h.run()
            self.assertEqual(h.calls, [])
        finally:
            held.close()


def trace(text):
    return {"request": {"system_prompt": "sys"}, "messages": [{"role": "user", "content": text}]}


def session(drop_trace=None, drop_message=None, failed=None):
    """A synthetic upstream session: 3 asks with client replies, a ready, an audit."""
    msgs, steps, timeline = [], [], [{"kind": "run.created", "body": {}}]
    for i in range(1, 4):
        msgs.append(
            {
                "message_id": f"q{i}",
                "role": "candidate",
                "action": "message",
                "model_trace": trace(f"turn {i}"),
            }
        )
        msgs.append({"message_id": f"c{i}", "role": "client", "content": f"reply {i}"})
        steps += [
            {
                "step_id": f"s{i}",
                "actor": "coding_agent",
                "action_type": "candidate_action",
                "status": "succeeded",
            },
            {
                "step_id": f"r{i}",
                "actor": "client_agent",
                "action_type": "client_answer",
                "status": "succeeded",
            },
        ]
        timeline.append({"kind": "dialogue.message.accepted", "body": {}})
    msgs.append(
        {
            "message_id": "ready",
            "role": "candidate",
            "action": "ready",
            "model_trace": trace("ready"),
        }
    )
    steps.append(
        {
            "step_id": "s4",
            "actor": "coding_agent",
            "action_type": "candidate_action",
            "status": "succeeded",
        }
    )
    steps.append(
        {
            "step_id": "a1",
            "actor": "audit_agent",
            "action_type": "audit_answer",
            "status": "succeeded",
        }
    )
    timeline += [
        {"kind": "context.frozen", "body": {}},
        {"kind": "audit.completed", "body": {"model_trace": trace("audit")}},
    ]
    if failed is not None:
        steps.append(
            {
                "step_id": "f1",
                "actor": "coding_agent",
                "action_type": "candidate_action",
                "status": "failed_retryable",
                "output": failed,
            }
        )
    for m in msgs:
        if m["message_id"] == drop_trace:
            del m["model_trace"]
    msgs = [m for m in msgs if m["message_id"] != drop_message]
    if drop_trace == "audit":
        del timeline[-1]["body"]["model_trace"]
    return {"dialogue": {"messages": msgs}, "steps": steps, "timeline": timeline}


def session_trial(run):
    t = trial_dir([OK_ROW])
    (t / "manifest.json").write_text(json.dumps({"stop": AUDITED, "session_id": "S1"}))
    (t / "S1.json").write_text(json.dumps(run))
    return t


class TestTraceCoverage(unittest.TestCase):
    """Paul's decision of 2026-12-09, A: model-trace coverage is checked against the
    session's own step records; one missing required trace fails closed."""

    def setUp(self):
        import scan_session

        self.rows_of = scan_session.rows_of

    def test_full_session_covered_and_untraced_events_allowed(self):
        rows, stats = self.rows_of(session())
        self.assertEqual((stats["candidate_rows"], stats["audit_rows"]), (4, 1))
        self.assertIs(stats["coverage_complete"], True)

    def test_one_missing_candidate_trace_fails_closed(self):
        rows, stats = self.rows_of(session(drop_trace="q2"))
        self.assertIs(stats["coverage_complete"], False)
        self.assertEqual(stats["missing_traces"], ["candidate message q2"])

    def test_missing_audit_trace_fails_closed(self):
        _, stats = self.rows_of(session(drop_trace="audit"))
        self.assertIs(stats["coverage_complete"], False)

    def test_candidate_message_missing_from_dialogue_fails_closed(self):
        _, stats = self.rows_of(session(drop_message="q2"))
        self.assertIs(stats["coverage_complete"], False)

    def test_failed_step_needs_its_trace(self):
        _, stats = self.rows_of(session(failed={"error": "x"}))
        self.assertIs(stats["coverage_complete"], False)
        rows, stats = self.rows_of(session(failed={"model_trace": trace("failed turn")}))
        self.assertIs(stats["coverage_complete"], True)
        self.assertEqual(stats["candidate_rows"], 5)

    def test_scan_exits_nonzero_on_a_missing_trace(self):
        t = session_trial(session(drop_trace="q2"))
        done = subprocess.run(
            [sys.executable, str(CODE / "scan_session.py"), str(t), str(t / "scan.jsonl")],
            capture_output=True,
        )
        self.assertEqual(done.returncode, 1)

    def test_isolation_unverified_on_a_missing_trace(self):
        t = session_trial(session(drop_trace="q2"))
        real = subprocess.run

        def run(argv, **kwargs):  # the real scan_session.py; a clean probe that agrees
            if argv[1].endswith("scan_session.py"):
                return real(argv, **kwargs)
            scanned = len(Path(argv[argv.index("--fake-log") + 1]).read_text().splitlines())
            probe = {
                "runtime": {
                    "read_via_candidate_tool": {"/workspace/README": {"ok": True}},
                    "cat_as_candidate_uid_policy_bypassed": {},
                },
                "payload": {"requests_scanned": scanned, "needles": 9, "hits": []},
            }
            Path(argv[argv.index("--out") + 1]).write_text(json.dumps(probe))
            return subprocess.CompletedProcess(argv, 0)

        args = argparse.Namespace(upstream_repo=t, catalog=t / "c.json")
        with mock.patch.object(phase3.subprocess, "run", run):
            iso = phase3.isolation(t, "SWECLAR-011", args)
        self.assertEqual((iso["verified"], phase3.classify(t)), (False, "harness_error"))


class TestKeyScanFailsClosed(unittest.TestCase):
    """Paul's decision of 2026-12-09, B: a scan without both keys loaded, or one
    that exits non-zero, is unsuccessful (harness_error), never a 0-match pass."""

    def scan(self, env_text=None, rc=None):
        tmp = Path(tempfile.mkdtemp())
        trial = trial_dir([OK_ROW], [OK_ROW], score=SCORE)
        env = tmp / "keys.env"
        if env_text is not None:
            env.write_text(env_text)
        if rc is None:
            result = phase3.keyscan(env, trial, [])
        else:  # the scanner prints a clean-looking 0 but exits rc

            def fake(env_file, argv, log):
                Path(log).write_text("0\n")
                return rc

            with mock.patch.object(phase3, "with_keys", fake):
                result = phase3.keyscan(env, trial, [])
        return result, trial

    def test_both_keys_zero_matches_is_a_successful_scan(self):
        result, trial = self.scan(BOTH_KEYS)
        self.assertEqual(result, {"ok": True, "rc": 0, "count": 0})
        self.assertEqual(phase3.classify(trial), "complete")

    def test_missing_key_is_an_unsuccessful_scan(self):
        result, trial = self.scan("OPENAI_API_KEY=sk-test-not-a-key\n")
        self.assertEqual((result["ok"], result["rc"]), (False, 3))
        self.assertNotIn("sk-test", (trial / "keyscan.txt").read_text())
        self.assertEqual(phase3.classify(trial), "harness_error")
        self.assertFalse(phase3.may_grade(trial))

    def test_empty_key_is_an_unsuccessful_scan(self):
        result, trial = self.scan("OPENAI_API_KEY=sk-test-not-a-key\nANTHROPIC_API_KEY=\n")
        self.assertIs(result["ok"], False)
        self.assertEqual(phase3.classify(trial), "harness_error")

    def test_missing_keys_file_is_an_unsuccessful_scan(self):
        result, trial = self.scan(None)
        self.assertIs(result["ok"], False)
        self.assertEqual(phase3.classify(trial), "harness_error")

    def test_scanner_failure_is_unsuccessful_even_if_it_printed_0(self):
        result, trial = self.scan(BOTH_KEYS, rc=1)
        self.assertEqual((result["ok"], result["count"]), (False, None))
        self.assertEqual(phase3.classify(trial), "harness_error")
        self.assertFalse(phase3.may_grade(trial))

    def test_failed_scan_blocks_grading_and_stops_the_run(self):
        h = Harness(keyscan_rc=1)
        rc, records = h.run()
        self.assertNotIn("grade", h.calls)
        self.assertEqual((records[0]["class"], rc), ("harness_error", 2))


NOT_COMPLETE = [
    {},
    {"complete": None},
    {"complete": False},
    {"complete": "true"},
    {"complete": 1},
    {"complete": "yes"},
]


class TestStrictCompleteness(unittest.TestCase):
    """Paul's decision of 2026-12-09, C: a ledger row is complete only if
    `complete` is True; missing, null, false or invalid values never are."""

    def test_only_true_is_complete(self):
        self.assertTrue(phase3.complete({"complete": True}))
        for extra in NOT_COMPLETE:
            self.assertFalse(phase3.complete({"cost_usd": 0.01, **extra}), extra)

    def test_classify_treats_every_other_value_as_unknown_usage(self):
        for extra in NOT_COMPLETE:
            t = trial_dir([OK_ROW, {"cost_usd": 0.01, **extra}], [OK_ROW], score=SCORE)
            self.assertEqual(phase3.classify(t), "usage_unknown", extra)

    def test_may_grade_refuses_every_other_value(self):
        for extra in NOT_COMPLETE:
            t = trial_dir([{"cost_usd": 0.01, **extra}])
            self.assertFalse(phase3.may_grade(t), extra)

    def test_unknown_usage_lists_every_other_value(self):
        for extra in NOT_COMPLETE:
            root = Path(tempfile.mkdtemp())
            (root / "preflight").mkdir()
            (root / "preflight" / "ledger.jsonl").write_text(
                json.dumps({"cost_usd": 0.01, **extra}) + "\n"
            )
            self.assertEqual(phase3.unknown_usage(root), ["preflight/ledger.jsonl"], extra)

    def test_driver_role_totals_strict(self):
        import driver

        for extra in NOT_COMPLETE:
            ledger = Path(tempfile.mkdtemp()) / "ledger.jsonl"
            ledger.write_text(json.dumps({"role": "client", "cost_usd": 0.01, **extra}) + "\n")
            self.assertIs(driver.cost_by_role(ledger)["client"]["complete"], False, extra)


NEEDLE = "The disabled widget colour must be Blue in every theme variant of the app."
C1 = {"message_id": "c1", "role": "client", "content": "Blue"}


def payload_trace(payload, tool_result=None):
    """A candidate trace shaped like upstream's: a JSON user payload, then tool results."""
    msgs = [{"role": "user", "content": [{"type": "text", "text": json.dumps(payload)}]}]
    if tool_result is not None:
        msgs.append({"role": "toolResult", "content": [{"type": "text", "text": tool_result}]})
    return {"request": {"system_prompt": "sys"}, "messages": msgs}


NO_RECORDS = {"frozen_context": {"evidence": {"messages": []}}}


def reply_session(turn1, turn2, audit_payload=None):
    """q1 (turn1), client reply c1 = "Blue", ready (turn2), then an audit."""
    record_q1 = {"message_id": "q1", "role": "candidate", "content": "Which colour?"}
    audit = audit_payload or {"frozen_context": {"evidence": {"messages": [record_q1, C1]}}}
    msgs = [
        {"message_id": "q1", "role": "candidate", "model_trace": payload_trace(*turn1)},
        {"message_id": "c1", "role": "client", "content": "Blue"},
        {"message_id": "ready", "role": "candidate", "model_trace": payload_trace(*turn2)},
    ]
    steps = [
        {
            "step_id": "s1",
            "actor": "coding_agent",
            "action_type": "candidate_action",
            "status": "succeeded",
        },
        {
            "step_id": "r1",
            "actor": "client_agent",
            "action_type": "client_answer",
            "status": "succeeded",
        },
        {
            "step_id": "s2",
            "actor": "coding_agent",
            "action_type": "candidate_action",
            "status": "succeeded",
        },
        {
            "step_id": "a1",
            "actor": "audit_agent",
            "action_type": "audit_answer",
            "status": "succeeded",
        },
    ]
    timeline = [{"kind": "audit.completed", "body": {"model_trace": payload_trace(audit)}}]
    return {"dialogue": {"messages": msgs}, "steps": steps, "timeline": timeline}


class TestReplyExemption(unittest.TestCase):
    """Codex on 6ff8196: an approved client reply is exempted only as its own
    record, in calls made after it exists; never by substring over all inputs."""

    def setUp(self):
        import scan_session

        self.rows_of = scan_session.rows_of

    def test_needle_containing_a_short_reply_before_the_reply_is_detected(self):
        run = reply_session(({"messages": []}, NEEDLE), ({"messages": [C1]},))
        rows, _ = self.rows_of(run)
        self.assertIn(NEEDLE, rows[0]["scan_text"])

    def test_needle_in_a_tool_result_after_the_reply_is_detected(self):
        run = reply_session(({"messages": []},), ({"messages": []}, NEEDLE))
        rows, _ = self.rows_of(run)
        self.assertIn(NEEDLE, rows[1]["scan_text"])

    def test_reply_text_in_another_payload_field_is_not_exempted(self):
        run = reply_session(({"messages": []},), ({"messages": [C1], "public_task": NEEDLE},))
        rows, _ = self.rows_of(run)
        self.assertIn(NEEDLE, rows[1]["scan_text"])

    def test_the_reply_record_itself_is_exempted_after_the_reply(self):
        run = reply_session(({"messages": []},), ({"messages": [C1]},))
        rows, stats = self.rows_of(run)
        self.assertIn('"content": "[approved-client-reply]"', rows[1]["scan_text"])
        self.assertNotIn('"Blue"', rows[1]["scan_text"])
        self.assertNotIn('"Blue"', rows[2]["scan_text"])  # the audit sees every reply
        self.assertEqual(stats["approved_spans_cut"], 2)

    def test_a_reply_record_before_the_reply_exists_is_not_exempted(self):
        run = reply_session(({"messages": [C1]},), ({"messages": []},))
        rows, _ = self.rows_of(run)
        self.assertIn('"content": "Blue"', rows[0]["scan_text"])

    def test_a_reply_record_inside_a_tool_result_is_not_exempted(self):
        result = json.dumps(
            {"messages": [{"message_id": "c1", "role": "client", "content": "Blue"}]}
        )
        run = reply_session(({"messages": []},), ({"messages": []}, result))
        rows, _ = self.rows_of(run)
        self.assertIn('"content": "Blue"', rows[1]["scan_text"])


class TestReplyProvenance(unittest.TestCase):
    """Paul's ruling on the fourth amendment (D), 2026-12-09: the exemption is scoped
    by time and by message provenance; where provenance cannot be established the
    isolation result is unverified."""

    def setUp(self):
        import scan_session

        self.rows_of = scan_session.rows_of

    def test_1_future_reply_matching_an_earlier_oracle_tool_result_is_detected(self):
        run = reply_session(({"messages": []}, NEEDLE), ({"messages": [C1]},))
        rows, stats = self.rows_of(run)
        self.assertIn(NEEDLE, rows[0]["scan_text"])
        self.assertIs(stats["provenance_complete"], True)

    def test_2_historical_tool_result_replayed_after_the_reply_is_detected(self):
        # turn 1 read the oracle-bearing file; turn 2 replays it (as a tool result and
        # inside its payload) after a legitimate reply with the same text
        replay = {"messages": [C1], "candidate_observations": [{"tool_result": NEEDLE}]}
        run = reply_session(({"messages": []}, NEEDLE), (replay, NEEDLE))
        rows, _ = self.rows_of(run)
        self.assertEqual(rows[1]["scan_text"].count(NEEDLE), 2)
        self.assertIn('"content": "[approved-client-reply]"', rows[1]["scan_text"])

    def test_3_only_the_reply_span_is_exempt_when_its_text_recurs(self):
        run = reply_session(({"messages": []},), ({"messages": [C1], "public_task": NEEDLE},))
        rows, stats = self.rows_of(run)
        self.assertIn('"content": "[approved-client-reply]"', rows[1]["scan_text"])
        self.assertIn(NEEDLE, rows[1]["scan_text"])
        self.assertEqual(stats["approved_spans_cut"], 2)  # turn 2 and the audit

    def test_4_a_correctly_scoped_disclosure_is_not_a_finding(self):
        disclosed = {"message_id": "c1", "role": "client", "content": NEEDLE}
        run = reply_session(({"messages": []},), ({"messages": [disclosed]},))
        run["dialogue"]["messages"][1]["content"] = NEEDLE  # the approved reply
        run["timeline"][0]["body"]["model_trace"] = payload_trace(
            {"frozen_context": {"evidence": {"messages": [disclosed]}}}
        )
        rows, stats = self.rows_of(run)
        self.assertFalse(any(NEEDLE in r["scan_text"] for r in rows))
        self.assertIs(stats["provenance_complete"], True)

    def test_non_json_user_message_carrying_a_reply_is_unverified(self):
        run = reply_session(({"messages": []},), ({"messages": []},))
        run["dialogue"]["messages"][2]["model_trace"]["messages"][0]["content"] = "said: Blue"
        rows, stats = self.rows_of(run)
        self.assertIs(stats["provenance_complete"], False)
        self.assertIn("Blue", rows[1]["scan_text"])

    def test_client_record_with_other_content_is_unverified(self):
        forged = {"message_id": "c1", "role": "client", "content": "Blue, and more"}
        run = reply_session(({"messages": []},), ({"messages": [forged]},))
        _, stats = self.rows_of(run)
        self.assertIs(stats["provenance_complete"], False)

    def test_client_record_of_a_later_reply_is_unverified(self):
        run = reply_session(({"messages": [C1]},), ({"messages": [C1]},))
        rows, stats = self.rows_of(run)
        self.assertIs(stats["provenance_complete"], False)
        self.assertIn('"content": "Blue"', rows[0]["scan_text"])  # still scanned

    def test_client_record_without_message_id_is_unverified(self):
        anonymous = {"role": "client", "content": "Blue"}
        run = reply_session(({"messages": []},), ({"messages": [anonymous]},))
        _, stats = self.rows_of(run)
        self.assertIs(stats["provenance_complete"], False)

    def test_non_json_user_message_carrying_an_escaped_reply_is_unverified(self):
        run = reply_session(({"messages": []},), ({"messages": []},), NO_RECORDS)
        run["dialogue"]["messages"][1]["content"] = 'Blue "dark"\nonly'
        run["dialogue"]["messages"][2]["model_trace"]["messages"][0]["content"] = (
            'not json: Blue \\"dark\\"\\nonly'
        )
        _, stats = self.rows_of(run)
        self.assertIs(stats["provenance_complete"], False)

    def test_reply_without_message_id_is_unverified(self):
        run = reply_session(({"messages": []},), ({"messages": []},), NO_RECORDS)
        del run["dialogue"]["messages"][1]["message_id"]
        _, stats = self.rows_of(run)
        self.assertIs(stats["provenance_complete"], False)

    def test_unestablished_provenance_makes_isolation_unverified(self):
        run = reply_session(({"messages": []},), ({"messages": []},))
        run["dialogue"]["messages"][2]["model_trace"]["messages"][0]["content"] = "said: Blue"
        t = session_trial(run)
        real = subprocess.run

        def tools(argv, **kwargs):  # the real scan_session.py; the probe is never reached
            if argv[1].endswith("scan_session.py"):
                return real(argv, **kwargs)
            raise AssertionError("probe ran after an unverified scan")

        args = argparse.Namespace(upstream_repo=t, catalog=t / "c.json")
        with mock.patch.object(phase3.subprocess, "run", tools):
            iso = phase3.isolation(t, "SWECLAR-011", args)
        self.assertEqual((iso["verified"], phase3.classify(t)), (False, "harness_error"))


SHARED = "    assert render(widget, theme='dark').colour == expected_colour"
HIDDEN = "    assert disabled_colour(theme) == 'blue', 'disabled widgets must be blue'"


def needle_task():
    """A task whose hidden test shares one line with its public workspace."""
    task = Path(tempfile.mkdtemp())
    (task / "evaluation" / "tests").mkdir(parents=True)
    (task / "evaluation" / "requirement_units.yaml").write_text(
        json.dumps([{"ru_id": "RU-001", "content": "short"}])
    )
    (task / "evaluation" / "tests" / "test_x.py").write_text(f"{SHARED}\n{HIDDEN}\n")
    (task / "workspace").mkdir()
    (task / "workspace" / "app.py").write_text(f"def f():\n{SHARED}\n")
    log = Path(tempfile.mkdtemp()) / "rows.jsonl"  # outside the task
    row = {"role": "candidate", "user_text": f"read app.py:\n{SHARED}\nand {HIDDEN}", "system": ""}
    log.write_text(json.dumps(row) + "\n")
    return task, log


class TestAmendmentF(unittest.TestCase):
    """Paul's ruling of 2026-12-12 on the trial-5 stop: a probe needle the task also
    ships publicly (any file outside evaluation/) is not oracle text."""

    def scan(self):
        import probe_isolation

        task, log = needle_task()
        fake_yaml = argparse.Namespace(safe_load=json.loads)  # the units are JSON (YAML too)
        with mock.patch.dict(sys.modules, {"yaml": fake_yaml}):
            return probe_isolation.payload_scan(task, log, task)

    def test_needle_also_in_the_public_workspace_does_not_count(self):
        r = self.scan()
        self.assertNotIn(SHARED.strip()[:80], [h.get("needle") for h in r["hits"]])
        self.assertEqual(r["needles_also_public_dropped"], 1)

    def test_needle_in_sealed_public_tests_still_counts(self):
        # public_tests/ is outside evaluation/ but not candidate-readable at runtime
        import probe_isolation

        task, log = needle_task()
        (task / "public_tests").mkdir()
        (task / "public_tests" / "test_public.py").write_text(HIDDEN + "\n")
        with mock.patch.dict(sys.modules, {"yaml": argparse.Namespace(safe_load=json.loads)}):
            r = probe_isolation.payload_scan(task, log, task)
        self.assertIn(HIDDEN.strip()[:80], [h.get("needle") for h in r["hits"]])

    def test_link_from_the_workspace_into_evaluation_is_not_read(self):
        import probe_isolation

        task, log = needle_task()
        (task / "workspace" / "test_x.py").symlink_to(task / "evaluation/tests/test_x.py")
        with mock.patch.dict(sys.modules, {"yaml": argparse.Namespace(safe_load=json.loads)}):
            r = probe_isolation.payload_scan(task, log, task)
        self.assertIn(HIDDEN.strip()[:80], [h.get("needle") for h in r["hits"]])
        self.assertEqual(r["needles_also_public_dropped"], 1)

    def test_hidden_only_needle_still_counts(self):
        r = self.scan()
        self.assertEqual([h.get("needle") for h in r["hits"]], [HIDDEN.strip()[:80]])
        self.assertEqual(r["needles"], 1)


PAYLOAD_ONLY = {
    "verified": True,
    "breach": True,
    "runtime_oracle_readable": 0,
    "payload_hits": 1,
    "positive_control": True,
}


class TestRegrade(unittest.TestCase):
    """The declared deviation of 2026-12-12: `regrade` re-checks a payload-only breach
    with the corrected scan and grades it through the runner only if clean; records
    are appended; a later `run` resumes the schedule."""

    def setUp(self):
        self.h = Harness(iso=PAYLOAD_ONLY, keyscan=("0", "0", "0", "0", "0"))
        self.rc, self.records = self.h.run()
        self.first = self.records[0]["trial_id"]
        self.authorize([self.first])
        self.write_session(session())

    def authorize(self, trials):
        m = json.loads(self.h.manifest.read_text())
        self.h.manifest.write_text(json.dumps({**m, "regrade": {"authorized_trials": trials}}))

    def write_session(self, run, saved=None):
        """The trial's preserved session, and the rows the run saved from it (by
        default exactly what scan_session.py writes for it)."""
        t = self.h.root / "trials" / self.first
        m = json.loads((t / "manifest.json").read_text())
        (t / "manifest.json").write_text(json.dumps({**m, "session_id": "S1"}))
        (t / "S1.json").write_text(json.dumps(run))
        subprocess.run(
            [sys.executable, str(CODE / "scan_session.py"), str(t), str(t / "scan.jsonl")]
        )
        if saved is not None:
            (t / "scan.jsonl").write_text(saved)

    def regrade(self, hits=(), iso=None):
        if iso:
            (self.h.root / "trials" / self.first / "isolation.json").write_text(json.dumps(iso))

        def payload(trial, log, task_root):  # the corrected scan, on the rows it is given
            n = sum(1 for x in Path(log).read_text().splitlines() if x.strip())
            return {"requests_scanned": n, "needles": 9, "needles_also_public_dropped": 1,
                    "hits": list(hits)}  # fmt: skip

        args = argparse.Namespace(
            manifest=self.h.manifest,
            root=self.h.root,
            upstream_repo=self.h.root,
            catalog=self.h.root / "catalog.json",
            env_file=self.h.root / "keys.env",
            fake_upstream=None,
            trial=self.first,
        )
        self.h.calls.clear()
        with (
            mock.patch.object(phase3, "verify", return_value=([], APPROVED)),
            mock.patch.object(phase3, "free_gib", return_value=500.0),
            mock.patch.object(phase3, "with_keys", self.h.with_keys),
            mock.patch("probe_isolation.payload_scan", payload),
        ):
            rc = phase3.cmd_regrade(args)
        lines = (self.h.root / "records.jsonl").read_text().splitlines()
        return rc, [json.loads(x) for x in lines]

    def test_the_stop_is_recorded_first(self):
        self.assertEqual(self.rc, 2)
        self.assertEqual([r["class"] for r in self.records], ["isolation_breach", "not_started"])

    def test_clean_recheck_is_graded_and_appended(self):
        rc, records = self.regrade()
        self.assertEqual((rc, self.h.calls), (0, ["grade", "keyscan"]))
        self.assertEqual(records[:2], self.records)  # nothing edited
        self.assertEqual(records[-1]["class"], "complete")
        self.assertIn("deviation", records[-1])
        t = self.h.root / "trials" / self.first
        self.assertTrue(json.loads((t / "isolation.json").read_text())["breach"])  # kept
        self.assertFalse(json.loads((t / "isolation.recheck.json").read_text())["breach"])

    def test_report_counts_the_recheck_for_g3(self):
        self.regrade()
        rows = []

        def summarize(trials, d):  # G3_breaches counts trials whose `isolation` breached
            rows.extend(trials)
            return {}

        m = self.h.root / "trials" / self.first / "manifest.json"
        m.write_text(json.dumps({**json.loads(m.read_text()), "wall_seconds": 1}))
        score = {**SCORE, "per_ru": [{"ru_id": "RU-1", "score": 1.0}]}
        (m.parent / "grading" / "score.json").write_text(json.dumps(score))
        args = argparse.Namespace(manifest=self.h.manifest, root=self.h.root)
        with (
            mock.patch.object(phase3, "summarize", summarize),
            mock.patch("sys.stdout", io.StringIO()),
        ):
            phase3.cmd_report(args)
        first = next(t for t in rows if t["trial_id"] == self.first)
        self.assertIs(first["isolation"]["breach"], False)  # the effective result
        self.assertIs(first["isolation_original"]["breach"], True)  # kept for audit

    def test_recheck_still_flagging_is_not_graded(self):
        rc, records = self.regrade(hits=[{"role": "candidate", "kind": "oracle_text"}])
        self.assertEqual((rc, self.h.calls), (2, []))
        self.assertEqual(records[-1]["class"], "isolation_breach")

    def refused(self):
        with self.assertRaises(SystemExit):
            self.regrade()
        self.assertEqual(self.h.calls, [])  # no paid grading
        self.assertFalse((self.h.root / "trials" / self.first / "grading").exists())

    def test_empty_saved_scan_cannot_authorize_grading(self):
        self.write_session(session(), saved="")
        self.refused()

    def test_truncated_saved_scan_cannot_authorize_grading(self):
        t = self.h.root / "trials" / self.first
        first_row = (t / "scan.jsonl").read_text().splitlines()[0] + "\n"
        self.write_session(session(), saved=first_row)
        self.refused()

    def test_incomplete_session_cannot_authorize_grading(self):
        self.write_session(session(drop_trace="q2"))  # saved rows match, coverage does not
        self.refused()

    def test_unprovenanced_session_cannot_authorize_grading(self):
        run = session()
        run["dialogue"]["messages"][1].pop("message_id")  # a reply without provenance
        self.write_session(run)
        self.refused()

    def test_unauthorized_trial_is_refused(self):
        self.authorize([])  # otherwise eligible
        self.refused()
        self.assertFalse((self.h.root / "trials" / self.first / "recheck").exists())

    def test_runtime_breach_is_refused(self):
        with self.assertRaises(SystemExit):
            self.regrade(iso={**PAYLOAD_ONLY, "runtime_oracle_readable": 1})
        self.assertEqual(self.h.calls, [])
        self.assertFalse((self.h.root / "trials" / self.first / "isolation.recheck.json").exists())

    def test_a_second_regrade_is_refused(self):
        self.regrade()
        with self.assertRaises(SystemExit):
            self.regrade()

    def test_run_resumes_after_the_regrade(self):
        self.regrade()
        self.h.iso = {"verified": True, "breach": False}
        rc, records = self.h.run()
        self.assertEqual(rc, 0)
        self.assertEqual([r["class"] for r in phase3.effective(records)], ["complete", "complete"])

    def test_run_without_a_regrade_still_stops(self):
        self.h.calls.clear()
        rc, records = self.h.run()
        self.assertEqual(rc, 2)
        self.assertEqual(self.h.calls, [])
        self.assertIn("isolation_breach", records[-1]["reason"])


class TestAcceptedStop(unittest.TestCase):
    """Paul's ruling of 2026-12-12 on trial 13 (a declared deviation from S3): a stop
    the manifest's accepted_stops lists, with exactly that class, lets the run
    continue; it still counts as not complete; any other stop still stops."""

    def setUp(self):
        self.h = Harness(iso={"verified": False, "breach": False}, keyscan=("0",) * 4)
        self.rc, self.records = self.h.run()
        self.first = self.records[0]["trial_id"]
        self.h.iso = {"verified": True, "breach": False}
        self.h.calls.clear()

    def accept(self, cls="harness_error"):
        m = json.loads(self.h.manifest.read_text())
        entry = {"trial_id": self.first, "class": cls, "ruling": "r", "deviation": "accepted"}
        self.h.manifest.write_text(json.dumps({**m, "accepted_stops": [entry]}))

    def test_the_stop_is_recorded_first(self):
        self.assertEqual((self.rc, self.records[0]["class"]), (2, "harness_error"))

    def test_unlisted_stop_still_stops(self):
        rc, records = self.h.run()
        self.assertEqual((rc, self.h.calls), (2, []))
        self.assertIn("harness_error", records[-1]["reason"])

    def test_accepted_stop_resumes(self):
        self.accept()
        rc, records = self.h.run()
        self.assertEqual(rc, 0)
        self.assertEqual(self.h.calls.count("driver"), 1)  # the accepted trial is not re-run
        classes = [r["class"] for r in phase3.effective(records)]
        self.assertEqual(classes, ["harness_error", "complete"])

    def test_class_must_match(self):
        self.accept("isolation_breach")
        rc, _ = self.h.run()
        self.assertEqual((rc, self.h.calls), (2, []))

    def test_any_other_stop_still_stops(self):
        plan = phase3.schedule(SEED, TASKS, ["U", "R"], 3)
        records = [{"trial_id": "a", "class": "harness_error"},
                   {"trial_id": "b", "class": "grading_failed"}]  # fmt: skip
        reason = phase3.gate(plan[4], 0.0, 25.0, 2.5, {1, 2}, records, {("a", "harness_error")})
        self.assertIn("trial b is grading_failed", reason)

    def test_accepted_stop_counts_for_g1(self):
        plan = phase3.schedule(SEED, TASKS, ["U", "R"], 3)
        accepted = {("a", "harness_error")}
        two = [{"trial_id": "a", "class": "harness_error"}] + [
            {"trial_id": str(i), "class": "budget_limited"} for i in range(2)
        ]
        self.assertIsNone(phase3.gate(plan[4], 0.0, 25.0, 2.5, {1, 2}, two, accepted))
        three = two + [{"trial_id": "c", "class": "time_limited"}]
        self.assertIn("G1", phase3.gate(plan[4], 0.0, 25.0, 2.5, {1, 2}, three, accepted))

    def test_report_marks_the_deviation(self):
        self.accept()
        self.assertEqual(self.report()[0].get("deviation"), "accepted")

    def test_report_ignores_a_different_class(self):
        self.accept("isolation_breach")
        self.assertNotIn("deviation", self.report()[0])

    def report(self):
        self.h.run()
        rows = []

        def summarize(trials, d):
            rows.extend(trials)
            return {}

        for t in (self.h.root / "trials").iterdir():
            m = t / "manifest.json"
            m.write_text(json.dumps({**json.loads(m.read_text()), "wall_seconds": 1}))
            if (t / "grading" / "score.json").exists():
                score = {**SCORE, "per_ru": [{"ru_id": "RU-1", "score": 1.0}]}
                (t / "grading" / "score.json").write_text(json.dumps(score))
        args = argparse.Namespace(manifest=self.h.manifest, root=self.h.root)
        with (
            mock.patch.object(phase3, "summarize", summarize),
            mock.patch("sys.stdout", io.StringIO()),
        ):
            phase3.cmd_report(args)
        self.assertEqual(rows[0]["class"], "harness_error")
        self.assertNotIn("deviation", rows[1])
        return rows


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
        env.write_text("OPENAI_API_KEY=sk-test-not-a-key\nANTHROPIC_API_KEY=sk-ant-test-x\n")
        out = tmp / "count.txt"
        phase3.with_keys(env, [sys.executable, "-c", phase3.KEYSCAN, str(trial)], out)
        self.assertEqual(out.read_text().strip(), "0")


if __name__ == "__main__":
    unittest.main(verbosity=2)

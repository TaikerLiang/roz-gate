#!/usr/bin/env python3
"""The pilot manifest's preflight and the `generate` refusal (#479).

    python3 tests/test_manifest.py

No model, no network, no container. `tests/fixtures/` is a made-up manifest
(invented task ids, approved limits, confirmed models) that passes; each test
copies it, breaks one thing and expects `check` or `generate` to say so. The
CLIs are the scripted fakes; the plugin pin is a commit of a throwaway
repository.
"""

import ast
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
CODE = Path(os.environ.get("SPEC_EVAL_DIR") or HERE.parent)
sys.path.insert(0, str(CODE))
import spec_eval  # noqa: E402

FAKES = {name: [str(CODE / "fake_cli" / name)] for name in ("claude", "codex")}


# a fixed date: the throwaway commit's id, which the fixture's digest covers,
# is the same in every run
WHEN = {k: "2026-12-16T00:00:00Z" for k in ("GIT_AUTHOR_DATE", "GIT_COMMITTER_DATE")}


def git(repo, *args):
    done = subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        env={**os.environ, **WHEN},
        check=True,
        capture_output=True,
        text=True,
    )
    return done.stdout.strip()


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="spec-eval-manifest-"))
        self.dir = self.tmp / "fixture"
        shutil.copytree(HERE / "fixtures", self.dir)
        self.path = self.dir / "manifest.json"
        # a repository whose one commit carries the fixture's plugin version
        repo = self.tmp / "repo"
        (repo / ".claude-plugin").mkdir(parents=True)
        (repo / ".claude-plugin" / "plugin.json").write_text('{"version": "9.9.9"}')
        git(repo, "init", "-q")
        git(repo, "add", ".")
        git(repo, "commit", "-q", "-m", "pin")
        self.edit(
            "manifest.json",
            lambda m: m["pins"]["plugin"].update(commit=git(repo, "rev-parse", "HEAD")),
        )
        patch = mock.patch.object(spec_eval, "REPO", repo)
        patch.start()
        self.addCleanup(patch.stop)

    def edit(self, name, change):
        data = json.loads((self.dir / name).read_text())
        change(data)
        (self.dir / name).write_text(json.dumps(data, indent=2) + "\n")

    def approve(self, digest):
        self.edit(
            "manifest.json",
            lambda m: m["execution_freeze"].update(
                state="established",
                approved_by="fixture",
                protocol_digest=digest,
                runtime_digest=spec_eval.runtime_digest(m),
            ),
        )
        self.edit("limits.json", lambda d: d.update(approved_by="fixture"))

    def withdraw(self):
        self.edit(
            "manifest.json",
            lambda m: m["execution_freeze"].update(state="not_established", approved_by=""),
        )
        self.edit("limits.json", lambda d: d.update(approved_by=""))

    def freeze(self):
        """What the maintainer would do around a protocol change: withdraw the
        approvals, freeze, approve again at the new digest."""
        self.withdraw()
        out = spec_eval.freeze(self.path)
        self.approve(out["protocol_digest"])
        return out

    def problems(self, cli=FAKES):
        return spec_eval.verify(self.path, cli)[1]

    def refused(self):
        manifest, _, limits, versions, digest = spec_eval.verify(self.path, FAKES)
        return spec_eval.refusal(manifest, limits, versions, digest)

    def main(self, cmd, *more):
        argv = ["spec_eval.py", cmd, "--manifest", str(self.path), *more]
        if cmd == "judge" and "--run-dir" not in more:
            argv += ["--run-dir", str(self.tmp / "no-run")]
        if cmd != "freeze":
            argv += ["--claude", FAKES["claude"][0], "--codex", FAKES["codex"][0]]
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "argv", argv), redirect_stdout(out), redirect_stderr(err):
            code = spec_eval.main()
        return code, out.getvalue(), err.getvalue()


class TestCheck(Case):
    def test_the_fixture_passes(self):
        self.assertEqual(self.problems(), [])
        code, out, _ = self.main("check")
        self.assertEqual(code, 0)
        self.assertEqual(
            json.loads(out),
            {
                "problems": [],
                "protocol_freeze": {
                    "protocol_revision": 1,
                    "protocol_digest": json.loads(self.path.read_text())["protocol_freeze"][
                        "protocol_digest"
                    ],
                    "holds": True,
                },
                "execution_freeze": "established",
                "runtime_digest": json.loads(self.path.read_text())["execution_freeze"][
                    "runtime_digest"
                ],
                "cli_versions": {"claude": "fake-claude 0.0.0", "codex": "fake-codex 0.0.0"},
                "generate_refused": [],
            },
        )

    def test_a_changed_frozen_file(self):
        (self.dir / "frozen.txt").write_text("edited after the freeze\n")
        self.assertEqual(self.problems(), ["frozen.txt changed since the freeze"])
        self.assertEqual(self.main("check")[0], 1)

    def test_a_changed_limit(self):
        self.edit("limits.json", lambda d: d.update(process_timeout_seconds=61))
        self.assertEqual(self.problems(), ["limits changed since the freeze (beyond approved_by)"])

    def test_approval_is_the_one_change_allowed_after_the_freeze(self):
        self.edit("limits.json", lambda d: d.update(approved_by="someone else"))
        self.assertEqual(self.problems(), [])

    def test_plugin_pin_not_a_commit_of_the_repository(self):
        self.edit("manifest.json", lambda m: m["pins"]["plugin"].update(commit="1" * 40))
        self.assertEqual(self.problems(), ["plugin pin is not a commit of this repository"])

    def test_plugin_pin_at_another_version(self):
        self.edit("manifest.json", lambda m: m["pins"]["plugin"].update(version="9.9.8"))
        self.assertEqual(self.problems(), ["plugin pin's commit does not carry the pinned version"])

    def test_an_abbreviated_upstream_pin(self):
        self.edit("manifest.json", lambda m: m["pins"]["upstream"].update(commit="0" * 7))
        self.edit("task-selection.json", lambda d: d.update(upstream_commit="0" * 7))
        self.freeze()
        self.assertEqual(self.problems(), ["upstream pin is not a full commit id"])

    def test_cli_not_installed(self):
        cli = {**FAKES, "codex": [str(self.tmp / "no-such-cli")]}
        self.assertEqual(self.problems(cli), ["codex CLI is not installed"])

    def test_cli_at_another_version_refuses_generate_but_keeps_the_protocol_freeze(self):
        self.edit("manifest.json", lambda m: m["cli"]["claude"].update(version="fake-claude 0.0.1"))
        self.approve(spec_eval.protocol_digest(json.loads(self.path.read_text()), self.dir))
        self.assertEqual(self.problems(), [])
        self.assertEqual(
            self.refused(),
            ["claude CLI is 'fake-claude 0.0.0', the manifest records 'fake-claude 0.0.1'"],
        )


class TestTaskSelection(Case):
    NAME = "task-selection.json"

    def test_absent(self):
        (self.dir / self.NAME).unlink()
        self.assertEqual(
            self.problems(),
            ["task-selection.json is absent: the task selection has not been approved"],
        )
        code, out, _ = self.main("check")
        self.assertEqual(code, 1)
        self.assertIn("task-selection.json is absent", out)

    def test_not_approved(self):
        for value in ("", None):
            self.edit(self.NAME, lambda d: d.update(approved_by=value))
            self.assertEqual(
                self.problems(),
                [self.NAME + " has no approved_by: the task selection has not been approved"],
            )
        self.edit(self.NAME, lambda d: d.pop("approved_by"))
        self.assertEqual(len(self.problems()), 1)

    def test_changed_after_the_freeze(self):
        self.edit(self.NAME, lambda d: d["tasks"][1].update(id="FIXTURE-9"))
        self.assertEqual(
            self.problems(),
            [
                self.NAME + " is not the selection the manifest was frozen over (run freeze)",
                "schedule does not reproduce from the seed and the task selection",
                "recorded schedule is not the one the seed and the task selection give",
            ],
        )

    def test_not_three_distinct_tasks(self):
        self.edit(self.NAME, lambda d: d["tasks"].pop())
        self.freeze()
        self.assertEqual(self.problems(), ["task-selection.json does not name 3 distinct tasks"])
        self.edit(self.NAME, lambda d: d["tasks"].append(dict(d["tasks"][0])))
        self.freeze()
        self.assertEqual(self.problems(), ["task-selection.json does not name 3 distinct tasks"])

    def test_a_task_s_own_arms_that_are_not_the_design_s(self):
        for arms in ([], ["C", "C"], ["C", "X"]):
            with self.subTest(arms=arms):
                self.setUp()
                self.edit(self.NAME, lambda d: d["tasks"][0].update(arms=arms))
                self.freeze()
                problem = f"{self.NAME} gives FIXTURE-1 arms that are not the design's"
                self.assertIn(problem, self.problems())
        self.setUp()
        self.edit(self.NAME, lambda d: d["tasks"][0].update(arms=["C"]))
        self.freeze()
        self.assertEqual(self.problems(), [])

    def test_at_another_upstream_commit(self):
        self.edit(self.NAME, lambda d: d.update(upstream_commit="2" * 40))
        self.freeze()
        self.assertEqual(
            self.problems(), ["task-selection.json is not at the pinned upstream commit"]
        )

    def test_freeze_does_not_freeze_over_an_unapproved_selection(self):
        self.edit(
            "manifest.json", lambda m: m["design"].update(schedule=None, schedule_sha256=None)
        )
        self.edit(self.NAME, lambda d: d.update(approved_by=""))
        self.freeze()
        design = json.loads(self.path.read_text())["design"]
        self.assertIsNone(design["schedule"])
        self.assertIsNone(design["schedule_sha256"])


class TestJudgmentScope(Case):
    """Declared before any run, so `check` holds its shape."""

    NAME = "task-selection.json"

    def scoped(self, change):
        self.edit(self.NAME, lambda d: change(d["judgment_scope"][0]))
        self.freeze()
        return self.problems()

    def test_an_entry_for_a_task_that_is_not_selected(self):
        self.assertEqual(
            self.scoped(lambda e: e.update(task="FIXTURE-9")),
            ["task-selection.json judgment_scope entry 1 does not name a selected task"],
        )

    def test_a_kind_outside_the_closed_set(self):
        self.assertEqual(
            self.scoped(lambda e: e.update(kind="whole_unit_excluded")),
            [
                "task-selection.json judgment_scope entry 1 has a kind outside "
                "undefined_behaviour, known_tension"
            ],
        )
        self.assertEqual(
            self.scoped(lambda e: e.update(kind="known_tension", judgment="normal")), []
        )

    def test_a_judgment_that_is_not_its_kind_s(self):
        where = "task-selection.json judgment_scope entry 1 is not judged as its kind is: "
        # an undefined behaviour is excluded, never judged against a ground truth it lacks
        self.assertEqual(self.scoped(lambda e: e.update(judgment="normal")), [where + "excluded"])
        self.assertEqual(self.scoped(lambda e: e.pop("judgment")), [where + "excluded"])
        # a known tension is judged normally, never relaxed
        self.assertEqual(
            self.scoped(lambda e: e.update(kind="known_tension", judgment="excluded")),
            [where + "normal"],
        )

    def test_an_entry_without_its_unit_scope_or_reason(self):
        for k in ("unit", "scope", "reason"):
            for value in ("", "  ", None):
                with self.subTest(k=k, value=value):
                    self.setUp()
                    self.assertEqual(
                        self.scoped(lambda e: e.update({k: value})),
                        [f"task-selection.json judgment_scope entry 1 has no {k}"],
                    )

    def test_a_selection_without_a_judgment_scope(self):
        for change in (lambda d: d.pop("judgment_scope"), lambda d: d.update(judgment_scope={})):
            self.edit(self.NAME, change)
            self.freeze()
            self.assertEqual(self.problems(), ["task-selection.json has no judgment_scope list"])

    def test_an_empty_judgment_scope_is_a_declaration_too(self):
        self.edit(self.NAME, lambda d: d.update(judgment_scope=[]))
        self.freeze()
        self.assertEqual(self.problems(), [])


class TestSchedule(Case):
    TASKS = ["FIXTURE-1", "FIXTURE-2", "FIXTURE-3"]

    def test_twelve_runs_every_task_under_every_arm_once(self):
        plan = spec_eval.schedule("fixture-seed", self.TASKS, ["A", "B", "C", "O"], 1)
        self.assertEqual(
            plan, spec_eval.schedule("fixture-seed", self.TASKS, ["A", "B", "C", "O"], 1)
        )
        self.assertEqual([e["pos"] for e in plan], list(range(1, 13)))
        self.assertEqual(
            sorted((e["task"], e["arm"]) for e in plan),
            sorted((t, a) for t in self.TASKS for a in "ABCO"),
        )
        for n in (1, 2, 3):  # a block is one task, its four arms back to back
            self.assertEqual(len({e["task"] for e in plan if e["block"] == n}), 1)
        self.assertEqual(len({e["run_id"] for e in plan}), 12)
        self.assertNotEqual(
            plan, spec_eval.schedule("another-seed", self.TASKS, ["A", "B", "C", "O"], 1)
        )

    def test_the_order_is_the_seed_s_not_the_selection_file_s(self):
        a = spec_eval.schedule("fixture-seed", self.TASKS, ["A", "B", "C", "O"], 1)
        b = spec_eval.schedule("fixture-seed", self.TASKS[::-1], ["O", "C", "B", "A"], 1)
        self.assertEqual(a, b)

    def test_a_task_with_its_own_arms_runs_those_only(self):
        both = {"FIXTURE-1": ["C"], "FIXTURE-2": list("ABCO"), "FIXTURE-3": ["A", "O"]}
        plan = spec_eval.schedule("fixture-seed", self.TASKS, both, 1)
        self.assertEqual(
            sorted((e["task"], e["arm"]) for e in plan),
            sorted((t, a) for t in self.TASKS for a in both[t]),
        )
        self.assertEqual([e["pos"] for e in plan], list(range(1, 8)))
        # the blocks' order and each block's arm order are the seed's, as with one list
        full = spec_eval.schedule("fixture-seed", self.TASKS, ["A", "B", "C", "O"], 1)
        self.assertEqual(
            [(e["task"], e["arm"]) for e in plan],
            [(e["task"], e["arm"]) for e in full if e["arm"] in both[e["task"]]],
        )
        # planned() reads a task's own arms from the selection
        self.edit("task-selection.json", lambda d: d["tasks"][0].update(arms=["C"]))
        self.freeze()
        design = json.loads(self.path.read_text())["design"]
        self.assertEqual(len(design["schedule"]), 9)
        self.assertEqual([r[3:] for r in design["schedule"] if "FIXTURE-1" in r],
                         ["FIXTURE-1-C-r1"])  # fmt: skip

    def test_frozen_schedule_of_the_fixture(self):
        design = json.loads(self.path.read_text())["design"]
        plan = spec_eval.schedule("fixture-seed", self.TASKS, ["A", "B", "C", "O"], 1)
        self.assertEqual(design["schedule"], [e["run_id"] for e in plan])
        self.assertEqual(
            hashlib.sha256(spec_eval.canonical(plan)).hexdigest(),
            "ef288fddc858f179d6f300f3cca21b631ee57c11ad36185fa2c45c95eccf3163",
        )

    def test_a_changed_seed_does_not_reproduce(self):
        self.edit("manifest.json", lambda m: m["design"].update(seed="another-seed"))
        self.assertEqual(
            self.problems(),
            [
                "schedule does not reproduce from the seed and the task selection",
                "recorded schedule is not the one the seed and the task selection give",
            ],
        )

    def test_a_reordered_or_truncated_recorded_schedule(self):
        problem = ["recorded schedule is not the one the seed and the task selection give"]
        self.edit("manifest.json", lambda m: m["design"]["schedule"].reverse())
        self.assertEqual(self.problems(), problem)
        self.edit("manifest.json", lambda m: m["design"]["schedule"].sort())
        self.edit("manifest.json", lambda m: m["design"]["schedule"].pop())
        self.assertEqual(self.problems(), problem)


class TestGenerateRefusal(Case):
    def test_approved_and_confirmed_still_needs_the_pinned_checkout(self):
        self.assertEqual(self.refused(), [])
        out = self.tmp / "out"
        other = self.tmp / "other"
        other.mkdir()
        (other / "f").write_text("x\n")
        git(other, "init", "-q")
        git(other, "add", ".")
        git(other, "commit", "-q", "-m", "not the pin")
        for cmd in ("generate", "judge"):
            code, _, err = self.main(cmd)
            self.assertEqual(code, 1)
            self.assertEqual(err, f"{cmd} refused: {cmd} needs --upstream and --out\n")
            code, _, err = self.main(cmd, "--upstream", str(other), "--out", str(out))
            self.assertEqual(code, 1)
            self.assertEqual(
                err, f"{cmd} refused: the upstream checkout is not at the pinned commit\n"
            )
        self.assertFalse(out.exists())
        # the report needs no freeze, but the pinned upstream all the same
        self.withdraw()
        to = self.tmp / "report.md"
        args = ("--upstream", str(other), "--out", str(out), "--to", str(to))
        code, said, err = self.main("report", *args)
        self.assertEqual((code, said), (1, ""))
        self.assertEqual(err, "report refused: the upstream checkout is not at the pinned commit\n")
        self.assertFalse(to.exists())

    def checkout(self):
        """An invented checkout at the fixture's pin, with two invented tasks."""
        repo = self.tmp / "checkout"
        for task in ("FIXTURE-1", "FIXTURE-2"):
            (repo / "SWE-Clar/tasks" / task / "workspace").mkdir(parents=True)
            (repo / "SWE-Clar/tasks" / task / "request.md").write_text("A request.\n")
            (repo / "SWE-Clar/tasks" / task / "workspace/app.py").write_text("pass\n")
        (repo / ".gitignore").write_text("*.log\n")
        git(repo, "init", "-q")
        git(repo, "add", ".")
        git(repo, "commit", "-q", "-m", "the pin")
        manifest = {"pins": {"upstream": {"commit": git(repo, "rev-parse", "HEAD")}}}
        args = mock.Mock(cmd="generate", upstream=repo, out=self.tmp / "out")
        tasks = ["FIXTURE-1", "FIXTURE-2"]
        return repo, lambda tasks=tasks: spec_eval.upstream(args, manifest, tasks)

    def test_a_task_the_checkout_does_not_have_is_refused(self):
        _, problem = self.checkout()
        self.assertEqual(
            problem(["FIXTURE-1", "FIXTURE-9"]),
            "the upstream checkout's task FIXTURE-9 is not the pinned tree",
        )

    def test_a_checkout_whose_tasks_are_the_pinned_tree_is_taken(self):
        repo, problem = self.checkout()
        self.assertIsNone(problem())
        # what changes outside the selected tasks is not this check's
        (repo / "notes.txt").write_text("x\n")
        (repo / "SWE-Clar/tasks/OTHER").mkdir()
        (repo / "SWE-Clar/tasks/OTHER/request.md").write_text("x\n")
        self.assertIsNone(problem())

    def test_a_task_that_differs_from_the_pin_is_refused_by_its_name_only(self):
        task = "SWE-Clar/tasks/FIXTURE-2"
        changes = {
            "a changed file": lambda r: (r / task / "request.md").write_text("Another.\n"),
            "a staged change": lambda r: (
                (r / task / "request.md").write_text("Another.\n"),
                git(r, "add", "."),
            ),
            "an untracked file": lambda r: (r / task / "workspace/secret-name.py").write_text("x"),
            "an ignored file": lambda r: (r / task / "workspace/secret-name.log").write_text("x"),
            "a deleted file": lambda r: (r / task / "workspace/app.py").unlink(),
            "a change git is told to assume away": lambda r: (
                git(r, "update-index", "--assume-unchanged", task + "/request.md"),
                (r / task / "request.md").write_text("Another.\n"),
            ),
            "a change outside the sparse set": lambda r: (
                git(r, "update-index", "--skip-worktree", task + "/request.md"),
                (r / task / "request.md").write_text("Another.\n"),
            ),
        }
        for what, change in changes.items():
            with self.subTest(what):
                self.setUp()
                repo, problem = self.checkout()
                change(repo)
                said = problem()
                self.assertEqual(
                    said, "the upstream checkout's task FIXTURE-2 is not the pinned tree"
                )
                self.assertNotIn("secret-name", said)

    def test_judge_refuses_as_generate_does(self):
        self.withdraw()
        code, _, err = self.main("judge")
        self.assertEqual(code, 1)
        self.assertIn("judge refused: execution manifest freeze is not established", err)
        self.assertIn("judge refused: limits are proposed, not approved", err)

    def test_a_container_setting_with_no_value_refuses(self):
        for role, keys in spec_eval.CONTAINER.items():
            for key in keys:
                with self.subTest(role=role, key=key):
                    self.setUp()
                    self.edit("manifest.json", lambda m: m["containers"][role].update({key: None}))
                    self.approve(spec_eval.verify(self.path, FAKES)[4])
                    self.assertEqual(self.refused(), [f"containers.{role}.{key} has no value"])
                    self.assertEqual(self.main("generate")[0], 1)
                    self.assertEqual(self.main("judge")[0], 1)

    def test_a_scheduled_task_with_no_image_refuses(self):
        self.edit(
            "manifest.json", lambda m: m["containers"]["candidate"]["images"].pop("FIXTURE-2")
        )
        self.approve(spec_eval.verify(self.path, FAKES)[4])
        self.assertEqual(self.refused(), ["no candidate image for FIXTURE-2"])

    def test_no_execution_freeze_refuses_generate(self):
        reason = ["execution manifest freeze is not established"]
        self.edit("manifest.json", lambda m: m["execution_freeze"].update(approved_by=""))
        self.assertEqual(
            self.refused(), ["execution manifest freeze is not approved: approved_by is empty"]
        )
        # the digests an unapproved freeze names are still checked
        (self.dir / "frozen.txt").write_text("edited after the freeze\n")
        self.withdraw()
        spec_eval.freeze(self.path)
        self.edit("manifest.json", lambda m: m["execution_freeze"].update(state="established"))
        self.edit("limits.json", lambda d: d.update(approved_by="fixture"))
        self.assertEqual(
            self.refused(),
            [
                "execution manifest freeze is not approved: approved_by is empty",
                "execution manifest freeze is for another protocol digest",
            ],
        )
        code, _, err = self.main("generate")
        self.assertEqual(code, 1)
        self.assertIn("generate refused: execution manifest freeze is not approved", err)
        self.edit(
            "manifest.json",
            lambda m: m["execution_freeze"].update(state="not_established", approved_by="x"),
        )
        self.assertEqual(self.refused(), reason)
        code, out, _ = self.main("check")
        self.assertEqual((code, json.loads(out)["execution_freeze"]), (0, "not_established"))
        code, _, err = self.main("generate")
        self.assertEqual(code, 1)
        self.assertIn("generate refused: execution manifest freeze is not established", err)
        self.assertNotIn("not implemented", err)

    def test_an_execution_freeze_for_another_protocol_revision_refuses_generate(self):
        self.edit("manifest.json", lambda m: m["protocol_freeze"].update(protocol_revision=2))
        self.assertEqual(
            self.refused(), ["execution manifest freeze is for another protocol revision"]
        )

    def test_the_protocol_freeze_never_establishes_the_execution_freeze(self):
        self.withdraw()
        before = json.loads(self.path.read_text())["execution_freeze"]
        out = spec_eval.freeze(self.path)
        self.assertEqual(json.loads(self.path.read_text())["execution_freeze"], before)
        self.assertEqual(
            (out["freeze"], out["protocol_revision"], out["execution_freeze"]),
            ("protocol", 1, "not_established"),
        )

    def test_unapproved_limits_refuse_generate(self):
        for value in ("", None):
            self.edit("limits.json", lambda d: d.update(approved_by=value))
            self.assertEqual(
                self.refused(), ["limits are proposed, not approved: approved_by is empty"]
            )
        code, _, err = self.main("generate")
        self.assertEqual(code, 1)
        self.assertIn("generate refused: limits are proposed, not approved", err)
        self.assertNotIn("not implemented", err)
        # check still passes: an unapproved manifest is a valid one
        code, out, _ = self.main("check")
        self.assertEqual(code, 0)
        self.assertEqual(len(json.loads(out)["generate_refused"]), 1)

    def test_a_limit_with_no_value_refuses_generate(self):
        self.edit("limits.json", lambda d: d.update(process_timeout_seconds=None))
        self.freeze()
        self.assertEqual(self.refused(), ["limit process_timeout_seconds has no value"])

    def test_an_unconfirmed_model_refuses_generate(self):
        self.edit("manifest.json", lambda m: m["models"]["candidate"].update(confirmed=False))
        self.assertEqual(self.refused(), ["candidate model is not confirmed by a live preflight"])
        self.edit("manifest.json", lambda m: m["models"]["candidate"].update(confirmed="yes"))
        self.assertEqual(self.refused(), ["candidate model is not confirmed by a live preflight"])

    def test_a_model_with_no_id_refuses_generate(self):
        self.edit("manifest.json", lambda m: m["models"]["evaluator"].update(model_id=None))
        self.approve(spec_eval.protocol_digest(json.loads(self.path.read_text()), self.dir))
        self.assertEqual(self.refused(), ["evaluator model is not confirmed by a live preflight"])

    def test_a_failed_check_refuses_generate(self):
        (self.dir / "frozen.txt").write_text("edited after the freeze\n")
        code, _, err = self.main("generate")
        self.assertEqual(code, 1)
        self.assertIn("generate refused: frozen.txt changed since the freeze", err)
        self.assertNotIn("not implemented", err)


class TestApprovalDoesNotSurviveAChange(Case):
    """P2-1 of the maintainer's review: an execution approval is for one
    protocol content. The fixture starts approved."""

    def digest(self):
        return spec_eval.protocol_digest(json.loads(self.path.read_text()), self.dir)

    def test_freeze_refuses_over_an_approved_execution_freeze(self):
        (self.dir / "frozen.txt").write_text("edited after the approval\n")
        before = self.path.read_bytes()
        with self.assertRaises(spec_eval.FreezeRefused):
            spec_eval.freeze(self.path)
        self.assertEqual(self.path.read_bytes(), before)
        code, _, err = self.main("freeze")
        self.assertEqual(code, 1)
        self.assertIn("freeze refused: an approval stands", err)
        self.assertEqual(self.path.read_bytes(), before)

    def test_each_standing_approval_alone_refuses_freeze(self):
        for name, change in (
            ("manifest.json", lambda m: m["execution_freeze"].update(state="established")),
            ("manifest.json", lambda m: m["execution_freeze"].update(approved_by="someone")),
            ("limits.json", lambda d: d.update(approved_by="someone")),
        ):
            self.withdraw()
            spec_eval.freeze(self.path)  # nothing stands: allowed
            self.edit(name, change)
            with self.assertRaises(spec_eval.FreezeRefused):
                spec_eval.freeze(self.path)

    def test_an_approval_with_a_stale_digest_refuses_generate(self):
        approved = json.loads(self.path.read_text())["execution_freeze"]["protocol_digest"]
        # the protocol changes and is frozen again at the same revision, and the
        # old approval is put back as it was
        (self.dir / "frozen.txt").write_text("edited after the approval\n")
        self.withdraw()
        spec_eval.freeze(self.path)
        self.approve(approved)
        self.assertEqual(self.problems(), [])
        reason = "execution manifest freeze is for another protocol digest"
        self.assertEqual(self.refused(), [reason])
        code, _, err = self.main("generate")
        self.assertEqual(code, 1)
        self.assertIn("generate refused: " + reason, err)
        self.assertNotIn("not implemented", err)
        self.approve(self.digest())
        self.assertEqual(self.refused(), [])

    def test_the_digest_moves_with_everything_the_protocol_freeze_fixes(self):
        for what, change in (
            ("a frozen file", lambda: (self.dir / "frozen.txt").write_text("edited\n")),
            (
                "a limit",
                lambda: self.edit("limits.json", lambda d: d.update(process_timeout_seconds=61)),
            ),
            (
                "the selection",
                lambda: self.edit("task-selection.json", lambda d: d.update(_note="edited")),
            ),
            (
                "the schedule",
                lambda: self.edit("manifest.json", lambda m: m["design"].update(seed="another")),
            ),
            (
                "a pin",
                lambda: self.edit(
                    "manifest.json", lambda m: m["pins"]["upstream"].update(files={"f": "0"})
                ),
            ),
            (
                "the revision",
                lambda: self.edit(
                    "manifest.json", lambda m: m["protocol_freeze"].update(protocol_revision=2)
                ),
            ),
        ):
            with self.subTest(what):
                self.setUp()
                before = self.digest()
                change()
                self.assertNotEqual(self.digest(), before)

    def test_the_digest_moves_with_a_carried_run_or_its_digests(self):
        carried = {"protocol_revision": 1, "protocol_digest": "a" * 64,
                   "runtime_digest": "b" * 64, "runs": ["01-FIXTURE-2-A-r1"]}  # fmt: skip
        self.edit("manifest.json", lambda m: m["execution_freeze"].update(carries=[carried]))
        before = self.digest()
        for what, change in (
            ("a carried protocol digest", {"protocol_digest": "c" * 64}),
            ("a carried runtime digest", {"runtime_digest": "c" * 64}),
            ("a carried revision", {"protocol_revision": 2}),
            ("a carried run", {"runs": ["01-FIXTURE-2-A-r1", "02-FIXTURE-1-B-r1"]}),
        ):
            with self.subTest(what):
                self.edit(
                    "manifest.json",
                    lambda m, c=change: m["execution_freeze"].update(carries=[{**carried, **c}]),
                )
                self.assertNotEqual(self.digest(), before)

    def test_the_digest_moves_with_a_run_set_aside(self):
        before = self.digest()
        aside = [{"run_id": "01-FIXTURE-2-A-r1"}]
        self.edit("manifest.json", lambda m: m["execution_freeze"].update(set_aside=aside))
        self.assertNotEqual(self.digest(), before)

    def test_the_digest_does_not_move_with_an_approval(self):
        before = self.digest()
        self.withdraw()
        self.assertEqual(self.digest(), before)

    def test_a_revision_raised_without_a_freeze_is_a_check_problem(self):
        self.edit("manifest.json", lambda m: m["protocol_freeze"].update(protocol_revision=2))
        self.assertEqual(self.problems(), ["protocol digest is not the frozen one (run freeze)"])
        self.assertEqual(self.main("check")[0], 1)


class TestApprovalIsForOneRuntimeConfiguration(Case):
    """An execution approval also names the runtime configuration it verified:
    model ids, reasoning settings, CLI versions."""

    CHANGES = (
        ("a model id", lambda m: m["models"]["evaluator"].update(model_id="another")),
        ("a reasoning setting", lambda m: m["models"]["candidate"].update(reasoning="high")),
        ("a role's CLI", lambda m: m["models"]["candidate"].update(cli="another")),
        ("a CLI version", lambda m: m["cli"]["codex"].update(version="another")),
        (
            "a candidate image",
            lambda m: m["containers"]["candidate"]["images"].update(
                {"FIXTURE-1": "sha256:" + "9" * 64}
            ),
        ),
        ("a network", lambda m: m["containers"]["evaluator"].update(network="another")),
        ("a CLI location", lambda m: m["containers"]["candidate"].update(cli=["another"])),
        (
            "a credential variable",
            lambda m: m["containers"]["evaluator"].update(credential_env="ANOTHER"),
        ),
    )

    def test_each_part_moves_the_runtime_digest_and_not_the_protocol_digest(self):
        for what, change in self.CHANGES:
            with self.subTest(what):
                before = json.loads(self.path.read_text())
                after = json.loads(self.path.read_text())
                change(after)
                self.assertNotEqual(
                    spec_eval.runtime_digest(after), spec_eval.runtime_digest(before)
                )
                self.assertEqual(
                    spec_eval.protocol_digest(after, self.dir),
                    spec_eval.protocol_digest(before, self.dir),
                )

    def test_a_configuration_changed_after_the_approval_refuses_generate(self):
        for what, change in self.CHANGES:
            with self.subTest(what):
                self.setUp()
                self.edit("manifest.json", change)
                self.assertEqual(self.problems(), [])
                self.assertIn(
                    "execution manifest freeze is for another runtime configuration",
                    self.refused(),
                )
                self.assertEqual(self.main("generate")[0], 1)

    def test_an_approval_that_names_no_runtime_configuration_refuses_generate(self):
        self.edit("manifest.json", lambda m: m["execution_freeze"].update(runtime_digest=None))
        self.assertEqual(
            self.refused(), ["execution manifest freeze is for another runtime configuration"]
        )


ENVIRONMENT = {
    "workdir": "/workspace",
    "platform": "linux/amd64",
    "resources": {"cpus": 2, "memory_mb": 2048, "pids": 256},
}
KEYS = {"FIXTURE_CANDIDATE_KEY": "sk-candidate-0123", "FIXTURE_EVALUATOR_KEY": "sk-evaluator-4567"}


USED = {
    "role": "candidate",
    "call": 1,
    "usage": {"cost_usd_estimate": {"value": 0.5, "class": "derived"}},
    "timing": {"wall_seconds": {"value": 12.5, "class": "measured"}},
}


class Recorder:
    """Stands where `subprocess.run` does and starts nothing; `docker inspect`
    shows the container the last `docker create` asked for, on the networks
    it was created and then connected to."""

    def __init__(self):
        self.calls = []

    def __call__(self, argv, **kw):
        self.calls.append(list(argv))
        if argv[1:3] in (["container", "inspect"], ["network", "inspect"]):
            # gone, as Docker says after a removal
            return subprocess.CompletedProcess(argv, 1, "", "Error: No such object")
        out = ""
        if argv[:2] == ["docker", "inspect"]:
            create = [c for c in self.calls if c[:2] == ["docker", "create"]][-1]
            want = spec_eval.sandbox.asked(create)
            nets = {want["network"]: {"Aliases": None}}
            for c in self.calls:
                if c[:4] == ["docker", "network", "connect", "--alias"] and c[-1] == argv[-1]:
                    nets[c[5]] = {"Aliases": [c[4]]}
            out = json.dumps(
                [{"Image": want["image"], "Mounts": [],
                  "Config": {"User": want["user"], "WorkingDir": want["workdir"]},
                  "HostConfig": {"NetworkMode": want["network"]},
                  "NetworkSettings": {"Networks": nets}}]
            )  # fmt: skip
        return subprocess.CompletedProcess(argv, 0, out, "")


class TestEntryPoints(Case):
    """What the live path is made of, without starting any of it."""

    def setUp(self):
        super().setUp()
        self.manifest = json.loads(self.path.read_text())
        self.ctx = {"environment": ENVIRONMENT, "knowledge": {"k": 1}}
        self.texts = {"clarification_system": "CLARIFY"}

    def prepare(self, arm):
        entry = {"run_id": f"09-FIXTURE-1-{arm}-r1", "task": "FIXTURE-1", "arm": arm}
        return spec_eval.prepare(
            entry, self.manifest, {"a": 1}, "DIGEST", self.ctx, self.texts,
            self.tmp / "out", KEYS,
        )  # fmt: skip

    def test_a_candidate_container_is_the_manifests_and_mounts_nothing(self):
        made = self.prepare("A")
        self.assertEqual(
            made["run_dir"], (self.tmp / "out").resolve() / "runs" / "09-FIXTURE-1-A-r1"
        )
        create, name = made["box"].create, made["box"].name
        self.assertRegex(name, r"^[0-9a-f]{12}$")  # it names no run, no arm, no task
        self.assertEqual(
            create,
            spec_eval.sandbox.candidate_create(
                name, "sha256:" + "1" * 64, "linux/amd64",
                ENVIRONMENT["resources"], "spec479-%s-net" % name, "/workspace",
            ),
        )  # fmt: skip
        self.assertFalse({"-v", "--mount", "-e", "--env"} & set(create))
        self.assertEqual(made["box"].cli()[-1:], ["fixture-claude"])
        # its doors: the evaluator's image, the role's outside network and allow-list
        self.assertEqual(
            made["box"].egress,
            {"image": "sha256:" + "e" * 64, "outside": "fixture-candidate-net",
             "allow": ["fixture-candidate.example:443"]},
        )  # fmt: skip
        self.assertNotEqual(self.prepare("A")["box"].name, name)
        self.assertEqual(
            made["candidate"],
            {
                "model": "fake-candidate",
                "extra": ["--fixture-flag"],
                "env": {"FIXTURE_CANDIDATE_KEY": "sk-candidate-0123"},
            },
        )
        self.assertEqual((made["evaluator"], made["dialogue"]), (None, None))
        self.assertEqual(
            made["kw"],
            {
                "meta": {
                    "protocol_revision": 1,
                    "protocol_digest": "DIGEST",
                    "runtime_digest": spec_eval.runtime_digest(self.manifest),
                    "pins": self.manifest["pins"],
                    "image": "sha256:" + "1" * 64,
                }
            },
        )

    def test_the_evaluator_roles_get_their_own_container_and_directory(self):
        made = self.prepare("B")
        d = made["run_dir"] / "dialogue"
        create, name = made["evaluator"].create, made["evaluator"].name
        self.assertRegex(name, r"^[0-9a-f]{12}$")
        self.assertNotEqual(name, made["box"].name)
        self.assertEqual(
            create,
            spec_eval.sandbox.evaluator_create(name, "sha256:" + "e" * 64, "spec479-%s-net" % name),
        )
        self.assertEqual(
            made["evaluator"].egress,
            {"image": "sha256:" + "e" * 64, "outside": "fixture-evaluator-net",
             "allow": ["fixture-evaluator.example:443"]},
        )  # fmt: skip
        self.assertEqual([x for x in create if str(self.tmp) in x], [])  # no host path
        self.assertEqual(made["evaluator"].workdir, "/work")
        directory, knowledge, texts, limits, codex = made["dialogue"]
        self.assertEqual((directory, knowledge, texts, limits), (d, {"k": 1}, self.texts, {"a": 1}))
        self.assertEqual(codex["model"], "fake-evaluator")
        self.assertEqual(codex["cwd"], d)  # the host's side: the records
        self.assertIs(codex["place"], made["evaluator"])
        self.assertEqual(codex["cli"][-2:], ["spec479-" + name, "fixture-codex"])
        self.assertIn("FIXTURE_EVALUATOR_KEY", codex["cli"])
        self.assertEqual(codex["env_extra"], {"FIXTURE_EVALUATOR_KEY": "sk-evaluator-4567"})
        self.assertEqual(made["kw"]["clarification"], "CLARIFY")
        self.assertNotIn("plugin", made["kw"])

    def test_a_credential_travels_by_name_only(self):
        for arm in "ABCO":
            made = self.prepare(arm)
            said = [made["box"].create, made["box"].cli(sorted(made["candidate"]["env"]))]
            said += [made["candidate"]["extra"], made["candidate"]["model"]]
            if made["evaluator"]:
                said += [made["evaluator"].create, made["dialogue"][4]["cli"]]
            text = json.dumps([said, made["kw"]])
            self.assertNotIn("sk-candidate-0123", text)
            self.assertNotIn("sk-evaluator-4567", text)
            self.assertIn("FIXTURE_CANDIDATE_KEY", text)

    def test_arm_c_runs_the_pinned_plugin(self):
        made = self.prepare("C")
        self.assertEqual(
            made["kw"]["plugin"],
            {"repo": str(spec_eval.REPO), "commit": self.manifest["pins"]["plugin"]["commit"]},
        )
        self.assertIsNotNone(made["dialogue"])
        self.assertNotIn("clarification", made["kw"])
        for arm in "ABO":
            self.assertNotIn("plugin", self.prepare(arm)["kw"])

    def test_the_judges_container_has_no_mount_and_is_removed(self):
        run = Recorder()
        work = self.tmp / "J-1" / "work"
        work.mkdir(parents=True)
        evaluator = spec_eval.judge_evaluator(self.manifest, KEYS, run=run)
        with self.assertRaises(KeyError):
            with evaluator(work) as codex:
                self.assertEqual(codex["model"], "fake-evaluator")
                self.assertEqual(codex["env_extra"], {"FIXTURE_EVALUATOR_KEY": "sk-evaluator-4567"})
                self.assertEqual(codex["cli"][-1], "fixture-codex")
                for k, v in spec_eval.sandbox.PROXY_ENV.items():
                    self.assertIn(f"{k}={v}", codex["cli"])
                # .get: a KeyError here would pass for the one this block expects
                self.assertEqual(getattr(codex.get("place"), "workdir", None), "/work")
                raise KeyError("the call broke")
        sandbox, door = spec_eval.sandbox, "spec479-judge-J-1-egress"
        self.assertEqual(
            run.calls,
            [
                ["docker", "network", "create", "--internal", "spec479-judge-J-1-net"],
                sandbox.door_create(
                    "judge-J-1-egress", "sha256:" + "e" * 64, "fixture-evaluator-net",
                    allow=["fixture-evaluator.example:443"],
                ),
                ["docker", "network", "connect", "--alias", "egress", "spec479-judge-J-1-net",
                 door],
                ["docker", "start", door],
                ["docker", "inspect", door],
                ["docker", "exec", door, "python3", "-I", "-c", sandbox.READY % 3128],
                sandbox.evaluator_create(
                    "judge-J-1", "sha256:" + "e" * 64, "spec479-judge-J-1-net"
                ),
                ["docker", "start", "spec479-judge-J-1"],
                ["docker", "inspect", "spec479-judge-J-1"],
                ["docker", "rm", "-f", "spec479-judge-J-1"],
                ["docker", "rm", "-f", door],
                ["docker", "network", "rm", "spec479-judge-J-1-net"],
                ["docker", "container", "inspect", "spec479-judge-J-1"],
                ["docker", "container", "inspect", door],
                ["docker", "network", "inspect", "spec479-judge-J-1-net"],
            ],
        )  # fmt: skip
        # the judge's CLI is given the proxy
        self.assertEqual(sandbox.PROXY_ENV, {"HTTPS_PROXY": "http://egress:3128",
                                             "NO_PROXY": "forge"})  # fmt: skip
        self.assertEqual([x for x in run.calls[0] if str(self.tmp) in x], [])
        self.assertNotIn("sk-evaluator-4567", json.dumps(run.calls))

    def test_a_judge_container_whose_start_fails_is_removed_and_what_is_left_recorded(self):
        class Failing(Recorder):
            def __call__(self, argv, **kw):
                if argv[1:3] == ["start", "spec479-judge-J-1"]:
                    self.calls.append(list(argv))
                    raise subprocess.CalledProcessError(1, argv)
                if argv[1:3] == ["container", "inspect"] and argv[3].endswith("-egress"):
                    self.calls.append(list(argv))
                    return subprocess.CompletedProcess(argv, 0, "[]", "")
                return super().__call__(argv, **kw)

        run = Failing()
        work = self.tmp / "J-1" / "work"
        (self.tmp / "J-1" / "record").mkdir(parents=True)
        work.mkdir()
        evaluator = spec_eval.judge_evaluator(self.manifest, KEYS, run=run)
        with self.assertRaises(subprocess.CalledProcessError):
            with evaluator(work):
                self.fail("no call is made in a container that did not start")
        door = "spec479-judge-J-1-egress"
        removed = [c[-1] for c in run.calls if c[1:3] in (["rm", "-f"], ["network", "rm"])]
        self.assertEqual(removed, ["spec479-judge-J-1", door, "spec479-judge-J-1-net"])
        self.assertEqual(
            json.loads((self.tmp / "J-1" / "record" / "cleanup.json").read_text()),
            {"left": [f"container {door} still exists"]},
        )

    def sealed(self, name, belongs=None, error=None, files=None, **outcome):
        """A sealed run of the schedule, as an earlier invocation left it:
        under the configuration `generate` is called with, or `belongs`;
        `files` (path under the run to text) sealed with it."""
        run_id, run_dir = name, self.tmp / "out" / "runs" / name
        run_dir.mkdir(parents=True)
        for rel, text in (files or {}).items():
            (run_dir / rel).parent.mkdir(parents=True, exist_ok=True)
            (run_dir / rel).write_text(text)
        current = spec_eval.meta(self.manifest, "DIGEST")
        (run_dir / "manifest.json").write_text(json.dumps({**current, **(belongs or {})}))
        record = {"run_id": run_id, "outcome": "completed", "integrity_violations": [], **outcome}
        (run_dir / "outcome.json").write_text(json.dumps(record))
        if error is not None:
            (run_dir / spec_eval.arms.ERROR).write_text(error)
        spec_eval.bundle.seal(run_dir)
        return run_dir

    def generate(self, run, sealed=(), only=None, budget=lambda *a: None, limits=None):
        """`spec_eval.generate` with every part that would start something
        replaced; returns (code, stderr). `self.seen` is what happened, in
        order: an evaluator's container started or removed, a run id given to
        `arms.run`."""
        out = self.tmp / "out"
        seen = self.seen = []

        class Box:
            def start(self):
                seen.append("evaluator started")

            def stop(self):
                seen.append("evaluator removed")

        def prepare(entry, *a):
            needs = entry["arm"] in "BC"
            return {
                "run_dir": out / "runs" / entry["run_id"],
                "box": None,
                "candidate": {},
                "evaluator": Box() if needs else None,
                "dialogue": (),
                "kw": {},
            }

        def arm(spec, *a, setup=None, teardown=None, **kw):
            # as `arms.run` does: the evaluator is there before anything else,
            # and gone after the run, whatever ended it
            try:
                self.dialogues.append(setup() if setup else None)
                return run(spec, seen)
            finally:
                if teardown:
                    teardown()

        self.dialogues = []
        for run_id in sealed:
            self.sealed(run_id)
        self.edit("manifest.json", lambda m: m["pins"]["upstream"].update(files={}))
        manifest = json.loads(self.path.read_text())
        args = mock.Mock(manifest=self.path, upstream=self.tmp, out=out, run=only)
        with (
            mock.patch.object(spec_eval, "prepare", prepare),
            mock.patch.object(spec_eval.client_adapter, "upstream_texts", lambda *a: {}),
            mock.patch.object(spec_eval.arms, "clarification_system", lambda *a: ""),
            mock.patch.object(spec_eval.task_context, "load", lambda *a: {}),
            mock.patch.object(spec_eval.client_adapter, "Dialogue", lambda *a: "DIALOGUE"),
            mock.patch.object(spec_eval.arms, "run", arm),
            mock.patch.object(spec_eval, "budget", budget),
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()) as err,
        ):
            code = spec_eval.generate(args, manifest, limits or {}, "DIGEST")
        return code, err.getvalue()

    def ids(self):
        return [x for x in self.seen if not x.startswith("evaluator")]

    @staticmethod
    def ran(spec, seen):
        seen.append(spec["run_id"])
        return {
            "run_id": spec["run_id"],
            "outcome": "completed",
            "reason": None,
            "integrity_violations": [],
        }

    NETWORK = (
        "Traceback (most recent call last):\n  ...\nsubprocess.CalledProcessError: Command "
        "'['docker', 'network', 'create', '--internal', 'spec479-x-net']' returned non-zero "
        "exit status 1.\n"
    )

    def test_a_run_ended_on_a_limit_outside_it_is_run_again_once_and_no_other(self):
        schedule = self.manifest["design"]["schedule"]
        infra = {"outcome": "infrastructure"}
        other = "subprocess.CalledProcessError: Command '['docker', 'run', 'x']' returned 1.\n"
        cases = (  # the schedule's first five runs, each ended on one cause
            ({"reason": "QuotaExhausted", "calls": 7}, None, True),  # credit, after calls
            ({"reason": "CalledProcessError"}, self.NETWORK, True),  # the network pool
            ({"reason": "nonzero_exit"}, None, False),
            ({"reason": "timeout"}, None, False),
            ({"reason": "CalledProcessError"}, other, False),  # another docker command
            ({"reason": "UsageLimit"}, None, True),  # the candidate's usage limit (rev 13)
        )
        for name, (reason, error, _again) in zip(schedule, cases):
            self.sealed(name, error=error, **infra, **reason)
        code, err = self.generate(self.ran)
        self.assertEqual((code, err), (0, ""))
        again = [n[: -len("r1")] + "r2" for n, (*_, a) in zip(schedule, cases) if a]
        self.assertEqual(self.ids(), [*again, *schedule[len(cases) :]])  # in schedule position
        for name in schedule[: len(cases)]:  # every r1 record stays
            self.assertTrue((self.tmp / "out" / "runs" / name / "seal.json").is_file())
        # a re-run that fails the same way is not run again
        for name, (reason, error, _) in zip(again, [c for c in cases if c[2]]):
            self.sealed(name, error=error, **infra, **reason)
        code, err = self.generate(self.ran)
        self.assertEqual((code, self.ids()), (0, schedule[len(cases) :]))

    def test_each_attempt_is_run_once_more_for_each_outside_cause_and_no_other(self):
        # revision 13: a re-run is tied to the outside limit the attempt before
        # it ended on; one per cause, and any other ending ends the chain
        first = self.manifest["design"]["schedule"][0]
        attempt = lambda n: first[: -len("r1")] + f"r{n}"  # noqa: E731
        infra = {"outcome": "infrastructure"}
        endings = (
            {"reason": "QuotaExhausted"},
            {"reason": "UsageLimit"},
            {"reason": "CalledProcessError", "error": self.NETWORK},
        )
        for n, ending in enumerate(endings, 1):
            self.sealed(attempt(n), **infra, **ending)
        code, err = self.generate(self.ran)
        self.assertEqual((code, err, self.ids()[0]), (0, "", attempt(4)))
        for last, more in (
            ({"reason": "QuotaExhausted"}, False),  # a cause already re-run once
            ({"reason": "nonzero_exit"}, False),  # no limit outside the run
            ({"outcome": "completed", "reason": None}, False),
        ):
            with self.subTest(last=last):
                self.setUp()
                for n, ending in enumerate(endings, 1):
                    self.sealed(attempt(n), **infra, **ending)
                self.sealed(attempt(4), **{**infra, **last})
                code, err = self.generate(self.ran)
                self.assertEqual((code, attempt(5) in self.ids()), (0, more))
        # an attempt that failed any other way is never run again
        self.setUp()
        self.sealed(attempt(1), **infra, reason="QuotaExhausted")
        self.sealed(attempt(2), outcome="agent_failed", reason="nonzero_exit")
        code, err = self.generate(self.ran)
        self.assertEqual((code, attempt(3) in self.ids()), (0, False))

    MODEL = "the-candidate"
    LIMITED = "API Error: 400 You have reached your specified workspace API usage limits."

    def call_events(self, *models, text=LIMITED, also=(), session="sid-1"):
        """A candidate call's raw events: the candidate's init in `session`,
        a message of each of `models`, a synthetic one saying `text`, and one
        saying each of `also`."""
        init = {"type": "system", "subtype": "init", "model": self.MODEL}
        events = [{**init, **({"session_id": session} if session else {})}]
        events += [{"type": "assistant", "message": {"model": m}} for m in models]
        for said in ([text] if text is not None else []) + list(also):
            events.append({"type": "assistant", "message": {
                "model": "<synthetic>", "content": [{"type": "text", "text": said}]}})  # fmt: skip
        return "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events)

    def limited_run(self, name, calls, violation=None):
        """A run sealed `model_mismatch` on candidate call `violation` (default
        its last), with `calls` as its raw events (revision 13)."""
        failed = {"outcome": "agent_failed", "reason": "model_mismatch",
                  "integrity_violations": [{"role": "candidate", "call": violation or len(calls),
                                            "class": "model_mismatch"}]}  # fmt: skip
        files = {f"raw/claude/{n:03d}.jsonl": c for n, c in enumerate(calls, 1)}
        files["calls.json"] = json.dumps([{"requested_session_id": "sid-1"}] * len(calls))
        self.sealed(name, belongs={"candidate_model": self.MODEL}, files=files, **failed)
        return files

    def test_a_run_whose_last_call_hit_the_usage_limit_is_run_again_once(self):
        # revision 13: runs 06-r3, 17-r3, 27 and 28, sealed model_mismatch;
        # their sealed raw events, not their outcome, say the cause, and the
        # violation the synthetic message made stops nothing
        schedule = self.manifest["design"]["schedule"]
        ok = self.call_events(self.MODEL, text=None)
        self.limited_run(schedule[0], [ok, self.call_events(self.MODEL)])
        self.limited_run(schedule[1], [self.call_events()])
        code, err = self.generate(self.ran)
        self.assertEqual((code, err), (0, ""))
        again = [n[: -len("r1")] + "r2" for n in schedule[:2]]
        self.assertEqual(self.ids(), [again[0], again[1], *schedule[2:]])

    def test_a_real_second_model_beside_the_usage_limit_still_stops_the_schedule(self):
        schedule = self.manifest["design"]["schedule"]
        ok = self.call_events(self.MODEL, text=None)
        for what, calls, violation in (
            ("a real second model", [ok, self.call_events("another-model")], None),
            ("another synthetic message", [ok, self.call_events(text="API Error: 500")], None),
            ("the limit in an earlier call", [self.call_events(), ok], None),
            ("a violation of another call", [ok, self.call_events()], 1),
            # Codex on #542: every synthetic message must be the limit, and
            # the session the one asked for
            ("another synthetic message beside the limit",
             [ok, self.call_events(also=["API Error: 500 overloaded"])], None),
            ("a session not the one asked for", [ok, self.call_events(session="sid-other")],
             None),
        ):  # fmt: skip
            with self.subTest(what):
                self.setUp()
                files = self.limited_run(schedule[0], calls, violation)
                code, err = self.generate(self.ran)
                self.assertEqual((code, self.ids()), (1, []))
                self.assertIn("records an integrity violation: candidate model_mismatch", err)
                sealed = json.loads((self.tmp / "out" / "runs" / schedule[0] / "outcome.json")
                                    .read_text())  # fmt: skip
                given = {**files, "manifest.json": json.dumps({"candidate_model": self.MODEL}),
                         "outcome.json": json.dumps(sealed)}  # fmt: skip
                self.assertIs(self.limit_of(given), False)

    SPENT = (
        "stream error: stream disconnected before completion: Your API key has reached "
        "its configured spend limit. Update your limit at https://example.invalid/."
    )

    def ended_on(self, said, kind="error", status="terminal", role="supervisor_call", asked="x"):
        """A run's sealed dialogue whose last call's raw events hold `said` in
        an event of `kind`, the exchange ended `status` (revision 12); each
        line written as the adapter and codex write it, U+2028 unescaped."""
        call = {"error": "error_result", "raw_events": "/x/dialogue/raw/002-01-call.jsonl"}
        other = {"error": None, "raw_events": "/x/dialogue/raw/002-01-other.jsonl"}
        attempt = {"attempt": 1, role: call,
                   ({"client_call", "supervisor_call"} - {role}).pop(): other}  # fmt: skip
        events = [{"type": "thread.started"}, {"type": kind, "message": said}]
        exchange = {"question_id": "B002", "asked": asked, "client": {"status": status},
                    "attempts": [attempt]}  # fmt: skip
        line = lambda record: json.dumps(record, ensure_ascii=False) + "\n"  # noqa: E731
        return {
            "dialogue/exchanges.jsonl": line(exchange),
            "dialogue/raw/002-01-call.jsonl": "".join(line(e) for e in events),
            "dialogue/raw/002-01-other.jsonl": "",
            # the shape run 20 was sealed in (sealed() writes its own)
            "outcome.json": json.dumps({"outcome": "dialogue_ended", "reason": "terminal_error"}),
        }

    def test_a_dialogue_ended_on_the_key_s_spend_limit_is_run_again_once(self):
        # revision 12: run 20 of the ten-task expansion, sealed dialogue_ended
        # under revision 11; its raw events, not its outcome, say the cause
        schedule = self.manifest["design"]["schedule"]
        ended = {"outcome": "dialogue_ended", "reason": "terminal_error"}
        cases = (
            (self.ended_on(self.SPENT), True),  # the Supervisor's call
            (self.ended_on(self.SPENT, role="client_call"), True),  # the Client's
            (self.ended_on(self.SPENT, kind="turn.failed"), True),
            # U+2028 inside a JSON string is no line break
            (self.ended_on(self.SPENT + "\u2028", asked="one\u2028two\u2029three"), True),
            (self.ended_on("stream error: 500 internal server error"), False),
            (self.ended_on(self.SPENT, kind="agent_message"), False),  # not an error
            (self.ended_on(self.SPENT, status="answered"), False),  # not how it ended
        )
        for name, (files, _again) in zip(schedule, cases):
            self.sealed(name, files=files, **ended)
        code, err = self.generate(self.ran)
        self.assertEqual((code, err), (0, ""))
        again = [n[: -len("r1")] + "r2" for n, (_, a) in zip(schedule, cases) if a]
        self.assertEqual(self.ids(), [*again, *schedule[len(cases) :]])

    def limit_of(self, files, seal=True):
        """`outside_limit` of a run directory holding `files` (path to text or
        bytes), with a seal file unless `seal` is false (revision 12)."""
        run_dir = self.limit_dir = Path(tempfile.mkdtemp(dir=self.tmp))
        for rel, data in {**files, **({spec_eval.bundle.SEAL: "{}"} if seal else {})}.items():
            (run_dir / rel).parent.mkdir(parents=True, exist_ok=True)
            write = (
                (run_dir / rel).write_bytes
                if isinstance(data, bytes)
                else (run_dir / rel).write_text
            )
            write(data)
        return spec_eval.outside_limit(run_dir)

    def exchange(self, change):
        """`ended_on(SPENT)` with its exchange changed by `change`."""
        files = self.ended_on(self.SPENT)
        record = json.loads(files["dialogue/exchanges.jsonl"])
        change(record)
        return {**files, "dialogue/exchanges.jsonl": json.dumps(record) + "\n"}

    def test_a_raw_event_line_that_is_no_json_object_is_skipped(self):
        # revision 12: the adapter keeps a malformed line in the raw events;
        # it is skipped, as `proc.read_events` skips it, and the rest is read
        files = self.ended_on(self.SPENT)
        raw = "dialogue/raw/002-01-call.jsonl"
        for odd, spent in (
            ("not json\n{\n", True),
            ('[1]\n"x"\n7\nnull\n', True),  # JSON, but no object
        ):
            with self.subTest(odd=odd):
                self.assertIs(self.limit_of({**files, raw: odd + files[raw]}), spent)
        self.assertIs(self.limit_of({**files, raw: "not json\n[1]\n"}), False)

    def test_odd_sealed_content_is_no_outside_limit_and_never_raises(self):
        # revision 12: whatever a sealed run holds, the walk reads it without
        # raising; anything missing or odd is no limit outside the run
        files = self.ended_on(self.SPENT)
        log, raw = "dialogue/exchanges.jsonl", "dialogue/raw/002-01-call.jsonl"
        call = lambda change: self.exchange(  # noqa: E731
            lambda r: change(r["attempts"][-1]["supervisor_call"])
        )
        infra = lambda **o: json.dumps({"outcome": "infrastructure", **o})  # noqa: E731
        cases = {
            "the spent run itself": (files, True),
            "no seal": (files, None),
            "no exchange log": ({raw: files[raw]}, False),
            "an empty exchange log": ({**files, log: ""}, False),
            "an exchange log of blank lines": ({**files, log: "\n\n"}, False),
            "an exchange log with a malformed line": ({**files, log: files[log] + "{\n"}, False),
            "an exchange log with a line no object": ({**files, log: files[log] + "[]\n"}, False),
            "no client": (self.exchange(lambda r: r.pop("client")), False),
            "a client no object": (self.exchange(lambda r: r.update(client="terminal")), False),
            "no attempts": (self.exchange(lambda r: r.pop("attempts")), False),
            "no attempt": (self.exchange(lambda r: r.update(attempts=[])), False),
            "attempts no list": (self.exchange(lambda r: r.update(attempts="x")), False),
            "an attempt no object": (self.exchange(lambda r: r.update(attempts=[5])), False),
            "a call no object": (
                self.exchange(lambda r: r["attempts"][-1].update(supervisor_call="x")),
                False,
            ),
            "no raw events named": (call(lambda c: c.pop("raw_events")), False),
            "raw events no path": (call(lambda c: c.update(raw_events=5)), False),
            "no raw file": ({k: v for k, v in files.items() if k != raw}, False),
            "an empty raw file": ({**files, raw: ""}, False),
            "no outcome": ({}, False),
            "an outcome not JSON": ({"outcome.json": "{"}, False),
            "an outcome not UTF-8": ({"outcome.json": b"\xff\xfe"}, False),
            "an outcome no object": ({"outcome.json": "[]"}, False),
            "an outcome without keys": ({"outcome.json": "{}"}, False),
            "infrastructure without a reason": ({"outcome.json": infra()}, False),
            "an empty error": (
                {"outcome.json": infra(reason="CalledProcessError"), "error.txt": ""},
                False,
            ),
            "an error of blank lines": (
                {"outcome.json": infra(reason="CalledProcessError"), "error.txt": "\n\n"},
                False,
            ),
        }
        for what, (given, expected) in cases.items():
            with self.subTest(what):
                self.assertIs(self.limit_of(given, seal=expected is not None), bool(expected))

    def test_odd_candidate_calls_are_no_usage_limit_and_never_raise(self):
        # revision 13: the usage-limit rule reads sealed raw events as the
        # adapter does; whatever they hold, it does not raise
        raw, model = "raw/claude/001.jsonl", json.dumps({"candidate_model": self.MODEL})
        limited = self.call_events()
        line = lambda e: json.dumps(e) + "\n"  # noqa: E731
        synthetic = lambda c: line({"type": "assistant", "message": {  # noqa: E731
            "model": "<synthetic>", "content": c}})  # fmt: skip
        asked = json.dumps([{"requested_session_id": "sid-1"}])
        cases = {
            "the usage limit itself": ({"manifest.json": model, raw: limited}, True),
            "no session in the events": (
                {"manifest.json": model, raw: self.call_events(session=None)}, True),
            "another session in the events": (
                {"manifest.json": model, raw: self.call_events(session="sid-other")}, False),
            "another synthetic message beside it": (
                {"manifest.json": model, raw: self.call_events(also=["API Error: 500"])},
                False),
            "no calls record": ({"manifest.json": model, raw: limited, "calls.json": None},
                                False),
            "a calls record not JSON": (
                {"manifest.json": model, raw: limited, "calls.json": "{"}, False),
            "a calls record no list": (
                {"manifest.json": model, raw: limited, "calls.json": "{}"}, False),
            "a calls record of another count": (
                {"manifest.json": model, raw: limited,
                 "calls.json": json.dumps([{"requested_session_id": "sid-1"}] * 2)}, False),
            "no session asked, none named": (
                {"manifest.json": model, raw: self.call_events(session=None),
                 "calls.json": "[{}]"}, False),
            "a call record no object": (
                {"manifest.json": model, raw: limited, "calls.json": "[5]"}, False),
            "no session asked": ({"manifest.json": model, raw: limited, "calls.json": "[{}]"},
                                 False),
            "a session asked no string": (
                {"manifest.json": model, raw: limited,
                 "calls.json": json.dumps([{"requested_session_id": 5}])}, False),
            "malformed lines beside it": ({"manifest.json": model, raw: "{\n[1]\n" + limited},
                                          True),
            "a message no object beside it": (
                {"manifest.json": model, raw: line({"message": "x"}) + limited}, True),
            "an odd modelUsage beside it": (
                {"manifest.json": model, raw: limited + line({"type": "result",
                                                               "modelUsage": 5})}, True),
            "a real model in modelUsage": (
                {"manifest.json": model, raw: limited + line({"type": "result",
                                                               "modelUsage": ["x-model"]})},
                False),
            "no manifest": ({raw: limited}, False),
            "a manifest no object": ({"manifest.json": "[]", raw: limited}, False),
            "a manifest not JSON": ({"manifest.json": "{", raw: limited}, False),
            "a candidate model no string": (
                {"manifest.json": json.dumps({"candidate_model": 5}), raw: limited}, False),
            "a candidate model a list": (
                {"manifest.json": json.dumps({"candidate_model": []}), raw: limited}, False),
            "no candidate call": ({"manifest.json": model}, False),
            "an empty call": ({"manifest.json": model, raw: ""}, False),
            "a call of malformed lines": ({"manifest.json": model, raw: "{\n[1]\nnull\n"},
                                          False),
            "a call not UTF-8": ({"manifest.json": model, raw: b"\xff\xfe\n"}, False),
            "synthetic content no list": ({"manifest.json": model, raw: synthetic(5)}, False),
            "synthetic content of odd blocks": (
                {"manifest.json": model, raw: synthetic([None, 5, {"text": 7}])}, False),
        }  # fmt: skip
        for what, (given, expected) in cases.items():
            with self.subTest(what):
                legacy = {"outcome": "agent_failed", "reason": "model_mismatch",
                          "integrity_violations": [{"role": "candidate", "call": 1,
                                                    "class": "model_mismatch"}]}  # fmt: skip
                given = {"calls.json": asked, "outcome.json": json.dumps(legacy), **given}
                given = {k: v for k, v in given.items() if v is not None}
                self.assertIs(self.limit_of(given), expected)
                self.assertIs(spec_eval.usage_limited(self.limit_dir), expected)

    def test_a_boundary_violation_is_never_re_run_whatever_its_cause(self):
        # Codex on #542: each outside cause is granted only for the outcome
        # its limit gives a run; a boundary violation stands, whatever the
        # raw events or the error hold
        first = self.manifest["design"]["schedule"][0]
        r2 = first[: -len("r1")] + "r2"
        bounded = {"outcome": "boundary_violation", "reason": "workspace_changed"}
        limited = {"raw/claude/001.jsonl": self.call_events(),
                   "calls.json": json.dumps([{"requested_session_id": "sid-1"}])}  # fmt: skip
        for what, kw, aside in (
            ("the spend limit", {"files": self.ended_on(self.SPENT)}, False),
            ("the usage limit", {"files": limited}, False),
            ("the evaluator's quota", {"ended_as": "infrastructure"}, False),
            ("the network pool", {"error": self.NETWORK, "ended_as": "infrastructure"}, False),
            ("a run set aside", {}, True),
        ):
            with self.subTest(what):
                self.setUp()
                if aside:
                    self.edit("manifest.json", lambda m: m["execution_freeze"].update(
                        set_aside=[{"run_id": first}]))  # fmt: skip
                self.sealed(first, belongs={"candidate_model": self.MODEL}, **bounded, **kw)
                code, err = self.generate(self.ran)
                self.assertEqual((code, err, r2 in self.ids()), (0, "", False))
                self.assertIsNone(spec_eval.cause(self.tmp / "out" / "runs" / first))
        # and the usage limit's violation is waived for its own shape only
        self.setUp()
        violation = [{"role": "candidate", "call": 1, "class": "model_mismatch"}]
        self.sealed(first, belongs={"candidate_model": self.MODEL}, files=limited,
                    integrity_violations=violation, **bounded)  # fmt: skip
        code, err = self.generate(self.ran)
        self.assertEqual((code, self.ids()), (1, []))
        self.assertIn("records an integrity violation", err)

    def test_a_run_set_aside_is_run_once_more_under_the_next_id(self):
        # revision 12: runs in flight when the operator stopped the driver, moved
        # out of --out unsealed: an r1 and the r2 of a run ended on an outside limit
        schedule = self.manifest["design"]["schedule"]
        self.sealed(schedule[0], outcome="infrastructure", reason="QuotaExhausted")
        r2 = schedule[0][: -len("r1")] + "r2"
        aside = [{"run_id": r2}, {"run_id": schedule[2]}]
        self.edit("manifest.json", lambda m: m["execution_freeze"].update(set_aside=aside))
        code, err = self.generate(self.ran)
        self.assertEqual((code, err), (0, ""))
        r3 = schedule[0][: -len("r1")] + "r3"
        again = schedule[2][: -len("r1")] + "r2"
        self.assertEqual(self.ids(), [r3, schedule[1], again, *schedule[3:]])
        # revision 13: once for each cause. r3 ends on the cause r1 ended on,
        # and is not run again; the other's r2 on a new one, and it is
        for name in (r3, again):
            self.sealed(name, outcome="infrastructure", reason="QuotaExhausted")
        code, err = self.generate(self.ran)
        r3_other = schedule[2][: -len("r1")] + "r3"
        self.assertEqual((code, self.ids()), (0, [schedule[1], r3_other, *schedule[3:]]))

    PARALLEL = {"workers": 2, "disk_floor_gib": 30, "judgments_in_flight": 2}

    def parallel(self, outcomes, admit=lambda *a: None, workers=2, judging=2, slow=0.03):
        """`generate` with `workers` > 1 (revision 9): each run sleeps a little,
        ends as `outcomes` says (default completed) and is judged by a stub;
        returns (code, stderr, judged, most in flight at once)."""
        lock, flying, most, judged = threading.Lock(), set(), [0], []

        def run(spec, seen):
            with lock:
                flying.add(spec["run_id"])
                most[0] = max(most[0], len(flying))
            time.sleep(0.05 * (1 + int(spec["run_id"][:2]) % 3))
            with lock:
                flying.discard(spec["run_id"])
            return {**self.ran(spec, seen), "artifact_files": 1,
                    "outcome": outcomes.get(spec["run_id"], "completed")}  # fmt: skip

        def judged_by(run_dir, *a, explicit=False, **kw):
            judged.append((Path(run_dir).name, explicit))
            time.sleep(slow)
            if outcomes.get(Path(run_dir).name) == "boundary_violation":
                raise spec_eval.judge.Refused("a boundary violation is not judged")
            d = self.tmp / "j" / Path(run_dir).name / "record"
            d.mkdir(parents=True)
            (d / "manifest.json").write_text(
                json.dumps({"status": "valid", "integrity_violation": False, "error": None})
            )
            return d.parent

        with (
            mock.patch.object(spec_eval, "admit", admit),
            mock.patch.object(spec_eval.judge, "judge", judged_by),
        ):
            limits = {**self.PARALLEL, "workers": workers, "judgments_in_flight": judging}
            code, err = self.generate(run, limits=limits)
        return code, err, judged, most[0]

    def test_workers_start_the_runs_in_the_schedule_s_order_and_judge_each(self):
        schedule = self.manifest["design"]["schedule"]
        ended = {schedule[1]: "dialogue_ended", schedule[2]: "boundary_violation"}
        code, err, judged, most = self.parallel(ended)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(sorted(self.ids()), schedule)  # every one, each once
        self.assertEqual(most, 2)  # two at once, never more
        # judged by the one rule: --explicit when it did not complete, a
        # boundary violation never
        self.assertEqual(
            sorted(judged),
            sorted((r, r == schedule[1]) for r in schedule if r != schedule[2]),
        )
        events = [
            json.loads(x)
            for x in (self.tmp / "out" / "parallel.jsonl").read_text().split("\n")
            if x
        ]
        self.assertEqual([e["id"] for e in events if e["event"] == "start"], schedule)
        self.assertTrue(all(len(e["runs_in_flight"]) <= 2 for e in events))

    def test_judgments_in_flight_are_capped_and_the_rest_wait_their_turn(self):
        schedule = self.manifest["design"]["schedule"]
        # a judgment slower than a run: sealed runs queue up behind it
        code, err, judged, _ = self.parallel({}, workers=3, judging=1, slow=0.25)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(sorted(r for r, _ in judged), schedule)  # every one, in the end
        log = (self.tmp / "out" / "parallel.jsonl").read_text().splitlines()
        events = [json.loads(line) for line in log]
        self.assertEqual(max(len(e["judgments_in_flight"]) for e in events), 1)
        starts = [e["id"] for e in events if e["event"] == "judgment start"]
        ends = [e["id"] for e in events if e["event"] == "run end"]
        self.assertEqual(starts, ends)  # judged in the order the runs were sealed

    def test_a_stop_condition_admits_nothing_more_and_lets_the_flight_finish(self):
        schedule = self.manifest["design"]["schedule"]
        code, err, judged, _ = self.parallel({schedule[0]: "infrastructure"})
        self.assertEqual(code, 1)
        self.assertIn(f"generate stopped: {schedule[0]} ended as infrastructure", err)
        # run 02 was already in flight: it finished; nothing after it, and no
        # judgment starts once stopped
        self.assertEqual(sorted(self.ids()), schedule[:2])
        self.assertEqual(judged, [])

    def test_a_run_not_admitted_stops_the_schedule(self):
        schedule = self.manifest["design"]["schedule"]
        seen = []

        def admit(out, what, limits, running, judging):
            seen.append((what, sorted(running)))
            return "over" if what != "judgment" and len(seen) > 2 else None

        code, err, _, _ = self.parallel({}, admit=admit)
        self.assertEqual(code, 1)
        self.assertIn(f"generate stopped before {schedule[2]}: over", err)
        self.assertEqual(sorted(self.ids()), schedule[:2])
        arm = [r.rsplit("-", 2)[1] for r in schedule]
        self.assertEqual(seen[:2], [(arm[0], []), (arm[1], [schedule[0]])])

    def test_a_seal_being_written_is_never_read_half_written(self):
        out = self.tmp / "race"
        judgment = out / "judgments" / "J-SEALING"
        (judgment / "record").mkdir(parents=True)
        (judgment / "record" / "manifest.json").write_text("{}\n")
        bundle, real, seen = spec_eval.bundle, open, []

        def paused(path, mode="r", *a, **kw):
            f = real(path, mode, *a, **kw)
            if mode == "x":  # opened, nothing written yet: admission reads now
                seen.append(spec_eval.ledger.calls(out, judging=1))
            return f

        with mock.patch.object(bundle, "open", paused, create=True):
            bundle.seal(judgment)
        self.assertEqual(seen, [[]])
        self.assertEqual(bundle.verify(judgment), [])  # and it is sealed whole
        # a run in flight that records a cleanup is read once it is sealed
        run = out / "runs" / "IN-FLIGHT"
        run.mkdir(parents=True)
        (run / spec_eval.arms.CLEANUP).write_text('{"le')
        self.assertIsNone(spec_eval.uncleaned(out, {"IN-FLIGHT": "C"}))

    def test_admission_reserves_what_is_in_flight(self):
        out = self.tmp / "admit"
        (out / "runs" / "IN-FLIGHT").mkdir(parents=True)  # started, not sealed
        limits = {
            **{k: 10**9 for k in spec_eval.ledger.LIMITS},
            "run_wall_seconds": 100, "judgment_timeout_seconds": 10,
            "client_questions_per_run": 8, "supervisor_revisions_per_reply": 2,
            "arm_b_turns_per_run": 10, "arm_c_rounds_per_run": 14,
            "pilot_candidate_cost_usd": 20, "pilot_candidate_calls": 30, "disk_floor_gib": 30,
            "reservation": {"candidate_usd": {"A": 0.5, "C": 8.5},
                            "evaluator_tokens": {"A": 0, "C": 300, "judgment": 60}},
        }  # fmt: skip
        admit = spec_eval.admit
        # a directory not named in flight is not as sealed: the ledger refuses
        self.assertIn("the ledger cannot be read", admit(out, "C", limits, {}, 0))
        self.assertIsNone(admit(out, "C", limits, {"IN-FLIGHT": "C"}, 0))  # 8.5 + 8.5 <= 20
        self.assertEqual(
            admit(out, "C", limits, {"IN-FLIGHT": "C", "X": "C"}, 0),
            "the budget pilot_candidate_cost_usd would not hold: 0 used + 25.5 reserved "
            "for 2 in flight and the next C > 20",
        )
        # the counts reserve each run in flight at its worst case: 14 + 14 + 14 > 30
        self.assertIn(
            "pilot_candidate_calls would not hold",
            admit(out, "C", {**limits, "pilot_candidate_cost_usd": 100},
                  {"IN-FLIGHT": "C", "X": "C"}, 0),
        )  # fmt: skip
        with mock.patch.object(
            spec_eval.shutil, "disk_usage", lambda p: mock.Mock(free=29 * 2**30)
        ):
            self.assertEqual(
                admit(out, "A", limits, {"IN-FLIGHT": "C"}, 0),
                "free disk 29.0 GiB is below the 30 GiB floor",
            )
        # a judgment in flight is passed over too, up to the number in flight
        (out / "judgments" / "J-IN-FLIGHT").mkdir(parents=True)
        self.assertIn("the ledger cannot be read", admit(out, "C", limits, {"IN-FLIGHT": "C"}, 0))
        self.assertIsNone(admit(out, "A", limits, {"IN-FLIGHT": "C"}, 1))
        (out / "judgments" / "J-OTHER").mkdir()  # two unsealed, one in flight
        self.assertIn("the ledger cannot be read", admit(out, "A", limits, {"IN-FLIGHT": "C"}, 1))

    def test_an_integrity_violation_stops_the_schedule(self):
        def violated(spec, seen):
            found = [{"role": "client", "call": "B001/1", "class": "model_mismatch"}]
            return {
                **self.ran(spec, seen),
                "outcome": "dialogue_ended",
                "integrity_violations": found,
            }

        code, err = self.generate(violated)
        self.assertEqual((code, self.ids()), (1, self.manifest["design"]["schedule"][:1]))
        self.assertEqual(
            err,
            "generate stopped: 01-FIXTURE-2-A-r1 records an integrity violation: "
            "client model_mismatch\n",
        )

    def test_judge_exits_non_zero_on_an_integrity_violation(self):
        args = mock.Mock(manifest=self.path, upstream=self.tmp, out=self.tmp / "out")
        for error, violation, code in (("model_mismatch", True, 1), ("nonzero_exit", False, 0)):
            directory = self.tmp / error
            (directory / "record").mkdir(parents=True)
            record = {"error": error, "integrity_violation": violation}
            (directory / "record" / "manifest.json").write_text(json.dumps(record))
            with (
                mock.patch.object(spec_eval, "budget", lambda *a: None),
                mock.patch.object(spec_eval.judge, "judge", lambda *a, **kw: directory),
                redirect_stdout(io.StringIO()),
                redirect_stderr(io.StringIO()) as err,
            ):
                self.assertEqual(spec_eval.judge_run(args, self.manifest, {}, "DIGEST"), code)
            self.assertEqual("model_mismatch" in err.getvalue(), violation)

    def test_generate_runs_the_schedule_in_its_order(self):
        code, _ = self.generate(self.ran)
        self.assertEqual(code, 0)
        self.assertEqual(self.ids(), self.manifest["design"]["schedule"])
        # the third run is arm C: its evaluator is there before it and gone after
        self.assertEqual(
            self.seen[2:5],
            ["evaluator started", "03-FIXTURE-2-C-r1", "evaluator removed"],
        )
        self.assertEqual(self.seen.count("evaluator started"), 6)

    def test_a_sealed_run_is_never_run_again(self):
        schedule = self.manifest["design"]["schedule"]
        code, _ = self.generate(self.ran, sealed=schedule[:2])
        self.assertEqual((code, self.ids()), (0, schedule[2:]))

    def test_a_run_directory_that_is_not_sealed_stops_generation(self):
        schedule = self.manifest["design"]["schedule"]
        (self.tmp / "out" / "runs" / schedule[1]).mkdir(parents=True)
        code, err = self.generate(self.ran)
        self.assertEqual((code, self.ids()), (1, schedule[:1]))
        self.assertIn("exists and is not sealed", err)

    def test_the_next_scheduled_run_can_be_named_and_only_it_runs(self):
        schedule = self.manifest["design"]["schedule"]
        code, _ = self.generate(self.ran, sealed=schedule[:4], only=schedule[4])
        self.assertEqual((code, self.ids()), (0, [schedule[4]]))

    def test_a_named_run_that_is_not_the_next_is_refused(self):
        schedule = self.manifest["design"]["schedule"]
        for sealed, named, said in (
            ([], schedule[4], f"which is {schedule[0]}"),  # earlier runs are missing
            (schedule[:2], schedule[1], f"which is {schedule[2]}"),  # already sealed
            (schedule[:2], "13-FIXTURE-9-A-r1", f"which is {schedule[2]}"),  # not scheduled
            (schedule, schedule[3], "every scheduled run is sealed"),
        ):
            with self.subTest(named=named, sealed=len(sealed)):
                self.setUp()
                code, err = self.generate(self.ran, sealed=sealed, only=named)
                self.assertEqual((code, self.ids()), (1, []))
                self.assertIn(f"generate refused: --run {named}", err)
                self.assertIn(said, err)

    def test_a_sealed_run_is_verified_before_it_is_passed_over(self):
        schedule = self.manifest["design"]["schedule"]
        run_dir = self.sealed(schedule[0])
        os.chmod(run_dir / "outcome.json", 0o644)
        (run_dir / "outcome.json").write_text(
            json.dumps({"run_id": schedule[0], "integrity_violations": []})
        )
        for only in (None, schedule[1]):
            code, err = self.generate(self.ran, only=only)
            self.assertEqual((code, self.ids()), (1, []))
            self.assertIn(f"generate stopped: {schedule[0]} is not as it was sealed", err)

    def test_a_sealed_run_with_an_integrity_violation_still_stops_the_schedule(self):
        schedule = self.manifest["design"]["schedule"]
        found = [{"role": "candidate", "call": 1, "class": "model_mismatch"}]
        self.sealed(schedule[0])
        self.sealed(schedule[1], outcome="agent_failed", integrity_violations=found)
        for only in (None, schedule[2]):
            code, err = self.generate(self.ran, only=only)
            self.assertEqual((code, self.ids()), (1, []))
            self.assertEqual(
                err,
                f"generate stopped: {schedule[1]} records an integrity violation: "
                "candidate model_mismatch\n",
            )

    def test_a_sealed_run_of_another_configuration_stops_the_schedule(self):
        schedule = self.manifest["design"]["schedule"]
        for what, belongs in (
            ("another protocol digest", {"protocol_digest": "ANOTHER"}),
            ("another protocol revision", {"protocol_revision": 2}),
            ("another runtime digest", {"runtime_digest": "0" * 64}),
            ("no runtime digest", {"runtime_digest": None}),
            ("neither digest", {"protocol_digest": None, "runtime_digest": None}),
        ):
            with self.subTest(what):
                self.setUp()
                self.sealed(schedule[0])
                self.sealed(schedule[1], belongs=belongs)
                for only in (None, schedule[2]):
                    code, err = self.generate(self.ran, only=only)
                    self.assertEqual((code, self.ids()), (1, []))
                    self.assertEqual(
                        err,
                        f"generate stopped: {schedule[1]} was generated under another protocol "
                        "or runtime configuration\n",
                    )

    def test_a_run_the_execution_freeze_carries_from_an_earlier_revision_stands(self):
        schedule = self.manifest["design"]["schedule"]
        earlier = {"protocol_revision": 2, "protocol_digest": "EARLIER", "runtime_digest": "1" * 64}
        for carries, stands in (
            ([{**earlier, "runs": [schedule[1]]}], True),
            ([{**earlier, "runs": [schedule[0]]}], False),  # it names another run
            ([{**earlier, "protocol_digest": "OTHER", "runs": [schedule[1]]}], False),
            ([{**earlier, "runtime_digest": "2" * 64, "runs": [schedule[1]]}], False),
            ([], False),
        ):
            with self.subTest(carries=carries):
                self.setUp()
                self.edit("manifest.json", lambda m: m["execution_freeze"].update(carries=carries))
                self.sealed(schedule[0])
                self.sealed(schedule[1], belongs=earlier)
                code, err = self.generate(self.ran, only=schedule[2])
                if stands:
                    self.assertEqual((code, self.ids(), err), (0, [schedule[2]], ""))
                else:
                    self.assertEqual((code, self.ids()), (1, []))
                    self.assertIn("was generated under another protocol", err)

    def test_a_sealed_run_with_no_manifest_stops_the_schedule(self):
        schedule = self.manifest["design"]["schedule"]
        run_dir = self.tmp / "out" / "runs" / schedule[0]
        run_dir.mkdir(parents=True)
        record = {"run_id": schedule[0], "integrity_violations": []}
        (run_dir / "outcome.json").write_text(json.dumps(record))
        spec_eval.bundle.seal(run_dir)
        code, err = self.generate(self.ran)
        self.assertEqual((code, self.ids()), (1, []))
        self.assertIn("was generated under another protocol or runtime configuration", err)

    def test_an_infrastructure_outcome_ends_the_invocation_and_a_later_one_goes_on(self):
        schedule = self.manifest["design"]["schedule"]

        def broke(spec, seen):
            return {**self.ran(spec, seen), "outcome": "infrastructure", "reason": "OSError"}

        code, err = self.generate(broke)
        self.assertEqual((code, self.ids()), (1, schedule[:1]))
        self.assertEqual(
            err, f"generate stopped: {schedule[0]} ended as infrastructure (OSError)\n"
        )
        # sealed and valid: the next invocation passes over it, and nothing is
        # retried (an OSError is no limit outside the run: revision 10)
        self.sealed(schedule[0], outcome="infrastructure", reason="OSError")
        code, err = self.generate(self.ran)
        self.assertEqual((code, err, self.ids()), (0, "", schedule[1:]))

    def test_the_pilots_budget_is_asked_before_every_run_and_stops_the_schedule(self):
        schedule = self.manifest["design"]["schedule"]
        asked = []

        def budget(out, what, limits):
            asked.append(what)
            return "the budget pilot_wall_seconds would not hold" if len(asked) == 3 else None

        code, err = self.generate(self.ran, budget=budget)
        self.assertEqual((code, self.ids()), (1, schedule[:2]))
        self.assertEqual(asked, [x.split("-")[-2] for x in schedule[:3]])
        self.assertEqual(
            err,
            f"generate stopped before {schedule[2]}: the budget pilot_wall_seconds would "
            "not hold\n",
        )

    def test_a_sealed_run_is_passed_over_without_asking_the_budget(self):
        schedule = self.manifest["design"]["schedule"]
        asked = []
        self.generate(self.ran, sealed=schedule[:2], budget=lambda *a: asked.append(a[1]))
        self.assertEqual(len(asked), len(schedule) - 2)

    def test_the_reports_current_conditions_are_the_approved_ones(self):
        manifest = json.loads(self.path.read_text())
        approved = manifest["execution_freeze"]
        digest = approved["protocol_digest"]
        self.assertEqual(
            spec_eval.conditions(manifest, digest),
            {
                "rubric_version": spec_eval.judge.RUBRIC_VERSION,
                "judge_model": "fake-evaluator",
                "protocol_digest": approved["protocol_digest"],
                "runtime_digest": approved["runtime_digest"],
            },
        )
        # withdrawn, the digests it named are no one's: nothing is current
        for change in (dict(state="not_established"), dict(approved_by="")):
            withdrawn = json.loads(self.path.read_text())
            withdrawn["execution_freeze"].update(change)
            now = spec_eval.conditions(withdrawn, digest)
            self.assertEqual((now["protocol_digest"], now["runtime_digest"]), (None, None))
        # an approval that no longer holds for the protocol or the runtime
        # configuration makes no judgment current either
        stale = json.loads(self.path.read_text())
        stale["models"]["candidate"]["model_id"] = "another-candidate"
        now = spec_eval.conditions(stale, digest)
        self.assertEqual((now["protocol_digest"], now["runtime_digest"]), (None, None))
        now = spec_eval.conditions(manifest, "0" * 64)
        self.assertEqual((now["protocol_digest"], now["runtime_digest"]), (None, None))
        other = json.loads(self.path.read_text())
        other["protocol_freeze"]["protocol_revision"] += 1
        now = spec_eval.conditions(other, digest)
        self.assertEqual((now["protocol_digest"], now["runtime_digest"]), (None, None))

    def test_a_cleanup_that_failed_refuses_generate_and_judge_until_resolved(self):
        out = self.tmp / "out"
        run_dir = self.sealed("01-FIXTURE-2-A-r1")
        os.chmod(run_dir, 0o755)
        (run_dir / "cleanup.json").write_text('{"left": ["container spec479-x still exists"]}')
        os.chmod(run_dir / spec_eval.bundle.SEAL, 0o644)
        (run_dir / spec_eval.bundle.SEAL).unlink()
        spec_eval.bundle.seal(run_dir)
        said = (
            "runs/01-FIXTURE-2-A-r1/cleanup.json records a cleanup that failed (container "
            "spec479-x still exists): remove what it names by hand, then add "
            f'"runs/01-FIXTURE-2-A-r1/cleanup.json" to {out / spec_eval.RESOLVED}'
        )
        limits = {"run_wall_seconds": 600, "judgment_timeout_seconds": 300}
        for what in ("A", "B", "judgment"):
            self.assertEqual(spec_eval.budget(out, what, limits), said)
        args = mock.Mock(manifest=self.path, upstream=self.tmp, out=out)
        started = []
        with (
            mock.patch.object(spec_eval.judge, "judge", lambda *a, **kw: started.append(a)),
            redirect_stderr(io.StringIO()) as err,
        ):
            self.assertEqual(spec_eval.judge_run(args, self.manifest, limits, "DIGEST"), 1)
        self.assertEqual((started, err.getvalue()), ([], f"judge stopped: {said}\n"))
        # a judgment's record counts the same way
        (out / spec_eval.RESOLVED).write_text('["runs/01-FIXTURE-2-A-r1/cleanup.json"]')
        self.assertIsNone(spec_eval.uncleaned(out))
        record = out / "judgments" / "J-1" / "record"
        record.mkdir(parents=True)
        (record / "cleanup.json").write_text('{"left": ["network spec479-y-net still exists"]}')
        self.assertIn("judgments/J-1/record/cleanup.json records a cleanup that failed",
                      spec_eval.budget(out, "A", limits))  # fmt: skip

    def test_the_budget_is_read_from_what_stands_sealed(self):
        out = self.tmp / "out"
        limits = {
            "run_wall_seconds": 600,
            "pilot_candidate_calls": 1,
            "pilot_wall_seconds": 100000,
        }
        self.assertIsNone(spec_eval.budget(out, "A", limits))
        run_dir = out / "runs" / "01-FIXTURE-2-A-r1"
        run_dir.mkdir(parents=True)
        (run_dir / "usage.json").write_text(json.dumps([USED]))
        self.assertEqual(
            spec_eval.budget(out, "A", limits),
            "the ledger cannot be read: runs/01-FIXTURE-2-A-r1: not sealed",
        )
        spec_eval.bundle.seal(run_dir)
        self.assertIn("pilot_candidate_calls would not hold", spec_eval.budget(out, "A", limits))

    def test_judge_asks_the_budget_before_it_starts_anything(self):
        args = mock.Mock(manifest=self.path, upstream=self.tmp, out=self.tmp / "out")
        started = []
        with (
            mock.patch.object(spec_eval, "budget", lambda out, what, limits: f"no {what}"),
            mock.patch.object(spec_eval.judge, "judge", lambda *a, **kw: started.append(a)),
            redirect_stderr(io.StringIO()) as err,
        ):
            code = spec_eval.judge_run(args, self.manifest, {}, "DIGEST")
        self.assertEqual((code, started, err.getvalue()), (1, [], "judge stopped: no judgment\n"))

    def test_the_ledger_is_printed_without_a_model_or_an_approval(self):
        out = self.tmp / "out"
        run_dir = out / "runs" / "01-FIXTURE-2-A-r1"
        run_dir.mkdir(parents=True)
        (run_dir / "usage.json").write_text(json.dumps([USED]))
        spec_eval.bundle.seal(run_dir)
        self.withdraw()
        code, said, _ = self.main("ledger", "--out", str(out))
        table = json.loads(said)
        self.assertEqual((code, table["pilot_candidate_calls"]["used"]), (0, 1))
        self.assertEqual(table["pilot_wall_seconds"]["used"], 12.5)
        os.chmod(run_dir / "usage.json", 0o644)
        (run_dir / "usage.json").write_text("[]")
        code, said, err = self.main("ledger", "--out", str(out))
        self.assertEqual((code, said), (1, ""))
        self.assertIn("ledger refused: runs/01-FIXTURE-2-A-r1: usage.json: changed", err)

    def test_the_history_is_printed_without_a_model_and_refused_on_a_changed_run(self):
        out = self.tmp / "out"
        (out / "runs").mkdir(parents=True)
        self.withdraw()
        code, said, _ = self.main("history", "--out", str(out))
        self.assertEqual((code, json.loads(said)), (0, {"runs": [], "judgments": []}))
        run_dir = out / "runs" / "01-FIXTURE-2-A-r1"
        run_dir.mkdir()
        (run_dir / "outcome.json").write_text("{}")
        spec_eval.bundle.seal(run_dir)
        os.chmod(run_dir / "outcome.json", 0o644)
        (run_dir / "outcome.json").write_text("[]")
        code, said, err = self.main("history", "--out", str(out))
        self.assertEqual((code, said), (1, ""))
        self.assertIn("history refused: runs/01-FIXTURE-2-A-r1: outcome.json: changed", err)

    def test_the_export_writes_files_without_a_model_and_refuses_a_changed_run(self):
        out = self.tmp / "out"
        (out / "runs").mkdir(parents=True)
        self.withdraw()
        code, said, _ = self.main("export", "--out", str(out), "--to", str(self.tmp / "lf"))
        self.assertEqual((code, json.loads(said)), (0, []))
        self.assertEqual(json.loads((self.tmp / "lf" / "index.json").read_text()), [])
        code, said, err = self.main("export", "--out", str(out), "--to", str(self.tmp / "lf"))
        self.assertEqual((code, said), (1, ""))
        self.assertIn("export refused:", err)
        run_dir = out / "runs" / "01-FIXTURE-2-A-r1"
        run_dir.mkdir()
        (run_dir / "outcome.json").write_text("{}")
        spec_eval.bundle.seal(run_dir)
        os.chmod(run_dir / "outcome.json", 0o644)
        (run_dir / "outcome.json").write_text("[]")
        code, said, err = self.main("export", "--out", str(out), "--to", str(self.tmp / "lf2"))
        self.assertEqual((code, said), (1, ""))
        self.assertIn("export refused: runs/01-FIXTURE-2-A-r1: outcome.json: changed", err)
        self.assertFalse((self.tmp / "lf2").exists())

    def test_only_a_usage_limit_may_be_left_unenforced(self):
        self.edit("limits.json", lambda d: d.update(pilot_evaluator_tokens="not_enforced"))
        self.freeze()
        self.assertEqual(self.refused(), [])
        self.edit("limits.json", lambda d: d.update(pilot_judgments="not_enforced"))
        self.freeze()
        self.assertEqual(
            self.refused(),
            ["limit pilot_judgments may not be left unenforced: only a usage limit may"],
        )

    def test_the_dialogue_is_made_by_the_runs_setup(self):
        self.generate(self.ran)
        arms_of = [x.split("-")[-2] for x in self.manifest["design"]["schedule"]]
        self.assertEqual(self.dialogues, ["DIALOGUE" if a in "BC" else None for a in arms_of])

    def test_a_directory_that_holds_another_run_stops_the_schedule(self):
        schedule = self.manifest["design"]["schedule"]
        self.sealed(schedule[0], run_id=schedule[5])
        code, err = self.generate(self.ran)
        self.assertEqual((code, self.ids()), (1, []))
        self.assertIn(f"the directory of {schedule[0]} holds another run", err)

    def test_the_evaluators_container_is_removed_when_a_run_breaks(self):
        def broke(spec, seen):
            raise OSError("the sandbox broke")

        schedule = self.manifest["design"]["schedule"]
        with self.assertRaises(OSError):
            self.generate(broke, sealed=schedule[:2])  # the third run is arm C
        self.assertEqual(self.seen, ["evaluator started", "evaluator removed"])

    def test_the_entry_points_have_no_switch_for_a_scripted_cli(self):
        source = (CODE / "spec_eval.py").read_text()
        self.assertNotIn("sandbox.Local(", source)
        self.assertNotIn("fake_cli", source)
        self.assertNotIn("FAKE_CLI", source)
        for cmd in ("generate", "judge"):
            for flag in ("--fake", "--local", "--dry-run", "--no-container"):
                with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                    self.main(cmd, flag)


class TestCommittedManifest(unittest.TestCase):
    """The pilot manifest as committed: frozen, set, and not runnable until approved."""

    PATH = CODE / "manifest.json"

    def setUp(self):
        self.manifest = json.loads(self.PATH.read_text())

    def test_frozen_files_and_limits_match(self):
        problems, _ = spec_eval.frozen_problems(self.manifest, CODE)
        self.assertEqual(problems, [])

    def test_design_is_ten_tasks_thirty_one_runs_once(self):
        d = self.manifest["design"]
        self.assertEqual(
            (d["tasks_count"], d["arms"], d["repetitions"], d["runs"]),
            (10, ["A", "B", "C", "O"], 1, 31),
        )
        # revision 8: the three kept tasks run arm C only, the seven new ones all four
        self.assertEqual(len(d["schedule"]), d["runs"])
        self.assertEqual(3 * 1 + 7 * len(d["arms"]), d["runs"])

    def test_the_limits_are_approved(self):
        limits = json.loads((CODE / self.manifest["limits"]["file"]).read_text())
        self.assertTrue(limits["approved_by"].startswith("Paul Liang, 2026-12-30"))
        digest = spec_eval.protocol_digest(self.manifest, CODE)
        self.assertEqual(digest, self.manifest["protocol_freeze"]["protocol_digest"])
        # every value is set and both approvals stand
        self.assertEqual(spec_eval.refusal(self.manifest, limits, {}, digest), [])
        self.assertEqual(limits["workers"], 4)  # revision 10
        # the per-run limits are revision 7's
        self.assertEqual(
            {k: limits[k] for k in ("process_timeout_seconds", "run_wall_seconds",
                                    "client_questions_per_run", "supervisor_revisions_per_reply",
                                    "recommendation_requests_per_question", "arm_b_turns_per_run",
                                    "arm_c_rounds_per_run", "judgment_timeout_seconds",
                                    "infrastructure_retries_per_run")},
            {"process_timeout_seconds": 1800, "run_wall_seconds": 7200,
             "client_questions_per_run": 8, "supervisor_revisions_per_reply": 2,
             "recommendation_requests_per_question": 1, "arm_b_turns_per_run": 10,
             "arm_c_rounds_per_run": 14, "judgment_timeout_seconds": 900,
             "infrastructure_retries_per_run": 0},
        )  # fmt: skip

    def test_the_container_settings_are_the_accepted_ones(self):
        c = self.manifest["containers"]
        self.assertEqual(
            {role: {k: c[role][k] for k in keys} for role, keys in spec_eval.CONTAINER.items()},
            {
                "candidate": {
                    "images": {
                        "SWECLAR-013": "sha256:c774db9097693cded780664e6b1105dd29"
                        "7d1428b99554ce3486fda0f775e655",
                        "SWECLAR-005": "sha256:43171598730b73a9bc345e56e3ce605d03"
                        "3ad0dfe71748b081b32ff4ccdec0d9",
                        "SWECLAR-020": "sha256:10af7ad03e112f7d91118db17e859f86ca"
                        "2694afa2fd5e8367b003137bbdc49c",
                        "SWECLAR-035": "sha256:77dea0f092394743b1620c3c714af5a398"
                        "7317cbb447350571168e0eeef5caef",
                        "SWECLAR-021": "sha256:3f494226009ed09ca529b1c42f2c78330265"
                        "e93cc9f405bb0426d8945a2adf30",
                        "SWECLAR-038": "sha256:14c9068b93a1d4b368e0a8951588b4c1eb7c"
                        "8ea3f1c8552efe20f025d9400aa9",
                        "SWECLAR-002": "sha256:9a6fc9228fe6ef6af61b5fd2d0bd66e8eb85"
                        "c81db6fd5e4e6907888202f0bbdd",
                        "SWECLAR-074": "sha256:bd7794771844cb00dc72203e2d4b8b358ae3"
                        "91e756425d0e75abb97da95580d8",
                        "SWECLAR-050": "sha256:4e1a4bdc534c87934692d911aabb19c1bd18"
                        "b027917b0a49bc5589f76a810597",
                        "SWECLAR-009": "sha256:39dbbdfd2ade74b7fffbd925318662b9039d"
                        "0c6199a0afb06d397af62986d742",
                    },
                    "cli": ["claude"],
                    "extra_args": ["--dangerously-skip-permissions"],
                    "network": "spec479-outside",
                    "allow": ["api.anthropic.com:443"],
                    "credential_env": "ANTHROPIC_API_KEY",
                },
                "evaluator": {
                    "image": "sha256:f9f60e2df295e026a86da8547b58c83e34"
                    "bc48433456518d9ddd19bca835fac2",
                    "cli": ["codex"],
                    "network": "spec479-outside",
                    "allow": ["api.openai.com:443"],
                    "credential_env": "CODEX_API_KEY",
                },
            },
        )
        evaluator = self.manifest["models"]["evaluator"]
        self.assertIs(evaluator["confirmed"], True)
        self.assertIn("2026-12-20", evaluator["confirmed_by"])
        # revision 7: Sonnet 5.5, confirmed by the live calls P0a and P1
        candidate = self.manifest["models"]["candidate"]
        self.assertIs(candidate["confirmed"], True)
        self.assertIn("2026-12-24, P0a and P1", candidate["confirmed_by"])
        for role in ("candidate", "evaluator"):
            self.assertIsNone(self.manifest["models"][role]["reasoning"])
        self.assertEqual(
            [self.manifest["models"][r]["model_id"] for r in ("candidate", "evaluator")],
            ["claude-sonnet-5-5", "gpt-6-sol"],
        )

    def test_arm_c_runs_the_plugin_at_v2_29_0_and_nothing_of_the_forge(self):
        plugin = self.manifest["pins"]["plugin"]
        # revision 8: the tag's merge commit, not a later main
        self.assertEqual(
            (plugin["version"], plugin["tag"], plugin["commit"]),
            ("2.29.0", "v2.29.0", "895c54fb146d4876bb10e360c93cd61f49f4e1d1"),
        )
        frozen = self.manifest["frozen_files"]
        for name in ("rubric-v0.md", "judge.py", "arms.py", "drive_c.py", "native.py"):
            self.assertIn(name, frozen)
        # revision 6: arm C runs no forge, no holder and no config block
        for name in ("holder.py", "arm_c_config.json", "../../replay/forge-stub/gh"):
            self.assertNotIn(name, frozen)
        self.assertEqual([f for f in frozen if f.startswith("../hil-bench/")], [])

    def test_every_module_a_frozen_file_imports_from_beside_it_is_frozen(self):
        frozen = self.manifest["frozen_files"]
        for rel in [f for f in frozen if f.endswith(".py")]:
            tree = ast.parse((CODE / rel).read_text())
            names = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
            names |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
            for module in sorted(names):
                beside = Path(rel).parent / f"{module}.py"
                if (CODE / beside).is_file():
                    self.assertIn(beside.as_posix(), frozen, f"{rel} imports {module}")

    def test_the_execution_freeze_is_established_and_approved(self):
        self.assertEqual(self.manifest["protocol_freeze"]["state"], "established")
        self.assertEqual(self.manifest["protocol_freeze"]["protocol_revision"], 13)
        execution = self.manifest["execution_freeze"]
        self.assertEqual(
            (
                execution["state"],
                execution["approved_by"].startswith("Paul Liang, 2026-12-30"),
                execution["protocol_revision"],
                execution["protocol_digest"],
                execution["runtime_digest"],
            ),
            (
                "established",
                True,
                13,
                spec_eval.protocol_digest(self.manifest, CODE),
                spec_eval.runtime_digest(self.manifest),
            ),
        )
        # revision 13 carries revision 8's four sealed runs, revision 9's
        # thirteen, revision 11's four and revision 12's eleven, each by the
        # digests they were generated under, and sets aside the four the
        # operator's stop left
        self.assertEqual(
            execution["carries"],
            [
                {
                    "protocol_revision": 8,
                    "protocol_digest": "6318b7dfdb0fc3d27ab7d85fbe8c567976dc5042"
                    "b5d670e066b5c66b5ea92d4c",
                    "runtime_digest": "aaa42b9a6109f4cb3a16b45569b780e8f86eaab6"
                    "96d265ddf70090536f463cce",
                    "runs": self.manifest["design"]["schedule"][:4],
                },
                {
                    "protocol_revision": 9,
                    "protocol_digest": "387f1c4e9410167c691dbbd1d6c62bf670ecd385"
                    "f2e93ebba44d9f6621b0dea6",
                    "runtime_digest": "aaa42b9a6109f4cb3a16b45569b780e8f86eaab6"
                    "96d265ddf70090536f463cce",
                    "runs": self.manifest["design"]["schedule"][4:17],
                },
                {
                    "protocol_revision": 11,
                    "protocol_digest": "ec524c788129115f925b40788b650f209bcd4cac"
                    "8f0c4c09956b1f9ab4133327",
                    "runtime_digest": "aaa42b9a6109f4cb3a16b45569b780e8f86eaab6"
                    "96d265ddf70090536f463cce",
                    "runs": [
                        "15-SWECLAR-009-C-r2",
                        *self.manifest["design"]["schedule"][17:20],
                    ],
                },
                {
                    "protocol_revision": 12,
                    "protocol_digest": "3312317190f41d4cdd127e16ab90c114c87382a3"
                    "7c93319fe409fc9764c5de03",
                    "runtime_digest": "aaa42b9a6109f4cb3a16b45569b780e8f86eaab6"
                    "96d265ddf70090536f463cce",
                    "runs": [
                        "06-SWECLAR-050-C-r3",
                        "17-SWECLAR-035-C-r3",
                        "20-SWECLAR-002-B-r2",
                        "21-SWECLAR-002-A-r2",
                        "22-SWECLAR-002-C-r2",
                        *self.manifest["design"]["schedule"][22:28],
                    ],
                },
            ],
        )
        self.assertEqual(
            spec_eval.set_aside(self.manifest),
            [
                "06-SWECLAR-050-C-r2",
                "17-SWECLAR-035-C-r2",
                *self.manifest["design"]["schedule"][20:22],
            ],
        )

    def test_the_task_selection_is_approved_and_frozen_over(self):
        self.assertEqual(spec_eval.selection_problems(self.manifest, CODE), [])
        selection = json.loads((CODE / "task-selection.json").read_text())
        kept = ["SWECLAR-013", "SWECLAR-005", "SWECLAR-020"]
        new = ["SWECLAR-035", "SWECLAR-021", "SWECLAR-038", "SWECLAR-002", "SWECLAR-074",
               "SWECLAR-050", "SWECLAR-009"]  # fmt: skip
        self.assertEqual([t["id"] for t in selection["tasks"]], kept + new)
        self.assertEqual(
            {t["id"]: t.get("arms") for t in selection["tasks"]},
            {**{k: ["C"] for k in kept}, **{n: None for n in new}},
        )
        self.assertTrue(selection["approved_by"].startswith("Paul Liang, 2026-12-29"))
        self.assertEqual(
            [(e["task"], e["unit"], e["kind"], e["judgment"]) for e in selection["judgment_scope"]],
            [
                ("SWECLAR-013", "RU-002", "undefined_behaviour", "excluded"),
                ("SWECLAR-020", "RU-004", "known_tension", "normal"),
            ],
        )
        schedule = self.manifest["design"]["schedule"]
        self.assertEqual(len(schedule), 31)
        self.assertEqual(
            sorted(r[3:] for r in schedule if r[3:14] in kept), sorted(f"{k}-C-r1" for k in kept)
        )


# a stand-in for `docker` on PATH: its argv, one JSON line each, into STUB_LOG
# when set; it prints "other" for an image of zeros, else its CLI's name
STUB = """#!/bin/sh
if [ -n "${STUB_LOG:-}" ]; then
    python3 -c 'import json, sys; print(json.dumps(sys.argv[1:]))' "$@" >> "$STUB_LOG"
fi
for a in "$@"; do last2=$prev; prev=$a; done
case "$*" in *sha256:0000*) echo other;; *) echo "stub 1.0 ($last2)";; esac
"""


class TestVersionWrappers(unittest.TestCase):
    """containers/claude-version.sh and codex-version.sh: `generate --claude`
    and `--codex` point at them, so the version check reads the pinned
    images' CLIs. No docker here: a stub stands in for it."""

    IMAGES = {"T-2": "sha256:" + "b" * 64, "T-1": "sha256:" + "a" * 64}
    EVALUATOR = "sha256:" + "c" * 64

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="spec-eval-wrap-"))
        (self.tmp / "containers").mkdir()
        for name in ("claude-version.sh", "codex-version.sh"):
            shutil.copy2(CODE / "containers" / name, self.tmp / "containers" / name)
        self.write(self.IMAGES, self.EVALUATOR)
        stub = self.tmp / "bin" / "docker"
        stub.parent.mkdir()
        stub.write_text(STUB)
        stub.chmod(0o755)
        self.log = self.tmp / "docker.log"
        self.env = {**os.environ, "PATH": f"{stub.parent}:{os.environ['PATH']}",
                    "STUB_LOG": str(self.log)}  # fmt: skip

    def write(self, images, evaluator, cli=("claude",)):
        containers = {
            "candidate": {"images": images, "cli": list(cli)},
            "evaluator": {"image": evaluator, "cli": ["codex"]},
        }
        (self.tmp / "manifest.json").write_text(json.dumps({"containers": containers}))

    def run_wrapper(self, name, *args):
        done = subprocess.run([str(self.tmp / "containers" / name), *args], env=self.env,
                              capture_output=True, text=True)  # fmt: skip
        calls = (
            [json.loads(x) for x in self.log.read_text().splitlines()] if self.log.exists() else []
        )
        return done, calls

    def test_any_argument_but_version_is_refused_and_runs_nothing(self):
        for name in ("claude-version.sh", "codex-version.sh"):
            for args in ((), ("-p", "hi"), ("--version", "x"), ("--help",), ("--version=1",)):
                with self.subTest(name=name, args=args):
                    done, calls = self.run_wrapper(name, *args)
                    self.assertEqual(done.returncode, 2)
                    self.assertIn("only --version is accepted", done.stderr)
                    self.assertEqual((done.stdout, calls), ("", []))

    def test_claude_runs_each_pinned_candidate_image_by_the_manifest_s_ids(self):
        done, calls = self.run_wrapper("claude-version.sh", "--version")
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(done.stdout, "stub 1.0 (claude)\n")
        self.assertEqual([c[-3] for c in calls], [self.IMAGES["T-1"], self.IMAGES["T-2"]])
        for c in calls:
            name = c[c.index("--name") + 1]
            self.assertRegex(name, r"^spec479-version-[0-9a-f]{12}$")
            self.assertEqual(
                c[:9] + c[10:],
                ["run", "--rm", "--network", "none", "--user", "1000:1000",
                 "--platform", "linux/amd64", "--name", c[-3], "claude", "--version"],
            )  # fmt: skip
        self.assertNotEqual(calls[0][9], calls[1][9])
        # a re-pin is read, never a stale id: the ids and the CLI are the manifest's
        self.log.unlink()
        self.write({"T-9": "sha256:" + "d" * 64}, self.EVALUATOR, cli=("cl", "-x"))
        done, calls = self.run_wrapper("claude-version.sh", "--version")
        self.assertEqual(done.returncode, 0)
        self.assertEqual([c[-4:] for c in calls], [["sha256:" + "d" * 64, "cl", "-x", "--version"]])

    def test_codex_runs_the_pinned_evaluator_image_by_the_manifest_s_id(self):
        done, calls = self.run_wrapper("codex-version.sh", "--version")
        self.assertEqual((done.returncode, done.stdout), (0, "stub 1.0 (codex)\n"))
        (c,) = calls
        self.assertRegex(c[7], r"^spec479-version-[0-9a-f]{12}$")
        self.assertEqual(
            c[:7] + c[8:],
            ["run", "--rm", "--network", "none", "--user", "1000:1000", "--name",
             self.EVALUATOR, "codex", "--version"],
        )  # fmt: skip
        self.log.unlink()
        self.write(self.IMAGES, "sha256:" + "e" * 64)
        self.assertEqual(
            self.run_wrapper("codex-version.sh", "--version")[1][0][8], "sha256:" + "e" * 64
        )

    def test_a_tag_or_no_image_is_refused(self):
        self.write({"T-1": "spec479-candidate:latest"}, "spec479-evaluator:latest")
        for name in ("claude-version.sh", "codex-version.sh"):
            done, calls = self.run_wrapper(name, "--version")
            self.assertEqual((done.returncode, done.stdout, calls), (1, "", []))
            self.assertIn("is not an image id", done.stderr)
        self.write({}, None)
        for name in ("claude-version.sh", "codex-version.sh"):
            done, calls = self.run_wrapper(name, "--version")
            self.assertEqual((done.returncode, done.stdout, calls), (1, "", []))

    def test_candidate_images_that_disagree_are_refused(self):
        self.write({"T-1": "sha256:" + "a" * 64, "T-2": "sha256:" + "0" * 64}, self.EVALUATOR)
        done, _ = self.run_wrapper("claude-version.sh", "--version")
        self.assertEqual((done.returncode, done.stdout), (1, ""))
        self.assertIn("different versions", done.stderr)

    def test_the_version_check_reads_them(self):
        # what `check` and `generate --claude … --codex …` run, in the
        # child environment spec_eval gives a CLI (PATH, HOME, LANG, TMPDIR)
        wrappers = {
            n: [str(self.tmp / "containers" / f"{n}-version.sh")] for n in ("claude", "codex")
        }
        with mock.patch.dict(os.environ, {"PATH": self.env["PATH"]}):
            versions = spec_eval.cli_versions(wrappers)
        self.assertEqual(versions, {"claude": "stub 1.0 (claude)", "codex": "stub 1.0 (codex)"})


if __name__ == "__main__":
    unittest.main(verbosity=2)

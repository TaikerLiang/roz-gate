#!/usr/bin/env python3
"""The pilot manifest's preflight and the `generate` refusal (#479).

    python3 tests/test_manifest.py

No model, no network, no container. `tests/fixtures/` is a made-up manifest
(invented task ids, approved limits, confirmed models) that passes; each test
copies it, breaks one thing and expects `check` or `generate` to say so. The
CLIs are the scripted fakes; the plugin pin is a commit of a throwaway
repository.
"""

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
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

    def main(self, cmd):
        argv = ["spec_eval.py", cmd, "--manifest", str(self.path)]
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
    def test_approved_and_confirmed_is_not_refused_but_not_implemented(self):
        self.assertEqual(self.refused(), [])
        code, _, err = self.main("generate")
        self.assertEqual(code, 1)
        self.assertIn("not implemented in this PR", err)
        self.assertNotIn("refused", err)

    def test_no_execution_freeze_refuses_generate(self):
        reason = ["execution manifest freeze is not established"]
        self.edit("manifest.json", lambda m: m["execution_freeze"].update(approved_by=""))
        self.assertEqual(self.refused(), reason)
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


class TestCommittedManifest(unittest.TestCase):
    """The pilot manifest as committed: frozen, proposed, and not runnable."""

    PATH = CODE / "manifest.json"

    def setUp(self):
        self.manifest = json.loads(self.PATH.read_text())

    def test_frozen_files_and_limits_match(self):
        problems, _ = spec_eval.frozen_problems(self.manifest, CODE)
        self.assertEqual(problems, [])

    def test_design_is_three_tasks_four_arms_once(self):
        d = self.manifest["design"]
        self.assertEqual(
            (d["tasks_count"], d["arms"], d["repetitions"]), (3, ["A", "B", "C", "O"], 1)
        )
        self.assertEqual(d["runs"], d["tasks_count"] * len(d["arms"]) * d["repetitions"])

    def test_nothing_in_it_is_approved_or_confirmed(self):
        limits = json.loads((CODE / self.manifest["limits"]["file"]).read_text())
        self.assertEqual(limits["approved_by"], "")
        digest = spec_eval.protocol_digest(self.manifest, CODE)
        self.assertEqual(digest, self.manifest["protocol_freeze"]["protocol_digest"])
        reasons = spec_eval.refusal(self.manifest, limits, {}, digest)
        self.assertIn("execution manifest freeze is not established", reasons)
        self.assertIn("limits are proposed, not approved: approved_by is empty", reasons)
        self.assertIn("candidate model is not confirmed by a live preflight", reasons)
        self.assertIn("evaluator model is not confirmed by a live preflight", reasons)

    def test_the_protocol_is_frozen_and_the_execution_manifest_is_not(self):
        self.assertEqual(self.manifest["protocol_freeze"]["state"], "established")
        self.assertEqual(self.manifest["protocol_freeze"]["protocol_revision"], 2)
        execution = self.manifest["execution_freeze"]
        self.assertEqual(
            (
                execution["state"],
                execution["approved_by"],
                execution["protocol_revision"],
                execution["protocol_digest"],
                execution["runtime_digest"],
            ),
            ("not_established", "", None, None, None),
        )

    def test_the_task_selection_is_approved_and_frozen_over(self):
        self.assertEqual(spec_eval.selection_problems(self.manifest, CODE), [])
        selection = json.loads((CODE / "task-selection.json").read_text())
        self.assertEqual(
            [t["id"] for t in selection["tasks"]], ["SWECLAR-013", "SWECLAR-005", "SWECLAR-020"]
        )
        self.assertEqual(
            [(e["task"], e["unit"], e["kind"], e["judgment"]) for e in selection["judgment_scope"]],
            [
                ("SWECLAR-013", "RU-002", "undefined_behaviour", "excluded"),
                ("SWECLAR-020", "RU-004", "known_tension", "normal"),
            ],
        )
        self.assertEqual(len(self.manifest["design"]["schedule"]), 12)


if __name__ == "__main__":
    unittest.main(verbosity=2)

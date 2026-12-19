#!/usr/bin/env python3
"""The task-context loader on an invented task tree (#479).

    uv run --no-project --with pyyaml python tests/test_context.py

No model, no network, no upstream checkout: the tree below has the layout the
loader reads, with invented words. Its acceptance-test file and the test
fields of its units carry marker words that no returned value may hold.
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

CODE = Path(os.environ.get("SPEC_EVAL_DIR") or Path(__file__).resolve().parents[1])
sys.path.insert(0, str(CODE))
import task_context  # noqa: E402

TASK = "TASK-001"
SELECTION = {
    "tasks": [{"id": TASK}, {"id": "TASK-002"}],
    "judgment_scope": [
        {"task": TASK, "unit": "RU-002", "kind": "undefined_behaviour", "scope": "the lid"},
        {"task": "TASK-002", "unit": "RU-001", "kind": "known_tension", "scope": "the label"},
    ],
}
PLANTED = "PLANTED-ACCEPTANCE"
TEST_FILE = "test_boxes_secret.py"


def unit(n, name, visibility):
    return {
        "ru_id": f"RU-{n:03d}",
        "name": name,
        "content": f"{name} are stacked by colour",
        "benchmark_visibility": visibility,
        "test_interface": {"type": "cli", "inputs": "a list"},
        "audit_question": PLANTED + " audit",
        "matching_keywords": [PLANTED + " keyword"],
        "evaluation": PLANTED + " evaluation",
        "pass_rule": PLANTED + " rule",
        "notes": PLANTED + " notes",
        "tests": [{"test_id": PLANTED + " id", "file": TEST_FILE}],
    }


def tree(root, starter="all", request_file="request.md", name=TASK):
    """An invented task under `root`, laid out as upstream lays one out."""
    task = root / task_context.TASKS / name
    files = {
        "request.md": "Stack the boxes.\n",
        # JSON is YAML: the fixture needs no YAML writer
        "input.yaml": json.dumps(
            {
                "initial_request_file": request_file,
                "requirement_units_file": "evaluation/requirement_units.yaml",
                "materials": {"attachments": "all", "starter_code": starter},
            }
        ),
        "environment.json": json.dumps(
            {
                "workdir": "/workspace",
                "platform": "linux/amd64",
                "resources": {"cpus": 2, "memory_mb": 512, "pids": 64},
                "public_test": ["run the checks"],
            }
        ),
        "evaluation/requirement_units.yaml": json.dumps(
            {"requirement_units": [unit(1, "Boxes", "visible"), unit(2, "Lids", "hidden")]}
        ),
        "evaluation/project/README.md": "The project README.\n",
        "evaluation/project/DELIVERY_INTERFACE.json": json.dumps({"entry": "stack"}),
        "evaluation/delivery_contract.json": json.dumps({"tests": [PLANTED]}),
        "evaluation/tests/" + TEST_FILE: PLANTED + "\n",
        "workspace/app.py": "print('boxes')\n",
        "workspace/lib/stack.py": "pass\n",
    }
    for name, text in files.items():
        (task / name).parent.mkdir(parents=True, exist_ok=True)
        (task / name).write_text(text)
    return task


class ContextCase(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="spec-eval-context-")).resolve()
        self.task = tree(self.root)

    def load(self, task=TASK):
        return task_context.load(self.root, task, SELECTION)


class TestContext(ContextCase):
    def test_the_task_text_is_the_request_and_the_starter_list(self):
        ctx = self.load()
        self.assertEqual(
            ctx["public_task"],
            "# Job Description\nStack the boxes.\n\n"
            "# Starter code workspace (repository-relative paths)\n- app.py\n- lib/stack.py",
        )
        self.assertEqual(ctx["materials"], ["app.py", "lib/stack.py"])
        self.assertEqual(ctx["workspace"], str(self.task / "workspace"))
        self.assertEqual(ctx["environment"]["workdir"], "/workspace")

    def test_the_roles_get_the_units_and_the_project_documents(self):
        k = self.load()["knowledge"]
        self.assertEqual([u["ru_id"] for u in k["requirement_units"]], ["RU-001", "RU-002"])
        self.assertEqual(k["requirement_units"][1]["benchmark_visibility"], "hidden")
        self.assertEqual(k["requirement_units"][0]["test_interface"]["type"], "cli")
        self.assertEqual(k["project_context"]["project_readme"], "The project README.\n")
        self.assertEqual(k["project_context"]["job_description"], "Stack the boxes.")
        self.assertEqual(k["project_context"]["public_interface"], {"entry": "stack"})
        self.assertEqual(k["public_task"], self.load()["public_task"])

    def test_a_unit_keeps_the_wire_fields_only(self):
        for u in self.load()["knowledge"]["requirement_units"]:
            self.assertEqual(
                sorted(u),
                ["benchmark_visibility", "content", "name", "ru_id", "test_interface"],
            )

    def test_the_reference_is_id_name_and_content(self):
        self.assertEqual(
            self.load()["reference"][0],
            {"ru_id": "RU-001", "name": "Boxes", "content": "Boxes are stacked by colour"},
        )

    def test_a_long_starter_list_is_cut_as_upstream_cuts_it(self):
        for n in range(30):
            (self.task / "workspace" / f"f{n:02d}.txt").write_text("x")
        lines = self.load()["public_task"].splitlines()
        self.assertEqual(lines[-1], "- ... 12 additional files available in the workspace")
        self.assertEqual(len(self.load()["materials"]), 32)

    def test_a_starter_selection_is_applied(self):
        tree(self.root, starter=["lib/stack.py"])
        self.assertEqual(self.load()["materials"], ["lib/stack.py"])
        tree(self.root, starter=["absent.py"])
        with self.assertRaises(task_context.Refused):
            self.load()

    def test_the_scope_is_the_tasks_own(self):
        self.assertEqual([e["unit"] for e in self.load()["scope"]], ["RU-002"])

    def test_a_task_outside_the_selection_is_refused(self):
        tree(self.root, name="TASK-009")
        with self.assertRaises(task_context.Refused):
            self.load("TASK-009")


class TestAcceptanceTests(ContextCase):
    def test_nothing_of_the_acceptance_tests_is_returned(self):
        text = json.dumps(self.load())
        self.assertNotIn(PLANTED, text)
        self.assertNotIn(TEST_FILE, text)

    def test_an_acceptance_test_path_is_refused_whatever_the_list_says(self):
        rel = "evaluation/tests/" + TEST_FILE
        allowed = task_context.ALLOWED
        task_context.ALLOWED = (*allowed, rel, "x/../" + rel)
        try:
            for path in (rel, "x/../" + rel):
                with self.assertRaises(task_context.Refused):
                    task_context.read(self.task, path)
        finally:
            task_context.ALLOWED = allowed

    def test_a_file_outside_the_list_is_refused(self):
        for rel in ("evaluation/delivery_contract.json", "workspace/app.py", "../x"):
            with self.assertRaises(task_context.Refused):
                task_context.read(self.task, rel)

    def test_a_link_to_an_acceptance_test_is_refused(self):
        (self.task / "request.md").unlink()
        (self.task / "request.md").symlink_to(self.task / "evaluation/tests" / TEST_FILE)
        with self.assertRaises(task_context.Refused):
            self.load()

    def test_a_linked_directory_is_refused(self):
        project = self.task / "evaluation/project"
        (project / "README.md").unlink()
        (project / "DELIVERY_INTERFACE.json").unlink()
        project.rmdir()
        project.symlink_to(self.task / "evaluation/tests")
        (self.task / "evaluation/tests/README.md").write_text(PLANTED)
        with self.assertRaises(task_context.Refused):
            self.load()

    def test_an_input_file_cannot_name_another_file(self):
        tree(self.root, request_file="evaluation/delivery_contract.json")
        with self.assertRaises(task_context.Refused):
            self.load()

    def test_a_link_in_the_workspace_is_not_listed(self):
        (self.task / "workspace/leak.py").symlink_to(self.task / "evaluation/tests" / TEST_FILE)
        self.assertNotIn("leak.py", self.load()["materials"])

    def test_a_linked_workspace_is_refused(self):
        for p in sorted((self.task / "workspace").rglob("*"), reverse=True):
            p.rmdir() if p.is_dir() else p.unlink()
        (self.task / "workspace").rmdir()
        (self.task / "workspace").symlink_to(self.task / "evaluation/tests")
        with self.assertRaises(task_context.Refused):
            self.load()


if __name__ == "__main__":
    unittest.main()

"""Shared by test_arms.py and test_judge.py (#479): an invented task context,
a candidate played by `fake_cli/claude`, and a run in `sandbox.Local`, which
is a plain directory and no sandbox. No model, no network, no container.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

CODE = Path(os.environ.get("SPEC_EVAL_DIR") or Path(__file__).resolve().parents[1])
sys.path.insert(0, str(CODE))
import arms  # noqa: E402
import bundle  # noqa: E402, F401
import client_adapter  # noqa: E402
import drive_c  # noqa: E402
import judge  # noqa: E402, F401
import ledger  # noqa: E402, F401
import native  # noqa: E402
import sandbox  # noqa: E402
from scripted import KNOWLEDGE, LIMITS, MODEL, Case  # noqa: E402

# not from CODE: a mutant copy has no repository around it
GH = Path(__file__).resolve().parents[3] / "replay" / "forge-stub" / "gh"
CONFIG = {
    "forge": "github",
    "test": "run the checks",
    "acceptance_dir": "tests/acceptance",
    "acceptance_test": "run the acceptance checks",
    "env_sync": "none",
    "lockfile": "none",
    "lockfile_regen": "none",
    "specs_dir": "specs",
    "personas": {"product": "roz-gate:product", "implementer": "implementer"},
}
CANDIDATE = "candidate-model"
KEY = {"CANDIDATE_KEY": "sk-fake-0123456789"}
INIT = {"type": "system", "subtype": "init", "model": CANDIDATE}
RUN_LIMITS = {**LIMITS, "run_wall_seconds": 60, "arm_b_turns_per_run": 8, "arm_c_rounds_per_run": 8}
SPEC_TEXT = "# Specification\n\nBoxes are stacked by colour.\n"
CLARIFICATION = "clarification system text"


def result(text="Done.", **kw):
    return {"type": "result", "subtype": "success", "is_error": False, "result": text, **kw}


def wrote(text=SPEC_TEXT, path="specification/spec.md"):
    return {"write": {"path": path, "text": text}}


class RunCase(Case):
    def setUp(self):
        super().setUp()
        workspace = self.tmp / "task" / "workspace"
        workspace.mkdir(parents=True)
        (workspace / "app.py").write_text("print('boxes')\n")
        self.ctx = {
            "task": "TASK-001",
            "public_task": "# Job Description\nStack the boxes.",
            "materials": ["app.py"],
            "workspace": str(workspace),
            "environment": {"workdir": "/workspace"},
            "knowledge": KNOWLEDGE,
            "reference": [
                {k: u[k] for k in ("ru_id", "name", "content")}
                for u in KNOWLEDGE["requirement_units"]
            ],
            "scope": [],
        }
        self.n = 0

    def plugin(self):
        """Arm C's plugin argument: a throwaway repository with the plugin's
        directories and the two templates the initialisation reads, the replay
        forge stub, and an invented configuration."""
        repo = self.tmp / "plugin-repo"
        for name in drive_c.PLUGIN_DIRS:
            (repo / name).mkdir(parents=True)
            (repo / name / "README.md").write_text(f"the plugin's {name}\n")
        (repo / "templates" / "claude-workflow.md").write_text(
            "## Development Workflow\n<!-- roz-gate workflow-template v9 -->\n"
        )
        (repo / "templates" / "implementer.md").write_text("An invented implementer persona.\n")
        (repo / "not-the-plugin.md").write_text("outside the plugin's directories\n")
        for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "plugin"]):
            subprocess.run(
                ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                check=True,
                capture_output=True,
            )
        return {"repo": str(repo), "commit": "HEAD", "config": CONFIG, "stub": str(GH)}

    def turn(self, text, *steps):
        """One scripted candidate call: its argv and stdin kept, then `steps`,
        then a result whose text is `text`."""
        self.n += 1
        log = {"record": str(self.tmp / f"claude-{self.n}.json")}
        return [log, {"emit": INIT}, *steps, {"emit": result(text)}]

    def said(self, n):
        """(argv, stdin) of the candidate's n-th call."""
        seen = json.loads((self.tmp / f"claude-{n}.json").read_text())
        return seen["argv"], seen["stdin"]

    def spec(self, arm, run_id=None):
        return {"run_id": run_id or f"01-TASK-001-{arm}-r1", "task": "TASK-001", "arm": arm}

    def codex(self, replies, name):
        """The arguments of every scripted evaluator call, and its script."""
        script = self.tmp / f"{name}.codex.json"
        calls = [self.steps(n, r) for n, r in enumerate(replies, 1)]
        script.write_text(json.dumps({"calls": calls}))
        place = sandbox.Local(self.tmp / f"{name}.evaluator", [], "work")
        place.start()
        return {
            "model": MODEL,
            "cwd": self.tmp,
            "cli": [str(CODE / "fake_cli" / "codex")],
            "env_extra": {"FAKE_CLI_SCRIPT": str(script)},
            "place": place,
        }

    def image(self):
        """The task image's working directory: the starter in its native repository."""
        image = self.tmp / "image"
        if not image.exists():
            native.commit(self.ctx["workspace"], image)
        return image

    def generate(self, arm, calls, replies=(), name="run", box=None, limits=None, **kw):
        """One run of `arm` with the scripted candidate calls and Client
        replies; returns (outcome, run directory, box)."""
        script = self.tmp / f"{name}.claude.json"
        script.write_text(json.dumps({"calls": calls}))
        run_dir = self.tmp / "out" / name
        limits = {**RUN_LIMITS, **(limits or {})}
        box = box or sandbox.Local(
            self.tmp / f"{name}.box", [str(CODE / "fake_cli" / "claude")], image=self.image()
        )
        # arm C's scripted passes call `gh`, which the driver installs in the box
        path = {"PATH": f"{box.root}{drive_c.BIN}:{os.environ['PATH']}"} if arm == "C" else {}
        if arm == "C":
            kw["plugin"] = self.plugin()
        dialogue = None
        if arm in "BC":
            dialogue = client_adapter.Dialogue(
                run_dir / "dialogue", KNOWLEDGE, self.texts, limits, self.codex(replies, name)
            )
        outcome = arms.run(
            self.spec(arm, kw.pop("run_id", None)),
            self.ctx,
            box,
            {"model": CANDIDATE, "env": {**KEY, "FAKE_CLI_SCRIPT": str(script), **path}},
            limits,
            run_dir,
            dialogue=dialogue,
            clarification=CLARIFICATION,
            **kw,
        )
        return outcome, run_dir, box

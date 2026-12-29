#!/usr/bin/env python3
"""End to end on scripted CLIs (#479 PR 4). No model, no container, no
network.

- `TestEntryPoints`: `spec_eval.main()` with real argv over an invented,
  approved manifest (three invented tasks, an invented upstream checkout at
  an invented pin, an invented plugin repository): `generate` over the
  whole schedule, `judge` of every completed run and a second `judge` of
  one, `ledger`, `history`, `export`, `report`; and the schedule's rules
  (frozen order, `--run`, sealed runs passed over, an integrity violation,
  the pilot's budget). The one seam is `unittest.mock.patch`:
  `sandbox.Docker` becomes a factory of `sandbox.Local` bound to the fake
  CLIs, and the host's CLI version check answers the manifest's versions.
  Nothing in argv, the environment or the manifest selects either.
- `TestArms`: the four arms of one task through `arms.run`, judged, and
  read back as the ledger, the history, the payload files and the report.

    uv run --no-project --with pyyaml python evals/external/swe-clar-spec/tests/test_e2e.py
"""

import ast
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from runs import CODE, result, wrote  # noqa: E402
from scripted import LIMITS, PROMPTS, ROLES, TURN, answered  # noqa: E402
from test_arms import DONE, RECORD_MARK, documents, record, status  # noqa: E402
from test_history import HistoryCase  # noqa: E402
from test_judge import NOW, output, unit  # noqa: E402
from test_manifest import Case, git  # noqa: E402

sys.path.insert(0, str(CODE))
import bundle  # noqa: E402
import client_adapter  # noqa: E402
import drive_c  # noqa: E402
import history  # noqa: E402
import langfuse_payloads  # noqa: E402
import ledger  # noqa: E402
import native  # noqa: E402
import report  # noqa: E402
import sandbox  # noqa: E402
import spec_eval  # noqa: E402

IDS = {arm: "0%d-TASK-001-%s-r1" % (n, arm) for n, arm in enumerate("ABCO", 1)}
REPLY = output(
    unit("RU-001", doc="doc-01.md", excerpt="Boxes are stacked by colour."),
    unit("RU-002", "missing"),
)
# arm C's documents: spec-status.md, spec.md, technical-spec.md
REPLY_C = output(
    unit("RU-001", doc="doc-02.md", excerpt="Boxes are stacked by colour."),
    unit("RU-002", "missing"),
)


class TestArms(HistoryCase):
    def run_all(self):
        made = {}
        for arm, calls, replies in (
            ("A", [self.turn("Done.", wrote())], ()),
            ("B", [self.turn("Which colour?"), self.turn(DONE, wrote())], answered("Blue.")),
            (
                "C",
                [
                    self.turn("Record written.", record()),
                    self.turn("Reviewed.", *documents(), status("reviewed")),
                ],
                (),
            ),
            ("O", [self.turn("Done.", wrote())], ()),
        ):
            out, run_dir, _ = self.generate(arm, calls, replies, name=IDS[arm], run_id=IDS[arm])
            self.assertEqual(out["outcome"], "completed", (arm, out))
            made[arm] = run_dir
        judged = {arm: self.judge(run_dir, reply=REPLY_C if arm == "C" else REPLY)
                  for arm, run_dir in made.items()}  # fmt: skip
        return made, judged

    def test_four_arms_run_judged_and_read_back_consistently(self):
        made, judged = self.run_all()
        for directory in [*made.values(), *judged.values()]:
            self.assertEqual(bundle.verify(directory), [], directory)

        h = history.read(self.out())
        self.assertEqual([r["run_id"] for r in h["runs"]], list(IDS.values()))
        self.assertEqual([r["judgments"] for r in h["runs"]],
                         [[judged[a].name] for a in "ABCO"])  # fmt: skip
        self.assertEqual({j["status"] for j in h["judgments"]}, {"valid"})
        # the intake record is the run's history, never the judge's input
        self.assertIn(RECORD_MARK, (made["C"] / "intake" / "intake-record.md").read_text())
        for directory in judged.values():
            self.assertNotIn(RECORD_MARK, (directory / "record" / "prompt.txt").read_text())
        calls = {r["arm"]: [e for e in r["events"] if e["kind"] == "candidate_call"]
                 for r in h["runs"]}  # fmt: skip
        self.assertEqual({a: len(c) for a, c in calls.items()}, {"A": 1, "B": 2, "C": 2, "O": 1})
        talk = [e for r in h["runs"] for e in r["events"] if e["kind"] == "exchange"]
        self.assertEqual([e["question_id"] for e in talk], ["B001"])

        table = ledger.tally(ledger.calls(self.out()), LIMITS)
        evaluator = sum(
            len([k for k in ("client", "supervisor") if k in a])
            for r in h["runs"] for e in r["events"] if e["kind"].endswith("exchange")
            for a in e["attempts"]
        )  # fmt: skip
        self.assertEqual(table["pilot_candidate_calls"]["used"], 6)
        self.assertEqual(table["pilot_evaluator_calls"]["used"], evaluator)
        self.assertEqual(table["pilot_judgments"]["used"], 4)

        index = langfuse_payloads.write(self.out(), self.tmp / "payloads")
        self.assertEqual([(e["kind"], e["id"]) for e in index],
                         [("run", i) for i in IDS.values()]
                         + [("judgment", d.name) for d in sorted(judged.values())])  # fmt: skip
        sent = "".join((self.tmp / "payloads" / e["file"]).read_text() for e in index)
        for directory in judged.values():
            prompt = (directory / "record" / "prompt.txt").read_text()
            self.assertNotIn(json.dumps(prompt)[1:200], sent)

        text = report.build(self.out(), lambda task: {"RU-001": "hidden", "RU-002": "visible"},
                            LIMITS, NOW)  # fmt: skip
        runs = text.split("## Runs\n\n", 1)[1].split("\n\n", 1)[0].splitlines()[2:]
        self.assertEqual([row.split(" | ")[2:4] for row in runs],
                         [[a, "completed"] for a in "ABCO"])  # fmt: skip
        self.assertIn("4 run(s) have one.", text)
        for arm in "ABCO":
            self.assertIn("| %s | hidden | 1 | 0 | 0 | 0 |" % arm, text)
            self.assertIn("| %s | visible | 0 | 0 | 0 | 1 |" % arm, text)
        self.assertIn("| pilot_judgments | 4 |", text)
        self.assertTrue(text.endswith(report.CLOSING + "\n"))


FAKE = {name: str(CODE / "fake_cli" / name) for name in ("claude", "codex")}
TASKS = ("FIXTURE-1", "FIXTURE-2", "FIXTURE-3")
UNITS = """requirement_units:
  - ru_id: RU-001
    name: Colour
    content: Boxes are stacked by colour.
    benchmark_visibility: hidden
  - ru_id: RU-002
    name: Lids
    content: Lids stay on.
    benchmark_visibility: visible
"""
INPUT = """initial_request_file: request.md
requirement_units_file: evaluation/requirement_units.yaml
materials:
  starter_code: all
"""
ENVIRONMENT = {
    "workdir": "/workspace",
    "platform": "linux/amd64",
    "resources": {"cpus": 1, "memory_mb": 512, "pids": 64},
}
CANDIDATE_MODEL = "fake-candidate"
# invented, established values: every limit set, the usage ones not enforced
# (the fake CLIs report no cost, and an unobserved figure stops the pilot)
FULL_LIMITS = {
    "process_timeout_seconds": 60,
    "run_wall_seconds": 120,
    "client_questions_per_run": 9,
    "supervisor_revisions_per_reply": 2,
    "recommendation_requests_per_question": 1,
    "arm_b_turns_per_run": 8,
    "arm_c_rounds_per_run": 8,
    "judgment_timeout_seconds": 60,
    "infrastructure_retries_per_run": 0,
    "pilot_candidate_calls": 1000,
    "pilot_evaluator_calls": 1000,
    "pilot_judgments": 100,
    "pilot_wall_seconds": 100000,
    "pilot_candidate_cost_usd": "not_enforced",
    "pilot_evaluator_tokens": "not_enforced",
}
CREDENTIALS = {"FIXTURE_CANDIDATE_KEY": "sk-e2e-candidate", "FIXTURE_EVALUATOR_KEY": "sk-e2e-ev"}
SEAM = re.compile(r"fake|script|local|mock|stand.?in", re.I)


def call(text, *steps, model=CANDIDATE_MODEL):
    init = {"type": "system", "subtype": "init", "model": model}
    return [{"emit": init}, *steps, {"emit": result(text)}]


def evaluator_call(n, reply):
    started = {"type": "thread.started", "thread_id": f"session-{n}"}
    return [{"emit": started}, {"emit": TURN}, {"last_message": json.dumps(reply)}]


def snapshot(directory):
    return {str(p.relative_to(directory)): p.read_bytes() for p in directory.rglob("*")
            if p.is_file()}  # fmt: skip


class TestEntryPoints(Case):
    """The pilot through `spec_eval.main()`, on an invented approved manifest."""

    def setUp(self):
        super().setUp()
        self.out, self.boxes = self.tmp / "out", self.tmp / "boxes"
        self.boxes.mkdir()
        self.upstream = self.make_upstream()
        self.make_plugin()
        self.edit("limits.json", lambda d: d.update(FULL_LIMITS))
        self.freeze()
        self.manifest = json.loads(self.path.read_text())
        self.schedule = self.manifest["design"]["schedule"]
        self.override, self.made, self.names = {}, [], []
        self.here = threading.local()  # parallel: the run a thread is making
        versions = {k: v["version"] for k, v in self.manifest["cli"].items() if k != "_note"}
        for patch in (
            mock.patch.object(sandbox, "Docker", self.docker),
            mock.patch.object(spec_eval, "cli_versions", lambda cli: dict(versions)),
            mock.patch.dict(os.environ, CREDENTIALS),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    # ---- the invented world -------------------------------------------
    def make_upstream(self):
        root = self.tmp / "upstream"
        for task in TASKS:
            d = root / "SWE-Clar" / "tasks" / task
            (d / "evaluation" / "project").mkdir(parents=True)
            (d / "workspace").mkdir()
            (d / "input.yaml").write_text(INPUT)
            (d / "request.md").write_text(f"Stack the boxes ({task}).\n")
            (d / "evaluation" / "requirement_units.yaml").write_text(UNITS)
            (d / "environment.json").write_text(json.dumps(ENVIRONMENT))
            (d / "evaluation" / "project" / "README.md").write_text("An invented project.\n")
            (d / "workspace" / "app.py").write_text("print('boxes')\n")
        prompts = PROMPTS + 'CLARIFICATION_SYSTEM = "clarification system text"\n'
        files = {}
        for name, text in ((client_adapter.PROMPTS, prompts), (client_adapter.ROLES, ROLES)):
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text)
            files[name] = hashlib.sha256(text.encode()).hexdigest()
        git(root, "init", "-q")
        git(root, "add", ".")
        git(root, "commit", "-q", "-m", "an invented upstream")
        pin = git(root, "rev-parse", "HEAD")
        self.edit("task-selection.json", lambda s: s.update(upstream_commit=pin))
        self.edit("manifest.json", lambda m: m["pins"]["upstream"].update(commit=pin, files=files))
        return root

    def make_plugin(self):
        repo = self.tmp / "plugin-repo"
        for name in drive_c.PLUGIN_DIRS:
            (repo / name).mkdir(parents=True)
            (repo / name / "README.md").write_text(f"the plugin's {name}\n")
        (repo / ".claude-plugin" / "plugin.json").write_text('{"version": "9.9.9"}')
        (repo / "templates" / "implementer.md").write_text("An invented implementer persona.\n")
        git(repo, "init", "-q")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "an invented plugin")
        commit = git(repo, "rev-parse", "HEAD")
        self.edit("manifest.json", lambda m: m["pins"]["plugin"].update(commit=commit))
        patch = mock.patch.object(spec_eval, "REPO", repo)
        patch.start()
        self.addCleanup(patch.stop)

    # ---- the seam: every container is a directory with a fake CLI -----------
    def docker(self, name, create, workdir, cli, run=None, egress=None):
        # what the entry points ask of every container: its doors, from the
        # manifest, and a network of its own (sandbox.Docker's start makes them)
        c, role = self.manifest["containers"], "evaluator" if workdir == "/work" else "candidate"
        self.assertEqual(egress, spec_eval.doors(self.manifest, role))
        self.assertEqual(egress["outside"], c[role]["network"])
        self.assertEqual(create[create.index("--network") + 1], sandbox.internal(name))
        self.assertNotIn(name, self.names)
        self.names.append(name)
        # a run's containers name nothing: which run is the schedule's order,
        # or, run in parallel, the run its thread is making
        current = getattr(self.here, "run", None)
        if current:
            made = ("eval-" if workdir == sandbox.EVALUATOR_DIR else "") + current
            made = "pjudge-" + current[len("judge-") :] if current.startswith("judge-") else made
        elif name.startswith("judge-"):
            made = name
        elif workdir == sandbox.EVALUATOR_DIR:
            self.assertRegex(name, r"^[0-9a-f]{12}$")
            made = "eval-" + self.made[-1]
        else:
            self.assertRegex(name, r"^[0-9a-f]{12}$")
            made = self.schedule[sum(not m.startswith(("eval-", "judge-")) for m in self.made)]
        self.made.append(made)
        root = Path(tempfile.mkdtemp(prefix=made + ".", dir=self.boxes))
        script = self.script(made)
        if workdir == sandbox.EVALUATOR_DIR:
            argv = ["/usr/bin/env", f"FAKE_CLI_SCRIPT={script}", FAKE["codex"]]
            return sandbox.Local(root, argv, "work")
        task = next(t for t in TASKS if f"-{t}-" in made)
        image = self.tmp / "images" / task
        if not image.exists():
            native.commit(self.upstream / "SWE-Clar" / "tasks" / task / "workspace", image)
        argv = ["/usr/bin/env", f"FAKE_CLI_SCRIPT={script}", FAKE["claude"]]
        return sandbox.Local(root, argv, "workspace", image=image)

    def script(self, name):
        """The scripted calls of a container: its run's arm decides them."""
        path = self.tmp / "scripts" / (("judge" if name.startswith("judge-") else name) + ".json")
        path.parent.mkdir(exist_ok=True)
        if path.exists():
            return path
        arm = name.split("-")[-2] if not name.startswith("judge-") else None
        if name.startswith("pjudge-"):
            calls = [evaluator_call(1, REPLY_C if name[-4] == "C" else REPLY)]
        elif name.startswith("judge-"):
            # in the order the tests judge: every run of the schedule, then the first again
            judged = [*self.schedule, self.schedule[0]]
            calls = [evaluator_call(n, REPLY_C if run[-4] == "C" else REPLY)
                     for n, run in enumerate(judged, 1)]  # fmt: skip
        elif name.startswith("eval-"):
            calls = [evaluator_call(n, r) for n, r in enumerate(answered("Blue."), 1)]
        elif name in self.override:
            calls = self.override[name]
        elif arm in "AO":
            calls = [call("Done.", wrote())]
        elif arm == "B":
            calls = [call("Which colour?"), call(DONE, wrote())]
        else:
            calls = [call("Record written.", record()),
                     call("Reviewed.", *documents(), status("reviewed"))]  # fmt: skip
        path.write_text(json.dumps({"calls": calls}))
        return path

    def calls_made(self):
        """How many candidate calls the fake CLI answered, over every run."""
        counts = (self.tmp / "scripts").glob("??-FIXTURE-*.json.count")
        return sum(int(p.read_text()) for p in counts)

    # ---- the entry points --------------------------------------------------
    def main(self, cmd, *more):
        argv = ["spec_eval.py", cmd, "--manifest", str(self.path), *more]
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "argv", argv), redirect_stdout(out), redirect_stderr(err):
            code = spec_eval.main()
        return code, out.getvalue(), err.getvalue()

    def generate(self, *more):
        return self.main(
            "generate", "--upstream", str(self.upstream), "--out", str(self.out), *more
        )

    def judge(self, run_dir):
        args = ("--upstream", str(self.upstream), "--out", str(self.out), "--run-dir", str(run_dir))
        return self.main("judge", *args)

    def runs(self):
        root = self.out / "runs"
        return sorted(p.name for p in root.iterdir()) if root.is_dir() else []

    # ---- the tests ---------------------------------------------------------
    def test_the_whole_pilot_through_the_entry_points(self):
        code, said, err = self.generate("--run", self.schedule[1])
        self.assertEqual((code, said, self.runs(), self.made), (1, "", [], []))
        self.assertIn(f"--run {self.schedule[1]} is not the next scheduled run", err)

        code, said, err = self.generate()
        self.assertEqual((code, err), (0, ""))
        ran = [json.loads(line) for line in said.splitlines()]
        self.assertEqual([r["run_id"] for r in ran], self.schedule)  # the frozen order
        self.assertEqual({r["outcome"] for r in ran}, {"completed"})
        calls = self.calls_made()
        self.assertEqual(calls, sum(2 if r[-4] in "BC" else 1 for r in self.schedule))

        # sealed valid runs are passed over: nothing starts
        made = len(self.made)
        self.assertEqual(self.generate(), (0, "", ""))
        self.assertEqual((self.calls_made(), len(self.made)), (calls, made))

        judged = {}
        for run_id in self.schedule:
            code, said, err = self.judge(self.out / "runs" / run_id)
            self.assertEqual((code, err), (0, ""), run_id)
            judged[run_id] = Path(json.loads(said)["judgment"])
        # a second judgment: a new sealed directory, the first and the run unchanged
        first_run = self.schedule[0]
        before = (snapshot(self.out / "runs" / first_run), snapshot(judged[first_run]))
        code, said, _ = self.judge(self.out / "runs" / first_run)
        again = Path(json.loads(said)["judgment"])
        self.assertEqual(code, 0)
        self.assertNotEqual(again, judged[first_run])
        self.assertEqual(bundle.verify(again), [])
        after = (snapshot(self.out / "runs" / first_run), snapshot(judged[first_run]))
        self.assertEqual(after, before)
        self.assertEqual(self.calls_made(), calls)  # no candidate call

        code, said, _ = self.main("ledger", "--out", str(self.out))
        table = json.loads(said)
        self.assertEqual(code, 0)
        self.assertEqual(table["pilot_candidate_calls"]["used"], calls)
        self.assertEqual(table["pilot_judgments"]["used"], len(self.schedule) + 1)

        code, said, _ = self.main("history", "--out", str(self.out))
        h = json.loads(said)
        self.assertEqual([r["run_id"] for r in h["runs"]], self.schedule)
        self.assertEqual(len(h["judgments"]), len(self.schedule) + 1)
        self.assertEqual(sum(len(r["judgments"]) for r in h["runs"]), len(self.schedule) + 1)
        events = [e for r in h["runs"] for e in r["events"] if e["kind"] == "candidate_call"]
        self.assertEqual(len(events), calls)

        code, said, _ = self.main("export", "--out", str(self.out), "--to", str(self.tmp / "lf"))
        index = json.loads(said)
        self.assertEqual((code, len(index)), (0, 2 * len(self.schedule) + 1))
        sent = "".join((self.tmp / "lf" / e["file"]).read_text() for e in index)
        for directory in [*judged.values(), again]:
            prompt = (directory / "record" / "prompt.txt").read_text()
            self.assertNotIn(json.dumps(prompt)[1:200], sent)

        texts = []
        for name in ("report-1.md", "report-2.md"):
            to = self.tmp / name
            args = ("--out", str(self.out), "--upstream", str(self.upstream), "--to", str(to))
            self.assertEqual(self.main("report", *args), (0, "", ""))
            texts.append(to.read_bytes())
        self.assertEqual(texts[0], texts[1])
        text = texts[0].decode()
        self.assertIn("%d run(s) have one." % len(self.schedule), text)
        self.assertIn("1 run(s) have one.", text)  # the run judged twice, and only it
        self.assertIn("| pilot_judgments | %d |" % (len(self.schedule) + 1), text)
        self.assertTrue(text.endswith(report.CLOSING + "\n"))

    def test_the_pilot_in_parallel_through_the_entry_points(self):
        reservation = {"candidate_usd": {}, "evaluator_tokens": {}}  # usage not enforced here
        self.edit("limits.json", lambda d: d.update(workers=8, disk_floor_gib=1,
                                                    judgments_in_flight=4,
                                                    reservation=reservation))  # fmt: skip
        self.freeze()
        for task in TASKS:  # the seam's images, made before any thread needs one
            image = self.tmp / "images" / task
            native.commit(self.upstream / "SWE-Clar" / "tasks" / task / "workspace", image)
        prepare, judge_run = spec_eval.prepare, spec_eval.judge.judge

        def preparing(entry, *a):
            self.here.run = entry["run_id"]
            return prepare(entry, *a)

        def judging(run_dir, *a, **kw):
            self.here.run = "judge-" + Path(run_dir).name
            return judge_run(run_dir, *a, **kw)

        with (
            mock.patch.object(spec_eval, "prepare", preparing),
            mock.patch.object(spec_eval.judge, "judge", judging),
        ):
            code, said, err = self.generate()
        self.assertEqual((code, err), (0, ""))
        lines = [json.loads(line) for line in said.splitlines()]
        ran = [x for x in lines if "run_id" in x]
        self.assertEqual(sorted(r["run_id"] for r in ran), self.schedule)
        self.assertEqual({r["outcome"] for r in ran}, {"completed"})
        judged = [x for x in lines if "judged" in x]
        self.assertEqual(sorted(j["judged"] for j in judged), self.schedule)
        self.assertEqual({j["status"] for j in judged}, {"valid"})
        for run_id in self.schedule:
            self.assertEqual(bundle.verify(self.out / "runs" / run_id), [])
        log = (self.out / "parallel.jsonl").read_text().splitlines()
        events = [json.loads(line) for line in log]
        starts = [e for e in events if e["event"] == "start"]
        self.assertEqual([e["id"] for e in starts], self.schedule)  # the frozen order
        most = max(len(e["runs_in_flight"]) for e in events)
        self.assertEqual(most, min(8, len(self.schedule)))  # never more than the workers
        code, said, _ = self.main("ledger", "--out", str(self.out))
        self.assertEqual(json.loads(said)["pilot_judgments"]["used"], len(self.schedule))
        self.assertEqual(self.generate(), (0, "", ""))  # every run sealed: nothing starts

    def test_an_integrity_violation_stops_the_schedule_now_and_later(self):
        first = self.schedule[0]
        self.override[first] = [call("Done.", wrote(), model="another-model")]
        stop = f"generate stopped: {first} records an integrity violation: candidate model_mismatch"
        code, said, err = self.generate()
        self.assertEqual((code, self.runs()), (1, [first]))
        self.assertEqual(json.loads(said)["run_id"], first)
        sealed = json.loads((self.out / "runs" / first / "outcome.json").read_text())
        self.assertEqual(
            sealed["integrity_violations"],
            [{"role": "candidate", "call": 1, "class": "model_mismatch"}],
        )
        self.assertIn(stop, err)
        made = len(self.made)
        self.assertEqual(self.generate(), (1, "", stop + "\n"))  # still there, nothing started
        self.assertEqual((self.calls_made(), len(self.made)), (1, made))

    def test_a_pilot_limit_reached_refuses_the_next_run_and_starts_nothing(self):
        self.edit("limits.json", lambda d: d.update(pilot_candidate_calls=1))
        self.freeze()
        code, said, err = self.generate()
        self.assertEqual((code, self.runs()), (1, [self.schedule[0]]))
        self.assertIn(f"generate stopped before {self.schedule[1]}:", err)
        self.assertIn("pilot_candidate_calls", err)
        self.assertEqual(self.calls_made(), 1)
        self.assertFalse(any(self.schedule[1] in name for name in self.made))

    def test_no_switch_and_no_manifest_field_selects_a_scripted_cli_or_a_local_box(self):
        commands = ("check", "freeze", "generate", "judge", "ledger", "history", "export", "report")
        for cmd in commands:
            shown = subprocess.run([sys.executable, str(CODE / "spec_eval.py"), cmd, "--help"],
                                   capture_output=True, text=True, check=True).stdout  # fmt: skip
            switches = set(re.findall(r"--[a-z][a-z-]*", shown))
            self.assertTrue(switches)
            self.assertEqual([s for s in switches if SEAM.search(s)], [], cmd)

        def keys(value):
            if isinstance(value, dict):
                for k, v in value.items():
                    yield k
                    yield from keys(v)
            elif isinstance(value, list):
                for v in value:
                    yield from keys(v)

        for manifest in (CODE / "manifest.json", self.path):
            found = [k for k in keys(json.loads(manifest.read_text())) if SEAM.search(k)]
            self.assertEqual(found, [], manifest)
        # nor does the code name them (its prose may)
        tree = ast.parse((CODE / "spec_eval.py").read_text())
        named = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
        named |= {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        named |= {n.name for n in ast.walk(tree) if isinstance(n, ast.alias)}
        self.assertNotIn("Local", named)
        texts = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant)]
        self.assertEqual([t for t in texts if isinstance(t, str) and "fake_cli" in t], [])


if __name__ == "__main__":
    unittest.main()

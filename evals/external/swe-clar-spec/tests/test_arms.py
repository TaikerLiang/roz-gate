#!/usr/bin/env python3
"""The four arms end to end on scripted CLIs, and the containers' command
lines (#479).

    python3 tests/test_arms.py

No model, no network, no container. The candidate is `fake_cli/claude`, the
Client and the Supervisor `fake_cli/codex`, the task invented, and a run lives
in `sandbox.Local`, a plain directory: the path the tests take is not the live
one, which is `sandbox.Docker` and is checked here as command lines only.
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from runs import (  # noqa: E402
    CLARIFICATION,
    KEY,
    SPEC_TEXT,
    RunCase,
    arms,
    bundle,
    sandbox,
    wrote,
)
from scripted import answered, not_defined  # noqa: E402

DONE = "That is all.\n" + arms.FINISHED
SECRETS = ("SECRET-CONTENT", "SECRET-INTERFACE", "SECRET-README")
IMAGE = "sha256:" + "ab" * 32
RESOURCES = {"cpus": 2, "memory_mb": 2048, "pids": 256, "network": "none except loopback"}


def text_of(run_dir):
    """Every byte the run directory holds, as text."""
    return "\n".join(
        p.read_text(errors="replace") for p in sorted(run_dir.rglob("*")) if p.is_file()
    )


class TestDirectArms(RunCase):
    def test_arm_a_gets_the_request_and_the_delivery_sentence(self):
        out, run_dir, _ = self.generate("A", [self.turn("Done.", wrote())])
        self.assertEqual(self.said(1)[1], self.ctx["public_task"] + "\n\n" + arms.DELIVER)
        self.assertEqual((out["outcome"], out["calls"], out["artifact_files"]), ("completed", 1, 1))
        self.assertEqual((run_dir / "artifacts" / "spec.md").read_text(), SPEC_TEXT)
        self.assertIsNone(out["dialogue"])

    def test_arm_a_gets_nothing_of_the_reference(self):
        self.generate("A", [self.turn("Done.", wrote())])
        for secret in SECRETS:
            self.assertNotIn(secret, self.said(1)[1])

    def test_arm_o_gets_the_reference_requirements_and_only_those(self):
        out, _, _ = self.generate("O", [self.turn("Done.", wrote())])
        said = self.said(1)[1]
        self.assertTrue(said.startswith(self.ctx["public_task"] + "\n\n" + arms.ORACLE))
        self.assertIn("SECRET-CONTENT", said)
        self.assertIn('"ru_id": "RU-001"', said)
        self.assertNotIn("SECRET-INTERFACE", said)
        self.assertNotIn("SECRET-README", said)
        self.assertTrue(said.endswith(arms.DELIVER))
        self.assertEqual(out["outcome"], "completed")

    def test_the_workspace_is_the_tasks(self):
        _, _, box = self.generate("A", [self.turn("Done.", wrote())])
        self.assertEqual((box.workdir / "app.py").read_text(), "print('boxes')\n")

    def test_a_run_that_leaves_no_specification_is_no_artifact(self):
        out, run_dir, _ = self.generate("A", [self.turn("Done.", wrote(path="notes/spec.md"))])
        self.assertEqual((out["outcome"], out["artifact_files"]), ("no_artifact", 0))
        self.assertEqual(json.loads((run_dir / "outcome.json").read_text()), out)


class TestClarify(RunCase):
    def test_arm_b_starts_from_upstreams_prompt_the_relay_and_the_delivery_sentence(self):
        self.generate("B", [self.turn(DONE, wrote())])
        said = self.said(1)[1]
        self.assertEqual(
            said,
            f"{CLARIFICATION}\n\n{arms.RELAY} {arms.DELIVER}\n\n{self.ctx['public_task']}",
        )
        for secret in SECRETS:
            self.assertNotIn(secret, said)

    def test_only_arm_b_is_told_of_the_relay(self):
        for arm in "AO":
            self.generate(arm, [self.turn("Done.", wrote())], name=arm)
            self.assertNotIn(arms.RELAY, self.said(self.n)[1])
            self.assertEqual(self.said(self.n)[1].count(arms.DELIVER), 1)

    def test_a_turn_goes_to_the_client_unchanged_and_the_reply_resumes_the_session(self):
        calls = [self.turn("Which colour?\n- (a) red\n- (b) blue"), self.turn(DONE, wrote())]
        out, run_dir, _ = self.generate("B", calls, [*answered("Blue.")])
        exchange = json.loads((run_dir / "dialogue" / "exchanges.jsonl").read_text())
        self.assertEqual(exchange["asked"], "Which colour?\n- (a) red\n- (b) blue")
        self.assertEqual(exchange["origin"], {"by": "candidate", "turn": 1})
        argv, said = self.said(2)
        self.assertEqual(said, "Blue.")
        first = json.loads((run_dir / "calls.json").read_text())[0]["session_id"]
        self.assertEqual(argv[argv.index("--resume") + 1], first)
        self.assertEqual((out["outcome"], out["calls"]), ("completed", 2))
        self.assertEqual(out["dialogue"]["decisions_by_source"], {"client_answer": 1})
        self.assertEqual(out["dialogue"]["client_questions"], 1)

    def test_the_last_line_ends_clarification(self):
        self.assertTrue(arms.finished("Thanks.\n\n" + arms.FINISHED + "\n\n"))
        self.assertTrue(arms.finished("`" + arms.FINISHED + "`"))
        self.assertFalse(arms.finished(arms.FINISHED + "\nOne more question: which lid?"))
        self.assertFalse(arms.finished(""))
        # a finished turn is not sent to the Client
        out, _, _ = self.generate("B", [self.turn(DONE, wrote())])
        self.assertEqual(out["dialogue"]["exchanges"], 0)

    def test_an_open_request_does_not_end_arm_b_and_is_recorded(self):
        calls = [self.turn("Which colour?"), self.turn(DONE, wrote())]
        out, _, _ = self.generate("B", calls, [*not_defined()])
        self.assertEqual(out["outcome"], "completed")
        self.assertEqual(out["dialogue"]["open_requests"], ["R001"])
        self.assertEqual(out["dialogue"]["decisions_by_source"], {"recommendation_requested": 1})
        self.assertIn("[R001]", self.said(2)[1])

    def test_a_settled_request_is_not_open(self):
        calls = [
            self.turn("Which colour?"),
            self.turn("Recommended option [R001]: blue"),
            self.turn(DONE, wrote()),
        ]
        out, _, _ = self.generate("B", calls, [*not_defined()])
        self.assertEqual(out["dialogue"]["open_requests"], [])
        self.assertEqual(
            out["dialogue"]["decisions_by_source"],
            {"delegated_recommendation": 1, "recommendation_requested": 1},
        )

    def test_an_unresolved_item_does_not_end_arm_b_and_is_recorded(self):
        calls = [self.turn("Which colour?"), self.turn(DONE, wrote())]
        limits = {"recommendation_requests_per_question": 0}
        out, _, _ = self.generate("B", calls, [*not_defined()], limits=limits)
        self.assertEqual(out["outcome"], "completed")
        self.assertEqual(out["dialogue"]["unresolved"], ["B001"])

    def test_arm_b_ends_when_the_dialogue_does_and_keeps_what_was_written(self):
        calls = [self.turn("Which colour?", wrote())]
        out, run_dir, _ = self.generate("B", calls, limits={"client_questions_per_run": 0})
        self.assertEqual((out["outcome"], out["reason"]), ("dialogue_ended", "terminal_error"))
        self.assertEqual(out["artifact_files"], 1)
        self.assertEqual(out["dialogue"]["decisions_by_source"], {"terminal_error": 1})
        self.assertTrue((run_dir / "raw" / "claude" / "001.jsonl").is_file())

    def test_a_turn_that_says_nothing_fails_the_run(self):
        out, _, _ = self.generate("B", [self.turn("  \n")])
        self.assertEqual((out["outcome"], out["reason"]), ("agent_failed", "empty_turn"))


class TestOutcomes(RunCase):
    def test_a_failed_call_is_an_outcome_with_its_history(self):
        calls = [[{"emit": {"type": "odd"}}, wrote(), {"stderr": "it broke\n"}, {"exit": 3}]]
        out, run_dir, box = self.generate("A", calls)
        self.assertEqual((out["outcome"], out["reason"]), ("agent_failed", "nonzero_exit"))
        self.assertEqual((run_dir / "raw" / "claude" / "001.stderr").read_text(), "it broke\n")
        self.assertIn('"odd"', (run_dir / "raw" / "claude" / "001.jsonl").read_text())
        self.assertEqual(out["artifact_files"], 1)
        self.assertEqual(
            json.loads((run_dir / "usage.json").read_text())[0]["error"], "nonzero_exit"
        )
        self.assertTrue(box.stopped)

    def test_a_timed_out_call_ends_the_run(self):
        calls = [[{"sleep": 30}]]
        out, _, box = self.generate("O", calls, limits={"process_timeout_seconds": 1})
        self.assertEqual((out["outcome"], out["reason"]), ("timeout", "process_timeout_seconds"))
        self.assertTrue(box.stopped)

    def test_the_wall_limit_bounds_a_call_and_ends_the_run(self):
        calls = [[{"sleep": 5}]]
        out, _, _ = self.generate("A", calls, limits={"run_wall_seconds": 1})
        self.assertEqual(out["outcome"], "timeout")
        out, _, _ = self.generate("A", calls, name="late", limits={"run_wall_seconds": 0})
        self.assertEqual(
            (out["outcome"], out["reason"], out["calls"]), ("timeout", "run_wall_seconds", 0)
        )

    def test_a_sandbox_that_fails_is_infrastructure_and_nothing_is_retried(self):
        class Broken(sandbox.Local):
            starts = 0

            def put(self, source, dest):
                Broken.starts += 1
                raise subprocess.CalledProcessError(1, ["docker", "cp"])

        box = Broken(self.tmp / "broken.box", ["unused"])
        out, run_dir, _ = self.generate("A", [self.turn("Done.")], box=box)
        self.assertEqual((out["outcome"], out["reason"]), ("infrastructure", "CalledProcessError"))
        self.assertEqual((out["calls"], Broken.starts), (0, 1))
        self.assertTrue(box.stopped)
        self.assertEqual(bundle.verify(run_dir), [])

    def test_the_sandbox_is_removed_after_a_good_run_too(self):
        _, _, box = self.generate("A", [self.turn("Done.", wrote())])
        self.assertTrue(box.stopped)

    def test_a_finished_run_is_sealed(self):
        _, run_dir, _ = self.generate("A", [self.turn("Done.", wrote())])
        self.assertEqual(bundle.verify(run_dir), [])
        with self.assertRaises(PermissionError):
            open(run_dir / "outcome.json", "w")
        manifest = json.loads((run_dir / "manifest.json").read_text())
        self.assertEqual((manifest["arm"], manifest["candidate_model"]), ("A", "candidate-model"))

    def test_a_run_directory_is_never_written_twice(self):
        self.generate("A", [self.turn("Done.", wrote())])
        again = sandbox.Local(self.tmp / "again.box", [])
        with self.assertRaises(FileExistsError):
            self.generate("A", [self.turn("Done.", wrote())], box=again)
        self.assertFalse(again.root.exists())  # refused before anything was started

    def test_a_limit_without_a_value_refuses_the_run(self):
        with self.assertRaises(ValueError):
            self.generate("A", [self.turn("Done.")], limits={"run_wall_seconds": None})

    def test_what_the_run_belongs_to_is_recorded_as_given(self):
        meta = {"protocol_revision": 3, "protocol_digest": "d" * 64}
        _, run_dir, _ = self.generate("A", [self.turn("Done.", wrote())], meta=meta)
        manifest = json.loads((run_dir / "manifest.json").read_text())
        self.assertEqual(manifest["protocol_digest"], "d" * 64)

    def test_a_variables_value_is_in_no_file_of_the_run(self):
        calls = [self.turn("Done.", {"env": True}, wrote())]
        _, run_dir, _ = self.generate("A", calls)
        (value,) = KEY.values()
        self.assertNotIn(value, text_of(run_dir))
        self.assertIn("CANDIDATE_KEY", (run_dir / "raw" / "claude" / "001.jsonl").read_text())


class Recorder:
    """Stands where `subprocess.run` does: keeps the command lines."""

    def __init__(self, code=0):
        self.argvs, self.code = [], code

    def __call__(self, argv, **kw):
        self.argvs.append(argv)
        return subprocess.CompletedProcess(argv, self.code, "", "")


class TestCommandLines(unittest.TestCase):
    def create(self, **kw):
        args = dict(name="07-T-C-r1", image=IMAGE, platform="linux/amd64", resources=RESOURCES,
                    network="candidate-net", workdir="/workspace")  # fmt: skip
        return sandbox.candidate_create(**{**args, **kw})

    def test_a_candidate_container_has_no_mount_and_no_variable(self):
        argv = self.create()
        for flag in ("-v", "--volume", "--mount", "-e", "--env", "--env-file", "--privileged",
                     "--volumes-from"):  # fmt: skip
            self.assertNotIn(flag, argv)
        self.assertEqual(argv[:4], ["docker", "create", "--name", "spec479-07-T-C-r1"])
        self.assertEqual(argv[-3:], [IMAGE, "sleep", "infinity"])

    def test_a_candidate_container_takes_the_tasks_limits_and_one_network(self):
        argv = self.create()
        for flag, value in (("--cpus", "2"), ("--memory", "2048m"), ("--pids-limit", "256"),
                            ("--network", "candidate-net"), ("--platform", "linux/amd64"),
                            ("-w", "/workspace")):  # fmt: skip
            self.assertEqual(argv[argv.index(flag) + 1], value)
        self.assertEqual(argv.count("--network"), 1)

    def test_an_image_is_named_by_its_id(self):
        for image in ("sweclar-sweclar-013:prepared", "sha256:abc", None):
            with self.assertRaises(ValueError):
                self.create(image=image)
            with self.assertRaises(ValueError):
                sandbox.evaluator_create("j", image, "n", "/tmp")

    def test_the_evaluator_container_mounts_its_own_directory_and_nothing_else(self):
        argv = sandbox.evaluator_create("J-1", IMAGE, "evaluator-net", "/tmp/work")
        d = str(Path("/tmp/work").resolve())
        self.assertEqual(argv.count("-v"), 1)
        self.assertEqual(argv[argv.index("-v") + 1], f"{d}:{d}")
        self.assertEqual(argv[argv.index("-w") + 1], d)
        for flag in ("--mount", "--volumes-from", "-e", "--env", "--env-file", "--privileged"):
            self.assertNotIn(flag, argv)
        self.assertEqual(argv[argv.index("--network") + 1], "evaluator-net")

    def test_a_variable_reaches_a_process_by_name_only(self):
        argv = sandbox.exec_prefix("r", "/workspace", ["A_KEY", "FORGE_URL"], ["claude"])
        self.assertEqual(
            argv,
            ["docker", "exec", "-i", "-w", "/workspace", "-e", "A_KEY", "-e", "FORGE_URL",
             "spec479-r", "claude"],
        )  # fmt: skip
        self.assertFalse([a for a in argv if "=" in a])

    def test_the_docker_sandbox_runs_these_command_lines(self):
        run = Recorder()
        box = sandbox.Docker("r", ["docker", "create", "x"], "/workspace", ["claude"], run=run)
        box.start()
        box.put("/host/ws", ".")
        box.put("/host/plugin", "/root/plugin")
        box.sh("git status")
        self.assertTrue(box.get("specification", "/host/out"))
        box.stop()
        self.assertEqual(
            run.argvs,
            [
                ["docker", "create", "x"],
                ["docker", "start", "spec479-r"],
                ["docker", "exec", "spec479-r", "mkdir", "-p", "/workspace/."],
                ["docker", "cp", "/host/ws/.", "spec479-r:/workspace/."],
                ["docker", "exec", "spec479-r", "mkdir", "-p", "/root/plugin"],
                ["docker", "cp", "/host/plugin/.", "spec479-r:/root/plugin"],
                ["docker", "exec", "-w", "/workspace", "spec479-r", "sh", "-c", "git status"],
                ["docker", "cp", "spec479-r:/workspace/specification", "/host/out"],
                ["docker", "rm", "-f", "spec479-r"],
            ],
        )
        self.assertEqual(
            box.cli(["K"])[:7], ["docker", "exec", "-i", "-w", "/workspace", "-e", "K"]
        )

    def test_a_directory_the_container_lacks_is_not_fetched(self):
        box = sandbox.Docker("r", [], "/workspace", ["claude"], run=Recorder(code=1))
        self.assertFalse(box.get("specification", "/host/out"))


if __name__ == "__main__":
    unittest.main()

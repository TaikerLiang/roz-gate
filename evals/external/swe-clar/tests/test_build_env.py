#!/usr/bin/env python3
"""build_env.py's environment validation, sealed and not sealed (#464).

    python3 tests/test_build_env.py

No Docker, no task, no network: a synthetic upstream (prepare scripts that
write a given catalog spec) and a fake `docker` that records its argv and
behaves like a task image whose `/public_tests` is empty until the evaluator
support is staged into it, as upstream's images are.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CODE = Path(os.environ.get("SWECLAR_DIR") or Path(__file__).resolve().parents[1])
STAGE = "cp -a /opt/sweclar/sealed_support/. /public_tests/ && chmod -R a+rX /public_tests"
PREFLIGHT = "python -I /opt/sweclar/preflight.py && python -I /public_tests/preflight.py"

FAKE_DOCKER = r"""#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
with open(os.environ["FAKE_DOCKER_LOG"], "a") as f:
    f.write(json.dumps(args) + "\n")
if args[:1] == ["run"]:
    command = args[-1]
    task_check = command.find("/public_tests/preflight.py")
    staged = command.find("cp -a /opt/sweclar/sealed_support/. /public_tests/")
    if task_check >= 0 and not 0 <= staged < task_check:
        sys.stderr.write("python: can't open file '/public_tests/preflight.py'\n")
        sys.exit(2)
sys.exit(0)
"""

PREPARE_TASK = r"""import json, sys
args = sys.argv[1:]
task = args[args.index("--task") + 1]
out = args[args.index("--catalog") + 1]
spec = json.load(open(__import__("os").environ["FAKE_SPEC"]))
__import__("os").makedirs(__import__("os").path.dirname(out), exist_ok=True)
json.dump({"tasks": {task: spec}}, open(out, "w"))
"""


def spec(sealed, command):
    s = {
        "image_ref": "sweclar-test@sha256:" + "0" * 64,
        "platform": "linux/amd64",
        "preflight_command": command,
        "resources": {"cpus": 2, "memory": "2048m", "shm_size": "256m"},
    }
    if sealed is not None:
        s["phase_sealed_support"] = sealed
    return s


class TestValidation(unittest.TestCase):
    def build(self, task_spec):
        tmp = Path(tempfile.mkdtemp(prefix="swe-clar-build-test-"))
        envs = tmp / "up" / "SWE-Clar" / "environments"
        envs.mkdir(parents=True)
        (envs / "prepare_amd64.py").write_text("")
        (envs / "prepare_task.py").write_text(PREPARE_TASK)
        task = tmp / "up" / "SWE-Clar" / "tasks" / "SWECLAR-999"
        task.mkdir(parents=True)
        (task / "environment.json").write_text(json.dumps({"profile": "python-web"}))
        (tmp / "spec.json").write_text(json.dumps(task_spec))
        bin_dir = tmp / "bin"
        bin_dir.mkdir()
        docker = bin_dir / "docker"
        docker.write_text(FAKE_DOCKER)
        docker.chmod(0o755)
        log = tmp / "docker.jsonl"
        env = {
            **os.environ,
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
            "SWE_CLAR_REAL_DOCKER": str(docker),  # behind hostshim on Apple Silicon
            "FAKE_DOCKER_LOG": str(log),
            "FAKE_SPEC": str(tmp / "spec.json"),
        }
        done = subprocess.run(
            [
                sys.executable,
                str(CODE / "build_env.py"),
                "--upstream",
                str(tmp / "up"),
                "--out",
                str(tmp / "out"),
                "--task",
                "SWECLAR-999",
                "--floor-gib",
                "0",
            ],
            env=env,
            capture_output=True,
            text=True,
        )
        runs = [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []
        return done.returncode, [r for r in runs if r[:1] == ["run"]], tmp

    def assert_disposable(self, argv):
        self.assertIn("--rm", argv)
        self.assertEqual(argv[argv.index("--network") + 1], "none")
        for flag in ("-v", "--volume", "--mount", "--volumes-from"):
            self.assertNotIn(flag, argv)

    def test_sealed_support_task_stages_then_passes(self):
        rc, runs, tmp = self.build(spec(True, PREFLIGHT))
        self.assertEqual(
            rc, 0, "a sealed-support task preflight must pass once its support is staged"
        )
        self.assertEqual(len(runs), 1)
        self.assert_disposable(runs[0])
        self.assertEqual(runs[0][-3:], ["sh", "-c", STAGE + " && " + PREFLIGHT])
        catalog = json.loads((tmp / "out" / "catalog.json").read_text())
        self.assertEqual(catalog["tasks"]["SWECLAR-999"]["preflight_command"], PREFLIGHT)

    def test_not_sealed_task_runs_its_preflight_unchanged(self):
        for sealed in (False, None):
            for command in ("python -I /opt/sweclar/preflight.py", PREFLIGHT):
                rc, runs, _ = self.build(spec(sealed, command))
                self.assertEqual(len(runs), 1)
                self.assert_disposable(runs[0])
                self.assertEqual(runs[0][-3:], ["sh", "-c", command], (sealed, command))
                # an unstaged task check fails exactly as before the fix
                self.assertEqual(rc != 0, "/public_tests/" in command, (sealed, command))


if __name__ == "__main__":
    unittest.main(verbosity=2)

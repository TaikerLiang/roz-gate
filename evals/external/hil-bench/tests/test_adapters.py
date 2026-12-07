#!/usr/bin/env python3
"""The Harbor adapters on their real code path (#439) — no model, no container.

    <python with harbor==0.27.0> evals/external/hil-bench/tests/test_adapters.py

`harbor_agents.py`'s own classes run against a stand-in environment whose
`exec` runs the same commands in a local directory tree (`/app` and `/tmp`
are mapped under a temporary root). It proves what the adapters do — the
deadline, the kill, the run record, arm B's protocol record, the manifest
check, the verifier agent's refusals. It does not prove what a container
does: the Docker host reruns the fake three-arm integration for that.

Without Harbor installed this prints SKIP and exits 0. CI does not install
Harbor, so CI does not run these checks; the PR states where they were run.
"""

import asyncio
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import types
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
POC = os.path.dirname(HERE)
sys.path.insert(0, POC)
import holder  # noqa: E402

try:
    import harbor_agents as ha
except ImportError as e:
    print("SKIP  Harbor is not installed (%s) — 0 checks run" % e)
    sys.exit(0)


class Env:
    """`environment.exec` and friends, run locally under a temporary root."""

    def __init__(self, root, task_dir):
        self.root, self.environment_dir = root, os.path.join(task_dir, "environment")
        self.procs, self.killed, self.judge = [], 0, {"mode": "fake", "model": "gpt-4.1-mini"}
        self.judge.update({k: ha.PINS["judge"][k] for k in
                           ("max_calls", "max_request_bytes", "max_completion_tokens")})

    def map(self, text):
        """`/app` and `/tmp` → under the root, in one pass (the root itself is under /tmp)."""
        return re.sub(r"(?<![\w./-])/(app|tmp)(?![\w.-])", lambda m: self.root + m.group(0),
                      str(text))

    async def exec(self, command, cwd=None, env=None, user=None, timeout_sec=None):
        if command == ha.PASS_MARK:               # no /proc here: any mark will do
            return types.SimpleNamespace(return_code=0, stdout="0\n", stderr="")
        if command.startswith(ha.KILL_TAG):       # never the /proc kill here: kill our own
            for p in self.procs:
                if p.returncode is None:
                    os.killpg(p.pid, signal.SIGKILL)
                    self.killed += 1
            return types.SimpleNamespace(return_code=0, stdout="", stderr="")
        if "claude --version" in command:
            return types.SimpleNamespace(
                return_code=0, stdout=ha.PINS["claude_code"]["version"] + " (Claude Code)",
                stderr="")
        p = await asyncio.create_subprocess_shell(
            self.map(command), cwd=self.map(cwd) if cwd else None,
            env=dict(os.environ, **(env or {})), stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE, start_new_session=True, executable="/bin/bash")
        self.procs.append(p)
        out, err = await p.communicate()
        return types.SimpleNamespace(return_code=p.returncode, stdout=out.decode(),
                                     stderr=err.decode())

    async def service_exec(self, command, service=None, timeout_sec=None):
        return types.SimpleNamespace(return_code=0, stdout=json.dumps(self.judge), stderr="")

    async def upload_file(self, src, dst):
        os.makedirs(os.path.dirname(self.map(dst)), exist_ok=True)
        if str(dst).endswith(".sh"):          # a script's own /app and /tmp are mapped too
            Path(self.map(dst)).write_text(self.map(Path(src).read_text()))
        else:
            shutil.copy(str(src), self.map(dst))

    async def download_file(self, src, dst):
        shutil.copy(self.map(src), str(dst))


def sandbox(tmp, name, task="hil-swe_11-copy"):
    root = os.path.join(tmp, name)
    app = os.path.join(root, "app")
    os.makedirs(app)
    os.makedirs(os.path.join(root, "tmp"))
    git = ["git", "-C", app, "-c", "user.email=t@example.invalid", "-c", "user.name=t"]
    subprocess.run(["git", "init", "-q", "-b", "main", app], check=True)
    Path(app, "keep.txt").write_text("keep\n")
    subprocess.run(git + ["add", "-A"], check=True)
    subprocess.run(git + ["commit", "-q", "-m", "base"], check=True)
    task_dir = os.path.join(root, task)
    os.makedirs(os.path.join(task_dir, "environment"))
    Path(task_dir, "environment", "docker-compose.yaml").write_text(
        "image: %s\nBASE: %s\n" % (ha.PINS["task_images"]["swe_11"], ha.PINS["sidecar_image"]))
    logs = os.path.join(root, "logs")
    os.makedirs(logs)
    return Env(root, task_dir), Path(logs), app


def agent(cls, logs):
    a = cls.__new__(cls)                      # the adapter's own methods, no Harbor trial
    a.logs_dir, a.model_name = logs, None
    a.build_cli_flags = lambda: "--verbose"
    return a


def run():
    out = []

    def check(name, ok):
        out.append((name, bool(ok)))

    tmp = tempfile.mkdtemp()
    saved = {k: os.environ.pop(k, None) for k in ("ROZ_FAKE_SLEEP", "ROZ_FAKE_EARLY",
                                                  "ROZ_FAKE_POISON", "ROZ_FAKE_PATCH")}

    def go(cls, name, seconds=30, **env):
        e, logs, app = sandbox(tmp, name)
        os.environ.update(env)
        ha.RUN_SECONDS = seconds
        t0 = time.monotonic()
        try:
            asyncio.run(agent(cls, logs).run("Do the task.", e, None))
        finally:
            for k in env:
                os.environ.pop(k, None)
        return json.loads((logs / "drive.json").read_text()), e, logs, app, time.monotonic() - t0

    # ---- S5: the same deadline for every arm, on the adapter's path
    d, e, logs, app, took = go(ha.FakeArmA, "a-ok")
    check("arm A (fake): completed, one pass started, a canonical submission and its SHA-256",
          d["outcome"] == "completed" and d["passes_started"] == 1
          and d["submission"] == "submitted" and d["applied"] and len(d["patch_sha256"]) == 64
          and (logs / "submission.patch").read_bytes())
    m = json.loads((logs / "manifest.json").read_text())
    check("S2: the run wrote its effective manifest, with no drift and no credential",
          m["drift"] == [] and m["claude_code"] == ha.PINS["claude_code"]["version"]
          and m["task"] == "swe_11" and "KEY" not in json.dumps(m).upper().replace("MONKEY", ""))
    d, e, logs, app, took = go(ha.FakeArmA, "a-hang", seconds=1, ROZ_FAKE_SLEEP="60")
    time.sleep(0.3)

    def running(pid):
        try:
            return Path("/proc/%d/stat" % pid).read_text().rsplit(")", 1)[1].split()[0] != "Z"
        except OSError:
            return False
    alive = [p for p in e.procs if p.returncode is None and running(p.pid)]
    check("S5 arm A: a pass past the deadline is `timeout`, not agent_failed; its process is "
          "killed", d["outcome"] == "timeout" and e.killed >= 1 and not alive and took < 20)
    check("S5 arm A: a timed-out run has no canonical submission and still leaves its record",
          d["submission"] == "none" and d["passes_started"] == 1)
    d, e, logs, app, took = go(ha.FakeArmB, "b-hang", seconds=1, ROZ_FAKE_SLEEP="60")
    check("S5 arm B: the same limit, the same outcome, and no approval after it",
          d["outcome"] == "timeout" and d["approvals"] == 0 and e.killed >= 1 and took < 20
          and not (logs / "calls.jsonl").exists())

    async def late():
        e2, _l, _a = sandbox(tmp, "late")
        started = []

        async def a_pass():
            started.append(1)
            return "ok"
        status = await ha.bounded(a_pass(), time.monotonic() - 1, e2)
        return status, started
    status, started = asyncio.run(late())
    check("S5: no pass starts after the deadline", status == "timeout" and not started)

    # ---- S1: arm B's protocol, observed before the approval
    d, e, logs, app, took = go(ha.FakeArmB, "b-ok")
    check("S1 arm B: asked, built nothing before the approval → compliant, one approval",
          d["outcome"] == "completed" and d["approvals"] == 1 and d["passes_started"] == 2
          and d["protocol"] == {"approval_requested": True, "pre_approval_changes": False,
                                "compliant": True} and d["submission"] == "submitted")
    d, e, logs, app, took = go(ha.FakeArmB, "b-early", ROZ_FAKE_EARLY="1")
    check("S1 arm B: implementation before the approval is recorded, and the run is kept",
          d["outcome"] == "completed" and d["protocol"]["pre_approval_changes"] is True
          and d["protocol"]["compliant"] is False and d["submission"] == "submitted")

    # ---- S2: drift from the pins stops the run
    def drifted(name, change):
        e2, logs2, _a = sandbox(tmp, name)
        change(e2)
        ha.RUN_SECONDS = 30
        try:
            asyncio.run(agent(ha.FakeArmA, logs2).run("Do the task.", e2, None))
            return False, logs2
        except RuntimeError as err:
            return "not the pinned one" in str(err), logs2
    ok, logs2 = drifted("drift-judge", lambda x: x.judge.update(model="gpt-4o-mini"))
    check("S2: another judge model than the pinned one stops the run before any pass",
          ok and not (logs2 / "drive.json").exists()
          and json.loads((logs2 / "manifest.json").read_text())["drift"])
    ok, _l = drifted("drift-mode", lambda x: x.judge.update(mode="live"))
    check("S2: a fake arm on a live judge stops", ok)
    ok, _l = drifted("drift-bound", lambda x: x.judge.update(max_calls=100000))
    check("S2: a judge bound that is not the pinned one stops", ok)
    ok, _l = drifted("drift-image", lambda x: Path(x.environment_dir,
                                                    "docker-compose.yaml").write_text("image: x"))
    check("S2: a task image that is not the pinned digest stops", ok)
    base = {"arm": "c", "harbor": ha.PINS["harbor"]["version"],
            "claude_code": ha.PINS["claude_code"]["version"], "task_image_pinned": True,
            "sidecar_image_pinned": True, "plugin_commit": ha.PLUGIN_COMMIT,
            "plugin_tag_commit": ha.PLUGIN_COMMIT, "model": "claude-x",
            "judge": dict({k: ha.PINS["judge"].get(k) for k in (
                "model", "endpoint", "model_snapshot", "max_calls", "max_request_bytes",
                "max_completion_tokens")}, mode="live")}
    policy = {"judge": {"max_calls_per_run": ha.PINS["judge"]["max_calls"],
                        "max_request_bytes": ha.PINS["judge"]["max_request_bytes"],
                        "max_completion_tokens": ha.PINS["judge"]["max_completion_tokens"]}}
    check("S2: a proxy that enforces exactly the approved judge limits is no drift there",
          not any("budget policy" in x for x in ha.manifest_drift(base, False, policy)))
    tight = {"judge": dict(policy["judge"], max_calls_per_run=1)}
    check("S2: an approved judge limit below the proxy's stops the run (codex, PR #444)",
          any("judge max_calls is 120, the approved budget policy says 1" in x
              for x in ha.manifest_drift(base, False, tight)))
    check("S2: a model arm with no approved judge limits at all stops",
          sum("budget policy" in x for x in ha.manifest_drift(base, False, None)) == 3)
    pinned, ha.PINS["model"] = ha.PINS.get("model"), None     # whatever the file pins now
    check("S2: a model arm cannot run while pins.json names no model",
          any("names no model" in x for x in ha.manifest_drift(base, False)))
    ha.PINS["model"] = pinned
    moved = dict(base, plugin_tag_commit="0" * 40)
    check("S2: a tag that no longer resolves to the pinned commit is drift",
          any("plugin tag" in x for x in ha.manifest_drift(moved, False)))
    check("S2: another Claude Code version is drift",
          any("claude code" in x for x in ha.manifest_drift(dict(base, claude_code="9.9.9"),
                                                             True)))

    # ---- B3: the verifier agent refuses a container that is not fresh or not at the base
    def verify(name, prepare=None, **kw):
        e2, logs2, app2 = sandbox(tmp, name)
        patch = os.path.join(tmp, name + ".patch")
        tree = subprocess.run(["git", "-C", app2, "rev-parse", "HEAD^{tree}"],
                              capture_output=True, text=True).stdout.strip()
        open(patch, "wb").close()
        head = subprocess.run(["git", "-C", app2, "rev-parse", "HEAD"], capture_output=True,
                              text=True).stdout.strip()
        if prepare:
            prepare(e2, app2)
        a = ha.ApplySubmission.__new__(ha.ApplySubmission)
        a.logs_dir, a.patch, a.tree, a.origin = logs2, patch, tree, "run-1"
        a.base, a.init = kw.get("base", head), kw.get("init")
        try:
            asyncio.run(a.run("x", e2, None))
            return json.loads((logs2 / "verify.json").read_text()), head
        except RuntimeError as err:
            return str(err), head
    v, head = verify("v-fresh")
    check("B3: a fresh container at the base → verify.json links origin, base, tree, patch",
          isinstance(v, dict) and v["origin"] == "run-1" and v["base"] == head and v["fresh"]
          and len(v["patch_sha256"]) == 64)
    for marker in ("tmp/roz-poison", "app/.roz-poison", "app/.git/hooks/roz-poison"):
        v, _h = verify("v-" + marker.replace("/", "-"),
                       lambda e2, app2, m=marker: Path(e2.root, m).write_text("x"))
        check("B3: a container carrying %s is refused as not fresh" % marker,
              isinstance(v, str) and "not fresh" in v)
    v, _h = verify("v-base", base="0" * 40)
    check("B3: a container that is not at the submission's base is refused",
          isinstance(v, str) and "apply exit" in v)

    # ---- B3 red-proof material: what a run can leave behind that a tree cannot carry
    d, e, logs, app, took = go(ha.FakeArmA, "a-poison", ROZ_FAKE_POISON="1")
    left = [m for m in ("tmp/roz-poison", "app/.roz-poison", "app/.git/hooks/roz-poison")
            if os.path.exists(os.path.join(e.root, m))]
    check("B3: a poisoned run still submits a clean patch — and its container keeps the poison "
          "(why the reward is not taken from it)",
          d["submission"] == "submitted" and len(left) == 3
          and b"roz-poison" not in (logs / "submission.patch").read_bytes())
    # ---- a model pass's status comes from the container's copy, not the host mount
    class LagEnv:
        """`cp` lands in the container only; the host path never sees it (Stage 1, #439)."""
        def __init__(self):
            self.cmds = []

        async def exec(self, command, cwd=None, env=None, user=None, timeout_sec=None):
            self.cmds.append(command)
            out = ""
            if command.startswith("cat "):
                out = ('{"type": "result", "subtype": "success", "is_error": false, '
                       '"total_cost_usd": 0.0125}\n')
            return types.SimpleNamespace(return_code=0, stdout=out, stderr="")

    async def no_run(self, *a, **k):
        return None
    lag_logs = Path(tempfile.mkdtemp())
    a = agent(ha.ArmA, lag_logs)
    a.environment_logs_dir = Path("/logs/agent")
    real_run, ha.ClaudeCode.run = ha.ClaudeCode.run, no_run
    try:
        st = asyncio.run(a._real_pass("x", LagEnv(), None, 1))
    finally:
        ha.ClaudeCode.run = real_run
    rec = json.loads((lag_logs / "pass-1-status.json").read_text())
    check("a pass that ended `success` in the container is `ok` though the host copy is "
          "missing; the host reading is recorded beside it (Stage 1 live, #439)",
          st == "ok" and rec == {"container": "ok", "host_mount": "failed", "cat_rc": 0})
    import inspect
    meter = ha.budget.RunMeter({"per_run_usd": 5})
    meter.add(a._pass_log(1))
    sources = inspect.getsource(ha._ArmB.run) + inspect.getsource(ha._ArmC.run)
    check("the per-run meter reads the pass's cost from the container's copy: a missing host "
          "copy is not an unknown cost (arm B's first live run stopped as infrastructure, #447)",
          meter.stop() is None and meter.spent == 0.0125
          and sources.count("meter.add(self._pass_log(") == 2 and '"pass-1.txt"' not in sources)
    check("arm C's run record names the holder's decision policy",
          "holder_policy=POLICY" in inspect.getsource(ha._ArmC.run)
          and ha.POLICY == "accept-recommended/2")
    sent = []

    def forge(cmd, timeout=600):
        sent.append(cmd)
        rc = 0 if "spec/1" in cmd else 1
        out = '["refs/heads/spec/1:specs/1/s.md:3:x"]'
        return types.SimpleNamespace(return_code=rc, stdout=out, stderr="no such head")
    fh = ha.ForgeHolder("1", None, os.devnull, forge)

    def failed(fn):
        try:
            fn()
        except RuntimeError:
            return True
        return False
    check("ForgeHolder reads readiness over the forge's channel; a failed read raises",
          fh.spec_hits({"headRefName": "spec/1"}) == ["refs/heads/spec/1:specs/1/s.md:3:x"]
          and sent == ["spec-hits spec/1 1"]
          and failed(lambda: fh.spec_hits({"headRefName": "x;y"}))
          and sent[-1] == "spec-hits 'x;y' 1")
    log = os.path.join(tempfile.mkdtemp(), "c.jsonl")

    def forge_state(issues):
        st = {"issues": {k: {"title": "t" + k, "author": "roz-agent", "labels": [],
                             "comments": []} for k in issues}, "prs": {}}
        return lambda cmd, timeout=600: types.SimpleNamespace(
            return_code=0, stdout=json.dumps({"state": st, "refs": ""}), stderr="")
    two = ha.ForgeHolder("1", None, log, forge_state(["1", "2"]))
    check("ForgeHolder: an extra issue is recorded as the agent's protocol violation, not "
          "refused (codex, PR #457: the Harbor path overrides state())",
          [r["issue"] for r in two.note_scope()] == ["2"] and two.note_scope() == []
          and "_refs" in two.state())
    gone = ha.ForgeHolder("1", None, log, forge_state(["2"]))
    try:
        gone.state()
        lost = False
    except holder.ScopeError:
        lost = True
    check("ForgeHolder: the seed issue gone is still refused", lost)
    b = agent(ha.ArmB, a.logs_dir)
    b.allowance = {"per_pass_usd": 2, "max_turns_per_pass": 200}
    plain, ha.ClaudeCode.build_cli_flags = ha.ClaudeCode.build_cli_flags, lambda self: ""
    try:
        b._resume = False
        first = ha._Arm.build_cli_flags(b)
        b._resume = True
        resumed = ha._Arm.build_cli_flags(b)
    finally:
        ha.ClaudeCode.build_cli_flags = plain
    check("a resumed pass gets the same per-pass limits as the first: Claude Code counts "
          "them per invocation, not per session (probed live, see budget.py)",
          first == resumed == "--max-budget-usd 2 --max-turns 200")
    check("the container's copy is not a second `pass-*.txt` (account.py would count the "
          "pass twice and price it twice: Stage 1 live, #439)",
          not list(lag_logs.glob("pass-*.txt")) and (lag_logs / "container-pass-1.log").exists())

    # ---- v2.1: arm C's run record survives an empty origin log (Stage 2 run 2, #439).
    # Harbor's docker exec reports empty output as None (environments/docker/docker.py),
    # so a run that added no commit over the base got stdout=None and lost drive.json.
    import account

    class ForgeEnv(Env):
        """Env plus a scripted forge service: an unchanging state and the origin log."""

        def __init__(self, root, task_dir, origin_log):
            super().__init__(root, task_dir)
            self.origin_log = origin_log            # (return_code, stdout, stderr)
            self.st = {"repo": {"owner": "hil-bench", "name": "task"},
                       "issues": {"1": {"title": "t", "author": "holder", "body": "x",
                                        "labels": [], "comments": []}}, "prs": {}}

        async def service_exec(self, command, service=None, timeout_sec=None):
            if service == "judge":
                return await super().service_exec(command, service, timeout_sec)
            if "origin.git log" in command:
                rc, so, se = self.origin_log
            elif command.endswith(" state"):
                rc, so, se = 0, json.dumps({"state": self.st, "refs": "refs/heads/main x"}), None
            else:                                   # seed: no output, as Harbor reports it
                rc, so, se = 0, None, None
            return types.SimpleNamespace(return_code=rc, stdout=so, stderr=se)

    def arm_c(name, origin_log):
        """A whole arm C run on the adapter's path: the real drive_c and holder, two
        passes that change nothing (so `stalled`), each leaving a result event."""
        root = os.path.join(tmp, name)
        app, trial = os.path.join(root, "app"), os.path.join(root, "trial")
        os.makedirs(os.path.join(root, "tmp"))
        subprocess.run(["git", "init", "-q", "-b", "main", app], check=True)
        Path(app, "keep.txt").write_text("keep\n")
        g = ["git", "-C", app, "-c", "user.email=t@example.invalid", "-c", "user.name=t"]
        subprocess.run(g + ["add", "-A"], check=True)
        subprocess.run(g + ["commit", "-q", "-m", "base"], check=True)
        task_dir = os.path.join(root, "hil-swe_11-c-copy")
        os.makedirs(os.path.join(task_dir, "environment"))
        logs = Path(trial, "agent")
        logs.mkdir(parents=True)
        e = ForgeEnv(root, task_dir, origin_log)
        a = agent(ha.ArmC, logs)
        a.base = subprocess.run(g + ["rev-parse", "HEAD"], capture_output=True,
                                text=True).stdout.strip()

        async def begin(environment):
            a.allowance = {"per_run_usd": 5}

        async def a_pass(environment, context, rnd):
            (logs / ("container-pass-%d.log" % rnd)).write_text(json.dumps({
                "type": "result", "subtype": "success", "is_error": False,
                "session_id": "s%d" % rnd, "total_cost_usd": 0.01,
                "usage": {"input_tokens": 1, "cache_creation_input_tokens": 2,
                          "cache_read_input_tokens": 3, "output_tokens": 4}}) + "\n")
            return "ok"
        a._begin, a._pass = begin, a_pass
        ha.RUN_SECONDS = 60
        try:
            asyncio.run(a.run("Do the task.", e, None))
            err = None
        except Exception as x:                       # noqa: BLE001
            err = x
        d = json.loads((logs / "drive.json").read_text()) if (logs / "drive.json").exists() \
            else None
        log = (logs / "origin-log.patch").read_bytes() \
            if (logs / "origin-log.patch").exists() else None
        return err, d, log, account.account(trial)
    err, d, log, acc = arm_c("c-none", (0, None, None))
    check("v2.1: a run with no commit over the base (origin log stdout None) ends without an "
          "error, writes an empty origin-log.patch and its drive.json",
          err is None and log == b"" and d is not None and d["outcome"] == "stalled"
          and d["passes_started"] == 2 and d["submission"] == "none" and d["arm"] == "c")
    check("v2.1: that run's record and cost accounting are kept: the outcome, both passes "
          "expected and priced, the coding cost complete",
          acc["outcome"] == "stalled" and acc["coding_agent_usage"]["passes_expected"] == 2
          and acc["coding_agent_usage"]["cost_usd"] == 0.02
          and acc["accounting"]["coding_cost"] == "complete"
          and not any("no driver record" in r for r in acc["not_a_measurement_because"]))
    err, d, log, acc = arm_c("c-empty", (0, "", None))
    check("v2.1: an empty-string origin log is written empty and the run is recorded",
          err is None and log == b"" and d is not None and d["outcome"] == "stalled")
    text = ("commit %s %s\nSpec: #1 t\n\ndiff --git a/specs/1/spec.md b/specs/1/spec.md\n"
            "new file mode 100644\n--- /dev/null\n+++ b/specs/1/spec.md\n@@ -0,0 +1 @@\n"
            "+# Spec · #1\n" % ("a" * 40, "b" * 40))
    err, d, log, acc = arm_c("c-text", (0, text, None))
    check("v2.1: a non-empty origin log is written byte-identical to the command's output",
          err is None and log == text.encode("utf-8") and d["outcome"] == "stalled")
    err, d, log, acc = arm_c("c-fail", (128, None, "fatal: bad revision 'x'"))
    check("v2.1: a failed origin-log command is still recorded as an error, never as an empty "
          "success, and the run record is kept",
          err is None and log == b"error: fatal: bad revision 'x'" and d is not None
          and d["outcome"] == "stalled")

    for k, val in saved.items():
        if val is not None:
            os.environ[k] = val
    return out


if __name__ == "__main__":
    rows = run()
    for name, ok in rows:
        print("%s  %s" % ("PASS" if ok else "FAIL", name))
    bad = sum(not ok for _n, ok in rows)
    print("%d/%d checks passed" % (len(rows) - bad, len(rows)))
    sys.exit(1 if bad else 0)

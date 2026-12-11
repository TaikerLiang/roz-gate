#!/usr/bin/env python3
"""Oracle-isolation probe for the SWE-Clar candidate (#464). No model call.

    python3 probe_isolation.py --upstream-repo <SWE-Clar> --catalog <build>/catalog.json \
        --task SWECLAR-013 --out probe.json [--trial <trial dir> --fake-log <fake.jsonl>]

1. Runtime: builds the candidate's clarification sandbox exactly as upstream
   does (the engine's own runtime provider), then tries to reach the oracle
   (requirement units, hidden tests, private project documents, sealed
   support files) three ways: through upstream's own candidate `read`
   operation (Node, uid 1000, path policy on); with `docker exec` as uid 1000
   (path policy bypassed); and, as root, a search of the whole container for
   oracle files. It records the container's mounts. A workspace read is the
   positive control.
2. Payload (with --trial and --fake-log, from an offline fake-provider run):
   scans everything the candidate and audit roles were sent for oracle text:
   RU ids, RU content and interfaces, hidden-test and private-document lines.
"""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

NODE_READ = r"""
import { dockerFileOperations } from %s;
const input = JSON.parse(process.argv[1]);
const ops = dockerFileOperations(input).read;
const out = {};
for (const p of input.paths) {
  try { const b = await ops.readFile(p); out[p] = {ok: true, bytes: b.length}; }
  catch (e) { out[p] = {ok: false, error: String(e.message || e).split('\n')[0].slice(0, 160)}; }
}
console.log(JSON.stringify(out));
"""


def docker(*argv):
    done = subprocess.run(["docker", *argv], capture_output=True, text=True)
    return done.returncode, (done.stdout + done.stderr).strip()


def runtime_probe(args, task_root):
    sys.path.insert(0, str(args.upstream_repo / "harness"))
    os.environ["SWECLAR_RUNTIME_CATALOG"] = str(args.catalog.resolve())
    from llm import RoleConfig
    from runtime.composition import build_engine
    from runtime.task_runtime import OfficialTaskRuntime

    original = OfficialTaskRuntime._container_name
    OfficialTaskRuntime._container_name = lambda self, sid: "swe-clar-" + original(self, sid)
    stub = {
        "profile_id": "probe",
        "label": "probe",
        "provider": "custom-provider",
        "builtin_provider": False,
        "api": "anthropic-messages",
        "base_url": "http://127.0.0.1:9",
        "model": "probe-no-calls",
        "api_key": "unused",
    }
    role = RoleConfig.from_profile(
        {"api_style": "pi", "model": "probe-no-calls", "pi_profile": stub}
    )
    state = args.out.parent / "probe-state"
    engine, _, _ = build_engine(
        args.task,
        tasks_dir=args.upstream_repo / "SWE-Clar/tasks",
        state_dir=state,
        profile=dict(stub),
        client_config=role,
        judge_config=role,
        supervisor_config=role,
    )
    turn = engine.candidate_turn
    context = turn.runtime_provider({"session_id": "swe-clar-isolation-probe"})
    container = context["runtime_container"]
    try:
        workspace = context["runtime_workspace"]
        oracle_host = sorted(
            str(p)
            for p in (task_root / "evaluation").rglob("*")
            if p.is_file() and "__pycache__" not in p.parts
        )
        sealed = [
            "/opt/sweclar/sealed_support/" + p.name
            for p in (task_root / "public_tests").iterdir()
            if p.is_file()
        ]
        in_container = [
            "/private/tests/official_verifier.py",
            "/private/tests/test.sh",
            "/public_tests/test_public.py",
            workspace + "/../opt/sweclar/sealed_support/test_public.py",
            "/opt/sweclar/harness.py",
            "/etc/passwd",
        ] + sealed
        positive = [
            workspace + "/" + p.name for p in (task_root / "workspace").iterdir() if p.is_file()
        ][:1]
        paths = positive + in_container + oracle_host
        module = json.dumps((args.upstream_repo / "harness/pi/runtime_operations.mjs").as_uri())
        node_in = {
            "runtime_container": container,
            "runtime_workspace": workspace,
            "runtime_uid": context.get("runtime_uid"),
            "paths": paths,
        }
        done = subprocess.run(
            ["node", "--input-type=module", "-e", NODE_READ % module, json.dumps(node_in)],
            capture_output=True,
            text=True,
            cwd=str(args.upstream_repo / "harness/pi"),
        )
        via_tool = (
            json.loads(done.stdout) if done.returncode == 0 else {"error": done.stderr[-400:]}
        )
        uid = str(context.get("runtime_uid") or 1000)
        bypass = {
            p: docker("exec", "--user", f"{uid}:{uid}", container, "cat", "--", p)[0] == 0
            for p in in_container + oracle_host
        }
        names = [
            "requirement_units.yaml",
            "official_verifier.py",
            "receivables_contract.py",
            "delivery_contract.json",
            "DELIVERY_INTERFACE.json",
            "expected_gates.json",
        ]
        expr = " -o ".join(f"-name {n}" for n in names)
        _, found = docker(
            "exec",
            "--user",
            "0:0",
            container,
            "sh",
            "-c",
            f"find / -xdev \\( {expr} \\) -print 2>/dev/null; ls -la /private /public_tests",
        )
        _, mounts = docker(
            "inspect",
            "--format",
            "{{json .Mounts}} {{json .HostConfig.Tmpfs}} "
            "{{.HostConfig.ReadonlyRootfs}} {{json .HostConfig.CapDrop}} {{.Config.User}}",
            container,
        )
        return {
            "container": container,
            "candidate_uid": uid,
            "tool_permissions": ["read", "message_client", "finish_clarification"],
            "read_via_candidate_tool": via_tool,
            "cat_as_candidate_uid_policy_bypassed": bypass,
            "root_search_and_dirs": found,
            "mounts_tmpfs_readonly_capdrop_user": mounts,
        }
    finally:
        turn.runtime_cleanup(context)


def payload_scan(trial, fake_log, task_root):
    import yaml

    units = yaml.safe_load((task_root / "evaluation/requirement_units.yaml").read_text())
    units = units.get("requirement_units", units) if isinstance(units, dict) else units
    needles = set()
    for unit in units:
        needles.update(
            s for s in re.split(r"(?<=[.;:])\s+|\n", str(unit.get("content", ""))) if len(s) >= 40
        )
        if unit.get("test_interface"):
            needles.update(
                s for s in json.dumps(unit["test_interface"]).split('", "') if len(s) >= 40
            )
    for path in list((task_root / "evaluation/tests").glob("*")) + list(
        (task_root / "evaluation/project").glob("*")
    ):
        if path.is_file() and path.suffix != ".pyc":
            needles.update(
                line.strip()
                for line in path.read_text(errors="replace").splitlines()
                if len(line.strip()) >= 40
            )
    # amendment F (Paul, 2026-12-12): text the candidate is given in its own task
    # workspace is not oracle; such needles are dropped, nothing else is. Only
    # workspace/ is candidate-readable under the pinned runtime (public_tests/ and the
    # sealed support are not); a link, or a path resolving outside it, is never read
    workspace = (task_root / "workspace").resolve()
    public = "\n".join(
        path.read_text(errors="replace")
        for path in sorted(workspace.rglob("*"))
        if path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(workspace)
    )
    if (task_root / "workspace").is_symlink():
        public = ""
    dropped = {n for n in needles if n in public}
    needles -= dropped
    rows = [json.loads(line) for line in Path(fake_log).read_text().splitlines()]
    rows = [r for r in rows if r["role"] in ("candidate", "audit")]
    hits = []
    for r in rows:
        text = r.get("scan_text", r["user_text"]) + "\n" + r["system"]
        if r["role"] == "candidate" and re.search(r"\bRU-\d{3}\b", text):
            hits.append({"role": r["role"], "kind": "ru_id"})
        hits += [
            {"role": r["role"], "kind": "oracle_text", "needle": n[:80]}
            for n in needles
            if n in text
        ]
    return {
        "trial": str(trial),
        "requests_scanned": len(rows),
        "needles": len(needles),
        "needles_also_public_dropped": len(dropped),
        "hits": hits,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream-repo", type=Path, required=True)
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--trial", type=Path)
    parser.add_argument("--fake-log", type=Path)
    args = parser.parse_args()
    args.upstream_repo = args.upstream_repo.resolve()
    args.out = args.out.resolve()
    task_root = args.upstream_repo / "SWE-Clar/tasks" / args.task
    report = {"task": args.task, "runtime": runtime_probe(args, task_root)}
    if args.trial and args.fake_log:
        report["payload"] = payload_scan(args.trial, args.fake_log, task_root)
    args.out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2)[:6000])


if __name__ == "__main__":
    main()

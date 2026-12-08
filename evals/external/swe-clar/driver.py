#!/usr/bin/env python3
"""Run one SWE-Clar trial, stages 1 + 3 only, for arm U or arm R (#464).

    python3 driver.py --arm U --task SWECLAR-013 --models models.json \
        --limits limits.json --upstream-repo <SWE-Clar checkout> \
        --catalog <build>/catalog.json --out <new trial dir>

What it does, and nothing else:
- arm R appends `appendix.txt` to upstream's CLARIFICATION_SYSTEM, in memory,
  after checking its sha256 against `freeze.json`. Arm U runs upstream's
  prompt unchanged. No upstream file is edited in either arm.
- it drives upstream's own step engine (as `harness.py run` does) and stops
  when the cursor reaches `coding.agent`: clarification and the audit have
  run, implementation (stage 2) never starts.
- it starts `meter.py` and points every role's base_url at it, so the trial's
  cost cap and wall-time limit are enforced outside the agent; the same
  `limits.json` serves both arms. It also stops the run itself at the
  wall-time limit.
- runtime containers are named `swe-clar-<upstream name>`.
- a held-out task is refused unless `--allow-held-out` is given (Phase 3).

Output in --out: the session JSON, `ledger.jsonl` (one row per model call),
`manifest.json` (arm, hashes, limits, stop reason, cost per role), and
upstream's state directory.
"""

import argparse
import hashlib
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
KNOWN = {"anthropic": "https://api.anthropic.com", "openai": "https://api.openai.com"}
ROLE_ORDER = ("candidate", "client", "supervisor", "judge")


class WallTime(BaseException):
    """Not an Exception: upstream's step engine records and retries Exceptions."""


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def metered(url, role, port):
    for name, base in KNOWN.items():
        if url.rstrip("/").startswith(base):
            return f"http://127.0.0.1:{port}/{role}/{name}" + url.rstrip("/")[len(base) :]
    raise SystemExit(f"{role}: base_url {url!r} is not a known provider ({', '.join(KNOWN)})")


def metered_config(models, port, auth_path):
    cfg = json.loads(json.dumps(models))
    cfg["candidate"]["base_url"] = metered(cfg["candidate"]["base_url"], "candidate", port)
    cfg["candidate"]["auth_path"] = auth_path
    for role in ("client", "supervisor", "judge"):
        profile = cfg[role]["pi_profile"]
        profile["base_url"] = metered(profile["base_url"], role, port)
        profile["auth_path"] = auth_path
        if cfg[role].get("base_url"):
            cfg[role]["base_url"] = metered(cfg[role]["base_url"], role, port)
    return cfg


def start_meter(out, cap_usd, deadline, upstreams):
    portfile = out / "meter.port"
    portfile.unlink(missing_ok=True)  # a resumed grading run must not read the old meter's port
    argv = [
        sys.executable,
        str(HERE / "meter.py"),
        "--prices",
        str(HERE / "prices.json"),
        "--cap-usd",
        str(cap_usd),
        "--deadline",
        str(deadline),
        "--ledger",
        str(out / "ledger.jsonl"),
        "--portfile",
        str(portfile),
    ]
    for name, url in upstreams.items():
        argv += ["--upstream", f"{name}={url}"]
    process = subprocess.Popen(
        argv, stdout=subprocess.DEVNULL, stderr=(out / "meter.log").open("w")
    )
    for _ in range(100):
        if portfile.exists() and portfile.read_text().strip():
            return process, int(portfile.read_text())
        if process.poll() is not None:
            raise SystemExit("meter failed to start; see meter.log")
        time.sleep(0.1)
    process.kill()
    raise SystemExit("meter did not report a port")


def cost_by_role(ledger):
    totals = {}
    if not ledger.exists():
        return totals
    for line in ledger.read_text().splitlines():
        row = json.loads(line)
        role = totals.setdefault(
            row["role"], {"calls": 0, "refused": 0, "cost_usd": 0.0, "complete": True}
        )
        role["calls"] += 1
        role["refused"] += 1 if row.get("refused") else 0
        role["cost_usd"] = round(role["cost_usd"] + row["cost_usd"], 6)
        role["complete"] = role["complete"] and row.get("complete") is True
    return totals


def run_trial(args, cfg, out, deadline, appendix):
    harness = args.upstream_repo / "harness"
    sys.path.insert(0, str(harness))
    os.environ["SWECLAR_RUNTIME_CATALOG"] = str(args.catalog.resolve())
    import prompts
    from llm import RoleConfig
    from runtime.composition import build_engine
    from runtime.delivery_contract import require_experiment_ready
    from runtime.retries import advance, should_continue
    from runtime.task_runtime import OfficialTaskRuntime

    upstream_prompt = prompts.CLARIFICATION_SYSTEM
    if appendix is not None:
        prompts.CLARIFICATION_SYSTEM = upstream_prompt + "\n\n" + appendix
    original_name = OfficialTaskRuntime._container_name
    OfficialTaskRuntime._container_name = lambda self, sid: "swe-clar-" + original_name(self, sid)

    dataset = (args.upstream_repo / "SWE-Clar").resolve()
    require_experiment_ready(dataset)
    state = out / "state"
    profile = dict(cfg["candidate"])
    key_env = profile.pop("api_key_env", None)
    if key_env:
        profile["api_key"] = os.environ[key_env]
    engine, _, _ = build_engine(
        args.task,
        tasks_dir=dataset / "tasks",
        state_dir=state,
        profile=profile,
        client_config=RoleConfig.from_profile(cfg["client"]),
        judge_config=RoleConfig.from_profile(cfg["judge"]),
        supervisor_config=RoleConfig.from_profile(cfg["supervisor"]),
        audit_scoring=cfg.get("audit_scoring", "legacy"),
    )
    # Same model and key as the candidate, its own meter route: audit spend is
    # measurement, not the candidate's operational cost.
    engine.audit_turn.profile["base_url"] = profile["base_url"].replace("/candidate/", "/audit/", 1)
    current = engine.create_run(
        None,
        benchmark_mode="clarify",
        execution_mode="auto",
        experiment_version=cfg.get("experiment_version", "swe-clar"),
    )
    sid = current["session_id"]
    stop = None
    steps = 0

    def on_alarm(*_):
        raise WallTime()

    signal.signal(signal.SIGALRM, on_alarm)
    signal.alarm(max(1, int(deadline - time.time())))
    try:
        current = engine.finish_initialization(sid)
        while True:
            if current.get("cursor") == "coding.agent":
                stop = "stage_stop: audit complete, coding not started"
                break
            if not should_continue(current, engine.TERMINAL):
                stop = f"terminal: {current['status']}"
                break
            print(
                json.dumps(
                    {
                        "session_id": sid,
                        "cursor": current.get("cursor"),
                        "status": current["status"],
                    }
                ),
                flush=True,
            )
            current = advance(engine, sid)
            steps += 1
    except WallTime:
        stop = "wall_time_limit"
    finally:
        signal.alarm(0)
        current = engine.repository.get_session(sid)
        (out / (sid + ".json")).write_text(json.dumps(current, ensure_ascii=False, indent=2) + "\n")
    return {
        "session_id": sid,
        "steps": steps,
        "stop": stop,
        "status": current["status"],
        "cursor": current.get("cursor"),
        "clarification_system_sha256": hashlib.sha256(
            prompts.CLARIFICATION_SYSTEM.encode()
        ).hexdigest(),
        "upstream_clarification_system_sha256": hashlib.sha256(
            upstream_prompt.encode()
        ).hexdigest(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", choices=["U", "R"], required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--limits", type=Path, required=True)
    parser.add_argument("--upstream-repo", type=Path, required=True)
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--allow-held-out", action="store_true")
    parser.add_argument(
        "--upstream",
        action="append",
        default=[],
        help="provider=URL the meter forwards to (tests only); default the real APIs",
    )
    args = parser.parse_args()
    args.upstream_repo = args.upstream_repo.resolve()

    freeze = json.loads((HERE / "freeze.json").read_text())
    if args.task != freeze["development_task"] and not args.allow_held_out:
        raise SystemExit(
            f"{args.task} is not the development task; "
            "held-out runs need --allow-held-out (Phase 3 approval)"
        )
    commit = subprocess.run(
        ["git", "-C", str(args.upstream_repo), "rev-parse", "HEAD"], capture_output=True, text=True
    ).stdout.strip()
    if commit != freeze["upstream"]["commit"]:
        raise SystemExit(
            f"upstream checkout is at {commit}, not the pin {freeze['upstream']['commit']}"
        )
    appendix = None
    if args.arm == "R":
        path = HERE / "appendix.txt"
        if sha256(path) != freeze["appendix"]["sha256"]:
            raise SystemExit("appendix.txt differs from the frozen sha256; refusing")
        appendix = path.read_text()
    limits = json.loads(args.limits.read_text())
    for key in ("cap_usd_per_trial", "grading_cap_usd_per_trial", "wall_seconds_per_trial"):
        if not isinstance(limits.get(key), (int, float)) or limits[key] <= 0:
            raise SystemExit(f"limits.json: {key} must be a positive number")
    if not limits.get("approved_by"):
        raise SystemExit("limits.json: approved_by is empty; no trial runs on unapproved limits")
    out = args.out.resolve()
    out.mkdir(parents=True)
    upstreams = {**KNOWN, **dict(item.split("=", 1) for item in args.upstream)}
    started = time.time()
    deadline = started + limits["wall_seconds_per_trial"]
    meter, port = start_meter(out, limits["cap_usd_per_trial"], deadline, upstreams)
    models = json.loads(args.models.read_text())
    cfg = metered_config(models, port, str(out / "pi-auth" / "auth.json"))
    (out / "models.metered.json").write_text(json.dumps(cfg, indent=2) + "\n")
    result = {}
    try:
        result = run_trial(args, cfg, out, deadline, appendix)
    finally:
        meter.terminate()
        meter.wait(timeout=10)
        roles = cost_by_role(out / "ledger.jsonl")
        manifest = {
            "issue": 464,
            "arm": args.arm,
            "task": args.task,
            "upstream_commit": commit,
            "appendix_sha256": freeze["appendix"]["sha256"] if appendix is not None else None,
            "models_sha256": sha256(args.models),
            "limits": limits,
            "limits_sha256": sha256(args.limits),
            "prices_sha256": sha256(HERE / "prices.json"),
            "started_at": started,
            "wall_seconds": round(time.time() - started, 1),
            "cost_usd": {
                "candidate_operational": roles.get("candidate", {}).get("cost_usd", 0.0),
                "measurement": round(
                    sum(v["cost_usd"] for k, v in roles.items() if k != "candidate"), 6
                ),
                "by_role": roles,
            },
            **result,
        }
        (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        print(
            json.dumps(
                {k: manifest[k] for k in ("arm", "task", "wall_seconds", "cost_usd")}
                | {"stop": result.get("stop")}
            )
        )


if __name__ == "__main__":
    main()

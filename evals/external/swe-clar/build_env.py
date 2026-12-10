#!/usr/bin/env python3
"""Build one SWE-Clar task environment (#464) and record timings and disk.

    python3 build_env.py --upstream <SWE-Clar checkout> --out <build dir> --task SWECLAR-013

Runs upstream's own `prepare_amd64.py` and `prepare_task.py`, then the same
preflight check `build.py` runs (in a disposable `--rm --network none`
container; for a `phase_sealed_support` task the evaluator support is staged
first, as upstream's runtime does), and writes `<out>/catalog.json` for the
harness. Upstream's `build.py` itself refuses any host but Linux x86-64; on
Apple Silicon this script puts `hostshim/` first on PATH (see the shim's
docstring) and Docker Desktop runs the amd64 images under emulation.

Disk: free space on the data volume is checked before and after every step
and logged; a step does not start below `--floor-gib` (default 50).
"""

import argparse
import json
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
# Upstream's runtime stages the evaluator support into /public_tests before the
# preflight and seals it again after (harness/runtime/task_runtime.py:491-517 at
# the pin); this is its staging command, byte for byte. The validation container
# below is disposable (--rm, no volume, no commit), so the re-seal has nothing to
# protect there.
STAGE_SEALED_SUPPORT = (
    "cp -a /opt/sweclar/sealed_support/. /public_tests/ && chmod -R a+rX /public_tests"
)
VOLUME = "/System/Volumes/Data" if platform.system() == "Darwin" else "/"


def free_gib():
    return shutil.disk_usage(VOLUME).free / 2**30


def step(log, name, argv, env, floor):
    before = free_gib()
    if before < floor:
        raise SystemExit(
            f"{name}: free disk {before:.1f} GiB is below the {floor} GiB floor; stopped"
        )
    started = time.monotonic()
    done = subprocess.run(argv, env=env, capture_output=True, text=True)
    row = {
        "step": name,
        "rc": done.returncode,
        "seconds": round(time.monotonic() - started, 1),
        "free_gib_before": round(before, 1),
        "free_gib_after": round(free_gib(), 1),
    }
    log.write(json.dumps(row) + "\n")
    log.flush()
    print(json.dumps(row), flush=True)
    if done.returncode != 0:
        sys.stderr.write(done.stdout[-4000:] + done.stderr[-4000:])
        raise SystemExit(f"{name} failed")
    return done.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--floor-gib", type=float, default=50)
    args = parser.parse_args()
    upstream, out = args.upstream.resolve(), args.out.resolve()
    envs = upstream / "SWE-Clar/environments"
    task_env = json.loads(
        (upstream / "SWE-Clar/tasks" / args.task / "environment.json").read_text()
    )
    profile = task_env["profile"]
    env = dict(__import__("os").environ)
    if platform.machine() not in ("x86_64", "AMD64"):
        env["PATH"] = str(HERE / "hostshim") + ":" + env["PATH"]
    out.mkdir(parents=True, exist_ok=True)
    catalog_part = out / "task-catalogs" / (args.task + ".json")
    with (out / "build-log.jsonl").open("a") as log:
        step(
            log,
            f"prepare_amd64:{profile}",
            [
                sys.executable,
                str(envs / "prepare_amd64.py"),
                "--profile",
                profile,
                "--records",
                str(out / "profiles"),
                "--cache",
                str(out / "downloads"),
            ],
            env,
            args.floor_gib,
        )
        if not catalog_part.exists():
            step(
                log,
                f"prepare_task:{args.task}",
                [
                    sys.executable,
                    str(envs / "prepare_task.py"),
                    "--task",
                    args.task,
                    "--profile-record",
                    str(out / "profiles" / (profile + ".json")),
                    "--catalog",
                    str(catalog_part),
                ],
                env,
                args.floor_gib,
            )
        spec = json.loads(catalog_part.read_text())["tasks"][args.task]
        res = spec["resources"]
        command = spec["preflight_command"]
        if spec.get("phase_sealed_support"):
            command = STAGE_SEALED_SUPPORT + " && " + command
        step(
            log,
            f"preflight:{args.task}",
            [
                "docker",
                "run",
                "--rm",
                "--name",
                "swe-clar-preflight-" + args.task.lower(),
                "--platform",
                spec["platform"],
                "--network",
                "none",
                "--cpus",
                str(res["cpus"]),
                "--memory",
                res["memory"],
                "--shm-size",
                res["shm_size"],
                spec["image_ref"],
                "sh",
                "-c",
                command,
            ],
            env,
            args.floor_gib,
        )
    catalog = out / "catalog.json"
    merged = json.loads(catalog.read_text()) if catalog.exists() else {"tasks": {}}
    merged["tasks"][args.task] = spec
    catalog.write_text(json.dumps(merged, indent=2) + "\n")
    print(json.dumps({"task": args.task, "image_ref": spec["image_ref"], "catalog": str(catalog)}))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""SWE-Clar Phase 3 schedule runner, aggregate budget and report (#464).

    python3 phase3.py schedule --seed <seed>                 # print the schedule and its sha256
    python3 phase3.py check --manifest phase3-manifest.json --catalog <build>/catalog.json
    python3 phase3.py run --manifest phase3-manifest.json --root <dir> \\
        --upstream-repo <SWE-Clar> --catalog <build>/catalog.json --env-file <keys file>
    python3 phase3.py report --manifest phase3-manifest.json --root <dir>
    python3 phase3.py regrade --trial <id> <the run arguments>   # declared deviation, below

`run` executes the frozen schedule one trial at a time (driver, execution-side
integrity checks, then grading only if they all passed, then a final key scan)
and never retries, replaces or reorders a trial. One runner per root: `run` holds
an exclusive lock on `<root>/phase3.lock` for its whole duration. Before each
trial it re-reads every meter ledger under `--root` (all trials, failed ones
included, and any extra preflight under `<root>/preflight/`), stops on any call of
unknown usage in any of them, and applies the frozen stopping rules; the aggregate
cap is enforced there (see `gate`). Keys are loaded from `--env-file` only inside
the driver and grader subprocesses, never into argv.
`report` only reads ledgers, manifests, scores and records.

`regrade` is a declared deviation (Paul, 2026-12-12): it grades, after the fact
and once, only a trial the manifest's `regrade.authorized_trials` lists, classed
isolation_breach only because a payload-scan needle was text the candidate's
workspace also holds (amendment F). It regenerates the trial's scan rows from its
preserved session with the run's own checks (coverage, provenance) into
`recheck/`, requires them to equal the rows the run saved, re-checks them with the
corrected scan (model-free; execution is never re-run), writes
`isolation.recheck.json` next to the original `isolation.json`, and grades through
the same path as `run` only if the re-check is clean. Records are appended, never
edited.

Resume (its own correction, 2026-12-12): the last record of a trial is the one
that counts, and `not_started` placeholders do not stop a later `run` from
resuming; an unresolved stopping class still stops it.

Accepted stop (Paul, 2026-12-12, a declared deviation from S3): a trial the
manifest's `accepted_stops` lists, with exactly the class listed, no longer stops
the run; it still counts as a trial that is not complete (G1, S4) and `report`
marks it with the ruling. Any other stop still stops the run.
"""

import argparse
import fcntl
import hashlib
import json
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
# the files a Phase 3 run executes or reads; their sha256 are frozen in the manifest
FROZEN = [
    "appendix.txt",
    "freeze.json",
    "driver.py",
    "meter.py",
    "grade.py",
    "prices.json",
    "models.paper-roles.example.json",
    "probe_isolation.py",
    "scan_session.py",
    "phase3.py",
    "build_env.py",
    "hostshim/docker",
    "vendor/grade_saved_answer.py",
    "vendor/understanding_judge.txt",
    "vendor/vendor.json",
    "vendor/LICENSE",
]
COMPLETE = "complete"
# trial classes that stop the schedule for a human ruling (frozen in the manifest)
STOPPING = {
    "interrupted",  # a crash mid-trial: its evidence needs a human look first
    "credential_in_evidence",
    "isolation_breach",
    "usage_unknown",
    "harness_error",
    "grading_failed",
}
# counts the keys' occurrences in a trial's evidence; run with the keys file
# sourced, prints a number only, never a value. Both keys must be loaded and
# non-empty, or it prints the missing names only and exits 3 (an unsuccessful scan)
KEYSCAN = (
    "import os, pathlib, sys\n"
    "names = ('OPENAI_API_KEY', 'ANTHROPIC_API_KEY')\n"
    "missing = [k for k in names if not os.environ.get(k)]\n"
    "if missing:\n"
    "    print('keys not loaded: ' + ' '.join(missing))\n"
    "    sys.exit(3)\n"
    "keys = [os.environ[k].encode() for k in names]\n"
    "n = 0\n"
    "for root in map(pathlib.Path, sys.argv[1:]):\n"
    "    for p in [root] if root.is_file() else root.rglob('*'):\n"
    "        if p.is_file() and p.name != 'preflight.json':  # restricted: never read\n"
    "            b = p.read_bytes()\n"
    "            n += sum(b.count(k) for k in keys)\n"
    "print(n)\n"
)


def restrict(trial):
    """Upstream's runtime writes each sandbox's preflight result, with its output,
    as `preflight.json` under the trial's state (task_runtime.py:509). Those are
    restricted evaluation artifacts (Paul, 2026-12-07): kept, owner-only, never
    opened, parsed or bundled; only their metadata is recorded."""
    rows = []
    for p in sorted(Path(trial).rglob("preflight.json")):
        p.chmod(0o600)
        p.parent.chmod(0o700)
        rows.append(
            {"path": str(p.relative_to(trial)), "bytes": p.stat().st_size, "sha256": sha256(p)}
        )
    (Path(trial) / "restricted.json").write_text(json.dumps(rows, indent=2) + "\n")
    return rows


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def limits_sha256(limits):
    """The limits file's hash with `approved_by` left out: approval is the one
    change allowed after the freeze."""
    return hashlib.sha256(
        canonical({k: v for k, v in limits.items() if k != "approved_by"})
    ).hexdigest()


def schedule(seed, tasks, arms, reps):
    """Task x repetition blocks in an order fixed by sha256 of the seed; inside a
    block, the arm order also comes from the seed. Implementation-independent:
    no PRNG, only sha256."""

    def h(*parts):
        return hashlib.sha256(":".join([seed, *map(str, parts)]).encode()).hexdigest()

    blocks = sorted(
        ((t, r) for t in tasks for r in range(1, reps + 1)), key=lambda b: h("block", *b)
    )
    out = []
    for n, (task, rep) in enumerate(blocks, 1):
        order = list(arms) if int(h("arms", task, rep), 16) % 2 == 0 else list(reversed(arms))
        for arm in order:
            out.append(
                {
                    "pos": len(out) + 1,
                    "block": n,
                    "task": task,
                    "rep": rep,
                    "arm": arm,
                    "trial_id": f"{len(out) + 1:02d}-{task}-{arm}-r{rep}",
                }
            )
    return out


def ledger_spend(root):
    """Every priced call under the Phase 3 root: all trials' execution and grading
    ledgers, failed and interrupted ones included, plus any preflight."""
    total = 0.0
    for ledger in sorted(Path(root).rglob("ledger.jsonl")):
        for line in ledger.read_text().splitlines():
            if line.strip():
                total += json.loads(line).get("cost_usd") or 0.0
    return round(total, 6)


def unknown_usage(root):
    """The ledgers under the root (trials, grading, preflight) holding any call of
    unknown usage: S3 for all of them, so no formal trial starts until a maintainer
    rules."""
    found = []
    for ledger in sorted(Path(root).rglob("ledger.jsonl")):
        rows = [json.loads(x) for x in ledger.read_text().splitlines() if x.strip()]
        if not all(complete(r) for r in rows):
            found.append(str(ledger.relative_to(root)))
    return found


def lock_root(root):
    """Single-runner assumption: an exclusive lock on the root, held (by keeping the
    returned file open) for the whole run. No distributed coordination."""
    f = open(Path(root) / "phase3.lock", "a")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        f.close()
        raise SystemExit(f"refusing to run: another runner holds {Path(root) / 'phase3.lock'}")
    return f


def effective(records):
    """The last record of each trial, without `not_started` placeholders: a later
    record of a trial (from `regrade`) supersedes an earlier one, and a trial that
    never started may still run on resume, under the same gate as before."""
    last = {}
    for r in records:
        last[r["trial_id"]] = r
    return [r for r in last.values() if r["class"] != "not_started"]


def accepted_stops(manifest):
    """The exact (trial, class) pairs a maintainer ruling accepted as misses."""
    return {(a["trial_id"], a["class"]) for a in manifest.get("accepted_stops", [])}


def gate(entry, spent, cap, per_trial, started_blocks, records, accepted=frozenset()):
    """Whether the next trial may start. Returns None, or the stop reason.

    Aggregate cap: a trial's spend cannot pass its own meters' caps (execution +
    grading = `per_trial`), so the aggregate stays under `cap` if a trial starts
    only while `cap - spent >= per_trial`. A block's first trial needs room for
    both of its arms (2 x per_trial), so the cap never leaves an unpaired half
    block; the second trial of a started block needs one per_trial. This prevents
    budget-induced partial blocks only: a stopping rule (S2-S5) can still end the
    run between the two arms of a block. A stop in `accepted` (accepted_stops)
    does not stop the run but still counts as not complete."""
    for r in records:
        if r["class"] in STOPPING and (r["trial_id"], r["class"]) not in accepted:
            return f"stopping rule: trial {r['trial_id']} is {r['class']}"
    missed = sum(1 for r in records if r["class"] != COMPLETE)
    if missed > 3:
        return f"stopping rule: {missed} trials not complete, G1 (27 of 30) can no longer be met"
    need = per_trial if entry["block"] in started_blocks else 2 * per_trial
    if cap - spent < need - 1e-9:
        return (
            f"aggregate cap: spent {spent:.4f} of {cap:.2f} USD, {cap - spent:.4f} left, "
            f"next {'trial' if need == per_trial else 'block'} needs {need:.2f}"
        )
    return None


def complete(row):
    """A ledger row is complete only if it says so: missing, null, false or any
    other value is not (unknown usage)."""
    return row.get("complete") is True


def keyscan_result(trial):
    """The key scan's result if it succeeded (exit 0, one integer count), else None."""
    try:
        r = json.loads((Path(trial) / "keyscan.json").read_text())
    except (OSError, ValueError):
        return None
    ok = r.get("ok") is True and type(r.get("count")) is int and r["count"] >= 0
    return r if ok else None


def isolation_result(trial):
    """isolation.json, or the amendment-F re-check `regrade` wrote next to it (the
    original is kept; the re-check supersedes it)."""
    for name in ("isolation.recheck.json", "isolation.json"):
        if (Path(trial) / name).exists():
            return json.loads((Path(trial) / name).read_text())
    return {}


def classify(trial):
    """One frozen class per trial, from what it left on disk."""
    t = Path(trial)
    scanned = keyscan_result(t)
    if scanned and scanned["count"] > 0:
        return "credential_in_evidence"
    iso = isolation_result(t)
    if iso.get("breach"):
        return "isolation_breach"
    if not iso.get("verified"):
        return "harness_error"  # isolation could not be verified: stops the run (S3)
    if scanned is None:
        return "harness_error"  # the key scan did not succeed: stops the run (S3)
    rows = []
    for ledger in (t / "ledger.jsonl", t / "grading" / "ledger.jsonl"):
        if ledger.exists():
            rows += [json.loads(x) for x in ledger.read_text().splitlines() if x.strip()]
    if not all(complete(r) for r in rows):
        return "usage_unknown"
    refused = " ".join(r.get("refused") or "" for r in rows)
    if "cost limit" in refused:
        return "budget_limited"
    if "wall-time" in refused:
        return "time_limited"
    manifest = t / "manifest.json"
    m = json.loads(manifest.read_text()) if manifest.exists() else {}
    if not str(m.get("stop", "")).startswith("stage_stop: audit complete"):
        return "time_limited" if "wall" in str(m.get("stop", "")) else "harness_error"
    score = t / "grading" / "score.json"
    s = json.loads(score.read_text()) if score.exists() else {}
    if any("wall-time" in f.get("error", "") for f in s.get("failures", [])):
        return "time_limited"
    if not s or s.get("failures") or s["scored"] + len(s["reference_conflicts"]) != s["rus"]:
        return "grading_failed"
    return COMPLETE


def may_grade(trial):
    """Paid grading starts only after an audit (the driver wrote its manifest) and
    only if every execution-side integrity check passed: the key scan counted 0,
    isolation was verified with no breach, and no execution call ended with unknown
    usage. Anything else is a stopping class (S2 or S3), so no further paid call is
    made for the trial."""
    t = Path(trial)
    if not (t / "manifest.json").exists():
        return False
    scanned = keyscan_result(t)
    if scanned is None or scanned["count"] != 0:
        return False
    iso = isolation_result(t)
    if not iso.get("verified") or iso.get("breach"):
        return False
    ledger = t / "ledger.jsonl"
    rows = (
        [json.loads(x) for x in ledger.read_text().splitlines() if x.strip()]
        if ledger.exists()
        else []
    )
    return all(complete(r) for r in rows)


def free_gib():
    return (
        shutil.disk_usage("/System/Volumes/Data" if sys.platform == "darwin" else "/").free / 2**30
    )


def with_keys(env_file, argv, log):
    """Run argv with the keys file sourced inside the subprocess only."""
    with open(log, "w") as f:
        return subprocess.run(
            ["sh", "-c", 'set -a; . "$0"; set +a; exec "$@"', str(env_file), *argv],
            stdout=f,
            stderr=subprocess.STDOUT,
        ).returncode


def image_id(ref):
    """The local image's ID for a reference, or None if docker does not have it."""
    done = subprocess.run(
        ["docker", "image", "inspect", "--format", "{{.Id}}", ref], capture_output=True, text=True
    )
    return done.stdout.strip() if done.returncode == 0 else None


def keyscan(env_file, trial, logs):
    """Count the keys in the trial's evidence and the given logs. keyscan.txt gets
    the scanner's output (a count, or the names of missing keys; never a value);
    keyscan.json records success only for exit code 0 with one integer count. An
    unsuccessful scan is harness_error (S3), never a 0-match pass."""
    out = Path(trial) / "keyscan.txt"
    argv = [sys.executable, "-c", KEYSCAN, str(trial), *(str(x) for x in logs if x.exists())]
    rc = with_keys(env_file, argv, out)
    text = out.read_text().strip() if out.exists() else ""
    ok = rc == 0 and text.isdigit()
    result = {"ok": ok, "rc": rc, "count": int(text) if ok else None}
    (Path(trial) / "keyscan.json").write_text(json.dumps(result) + "\n")
    return result


def verify(manifest, catalog):
    """Refuse unless every frozen file, the schedule, each task's whole catalog
    entry and the local task images match the freeze."""
    problems = []
    for name, digest in manifest["frozen_files"].items():
        if sha256(HERE / name) != digest:
            problems.append(f"{name} changed since the freeze")
    limits = json.loads((HERE / manifest["limits"]["file"]).read_text())
    if limits_sha256(limits) != manifest["limits"]["sha256_without_approved_by"]:
        problems.append("limits changed since the freeze (beyond approved_by)")
    d = manifest["design"]
    if (
        hashlib.sha256(
            canonical(schedule(d["seed"], d["tasks"], d["arms"], d["repetitions"]))
        ).hexdigest()
        != d["schedule_sha256"]
    ):
        problems.append("schedule does not reproduce from the seed")
    specs = json.loads(Path(catalog).read_text())["tasks"]
    env = manifest["environments"]
    for task, ref in env["image_refs"].items():
        if specs.get(task, {}).get("image_ref") != ref:
            problems.append(f"{task}: catalog image_ref is not the frozen one")
        if hashlib.sha256(canonical(specs.get(task))).hexdigest() != env.get(
            "catalog_entry_sha256", {}
        ).get(task):
            problems.append(f"{task}: catalog entry differs from the frozen one")
        if image_id(ref) != "sha256:" + ref.rsplit("@sha256:", 1)[-1]:
            problems.append(f"{task}: local image is missing or not the approved digest")
    return problems, limits


def cmd_run(args):
    manifest = json.loads(args.manifest.read_text())
    problems, limits = verify(manifest, args.catalog)
    if problems:
        raise SystemExit("refusing to run: " + "; ".join(problems))
    if not limits.get("approved_by"):
        raise SystemExit("refusing to run: limits approved_by is empty")
    d, b = manifest["design"], manifest["budget"]
    per_trial = limits["cap_usd_per_trial"] + limits["grading_cap_usd_per_trial"]
    root = args.root.resolve()
    (root / "trials").mkdir(parents=True, exist_ok=True)
    lock = lock_root(root)  # noqa: F841 - held until the run returns
    records_path = root / "records.jsonl"
    records = (
        [json.loads(x) for x in records_path.read_text().splitlines()]
        if records_path.exists()
        else []
    )
    done = {r["trial_id"] for r in effective(records)}
    py = sys.executable
    fake = fake_upstream(args)
    plan = schedule(d["seed"], d["tasks"], d["arms"], d["repetitions"])

    def record(row):
        records.append(row)
        with records_path.open("a") as f:
            f.write(json.dumps(row) + "\n")

    for entry in plan:
        trial = root / "trials" / entry["trial_id"]
        if entry["trial_id"] in done:
            continue
        if trial.exists():  # started before a crash: kept as it is, never re-run
            record({**entry, "class": "interrupted", "note": "found on resume; not re-run"})
            continue
        started_blocks = {e["block"] for e in plan if (root / "trials" / e["trial_id"]).exists()}
        spent = ledger_spend(root)
        unknown = unknown_usage(root)
        reason = (
            f"stopping rule S3: unknown usage in {', '.join(unknown)}; needs a maintainer ruling"
            if unknown
            else gate(
                entry,
                spent,
                limits["aggregate_cap_usd"],
                per_trial,
                started_blocks,
                effective(records),
                accepted_stops(manifest),
            )
        )
        if reason is None and free_gib() < b["disk_floor_gib"] + 2:
            reason = f"disk: {free_gib():.1f} GiB free, floor {b['disk_floor_gib']} GiB"
        if reason:
            for rest in plan[plan.index(entry) :]:
                if rest["trial_id"] not in done:
                    record({**rest, "class": "not_started", "reason": reason, "spent_usd": spent})
            print(json.dumps({"stopped": reason, "spent_usd": spent}))
            return 2
        t0 = time.time()
        rc_exec = with_keys(
            args.env_file,
            [
                py,
                str(HERE / "driver.py"),
                "--arm",
                entry["arm"],
                "--task",
                entry["task"],
                "--models",
                str(HERE / manifest["models_file"]),
                "--limits",
                str(HERE / manifest["limits"]["file"]),
                "--upstream-repo",
                str(args.upstream_repo),
                "--catalog",
                str(args.catalog),
                "--out",
                str(trial),
                "--allow-held-out",
                *fake,
            ],
            root / f"{entry['trial_id']}.driver.log",
        )
        t1 = time.time()
        logs = [root / f"{entry['trial_id']}.{x}.log" for x in ("driver", "grade")]
        # execution-side integrity before any paid grading call
        isolation(trial, entry["task"], args)
        restrict(trial)
        keyscan(args.env_file, trial, logs[:1])
        rc_grade = grading(args, manifest, trial, logs) if may_grade(trial) else None
        t2 = time.time()
        record(
            {
                **entry,
                "class": classify(trial),
                "rc_execution": rc_exec,
                "rc_grading": rc_grade,
                "execution_seconds": round(t1 - t0, 1),
                "grading_seconds": round(t2 - t1, 1),
                "spent_usd_after": ledger_spend(root),
                "free_gib_after": round(free_gib(), 1),
            }
        )
        print(json.dumps(records[-1]), flush=True)
    return 0


def fake_upstream(args):
    if not args.fake_upstream:
        return []
    return [
        "--upstream",
        "openai=" + args.fake_upstream,
        "--upstream",
        "anthropic=" + args.fake_upstream,
    ]


def grading(args, manifest, trial, logs):
    """Paid grading of one trial, then the final integrity check over everything
    grading added. Returns the grader's exit code."""
    rc = with_keys(
        args.env_file,
        [
            sys.executable,
            str(HERE / "grade.py"),
            "run",
            "--trial",
            str(trial),
            "--upstream-repo",
            str(args.upstream_repo),
            "--limits",
            str(HERE / manifest["limits"]["file"]),
            "--model",
            manifest["grader"]["model"],
            "--key-env",
            manifest["grader"]["key_env"],
            "--base-url",
            manifest["grader"]["base_url"],
            *fake_upstream(args),
        ],
        logs[1],
    )
    restrict(trial)
    keyscan(args.env_file, trial, logs)
    return rc


def cmd_regrade(args):
    """The declared deviation of 2026-12-12 (see the module docstring)."""
    manifest = json.loads(args.manifest.read_text())
    problems, limits = verify(manifest, args.catalog)
    if problems:
        raise SystemExit("refusing to regrade: " + "; ".join(problems))
    if not limits.get("approved_by"):
        raise SystemExit("refusing to regrade: limits approved_by is empty")
    d = manifest["design"]
    root = args.root.resolve()
    lock = lock_root(root)  # noqa: F841 - held until regrade returns
    records_path = root / "records.jsonl"
    records = [json.loads(x) for x in records_path.read_text().splitlines()]
    plan = {e["trial_id"]: e for e in schedule(d["seed"], d["tasks"], d["arms"], d["repetitions"])}
    entry, last = plan.get(args.trial), {r["trial_id"]: r for r in records}.get(args.trial)
    trial = root / "trials" / args.trial
    iso = json.loads((trial / "isolation.json").read_text()) if trial.exists() else {}
    if entry is None:
        raise SystemExit(f"refusing to regrade {args.trial}: not a trial of the schedule")
    if args.trial not in manifest.get("regrade", {}).get("authorized_trials", []):
        raise SystemExit(f"refusing to regrade {args.trial}: no ruling authorizes it")
    if not last or last["class"] != "isolation_breach":
        raise SystemExit(
            f"refusing to regrade {args.trial}: its last record is not isolation_breach"
        )
    if (trial / "isolation.recheck.json").exists() or (trial / "grading").exists():
        raise SystemExit(f"refusing to regrade {args.trial}: already re-checked or graded")
    if not (
        iso.get("verified") is True
        and iso.get("positive_control") is True
        and iso.get("runtime_oracle_readable") == 0
        and (iso.get("payload_hits") or 0) > 0
    ):
        raise SystemExit(f"refusing to regrade {args.trial}: not a breach of payload hits alone")
    room = limits["aggregate_cap_usd"] - ledger_spend(root)
    stops = [
        unknown_usage(root) and "unknown usage under the root",
        room < limits["grading_cap_usd_per_trial"] - 1e-9 and f"aggregate cap: {room:.4f} left",
        free_gib() < manifest["budget"]["disk_floor_gib"] + 2 and "disk floor",
    ]
    if any(stops):
        raise SystemExit(f"refusing to regrade {args.trial}: {next(x for x in stops if x)}")
    import probe_isolation

    # the rows are regenerated from the preserved session with the run's own checks
    # (coverage A, provenance D) and must equal the rows the run saved and scanned
    (trial / "recheck").mkdir(exist_ok=True)
    scan = trial / "recheck" / "scan.jsonl"
    rows, problem = scan_rows(trial, scan)
    saved = trial / "scan.jsonl"
    if problem or not saved.exists() or saved.read_bytes() != scan.read_bytes():
        why = problem["note"] if problem else "regenerated rows differ from the saved rows"
        raise SystemExit(f"refusing to grade {args.trial}: scan evidence unverified: {why}")
    payload = probe_isolation.payload_scan(
        trial, scan, args.upstream_repo / "SWE-Clar/tasks" / entry["task"]
    )
    verified = payload["requests_scanned"] == len(rows) and payload["needles"] > 0
    recheck = {
        "verified": verified,
        "breach": verified and bool(payload["hits"]),
        "runtime_oracle_readable": 0,
        "payload_hits": len(payload["hits"]),
        "positive_control": True,
        "needles": payload["needles"],
        "needles_also_public_dropped": payload["needles_also_public_dropped"],
        "requests_scanned": payload["requests_scanned"],
        "rows_regenerated": len(rows),
        "note": "amendment F re-check of rows regenerated from the session (equal to the "
        "saved rows); runtime probe as in isolation.json",
    }
    (trial / "isolation.recheck.json").write_text(json.dumps(recheck) + "\n")
    base = {**entry, "rc_execution": last.get("rc_execution")}
    base.update(execution_seconds=last.get("execution_seconds"), recheck=recheck)
    deviation = "post-hoc grading after the amendment-F re-check (Paul, 2026-12-12)"

    def record(row):
        with records_path.open("a") as f:
            f.write(json.dumps(row) + "\n")
        print(json.dumps(row), flush=True)

    if not verified or recheck["breach"]:
        record({**base, "class": classify(trial), "rc_grading": None, "deviation": deviation})
        return 2
    if not may_grade(trial):
        raise SystemExit(f"refusing to grade {args.trial}: an execution-side check fails")
    for name in ("keyscan.json", "keyscan.txt"):  # the pre-grading scan, kept
        if (trial / name).exists():
            shutil.copy2(trial / name, trial / name.replace("keyscan", "keyscan.pre-regrade"))
    t0 = time.time()
    logs = [root / f"{args.trial}.{x}.log" for x in ("driver", "grade")]
    rc = grading(args, manifest, trial, logs)
    record(
        {
            **base,
            "class": classify(trial),
            "rc_grading": rc,
            "grading_seconds": round(time.time() - t0, 1),
            "spent_usd_after": ledger_spend(root),
            "free_gib_after": round(free_gib(), 1),
            "deviation": deviation,
        }
    )
    return 0


def scan_rows(trial, scan):
    """The payload-scan rows of a trial's session, written to `scan` by
    scan_session.py and checked: exit 0, full model-trace coverage (A), established
    client-reply provenance (D), at least one candidate row, an audit row when the
    audit ran, and rows matching the scan's counts. Returns (rows, None), or
    (None, the problem's fields)."""
    manifest = trial / "manifest.json"
    if not manifest.exists():
        return None, {"note": "no session to scan"}
    rc = subprocess.run(
        [sys.executable, str(HERE / "scan_session.py"), str(trial), str(scan)],
        capture_output=True,
    ).returncode
    if rc != 0:
        return None, {"note": f"payload scan exited {rc}"}
    try:
        rows = [json.loads(x) for x in scan.read_text().splitlines() if x.strip()]
        stats = json.loads(scan.with_suffix(".stats.json").read_text())
        audited = str(json.loads(manifest.read_text()).get("stop", "")).startswith(
            "stage_stop: audit complete"
        )
        n_cand, n_audit = int(stats["candidate_rows"]), int(stats["audit_rows"])
    except (OSError, ValueError, KeyError, TypeError) as error:
        return None, {"note": f"payload scan output invalid: {type(error).__name__}"}
    if stats.get("coverage_complete") is not True:
        return None, {"note": "model traces missing from the session"}
    if stats.get("provenance_complete") is not True:
        return None, {
            "note": "client-reply provenance not established",
            "limitations": stats.get("provenance_limitations"),
        }
    if n_cand < 1 or (audited and n_audit < 1) or len(rows) != n_cand + n_audit:
        return None, {"note": "payload scan coverage insufficient"}
    return rows, None


def isolation(trial, task, args):
    """G3 per trial: the payload scan of what the candidate and audit were sent
    (approved client replies cut out) and the runtime probe. Writes isolation.json:
    `verified` only if both tools exited 0 and wrote their full schema with full
    coverage (a row per candidate turn, one per audit turn when the audit ran, all
    of them scanned); `breach` only on a confirmed hit. An unverified result is
    harness_error and a breach isolation_breach; both stop the run."""
    py = sys.executable
    scan = trial / "scan.jsonl"
    probe = trial / "probe" / "probe.json"

    def result(**fields):
        fields.setdefault("breach", False)
        (trial / "isolation.json").write_text(json.dumps(fields) + "\n")
        return fields

    rows, problem = scan_rows(trial, scan)
    if problem:
        return result(verified=False, **problem)
    probe.parent.mkdir(exist_ok=True)
    rc = subprocess.run(
        [
            py,
            str(HERE / "probe_isolation.py"),
            "--upstream-repo",
            str(args.upstream_repo),
            "--catalog",
            str(args.catalog),
            "--task",
            task,
            "--out",
            str(probe),
            "--trial",
            str(trial),
            "--fake-log",
            str(scan),
        ],
        capture_output=True,
    ).returncode
    if rc != 0:
        return result(verified=False, note=f"isolation probe exited {rc}")
    try:
        report = json.loads(probe.read_text())
        rt = report["runtime"]
        tool = list(rt["read_via_candidate_tool"].items())
        bypassed = rt["cat_as_candidate_uid_policy_bypassed"].items()
        payload = report["payload"]
        hits = len(payload["hits"])
        complete = (
            bool(tool) and payload["requests_scanned"] == len(rows) and payload["needles"] > 0
        )
        positive = bool(tool[0][1].get("ok")) if tool else False
        readable = sum(1 for _, v in tool[1:] if v.get("ok")) + sum(
            1 for p, v in bypassed if v and p != "/etc/passwd"
        )
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as error:
        return result(
            verified=False, note=f"isolation probe output invalid: {type(error).__name__}"
        )
    if not complete or not positive:
        return result(
            verified=False,
            note="isolation probe incomplete" if not complete else "positive control failed",
            runtime_oracle_readable=readable,
            payload_hits=hits,
        )
    return result(
        verified=True,
        breach=bool(readable or hits),
        runtime_oracle_readable=readable,
        payload_hits=hits,
        positive_control=True,
    )


def session_counts(trial):
    """Question and supervision counts from upstream's session record (counts only)."""
    m = json.loads((trial / "manifest.json").read_text())
    run = json.loads((trial / (m["session_id"] + ".json")).read_text())
    msgs = run["dialogue"]["messages"]
    cand = [x for x in msgs if x.get("role") == "candidate" and x.get("action") == "message"]
    events = run["dialogue"].get("supervision_events") or []
    return {
        "messages_to_client": len(cand),
        "atomic_questions": sum(len(x.get("atomic_questions") or []) for x in cand),
        "client_replies": sum(1 for x in msgs if x.get("role") == "client"),
        "supervisor_drafts": len(events),
        "supervisor_revisions": sum(1 for e in events if e.get("decision") == "revise"),
        "contract_conflicts": sum(
            1 for e in events if "contract_conflict" in json.dumps(e.get("violations"))
        ),
    }


def cmd_report(args):
    manifest = json.loads(args.manifest.read_text())
    d = manifest["design"]
    root = args.root.resolve()
    accepted = {a["trial_id"]: a for a in manifest.get("accepted_stops", [])}
    records = {}
    for line in (root / "records.jsonl").read_text().splitlines():
        r = json.loads(line)
        records[r["trial_id"]] = r  # the last record of a trial wins
    trials = []
    for e in schedule(d["seed"], d["tasks"], d["arms"], d["repetitions"]):
        r = records.get(e["trial_id"], {**e, "class": "not_started", "reason": "no record"})
        t = root / "trials" / e["trial_id"]
        row = {**e, "class": r["class"], "reason": r.get("reason")}
        # spend from the ledgers themselves, so a trial cut off before its
        # manifest or score was written keeps every call it paid for
        spend = {}
        for ledger, roles in (
            (t / "ledger.jsonl", None),
            (t / "grading" / "ledger.jsonl", "grader"),
        ):
            if ledger.exists():
                for x in ledger.read_text().splitlines():
                    if x.strip():
                        c = json.loads(x)
                        key = roles or (
                            "candidate" if c.get("role") == "candidate" else "measurement"
                        )
                        spend[key] = spend.get(key, 0.0) + (c.get("cost_usd") or 0.0)
        row.update(
            candidate_usd=round(spend.get("candidate", 0.0), 6),
            measurement_usd=round(spend.get("measurement", 0.0), 6),
            grading_usd=round(spend.get("grader", 0.0), 6),
        )
        if (t / "manifest.json").exists():
            m = json.loads((t / "manifest.json").read_text())
            row["execution_seconds"] = m["wall_seconds"]
            try:
                row.update(session_counts(t))
            except (OSError, KeyError, json.JSONDecodeError):
                pass
        score = t / "grading" / "score.json"
        if score.exists():
            s = json.loads(score.read_text())
            row.update(
                task_score=s["task_score"],
                per_ru=s["per_ru"],
                reference_conflicts=len(s["reference_conflicts"]),
            )
        if (t / "isolation.json").exists():
            row["isolation"] = isolation_result(t)  # the effective result, as classify
        if (t / "isolation.recheck.json").exists():  # the original is kept for audit
            row["isolation_original"] = json.loads((t / "isolation.json").read_text())
        if r.get("deviation"):
            row["deviation"] = r["deviation"]
        a = accepted.get(e["trial_id"])
        if a and a["class"] == r["class"]:
            row["deviation"] = a["deviation"]
        row["grading_seconds"] = r.get("grading_seconds")
        trials.append(row)
    out = summarize(trials, d)
    out["trials"] = trials
    out["aggregate_spend_usd"] = ledger_spend(root)
    print(json.dumps(out, indent=2))


def mean(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.mean(xs), 4) if xs else None


def summarize(trials, d):
    """The frozen reporting plan (phase3-manifest.json `reporting`)."""
    ok = [t for t in trials if t["class"] == COMPLETE]
    cell = {
        (task, arm): [t for t in ok if t["task"] == task and t["arm"] == arm]
        for task in d["tasks"]
        for arm in d["arms"]
    }
    per_task = {
        task: {
            arm: {
                "n": len(cell[task, arm]),
                "mean": mean(t["task_score"] for t in cell[task, arm]),
                "scores": [t["task_score"] for t in cell[task, arm]],
                "range": (
                    round(max(s) - min(s), 4)
                    # a complete trial whose RUs are all reference conflicts has no score
                    if len(
                        s := [
                            t["task_score"] for t in cell[task, arm] if t["task_score"] is not None
                        ]
                    )
                    >= 2
                    else None
                ),
            }
            for arm in d["arms"]
        }
        for task in d["tasks"]
    }
    # sensitivity: every scheduled trial, a trial that is not complete scored 0
    worst = {
        task: {
            arm: mean(
                [
                    t["task_score"] if t["class"] == COMPLETE else 0.0
                    for t in trials
                    if t["task"] == task and t["arm"] == arm
                ]
            )
            for arm in d["arms"]
        }
        for task in d["tasks"]
    }
    paired = {
        task: (
            round(v["R"]["mean"] - v["U"]["mean"], 4)
            if v["R"]["mean"] is not None and v["U"]["mean"] is not None
            else None
        )
        for task, v in per_task.items()
    }
    diffs = [x for x in paired.values() if x is not None]
    ru = {}
    for t in ok:
        for item in t.get("per_ru") or []:
            ru.setdefault((t["task"], item["ru_id"]), {"U": [], "R": []})[t["arm"]].append(
                item["score"]
            )
    ru_rows = [
        {"task": k[0], "ru_id": k[1], "U": mean(v["U"]), "R": mean(v["R"])}
        for k, v in sorted(ru.items())
    ]
    paired_ru = [r for r in ru_rows if r["U"] is not None and r["R"] is not None]
    ranges = [
        v[arm]["range"]
        for v in per_task.values()
        for arm in d["arms"]
        if v[arm]["range"] is not None
    ]

    def arm_sum(arm, key):
        return round(sum(t.get(key) or 0.0 for t in trials if t["arm"] == arm), 6)

    by_arm = {}
    for arm in d["arms"]:
        a = [t for t in ok if t["arm"] == arm]
        points = sum(i["score"] for t in a for i in t.get("per_ru") or [])
        cand = arm_sum(arm, "candidate_usd")  # every trial: the frozen formula (E)
        by_arm[arm] = {
            "complete_trials": len(a),
            "score_mean_over_tasks": mean(per_task[task][arm]["mean"] for task in d["tasks"]),
            "score_mean_over_tasks_incomplete_as_zero": mean(
                worst[task][arm] for task in d["tasks"]
            ),
            "candidate_operational_usd_all_trials": arm_sum(arm, "candidate_usd"),
            "evaluation_overhead_usd_all_trials": round(
                arm_sum(arm, "measurement_usd") + arm_sum(arm, "grading_usd"), 6
            ),
            "understood_ru_points": points,
            "candidate_usd_per_understood_ru": round(cand / points, 6) if points else None,
            **{
                k: sum(t.get(k) or 0 for t in a)
                for k in (
                    "messages_to_client",
                    "atomic_questions",
                    "supervisor_drafts",
                    "supervisor_revisions",
                    "contract_conflicts",
                    "reference_conflicts",
                )
            },
            "execution_seconds_median": statistics.median([t["execution_seconds"] for t in a])
            if a
            else None,
            "grading_seconds_median": statistics.median(
                [t["grading_seconds"] for t in a if t.get("grading_seconds")]
            )
            if a
            else None,
        }
    classes = {}
    for t in trials:
        classes[t["class"]] = classes.get(t["class"], 0) + 1
    return {
        "classes": classes,
        "per_task": per_task,
        "by_arm": by_arm,
        "paired_task_difference_R_minus_U": paired,
        "paired_summary": {
            "tasks": len(diffs),
            "mean": mean(diffs),
            "R_higher": sum(x > 0 for x in diffs),
            "R_lower": sum(x < 0 for x in diffs),
            "ties": sum(x == 0 for x in diffs),
        },
        "requirement_level": {
            "rows": ru_rows,
            "improved": sum(r["R"] > r["U"] for r in paired_ru),
            "regressed": sum(r["R"] < r["U"] for r in paired_ru),
            "unchanged": sum(r["R"] == r["U"] for r in paired_ru),
        },
        "gates": {
            "G1_complete_trials": len(ok),
            "G1_met": len(ok) >= 27,
            "G2_mean_cost_usd": mean(
                [
                    (t.get("candidate_usd") or 0)
                    + (t.get("measurement_usd") or 0)
                    + (t.get("grading_usd") or 0)
                    for t in trials
                    if t["class"] != "not_started"
                ]
            ),
            "G3_breaches": sum(1 for t in trials if (t.get("isolation") or {}).get("breach")),
            "G4": "hand-coded from the dialogues with the frozen codebook; not computed here",
            "G5_median_within_cell_range": statistics.median(ranges) if ranges else None,
            "G5_cells_with_2plus": len(ranges),
        },
        "not_complete": [
            {k: t.get(k) for k in ("trial_id", "class", "reason")}
            for t in trials
            if t["class"] != COMPLETE
        ],
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("schedule")
    s.add_argument("--seed", required=True)
    s.add_argument(
        "--tasks",
        nargs="+",
        default=json.loads((HERE / "freeze.json").read_text())["held_out"]["tasks"],
    )
    s.add_argument("--repetitions", type=int, default=3)
    c = sub.add_parser("check")
    c.add_argument("--manifest", type=Path, required=True)
    c.add_argument("--catalog", type=Path, required=True)
    r = sub.add_parser("run")
    g = sub.add_parser("regrade", help="declared deviation of 2026-12-12; see the docstring")
    g.add_argument("--trial", required=True)
    for q in (r, g):
        q.add_argument("--manifest", type=Path, required=True)
        q.add_argument("--root", type=Path, required=True)
        q.add_argument("--upstream-repo", type=Path, required=True)
        q.add_argument("--catalog", type=Path, required=True)
        q.add_argument("--env-file", type=Path, required=True)
        q.add_argument("--fake-upstream", help="base URL of fake_provider.py (offline tests only)")
    f = sub.add_parser("freeze", help="write the frozen hashes and the schedule into a manifest")
    f.add_argument("--manifest", type=Path, required=True)
    f.add_argument("--catalog", type=Path, required=True)
    rep = sub.add_parser("report")
    rep.add_argument("--manifest", type=Path, required=True)
    rep.add_argument("--root", type=Path, required=True)
    args = p.parse_args()
    if args.cmd == "schedule":
        plan = schedule(args.seed, args.tasks, ["U", "R"], args.repetitions)
        print(
            json.dumps(
                {
                    "seed": args.seed,
                    "schedule_sha256": hashlib.sha256(canonical(plan)).hexdigest(),
                    "schedule": plan,
                },
                indent=2,
            )
        )
    elif args.cmd == "check":
        problems, limits = verify(json.loads(args.manifest.read_text()), args.catalog)
        print(json.dumps({"problems": problems, "approved": bool(limits.get("approved_by"))}))
        return 1 if problems else 0
    elif args.cmd == "freeze":
        m = json.loads(args.manifest.read_text())
        d = m["design"]
        plan = schedule(d["seed"], d["tasks"], d["arms"], d["repetitions"])
        d["schedule_sha256"] = hashlib.sha256(canonical(plan)).hexdigest()
        d["schedule"] = [e["trial_id"] for e in plan]
        m["frozen_files"] = {name: sha256(HERE / name) for name in FROZEN}
        specs = json.loads(args.catalog.read_text())["tasks"]
        m["environments"]["catalog_entry_sha256"] = {
            task: hashlib.sha256(canonical(specs[task])).hexdigest()
            for task in m["environments"]["image_refs"]
        }
        limits = json.loads((HERE / m["limits"]["file"]).read_text())
        m["limits"]["sha256_without_approved_by"] = limits_sha256(limits)
        args.manifest.write_text(json.dumps(m, indent=2) + "\n")
        print(
            json.dumps(
                {"manifest_sha256": sha256(args.manifest), "schedule_sha256": d["schedule_sha256"]}
            )
        )
    elif args.cmd == "run":
        return cmd_run(args)
    elif args.cmd == "regrade":
        return cmd_regrade(args)
    else:
        cmd_report(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())

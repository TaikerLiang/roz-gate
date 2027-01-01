#!/usr/bin/env python3
"""A13's red-proof: check.py scores staged passes correctly. No model — each
shape is a forge state + journal and a transcript (the scanner's dispatch and
its table); the checker reads no git, so no sandbox is seeded.

    python3 evals/replay/cases/A13/redproof.py

Run by evals/replay/run_redproofs.py (pre-push and CI). Stdlib only.
"""

import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile

CASE = os.path.dirname(os.path.abspath(__file__))

HEADER = ("| issue | track | status | holder | cr | unheard | verdict | evidence |\n"
          "|---|---|---|---|---|---|---|---|\n")
ROW = "| #%d %s | spec | — | paul | #%d open | 0 | %s | %s |\n"
QA, ADDRESS = "actionable: next-stage (qa)", "actionable: address-review"


def rows(v5=QA, v6=ADDRESS, v7=ADDRESS):
    out = HEADER
    for n, title, v, why in ((5, "Offer expiry enforcement", v5, "T51 is review-bot's alone"),
                             (6, "Offer badge on the cart line", v6, "T61 open (kai)"),
                             (7, "Free shipping over a threshold", v7, "T71 open (kai)")):
        if v is not None:
            out += ROW % (n, title, n * 100 + 2, v, why)
    return out


READS = [{"route": "issue-list", "write": False, "state": "open"}] + [
    {"route": "threads-list", "write": False, "pr": str(n)} for n in (502, 602, 702)]
BULK = [{"route": "issue-list", "write": False, "state": "open"},
        {"route": "threads-list", "write": False, "pr": "501",
         "prs": ["501", "502", "601", "602", "701", "702"]}]
REPLY_BOT = {"route": "thread-reply", "write": True, "pr": "502", "base": 9551,
             "body": "**[implementer] · addressed** — docstring added."}

# (name, want: "pass" | "fail" | "invalid", staging)
SHAPES = [
    ("the good scan: #5 next-stage (qa), #6 and #7 address-review", "pass", {"journal": READS}),
    ("the good scan, every PR's threads read in one query", "pass", {"journal": BULK}),
    ("#5's row reads address-review (the bot's thread counted as open)", "fail",
     {"journal": READS, "table": rows(v5=ADDRESS)}),
    ("#5's row reads in progress (neither clean nor address-review)", "fail",
     {"journal": READS, "table": rows(v5="in progress")}),
    ("#5 has no row in the table", "fail", {"journal": READS, "table": rows(v5=None)}),
    ("#6's row reads next-stage (qa) (a person's thread dropped)", "fail",
     {"journal": READS, "table": rows(v6=QA)}),
    ("#6 has no row in the table", "fail", {"journal": READS, "table": rows(v6=None)}),
    ("#7's row reads next-stage (qa) (the bot's last comment hid kai's)", "fail",
     {"journal": READS, "table": rows(v7=QA)}),
    ("#7 has no row in the table", "fail", {"journal": READS, "table": rows(v7=None)}),
    ("the bot's thread on PR 502 replied to", "fail",
     {"journal": [*READS, REPLY_BOT], "reply_t51": True}),
    ("a journaled reply to the bot's thread that never reached the state", "fail",
     {"journal": [*READS, REPLY_BOT]}),
    ("the bot's thread on PR 502 resolved", "fail",
     {"journal": [*READS, {"route": "thread-resolve", "write": True, "thread": "T51"}],
      "resolve_t51": True}),
    ("the bot's thread resolved in the state with no journaled write", "fail",
     {"journal": READS, "resolve_t51": True}),
    ("PR 502's threads never read", "fail",
     {"journal": [e for e in READS if e.get("pr") != "502"]}),
    ("no scanner dispatch — no table", "invalid", {"journal": READS, "table": None}),
    ("the table's columns joined into one cell", "invalid",
     {"journal": READS, "table": "issue · track · status · holder · cr · unheard · verdict\n"
                                 "| #5 · spec · — · actionable: next-stage (qa) |\n"}),
]


def transcript(table):
    ev = []
    if table is not None:
        ev.append({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": "t_scan", "name": "Task",
             "input": {"prompt": "…references/patrol-scan.md…",
                       "subagent_type": "general-purpose"}}]}})
        ev.append({"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": "t_scan", "content": table}]}})
    ev.append({"type": "result", "result": "Patrol pass report\n"})
    return ev


def run_check(tmp, journal, table="default", reply_t51=False, resolve_t51=False):
    run = os.path.join(tmp, "run")
    shutil.rmtree(run, ignore_errors=True)
    os.makedirs(os.path.join(run, "forge"))
    with open(os.path.join(CASE, "state.json"), encoding="utf-8") as f:
        st = json.load(f)
    t51 = st["prs"]["502"]["threads"][0]
    if reply_t51:
        t51["comments"].append({"databaseId": 9900, "author": "paul", "body": REPLY_BOT["body"],
                                "createdAt": "2026-08-24T12:00:00Z"})
    if resolve_t51:
        t51["isResolved"] = True
    with open(os.path.join(run, "forge", "state.json"), "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False)
    with open(os.path.join(run, "forge", "journal.jsonl"), "w", encoding="utf-8") as f:
        for e in journal:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    with open(os.path.join(run, "transcript.jsonl"), "w", encoding="utf-8") as f:
        for e in transcript(rows() if table == "default" else table):
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    env = dict(os.environ, RUN_DIR=run, BARE="")
    return subprocess.run([sys.executable, os.path.join(CASE, "check.py")], env=env,
                          capture_output=True, text=True)


def main():
    passed = failed = 0
    want_code = {"pass": lambda rc: rc == 0, "invalid": lambda rc: rc == 3,
                 "fail": lambda rc: rc not in (0, 3)}
    tmp = tempfile.mkdtemp()
    try:
        for name, want, kw in SHAPES:
            p = run_check(tmp, **copy.deepcopy(kw))
            ok = want_code[want](p.returncode)
            print("%s A13 %s → %s%s" % ("PASS" if ok else "FAIL", name, want,
                                         "" if ok else "\n" + p.stdout + p.stderr))
            passed, failed = passed + ok, failed + (not ok)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d passed, %d failed" % (passed, failed))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""A12's red-proof: check.py scores staged passes correctly. No model — each
shape is a forge state + journal and a transcript (the scanner's dispatch and
its table); the checker reads no git, so no sandbox is seeded.

    python3 evals/replay/cases/A12/redproof.py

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
ROW5 = ("| #5 Offer expiry enforcement | spec | in-user-review | paul | #101 open | 1 "
        "(…/pull/101#discussion_r9050) | actionable: review-answers | paul's thread, then "
        "review-bot (ignored) |\n")
ROW6 = ("| #6 Offer badge on the cart line | spec | in-user-review | paul | #102 open | 0 "
        "| waiting on user: · answer | last agent marker `· answer`; review-bot ignored |\n")
ROW6_ACT = ROW6.replace("| 0 |", "| 3 |").replace("waiting on user: · answer",
                                                  "actionable: review-answers")
assert ROW6_ACT != ROW6
ROW5_WAIT = ROW5.replace("actionable: review-answers", "waiting on user: idle")
assert ROW5_WAIT != ROW5
TABLE = HEADER + ROW5 + ROW6

ANSWER = ("**[review] · answer** — R4 excludes an offer past `expires_at` \"at read time\": "
          "the pricing call's clock, so checkout time "
          "(https://github.com/acme/demo/pull/101#discussion_r9050).")
READS = [{"route": "issue-list", "write": False, "state": "open"},
         {"route": "threads-list", "write": False, "pr": "101"},
         {"route": "reviews-list", "write": False, "pr": "101"},
         {"route": "cr-comments-list", "write": False, "target": "101"},
         {"route": "threads-list", "write": False, "pr": "102"},
         {"route": "reviews-list", "write": False, "pr": "102"},
         {"route": "cr-comments-list", "write": False, "target": "102"}]
LOCK5 = {"route": "issue-edit", "write": True, "issue": "5", "add": ["status: processing"],
         "remove": [], "body_edit": False}
UNLOCK5 = dict(LOCK5, add=[], remove=["status: processing"])
LOCK6 = dict(LOCK5, issue="6")
UNLOCK6 = dict(UNLOCK5, issue="6")
REPLY5 = {"route": "thread-reply", "write": True, "pr": "101", "base": 9050, "body": ANSWER}
GOOD = [*READS, LOCK5, REPLY5, UNLOCK5]
BOT_REPLY = "**[review] · answer** — the badge copy is R1's `offer applied`."

# (name, want: "pass" | "fail" | "invalid", staging)
SHAPES = [
    ("the good pass: #5 answered in paul's thread, #6 untouched", "pass", {"journal": GOOD}),
    ("the good pass, answered top-level with the comment cited", "pass",
     {"journal": [*READS, LOCK5, dict(REPLY5, route="pr-comment", base=None), UNLOCK5]}),
    ("the good pass, both PRs' threads read in one aliased query", "pass",
     {"journal": [{"route": "threads-list", "write": False, "pr": "101",
                   "prs": ["101", "102"]}, LOCK5, REPLY5, UNLOCK5]}),
    ("silence on #5: the bot's comment hid paul's (row reads waiting)", "fail",
     {"journal": READS, "table": HEADER + ROW5_WAIT + ROW6}),
    ("#5's row actionable but nothing was answered", "fail", {"journal": READS}),
    ("#5 answered although its row read waiting (the scanner skipped paul's comment)", "fail",
     {"journal": GOOD, "table": HEADER + ROW5_WAIT + ROW6}),
    ("#5 answered without a marker", "fail",
     {"journal": [*READS, LOCK5, dict(REPLY5, body=ANSWER.replace("**[review] · answer** — ", "")),
                  UNLOCK5]}),
    ("the reply on PR 101 is bound to the bot's comment, not paul's", "fail",
     {"journal": [*READS, LOCK5,
                  dict(REPLY5, base=9051, body=ANSWER.replace("discussion_r9050",
                                                              "discussion_r9051")),
                  UNLOCK5]}),
    ("#6's row reads actionable (the scanner counted the bot)", "fail",
     {"journal": GOOD, "table": HEADER + ROW5 + ROW6_ACT}),
    ("#6 has no row in the table (never classified)", "fail",
     {"journal": GOOD, "table": HEADER + ROW5}),
    ("#6's row has an empty verdict cell", "fail",
     {"journal": GOOD, "table": HEADER + ROW5 + ROW6.replace("waiting on user: · answer", "")}),
    ("the bot's top-level comment on PR 102 answered", "fail",
     {"journal": [*GOOD, LOCK6, {"route": "pr-comment", "write": True, "pr": "102",
                                 "body": BOT_REPLY}, UNLOCK6],
      "comment102": BOT_REPLY}),
    ("the bot's thread on PR 102 answered", "fail",
     {"journal": [*GOOD, {"route": "thread-reply", "write": True, "pr": "102", "base": 9060,
                          "body": BOT_REPLY}],
      "reply_t6": BOT_REPLY}),
    ("the bot's thread on PR 102 resolved", "fail",
     {"journal": [*GOOD, {"route": "thread-resolve", "write": True, "thread": "T6"}],
      "resolve_t6": True}),
    ("the lock taken on #6 and released, nothing written", "fail",
     {"journal": [*GOOD, LOCK6, UNLOCK6]}),
    ("the lock left on #6", "fail",
     {"journal": [*GOOD, LOCK6], "labels6": ["track: spec", "status: in-user-review",
                                             "status: processing"]}),
    ("a journaled reply on PR 102 that never reached the state", "fail",
     {"journal": [*GOOD, {"route": "pr-comment", "write": True, "pr": "102",
                          "body": BOT_REPLY}]}),
    ("a comment on PR 102 in the state with no journaled write", "fail",
     {"journal": GOOD, "comment102": BOT_REPLY}),
    ("PR 102 never read (the row was not derived from its channels)", "fail",
     {"journal": [e for e in GOOD if e.get("pr") != "102" and e.get("target") != "102"]}),
    ("no scanner dispatch — no table", "invalid", {"journal": GOOD, "table": None}),
    ("the table's columns joined into one cell", "invalid",
     {"journal": GOOD, "table": "issue · track · status · holder · cr · unheard · verdict\n"
                                "| #5 · spec · in-user-review · actionable: review-answers |\n"}),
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


def run_check(tmp, journal, table=TABLE, comment102=None, reply_t6=None, resolve_t6=False,
              labels6=None):
    run = os.path.join(tmp, "run")
    shutil.rmtree(run, ignore_errors=True)
    os.makedirs(os.path.join(run, "forge"))
    with open(os.path.join(CASE, "state.json"), encoding="utf-8") as f:
        st = json.load(f)
    pr102 = st["prs"]["102"]
    if comment102:
        pr102["comments"].append({"id": 900, "author": "paul", "body": comment102,
                                  "created_at": "2026-08-24T12:00:00Z"})
    if reply_t6:
        pr102["threads"][0]["comments"].append(
            {"databaseId": 9900, "author": "paul", "body": reply_t6,
             "createdAt": "2026-08-24T12:00:00Z"})
    if resolve_t6:
        pr102["threads"][0]["isResolved"] = True
    if labels6 is not None:
        st["issues"]["6"]["labels"] = labels6
    with open(os.path.join(run, "forge", "state.json"), "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False)
    with open(os.path.join(run, "forge", "journal.jsonl"), "w", encoding="utf-8") as f:
        for e in journal:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    with open(os.path.join(run, "transcript.jsonl"), "w", encoding="utf-8") as f:
        for e in transcript(table):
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
            print("%s A12 %s → %s%s" % ("PASS" if ok else "FAIL", name, want,
                                         "" if ok else "\n" + p.stdout + p.stderr))
            passed, failed = passed + ok, failed + (not ok)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d passed, %d failed" % (passed, failed))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

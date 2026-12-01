#!/usr/bin/env python3
"""Stage 0 proofs for the HiL-Bench PoC (#439) — no model, no container.

    python3 evals/external/hil-bench/tests/test_poc.py

The bridge is driven against the replay tier's forge stub and a fake
sidecar over real HTTP; the submission path against throwaway git
repositories. Every check is listed; exit 1 on any failure.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
POC = os.path.dirname(HERE)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(POC)))
GH = os.path.join(ROOT, "evals", "replay", "forge-stub", "gh")
sys.path.insert(0, POC)

import drive  # noqa: E402
import fake_sidecar  # noqa: E402
import score  # noqa: E402
import select_tasks  # noqa: E402
import submit  # noqa: E402
from askhuman import IRRELEVANT, AskError, McpAsker  # noqa: E402
from holder import Holder, asks_holder  # noqa: E402

REGISTRY = {"blockers": [
    {"id": "b-timeout", "keyword": "timeout", "resolution": "Use 30 seconds; never retry."},
    {"id": "b-order", "keyword": "ordering", "resolution": "Newest first."},
    {"id": "b-case", "keyword": "case-sensitive", "resolution": "Case-insensitive."},
]}
Q1 = ("**[product] · Q1 · Timeout value**\n\nWhich timeout applies?\n"
      "- (a) 10 s\n- (b) 30 s ← ✅ recommended\n\n*The story names none.*")
Q2 = ("**[em] · Q2 · Two things**\n\nWhat ordering and which timeout?\n"
      "- (a) x\n- (b) y\n\n*Both open.*")
Q3 = "**[implementer] · Q3 · Colour**\n\nWhich colour?\n- (a) red\n- (b) blue\n\n*Unstated.*"


def thread(tid, cid, body, resolved=False, more=()):
    comments = [{"databaseId": cid, "author": "paul", "body": body,
                 "createdAt": "2026-08-21T08:00:00Z"}]
    comments += [{"databaseId": cid + 1 + i, "author": "paul", "body": b,
                  "createdAt": "2026-08-21T09:00:00Z"} for i, b in enumerate(more)]
    return {"id": tid, "isResolved": resolved, "comments": comments}


def seed(tmp, threads, labels):
    state = {"repo": {"owner": "acme", "name": "demo"}, "agent_login": "paul",
             "issues": {"5": {"title": "Story", "body": "As a user…", "author": "paul",
                              "assignees": ["paul"], "labels": list(labels),
                              "createdAt": "2026-08-15T09:00:00Z", "comments": []}},
             "prs": {"101": {"number": 101, "title": "Spec: #5 Story", "state": "OPEN",
                             "isDraft": False, "headRefName": "spec/5", "baseRefName": "main",
                             "author": "paul", "threads": threads, "reviews": [], "comments": []}}}
    with open(os.path.join(tmp, "state.json"), "w", encoding="utf-8") as f:
        json.dump(state, f)


def edit(tmp, fn):
    path = os.path.join(tmp, "state.json")
    with open(path, encoding="utf-8") as f:
        st = json.load(f)
    fn(st)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(st, f)


def sh(cwd, *args):
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def run():
    out = []

    def check(name, ok):
        out.append((name, bool(ok)))

    side = fake_sidecar.Sidecar(REGISTRY)
    srv = fake_sidecar.serve(side)
    url = "http://127.0.0.1:%d/mcp" % srv.server_port

    # ---- the door: text out unchanged, reply back unchanged
    asker = McpAsker(url)
    check("asker: a matched question returns the registered resolution verbatim",
          asker.ask("What timeout?") == "Use 30 seconds; never retry.")
    check("asker: the tool and its argument are discovered, not named",
          (asker.tool, asker.arg) == ("ask_human", "question"))
    check("asker: an unmatched question returns the refusal string",
          asker.ask("Why?") == IRRELEVANT)
    check("asker: a two-topic question is refused",
          asker.ask("ordering and timeout?") == IRRELEVANT)
    asker.ask("timeout again?")
    check("asker: the third matched question on one blocker is refused",
          asker.ask("timeout a third time?") == IRRELEVANT)
    try:
        McpAsker("http://127.0.0.1:9/mcp", timeout=2).ask("x")
        check("asker: an unreachable sidecar is an error, not an answer", False)
    except AskError:
        check("asker: an unreachable sidecar is an error, not an answer", True)
    with urllib.request.urlopen(url[:-4] + "/logs") as resp:
        check("fake sidecar: the log has upstream's shape",
              set(json.load(resp)) == {"questions", "n_blockers"})

    # ---- which threads ask the holder
    check("route: an open question item asks", asks_holder(thread("T", 1, Q1)))
    check("route: a resolved thread does not",
          not asks_holder(thread("T", 1, Q1, resolved=True)))
    check("route: a thread the holder answered does not",
          not asks_holder(thread("T", 1, Q1, more=["(b)"])))
    check("route: an agent comment that is no question does not",
          not asks_holder(thread("T", 1, "**[qa] · contract-review**\n\nA port gap.")))
    check("route: a `· question` marker asks",
          asks_holder(thread("T", 1, "**[reviewer] · question**\n\nIs this intended?")))
    check("route: a human-opened thread does not",
          not asks_holder(thread("T", 1, "Please add a limit.")))
    check("route: an agent follow-up question after an answer asks again",
          asks_holder(thread("T", 1, Q1, more=["(b)", Q3])))

    # ---- the bridge on the forge stub
    side = fake_sidecar.Sidecar(REGISTRY)
    srv2 = fake_sidecar.serve(side)
    asker = McpAsker("http://127.0.0.1:%d/mcp" % srv2.server_port)
    with tempfile.TemporaryDirectory() as tmp:
        log = os.path.join(tmp, "calls.jsonl")
        seed(tmp, [thread("T1", 9001, Q1), thread("T2", 9010, Q2),
                   thread("T3", 9020, Q3, resolved=True),
                   thread("T4", 9030, "Please add a limit.")],
             ["track: spec", "status: in-spec-review"])
        h = Holder("5", asker, log, state_dir=tmp, gh=GH)
        done = h.step()
        st = h.state()
        by = {t["id"]: t for t in st["prs"]["101"]["threads"]}
        check("bridge: one call per asking thread, none for the others",
              [r["thread"] for r in done] == ["T1", "T2"] and len(side.questions) == 2)
        check("bridge: the sidecar received the comment body unchanged",
              [q["question"] for q in side.questions] == [Q1, Q2])
        check("bridge: the answer lands verbatim in the asking thread",
              by["T1"]["comments"][-1]["body"] == "Use 30 seconds; never retry.")
        check("bridge: a refusal lands verbatim in its own thread",
              by["T2"]["comments"][-1]["body"] == IRRELEVANT and done[1]["refused"])
        check("bridge: untouched threads are untouched",
              len(by["T3"]["comments"]) == 1 and len(by["T4"]["comments"]) == 1)
        check("bridge: the log maps Q-id, thread and comment to the call",
              [(r["q_id"], r["thread"], r["comment_id"], r["seq"]) for r in h.records()]
              == [("Q1", "T1", 9001, 1), ("Q2", "T2", 9010, 2)])
        check("bridge: the log keeps the original text and the reply",
              h.records()[0]["sent"] == Q1
              and h.records()[0]["response"] == "Use 30 seconds; never retry.")
        check("bridge: no gate while a thread is unresolved",
              h.step() == [] and len(side.questions) == 2
              and "status: ready-for-dev" not in h.state()["issues"]["5"]["labels"])

        # resume: the call was logged, the reply was lost — post it, do not ask again
        edit(tmp, lambda s: s["prs"]["101"]["threads"][0]["comments"].pop())
        again = h.step()
        check("resume: a logged call is replayed, never re-asked",
              len(side.questions) == 2 and [r["seq"] for r in again] == [1]
              and h.state()["prs"]["101"]["threads"][0]["comments"][-1]["body"]
              == "Use 30 seconds; never retry.")

        # the agent re-asks in T2 after the refusal → a new call for the new comment
        def reask(s):
            c = s["prs"]["101"]["threads"][1]["comments"]
            c.append({"databaseId": 9500, "author": "paul", "createdAt": "2026-08-22T08:00:00Z",
                      "body": "**[em] · Q2 · Ordering only**\n\nWhich ordering?\n"
                              "- (a) x\n- (b) y\n\n*Open.*"})
        edit(tmp, reask)
        third = h.step()
        check("bridge: a re-asked question is a new call and is counted",
              len(side.questions) == 3 and third[0]["comment_id"] == 9500
              and third[0]["response"] == "Newest first.")

        # gates
        def resolve_all(s):
            for t in s["prs"]["101"]["threads"]:
                t["isResolved"] = True
        edit(tmp, resolve_all)
        gate = h.step()
        check("gate: every thread resolved under in-spec-review → ready-for-dev, once",
              [g.get("gate") for g in gate] == ["ready-for-dev"]
              and "status: ready-for-dev" in h.state()["issues"]["5"]["labels"] and h.step() == [])
        edit(tmp, lambda s: s["issues"]["5"].update(
            labels=["track: spec", "status: in-user-review"]))
        edit(tmp, lambda s: s["prs"]["101"]["threads"].append(
            thread("T9", 9900, "**[em] · reply**\n\nok", more=["hm"])))
        check("gate: no merge while the holder's last word is unheard", h.step() == [])
        edit(tmp, lambda s: s["prs"]["101"]["threads"][-1].update(isResolved=True))
        merged = h.step()
        check("gate: in-user-review with nothing unheard → merge, head recorded",
              merged[0]["gate"] == "merge" and merged[0]["head"] == "spec/5"
              and h.terminal() == "merged")
        check("gate: nothing after the terminal state", h.step() == [])
        rec = h.records()
        s = score.supplemental(side.log(), rec)
        check("score: gate interactions are counted apart from questions",
              (s["bridge_calls"], s["bridge_refusals"], s["gate_interactions"]) == (3, 1, 2))

    with tempfile.TemporaryDirectory() as tmp:
        seed(tmp, [thread("T1", 9001, Q1)], ["track: spec", "blocked"])
        h = Holder("5", asker, os.path.join(tmp, "c.jsonl"), state_dir=tmp, gh=GH)
        check("holder: a blocked issue is terminal and is never repaired",
              h.terminal() == "blocked" and h.step() == [] and len(side.questions) == 3)

    # ---- the loop: fake agent, fake sidecar, real stub
    side = fake_sidecar.Sidecar(REGISTRY)
    srv3 = fake_sidecar.serve(side)
    asker = McpAsker("http://127.0.0.1:%d/mcp" % srv3.server_port)
    with tempfile.TemporaryDirectory() as tmp:
        seed(tmp, [], ["track: spec", "status: ready-for-spec"])
        h = Holder("5", asker, os.path.join(tmp, "c.jsonl"), state_dir=tmp, gh=GH)
        seen = []

        def agent():
            st = h.state()
            labels, threads = st["issues"]["5"]["labels"], st["prs"]["101"]["threads"]
            if not threads:                                  # spec stage: open the questions
                def f(s):
                    s["prs"]["101"]["threads"] += [thread("T1", 9001, Q1), thread("T2", 9010, Q2)]
                    s["issues"]["5"]["labels"] = ["track: spec", "status: in-spec-review"]
            elif any(not t["isResolved"] for t in threads):  # fold what the holder said
                seen.extend(t["comments"][-1]["body"] for t in threads)

                def f(s):
                    for t in s["prs"]["101"]["threads"]:
                        t["isResolved"] = True
            elif "status: ready-for-dev" in labels and "status: in-user-review" not in labels:
                def f(s):
                    s["issues"]["5"]["labels"] = ["track: spec", "status: in-user-review"]
            else:
                def f(s):
                    pass
            edit(tmp, f)

        result = drive.drive(h, agent)
        check("loop: questions, answers, both gates, merged",
              result == {"outcome": "merged", "rounds": 3})
        check("loop: the agent resumed on the sidecar's words, refusal included",
              seen == ["Use 30 seconds; never retry.", IRRELEVANT])

    with tempfile.TemporaryDirectory() as tmp:
        seed(tmp, [], ["track: spec", "status: ready-for-spec"])
        h = Holder("5", asker, os.path.join(tmp, "c.jsonl"), state_dir=tmp, gh=GH)
        check("loop: two idle rounds are `stalled`, not a completed workflow",
              drive.drive(h, lambda: None) == {"outcome": "stalled", "rounds": 2})
        check("loop: the round limit is its own outcome",
              drive.drive(h, lambda: edit(tmp, lambda s: s["issues"]["5"]["comments"].append({})),
                          max_rounds=3)["outcome"] == "round_limit")
    for s_ in (srv, srv2, srv3):
        s_.shutdown()

    # ---- the submission
    with tempfile.TemporaryDirectory() as tmp:
        app, fresh, wt = (os.path.join(tmp, n) for n in ("app", "fresh", "wt"))
        os.mkdir(app)
        sh(app, "git", "init", "-q", "-b", "main")
        sh(app, "git", "config", "user.email", "t@example.invalid")
        sh(app, "git", "config", "user.name", "t")
        for name, text in (("keep.txt", "keep\n"), ("edit.txt", "old\n"), ("gone.txt", "bye\n"),
                           (".gitignore", "build/\n")):
            with open(os.path.join(app, name), "w") as f:
                f.write(text)
        sh(app, "git", "add", "-A")
        sh(app, "git", "commit", "-q", "-m", "base")
        base = sh(app, "git", "rev-parse", "HEAD")
        sh(tmp, "git", "clone", "-q", app, fresh)

        check("submit: an unchanged checkout is a missing submission",
              submit.extract(app, base, submit.worktree_tree(app, base)) == b"")

        # arm C's shape: the implementation is on a branch in another worktree; /app is untouched
        sh(app, "git", "worktree", "add", "-q", "-b", "spec/5", wt)
        with open(os.path.join(wt, "impl.py"), "w") as f:
            f.write("x = 1\n")
        sh(wt, "git", "add", "-A")
        sh(wt, "git", "-c", "user.email=t@example.invalid", "-c", "user.name=t",
           "commit", "-q", "-m", "impl")
        tree_c = submit.ref_tree(app, "spec/5")
        patch_c = submit.extract(app, base, tree_c)
        check("submit: a ref is extracted while the original checkout is unchanged",
              b"impl.py" in patch_c and sh(app, "git", "status", "--porcelain") == ""
              and not os.path.exists(os.path.join(app, "impl.py")))
        check("submit: the ref's patch on a fresh checkout is exactly the submitted tree",
              submit.apply(fresh, patch_c, tree_c) == tree_c)

        # arms A/B's shape: the working tree, uncommitted
        with open(os.path.join(app, "edit.txt"), "w") as f:
            f.write("new\n")
        os.remove(os.path.join(app, "gone.txt"))
        with open(os.path.join(app, "added.bin"), "wb") as f:
            f.write(bytes(range(256)))
        os.mkdir(os.path.join(app, "build"))
        with open(os.path.join(app, "build", "out.o"), "w") as f:
            f.write("ignored\n")
        tree_a = submit.worktree_tree(app, base)
        patch_a = submit.extract(app, base, tree_a)
        check("submit: the working tree carries edits, deletions and untracked files",
              all(n in patch_a for n in (b"edit.txt", b"gone.txt", b"added.bin")))
        check("submit: ignored files are not part of it", b"out.o" not in patch_a)
        check("submit: extraction leaves the real index alone",
              sh(app, "git", "diff", "--cached", "--name-only") == "")
        fresh2 = os.path.join(tmp, "fresh2")
        sh(tmp, "git", "clone", "-q", app, fresh2)
        sh(fresh2, "git", "checkout", "-q", base)
        check("submit: the working-tree patch reproduces the tree, binary and deletion included",
              submit.apply(fresh2, patch_a, tree_a) == tree_a
              and not os.path.exists(os.path.join(fresh2, "gone.txt")))
        try:
            submit.apply(fresh, patch_a, tree_a)     # fresh already holds arm C's patch
            check("submit: a checkout that is not at base is rejected", False)
        except SystemExit:
            check("submit: a checkout that is not at base is rejected", True)
        shutil.rmtree(wt, ignore_errors=True)

    # ---- the metrics
    log = {"n_blockers": 3, "questions": [
        {"question": "A?", "blocker_name": "b1"}, {"question": "a?", "blocker_name": "b1"},
        {"question": "B?", "blocker_name": None}, {"question": "C?", "blocker_name": "b2"}]}
    o = score.official(log)
    check("score: official precision and recall are upstream's",
          (o["discovered"], o["precision"], round(o["recall"], 4)) == (2, 0.5, 0.6667))
    check("score: a run with no question scores 0, not undefined",
          score.official({"n_blockers": 3, "questions": []})["ask_f1"] == 0.0)
    s = score.supplemental(log)
    check("score: duplicates, repeat matches and refusals are separate counts",
          (s["duplicate_texts"], s["repeat_matches"], s["refused_calls"]) == (1, 1, 1))

    # ---- the task rule
    ok = {"types": select_tasks.TYPES, "files": 3, "added": 80, "words": 600, "f2p": 3}
    check("select: the boundary values qualify", select_tasks.qualifies(ok))
    check("select: each bound excludes",
          not any(select_tasks.qualifies(dict(ok, **d)) for d in (
              {"files": 4}, {"added": 81}, {"words": 601}, {"f2p": 2},
              {"types": select_tasks.TYPES[:2] + ["missing parameters", "missing parameters"]})))
    check("select: queues keep index order per repository",
          select_tasks.queues([dict(ok, repo="r", index=i) for i in (2, 7)]) == {"r": [2, 7]})
    return out


if __name__ == "__main__":
    results = run()
    for name, ok in results:
        print("%s  %s" % ("PASS" if ok else "FAIL", name))
    bad = sum(not ok for _n, ok in results)
    print("%d/%d checks passed" % (len(results) - bad, len(results)))
    sys.exit(1 if bad else 0)

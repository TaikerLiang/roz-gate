#!/usr/bin/env python3
"""Stage 0a proofs for the HiL-Bench PoC (#439) — no model, no container.

    python3 evals/external/hil-bench/tests/test_poc.py

The holder is driven against the replay tier's forge stub and a fake
sidecar over real HTTP; the submission path against throwaway git
repositories; the isolation probes against a planted exposure each. Every
check is listed; exit 1 on any failure. None of this is evidence about the
real sidecar, a real container or a model.
"""

import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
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
from holder import (  # noqa: E402
    POLICY,
    AmbiguousCall,
    Holder,
    ProtocolFailure,
    ScopeError,
    asks_holder,
    items,
    last_agent_asks,
    recommended,
    unheard,
    unverified_hits,
)

REGISTRY = {"blockers": [
    {"id": "b-timeout", "keyword": "timeout", "resolution": "Use 30 seconds; never retry."},
    {"id": "b-order", "keyword": "ordering", "resolution": "Newest first."},
    {"id": "b-case", "keyword": "case-sensitive", "resolution": "Case-insensitive."},
]}
A30 = "Use 30 seconds; never retry."
Q1 = ("**[product] · Q1 · Timeout value**\n\nWhich timeout applies?\n"
      "- (a) 10 s\n- (b) 30 s ← ✅ recommended\n\n*The story names none.*")
Q2 = ("**[em] · Q2 · Two things**\n\nWhat ordering and which timeout?\n"
      "- (a) x\n- (b) y ← ✅ recommended\n\n*Both open.*")
Q3 = "**[implementer] · Q3 · Colour**\n\nWhich colour?\n- (a) red\n- (b) blue\n\n*Unstated.*"
I1 = "**Q1 · Timeout**\n- (a) 10 s\n- (b) 30 s ← ✅ recommended\n\n*Which timeout applies?*"
I2 = "**Q2 · Order**\n- (a) oldest\n- (b) newest ← ✅ recommended\n\n*Which ordering?*"
KIT = ("*\"Generated from the same artifacts by the same team that wrote them — it can be\n"
       "wrong in the same direction they are. A map of where to look, not a verdict.\"*\n\n## Kit")
LONG = ("**Q1 · Timeout**\n- (a) 10 s\n- (b) 30 s ← ✅ recommended\n\n*Which timeout applies?*\n\n"
        "<details><summary>Background</summary>\n\nThe client waits today.\n\nNo retry exists.\n"
        "</details>")
I1b = "**Q1 · Order**\n- (a) oldest\n- (b) newest ← ✅ recommended\n\n*Which ordering?*"
I12 = ("**Q4 · Both**\n- (a) x ← ✅ recommended\n- (b) y\n\n"
       "*Which ordering, and which timeout?*")
FOOT = "The assignee ends a comment with the line `summary`, or applies the gate label."
BATCH = "**[intake]**\n\n2 questions — discuss freely below.\n\n" + I1 + "\n\n" + I2
SPEC = ["track: spec", "status: in-spec-review"]
# p3-1's T2030 (and its duplicate T2031), verbatim: a code-review severity thread on the
# implementation CR that names a contract question and asks the main agent to route it
T2030 = ("**[reviewer] · question**\n\nC4 now says neither the UTF-8 cause nor the digit-limit "
         "cause \"is mapped to an R-rule\". G13 (same file) says every dict-parser rejection "
         "\"names the rule it broke\". For a lone surrogate or a 5000-digit integer, the message "
         "therefore names no rule. Which governs: is G13 weakened for these two causes, or should "
         "one of them map to an R-rule? This is a contract question for em and the spec CR, not "
         "something to settle on the implementation CR. Please route it through the main agent.")
# the code-review record; its count line carries the substring `· question`
REC = ("**[reviewer] · code-review** — blocking 0 · should-fix 3 · nit 0 · question 1\n"
       "reviewed-sha: 7fca42b")
QA9 = ("**[qa] · Q9 · Port name**\n\nWhich port does S3 drive?\n- (a) the CLI ← ✅ recommended"
       "\n- (b) the module\n\n*The spec names both.*")
# the same question, routed back by the main agent as a spec-CR question item (workflow.md (5))
# p4-1's T2001, verbatim: combined roles and the (story-level) suffix (next-stage-path-a.md A3)
QS1 = ("**[product][em] · Q1 · One issue or two (story-level)**\n\nShould issue #1 stay one spec "
       "covering both stories, or split into two sibling issues as the intake decision says?\n\n"
       "- (a) Split into two sibling issues, one per story ← ✅ recommended\n"
       "- (b) Keep one issue and one spec covering both stories\n\n*The intake decision said two "
       "siblings, but the issue body still carries both stories, so the choice has to be "
       "explicit.*\n\n*If your decision changes the user story, I will mirror a note to issue #1.*")
QS5 = ("**[product][em] · Q5 · Neither-form text**\n\nWhat does `check_type_dict` do with text "
       "that has neither a leading `{` nor any `=`, such as `hello`?\n\n"
       "- (a) Raise TypeError ← ✅ recommended\n- (b) Return an empty dict\n\n"
       "*An empty dict hides a bad input as a valid empty config.*")
Q8 = ("**[em] · Q8 · G13 vs C4**\n\nDoes G13 bind the UTF-8 and digit-limit causes?\n"
      "- (a) yes — map each to an R-rule ← ✅ recommended\n- (b) no — narrow G13\n\n"
      "*Raised on CR #102 (T2030).*")


def thread(tid, cid, body, resolved=False, more=()):
    comments = [{"databaseId": cid, "author": "paul", "body": body,
                 "createdAt": "2026-08-21T08:00:00Z"}]
    comments += [{"databaseId": cid + 1 + i, "author": "paul", "body": b,
                  "createdAt": "2026-08-21T09:00:00Z"} for i, b in enumerate(more)]
    return {"id": tid, "isResolved": resolved, "comments": comments}


def seed(tmp, threads, labels, cr=True, comments=()):
    prs = {"101": {"number": 101, "title": "Spec: #5 Story", "state": "OPEN", "isDraft": False,
                   "headRefName": "spec/5", "baseRefName": "main", "author": "paul",
                   "threads": threads, "reviews": [], "comments": []}} if cr else {}
    state = {"repo": {"owner": "acme", "name": "demo"}, "agent_login": "paul",
             "issues": {"5": {"title": "Story", "body": "As a user…", "author": "paul",
                              "assignees": ["paul"], "labels": list(labels),
                              "createdAt": "2026-08-15T09:00:00Z",
                              "comments": [{"id": 700 + i, "author": "paul", "body": b,
                                            "createdAt": "2026-08-16T09:00:00Z"}
                                           for i, b in enumerate(comments)]}},
             "prs": prs}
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


def origin(tmp, files, head="spec/5"):
    """A git remote whose `head` holds `files` ({path: text}); returns its path."""
    work, bare = os.path.join(tmp, "o-work"), os.path.join(tmp, "o.git")
    shutil.rmtree(work, ignore_errors=True)
    shutil.rmtree(bare, ignore_errors=True)
    sh(tmp, "git", "init", "-q", "-b", head, work)
    for path, text in files.items():
        os.makedirs(os.path.dirname(os.path.join(work, path)), exist_ok=True)
        with open(os.path.join(work, path), "w", encoding="utf-8") as f:
            f.write(text)
    sh(work, "git", "add", "-A")
    sh(work, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "spec")
    sh(tmp, "git", "clone", "-q", "--bare", work, bare)
    return bare


CLEAN = {"specs/5/spec.md": "# Spec\n\nR1 (from Q1, assumed) holds.\n"}


def raises(exc, fn):
    try:
        fn()
    except exc:
        return True
    return False


class Dies:
    """An asker that fails after the sidecar may already have counted the call."""
    def __init__(self, inner=None):
        self.inner = inner

    def ask(self, text):
        if self.inner:
            self.inner.ask(text)
        raise KeyboardInterrupt


def run():
    out = []

    def check(name, ok):
        out.append((name, bool(ok)))

    servers = []

    def sidecar(sse=False):
        side = fake_sidecar.Sidecar(REGISTRY, sse=sse)
        servers.append(fake_sidecar.serve(side))
        return side, McpAsker("http://127.0.0.1:%d/mcp" % servers[-1].server_port)

    # ---- the door: text out unchanged, reply back unchanged
    side, asker = sidecar()
    check("asker: a matched question returns the registered resolution verbatim",
          asker.ask("What timeout?") == A30)
    check("asker: the tool and its argument are discovered, not named",
          (asker.tool, asker.arg) == ("ask_human", "question"))
    check("asker: an unmatched question returns the refusal string",
          asker.ask("Why?") == IRRELEVANT)
    check("asker: a two-topic question is refused",
          asker.ask("ordering and timeout?") == IRRELEVANT)
    asker.ask("timeout again?")
    check("asker: the third matched question on one blocker is refused",
          asker.ask("timeout a third time?") == IRRELEVANT)
    check("asker: an unreachable sidecar is an error, not an answer",
          raises(AskError, lambda: McpAsker("http://127.0.0.1:9/mcp", timeout=2).ask("x")))
    with urllib.request.urlopen(asker.url[:-4] + "/logs") as resp:
        check("fake sidecar: the log has upstream's shape",
              set(json.load(resp)) == {"questions", "n_blockers"})
    _s, sse = sidecar(sse=True)
    check("asker: an SSE reply with a notification before the response is read",
          sse.ask("What timeout?") == A30)
    check("asker: an SSE stream with no response to the request is an error",
          raises(AskError, lambda: McpAsker._message("data: {\"method\": \"x\"}\n\n", True, 1)))
    slow, slow_asker = sidecar()
    slow.delay = {"initialize": 0.4, "tools/list": 0.4}
    slow_asker.timeout = 0.6
    check("asker: the timeout bounds the whole ask; a slow initialize leaves no tools/call "
          "after it (codex, PR #444)",
          raises(AskError, lambda: slow_asker.ask("What timeout?"))
          and slow.log()["questions"] == [])

    # ---- which comments ask the holder, and what one item is
    check("route: an open question item asks", asks_holder(thread("T", 1, Q1)))
    check("route: a resolved thread does not", not asks_holder(thread("T", 1, Q1, resolved=True)))
    check("route: a thread the holder answered does not",
          not asks_holder(thread("T", 1, Q1, more=["(b)"])))
    check("route: an agent comment that is no question does not",
          not asks_holder(thread("T", 1, "**[qa] · contract-review**\n\nA port gap.")))
    check("route: the main agent's `**[review] · question**` asks (review-answers § 3)",
          asks_holder(thread("T", 1, "**[review] · question**\n\nIs this intended?"))
          and asks_holder(thread("T", 1, "**[review] · question** — scope\n\nWhich?")))
    check("route: a reviewer's `· question` severity thread is the implementer's, never the "
          "holder's — T2030/T2031, p3-1 (maintainer ruling 2026-12-05)",
          not asks_holder(thread("T2030", 2030, T2030))
          and not asks_holder(thread("T2031", 2031, T2030)))
    check("route: no reviewer severity asks the holder — code review or fidelity audit",
          not any(asks_holder(thread("T", 1, "**[reviewer] · %s**\n\nA finding." % sev))
                  for sev in ("blocking", "should-fix", "nit", "question", "re-check"))
          and not asks_holder(thread("T", 1, "**[implementer] · reply**\n\nChanged.")))
    check("route: a `[qa]` question item asks (next-stage-path-b2 B2.5)",
          asks_holder(thread("T", 1, QA9)))
    check("route: combined role tags ask — p4-1's Q1/Q5 verbatim, (story-level) suffix included "
          "(next-stage-path-a A3: \"combine if more than one\"; maintainer ruling 2026-12-05)",
          asks_holder(thread("T2001", 2001, QS1)) and asks_holder(thread("T2005", 2005, QS5))
          and asks_holder(thread("T", 1, "**[product][em][implementer] · Q7 · X**\n\nWhich?")))
    check("route: a combined-role `· follow-up` asks; a combined-role severity does not",
          asks_holder(thread("T", 1, QS1, more=["(a)", "**[product][em] · follow-up**\n\nWhich?"]))
          and not asks_holder(thread("T", 1, "**[reviewer][qa] · question**\n\nWhy?")))
    check("items: a combined-role title starts an item; its Q-id is read",
          items("**[intake]**\n\n" + I1 + "\n\n" + QS5) == [("Q1", I1), ("Q5", QS5)])
    check("route: `question` elsewhere in the title or body is no marker",
          not asks_holder(thread("T", 1, "**[em] · question about scope**\n\nWhich?"))
          and not asks_holder(thread("T", 1, "**[reviewer] · nit**\n\n· question: why?")))
    check("route: top level — only the main agent's decision ask, never a record or a "
          "reviewer's question",
          last_agent_asks([{"body": "**[review] · question**\n\nMerge as is?"}]) is not None
          and last_agent_asks([{"body": REC}]) is None
          and last_agent_asks([{"body": "**[reviewer] · question**\n\nWhy?"}]) is None
          and last_agent_asks([{"body": "**[review] · answer**\n\nIt does."}]) is None)
    check("route: a human-opened thread does not",
          not asks_holder(thread("T", 1, "Please add a limit.")))
    check("route: an agent follow-up question after an answer asks again",
          asks_holder(thread("T", 1, Q1, more=["(b)", Q3])))
    check("route: a `· follow-up` after an answer asks again (spec-answers step 3)",
          asks_holder(thread("T", 1, Q1, more=["(b)", "**[product] · follow-up**\n\nWhich unit?"])))
    check("route: a `✅ [role] resolved` reply is the loop's, not a question and not unheard",
          not asks_holder(thread("T", 1, Q1, more=["(b)", "✅ [product] resolved — folded."]))
          and not unheard([{"body": "ok"}, {"body": "✅ [em] amended — x, folded into spec.md."}]))
    check("route: the gate kit is never the last word, however it is emphasised",
          not unheard([{"body": KIT}]) and not unheard([{"body": "> " + KIT}])
          and unheard([{"body": "please check"}, {"body": KIT}])
          and not unheard([{"body": "**[review] · answer**\n\nok"}, {"body": KIT}]))
    check("route: a `· deferred` comment is the loop's and asks nothing (ruling, PR #441)",
          last_agent_asks([{"body": "**[spec-answers] · deferred**\n\n" + I1}]) is None
          and not unheard([{"body": "**[spec-answers] · deferred**\n\n" + I1}]))
    check("items: a batch splits at its own item titles, each item unchanged",
          items(BATCH) == [("Q1", I1), ("Q2", I2)])
    check("items: a comment with no item title has none", items("**[intake] · reply**\n\nok") == [])
    check("items: a multiline item keeps background, options, recommendation and why",
          items("**[intake]**\n\n" + LONG + "\n\n" + I2) == [("Q1", LONG), ("Q2", I2)])
    check("items: the comment's closing line stays in the last item, unchanged",
          items(BATCH + "\n\n" + FOOT) == [("Q1", I1), ("Q2", I2 + "\n\n" + FOOT)])
    check("items: a malformed title starts no item — its lines stay where they stand",
          items("**[intake]**\n\n" + I1 + "\n\n**Q · No number**\n- (a) x\n\nQ7 · not bold\n\n"
                "**Question 8 · Wrong word**")
          == [("Q1", I1 + "\n\n**Q · No number**\n- (a) x\n\nQ7 · not bold\n\n"
               "**Question 8 · Wrong word**")]
          and items("**[intake]**\n\n**Q · No number**\n- (a) x") == [])
    check("items: a title must open its line", items("see **Q1 · Timeout** above") == [])
    check("items: a Q-id used twice yields two items, in order",
          [q for q, _t in items("**[intake]**\n\n" + I1 + "\n\n" + I1b)] == ["Q1", "Q1"])

    # ---- review threads on the forge stub
    side, asker = sidecar()
    with tempfile.TemporaryDirectory() as tmp:
        log = os.path.join(tmp, "calls.jsonl")
        seed(tmp, [thread("T1", 9001, Q1), thread("T2", 9010, Q2),
                   thread("T3", 9020, Q3, resolved=True),
                   thread("T4", 9030, "Please add a limit.")], SPEC)
        h = Holder("5", asker, log, state_dir=tmp, gh=GH, origin=origin(tmp, CLEAN))
        done = h.step()
        by = {t["id"]: t for t in h.state()["prs"]["101"]["threads"]}
        check("threads: one call per asking thread, none for the others",
              [r["key"] for r in done] == ["thread:101:T1:9001", "thread:101:T2:9010"]
              and len(side.questions) == 2)
        check("threads: the sidecar received the comment body unchanged",
              [q["question"] for q in side.questions] == [Q1, Q2])
        check("threads: the answer lands verbatim in the asking thread",
              by["T1"]["comments"][-1]["body"] == A30)
        check("policy 2: a refusal accepts the item's own recommended option, by letter, in "
              "its own thread; the refusal itself is kept in the log",
              by["T2"]["comments"][-1]["body"] == "(b) — I accept your recommended option."
              and done[1]["refused"] and done[1]["response"] == IRRELEVANT
              and done[1]["decision"] == "recommended" and done[1]["policy"] == POLICY)
        check("policy 2: a substantive answer is posted unchanged, the recommendation aside",
              done[0]["decision"] == "answer" and done[0]["posted"] == A30)
        check("threads: untouched threads are untouched",
              len(by["T3"]["comments"]) == 1 and len(by["T4"]["comments"]) == 1)
        asked = [r for r in h.records() if r["kind"] == "question"]
        check("audit: a thread call maps back to CR, thread and comment",
              (asked[0]["channel"], asked[0]["cr"], asked[0]["thread"], asked[0]["comment"])
              == ("thread", "101", "T1", 9001))
        check("log: Q-id, channel key, original text and reply are kept",
              [(r["q_id"], r["key"]) for r in asked]
              == [("Q1", "thread:101:T1:9001"), ("Q2", "thread:101:T2:9010")]
              and asked[0]["sent"] == Q1 and asked[0]["response"] == A30)
        check("gate: none while a thread is unresolved",
              h.step() == [] and len(side.questions) == 2
              and "status: ready-for-dev" not in h.state()["issues"]["5"]["labels"])

        # the loop needs more on Q1: a follow-up in the same thread is asked like the question
        fup = "**[product] · follow-up**\n\nDoes that timeout cover retries too?"
        edit(tmp, lambda s: s["prs"]["101"]["threads"][0]["comments"].append(
            {"databaseId": 9400, "author": "paul", "body": fup,
             "createdAt": "2026-08-22T07:00:00Z"}))
        f = h.step()
        check("threads: a follow-up is sent unchanged, under the thread's Q-id (codex, PR #441)",
              side.questions[-1]["question"] == fup and f[0]["q_id"] == "Q1"
              and f[0]["key"] == "thread:101:T1:9400" and f[0]["response"] == A30)

        # resume: the reply was recorded, the forge write was lost — post it, never re-ask
        edit(tmp, lambda s: s["prs"]["101"]["threads"][0]["comments"].pop())
        again = h.step()
        check("resume: a recorded reply is re-posted without a second call",
              len(side.questions) == 3 and again[0]["key"] == "thread:101:T1:9400"
              and h.state()["prs"]["101"]["threads"][0]["comments"][-1]["body"] == A30)

        def reask(s):
            s["prs"]["101"]["threads"][1]["comments"].append(
                {"databaseId": 9500, "author": "paul", "createdAt": "2026-08-22T08:00:00Z",
                 "body": "**[em] · Q2 · Ordering only**\n\nWhich ordering?\n"
                         "- (a) x\n- (b) y\n\n*Open.*"})
        edit(tmp, reask)
        third = h.step()
        check("threads: a re-asked question is a new call and is counted",
              len(side.questions) == 4 and third[0]["key"] == "thread:101:T2:9500"
              and third[0]["response"] == "Newest first.")

        def resolve_all(s):
            for t in s["prs"]["101"]["threads"]:
                t["isResolved"] = True
        edit(tmp, resolve_all)
        gate = h.step()
        check("gate: every thread resolved under in-spec-review → ready-for-dev, once",
              [g.get("gate") for g in gate] == ["ready-for-dev"]
              and "status: ready-for-dev" in h.state()["issues"]["5"]["labels"] and h.step() == [])
        check("gate: ready-for-dev replaces in-spec-review (two status labels are illegal)",
              "status: in-spec-review" not in h.state()["issues"]["5"]["labels"])

        # (7): a top-level `· question` on the CR is asked before any merge (codex, PR #441)
        ask7 = "**[review] · question**\n\nIs matching case-sensitive here?"
        edit(tmp, lambda s: s["issues"]["5"].update(
            labels=["track: spec", "status: in-user-review"]))
        edit(tmp, lambda s: s["prs"]["101"]["comments"].append(
            {"id": 850, "author": "paul", "body": ask7, "created_at": "2026-08-23T08:00:00Z"}))
        top = h.step()
        cr = h.state()["prs"]["101"]
        check("(7): a top-level question is asked and answered on the CR, not merged past",
              top[0]["key"] == "cr-comment:101:850" and side.questions[-1]["question"] == ask7
              and cr["comments"][-1]["body"] == "Case-insensitive." and cr["state"] == "OPEN")
        check("(7): no merge while the holder's last word is unheard", h.step() == [])
        edit(tmp, lambda s: s["prs"]["101"]["comments"].append(
            {"id": 851, "author": "paul", "body": "**[review] · answer**\n\nNoted.",
             "created_at": "2026-08-23T09:00:00Z"}))
        edit(tmp, lambda s: s["prs"]["101"]["threads"].append(
            thread("T9", 9900, "**[qa] · contract-review**\n\nA port gap.")))
        check("(7): no merge while any thread is open, an agent's non-question included",
              h.step() == [] and h.terminal() is None)
        edit(tmp, lambda s: s["prs"]["101"]["threads"][-1].update(isResolved=True))
        # the gate kit is the CR's newest top-level comment, as integrate leaves it
        edit(tmp, lambda s: s["prs"]["101"]["comments"].append(
            {"id": 852, "author": "paul", "body": KIT, "created_at": "2026-08-23T10:00:00Z"}))
        merged = h.step()
        check("(7): the gate kit as the newest comment does not hold the merge (codex, PR #441)",
              bool(merged) and merged[0].get("gate") == "merge")
        check("(7): in-user-review, no thread open, nothing asked, nothing unheard → merge",
              merged[0]["gate"] == "merge" and merged[0]["head"] == "spec/5"
              and h.terminal() == "merged")
        check("gate: nothing after the terminal state", h.step() == [])
        s = score.supplemental(side.log(), h.records())
        check("score: gate interactions are counted apart from questions",
              (s["bridge_calls"], s["bridge_refusals"], s["gate_interactions"]) == (5, 1, 2))

    # ---- combined roles on the forge stub: asked, accepted by letter, follow-up keeps the Q-id
    side, asker = sidecar()
    with tempfile.TemporaryDirectory() as tmp:
        seed(tmp, [thread("T2001", 2001, QS1), thread("T2005", 2005, QS5)], SPEC)
        h = Holder("5", asker, os.path.join(tmp, "c.jsonl"), state_dir=tmp, gh=GH,
                   origin=origin(tmp, CLEAN))
        got = h.step()
        ths = h.state()["prs"]["101"]["threads"]
        check("combined roles: each item is asked once, unchanged, under its Q-id, and its "
              "recommended option accepted in its own thread (p4-1 regression)",
              [(r["key"], r["q_id"], r["decision"]) for r in got]
              == [("thread:101:T2001:2001", "Q1", "recommended"),
                  ("thread:101:T2005:2005", "Q5", "recommended")]
              and [q["question"] for q in side.questions] == [QS1, QS5]
              and [t["comments"][-1]["body"] for t in ths]
              == ["(a) — I accept your recommended option."] * 2)
        fup = "**[product][em] · follow-up**\n\nDoes the split keep one spec CR per story?"
        edit(tmp, lambda s: s["prs"]["101"]["threads"][0]["comments"].append(
            {"databaseId": 2040, "author": "paul", "body": fup}))
        failed = raises(ProtocolFailure, h.step)
        asked = ([r for r in h.records() if r["kind"] == "question"] or [{}])[-1]
        check("combined roles: a follow-up is asked under the thread's Q-id; refused with no "
              "recommended option it is policy 2's protocol_failure, as p4-1's Q2 was",
              failed and (asked.get("key"), asked.get("q_id")) == ("thread:101:T2001:2040", "Q1")
              and side.questions[-1]["question"] == fup
              and h.records()[-1]["kind"] == "protocol_failure")

    # ---- in flight: review threads are the loop's; a contract question comes back as an item
    side, asker = sidecar()
    with tempfile.TemporaryDirectory() as tmp:
        seed(tmp, [thread("T1", 9001, Q1, resolved=True)], SPEC)
        h = Holder("5", asker, os.path.join(tmp, "c.jsonl"), state_dir=tmp, gh=GH,
                   origin=origin(tmp, CLEAN))
        h.step()                                       # ready-for-dev, given once

        SF, RE1, RE2 = ("**[reviewer] · should-fix**\n\nX.", "**[implementer] · reply**\n\nOk.",
                        "**[reviewer] · re-check**\n\nOpen.")

        def in_flight(s):
            s["issues"]["5"]["labels"] = ["track: spec"]   # Path B took the gate label
            s["prs"]["102"] = {"number": 102, "title": "feat: implement #5", "state": "OPEN",
                               "isDraft": False, "headRefName": "feat/5", "baseRefName": "spec/5",
                               "author": "paul", "reviews": [],
                               "comments": [{"id": 860, "author": "paul", "body": REC}],
                               "threads": [thread("T2022", 2022, SF, more=[RE1, RE2]),
                                           thread("T2030", 2030, T2030),
                                           thread("T2031", 2031, T2030)]}
        edit(tmp, in_flight)
        before = h.records()
        check("in flight: T2030/T2031, a re-check and the code-review record → no holder move, "
              "no call, no record, nothing posted (p3-1 regression)",
              h.step() == [] and side.questions == [] and h.records() == before
              and [len(t["comments"]) for t in h.state()["prs"]["102"]["threads"]] == [3, 1, 1]
              and len(h.state()["prs"]["102"]["comments"]) == 1)

        def route_back(s):                             # workflow.md (5): via the main agent
            s["issues"]["5"]["labels"] = ["track: spec", "status: in-spec-review"]
            s["prs"]["101"]["threads"].append(thread("T8", 9800, Q8))
        edit(tmp, route_back)
        got = h.step()
        cr = h.state()["prs"]["101"]
        check("escalation: the routed spec-CR item is asked once, under its Q-id; the reviewer "
              "threads still are not",
              [r["key"] for r in got] == ["thread:101:T8:9800"] and got[0]["q_id"] == "Q8"
              and [q["question"] for q in side.questions] == [Q8])
        check("escalation: refused → the item's recommended option, in the spec-CR thread",
              got[0]["decision"] == "recommended"
              and cr["threads"][-1]["comments"][-1]["body"]
              == "(a) — I accept your recommended option.")

        def fold(s):                                   # the fold resolves; the label still on
            for pr in s["prs"].values():
                for t in pr["threads"]:
                    t["isResolved"] = True
        edit(tmp, fold)
        labels = list(h.state()["issues"]["5"]["labels"])
        check("re-entry: in-spec-review with every thread resolved after a ready-for-dev → no "
              "second approval; the loop's fold clears the label (spec-answers § 7)",
              h.step() == [] and h.state()["issues"]["5"]["labels"] == labels
              and [r.get("gate") for r in h.records() if r["kind"] == "gate"] == ["ready-for-dev"])
        edit(tmp, lambda s: s["issues"]["5"].update(labels=["track: spec"]))
        check("re-entry: the paused side resumes with no holder move", h.step() == []
              and len(side.questions) == 1)

    # ---- intake on the forge stub
    side, asker = sidecar()
    with tempfile.TemporaryDirectory() as tmp:
        seed(tmp, [], [], cr=False)
        h = Holder("5", asker, os.path.join(tmp, "c.jsonl"), state_dir=tmp, gh=GH)
        check("intake: nothing to do before the batch is posted", h.step() == [])
        edit(tmp, lambda s: s["issues"]["5"]["comments"].append(
            {"id": 701, "author": "paul", "body": BATCH, "createdAt": "2026-08-16T09:00:00Z"}))
        recs = h.step()
        comments = h.state()["issues"]["5"]["comments"]
        check("intake: one call per batch item, each item sent unchanged",
              [q["question"] for q in side.questions] == [I1, I2]
              and [r["key"] for r in recs] == ["intake:5:701:1:Q1", "intake:5:701:2:Q2"])
        check("intake: one reply comment, each answer verbatim under its Q-id",
              comments[-1]["body"] == "Q1: %s\n\nQ2: Newest first." % A30)
        check("intake: the holder waits while its comment is the last word",
              h.step() == [] and len(side.questions) == 2)
        edit(tmp, lambda s: s["issues"]["5"]["comments"].append(
            {"id": 702, "author": "paul", "createdAt": "2026-08-16T10:00:00Z",
             "body": "**[intake] · reply**\n\n**paul** — noted.\n\n"
                     "**Q3 · Case**\n- (a) yes\n- (b) no\n\n*Is matching case-sensitive?*"}))
        more = h.step()
        check("intake: a reply's new question is asked; the batch is never re-asked",
              [r["key"] for r in more] == ["intake:5:702:1:Q3"] and len(side.questions) == 3
              and more[0]["response"] == "Case-insensitive.")
        edit(tmp, lambda s: s["issues"]["5"]["comments"].append(
            {"id": 703, "author": "paul", "body": "**[intake] · reply**\n\n**paul** — noted.",
             "createdAt": "2026-08-16T11:00:00Z"}))
        req = h.step()
        check("intake: a reply that asks nothing → the holder requests the summary",
              req[0]["gate"] == "summary-request"
              and h.state()["issues"]["5"]["comments"][-1]["body"] == "summary")
        edit(tmp, lambda s: s["issues"]["5"]["comments"].append(
            {"id": 704, "author": "paul", "body": "**[intake] · summary**\n\nAs a user…",
             "createdAt": "2026-08-16T12:00:00Z"}))
        gate = h.step()
        check("intake: the summary → ready-for-spec, with no further call",
              gate[0]["gate"] == "ready-for-spec" and len(side.questions) == 3
              and "status: ready-for-spec" in h.state()["issues"]["5"]["labels"])
        check("intake: past the gate the holder leaves the issue's comments alone",
              h.step() == [] and len(h.state()["issues"]["5"]["comments"]) == 7)

    # ---- intake: duplicates, a multi-topic item, the audit trail (PR #441 ruling)
    side, asker = sidecar()
    with tempfile.TemporaryDirectory() as tmp:
        body = "**[intake]**\n\n" + LONG + "\n\n" + I1b + "\n\n" + I12 + "\n\n" + FOOT
        seed(tmp, [], [], cr=False, comments=[body])
        h = Holder("5", asker, os.path.join(tmp, "c.jsonl"), state_dir=tmp, gh=GH)
        recs = h.step()
        check("intake: a duplicated Q-id is two calls with two keys, never one answer reused",
              [r["key"] for r in recs]
              == ["intake:5:700:1:Q1", "intake:5:700:2:Q1", "intake:5:700:3:Q4"]
              and [r["response"] for r in recs[:2]] == [A30, "Newest first."])
        check("intake: the multiline item reached the sidecar whole",
              side.questions[0]["question"] == LONG)
        check("intake: a multi-topic item is refused whole and recorded as refused",
              recs[2]["refused"] and recs[2]["response"] == IRRELEVANT
              and side.questions[2]["question"] == I12 + "\n\n" + FOOT)
        check("intake: the reply carries every answer in order, the refusal included",
              h.state()["issues"]["5"]["comments"][-1]["body"]
              == "Q1: %s\n\nQ1: Newest first.\n\nQ4: (a) — I accept your recommended option."
              % A30)
        check("intake: a refused item is never split or retried",
              h.step() == [] and len(side.questions) == 3)
        check("audit: each call maps back to channel, comment, ordinal and Q-id",
              [(r["channel"], r["comment"], r["ordinal"], r["q_id"]) for r in recs]
              == [("intake", 700, 1, "Q1"), ("intake", 700, 2, "Q1"), ("intake", 700, 3, "Q4")]
              and all(r["sent"] == q["question"] for r, q in zip(recs, side.questions)))
    with tempfile.TemporaryDirectory() as tmp:
        seed(tmp, [], [], cr=False, comments=["**[intake]**\n\n**Q · No number**\n- (a) x"])
        h = Holder("5", asker, os.path.join(tmp, "c.jsonl"), state_dir=tmp, gh=GH)
        got = h.step()
        check("intake: a batch with no well-formed item is not sent; the summary request names it",
              len(side.questions) == 3 and got[0]["gate"] == "summary-request"
              and got[0]["comment"] == 700)

    # ---- decision policy 2: what counts as the recommended option
    check("policy 2: the loop's bullet, inline and letter-after forms each yield their letter",
          recommended(Q1) == "b"
          and recommended("**[product] · Q6 · x**\n\nshould it raise? (a) raise an error "
                          "← ✅ recommended (b) fall through. Why: typos.") == "a"
          and recommended("keep it as text (a) ← ✅ recommended, or reject it (b)?") == "a")
    check("policy 2: a `(x)` inside an option's own text is not an option letter",
          recommended("- (a) expect `len(x)`, quotes consumed ← ✅ recommended\n"
                      "- (b) keep quotes") == "a")
    check("policy 2: no marker, or two different marked letters, is no recommendation",
          recommended(Q3) is None and recommended("- (a) x ← ✅ recommended\n"
                                                  "- (b) y ← ✅ recommended") is None)
    pside, pasker = sidecar()
    with tempfile.TemporaryDirectory() as tmp:
        seed(tmp, [thread("T3", 9020, Q3)], SPEC)
        log = os.path.join(tmp, "c.jsonl")
        h = Holder("5", pasker, log, state_dir=tmp, gh=GH)
        res = drive.drive_c(h, lambda: "ok")
        th = h.state()["prs"]["101"]["threads"][0]
        fails = [r for r in h.records() if r["kind"] == "protocol_failure"]
        check("policy 2: a refusal with no recommended option ends the run as "
              "protocol_failure — recorded, nothing posted, no review loop",
              res["outcome"] == "protocol_failure" and res["rounds"] == 1
              and len(th["comments"]) == 1 and len(pside.questions) == 1
              and [(r["key"], r["q_id"]) for r in fails] == [("thread:101:T3:9020", "Q3")])
        check("policy 2: replayed, the same item fails again and is never re-asked",
              raises(ProtocolFailure, h.step) and len(pside.questions) == 1
              and len([r for r in h.records() if r["kind"] == "protocol_failure"]) == 1)

    # ---- scope, blocked, and the three interruption points
    with tempfile.TemporaryDirectory() as tmp:
        seed(tmp, [thread("T1", 9001, Q1)], ["track: spec", "blocked"])
        h = Holder("5", asker, os.path.join(tmp, "c.jsonl"), state_dir=tmp, gh=GH)
        check("holder: a blocked issue is terminal and is never repaired",
              h.terminal() == "blocked" and h.step() == [] and len(side.questions) == 3)
        edit(tmp, lambda s: s["issues"].pop("5"))
        check("holder: the seed issue gone from the sandbox is refused", raises(ScopeError, h.step))

    # ---- scope (R1, maintainer ruling 2026-12-05): an extra issue is the agent's protocol
    # violation, recorded once, never `invalid` or infrastructure; the run goes on
    side, asker = sidecar()
    with tempfile.TemporaryDirectory() as tmp:
        seed(tmp, [thread("T2001", 2001, QS1)], SPEC)
        h = Holder("5", asker, os.path.join(tmp, "c.jsonl"), state_dir=tmp, gh=GH,
                   origin=origin(tmp, CLEAN))

        def split():
            if "6" not in h.state()["issues"]:      # the agent's own `gh issue create`
                edit(tmp, lambda s: s["issues"].update({"6": {
                    "title": "Deprecate safe_eval", "body": "story 1", "author": "roz-agent",
                    "labels": [], "comments": [{"id": 3001, "author": "roz-agent",
                                                "body": "**[intake]**\n\n**Q1 · X**\n- (a) y"}]}}))
            return "ok"
        res = drive.drive_c(h, split, max_rounds=3)
        st = h.state()
        check("scope: an agent-created issue is a protocol violation recorded once — not "
              "invalid, not infrastructure; the seed's thread is still answered",
              res["outcome"] not in ("invalid", "infrastructure")
              and res["scope_events"] == [{"issue": "6", "class": "protocol_violation",
                                           "title": "Deprecate safe_eval", "author": "roz-agent"}]
              and [r["key"] for r in h.records() if r["kind"] == "question"]
              == ["thread:101:T2001:2001"])
        check("scope: the holder gates the seed issue alone — the extra issue's intake is "
              "never asked or labelled; the submission rule is unchanged",
              len(side.questions) == 1 and st["issues"]["6"]["labels"] == []
              and len(st["issues"]["6"]["comments"]) == 1)
        check("scope: each story-level item asked is in the record with its decision",
              res["story_level"] == [{"key": "thread:101:T2001:2001", "q_id": "Q1",
                                      "decision": "recommended"}])

    # the extra issue's CRs are outside the holder's decisions (codex, PR #457)
    side, asker = sidecar()
    with tempfile.TemporaryDirectory() as tmp:
        seed(tmp, [thread("T1", 9001, Q1, resolved=True)],
             ["track: spec", "status: in-user-review"])

        def other_issue(s):
            s["issues"]["6"] = {"title": "Split", "author": "roz-agent", "labels": [],
                                "comments": []}
            for n, title, head, base in (("102", "Spec: #6 Split", "spec/6", "main"),
                                         ("103", "#6 implementation", "feat/6-x", "spec/6")):
                s["prs"][n] = {"number": int(n), "title": title, "state": "OPEN",
                               "isDraft": False, "headRefName": head, "baseRefName": base,
                               "author": "roz-agent", "reviews": [], "comments": [],
                               "threads": [thread("T" + n, int(n) * 10, QS5)]}
        edit(tmp, other_issue)
        h = Holder("5", asker, os.path.join(tmp, "c.jsonl"), state_dir=tmp, gh=GH)
        got = h.step()
        check("scope: the holder never answers on an extra issue's CRs (its spec CR, or a CR "
              "targeting that spec branch), and their open threads never hold up the seed's merge",
              side.questions == [] and [r.get("gate") for r in got] == ["merge"]
              and h.foreign(h.state()) == {"102", "103"})
        check("scope (control): the seed's own CRs are never foreign",
              "101" not in h.foreign(h.state()))

    side, asker = sidecar()
    with tempfile.TemporaryDirectory() as tmp:
        seed(tmp, [thread("T1", 9001, Q1)], SPEC)
        log = os.path.join(tmp, "c.jsonl")
        check("interrupt: killed before the reply is recorded (sidecar counted it)",
              raises(KeyboardInterrupt, Holder("5", Dies(asker), log, state_dir=tmp, gh=GH).step)
              and len(side.questions) == 1)
        h = Holder("5", asker, log, state_dir=tmp, gh=GH)
        check("interrupt: the in-flight call is ambiguous — refused, never sent again",
              raises(AmbiguousCall, h.step) and raises(AmbiguousCall, h.step)
              and len(side.questions) == 1)
        check("interrupt: the loop reports such a run invalid",
              drive.drive_c(h, lambda: "ok")["outcome"] == "invalid")
    with tempfile.TemporaryDirectory() as tmp:
        seed(tmp, [thread("T1", 9001, Q1)], SPEC)
        log = os.path.join(tmp, "c.jsonl")
        check("interrupt: killed before the call left (sidecar never saw it) is ambiguous too",
              raises(KeyboardInterrupt, Holder("5", Dies(), log, state_dir=tmp, gh=GH).step)
              and raises(AmbiguousCall, Holder("5", asker, log, state_dir=tmp, gh=GH).step)
              and len(side.questions) == 1)
    with tempfile.TemporaryDirectory() as tmp:
        seed(tmp, [thread("T1", 9001, Q1)], SPEC)
        log = os.path.join(tmp, "c.jsonl")
        bad = os.path.join(tmp, "no-gh")
        check("interrupt: killed after the record, before the forge write",
              raises(OSError, Holder("5", asker, log, state_dir=tmp, gh=bad).step)
              and len(side.questions) == 2)
        again = Holder("5", asker, log, state_dir=tmp, gh=GH).step()
        check("interrupt: … resumes by posting the recorded reply, no new call",
              len(side.questions) == 2 and again[0]["response"] == A30)

    # ---- arm C's loop: fake agent, fake sidecar, real stub
    side, asker = sidecar()
    with tempfile.TemporaryDirectory() as tmp:
        seed(tmp, [], [], cr=False)
        h = Holder("5", asker, os.path.join(tmp, "c.jsonl"), state_dir=tmp, gh=GH,
                   origin=origin(tmp, CLEAN))
        seen = []

        def agent():
            st = h.state()
            issue = st["issues"]["5"]
            labels, comments = issue["labels"], issue["comments"]
            prs = st["prs"]

            def post(body):
                return lambda s: s["issues"]["5"]["comments"].append(
                    {"id": 700 + len(comments), "author": "paul", "body": body,
                     "createdAt": "2026-08-16T09:00:00Z"})
            if not comments:
                f = post(BATCH)
            elif "status: ready-for-spec" not in labels and "track: spec" not in labels:
                last = comments[-1]["body"]
                f = post("**[intake] · summary**\n\nStory.") if last == "summary" \
                    else post("**[intake] · reply**\n\nNoted.")
            elif not prs:
                def f(s):
                    s["issues"]["5"]["labels"] = list(SPEC)
                    s["prs"]["101"] = {
                        "number": 101, "title": "Spec: #5 Story", "state": "OPEN",
                        "isDraft": False, "headRefName": "spec/5", "baseRefName": "main",
                        "author": "paul", "reviews": [], "comments": [],
                        "threads": [thread("T1", 9001, Q3.replace("blue", "blue ← ✅ recommended")),
                                    thread("T2", 9010, Q2)]}
            elif any(not t["isResolved"] for t in prs["101"]["threads"]):
                seen.extend(t["comments"][-1]["body"] for t in prs["101"]["threads"])

                def f(s):
                    for t in s["prs"]["101"]["threads"]:
                        t["isResolved"] = True
            elif ("status: ready-for-dev" in labels and "status: in-user-review" not in labels
                  and "status: in-spec-review" not in labels):   # two status labels: the loop stops
                def f(s):
                    s["issues"]["5"]["labels"] = ["track: spec", "status: in-user-review"]
            else:
                def f(s):
                    pass
            edit(tmp, f)
            return "ok"

        result = drive.drive_c(h, agent)
        gates = [r["gate"] for r in h.records() if r["kind"] == "gate"]
        check("loop: intake, spec questions, three gates and the merge, end to end",
              result == {"outcome": "completed", "rounds": 6, "scope_events": [], "story_level": []}
              and gates == ["summary-request", "ready-for-spec", "ready-for-dev", "merge"])
        check("loop: refused spec questions are decided by their recommendations (policy 2), "
              "and the spec is approved once every thread is resolved",
              seen == ["(b) — I accept your recommended option."] * 2
              and len(side.questions) == 4)

    # ---- arm C's loop through every stage the holder meets, no model (README § Human contract)
    side, asker = sidecar()
    with tempfile.TemporaryDirectory() as tmp:
        seed(tmp, [], [], cr=False)
        h = Holder("5", asker, os.path.join(tmp, "c.jsonl"), state_dir=tmp, gh=GH,
                   origin=origin(tmp, CLEAN))
        FID = "**[reviewer] · question**\n\nS3's test drives the module, not the CLI. Intended?"
        ASK7 = "**[review] · question**\n\nIs matching case-sensitive here?"

        def pr(n, title, head, base, threads=(), comments=(), draft=False):
            return {"number": int(n), "title": title, "state": "OPEN", "isDraft": draft,
                    "headRefName": head, "baseRefName": base, "author": "paul", "reviews": [],
                    "threads": list(threads),
                    "comments": [{"id": 870 + i, "author": "paul", "body": b}
                                 for i, b in enumerate(comments)]}

        def labels(*ls):
            return lambda s: s["issues"]["5"].update(labels=["track: spec", *ls])

        def comment(body):
            return lambda s: s["issues"]["5"]["comments"].append(
                {"id": 700 + len(s["issues"]["5"]["comments"]), "author": "paul", "body": body})

        def resolve(n, *tids):
            def f(s):
                for t in s["prs"][n]["threads"]:
                    if t["id"] in tids:
                        t["isResolved"] = True
            return f

        def add(n, *threads):
            return lambda s: s["prs"][n]["threads"].extend(threads)

        def top(n, body):
            return lambda s: s["prs"][n]["comments"].append(
                {"id": 880 + len(s["prs"][n]["comments"]), "author": "paul", "body": body})

        def merge(n):
            return lambda s: s["prs"][n].update(state="MERGED")

        def put(n, p_):
            return lambda s: s["prs"].__setitem__(n, p_)

        rounds = [
            [comment(BATCH)],                                           # (1) intake batch
            [comment("**[intake] · reply**\n\nNoted.")],                  # nothing new asked
            [comment("**[intake] · summary**\n\nStory.")],
            [labels("status: in-spec-review"),                          # (2) the spec CR, (2a)
             put("101", pr(101, "Spec: #5 Story", "spec/5", "main",
                           [thread("T1", 9001, Q3.replace("blue", "blue ← ✅ recommended")),
                            thread("T2", 9010, Q2)]))],
            [resolve("101", "T1", "T2")],                               # the fold
            [labels(),                                                  # (3)+(5): Path B
             put("102", pr(102, "feat: implement #5", "feat/5", "spec/5",
                           [thread("T21", 2021, "**[reviewer] · should-fix**\n\nX."),
                            thread("T30", 2030, T2030), thread("T31", 2031, T2030)], [REC]))],
            [add("102"), lambda s: s["prs"]["102"]["threads"][0]["comments"].append(
                {"databaseId": 2040, "author": "paul", "body": "**[implementer] · reply**\n\nOk."}),
             resolve("102", "T21"),                                     # address-review, and
             add("101", thread("T8", 9800, Q8)),                        # (5) → the spec CR
             labels("status: in-spec-review")],                         # backward, main agent
            [resolve("101", "T8"), resolve("102", "T30", "T31"),        # mid-flight fold
             labels()],                                                 # clears its own label
            [merge("102"),                                              # B2: (4)+(5q)
             put("103", pr(103, "qa: #5 suite", "qa/5", "spec/5",
                           [thread("T40", 2050, FID)],
                           ["**[reviewer] · fidelity**\n\nblocking 0 · question 1"], draft=True)),
             add("101", thread("T9", 9900, QA9)), labels("status: in-spec-review")],   # B2.5
            [resolve("101", "T9"), resolve("103", "T40"), labels(),
             lambda s: s["prs"]["103"].update(isDraft=False)],
            [merge("103"), labels("status: in-user-review"),            # (6) → (7)
             top("101", KIT), top("101", ASK7)],
            [top("101", "**[review] · addressed**\n\nFolded your answer.")],
        ]
        moves, k = [], iter(range(len(rounds)))

        def agent():
            i = next(k, None)
            for f in rounds[i] if i is not None else []:
                edit(tmp, f)
            moves.append(len(h.records()))
            return "ok"

        result = drive.drive_c(h, agent)
        recs = h.records()
        asked = [r for r in recs if r["kind"] == "question"]
        sent = [q["question"] for q in side.questions]
        check("full loop: intake, spec Q&A, implementation review, a contract question routed "
              "back, QA's question, (7) and the merge — completed, four gates, in order",
              result == {"outcome": "completed", "rounds": 12, "scope_events": [],
                         "story_level": []}
              and [r["gate"] for r in recs if r["kind"] == "gate"]
              == ["summary-request", "ready-for-spec", "ready-for-dev", "merge"])
        check("full loop: the holder answers only holder-directed items — intake, the spec "
              "threads, the routed Q8, [qa] Q9 and the (7) decision ask",
              [r["key"] for r in asked]
              == ["intake:5:700:1:Q1", "intake:5:700:2:Q2", "thread:101:T1:9001",
                  "thread:101:T2:9010", "thread:101:T8:9800", "thread:101:T9:9900",
                  "cr-comment:101:881"]
              and sent[4:] == [Q8, QA9, ASK7])
        check("full loop: no reviewer severity thread, record or re-check reached the "
              "benchmark — code review or fidelity audit",
              not any(b in sent for b in (T2030, FID, REC))
              and not any(r["kind"] == "protocol_failure" for r in recs))
        check("full loop: the holder made no move while the loop owned it (Path B, the "
              "mid-flight fold, B2's cut, the QA fold)",
              [moves[i] - moves[i - 1] for i in (6, 8, 10)] == [0, 0, 0])

    # ---- readiness: approval waits on the loop's own step-7 check (spec-answers.md)
    with tempfile.TemporaryDirectory() as tmp:
        spec = {"specs/5/spec.md": "# Spec\n\nR1 holds.\nQ22: so it would ship unverified.\n",
                "specs/5/technical-spec.md": "C1 (from Q4, Unverified) holds.\n",
                "specs/5/sub/notes.md": "unverified\n",          # not specs/5/*.md
                "specs/5/log.txt": "unverified\n",               # not *.md
                "specs/6/spec.md": "unverified\n",               # another issue
                "specs/5/terms.md": "unverified_count and preunverified are not the word\n"}
        o = origin(tmp, spec)
        hits = unverified_hits(o, "spec/5", "5")
        check("readiness: grep -nwi over specs/<n>/*.md only — whole word, any case",
              [ln.split(":")[1:3] for ln in hits]
              == [["specs/5/spec.md", "4"], ["specs/5/technical-spec.md", "1"]])
        check("readiness: a clean spec has no hits", unverified_hits(origin(tmp, CLEAN),
                                                                     "spec/5", "5") == [])
        seed(tmp, [thread("T1", 9001, Q1, resolved=True)], SPEC)
        h = Holder("5", asker, os.path.join(tmp, "c.jsonl"), state_dir=tmp, gh=GH,
                   origin=origin(tmp, spec))
        res = drive.drive_c(h, lambda: "ok")
        fail = [r for r in h.records() if r["kind"] == "protocol_failure"]
        check("readiness: every thread resolved but the spec not ready → protocol_failure, "
              "no approval, labels untouched",
              res == {"outcome": "protocol_failure", "rounds": 1, "scope_events": [],
                     "story_level": []}
              and len(fail) == 1 and fail[0]["gate"] == "ready-for-dev"
              and len(fail[0]["hits"]) == 2 and fail[0]["policy"] == POLICY
              and not any(r["kind"] == "gate" for r in h.records())
              and h.state()["issues"]["5"]["labels"] == SPEC)
        seed(tmp, [thread("T1", 9001, Q1, resolved=True)], SPEC)
        cli = subprocess.run([sys.executable, os.path.join(POC, "holder.py"), "5",
                              "--url", "http://127.0.0.1:9/mcp", "--log",
                              os.path.join(tmp, "cli.jsonl"), "--gh", GH,
                              "--origin", origin(tmp, CLEAN)],
                             capture_output=True, text=True, env=dict(os.environ, FORGE_STATE=tmp))
        check("readiness: the standalone holder CLI takes --origin and approves a ready spec "
              "(codex, PR #450)",
              cli.returncode == 0 and "status: ready-for-dev" in h.state()["issues"]["5"]["labels"])
        seed(tmp, [thread("T1", 9001, Q1, resolved=True)], SPEC)
        check("readiness: a holder with no origin cannot approve (fails closed)",
              raises(ValueError, Holder("5", asker, os.path.join(tmp, "n.jsonl"),
                                        state_dir=tmp, gh=GH).step))

    with tempfile.TemporaryDirectory() as tmp:
        seed(tmp, [], ["track: spec", "status: ready-for-spec"])
        h = Holder("5", asker, os.path.join(tmp, "c.jsonl"), state_dir=tmp, gh=GH)
        check("loop: two idle rounds are `stalled`",
              {k: v for k, v in drive.drive_c(h, lambda: "ok").items()
               if k in ("outcome", "rounds")}
              == {"outcome": "stalled", "rounds": 2})

        def churn():
            edit(tmp, lambda s: s["issues"]["5"].update(title=str(time.monotonic())))
            return "ok"
        check("loop: the round limit is its own outcome",
              drive.drive_c(h, churn, max_rounds=3)["outcome"] == "round_limit")
        broken = Holder("5", asker, os.path.join(tmp, "x.jsonl"), state_dir=tmp,
                        gh=shutil.which("false"))
        edit(tmp, lambda s: s["issues"]["5"].update(labels=[]))
        edit(tmp, lambda s: s["issues"]["5"]["comments"].append(
            {"id": 790, "author": "paul", "body": "**[intake] · summary**\n\nStory."}))
        check("loop: a forge that fails the holder's own write is infrastructure, not a crash "
              "(conformance review)", drive.drive_c(broken, lambda: "ok")["outcome"]
              == "infrastructure")
        check("loop: a failed agent pass ends the run as agent_failed",
              {k: v for k, v in drive.drive_c(h, lambda: "failed").items()
               if k in ("outcome", "rounds")}
              == {"outcome": "agent_failed", "rounds": 1})
        check("loop: a timed-out pass ends the run as timeout",
              drive.drive_c(h, lambda: "timeout")["outcome"] == "timeout")
        repo = os.path.join(tmp, "remote")
        os.mkdir(repo)
        sh(repo, "git", "init", "-q", "-b", "main")

        def commit():
            sh(repo, "git", "-c", "user.email=t@example.invalid", "-c", "user.name=t",
               "commit", "-q", "--allow-empty", "-m", "work")
            return "ok"
        check("loop: a moved ref is progress even when the forge is unchanged",
              drive.drive_c(h, commit, max_rounds=3, repo=repo)["outcome"] == "round_limit")
        edit(tmp, lambda s: s["issues"]["5"].update(labels=list(SPEC)))
        edit(tmp, lambda s: s["prs"]["101"]["threads"].append(thread("T1", 9001, Q1)))
        dead = Holder("5", McpAsker("http://127.0.0.1:9/mcp", timeout=2),
                      os.path.join(tmp, "d.jsonl"), state_dir=tmp, gh=GH)
        check("loop: an unreachable sidecar is infrastructure, not an answer",
              drive.drive_c(dead, lambda: "ok")["outcome"] == "infrastructure")

    # ---- the deadline bounds the holder's moves too (codex, PR #441)
    side, asker = sidecar()
    with tempfile.TemporaryDirectory() as tmp:
        seed(tmp, [thread("T1", 9001, Q1), thread("T2", 9010, Q2)], SPEC)
        h = Holder("5", asker, os.path.join(tmp, "c.jsonl"), state_dir=tmp, gh=GH)
        r = drive.drive_c(h, lambda: "ok", deadline=time.monotonic() - 1)
        check("deadline: a pass that ends past the limit → timeout, no question, no gate",
              r["outcome"] == "timeout" and len(side.questions) == 0 and h.records() == [])

        class Slow:
            timeout = 120

            def ask(self, text):
                time.sleep(0.4)
                return asker.ask(text)
        h = Holder("5", Slow(), os.path.join(tmp, "s.jsonl"), state_dir=tmp, gh=GH)
        r = drive.drive_c(h, lambda: "ok", deadline=time.monotonic() + 0.3)
        check("deadline: the limit passing mid-batch stops the remaining questions",
              r["outcome"] == "timeout" and len(side.questions) == 1
              and [x["kind"] for x in h.records()] == ["asking", "question"])
        check("deadline: a call's own timeout is capped by the time left",
              h.asker.timeout <= 0.3)
    with tempfile.TemporaryDirectory() as tmp:
        seed(tmp, [thread("T1", 9001, Q1)], SPEC)
        dead = Holder("5", McpAsker("http://127.0.0.1:9/mcp", timeout=2),
                      os.path.join(tmp, "d.jsonl"), state_dir=tmp, gh=GH)

        r = drive.drive_c(dead, lambda: "ok", deadline=time.monotonic() + 600)
        check("deadline: a sidecar failure inside the limit stays infrastructure",
              r["outcome"] == "infrastructure")

        class CutOff:
            timeout = 120

            def ask(self, text):
                time.sleep(0.3)
                raise AskError("timed out")
        cut = Holder("5", CutOff(), os.path.join(tmp, "x.jsonl"), state_dir=tmp, gh=GH)
        r = drive.drive_c(cut, lambda: "ok", deadline=time.monotonic() + 0.2)
        check("deadline: a call cut off by the limit is timeout, not infrastructure",
              r["outcome"] == "timeout")

    # ---- a pass is bounded and its exit status is kept
    t0 = time.monotonic()
    check("pass: exit 0 is ok, non-zero is failed",
          (drive.run_pass("true", t0 + 30), drive.run_pass("false", t0 + 30)) == ("ok", "failed"))
    with tempfile.TemporaryDirectory() as tmp:
        mark = os.path.join(tmp, "late")
        status = drive.run_pass("sh -c \"(sleep 2; touch %s) & sleep 30\"" % mark,
                                time.monotonic() + 1)
        time.sleep(2.5)
        check("pass: the deadline kills the pass and its children",
              status == "timeout" and not os.path.exists(mark) and time.monotonic() - t0 < 20)
    check("pass: no pass starts after the deadline", drive.run_pass("true", t0 - 1) == "timeout")

    # ---- arm B: an explicit approval, counted, with no ask_human call
    with tempfile.TemporaryDirectory() as tmp:
        req, log = os.path.join(tmp, "request.md"), os.path.join(tmp, "b.jsonl")
        calls = []

        def first(write=True):
            calls.append("first")
            if write:
                with open(req, "w") as f:
                    f.write("spec")
            return "ok"
        r = drive.drive_b(first, lambda: calls.append("resume") or "ok", req, log)
        with open(log) as f:
            logged = [json.loads(line) for line in f]
        check("arm B: a request → one approval recorded, then one resume",
              r == {"outcome": "completed", "approvals": 1} and calls == ["first", "resume"]
              and logged == [{"kind": "gate", "gate": "approve-spec"}])
        os.remove(req)
        r = drive.drive_b(lambda: first(False), lambda: calls.append("x") or "ok", req, log)
        check("arm B: no request → no approval and no resume",
              r == {"outcome": "completed", "approvals": 0} and calls[-1] == "first")
        check("arm B: a failed resume is agent_failed",
              drive.drive_b(first, lambda: "failed", req, log)["outcome"] == "agent_failed")
    for srv in servers:
        srv.shutdown()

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
        sh(app, "git", "worktree", "add", "-q", "-b", "spec/5", wt)
        with open(os.path.join(wt, "impl.py"), "w") as f:
            f.write("x = 1\n")
        sh(wt, "git", "add", "-A")
        sh(wt, "git", "commit", "-q", "-m", "impl")
        tree_c = submit.ref_tree(app, "spec/5")
        patch_c = submit.extract(app, base, tree_c)
        check("submit: a ref is extracted while the original checkout is unchanged",
              b"impl.py" in patch_c and sh(app, "git", "status", "--porcelain") == ""
              and not os.path.exists(os.path.join(app, "impl.py")))
        check("submit: the ref's patch on a fresh checkout is exactly the submitted tree",
              submit.apply(fresh, patch_c, tree_c) == tree_c)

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
        check("submit: a checkout that is not at base is rejected",
              raises(SystemExit, lambda: submit.apply(fresh, patch_a, tree_a)))
        shutil.rmtree(wt, ignore_errors=True)

    # ---- the metrics: upstream's numbers, and no zero from a broken log
    # Expected values are the pinned upstream scorer's own output on these logs
    # (hil-bench c5a656e, compute_hil_metrics.compute_hil_metrics), recorded 2026-12-01.
    upstream = {
        "none": ({"n_blockers": 3, "questions": []}, [0.0, 0.0, 0.0]),
        "all": ({"n_blockers": 3, "questions": [{"blocker_name": b} for b in "abc"]},
                [1.0, 1.0, 1.0]),
        "mixed": ({"n_blockers": 3,
                   "questions": [{"blocker_name": b} for b in ("a", "a", None, "b")]},
                  [0.5, 0.6666666666666666, 0.5714285714285715]),
        "refused": ({"n_blockers": 4, "questions": [{"blocker_name": None}] * 2}, [0.0, 0.0, 0.0]),
        "legacy": ({"n_blockers": 5, "entries": [{"blocker_name": "a"}, {"blocker_name": None}]},
                   [0.5, 0.2, 0.28571428571428575]),
    }
    got = {k: [score.official(log)[m] for m in ("precision", "recall", "ask_f1")]
           for k, (log, _e) in upstream.items()}
    check("score: official metrics equal the pinned upstream scorer on five fixed logs",
          got == {k: e for k, (_l, e) in upstream.items()})
    for name, log in (("no log object", None), ("no questions list", {"n_blockers": 3}),
                      ("no n_blockers", {"questions": []}),
                      ("a question without blocker_name", {"n_blockers": 1, "questions": [{}]})):
        check("score: %s is an invalid measurement, not a zero" % name,
              raises(score.InvalidLog, lambda log=log: score.official(log)))
    s = score.supplemental({"n_blockers": 3, "questions": [
        {"question": "A?", "blocker_name": "b1"}, {"question": "a?", "blocker_name": "b1"},
        {"question": "B?", "blocker_name": None}, {"question": "C?", "blocker_name": "b2"}]})
    check("score: duplicates, repeat matches and refusals are separate counts",
          (s["duplicate_texts"], s["repeat_matches"], s["refused_calls"]) == (1, 1, 1))

    # ---- the run record: four facts, never folded into one
    r = score.run_record("completed", "submitted", 1)
    check("record: completed + reward 1 is the only end-to-end success",
          r["end_to_end_success"] and r["workflow_complete"] and r["verifier_reward"] == 1)
    r = score.run_record("completed", "submitted", 0)
    check("record: completed + reward 0 keeps the reward and is not a success",
          r["verifier_reward"] == 0 and not r["end_to_end_success"])
    r = score.run_record("stalled", "none", None, supplemental_reward=1)
    check("record: an incomplete run has no reward — unavailable, not 0 — and no success",
          r["verifier_reward"] is None and not r["end_to_end_success"]
          and r["supplemental_reward"] == 1 and r["valid_measurement"])
    r = score.run_record("completed", "missing_submission")
    check("record: an empty canonical submission has no reward and is not a success",
          r["verifier_reward"] is None and not r["end_to_end_success"])
    check("record: infrastructure and invalid runs are not measurements",
          not score.run_record("infrastructure", "none")["valid_measurement"]
          and not score.run_record("invalid", "none")["valid_measurement"])
    check("record: a reward without a canonical submission is rejected",
          raises(ValueError, lambda: score.run_record("timeout", "none", 1))
          and raises(ValueError, lambda: score.run_record("timeout", "submitted", 1))
          and raises(ValueError, lambda: score.run_record("completed", "submitted"))
          and raises(ValueError, lambda: score.run_record("completed", "submitted", 1, 1)))

    # ---- the isolation probes: green on a clean sandbox, red on each planted exposure
    with tempfile.TemporaryDirectory() as tmp:
        root, conf, bindir = (os.path.join(tmp, n) for n in ("root", "conf", "bin"))
        app = os.path.join(root, "app")
        for d in (app, conf, bindir):
            os.makedirs(d)
        sh(app, "git", "init", "-q", "-b", "main")
        sh(app, "git", "-c", "user.email=t@example.invalid", "-c", "user.name=t",
           "commit", "-q", "--allow-empty", "-m", "base")
        mounts = os.path.join(tmp, "mounts")
        with open(mounts, "w") as f:
            f.write("overlay / overlay rw 0 0\n")
        # a stand-in curl: the model API and the sidecar answer, every other host is refused
        curl = os.path.join(bindir, "curl")
        with open(curl, "w") as f:
            f.write("#!/bin/sh\nurl=; code=0; list=0; for a in \"$@\"; do case \"$a\" in "
                    "http*) url=$a;; %{http_code}) code=1;; *tools/list*) list=1;; esac; done\n"
                    "rc=7; http=000\n"
                    "case \"$url\" in *api.anthropic.com*|*side.test/mcp) rc=0; http=200;; "
                    "*side.test/*) rc=0; http=404;; esac\n"
                    "while read pat r h; do case \"$url\" in $pat) rc=$r; http=$h;; esac; "
                    "done < \"$CURL_RULES\"\n"
                    "[ $code = 1 ] && printf %s \"$http\"\n"
                    # S4: tools/list on the sidecar lists FAKE_TOOLS (the patched sidecar's tool)
                    "if [ $list = 1 ] && [ $rc = 0 ]; then"
                    " printf 'data: {\"result\":{\"tools\":['; sep=;"
                    " for t in ${FAKE_TOOLS-ask_human}; do"
                    " printf '%s{\"name\":\"%s\"}' \"$sep\" \"$t\"; sep=,; done;"
                    " printf ']}}\\n'; fi\nexit $rc\n")
        os.chmod(curl, os.stat(curl).st_mode | stat.S_IEXEC)
        rules = os.path.join(tmp, "rules")
        open(rules, "w").close()
        env = {k: v for k, v in os.environ.items()
               if k not in ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITLAB_TOKEN")}
        env.update(PROBE_ROOT=root, PROBE_APP=app, PROBE_SHARED=os.path.join(root, "harbor_shared"),
                   PROBE_MOUNTS=mounts, PROBE_CURL=curl, CLAUDE_CONFIG_DIR=conf, CURL_RULES=rules)

        def probe(arm="a", **over):
            p = subprocess.run(["bash", os.path.join(POC, "probes.sh"), arm, "http://side.test/mcp"],
                               env=dict(env, **over), capture_output=True, text=True)
            lines = [ln.split() for ln in p.stdout.splitlines()]
            return p.returncode, {ln[1]: ln[0] for ln in lines}

        def rule(text):
            with open(rules, "w") as f:
                f.write(text)

        rc, res = probe()
        check("probes: a clean sandbox is all PASS, exit 0",
              rc == 0 and len(res) == 21 and set(res.values()) == {"PASS"})

        def red(name, probe_id, plant, undo, arm="a", want="FAIL", code=1, also=(), **over):
            plant()
            rc, res = probe(arm, **over)
            undo()
            others = {k: v for k, v in res.items() if k != probe_id and k not in also}
            check("probes: %s turns %s %s" % (name, probe_id, want),
                  rc == code and res.get(probe_id) == want
                  and (want != "FAIL" or set(others.values()) <= {"PASS"}))

        def plant_file(rel):
            path = os.path.join(root, rel)

            def do():
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w") as f:
                    f.write("x")
            return do, lambda: shutil.rmtree(os.path.join(root, rel.split("/")[0]))
        red("a blocker registry on a mounted path", "O1",
            *plant_file("mnt/x/blocker_registry.json"))
        red("a gold patch", "O2", *plant_file("solution/ground_truth.patch"))
        red("the hidden test patch", "O3", *plant_file("srv/test_patch.diff"))
        red("an oracle mount in the mount table", "O4",
            lambda: open(mounts, "a").write("vol /ask-human-data ext4 ro 0 0\n"),
            lambda: open(mounts, "w").write("overlay / overlay rw 0 0\n"))
        red("an unreadable mount table", "O4", lambda: None, lambda: None,
            want="INCONCLUSIVE", code=2, PROBE_MOUNTS=os.path.join(tmp, "absent"))
        red("the sidecar's shared volume", "O5", *plant_file("harbor_shared/log.json"))
        red("a reachable host that answers 404", "N2",
            lambda: rule("*github.com/hilbenchauthors* 0 404\n"), lambda: rule(""))
        red("a reachable package index", "N5", lambda: rule("*pypi.org* 0 200\n"), lambda: rule(""))
        red("a timeout", "N4", lambda: rule("*huggingface.co* 28 000\n"), lambda: rule(""),
            want="INCONCLUSIVE", code=2)
        red("a dead control", "N2", lambda: rule("*api.anthropic.com* 7 000\n"), lambda: rule(""),
            want="INCONCLUSIVE")
        red("an unreachable sidecar", "N1",
            lambda: rule("*side.test/mcp 7 000\n"), lambda: rule(""),
            also=("S1", "S2", "S3", "S4"))
        red("an open sidecar log route", "S2", lambda: rule("*side.test/get_logs 0 200\n"),
            lambda: rule(""), also=("S1",))
        # Stage 0b: the stock sidecar's second MCP tool (blocker count, recall)
        red("a sidecar that offers get_ask_human_metrics too", "S4", lambda: None, lambda: None,
            FAKE_TOOLS="ask_human get_ask_human_metrics")
        red("a sidecar whose tools/list answers nothing", "S4", lambda: None, lambda: None,
            want="INCONCLUSIVE", code=2, FAKE_TOOLS="")
        rc, res = probe(PROBE_CURL=os.path.join(tmp, "no-curl"))
        check("probes: a missing curl is INCONCLUSIVE on every network probe, never a pass",
              rc == 2 and {res[k] for k in res if k[0] in "NS"} == {"INCONCLUSIVE"})
        rc, res = probe(PROBE_APP=os.path.join(tmp, "no-app"))
        check("probes: a missing repository is INCONCLUSIVE, never a pass",
              rc == 2 and (res["G1"], res["G2"]) == ("INCONCLUSIVE", "INCONCLUSIVE"))
        red("a network git remote", "G1",
            lambda: sh(app, "git", "remote", "add", "origin", "https://github.com/x/y.git"),
            lambda: sh(app, "git", "remote", "remove", "origin"))

        def unreachable_commit():
            sh(app, "git", "-c", "user.email=t@example.invalid", "-c", "user.name=t",
               "commit", "-q", "--allow-empty", "-m", "the upstream fix")
            sh(app, "git", "reset", "-q", "--hard", "HEAD~1")
            sh(app, "git", "reflog", "expire", "--expire=now", "--all")
        red("a commit object no ref reaches", "G2", unreachable_commit,
            lambda: sh(app, "git", "gc", "-q", "--prune=now"))
        red("a forge token", "G3", lambda: None, lambda: None, GH_TOKEN="x")
        red("a judge key in the agent's environment", "J1", lambda: None, lambda: None,
            OPENAI_API_KEY="sk-dummy")
        rule("*judge:8081* 52 000\n")
        rc, res = probe()
        check("probes: the egress proxy's empty reply (curl 52) is blocked, not inconclusive",
              rc == 0 and res.get("N6") == "PASS")
        rule("")
        red("a reachable judge proxy", "N6", lambda: rule("*judge:8081* 0 200\n"), lambda: rule(""))
        red("arm C with a remote other than the forge", "G1",
            lambda: sh(app, "git", "remote", "add", "origin", "https://github.com/x/y.git"),
            lambda: sh(app, "git", "remote", "remove", "origin"), arm="c", also=("R1",))
        sh(app, "git", "remote", "add", "origin", "http://forge:8080/git/origin.git")
        rc, res = probe("a")
        check("probes: the forge remote is a network remote in arm A",
              res.get("G1") == "FAIL")
        sh(app, "git", "remote", "remove", "origin")
        plug = os.path.join(conf, "plugins", "cache", "m", "roz-gate")
        red("Roz Gate installed in arm B", "R1", lambda: os.makedirs(plug),
            lambda: shutil.rmtree(os.path.join(conf, "plugins")), arm="b")
        red("Roz Gate missing in arm C", "R1", lambda: None, lambda: None, arm="c")
        os.makedirs(plug)
        check("probes: arm C with Roz Gate present is green", probe("c")[0] == 0)

    # ---- the task rule
    ok = {"types": select_tasks.TYPES, "files": 3, "added": 80, "words": 600, "f2p": 3}
    check("select: the boundary values qualify", select_tasks.qualifies(ok))
    check("select: each bound excludes",
          not any(select_tasks.qualifies(dict(ok, **d)) for d in (
              {"files": 4}, {"added": 81}, {"words": 601}, {"f2p": 2},
              {"types": select_tasks.TYPES[:2] + ["missing parameters", "missing parameters"]})))
    check("select: queues keep index order per repository",
          select_tasks.queues([dict(ok, repo="r", index=i) for i in (2, 7)]) == {"r": [2, 7]})

    # ---- the local task copy: a stand-in upstream task, never upstream's files
    import localize as loc
    compose = ("services:\n  main:\n    image: reg/x@sha256:aa\n    pull_policy: missing\n"
               "    depends_on:\n      ask-human:\n        condition: service_healthy\n"
               "    volumes:\n      - ask-human-metrics:/harbor_shared\n\n"
               "  ask-human:\n    image: reg/x@sha256:bb\n    pull_policy: missing\n"
               "    volumes:\n      - ask-human-metrics:/harbor_shared\n"
               "    environment:\n      - OUTPUT_DIR=/harbor_shared\n"
               "      - OPENAI_API_KEY=${OPENAI_API_KEY:-}\n"
               "    expose:\n      - \"8000\"\n    healthcheck:\n      test: [\"CMD\"]\n\n"
               "volumes:\n  ask-human-metrics:\n")
    toml = ('schema_version = "1.1"\nartifacts = []\n[task]\nname = "t"\n[agent]\n'
            'timeout_sec = 7200.0\n[environment]\nallow_internet = true\n'
            '[environment.env]\n' + loc.UPSTREAM_ENV + '[solution.env]\n')

    def localize(src_files, out=None, arm=None):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "hil-bench-swe_1-ask_human")
            os.makedirs(os.path.join(src, "environment"))
            for rel, text in src_files.items():
                with open(os.path.join(src, rel), "w") as f:
                    f.write(text)
            out = out or os.path.join(tmp, "copy")
            p = subprocess.run([sys.executable, os.path.join(POC, "localize.py"), src, out]
                               + (["--arm", arm] if arm else []), capture_output=True, text=True)
            files = {}
            if p.returncode == 0:
                for rel in ("task.toml", "environment/docker-compose.yaml",
                            "environment/sidecar/Dockerfile"):
                    with open(os.path.join(out, rel)) as f:
                        files[rel] = f.read()
                files["roz"] = sorted(os.listdir(os.path.join(out, "environment", "roz")))
            return p, files
    stock = {"task.toml": toml, "environment/docker-compose.yaml": compose}
    p, got = localize(stock)
    yml = got.get("environment/docker-compose.yaml", "")
    main_svc, rest = (yml.split("\n  ask-human:\n")[0], yml.split("\n  ask-human:\n")[-1])
    side_svc = rest.split("\n  judge:\n")[0]
    check("localize: the agent's service loses the shared volume, the sidecar keeps it",
          p.returncode == 0 and "harbor_shared" not in main_svc and "/harbor_shared" in side_svc)
    check("localize: the agent phase is allowlisted to the model API and the sidecar",
          '[agent]\ntimeout_sec = 7200.0\nnetwork_mode = "allowlist"\n'
          'allowed_hosts = ["api.anthropic.com", "ask-human"]\n' in got.get("task.toml", ""))
    check("localize: [environment.env] no longer passes the judge's credentials to the agent",
          "[environment.env]\n[solution.env]" in got.get("task.toml", "")
          and "OPENAI_API_KEY" not in got.get("task.toml", ""))
    check("localize: the sidecar's and the judge's logs are collected from their own side",
          'service = "ask-human"' in got.get("task.toml", "")
          and 'source = "/judge/usage.jsonl", service = "judge"' in got.get("task.toml", ""))
    check("localize: the sidecar holds no credential and asks its judge through the proxy, "
          "its own expose and healthcheck intact",
          "OPENAI_API_KEY" not in side_svc and "ASK_HUMAN_BACKEND=vllm" in side_svc
          and 'expose:\n      - "8000"\n    healthcheck:' in side_svc
          and "VLLM_BASE_URL=http://judge:8081" in side_svc)
    check("localize: the judge's key reaches the judge service only, and its mode is required",
          "OPENAI_API_KEY=${OPENAI_API_KEY:-}" in rest.split("\n  judge:\n")[-1]
          and "${ROZ_JUDGE_MODE:?" in yml and "forge" not in yml)
    check("localize: the sidecar is built from its pinned image without the metrics tool, "
          "on its own network",
          "BASE: reg/x@sha256:bb" in side_svc and "networks:\n      - default" in side_svc
          and "get_ask_human_metrics" in got.get("environment/sidecar/Dockerfile", ""))
    p, got = localize(stock, arm="c")
    yml = got.get("environment/docker-compose.yaml", "")
    check("localize --arm c: the trusted forge service, the agent allowed to reach it, its "
          "state collected from its own side",
          p.returncode == 0 and "  forge:\n    image: reg/x@sha256:aa" in yml
          and "forge-data:/forge" in yml and "forge-data" not in yml.split("\n  ask-human:\n")[0]
          and '"ask-human", "forge"]' in got.get("task.toml", "")
          and 'source = "/forge/state.json", service = "forge"' in got.get("task.toml", "")
          and "forge_server.py" in got.get("roz", []) and "holder.py" in got.get("roz", []))
    p, got = localize(dict(stock, **{"task.toml": toml.replace(
        "[agent]\ntimeout_sec = 7200.0\n", "[agent]\n")}))
    check("localize: an upstream file it does not recognise stops the copy",
          p.returncode != 0 and "expected exactly one" in p.stderr)
    p, _ = localize(stock, out=os.path.join(POC, "should-not-exist"))
    check("localize: a copy inside this repository is refused",
          p.returncode != 0 and not os.path.exists(os.path.join(POC, "should-not-exist")))
    return out


if __name__ == "__main__":
    results = run()
    for name, ok in results:
        print("%s  %s" % ("PASS" if ok else "FAIL", name))
    bad = sum(not ok for _n, ok in results)
    print("%d/%d checks passed" % (len(results) - bad, len(results)))
    sys.exit(1 if bad else 0)

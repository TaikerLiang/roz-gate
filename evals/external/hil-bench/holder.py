#!/usr/bin/env python3
"""The simulated gate holder for arm C (#439) — deterministic, no model.

    python3 holder.py <issue> --url http://ask-human:8000/mcp --log calls.jsonl

One `step()` is the human's move after an agent pass, read off the forge
stub's state ($FORGE_STATE/state.json) and written through the stub's `gh`:

1. **Answer** — every thread that asks the holder gets one `ask_human` call
   carrying the asking comment's body unchanged, and the reply posted
   unchanged in that thread. Nothing is split, merged, reworded, retried or
   inferred; a refusal is posted like any other reply.
2. **Approve** — with nothing left to answer: `status: in-spec-review` and
   every spec-CR thread resolved → apply `status: ready-for-dev`;
   `status: in-user-review` and nothing unheard → merge the spec CR.

The holder never opens a thread, never comments on its own and never repairs
a `blocked` issue. README.md § Human contract is the protocol; this file is
its only implementation.
"""

import argparse
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from askhuman import IRRELEVANT, McpAsker  # noqa: E402

AGENT = re.compile(r"^\*\*\[[^\]]+\]")                      # an agent comment opens with a marker
QUESTION_ITEM = re.compile(r"^\*\*\[[^\]]+\] · (Q\d+) · ")   # next-stage-path-a.md § A3
TO_HOLDER = "· question"                                    # tip.md: `· question` to you
STATUS = "status: "


def first_line(body):
    return (body or "").strip().splitlines()[0] if (body or "").strip() else ""


def is_agent(comment):
    return bool(AGENT.match(first_line(comment.get("body"))))


def asks_holder(thread):
    """An unresolved thread whose last comment is an agent's question to the holder."""
    comments = thread.get("comments") or []
    if thread.get("isResolved") or not comments or not is_agent(comments[-1]):
        return False
    line = first_line(comments[-1]["body"])
    return bool(QUESTION_ITEM.match(line)) or TO_HOLDER in line


def unheard(thread):
    """An unresolved thread whose last word is the holder's — the loop's move, not ours."""
    comments = thread.get("comments") or []
    return not thread.get("isResolved") and bool(comments) and not is_agent(comments[-1])


class Holder:
    def __init__(self, issue, asker, log_path, state_dir=None, gh="gh"):
        self.issue, self.asker, self.log_path, self.gh = str(issue), asker, log_path, gh
        self.state_dir = state_dir or os.environ["FORGE_STATE"]

    # ---- reads: the stub's state file; writes: the stub's gh
    def state(self):
        with open(os.path.join(self.state_dir, "state.json"), encoding="utf-8") as f:
            return json.load(f)

    def _gh(self, *args):
        env = dict(os.environ, FORGE_STATE=self.state_dir)
        subprocess.run([self.gh, *args], env=env, check=True, capture_output=True, text=True)

    def records(self):
        if not os.path.exists(self.log_path):
            return []
        with open(self.log_path, encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]

    def _record(self, rec):
        rec = dict(rec, seq=len(self.records()) + 1)
        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec

    def spec_cr(self, st):
        title = "Spec: #%s " % self.issue                    # next-stage-path-a.md § A5
        found = [(n, pr) for n, pr in st.get("prs", {}).items()
                 if (pr.get("title") or "").startswith(title)]
        return found[-1] if found else (None, None)

    def terminal(self):
        st = self.state()
        labels = st["issues"][self.issue].get("labels", [])
        _n, cr = self.spec_cr(st)
        if cr and cr.get("state") == "MERGED":
            return "merged"
        if any(lb in ("blocked", STATUS + "blocked") for lb in labels):
            return "blocked"
        return None

    # ---- the move
    def step(self):
        """The holder's move; returns the records it wrote ([] = nothing to do)."""
        if self.terminal():
            return []
        st, done = self.state(), []
        asked = {(r["pr"], r["thread"], r["comment_id"]): r
                 for r in self.records() if r["kind"] == "question"}
        for n, pr in sorted(st.get("prs", {}).items()):
            if pr.get("state") != "OPEN":
                continue
            for th in pr.get("threads", []):
                if not asks_holder(th):
                    continue
                last = th["comments"][-1]
                key = (n, th.get("id"), last["databaseId"])
                rec = asked.get(key)
                if rec is None:          # one call per asking comment — a resume replays the log
                    response = self.asker.ask(last["body"])
                    m = QUESTION_ITEM.match(first_line(last["body"]))
                    rec = self._record({"kind": "question", "pr": n, "thread": th.get("id"),
                                        "comment_id": last["databaseId"],
                                        "q_id": m.group(1) if m else None,
                                        "sent": last["body"], "response": response,
                                        "refused": response.strip() == IRRELEVANT})
                repo = "%s/%s" % (st["repo"]["owner"], st["repo"]["name"])
                self._gh("api", "-X", "POST",
                         "repos/%s/pulls/%s/comments/%s/replies" % (repo, n, last["databaseId"]),
                         "-f", "body=" + rec["response"])
                done.append(rec)
        if done:
            return done
        labels = st["issues"][self.issue].get("labels", [])
        n, cr = self.spec_cr(st)
        if not cr or cr.get("state") != "OPEN":
            return []
        threads = cr.get("threads", [])
        if (STATUS + "in-spec-review" in labels and STATUS + "ready-for-dev" not in labels
                and all(t.get("isResolved") for t in threads)):
            self._gh("issue", "edit", self.issue, "--add-label", STATUS + "ready-for-dev")
            return [self._record({"kind": "gate", "gate": "ready-for-dev"})]
        open_threads = [t for pr in st["prs"].values() if pr.get("state") == "OPEN"
                        for t in pr.get("threads", [])]
        if STATUS + "in-user-review" in labels and not any(unheard(t) for t in open_threads):
            self._gh("pr", "merge", n)
            return [self._record({"kind": "gate", "gate": "merge", "pr": n,
                                  "head": cr.get("headRefName")})]
        return []


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("issue")
    ap.add_argument("--url", required=True, help="the ask_human MCP endpoint")
    ap.add_argument("--log", required=True, help="the call log (JSONL, appended)")
    ap.add_argument("--gh", default="gh")
    a = ap.parse_args()
    holder = Holder(a.issue, McpAsker(a.url), a.log, gh=a.gh)
    for rec in holder.step():
        print(json.dumps({k: rec[k] for k in ("seq", "kind") if k in rec}))
    print(json.dumps({"terminal": holder.terminal()}))


if __name__ == "__main__":
    main()

"""Shared by test_policy.py and test_holder.py (#479): the replay forge stub
(`evals/replay/forge-stub/gh`, the one #439 uses) seeded with one issue, its
spec CR and a spec branch, and arm C's trusted holder on it. Invented text,
no model, no network.
"""

import json
import os
import subprocess
from pathlib import Path

from holder import Holder

# not from SPEC_EVAL_DIR: a mutant copy has no repository around it
GH = Path(__file__).resolve().parents[3] / "replay" / "forge-stub" / "gh"
IN_REVIEW = ["track: spec", "status: in-spec-review"]


def git(cwd, *args):
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
    subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True)


class Forge:
    def __init__(self, root, dialogue, labels=IN_REVIEW, comments=(), spec="# Spec\n\nR1 holds.\n"):
        self.root = Path(root)
        self.root.mkdir()
        pr = {
            "number": 101,
            "title": "Spec: #5 Story",
            "state": "OPEN",
            "isDraft": False,
            "headRefName": "spec/5",
            "baseRefName": "main",
            "author": "agent",
            "threads": [],
            "reviews": [],
            "comments": [],
        }
        issue = {
            "title": "Story",
            "body": "Stack the boxes.",
            "author": "agent",
            "assignees": [],
            "labels": list(labels),
            "createdAt": "2026-12-16T09:00:00Z",
            "comments": [],
        }
        self.save(
            {
                "repo": {"owner": "acme", "name": "demo"},
                "agent_login": "agent",
                "issues": {"5": issue},
                "prs": {"101": pr},
            }
        )
        for body in comments:
            self.comment(body)
        work = self.root / "work"
        (work / "specs" / "5").mkdir(parents=True)
        (work / "specs" / "5" / "spec.md").write_text(spec)
        git(work, "init", "-q", "-b", "spec/5")
        git(work, "add", "-A")
        git(work, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "spec")
        self.log = self.root / "holder.jsonl"
        self.holder = Holder(
            "5",
            dialogue,
            str(self.log),
            state_dir=str(self.root),
            gh=str(GH),
            origin=str(work),
        )

    def state(self):
        return json.loads((self.root / "state.json").read_text())

    def save(self, state):
        (self.root / "state.json").write_text(json.dumps(state))

    def edit(self, change):
        state = self.state()
        change(state)
        self.save(state)

    def comment(self, body):
        """The agent's comment on the issue (intake)."""

        def change(state):
            comments = state["issues"]["5"]["comments"]
            comments.append(
                {
                    "id": 700 + len(comments),
                    "author": "agent",
                    "body": body,
                    "createdAt": "2026-12-16T09:00:00Z",
                }
            )

        self.edit(change)

    def ask_on_thread(self, thread, body):
        """The agent's comment on a review thread of the spec CR."""

        def change(state):
            threads = state["prs"]["101"]["threads"]
            found = next((t for t in threads if t["id"] == thread), None)
            if found is None:
                found = {"id": thread, "isResolved": False, "comments": []}
                threads.append(found)
            found["comments"].append(
                {
                    "databaseId": 9000 + 100 * threads.index(found) + len(found["comments"]),
                    "author": "agent",
                    "body": body,
                    "createdAt": "2026-12-16T09:00:00Z",
                }
            )

        self.edit(change)

    def resolve(self, thread):
        def change(state):
            for t in state["prs"]["101"]["threads"]:
                t["isResolved"] = t["isResolved"] or t["id"] == thread

        self.edit(change)

    def replies(self, thread):
        """What the holder posted on a thread: every comment not the agent's."""
        found = [t for t in self.state()["prs"]["101"]["threads"] if t["id"] == thread]
        return [c["body"] for c in found[0]["comments"] if not c["body"].startswith("**[")]

    def labels(self):
        return self.state()["issues"]["5"]["labels"]

    def step(self):
        """One holder move; the exception when it is blocked."""
        try:
            return self.holder.step()
        except Exception as error:
            if type(error).__name__ != "Blocked":
                raise
            return error

    def records(self, kind):
        return [r for r in self.holder.records() if r["kind"] == kind]

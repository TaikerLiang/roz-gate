#!/usr/bin/env python3
"""The simulated gate holder for arm C (#439) — deterministic, no model.

    python3 holder.py <issue> --url http://ask-human:8000/mcp --log calls.jsonl

One `step()` is the human's move after an agent pass, read off the forge
stub's state ($FORGE_STATE/state.json) and written through the stub's `gh`.
README.md § Human contract is the protocol; this file is its only
implementation. In order, the first that applies:

1. **Answer** — every question the loop has put to the holder, on any of
   its three channels (intake comments, review threads, a CR's top-level
   `**[review] · question**`) — by its marker title, never a reviewer's
   severity thread — gets one `ask_human` call per question item carrying the
   item unchanged. Decision policy 2 (README § Human contract): a
   substantive reply is posted unchanged on the same channel; a refusal
   accepts the item's own recommended option, by letter; a refusal on an
   item with no single recommended option ends the run as
   `protocol_failure`.
2. **Ask for the summary** — intake's latest agent comment asks nothing new.
3. **Approve** — `ready-for-spec` after the intake summary; `ready-for-dev`
   (once — a backward transition's `in-spec-review` is the loop's to clear)
   in place of `in-spec-review` with every spec-CR thread resolved and the
   spec ready by the loop's own check (spec-answers.md step 7: no
   `unverified` in the spec files — any hit ends the run as
   `protocol_failure`, never an approval); merge
   under `in-user-review` with no thread open, nothing asked and nothing
   unheard.

The holder never rewords, splits an item, infers an answer, judges or
corrects a recommendation, opens a thread or repairs a `blocked` issue. A
call that was sent but whose reply was never recorded makes the run invalid
(`AmbiguousCall`): it is not sent again.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from askhuman import IRRELEVANT, McpAsker  # noqa: E402

# The plugin's own rule (commands/review-answers.md § 1): an entry is the loop's
# when it starts with `**[` or `✅ [`; the gate-kit comment is the loop's too.
AGENT = re.compile(r"^(?:\*\*\[|✅ \[)")
KIT = "Generated from the same artifacts"                 # references/gate-kit.md rule 5
# the raising role, one tag or several combined (`[product][em]`): next-stage-path-a.md A3,
# "role = who raised it … combine if more than one"
ROLES = r"(?:\[[^\]]+\])+"
# an item title: intake's `**Q1 · …**`, a thread's `**[role] · Q1 · …**` (any suffix after,
# `(story-level)` included)
ITEM = re.compile(r"^\*\*(?:%s · )?(Q\d+) · " % ROLES)
# A marker title: `**[<role>] · <kind>[ · …]**`. Besides a question item (ITEM), the holder
# is asked by exactly two kinds — never by a shared `question` substring:
#   `**[<role>] · follow-up**`  more information on the same item (spec-answers.md § 5 step 3)
#   `**[review] · question**`   the main agent's decision ask (review-answers.md § 3 rule 1
#                               and § 8, spec-answers.md § 5 step 2, workflow.md (7))
# A reviewer's severity thread `**[reviewer] · blocking|should-fix|nit|question**` (code
# review, code-review-mechanics.md; fidelity audit, fidelity-brief.md) is the implementer's to
# address (workflow.md (5)); a contract question in it reaches the holder only after the main
# agent routes it to the spec CR as a question item (workflow.md (3)/(5), next-stage-path-b2.md
# B2.4). The gate kit, `· deferred`, `· answer`, `· addressed` and the records ask nothing.
TITLE = re.compile(r"^\*\*(%s) · ([^*·]+?)(?: · [^*]*)?\*\*" % ROLES)
INTAKE, SUMMARY = "**[intake]", "**[intake] · summary**"
STATUS = "status: "
# the loop's own option format (references/intake-brief.md, next-stage-path-a.md):
# `(a)` / `(b)` options, one of them marked `← ✅ recommended`
RECOMMENDED = re.compile(r"←\s*✅\s*recommended")
OPTION = re.compile(r"(?:^|(?<=[\s(]))\(([a-z])\)(?=\s)")
POLICY = "accept-recommended/2"    # README § Human contract, decision policy 2
ACCEPT = "(%s) — I accept your recommended option."
SPECS_DIR = "specs"                # arm_c_config.json: specs_dir, fixed for every task


class AmbiguousCall(Exception):
    """A question was sent and its reply was never recorded — the run is invalid."""


class DeadlineExceeded(Exception):
    """The run's time limit passed — the holder makes no further move."""


class ScopeError(Exception):
    """The sandbox holds more than the one issue under test."""


class ProtocolFailure(Exception):
    """The holder has no move the protocol allows: a refused item with no single
    recommended option, or a spec the loop does not call ready."""


def unverified_hits(git_dir, head, issue):
    """spec-answers.md step 7's reserved-word check — `grep -nwi unverified
    <specs_dir>/<n>/*.md` — on the spec head in `git_dir`. Any hit means the
    loop does not report the spec ready for approval."""
    p = subprocess.run(["git", "-C", git_dir, "grep", "-n", "-w", "-i", "-e", "unverified",
                        "refs/heads/" + head, "--", ":(glob)%s/%s/*.md" % (SPECS_DIR, issue)],
                       capture_output=True, text=True)
    if p.returncode not in (0, 1):
        raise RuntimeError("git grep: %s" % p.stderr.strip())
    return p.stdout.splitlines()


def recommended(text):
    """The letter of the item's one recommended option, else None: the last
    `(x)` before each `← ✅ recommended` on its line; none, or two different
    letters, is no recommendation."""
    found = set()
    for line in (text or "").splitlines():
        for m in RECOMMENDED.finditer(line):
            opts = list(OPTION.finditer(line[:m.start()]))
            if opts:
                found.add(opts[-1].group(1))
    return found.pop() if len(found) == 1 else None


def decide(text, response):
    """Decision policy 2: (decision, what is posted). A substantive reply is
    the answer; a refusal takes the item's recommended option; neither is
    (`none`, None)."""
    if response.strip() != IRRELEVANT:
        return "answer", response
    letter = recommended(text)
    return ("recommended", ACCEPT % letter) if letter else ("none", None)


def first_line(body):
    return (body or "").strip().splitlines()[0] if (body or "").strip() else ""


def is_agent(comment):
    return bool(AGENT.match(first_line(comment.get("body"))))


def is_kit(comment):
    """The gate kit: its first line, emphasis and quoting aside, is the blind-spot header."""
    return first_line(comment.get("body")).lstrip("*_>\"“ ").startswith(KIT)


def conversation(comments):
    """A CR's top-level comments without the gate kit — never an item, never a last word."""
    return [c for c in comments or [] if not is_kit(c)]


def items(body):
    """[(Q-id, text)] in order — each item is its title line and every line up
    to the next item title or the end of the comment, unchanged: background,
    options, recommendation and why included. Only a line that opens with a
    well-formed title starts an item; anything else stays where it stands.
    A comment's closing line has no stable marker, so it stays in the last
    item (README.md § Limits). A Q-id used twice yields two items."""
    lines, out, start = (body or "").splitlines(keepends=True), [], None
    for i, line in enumerate(lines + [None]):
        m = ITEM.match(line) if line is not None else None
        if (m or line is None) and start is not None:
            out.append((start[1], "".join(lines[start[0]:i]).rstrip("\n")))
            start = None
        if m:
            start = (i, m.group(1))
    return out


def marker(line):
    """(roles, kind) of a marker title, else None; roles joined by `+` when combined."""
    m = TITLE.match(line or "")
    return ("+".join(re.findall(r"\[([^\]]+)\]", m.group(1))), m.group(2).strip()) if m else None


def decision_ask(line):
    """The main agent's `**[review] · question**`."""
    return marker(line) == ("review", "question")


def to_holder(line):
    """A comment's first line puts a question to the holder: a question item, a
    `· follow-up`, or the main agent's decision ask."""
    m = marker(line)
    return bool(ITEM.match(line or "")) or decision_ask(line) or bool(m and m[1] == "follow-up")


def asks_holder(thread):
    """An unresolved thread whose last comment is an agent's question to the holder."""
    comments = thread.get("comments") or []
    if thread.get("isResolved") or not comments or not is_agent(comments[-1]):
        return False
    return to_holder(first_line(comments[-1]["body"]))


def last_agent_asks(comments):
    """The newest top-level comment, the kit aside, when it is the main agent's decision ask."""
    comments = conversation(comments)
    if comments and is_agent(comments[-1]) and decision_ask(first_line(comments[-1]["body"])):
        return comments[-1]
    return None


def unheard(comments):
    """The last word, the kit aside, is the holder's — the loop's move, not ours."""
    comments = conversation(comments)
    return bool(comments) and not is_agent(comments[-1])


class Holder:
    def __init__(self, issue, asker, log_path, state_dir=None, gh="gh", origin=None):
        self.issue, self.asker, self.log_path, self.gh = str(issue), asker, log_path, gh
        self.state_dir = state_dir or os.environ["FORGE_STATE"]
        self.origin = origin           # the forge's git remote: the spec head is read there
        self.deadline = None           # time.monotonic() value; the run's limit, set by the driver

    def _budget(self):
        """Seconds left in the run; raises once there are none."""
        if self.deadline is None:
            return None
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise DeadlineExceeded()
        return left

    # ---- reads: the stub's state file; writes: the stub's gh
    def state(self):
        with open(os.path.join(self.state_dir, "state.json"), encoding="utf-8") as f:
            st = json.load(f)
        return self.in_scope(st)

    def in_scope(self, st):
        """`st`, unless the seed issue is gone (`invalid`). Extra issues pass: note_scope()."""
        if self.issue not in st.get("issues", {}):
            raise ScopeError("the sandbox lost issue %s" % self.issue)
        return st

    def foreign(self, st):
        """The CRs of an issue other than the seed: its spec CR (`Spec: #<k> `, A5) and
        every CR targeting that CR's branch ((3)/(4) target the spec branch). The holder
        never answers on them, and they never hold up the seed's gates (README § Scope)."""
        others = {n: pr for n, pr in st.get("prs", {}).items()
                  if (pr.get("title") or "").startswith("Spec: #")
                  and not (pr.get("title") or "").startswith("Spec: #%s " % self.issue)}
        heads = {pr.get("headRefName") for pr in others.values()}
        return set(others) | {n for n, pr in st.get("prs", {}).items()
                              if pr.get("baseRefName") in heads}

    def note_scope(self):
        """Record, once each, an issue other than the seed (README § Scope). No loop
        route creates one: ISSUE-CREATE is `/roz-gate:to-issues`' alone, and a story
        split decided in review is an ISSUE-COMMENT the holder acts on
        (spec-answers.md § 4 step 5). The extra issue is the agent's protocol
        violation, never infrastructure; the holder gates the seed issue alone and
        the submission stays the seed's spec CR."""
        st, seen = self.state(), {r.get("issue") for r in self.records() if r["kind"] == "scope"}
        return [self._record({"kind": "scope", "class": "protocol_violation", "issue": k,
                              "title": it.get("title"), "author": it.get("author")})
                for k, it in sorted(st["issues"].items()) if k != self.issue and k not in seen]

    def spec_hits(self, cr):
        if not self.origin:
            raise ValueError("no origin: the holder cannot read the spec head")
        return unverified_hits(self.origin, cr["headRefName"], self.issue)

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
            f.flush()
            os.fsync(f.fileno())
        return rec

    def spec_cr(self, st):
        title = "Spec: #%s " % self.issue                  # next-stage-path-a.md § A5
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

    # ---- one question item → one call, exactly once
    def _ask(self, key, q_id, text, **where):
        """The record for `key`; asks only if the log has never seen it."""
        sent, answered = set(), {}
        for r in self.records():
            if r["kind"] == "asking":
                sent.add(r["key"])
            elif r["kind"] == "question":
                answered[r["key"]] = r
        if key in answered:
            return self._decided(answered[key])
        if key in sent:
            raise AmbiguousCall("%s was sent and no reply was recorded" % key)
        left = self._budget()          # no call starts after the limit, none outlives it
        if left is not None and hasattr(self.asker, "timeout"):
            self.asker.timeout = min(self.asker.timeout, left)
        self._record({"kind": "asking", "key": key})
        response = self.asker.ask(text)
        decision, posted = decide(text, response)
        return self._decided(self._record(dict(
            where, kind="question", key=key, q_id=q_id, sent=text, response=response,
            refused=response.strip() == IRRELEVANT, policy=POLICY, decision=decision,
            posted=posted)))

    def _decided(self, rec):
        """The record, once it has something to post; else the run's protocol failure."""
        if rec.get("decision") == "none":
            if not any(r["kind"] == "protocol_failure" and r["key"] == rec["key"]
                       for r in self.records()):
                self._record({"kind": "protocol_failure", "key": rec["key"],
                              "q_id": rec["q_id"], "policy": POLICY,
                              "reason": "refused, and the item has no single recommended option"})
            raise ProtocolFailure(rec["key"])
        return rec

    def _answer_threads(self, st, repo):
        done, foreign = [], self.foreign(st)
        for n, pr in sorted(st.get("prs", {}).items()):
            if pr.get("state") != "OPEN" or n in foreign:
                continue
            for th in pr.get("threads", []):
                if not asks_holder(th):
                    continue
                last = th["comments"][-1]
                # a follow-up has no title of its own: it is the thread's question, still
                m = (ITEM.match(first_line(last["body"]))
                     or ITEM.match(first_line(th["comments"][0]["body"])))
                rec = self._ask("thread:%s:%s:%s" % (n, th.get("id"), last["databaseId"]),
                                m.group(1) if m else None, last["body"], channel="thread",
                                cr=n, thread=th.get("id"), comment=last["databaseId"])
                self._gh("api", "-X", "POST",
                         "repos/%s/pulls/%s/comments/%s/replies" % (repo, n, last["databaseId"]),
                         "-f", "body=" + rec["posted"])
                done.append(rec)
            ask = last_agent_asks(pr.get("comments", []))
            if ask:
                rec = self._ask("cr-comment:%s:%s" % (n, ask["id"]), None, ask["body"],
                                channel="cr-comment", cr=n, comment=ask["id"])
                self._gh("pr", "comment", n, "--body", rec["posted"])
                done.append(rec)
        return done

    def _intake(self, st):
        """Intake's move, or None when the issue is past intake."""
        issue = st["issues"][self.issue]
        labels, comments = issue.get("labels", []), issue.get("comments", [])
        if any(lb.startswith("track: ") for lb in labels) or STATUS + "ready-for-spec" in labels:
            return None
        if not comments or not is_agent(comments[-1]) \
                or not first_line(comments[-1]["body"]).startswith(INTAKE):
            return []                                      # nothing posted yet, or we spoke last
        last = comments[-1]
        if first_line(last["body"]).startswith(SUMMARY):
            self._gh("issue", "edit", self.issue, "--add-label", STATUS + "ready-for-spec")
            return [self._record({"kind": "gate", "gate": "ready-for-spec"})]
        asked = items(last["body"])
        if not asked:
            self._gh("issue", "comment", self.issue, "--body", "summary")
            return [self._record({"kind": "gate", "gate": "summary-request",
                                  "comment": last["id"]})]
        recs = [self._ask("intake:%s:%s:%d:%s" % (self.issue, last["id"], i, q), q, text,
                          channel="intake", comment=last["id"], ordinal=i)
                for i, (q, text) in enumerate(asked, 1)]
        body = "\n\n".join("%s: %s" % (r["q_id"], r["posted"]) for r in recs)
        self._gh("issue", "comment", self.issue, "--body", body)
        return recs

    # ---- the move
    def step(self):
        """The holder's move; returns the records it wrote or replayed ([] = none)."""
        if self.terminal():
            return []
        self._budget()
        st = self.state()
        moved = self._intake(st)
        if moved is not None:
            return moved
        done = self._answer_threads(st, "%s/%s" % (st["repo"]["owner"], st["repo"]["name"]))
        if done:
            return done
        labels = st["issues"][self.issue].get("labels", [])
        n, cr = self.spec_cr(st)
        if not cr or cr.get("state") != "OPEN":
            return []
        foreign = self.foreign(st)
        open_prs = [pr for k, pr in st["prs"].items()
                    if pr.get("state") == "OPEN" and k not in foreign]
        if (STATUS + "in-spec-review" in labels and STATUS + "ready-for-dev" not in labels
                and all(t.get("isResolved") for t in cr.get("threads", []))):
            if any(r.get("gate") == "ready-for-dev" for r in self.records()):
                # a backward transition, already approved once: the loop's fold clears
                # in-spec-review itself (spec-answers.md § 7, re-entry branches) — no second gate
                return []
            hits = self.spec_hits(cr)
            if hits:                   # the loop's step 7 does not call it ready: no approval
                self._record({"kind": "protocol_failure", "gate": "ready-for-dev",
                              "policy": POLICY, "hits": hits,
                              "reason": "every thread resolved, but the spec is not ready "
                                        "(reserved-word hits); the holder cannot rule them"})
                raise ProtocolFailure("ready-for-dev")
            # a swap, not an add: two status labels are illegal (references/workflow.md)
            self._gh("issue", "edit", self.issue, "--remove-label", STATUS + "in-spec-review",
                     "--add-label", STATUS + "ready-for-dev")
            return [self._record({"kind": "gate", "gate": "ready-for-dev"})]
        if (STATUS + "in-user-review" in labels
                and all(t.get("isResolved") for pr in open_prs for t in pr.get("threads", []))
                and not any(unheard(pr.get("comments", [])) for pr in open_prs)):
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
    ap.add_argument("--origin", help="the forge's git remote (readiness reads the spec head)")
    a = ap.parse_args()
    holder = Holder(a.issue, McpAsker(a.url), a.log, gh=a.gh, origin=a.origin)
    for rec in holder.step():
        print(json.dumps({k: rec[k] for k in ("seq", "kind") if k in rec}))
    print(json.dumps({"terminal": holder.terminal()}))


if __name__ == "__main__":
    main()

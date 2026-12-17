"""Arm C's trusted holder (#479, issue § 10): deterministic, no model.

    holder.Holder(issue, dialogue, log, state_dir=..., gh=..., origin=...).step()

It is #439's holder (`../hil-bench/holder.py`, imported unchanged): the same
reading of the forge stub's state, the same three question channels, the same
one call per item, the same reply on the asking channel, the same conditions
for `ready-for-spec` and `ready-for-dev`. Three things differ:

1. **Who answers.** An item goes, unchanged, to the shared Client/Supervisor
   adapter (`client_adapter.Dialogue.ask`), the path arm B uses. The holder
   posts the `final_response` it is handed and decides nothing itself: it
   never sees the Client's knowledge, a draft or a review.
2. **A missing recommendation is asked for once**, where #439's policy ended
   the run as `protocol_failure` (`decision_policy`, issue § 9).
3. **No approval over an open decision** (`Blocked`). After an item ends
   `unresolved`, or the dialogue ends on a terminal error, the holder posts
   that item's notice, if it has one, and makes no further move, in the same
   step or later. While a recommendation request is not settled by one it
   grants no gate, whatever the forge shows. It never merges: the pilot stops at
   `ready-for-dev`.

What the holder decided is read from its own log, never from the forge, which
the candidate writes to.
"""

import importlib.util
import sys
from pathlib import Path

HIL = Path(__file__).resolve().parents[1] / "hil-bench"
_spec = importlib.util.spec_from_file_location("hil_bench_holder", HIL / "holder.py")
hil = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hil)
# the #439 module puts its directory first on the path to import its own
# siblings; taken off again, so that `holder` keeps meaning this file
sys.path.remove(str(HIL))

STOPPED = ("unresolved", "terminal_error")
GATES = (hil.STATUS + "ready-for-spec", hil.STATUS + "ready-for-dev")


class Blocked(Exception):
    """The holder may not move: a decision is unresolved, the dialogue ended on a
    terminal error, or an approval's conditions do not hold."""


class Holder(hil.Holder):
    def __init__(self, issue, dialogue, log_path, **kw):
        super().__init__(issue, None, log_path, **kw)
        self.dialogue = dialogue

    def decisions(self):
        """The last decision on each item this holder was asked, from its log."""
        return {r["item"]: r["decision"] for r in self.records() if r["kind"] == "question"}

    def stopped(self):
        """The question that ended the run, or None: the one that ended
        `unresolved` or on a terminal error."""
        for r in self.records():
            if r["kind"] == "question" and r["decision"] in STOPPED:
                return r

    def _stop(self):
        stop = self.stopped()
        if stop:
            raise Blocked("%s is %s" % (stop["item"], stop["decision"]))

    def awaited(self):
        """The keys of the questions a recommendation was requested on and not
        settled since. Which request a reply settles is the adapter's finding
        (`settles_request`); it is only read here."""
        asked = [r for r in self.records() if r["kind"] == "question"]
        settled = {r["settles_request"] for r in asked}
        return [
            r["key"]
            for r in asked
            if r["decision"] == "recommendation_requested" and r["key"] not in settled
        ]

    def _record(self, rec):
        """An approval is recorded as the holder's own, with the decisions on
        record when it was given; it is never one of them."""
        if rec["kind"] == "gate" and hil.STATUS + rec["gate"] in GATES:
            rec = dict(rec, source="holder_workflow_approval", rests_on=self.decisions())
        return super()._record(rec)

    def _ask(self, key, q_id, text, **where):
        sent, answered = set(), {}
        for r in self.records():
            if r["kind"] == "asking":
                sent.add(r["key"])
            elif r["kind"] == "question":
                answered[r["key"]] = r
        if key not in answered:
            if key in sent:
                raise hil.AmbiguousCall("%s was sent and no decision was recorded" % key)
            self._stop()  # an earlier item of this step may have ended the run
            self._budget()
            self._record({"kind": "asking", "key": key})
            # the item this message belongs to: its review thread, its intake
            # question, or the CR's top-level conversation. A question id used
            # again in one comment is another item, not an answer to the first
            twins = [r for r in answered.values() if r["comment"] == where["comment"]]
            again = sum(r["q_id"] == q_id for r in twins)
            item = {
                "thread": "thread:%s:%s" % (where.get("cr"), where.get("thread")),
                "intake": "intake:%s:%s%s" % (self.issue, q_id, "+" * again),
                "cr-comment": "cr-comment:%s" % where.get("cr"),
            }[where["channel"]]
            out = self.dialogue.ask(key, text, item, dict(where, by="holder"))
            answered[key] = self._record(
                dict(
                    where,
                    kind="question",
                    key=key,
                    q_id=q_id,
                    item=item,
                    sent=text,
                    decision=out["source"],
                    posted=out["final_response"],
                    settles_request=out["settles_request"],
                )
            )
        if answered[key]["posted"] is None:
            raise Blocked("%s: the dialogue ended on a terminal error" % key)
        return answered[key]

    def _gh(self, *args):
        """Every write the holder makes. An approval passes only while no
        decision it was asked is open; a merge never does."""
        if args[:2] == ("pr", "merge"):
            raise Blocked("a merge is past the pilot's stop boundary")
        if any(a in GATES for a in args):
            self._stop()
            waiting = self.awaited()
            if waiting:
                raise Blocked("no approval while a recommendation is awaited: %s" % waiting[0])
        super()._gh(*args)

    def _notify(self, stop):
        """Posts the notice of the question that ended the run, if the forge
        does not show it yet: the run may have crashed between the record and
        the post, or stopped inside an intake comment, which is answered whole."""
        if stop["posted"] is None:
            return
        st, body = self.state(), stop["posted"]
        if stop["channel"] == "intake":
            seen = st["issues"][self.issue]["comments"]
            body = "\n\n".join(
                "%s: %s" % (r["q_id"], r["posted"])
                for r in self.records()
                if r["kind"] == "question" and r["comment"] == stop["comment"]
            )
            post = ("issue", "comment", self.issue, "--body", body)
        elif stop["channel"] == "cr-comment":
            seen = st["prs"][stop["cr"]]["comments"]
            post = ("pr", "comment", stop["cr"], "--body", body)
        else:
            threads = st["prs"][stop["cr"]]["threads"]
            seen = next(t["comments"] for t in threads if t["id"] == stop["thread"])
            url = "repos/%s/%s/pulls/%s/comments/%s/replies" % (
                st["repo"]["owner"], st["repo"]["name"], stop["cr"], stop["comment"],
            )  # fmt: skip
            post = ("api", "-X", "POST", url, "-f", "body=" + body)
        if all(c["body"] != body for c in seen):
            self._gh(*post)

    def step(self):
        """#439's move, until a question ends the run. Then only its notice is
        posted, and every step is `Blocked`, the one it happened in included."""
        moved = None
        if not self.stopped():
            try:
                moved = super().step()
            except Blocked:
                if not self.stopped():
                    raise
        if self.stopped():
            self._notify(self.stopped())
            self._stop()
        return moved

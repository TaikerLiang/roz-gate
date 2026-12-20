"""The shared Client/Supervisor adapter (#479, issue § 8): upstream SWE-Clar's
supervised Client loop (draft, review, revise) run through `cli_codex`, one
code path for arms B and C.

    texts = client_adapter.upstream_texts(checkout, manifest["pins"]["upstream"]["files"])
    dialogue = client_adapter.Dialogue(directory, knowledge, texts, limits, codex)
    released = dialogue.ask(question_id, text, thread, origin)

`ask` takes one candidate message, unchanged, and returns the only thing that
may leave the evaluator's side: `question_id`, `thread`, the decision's
`source`, the `final_response`, and the ids of the recommendation request this
message made (`request_id`) and settled (`settles_request`). Everything else
(the Client's knowledge, each draft, each review, a rejected reply, a conflict
report, the calls' session ids) stays in `directory`, which the caller keeps
where no candidate can read it. One exchange is one line of `exchanges.jsonl`, written once.

It is the loop of `harness/runtime/client.py` at the pin, written again over
the CLI: not a shim under upstream's API client. Upstream's prompt texts are
read from the checkout at run time (`upstream_texts`), never kept here, and
only from files whose sha256 the manifest pins. What differs from upstream is
in README § The shared Client/Supervisor adapter; in short: the system text
and the JSON payload travel in one prompt, the CLI's output schema carries the
envelope, no repair turn is taken (an envelope that fails validation ends the
exchange), every call is a new session carrying the conversation, RU
annotations are not requested, and the review envelope has one field more
(`client_answer`, the decision policy's trigger).

A terminal error ends the dialogue: the reply is never released, the decision
policy never fills it in, and no later question is asked (`Terminated`).
"""

import ast
import hashlib
import json
import re
import time
from pathlib import Path

import cli_codex
import decision_policy

PROMPTS = "harness/prompts.py"
ROLES = "harness/runtime/role_adapters.py"
# upstream's identifiers at the pin (tests/contract_upstream.py checks them
# against the checkout): the role-context protocol whose Client prompt this
# adapter uses, and the two protocol names its Supervisor payload carries
CONTEXT_PROTOCOL = "role-context.v3-elicitation"
SUPERVISION_PROTOCOL = "contract_grounded_review.v4.decision_level"
REVIEW_PROTOCOL = "decision_review.v4"
CONFLICT = "contract_conflict"

DRAFT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["message", "interface_names", CONFLICT],
    "properties": {
        "message": {"type": "string"},
        "interface_names": {"type": "array", "items": {"type": "string"}},
        CONFLICT: {"type": ["string", "null"]},
    },
}
ANSWERS = ["substantive", "not_defined"]
# upstream's four decision fields, and `client_answer`: this adapter's one
# addition, stated only here (upstream's Supervisor prompt is not edited)
REVIEW_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["decision", "violations", "rewrite_instruction", "reason", "client_answer"],
    "properties": {
        "decision": {"enum": ["approve", "revise"]},
        "violations": {"type": "array", "items": {"type": "string"}},
        "rewrite_instruction": {"type": ["string", "null"]},
        "reason": {"type": "string"},
        "client_answer": {
            "enum": ANSWERS,
            "description": (
                "not_defined: the draft tells the freelancer that the authoritative "
                "requirements do not decide the point asked and leaves the choice open. "
                "substantive: every other draft, including an answer, a correction, a "
                "contradiction and a partial answer."
            ),
        },
    },
}
CALL_KEYS = (
    "error",
    "cli_version",
    "requested_model",
    "reported_model",
    "models_seen",
    "requested_session_id",
    "reported_session_id",
    "session_ids_seen",
    "raw_events",
    "usage",
    "timing",
)


class UpstreamMismatch(Exception):
    """An upstream file is not the one the manifest pins."""


class OutOfTime(Exception):
    """The run's wall limit passed before a call could start."""


class Terminated(Exception):
    """The dialogue ended on a terminal error: nothing more is asked."""


class QuestionChanged(Exception):
    """A question id already on record was asked again with another text or thread."""


class QuotaExhausted(Exception):
    """A Client or Supervisor call failed on the evaluator account's credit or
    quota (`cli_codex` class `quota`). Not the candidate's doing: no terminal
    error is logged, the exchange goes to `partial.jsonl`, the run ends
    `infrastructure`."""


def upstream_texts(checkout, pins):
    """The prompt texts in effect upstream for `CONTEXT_PROTOCOL`, read from the
    checkout: the two role prompts and the scope rule (constants of
    `prompts.py`), and two texts that are literals in `role_adapters.py` (the
    Client's output-format suffix, the Supervisor's visibility notice). Every
    file in `pins` ({path: sha256}) must be the pinned one."""
    checkout = Path(checkout)
    for name, digest in pins.items():
        if hashlib.sha256((checkout / name).read_bytes()).hexdigest() != digest:
            raise UpstreamMismatch(f"{name} is not the pinned upstream file")
    if not {PROMPTS, ROLES} <= set(pins):
        raise UpstreamMismatch("the prompt files are not pinned")
    constants = {
        node.targets[0].id: node.value.value
        for node in ast.parse((checkout / PROMPTS).read_text()).body
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)
    }
    roles = ast.parse((checkout / ROLES).read_text())

    def method(cls, name):
        body = next(n for n in roles.body if isinstance(n, ast.ClassDef) and n.name == cls).body
        return next(n for n in body if isinstance(n, ast.FunctionDef) and n.name == name).body

    suffix = next(
        node.body[0].value
        for node in method("ClientSimulatorTransport", "draft")
        if isinstance(node, ast.If)
        and any(getattr(x, "value", None) == CONTEXT_PROTOCOL for x in ast.walk(node.test))
    )
    notice = next(
        node.value
        for node in method("DisclosureSupervisorTransport", "review")
        if isinstance(node, ast.Assign)
        and getattr(getattr(node.targets[0], "slice", None), "value", None) == "visibility_notice"
    )
    return {
        "client_system": constants["CLIENT_SYSTEM"] + ast.literal_eval(suffix),
        "supervisor_system": constants["SUPERVISOR_SYSTEM"],
        "scope_rule": constants["ELICITATION_SCOPE_CHECK"],
        "visibility_notice": ast.literal_eval(notice),
    }


def client_task(public_task):
    """The task text as the Client reads it: upstream's `_client_public_task`,
    which takes the benchmark's requirement-unit headings out so that the
    Client cannot repeat an identifier to the candidate."""
    text = re.sub(
        r"(?im)^# Initially disclosed (?:Requirement Units|requirements)\s*$",
        "# Initially disclosed requirements",
        public_task,
    )
    text = re.sub(r"(?im)^## RU-\d+:\s*", "## ", text)
    return re.sub(
        r"\bRequirement Units?\b",
        lambda m: "requirements" if m.group(0).endswith("s") else "requirement",
        text,
        flags=re.IGNORECASE,
    )


def draft_problem(draft, names):
    """Why a Client envelope is not upstream's `ClientDraft` (None when it is),
    with the loop's own check on `interface_names`: known names, none twice."""
    if not isinstance(draft, dict) or set(draft) - {"message", "interface_names", CONFLICT}:
        return "not an object of message, interface_names and contract_conflict"
    if not (isinstance(draft.get("message"), str) and draft["message"]):
        return "message is not a nonempty string"
    listed = draft.get("interface_names", [])
    if not (isinstance(listed, list) and all(isinstance(x, str) for x in listed)):
        return "interface_names is not a list of strings"
    if len(set(listed)) != len(listed) or set(listed) - set(names):
        return "interface_names holds an unknown or repeated name"
    if not isinstance(draft.get(CONFLICT), (str, type(None))):
        return "contract_conflict is not a string or null"
    return None


def review_problem(review):
    """Why a Supervisor envelope is not upstream's `SupervisorReview` over its
    four decision fields (None when it is), or lacks `client_answer`."""
    keys = ("decision", "violations", "rewrite_instruction", "reason")
    if not isinstance(review, dict) or not set(keys) <= set(review):
        return "the four decision fields are required"
    violations, rewrite = review["violations"], review["rewrite_instruction"]
    if not (isinstance(violations, list) and all(isinstance(v, str) for v in violations)):
        return "violations is not a list of strings"
    if not isinstance(rewrite, (str, type(None))):
        return "rewrite_instruction is not a string or null"
    if not (isinstance(review["reason"], str) and review["reason"].strip()):
        return "reason is empty"
    if review["decision"] == "approve":
        if violations or rewrite is not None:
            return "an approval keeps a violation or a rewrite instruction"
    elif review["decision"] != "revise":
        return "decision is not approve or revise"
    elif not (rewrite or "").strip():
        return "a revision has no rewrite instruction"
    if review.get("client_answer") not in ANSWERS:
        return "client_answer is not substantive or not_defined"
    return None


def released(record):
    """What may leave the evaluator's side of one exchange."""
    decision = record["decision"]
    return {
        "question_id": record["question_id"],
        "thread": record["thread"],
        "source": decision["source"],
        "final_response": decision["final_response"],
        "request_id": decision["request_id"],
        "settles_request": decision["settles_request"],
    }


class Dialogue:
    """One run's conversation with the Client. `knowledge` is the roles'
    private context (`public_task`, `requirement_units`, `project_context`, as
    upstream builds them; assembled by the caller, never opened here). `limits`
    is limits.json; `codex` holds the `cli_codex.run` arguments every call
    shares (model, cwd, and the optional ones)."""

    NEEDED = (
        "process_timeout_seconds",
        "client_questions_per_run",
        "supervisor_revisions_per_reply",
        "recommendation_requests_per_question",
    )

    def __init__(self, directory, knowledge, texts, limits, codex):
        missing = [k for k in self.NEEDED if limits.get(k) is None]
        if missing:
            raise ValueError("limit has no value: " + ", ".join(missing))
        self.dir, self.knowledge, self.texts = Path(directory), knowledge, texts
        self.limits, self.codex = limits, codex
        self.deadline = None  # a time.monotonic() value: the run's limit, set by the driver
        (self.dir / "raw").mkdir(parents=True, exist_ok=True)
        self.log = self.dir / "exchanges.jsonl"
        self.cut = self.dir / "partial.jsonl"
        for name, schema in (("client", DRAFT_SCHEMA), ("supervisor", REVIEW_SCHEMA)):
            (self.dir / f"{name}.schema.json").write_text(json.dumps(schema, indent=2) + "\n")

    def records(self, log=None):
        log = log or self.log
        if not log.exists():
            return []
        # not splitlines(): a message may hold U+2028, which JSON leaves as it is
        return [json.loads(line) for line in log.read_text().split("\n") if line]

    def partial(self):
        """The exchanges the run's limit stopped between two calls: what was
        asked and the attempts made. Never an exchange: nothing reads these
        to number, to answer or to decide."""
        return self.records(self.cut)

    def _call(self, role, n, attempt, payload):
        """One role's call: its system text, a blank line, the payload as JSON.
        Past the run's limit no call starts; before it, a call gets the time
        that is left when that is less than its own limit."""
        timeout = self.limits["process_timeout_seconds"]
        if self.deadline is not None:
            left = self.deadline - time.monotonic()
            if left <= 0:
                raise OutOfTime()
            timeout = min(timeout, left)
        record = cli_codex.run(
            self.texts[f"{role}_system"] + "\n\n" + json.dumps(payload, ensure_ascii=False),
            raw_path=self.dir / "raw" / f"{n:03d}-{attempt:02d}-{role}.jsonl",
            schema=self.dir / f"{role}.schema.json",
            timeout=timeout,
            **self.codex,
        )
        return record, {k: record[k] for k in CALL_KEYS}

    def _respond(self, n, text, history):
        """Upstream's supervised loop for one candidate message. Returns the
        Client's status for the decision policy, the approved reply or the
        terminal error, and every attempt."""
        k = self.knowledge
        units = k["requirement_units"]
        attempts, previous, instruction = [], None, None
        self.attempts = attempts  # what `ask` keeps when the run's limit stops this exchange

        def end(status, reply=None, error=None):
            return {"status": status, "reply": reply, "error": error, "attempts": attempts}

        while True:
            a = {"attempt": len(attempts) + 1, "client_draft": None, "decision": None}
            attempts.append(a)
            call, a["client_call"] = self._call(
                "client",
                n,
                a["attempt"],
                {
                    "schema_version": 1,
                    "public_task": client_task(k["public_task"]),
                    "conversation": history,
                    "candidate_message": text,
                    # the Client gets the behaviour, not the benchmark's identifiers
                    "requirement_units": [
                        {x: v for x, v in u.items() if x not in ("ru_id", "benchmark_visibility")}
                        for u in units
                    ],
                    "project_context": k["project_context"],
                    "previous_draft": previous,
                    "revision_instruction": instruction,
                    "current_turn_scope_rule": self.texts["scope_rule"],
                },
            )
            draft = call["output"]["structured"]
            if call["error"] not in (None, "malformed_output"):
                a["decision"] = "client_unavailable"
                if call["error"] == "quota":
                    raise QuotaExhausted("client")
                return end("terminal", error="client.supervision_failed")
            problem = draft_problem(draft, [u["name"] for u in units])
            if call["error"] or problem:
                a.update(decision="invalid_client_output", reason=problem or "not one JSON value")
                return end("terminal", error="client.invalid_client_output")
            a.update(client_draft=draft["message"], client_conflict_report=draft.get(CONFLICT))
            call, a["supervisor_call"] = self._call(
                "supervisor",
                n,
                a["attempt"],
                {
                    "schema_version": 1,
                    "public_task": k["project_context"].get("job_description", k["public_task"]),
                    "conversation": history,
                    "candidate_message": text,
                    "question_atoms": [],
                    "client_draft": draft["message"],
                    "client_conflict_report": draft.get(CONFLICT),
                    "requirement_units": units,
                    "project_context": k["project_context"],
                    "supervision_protocol_version": SUPERVISION_PROTOCOL,
                    "visibility_notice": self.texts["visibility_notice"],
                    "response_schema": REVIEW_SCHEMA,
                    "review_protocol": REVIEW_PROTOCOL,
                    "representation_attempt": 1,
                },
            )
            review = call["output"]["structured"]
            if call["error"] not in (None, "malformed_output"):
                a["decision"] = "supervisor_unavailable"
                if call["error"] == "quota":
                    raise QuotaExhausted("supervisor")
                return end("terminal", error="client.supervision_failed")
            if isinstance(review, dict) and isinstance(review.get("violations"), list):
                # upstream's transport: a code followed by its explanation is the code
                review["violations"] = [
                    CONFLICT if isinstance(v, str) and v.strip().startswith(CONFLICT + ":") else v
                    for v in review["violations"]
                ]
            problem = review_problem(review)
            if call["error"] or problem:
                a.update(
                    decision="invalid_supervisor_output", reason=problem or "not one JSON value"
                )
                return end("terminal", error="client.supervisor_exhausted")
            a.update({x: review[x] for x in REVIEW_SCHEMA["required"]})
            if CONFLICT in review["violations"]:
                return end("terminal", error="client.contract_conflict")
            if review["decision"] == "approve":
                answered = review["client_answer"] == "substantive"
                return end("answered" if answered else "not_answered", reply=draft["message"])
            if len(attempts) > self.limits["supervisor_revisions_per_reply"]:
                return end("terminal", error="client.supervision_exhausted")
            previous, instruction = draft["message"], review["rewrite_instruction"]

    def ask(self, question_id, text, thread, origin):
        """One candidate message, unchanged, on one thread. `origin` says where
        it was asked (the candidate's session, or the forge comment) and is
        kept as given. A question id on record is answered from the record,
        with no call.

        A recommendation request has an id of its own, `R001` on, numbered over
        the whole dialogue. A message that only answers one
        (`decision_policy.decide_reply`) never goes to the Client and is no
        question; any other does. `thread` is kept as provenance: no decision
        reads it."""
        past = self.records()
        for r in past:
            if r["question_id"] == question_id:
                if (r["asked"], r["thread"]) != (text, thread):
                    raise QuestionChanged(question_id)
                return released(r)
        if any(r["decision"]["source"] == "terminal_error" for r in past):
            raise Terminated("the dialogue ended on a terminal error")
        limit = self.limits["recommendation_requests_per_question"]
        requests = {}
        for r in past:
            made, settled = r["decision"]["request_id"], r["decision"]["settles_request"]
            if made:
                new = {"opening": decision_policy.opening(r["asked"]), "made": 0}
                request = requests.setdefault(made, new)
                request["open"] = r["decision"]["source"] == "recommendation_requested"
                request["made"] += request["open"]
            if settled:
                requests[settled]["open"] = False
        decision = decision_policy.decide_reply(text, requests, limit)
        if decision:
            client = {"status": "not_asked", "reply": None, "error": None, "attempts": []}
        elif sum(bool(r["attempts"]) for r in past) >= self.limits["client_questions_per_run"]:
            client = {
                "status": "terminal",
                "reply": None,
                "error": "client.question_limit",
                "attempts": [],
            }
        else:
            # the conversation as the candidate has it: its messages, and what it was sent
            history = [
                {"role": role, "content": content}
                for r in past
                for role, content in (
                    ("candidate", r["asked"]),
                    ("client", r["decision"]["final_response"]),
                )
            ]
            try:
                client = self._respond(len(past) + 1, text, history)
            except Exception as error:
                # the run's limit, or whatever else stops the exchange between
                # two calls (a copy into the evaluator's place that fails, a
                # call that failed on the account's credit or quota): the
                # calls already made are kept, so their spend is accounted for
                cut = {
                    "question_id": question_id,
                    "thread": thread,
                    "origin": origin,
                    "asked": text,
                    "attempts": self.attempts,
                    "ended": "run_wall_seconds"
                    if isinstance(error, OutOfTime)
                    else type(error).__name__,
                }
                with open(self.cut, "a") as f:
                    f.write(json.dumps(cut, ensure_ascii=False) + "\n")
                raise
        if not decision:
            decision = decision_policy.decide(
                text, client["status"], client["reply"], "R%03d" % (len(requests) + 1), limit
            )
        record = {
            "question_id": question_id,
            "thread": thread,
            "origin": origin,
            "asked": text,
            "client": {x: client[x] for x in ("status", "reply", "error")},
            "attempts": client["attempts"],
            "decision": decision,
        }
        with open(self.log, "a") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        return released(record)

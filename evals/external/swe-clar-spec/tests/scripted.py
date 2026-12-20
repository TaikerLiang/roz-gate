"""Shared by test_client.py, test_policy.py and test_holder.py (#479): a
synthetic upstream checkout, an invented task, and a dialogue whose Client and
Supervisor are scripted replies played by `fake_cli/codex`.

No model, no network. No upstream prompt and no real requirement text is here:
the checkout has the shape the adapter reads (README), with invented words.
"""

import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

CODE = Path(os.environ.get("SPEC_EVAL_DIR") or Path(__file__).resolve().parents[1])
sys.path.insert(0, str(CODE))
import cli_codex  # noqa: E402
import client_adapter  # noqa: E402
import sandbox  # noqa: E402

MODEL = "model-requested"
TURN = {"type": "turn.completed", "usage": {"input_tokens": 11, "output_tokens": 22}}


def rollout(thread, *models):
    """A fake codex step: the session's rollout file where codex 0.46.0
    keeps it in the evaluator's home, one `turn_context` line a model (None:
    a payload without one). The shape is the one `cli_codex.rollout_models`
    relies on, read from the binary's strings, not from a live file."""
    lines = [{"timestamp": "t", "type": "session_meta", "payload": {"id": thread}}]
    for m in models:
        context = {"cwd": "/work", "approval_policy": "never", "summary": "auto"}
        lines.append({"timestamp": "t", "type": "turn_context",
                      "payload": {**context, **({"model": m} if m else {})}})  # fmt: skip
    name = f"2026/12/20/rollout-2026-12-20T03-33-14-{thread}.jsonl"
    path = "../" + cli_codex.SESSIONS.lstrip("/") + "/" + name  # from the place's working dir
    return {"write": {"path": path, "text": "".join(json.dumps(x) + "\n" for x in lines)}}


LIMITS = {
    "process_timeout_seconds": 30,
    "client_questions_per_run": 9,
    "supervisor_revisions_per_reply": 2,
    "recommendation_requests_per_question": 1,
}
# an invented task: what the roles may know, and a candidate may not be told
KNOWLEDGE = {
    "public_task": "# Initially disclosed Requirement Units\n## RU-001: Boxes\nStack the boxes.",
    "requirement_units": [
        {
            "ru_id": "RU-001",
            "name": "Boxes",
            "content": "SECRET-CONTENT boxes are stacked by colour",
            "benchmark_visibility": "hidden",
            "test_interface": {"call": "SECRET-INTERFACE"},
        }
    ],
    "project_context": {"job_description": "Stack the boxes.", "project_readme": "SECRET-README"},
}
PROMPTS = '''"""Invented prompts."""

CLIENT_SYSTEM = "client system text"
SUPERVISOR_SYSTEM = "supervisor system text"
ELICITATION_SCOPE_CHECK = "scope rule text"
'''
ROLES = """
class ClientSimulatorTransport:
    def draft(self, payload):
        system = prompts.CLIENT_SYSTEM
        if payload['project_context'].get('context_protocol') == 'role-context.v3-elicitation':
            system += ' + client format text'
        elif payload['project_context'].get('contract_version'):
            system += ' + another format text'
        return system


class DisclosureSupervisorTransport:
    def review(self, payload):
        payload = dict(payload)
        payload['visibility_notice'] = {'freelancer_knowledge': 'notice text'}
        return payload
"""


def checkout(root):
    """A synthetic upstream checkout under `root`, and the pins that match it."""
    pins = {}
    for name, text in ((client_adapter.PROMPTS, PROMPTS), (client_adapter.ROLES, ROLES)):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
        pins[name] = hashlib.sha256(text.encode()).hexdigest()
    return root, pins


def draft(message, conflict=None):
    return {"message": message, "interface_names": [], "contract_conflict": conflict}


def review(decision="approve", violations=(), rewrite=None, answer="substantive"):
    return {
        "decision": decision,
        "violations": list(violations),
        "rewrite_instruction": rewrite,
        "reason": "a reason",
        "client_answer": answer,
    }


def revise(rewrite="say less", violations=("too much",)):
    return review("revise", violations, rewrite)


def answered(message):
    return [draft(message), review()]


def not_defined(message="Nothing is written down about that."):
    return [draft(message), review(answer="not_defined")]


CONFLICT = [draft("A placeholder."), revise("DRAFT-REVIEW why", ["contract_conflict"])]

# envelopes and whether upstream's own models accept them: the adapter's two
# validators must agree (test_client.py), and contract_upstream.py asks
# upstream's classes the same at the pin
DRAFTS = [
    (draft("A reply."), True),
    ({"message": "A reply."}, True),
    ({"message": "A reply.", "interface_names": ["Boxes"]}, True),
    (draft("A placeholder.", "two sources disagree"), True),
    (draft(""), False),
    ({"interface_names": []}, False),
    ({"message": 7}, False),
    ({"message": "A reply.", "note": "extra"}, False),
    ({"message": "A reply.", "interface_names": "Boxes"}, False),
    ({"message": "A reply.", "interface_names": [1]}, False),
    ({"message": "A reply.", "contract_conflict": 1}, False),
    (["A reply."], False),
]
REVIEWS = [
    (review(), True),
    (revise(), True),
    (revise(violations=()), True),
    (revise("why", ["contract_conflict"]), True),
    (review(violations=["x"]), False),
    (review(rewrite="say less"), False),
    (revise(rewrite=None), False),
    (revise(rewrite="  "), False),
    (review("accept"), False),
    ({**review(), "reason": " "}, False),
    ({**review(), "violations": "x"}, False),
    ({**review(), "violations": [1]}, False),
    ({**revise(), "rewrite_instruction": 1}, False),
    ("approve", False),
]


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="spec-eval-client-")).resolve()
        self.texts = client_adapter.upstream_texts(*checkout(self.tmp / "upstream"))

    def steps(self, n, reply):
        """One scripted codex call: its argv and stdin into `in-<n>.json`, then
        the reply. A dict is an envelope; a list is raw steps, played as given."""
        out = [{"record": str(self.tmp / f"in-{n}.json")}]
        if isinstance(reply, list):
            return out + reply
        text = reply if isinstance(reply, str) else json.dumps(reply)
        started = {"type": "thread.started", "thread_id": f"session-{n}"}
        return [*out, {"emit": started}, {"emit": TURN}, {"last_message": text}]

    def dialogue(self, replies, name="dialogue", **limits):
        script = self.tmp / f"{name}.script.json"
        calls = [self.steps(n, r) for n, r in enumerate(replies, 1)]
        script.write_text(json.dumps({"calls": calls}))
        self.count = Path(str(script) + ".count")
        # where the evaluator works: a plain directory, with the container's contract
        root = tempfile.mkdtemp(prefix=f"{name}.evaluator-", dir=self.tmp)
        self.place = sandbox.Local(root, [], "work")
        self.place.start()
        return client_adapter.Dialogue(
            self.tmp / name,
            KNOWLEDGE,
            self.texts,
            {**LIMITS, **limits},
            {
                "model": MODEL,
                "cwd": self.tmp,
                "cli": [str(CODE / "fake_cli" / "codex")],
                "env_extra": {"FAKE_CLI_SCRIPT": str(script)},
                "place": self.place,
            },
        )

    def calls(self):
        """How many codex calls the last dialogue made."""
        return int(self.count.read_text()) if self.count.exists() else 0

    def prompt(self, n):
        """(system text, payload) of the n-th call."""
        system, payload = json.loads((self.tmp / f"in-{n}.json").read_text())["stdin"].split(
            "\n\n", 1
        )
        return system, json.loads(payload)

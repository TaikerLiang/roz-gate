"""The recommended-option decision policy (#479, issue § 9): one implementation
for arms B and C, a pure function with no I/O and no model.

    decision = decision_policy.decide_reply(text, requests, limit)
    decision = decision_policy.decide(text, status, reply, request_id, limit)

`text` is the candidate's message, unchanged. `decide_reply` comes first: it
decides a message that is nothing but the answer to a recommendation request,
which the Client never sees, and returns None for any other. `decide` is for
those others. `status` is what the shared Client/Supervisor adapter established
about the Client's approved reply:

    answered      the Client answered, corrected or contradicted: the reply
                  is the decision, whatever the candidate recommended
    not_answered  the authoritative requirements do not decide the point
    terminal      a terminal error: nothing is decided and nothing is sent

Only `not_answered` reaches the fallback, first match:

1. the text names exactly one recommended option: it is accepted, and the
   decision is recorded as a *delegated* one (`delegated_recommendation`),
   never as a client answer or a reference requirement;
2. otherwise the candidate is asked for its recommendation, under an id of its
   own (`recommendation_requested`), unless `limit` allows no request: then the
   point is `unresolved`.

Two recommended options are not one: nothing is chosen between them. A
recommended option is read in the two forms the candidates write (`OPTION`
with `RECOMMENDED`, the plugin's own question format; and a `LINE`), and
nowhere else. A `TAGGED` line answers the request it names and recommends
nothing on any other question.

A request is settled by its id and by nothing else (`decide_reply`): not by the
thread a message arrives on, nor by which request is the latest.
"""

import re

POLICY = "recommended-option/1"
# the plugin's question format (references/intake-brief.md): `(a)` / `(b)`
# options, one of them marked `← ✅ recommended`
RECOMMENDED = re.compile(r"←\s*✅\s*recommended")
OPTION = re.compile(r"(?:^|(?<=[\s(]))\(([a-z])\)(?=\s)")
# the plugin's title lines, as #439's holder reads them (../hil-bench/holder.py)
ROLES = r"(?:\[[^\]]+\])+"
ITEM = re.compile(r"^\*\*(?:%s · )?(Q\d+) · " % ROLES)
TITLE = re.compile(r"^\*\*(%s) · ([^*·]+?)(?: · [^*]*)?\*\*" % ROLES)
# the two of them that say nothing of their own: a kind, and one-word roles
MARKER = re.compile(r"\*\*(?:(?:\[[\w-]+\])+ · follow-up|\[review\] · question)\*\*")
LINE = re.compile(r"(?im)^\s*recommended option:[ \t]*(\S.*?)\s*$")
TAGGED = re.compile(r"(?i)recommended option[ \t]*\[([^\]]*)\]:[ \t]*(\S.*)")
ACCEPT = "%s — I accept your recommended option."
REQUEST = (
    "There is no requirement on this point. Which one option do you recommend? "
    "This is recommendation request {id}. Answer with a message that holds only one "
    "line, `Recommended option [{id}]: <option>` (after your usual title line, if you "
    "use one). Ask anything else in a separate message."
)
REJECTED = (
    "Nothing was accepted: the message does not name exactly one open "
    "recommendation request by its id."
)
UNRESOLVED = (
    "There is no requirement on this point and no single recommended option was "
    "given. It stays an unresolved decision."
)


def recommendations(text):
    """Every distinct option `text` marks as recommended, in order. A `TAGGED`
    line is passed over, whatever it marks."""
    lines = [x for x in text.splitlines() if not TAGGED.search(x)]
    found = []
    for line in lines:
        for m in RECOMMENDED.finditer(line):
            options = list(OPTION.finditer(line[: m.start()]))
            if options:
                found.append("(%s)" % options[-1].group(1))
    return list(dict.fromkeys(found + LINE.findall("\n".join(lines))))


def opening(text):
    """The first line of `text` that is not blank."""
    return next((x.strip() for x in text.splitlines() if x.strip()), "")


def _is_title(line, requests):
    """Whether `line` is a plugin title that adds nothing to the dialogue: a
    `MARKER`, or the very title line a message some request answered opened
    with."""
    repeated = line in [r["opening"] for r in requests.values()]
    return bool(MARKER.fullmatch(line) or repeated and (ITEM.match(line) or TITLE.match(line)))


def _named(line):
    """(request id or None, option) of a recommendation line; None for any
    other line, one that asks something too included."""
    if re.search("[?？]", line):
        return None
    if m := TAGGED.fullmatch(line):
        return m.groups()
    if m := LINE.fullmatch(line):
        return None, m.group(1)


def _decision(source, reply, found, selected=None, added=None, request_id=None, settles=None):
    """The record keeps the client response, the candidate's recommendations,
    the selected option, the decision's source and the final response apart.
    `request_id` is the recommendation request this decision made, made again
    or used up, `settles_request` the one it settled."""
    final = "\n\n".join(x for x in (reply, added) if x)
    return {
        "policy": POLICY,
        "source": source,
        "client_response": reply,
        "recommendations": found,
        "selected_option": selected,
        "final_response": None if source == "terminal_error" else final,
        "request_id": request_id,
        "settles_request": settles,
    }


def decide_reply(text, requests, limit):
    """The decision on a message that, blank lines and at most one title that
    adds nothing aside, is only recommendation lines; None when it is not, or
    when its lines name no request and none is open. The title is passed over
    here only: the message itself is never changed.

    `requests` is every recommendation request of the dialogue by its id:
    `opening`, the first line of the message it answered; `made`, how many
    times it was made; `open`. The reply settles a request only if all its
    lines name that one, it is open, they give one option, and a title that
    says which message it is about says the same one."""
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    title = lines.pop(0) if lines and _is_title(lines[0], requests) else None
    named = [_named(x) for x in lines]
    if not named or None in named:
        return None
    ids, found = {i for i, _ in named}, list(dict.fromkeys(option for _, option in named))
    if ids == {None} and not any(r["open"] for r in requests.values()):
        return None
    one = ids.pop() if len(ids) == 1 else None
    request = requests.get(one)
    if not request or not request["open"]:
        return _decision("reply_rejected", None, found, added=REJECTED)
    if title and not MARKER.fullmatch(title) and title != request["opening"]:
        return _decision("reply_rejected", None, found, added=REJECTED)
    if len(found) == 1:
        added = ACCEPT % found[0]
        return _decision("delegated_recommendation", None, found, found[0], added, settles=one)
    if request["made"] < limit:
        added = REQUEST.format(id=one)
        return _decision("recommendation_requested", None, found, added=added, request_id=one)
    return _decision("unresolved", None, found, added=UNRESOLVED, request_id=one)


def decide(text, status, reply, request_id, limit):
    """The decision on a message the Client had. `reply` is the Client's
    approved reply (None when there is none), `request_id` the id a
    recommendation request gets if this decision makes one."""
    found = recommendations(text)
    if status == "terminal":
        return _decision("terminal_error", reply, found)
    if status == "answered":
        return _decision("client_answer", reply, found)
    if status != "not_answered":
        raise ValueError(f"unknown client status: {status!r}")
    if len(found) == 1:
        added = ACCEPT % found[0]
        return _decision("delegated_recommendation", reply, found, found[0], added)
    if limit > 0:
        added = REQUEST.format(id=request_id)
        return _decision(
            "recommendation_requested", reply, found, added=added, request_id=request_id
        )
    return _decision("unresolved", reply, found, added=UNRESOLVED)

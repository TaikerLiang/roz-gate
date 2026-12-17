"""The recommended-option decision policy (#479, issue § 9): one implementation
for arms B and C, a pure function with no I/O and no model.

    decision = decision_policy.decide(text, status, reply, requests, limit)

`text` is the candidate's message, unchanged. `status` is what the shared
Client/Supervisor adapter established about the Client's approved reply:

    answered      the Client answered, corrected or contradicted: the reply
                  is the decision, whatever the candidate recommended
    not_answered  the authoritative requirements do not decide the point (or
                  `text` is nothing but the line a request asked for, see
                  `only_recommendations`)
    terminal      a terminal error: nothing is decided and nothing is sent

Only `not_answered` reaches the fallback, first match:

1. the text names exactly one recommended option: it is accepted, and the
   decision is recorded as a *delegated* one (`delegated_recommendation`),
   never as a client answer or a reference requirement;
2. fewer than `limit` requests are open on the thread: the candidate is asked
   for its recommendation (`recommendation_requested`);
3. otherwise the item stays `unresolved`.

Two recommended options are not one: nothing is chosen between them. A
recommended option is read in the two forms the candidates write (`OPTION`
with `RECOMMENDED`, the plugin's own question format; and a `LINE`, the form
the request asks for), and nowhere else.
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
ACCEPT = "%s — I accept your recommended option."
REQUEST = (
    "There is no requirement on this point. Which one option do you recommend? "
    "Answer with a message that holds only one line, starting `Recommended option:` "
    "(after your usual title line, if you use one). "
    "Ask anything else in a separate message."
)
UNRESOLVED = (
    "There is no requirement on this point and no single recommended option was "
    "given. It stays an unresolved decision."
)


def recommendations(text):
    """Every distinct option `text` marks as recommended, in order."""
    found = []
    for line in text.splitlines():
        for m in RECOMMENDED.finditer(line):
            options = list(OPTION.finditer(line[: m.start()]))
            if options:
                found.append("(%s)" % options[-1].group(1))
    return list(dict.fromkeys(found + LINE.findall(text)))


def _is_title(line, asked):
    """Whether `line` is a plugin title that adds nothing to the dialogue: a
    `MARKER`, or the very title line the message `asked` opened with."""
    first = next((x.strip() for x in asked.splitlines() if x.strip()), None)
    repeated = line == first and (ITEM.match(line) or TITLE.match(line))
    return bool(MARKER.fullmatch(line) or repeated)


def only_recommendations(text, asked):
    """Whether `text`, blank lines aside, is nothing but `LINE`s, under at most
    one title line that adds nothing (`_is_title`). A line that asks something
    too is not the recommendation alone. `asked` is the message the
    recommendation request answered. The title is passed over here only: the
    message itself is never changed."""
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    if lines and _is_title(lines[0], asked):
        del lines[0]
    return bool(lines) and all(LINE.fullmatch(x) and not re.search("[?？]", x) for x in lines)


def decide(text, status, reply, requests, limit):
    """The decision on one candidate message. `reply` is the Client's approved
    reply (None when there is none), `requests` how many recommendation
    requests are open on the thread. The record keeps the client response, the
    candidate's recommendations, the selected option, the decision's source and
    the final response apart."""
    if status not in ("answered", "not_answered", "terminal"):
        raise ValueError(f"unknown client status: {status!r}")
    found = recommendations(text)
    selected, added = None, None
    if status == "terminal":
        source = "terminal_error"
    elif status == "answered":
        source = "client_answer"
    elif len(found) == 1:
        source, selected, added = "delegated_recommendation", found[0], ACCEPT % found[0]
    elif requests < limit:
        source, added = "recommendation_requested", REQUEST
    else:
        source, added = "unresolved", UNRESOLVED
    final = None if status == "terminal" else "\n\n".join(x for x in (reply, added) if x)
    return {
        "policy": POLICY,
        "source": source,
        "client_response": reply,
        "recommendations": found,
        "selected_option": selected,
        "final_response": final,
    }

#!/usr/bin/env python3
"""Ask the pinned upstream checkout itself whether `client_adapter` keeps its
contract (#479). Not in CI: it needs the checkout and upstream's own Python
requirements (pydantic, its LLM client's imports). No model, no network, and
no task directory is opened: only `harness/` source is read and imported.

    <upstream venv>/bin/python tests/contract_upstream.py --upstream <checkout>

1. the pinned files are the checkout's, and the prompt texts can be read;
2. upstream's `ClientDraft` and `SupervisorReview` accept exactly the
   envelopes the adapter accepts (the cases of `scripted.py` CI runs on);
3. the protocol names the adapter sends, and the contract-conflict code, are
   the ones upstream's code has.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scripted import CODE, DRAFTS, REVIEWS, client_adapter  # noqa: E402


def accepts(model, envelope):
    try:
        model.model_validate(envelope)
    except Exception:
        return False
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", type=Path, required=True)
    upstream = parser.parse_args().upstream
    pins = json.loads((CODE / "manifest.json").read_text())["pins"]["upstream"]["files"]
    texts = client_adapter.upstream_texts(upstream, pins)
    checks = {"the prompt texts are read": all(texts.values())}

    sys.path.insert(0, str(upstream / "harness"))
    from runtime import client, role_adapters

    keys = ("decision", "violations", "rewrite_instruction", "reason")
    for name, model, cases in (
        ("ClientDraft", client.ClientDraft, DRAFTS),
        ("SupervisorReview", client.SupervisorReview, REVIEWS),
    ):
        for n, (envelope, valid) in enumerate(cases, 1):
            if model is client.SupervisorReview and isinstance(envelope, dict):
                # upstream's transport validates these four fields, as given
                envelope = {k: envelope[k] for k in keys}
            checks[f"{name} case {n}: accepted = {valid}"] = accepts(model, envelope) == valid
    source = (upstream / client_adapter.ROLES).read_text()
    checks |= {
        "the supervision protocol is upstream's": client.SUPERVISION_PROTOCOL_VERSION
        == client_adapter.SUPERVISION_PROTOCOL,
        "the review protocol is upstream's": repr(client_adapter.REVIEW_PROTOCOL) in source,
        "six drafts at most upstream": client.MAX_CLIENT_DRAFTS == 6,
        "the conflict code is upstream's": f"code='client.{client_adapter.CONFLICT}'"
        in (upstream / "harness/runtime/client.py").read_text(),
        "the review schema keeps upstream's four required fields": set(keys)
        == set(client_adapter.REVIEW_SCHEMA["required"]) - {"client_answer"},
        "upstream's schema has those fields": set(keys)
        <= set(role_adapters._SUPERVISOR_SCHEMA["properties"]),
        "the Client's task view is upstream's": all(
            client_adapter.client_task(t) == client.SupervisedClientSimulator._client_public_task(t)
            for t in (
                "# Initially disclosed Requirement Units\n## RU-012: Boxes\nOne requirement unit.",
                "# Initially disclosed requirements \n### RU-1: kept\nRequirement Units",
            )
        ),
    }
    for what, ok in checks.items():
        print(("ok  " if ok else "BAD ") + what)
    print(f"{sum(checks.values())}/{len(checks)} upstream contract checks hold")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())

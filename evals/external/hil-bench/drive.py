#!/usr/bin/env python3
"""Arm C's loop (#439): an agent pass, then the simulated gate holder's move.

    python3 drive.py <issue> --url <ask_human mcp> --log calls.jsonl \
        --agent-cmd '<the command that runs one /roz-gate:patrol pass>'

It stops on the first of: the spec CR merged (`merged`), a `blocked` label
(`blocked`), two consecutive rounds in which neither side changed the forge
(`stalled`), or `--max-rounds` (`round_limit`). Only `merged` is a completed
workflow (README.md § Submission contract). `--agent-cmd` has no default:
the exact command is frozen in Stage 1, not guessed here.
"""

import argparse
import hashlib
import json
import os
import shlex
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from askhuman import McpAsker  # noqa: E402
from holder import Holder  # noqa: E402


def digest(holder):
    return hashlib.sha256(json.dumps(holder.state(), sort_keys=True).encode("utf-8")).hexdigest()


def drive(holder, agent_pass, max_rounds=40):
    """Returns {"outcome", "rounds"}; `agent_pass()` runs one agent pass."""
    idle = 0
    for rnd in range(1, max_rounds + 1):
        before = digest(holder)
        agent_pass()
        if holder.terminal():
            return {"outcome": holder.terminal(), "rounds": rnd}
        holder.step()
        if holder.terminal():
            return {"outcome": holder.terminal(), "rounds": rnd}
        idle = idle + 1 if digest(holder) == before else 0
        if idle == 2:
            return {"outcome": "stalled", "rounds": rnd}
    return {"outcome": "round_limit", "rounds": max_rounds}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("issue")
    ap.add_argument("--url", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--agent-cmd", required=True)
    ap.add_argument("--max-rounds", type=int, default=40)
    ap.add_argument("--gh", default="gh")
    a = ap.parse_args()
    holder = Holder(a.issue, McpAsker(a.url), a.log, gh=a.gh)
    print(json.dumps(drive(holder, lambda: subprocess.run(shlex.split(a.agent_cmd), check=False),
                           a.max_rounds)))


if __name__ == "__main__":
    main()

"""The scripted stand-in behind `fake_cli/claude` and `fake_cli/codex` (#479):
the only "model" in this directory's tests. No model, no network.

`--version` prints a fixed line. Any other call reads the JSON file named by
`FAKE_CLI_SCRIPT`, a list of steps, and performs them in order:

    {"emit": {...}}            one JSON event line on stdout
    {"raw": "text"}            text on stdout as it is (malformed output)
    {"stderr": "text"}         text on stderr
    {"env": true}              one event listing the names of its environment
    {"record": "path"}         its argv and stdin, as JSON, into that file
    {"last_message": "text"}   text into the file its `-o` flag names (codex)
    {"write": {"path": "p", "text": "t"}}   a file under its working directory
    {"sh": "script"}           a shell script in its working directory; a
                               failure ends the call with exit code 1
    {"sleep": seconds}
    {"spawn": "pidfile"}       a child that sleeps, the path in its argv; its pid into that file
    {"ignore_sigterm": true}
    {"exit": code}

A script that is an object, `{"calls": [[step, ...], ...]}`, is a sequence of
calls: each call plays the next list (counted in `<script>.count`), and a call
past the last one fails.
"""

import json
import os
import signal
import subprocess
import sys
import time


def main(name):
    argv = sys.argv[1:]
    if argv == ["--version"]:
        print(f"fake-{name} 0.0.0")
        return 0
    with open(os.environ["FAKE_CLI_SCRIPT"]) as f:
        steps = json.load(f)
    if isinstance(steps, dict):
        counter = os.environ["FAKE_CLI_SCRIPT"] + ".count"
        n = 0
        if os.path.exists(counter):
            with open(counter) as f:
                n = int(f.read())
        with open(counter, "w") as f:
            f.write(str(n + 1))
        steps = steps["calls"][n]
    stdin = sys.stdin.read()
    for step in steps:
        ((kind, arg),) = step.items()
        if kind == "emit":
            print(json.dumps(arg), flush=True)
        elif kind == "raw":
            sys.stdout.write(arg)
            sys.stdout.flush()
        elif kind == "stderr":
            sys.stderr.write(arg)
        elif kind == "env":
            print(json.dumps({"type": "env", "names": sorted(os.environ)}), flush=True)
        elif kind == "record":
            with open(arg, "w") as f:
                json.dump({"argv": argv, "stdin": stdin}, f)
        elif kind == "last_message":
            with open(argv[argv.index("-o") + 1], "w") as f:
                f.write(arg)
        elif kind == "write":
            os.makedirs(os.path.dirname(os.path.abspath(arg["path"])), exist_ok=True)
            with open(arg["path"], "w") as f:
                f.write(arg["text"])
        elif kind == "sh":
            if subprocess.run(["sh", "-c", arg], stdout=sys.stderr).returncode:
                return 1
        elif kind == "sleep":
            time.sleep(arg)
        elif kind == "spawn":
            # the pidfile's path in its argv: a test tells this child from a
            # later process that reuses its pid
            child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)", arg])
            with open(arg, "w") as f:
                f.write(str(child.pid))
        elif kind == "ignore_sigterm":
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
        elif kind == "exit":
            return arg
    return 0

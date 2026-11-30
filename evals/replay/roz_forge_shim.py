#!/usr/bin/env python3
"""The eval sandbox's stand-in for `bin/roz-forge` (#259).

A SUT session's plugin copy gets this file as `bin/roz-forge` and the real
tool beside it as `bin/roz-forge.real`. The real tool cannot work in a
sandbox: there is no bot key, and `origin` is a local bare repository, so
every call refuses (exit 2) and a bot-mode fixture stops at its first forge
write. The 2026-11-30 F-63 treatment run did exactly that. Its spec was
never pushed, so it was scored as missing P1 and P2.

The stand-in keeps everything the real tool decides except the credential:
- the usage;
- the config-block refusals (user mode, a forge mismatch, no `bot_login`);
- the push shape;
- the scrubbed child environment.

It obtains no credential. It runs `gh` / `glab` against the forge stub on
`PATH`, and pushes to the local `origin` as given. The checkout is never
written: `install` acts only on a session's own plugin copy.
"""

import importlib.machinery
import importlib.util
import os
import shutil
import subprocess
import sys

REAL = "roz-forge.real"


def install(plugin):
    """Swap the stand-in into a plugin copy. False when it has no bin/roz-forge."""
    tool = os.path.join(plugin, "bin", "roz-forge")
    if not os.path.isfile(tool):
        return False
    os.replace(tool, os.path.join(plugin, "bin", REAL))
    shutil.copyfile(os.path.abspath(__file__), tool)
    os.chmod(tool, 0o755)
    return True


def load_real():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), REAL)
    loader = importlib.machinery.SourceFileLoader("roz_forge", path)
    spec = importlib.util.spec_from_loader("roz_forge", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def main(argv):
    real = load_real()

    def credential(cfg):
        return "", "localhost"      # the stub checks no token

    def run_push(cfg, rest):
        upstream, branch = real.push_args(rest)
        if real.git("config", "--get-all", "remote.origin.pushurl"):
            raise real.Refused("remote.origin.pushurl is set — roz-forge would add a second "
                               "push destination")
        cmd = ["git", "push"] + ([upstream] if upstream else []) + ["origin", branch]
        return subprocess.run(cmd, env=real.child_env({})).returncode

    real.credential = credential
    real.run_push = run_push
    return real.main(argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

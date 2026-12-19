"""Where a run's model processes live (#479, README § Execution placement):
the command lines of the candidate's container and of the evaluator's, and
the two things that can run them.

    box = sandbox.Docker(name, sandbox.candidate_create(...), workdir, cli)
    box.start(); box.put(workspace, "."); cli_claude.run(..., cli=box.cli(names))
    box.get("specification", out); box.stop()

A candidate container has no mount at all: files go in and come out with
`docker cp`, so no path of the host, of the ground truth or of the evaluator
exists inside it. The evaluator's container has exactly one, its own working
directory, at the same absolute path as on the host, so that a path the
adapter writes means the same file on both sides. An image is named by its
id, never by a tag. A variable reaches a process by name only (`-e NAME`):
its value is in the docker client's environment, never on a command line.
Ending a run removes the container, by its own name, and with it every
process a timed-out call left behind.

`Docker` is the live path. No test starts a container: the tests check these
command lines, and run the pipeline in `Local`, a plain directory with a
plain process and no isolation whatever. Nothing in `spec_eval.py` builds a
`Local`.

Not here, and not decided: which image carries which CLI, and the network a
container gets. Both are parameters (manifest `containers`, null until the
live-preflight proposal). The network allow-list is PR 4's, with its probes.
"""

import posixpath
import re
import shutil
import subprocess
from pathlib import Path

PREFIX = "spec479-"
IMAGE_ID = re.compile(r"sha256:[0-9a-f]{64}")
# how a container names the host, where arm C's forge listens
HOST = "host.docker.internal"


def pinned(image):
    if not IMAGE_ID.fullmatch(image or ""):
        raise ValueError("an image is named by its id (sha256:…), never by a tag")
    return image


def candidate_create(name, image, platform, resources, network, workdir):
    """`docker create` for one candidate run: the task's own limits, one
    network, no mount, no variable."""
    return [
        "docker", "create", "--name", PREFIX + name, "--platform", platform,
        "--cpus", str(resources["cpus"]), "--memory", "%dm" % resources["memory_mb"],
        "--pids-limit", str(resources["pids"]), "--network", network, "-w", workdir,
        pinned(image), "sleep", "infinity",
    ]  # fmt: skip


def evaluator_create(name, image, network, directory):
    """`docker create` for the evaluator roles of one run, or for one
    judgment: their own working directory and nothing else of the host."""
    d = str(Path(directory).resolve())
    return [
        "docker", "create", "--name", PREFIX + name, "--network", network,
        "-v", f"{d}:{d}", "-w", d, pinned(image), "sleep", "infinity",
    ]  # fmt: skip


def exec_prefix(name, workdir, env_names, cli):
    """What stands before a CLI's own arguments: the adapters' `cli`."""
    names = [x for n in env_names for x in ("-e", n)]
    return ["docker", "exec", "-i", "-w", workdir, *names, PREFIX + name, *cli]


class Docker:
    host = HOST
    cwd = None  # the docker client runs wherever the driver does

    def __init__(self, name, create, workdir, cli, run=subprocess.run):
        self.name, self.create, self.workdir, self.cli_argv = name, create, workdir, list(cli)
        self.run = run

    def _docker(self, *argv, check=True):
        return self.run(["docker", *argv], check=check, capture_output=True, text=True)

    def path(self, path):
        return posixpath.join(self.workdir, path)

    def start(self):
        self.run(self.create, check=True, capture_output=True, text=True)
        self._docker("start", PREFIX + self.name)

    def sh(self, script, check=True):
        return self._docker(
            "exec", "-w", self.workdir, PREFIX + self.name, "sh", "-c", script, check=check
        )

    def put(self, source, dest):
        """The content of a host directory into a directory of the container."""
        self._docker("exec", PREFIX + self.name, "mkdir", "-p", self.path(dest))
        self._docker("cp", f"{Path(source)}/.", f"{PREFIX}{self.name}:{self.path(dest)}")

    def get(self, path, dest):
        """A directory of the container to a new host directory. False only
        when the container is shown to have none (`test -d` says so); any
        other failure, of the probe or of the copy, raises: a directory that
        could not be fetched is never taken for one that is not there."""
        probe = self._docker("exec", PREFIX + self.name, "test", "-d", self.path(path), check=False)
        if probe.returncode == 1:
            return False
        if probe.returncode:
            raise subprocess.CalledProcessError(probe.returncode, probe.args)
        copy = self._docker("cp", f"{PREFIX}{self.name}:{self.path(path)}", str(dest), check=False)
        if copy.returncode:
            raise subprocess.CalledProcessError(copy.returncode, copy.args)
        return True

    def cli(self, env_names=()):
        return exec_prefix(self.name, self.workdir, env_names, self.cli_argv)

    def stop(self):
        self._docker("rm", "-f", PREFIX + self.name, check=False)


class Local:
    """NOT a sandbox: a directory and a plain process, for the tests, which
    play a scripted CLI in it. It isolates nothing and no live run may use it."""

    host = "127.0.0.1"

    def __init__(self, root, cli):
        self.root, self.cli_argv, self.stopped = Path(root), list(cli), False
        self.cwd = self.workdir = self.root / "workspace"

    def path(self, path):
        # an absolute path of the container is a path under this directory
        return self.root / path.lstrip("/") if path.startswith("/") else self.workdir / path

    def start(self):
        self.workdir.mkdir(parents=True)

    def sh(self, script, check=True):
        return subprocess.run(
            ["sh", "-c", script], cwd=self.workdir, check=check, capture_output=True, text=True
        )

    def put(self, source, dest):
        shutil.copytree(source, self.path(dest), dirs_exist_ok=True)

    def get(self, path, dest):
        # the same contract as Docker.get: absent is False, a failed copy raises
        if not self.path(path).is_dir():
            return False
        shutil.copytree(self.path(path), dest, symlinks=True)
        return True

    def cli(self, env_names=()):
        return self.cli_argv

    def stop(self):
        self.stopped = True

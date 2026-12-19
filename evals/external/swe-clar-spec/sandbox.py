"""Where a run's model processes live (#479, README § Execution placement):
the command lines of the candidate's container and of the evaluator's, and
the two things that can run them.

    box = sandbox.Docker(name, sandbox.candidate_create(...), workdir, cli)
    box.start(); box.put(workspace, "."); cli_claude.run(..., cli=box.cli(names))
    box.get("specification", out); box.stop()

No container has a mount (the evaluator's: ruling of 2026-12-19): files go
in and come out with `docker cp`, so no path of the host, of the ground
truth or of a run exists inside one. The evaluator's working directory is
`/work`, a plain directory of its container, run as uid 1000; for each call
`cli_codex` empties it and copies the output schema in, and copies the final
message out (`clear`, `put_file`, `get(..., "-f")`); the event stream comes
back over stdout. An image is named by its
id, never by a tag. A variable reaches a process by name only (`-e NAME`):
its value is in the docker client's environment, never on a command line.
Ending a run removes the container, by its own name, and with it every
process a timed-out call left behind.

`Docker` is the live path. No test starts a container: the tests check these
command lines, and run the pipeline in `Local`, a plain directory with a
plain process and no isolation whatever, which keeps the same contract
(`put`, `get`, `clear`, `put_file`). Nothing in `spec_eval.py` builds a
`Local`.

Not here, and not decided: which image carries which CLI, and the network a
container gets. Both are parameters (manifest `containers`, null until the
live-preflight proposal). The network allow-list is PR 4's, with its probes.
"""

import json
import posixpath
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

PREFIX = "spec479-"
EVALUATOR_DIR = "/work"
EVALUATOR_USER = CANDIDATE_USER = "1000:1000"
IMAGE_ID = re.compile(r"sha256:[0-9a-f]{64}")
# how a container names the host, where arm C's forge listens
HOST = "host.docker.internal"


class ContainerMismatch(RuntimeError):
    """A started container that is not what its `docker create` asked for:
    an integrity violation (`proc.INTEGRITY`, `container_mismatch`), found
    before any model call."""

    def __init__(self, name, problems):
        super().__init__("%s: %s" % (name, "; ".join(problems)))
        self.name, self.problems = name, problems


def asked(create):
    """What a `docker create` command line asks for, as `inspect` shows it."""

    def value(flag):
        return create[create.index(flag) + 1] if flag in create else None

    return {"image": create[-3], "user": value("--user"), "network": value("--network"),
            "workdir": value("-w")}  # fmt: skip


def mismatches(container, want):
    """How a container, as `docker inspect` gives it, differs from `want`
    (`asked`): its image, user, network and working directory, and any
    mount or privilege at all."""
    config, host = container["Config"], container["HostConfig"]
    got = {"image": container["Image"], "user": config.get("User") or None,
           "network": host.get("NetworkMode"), "workdir": config.get("WorkingDir")}  # fmt: skip
    found = ["%s %r, not %r" % (k, got[k], v) for k, v in want.items() if got[k] != v]
    if container.get("Mounts") or host.get("Binds"):
        found.append("%d mount(s)" % len(container.get("Mounts") or host.get("Binds")))
    if host.get("Privileged"):
        found.append("privileged")
    return found


def pinned(image):
    if not IMAGE_ID.fullmatch(image or ""):
        raise ValueError("an image is named by its id (sha256:…), never by a tag")
    return image


def candidate_create(name, image, platform, resources, network, workdir):
    """`docker create` for one candidate run: uid 1000 (upstream's candidate
    uid), the task's own limits, one network, no mount, no variable."""
    return [
        "docker", "create", "--name", PREFIX + name, "--platform", platform,
        "--user", CANDIDATE_USER,
        "--cpus", str(resources["cpus"]), "--memory", "%dm" % resources["memory_mb"],
        "--pids-limit", str(resources["pids"]), "--network", network, "-w", workdir,
        pinned(image), "sleep", "infinity",
    ]  # fmt: skip


def evaluator_create(name, image, network):
    """`docker create` for the evaluator roles of one run, or for one
    judgment: uid 1000 in `/work`, one network, no mount, no variable."""
    return [
        "docker", "create", "--name", PREFIX + name, "--network", network,
        "--user", EVALUATOR_USER, "-w", EVALUATOR_DIR, pinned(image), "sleep", "infinity",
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
        """Create, start, then inspect: a container that is not the one asked
        for raises `ContainerMismatch` before anything runs in it."""
        self.run(self.create, check=True, capture_output=True, text=True)
        self._docker("start", PREFIX + self.name)
        (container,) = json.loads(self._docker("inspect", PREFIX + self.name).stdout)
        problems = mismatches(container, asked(self.create))
        if problems:
            raise ContainerMismatch(PREFIX + self.name, problems)

    def sh(self, script, check=True):
        return self._docker(
            "exec", "-w", self.workdir, PREFIX + self.name, "sh", "-c", script, check=check
        )

    def put(self, source, dest):
        """The content of a host directory into a directory of the container.
        A directory outside the working one is made by root (the container's
        user may not write there; what `docker cp` brings keeps its modes)."""
        root = ["-u", "0"] if dest.startswith("/") else []
        self._docker("exec", *root, PREFIX + self.name, "mkdir", "-p", self.path(dest))
        self._docker("cp", f"{Path(source)}/.", f"{PREFIX}{self.name}:{self.path(dest)}")
        if root:
            # docker cp leaves root's files as they were on the host: what
            # is put outside the workspace is readable, and not writable, by
            # the container's user (ruling D)
            self._docker("exec", *root, PREFIX + self.name, "chmod", "-R", "a+rX,go-w",
                         self.path(dest))  # fmt: skip

    def put_file(self, source, name):
        """One host file into the working directory, as `name`."""
        self._docker("cp", str(source), f"{PREFIX}{self.name}:{self.path(name)}")

    def clear(self):
        """The working directory emptied: what one call left is not the next one's."""
        self._docker("exec", PREFIX + self.name, "find", self.workdir, "-mindepth", "1", "-delete")

    def get(self, path, dest, kind="-d"):
        """A directory (`kind` "-d") or a file ("-f") of the container to a
        new host path. False only when the container is shown to have none
        (`test` says so); any other failure, of the probe or of the copy,
        raises: what could not be fetched is never taken for what is not there."""
        probe = self._docker("exec", PREFIX + self.name, "test", kind, self.path(path), check=False)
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

    def __init__(self, root, cli, workdir="workspace", image=None):
        self.root, self.cli_argv, self.stopped = Path(root), list(cli), False
        self.cwd = self.workdir = self.root / workdir
        self.image = image  # a directory standing for the image's working directory

    def path(self, path):
        # an absolute path of the container is a path under this directory
        return self.root / path.lstrip("/") if path.startswith("/") else self.workdir / path

    def start(self):
        if self.image:
            shutil.copytree(self.image, self.workdir, symlinks=True)
        else:
            self.workdir.mkdir(parents=True)

    def sh(self, script, check=True):
        # a script here runs on the host (arm C's clone removes `.git`): only
        # in the box's own working directory, under the system's temp dir
        root, cwd = self.root.resolve(), self.workdir.resolve()
        temp = Path(tempfile.gettempdir()).resolve()
        if not (root.is_relative_to(temp) and root != temp and cwd.is_relative_to(root)):
            raise RuntimeError(f"Local.sh refused: {cwd} is not a box under {temp}")
        return subprocess.run(
            ["sh", "-c", script], cwd=self.workdir, check=check, capture_output=True, text=True
        )

    def put(self, source, dest):
        shutil.copytree(source, self.path(dest), dirs_exist_ok=True)

    def put_file(self, source, name):
        shutil.copyfile(source, self.path(name))

    def clear(self):
        for p in self.workdir.iterdir():
            shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink()

    def get(self, path, dest, kind="-d"):
        # the same contract as Docker.get: absent is False, a failed copy raises
        if kind == "-f":
            if not self.path(path).is_file():
                return False
            shutil.copyfile(self.path(path), dest)
            return True
        if not self.path(path).is_dir():
            return False
        shutil.copytree(self.path(path), dest, symlinks=True)
        return True

    def cli(self, env_names=()):
        return self.cli_argv

    def stop(self):
        self.stopped = True

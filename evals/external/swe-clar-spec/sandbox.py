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

A live container sits alone on an internal network of its own, which has no
route out, and reaches the outside through its doors (README § Network
allow-list): `egress`, an `egress.py` proxy with the role's allow-list, and,
for arm C, `forge`, a relay to the forge on the host and nothing else. Each
door is a container from the evaluator's image, on that network and on the
manifest's `network`, created, checked and removed with the container it
serves. A CLI is given the proxy (`HTTPS_PROXY`), and the forge is reached
past it (`NO_PROXY`). Docker's DNS answers a reverse lookup on the internal
network with a container's name: a run's containers get names that name
nothing (`opaque`).

Not here, and not decided: which image carries which CLI, and which outside
network the doors use. Both are parameters (manifest `containers`, null until
the live-preflight proposal is ruled).
"""

import json
import os
import posixpath
import re
import secrets
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path

PREFIX = "spec479-"
EVALUATOR_DIR = "/work"
EVALUATOR_USER = CANDIDATE_USER = "1000:1000"
IMAGE_ID = re.compile(r"sha256:[0-9a-f]{64}")
# how a door names the host, where arm C's forge listens
HOST = "host.docker.internal"
# a container's doors, by their names on its internal network
PROXY, FORGE = "egress", "forge"
PROXY_PORT, FORGE_PORT = 3128, 8080
EGRESS = "/opt/spec479/egress.py"
# what a CLI is given: the proxy, and the forge past it. No secret: by value
PROXY_ENV = {"HTTPS_PROXY": "http://%s:%d" % (PROXY, PROXY_PORT), "NO_PROXY": FORGE}
# the bound of every check's script in a container (`sh`): the workspace's
# walk, its repository, arm C's clone and trees. A check that hangs ends the
# run `infrastructure`, sealed, never a run left unsealed
SH_TIMEOUT = 300


def copy_entry(source, dest):
    """One entry of a directory fetched by `Local.get`: a regular file
    copied; a FIFO made anew, unopened (opening one waits for a writer); any
    other kind (a socket, a device) left out. Only the tests use it."""
    mode = os.lstat(source).st_mode
    if stat.S_ISREG(mode):
        shutil.copy2(source, dest)
    elif stat.S_ISFIFO(mode):
        os.mkfifo(dest)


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

    image = next(a for a in create if IMAGE_ID.fullmatch(a))
    return {"image": image, "user": value("--user"), "network": value("--network"),
            "workdir": value("-w")}  # fmt: skip


def opaque():
    """A name for a run's container that names no run, no arm and no task."""
    return secrets.token_hex(6)


def internal(name):
    """The internal network of container `name`: no route out, its doors only."""
    return PREFIX + name + "-net"


def door_create(name, image, outside, allow=(), forward=None):
    """`docker create` for a door: `egress.py` as uid 1000 on the `outside`
    network, the role's allow-list (`allow`) or one relay to a host port
    (`forward`), no mount, no variable."""
    argv = ["docker", "create", "--name", PREFIX + name, "--network", outside,
            "--user", EVALUATOR_USER, "-w", EVALUATOR_DIR, pinned(image),
            "python3", EGRESS]  # fmt: skip
    # egress.py binds its relays where its proxy listens
    argv += ["--listen", "0.0.0.0:%d" % PROXY_PORT]
    if forward is None:
        return argv + [x for a in allow for x in ("--allow", a)]
    # the forge's door has an empty allow-list: it refuses every tunnel
    return argv + ["--forward", "%d=%s:%d" % (FORGE_PORT, HOST, forward)]


def network_problems(container, want):
    """How a container's networks differ from `want`, {network: alias or
    None}: exactly those networks, each with its alias."""
    found = (container.get("NetworkSettings") or {}).get("Networks") or {}
    if set(found) != set(want):
        return ["networks %s, not %s" % (sorted(found), sorted(want))]
    return ["no alias %r on %s" % (a, n) for n, a in sorted(want.items())
            if a and a not in ((found[n] or {}).get("Aliases") or [])]  # fmt: skip


# a door listens before anything is sent through it
READY = """import socket, time
for _ in range(50):
    try:
        socket.create_connection(("127.0.0.1", %d), 1).close()
        break
    except OSError:
        time.sleep(0.1)
else:
    raise SystemExit("the door is not listening")
"""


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


# whether a path of the container is a directory (-d) or a file (-f), said on stdout
HAS = 'if test "$1" "$2"; then echo present; else echo absent; fi'


def exec_prefix(name, workdir, env_names, cli):
    """What stands before a CLI's own arguments: the adapters' `cli`."""
    names = [x for n in env_names for x in ("-e", n)]
    return ["docker", "exec", "-i", "-w", workdir, *names, PREFIX + name, *cli]


class Docker:
    cwd = None  # the docker client runs wherever the driver does

    def __init__(self, name, create, workdir, cli, run=subprocess.run, egress=None):
        """`egress` ({image, outside, allow}): the container's own internal
        network and doors, which `start` makes and `stop` removes; `create`
        must then name `internal(name)` as its network. Every live container
        has them."""
        self.name, self.create, self.workdir, self.cli_argv = name, create, workdir, list(cli)
        self.run, self.egress, self.doors = run, egress, []

    def _docker(self, *argv, check=True, **kw):
        return self.run(["docker", *argv], check=check, capture_output=True, text=True, **kw)

    def path(self, path):
        return posixpath.join(self.workdir, path)

    def _started(self, name, create, want=None, door=None):
        """Create and start one container, then inspect it: one that is not
        the one asked for, or not on exactly the networks `want` names (with
        their aliases), raises `ContainerMismatch`. A `door` is also put on
        the internal network, under that name, before it starts."""
        self.run(create, check=True, capture_output=True, text=True)
        if door:
            self._docker("network", "connect", "--alias", door, internal(self.name),
                         PREFIX + name)  # fmt: skip
        self._docker("start", PREFIX + name)
        (container,) = json.loads(self._docker("inspect", PREFIX + name).stdout)
        problems = mismatches(container, asked(create))
        problems += network_problems(container, want) if want else []
        if problems:
            raise ContainerMismatch(PREFIX + name, problems)

    def _door(self, door, **kw):
        name, e = "%s-%s" % (self.name, door), self.egress
        self.doors.append(name)
        create = door_create(name, e["image"], e["outside"], **kw)
        self._started(name, create, {e["outside"]: None, internal(self.name): door}, door)
        port = FORGE_PORT if kw.get("forward") is not None else PROXY_PORT
        self._docker("exec", PREFIX + name, "python3", "-I", "-c", READY % port)

    def start(self):
        """The internal network and the proxy's door first, when there are
        doors; then the container. Each is inspected after it starts: one that
        is not the one asked for raises `ContainerMismatch` before anything
        runs in the container."""
        want = None
        if self.egress:
            self._docker("network", "create", "--internal", internal(self.name))
            self._door(PROXY, allow=self.egress["allow"])
            want = {internal(self.name): None}
        self._started(self.name, self.create, want)

    def forward(self, port):
        """Where the container reaches the host's `port` (arm C's forge): its
        forge door, which relays to that port and nothing else."""
        self._door(FORGE, forward=port)
        return FORGE, FORGE_PORT

    def sh(self, script, check=True):
        """A check's script in the container, bounded by `SH_TIMEOUT`: past it
        `subprocess.TimeoutExpired` is raised (the run ends `infrastructure`,
        sealed) and `stop` ends what the script left running."""
        return self._docker(
            "exec", "-w", self.workdir, PREFIX + self.name, "sh", "-c", script, check=check,
            timeout=SH_TIMEOUT,
        )  # fmt: skip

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
        """One host file into the working directory, as `name`, readable by
        the container's user: `docker cp` keeps the host's owner and mode."""
        self._docker("cp", str(source), f"{PREFIX}{self.name}:{self.path(name)}")
        self._docker("exec", "-u", "0", PREFIX + self.name, "chmod", "a+r,go-w", self.path(name))

    def clear(self):
        """The working directory emptied: what one call left is not the next one's."""
        self._docker("exec", PREFIX + self.name, "find", self.workdir, "-mindepth", "1", "-delete")

    def get(self, path, dest, kind="-d"):
        """A directory (`kind` "-d") or a file ("-f") of the container to a
        new host path. False only when the container is shown to have none
        (`test` says so); any other failure, of the probe or of the copy,
        raises: what could not be fetched is never taken for what is not there.
        `docker exec` exits 1 when the container is gone or stopped, as `test`
        does for a missing path: the answer is read from what the probe
        prints, never from an exit code."""
        probe = self._docker("exec", PREFIX + self.name, "sh", "-c", HAS, "sh", kind,
                             self.path(path), check=False)  # fmt: skip
        if probe.returncode == 0 and probe.stdout == "absent\n":
            return False
        if probe.returncode or probe.stdout != "present\n":
            raise subprocess.CalledProcessError(probe.returncode, probe.args)
        copy = self._docker("cp", f"{PREFIX}{self.name}:{self.path(path)}", str(dest), check=False)
        if copy.returncode:
            raise subprocess.CalledProcessError(copy.returncode, copy.args)
        return True

    def cli(self, env_names=()):
        argv = exec_prefix(self.name, self.workdir, env_names, self.cli_argv)
        if self.egress:
            given = [x for k, v in PROXY_ENV.items() for x in ("-e", f"{k}={v}")]
            argv[argv.index(PREFIX + self.name) : argv.index(PREFIX + self.name)] = given
        return argv

    def stop(self):
        """The container, its doors, then its network: every process a call
        left behind ends with them. Whatever of them a startup that failed
        part way had made is removed the same way. Then each is looked for by
        name: returns what is left (or could not be checked), [] when all is
        gone. Docker answers "No such container" and "network ... not found"
        for one that is gone (shown on Docker 29)."""
        containers = [PREFIX + name for name in [self.name, *self.doors]]
        networks = [internal(self.name)] if self.egress else []
        for name in containers:
            self._docker("rm", "-f", name, check=False)
        for name in networks:
            self._docker("network", "rm", name, check=False)
        left = []
        for kind, name in [("container", n) for n in containers] + [
            ("network", n) for n in networks
        ]:
            seen = self._docker(kind, "inspect", name, check=False)
            said = (seen.stderr or "").strip()
            if seen.returncode == 0:
                left.append(f"{kind} {name} still exists")
            elif "no such" not in said.lower() and "not found" not in said.lower():
                left.append(f"{kind} {name} could not be checked: {said}")
        return left


class Local:
    """NOT a sandbox: a directory and a plain process, for the tests, which
    play a scripted CLI in it. It isolates nothing and no live run may use it."""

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
            ["sh", "-c", script], cwd=self.workdir, check=check, capture_output=True, text=True,
            timeout=SH_TIMEOUT,
        )  # fmt: skip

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
        # as `docker cp` brings them: a FIFO comes as a FIFO, never opened
        shutil.copytree(self.path(path), dest, symlinks=True, copy_function=copy_entry)
        return True

    def cli(self, env_names=()):
        return self.cli_argv

    def forward(self, port):
        return "127.0.0.1", port

    def stop(self):
        self.stopped = True
        return []

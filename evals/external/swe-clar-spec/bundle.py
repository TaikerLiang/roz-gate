"""The specification files of a run, as they were written (#479, issue § 11),
and the seal that makes a finished directory immutable (§ 13).

    bundle.collect(source, run_dir)   # artifacts/ and artifact-manifest.json
    bundle.seal(run_dir)              # seal.json, then everything read-only
    bundle.verify(run_dir)            # the problems; [] when nothing changed

No model, and no normalisation: a file is copied byte for byte and listed
with its path, its size and its sha256, in the order of the paths' bytes.
Only plain files are taken; a link or a special file is named in `skipped`
and never followed.

The read-only mode is the guard against an accident, not against the owner
of the files. The check is `verify`: the judge runs it before every judgment
and refuses a directory whose files are not the sealed ones.
"""

import hashlib
import json
import os
import stat
from pathlib import Path

ARTIFACTS = "artifacts"
MANIFEST = "artifact-manifest.json"
SEAL = "seal.json"


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def digest(files):
    """One sha256 over the bundle: each file's hash and path, in order."""
    return sha256("".join(f"{f['sha256']}  {f['path']}\n" for f in files).encode())


def walk(root):
    """Every path under `root` but directories, relative, in the order of its
    bytes; and whether it is a plain file. A linked directory is not entered."""
    found = []
    for base, dirs, names in os.walk(root, followlinks=False):
        linked = [d for d in dirs if (Path(base) / d).is_symlink()]
        for name in names + linked:
            path = Path(base) / name
            plain = stat.S_ISREG(path.lstat().st_mode)
            found.append((path.relative_to(root).as_posix(), plain))
    return sorted(found, key=lambda f: f[0].encode())


def collect(source, run_dir):
    """Copy the specification files under `source` into the run directory and
    write their manifest. A `source` that does not exist is an empty bundle."""
    source, run_dir = Path(source), Path(run_dir)
    (run_dir / ARTIFACTS).mkdir()
    files, skipped = [], []
    for rel, plain in walk(source) if source.is_dir() and not source.is_symlink() else []:
        if not plain:
            skipped.append(rel)
            continue
        data = (source / rel).read_bytes()
        target = run_dir / ARTIFACTS / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "xb") as f:
            f.write(data)
        files.append({"path": rel, "sha256": sha256(data), "bytes": len(data)})
    manifest = {"files": files, "skipped": skipped, "bundle_sha256": digest(files)}
    with open(run_dir / MANIFEST, "x") as f:
        f.write(json.dumps(manifest, indent=2) + "\n")
    return manifest


def write_whole(path, text):
    """`text` at `path`, which did not exist, seen by a reader whole or not
    at all (revision 9: runs and judgments are read while others are
    written): written beside it, then renamed over it."""
    part = Path(path).with_name(Path(path).name + ".part")
    with open(part, "x") as f:
        f.write(text)
    os.replace(part, path)


def seal(directory):
    """Record every file's sha256 in `seal.json`, then take the write
    permission off every file and directory."""
    directory = Path(directory)
    listed = walk(directory)
    if not all(plain for _rel, plain in listed):
        raise ValueError("a sealed directory holds plain files only")
    files = {rel: sha256((directory / rel).read_bytes()) for rel, _plain in listed}
    if (directory / SEAL).exists():
        raise FileExistsError(directory / SEAL)
    write_whole(directory / SEAL, json.dumps({"files": files}, indent=2) + "\n")
    for base, _dirs, names in os.walk(directory, topdown=False):
        for name in names:
            os.chmod(Path(base) / name, 0o444)
        os.chmod(base, 0o555)


def verify(directory):
    """What is no longer as it was sealed."""
    directory = Path(directory)
    if not (directory / SEAL).is_file():
        return ["not sealed"]
    sealed = json.loads((directory / SEAL).read_text())["files"]
    now = {rel: plain for rel, plain in walk(directory) if rel != SEAL}
    problems = [f"{rel}: added after the seal" for rel in now if rel not in sealed]
    for rel, value in sealed.items():
        if not now.get(rel):
            problems.append(f"{rel}: missing")
        elif sha256((directory / rel).read_bytes()) != value:
            problems.append(f"{rel}: changed after the seal")
    if (directory / MANIFEST).is_file():
        manifest = json.loads((directory / MANIFEST).read_text())
        if manifest["bundle_sha256"] != digest(manifest["files"]):
            problems.append("the bundle's digest is not its files'")
        for f in manifest["files"]:
            path = directory / ARTIFACTS / f["path"]
            if not path.is_file() or sha256(path.read_bytes()) != f["sha256"]:
                problems.append(f"{ARTIFACTS}/{f['path']}: not the file the manifest lists")
    return problems

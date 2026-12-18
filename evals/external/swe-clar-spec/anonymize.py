"""The judge's view of a specification bundle (#479, issue § 12): the same
bytes under names that say nothing of the arm or the run.

    docs, mapping = anonymize.view(run_dir)

A file becomes `doc-01`, `doc-02`, … in the bundle's order, keeping a plain
extension. Nothing else is touched: the content is the artifact's, byte for
byte. `mapping` (name to original path) stays in the judgment's own record,
outside what the judge reads. Words in the content that could name the arm
or the run are counted (`mentions`) and left as they are.
"""

import json
import re
from pathlib import Path, PurePosixPath

import bundle

SUFFIX = re.compile(r"\.[A-Za-z0-9]{1,8}")


def view(run_dir):
    run_dir = Path(run_dir)
    files = json.loads((run_dir / bundle.MANIFEST).read_text())["files"]
    docs, mapping = [], {}
    for n, f in enumerate(files, 1):
        suffix = PurePosixPath(f["path"]).suffix
        name = "doc-%02d%s" % (n, suffix if SUFFIX.fullmatch(suffix) else "")
        docs.append({"name": name, "bytes": (run_dir / bundle.ARTIFACTS / f["path"]).read_bytes()})
        mapping[name] = f["path"]
    return docs, mapping


def mentions(docs, words):
    """How often each word occurs in the documents, whatever its case."""
    text = b"\n".join(d["bytes"] for d in docs).lower()
    return {w: text.count(w.lower().encode()) for w in words}

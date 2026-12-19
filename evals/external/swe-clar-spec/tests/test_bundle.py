#!/usr/bin/env python3
"""The specification bundle, the seal and the judge's view (#479).

    python3 tests/test_bundle.py

No model, no network. Invented files in a temporary directory.
"""

import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

CODE = Path(os.environ.get("SPEC_EVAL_DIR") or Path(__file__).resolve().parents[1])
sys.path.insert(0, str(CODE))
import anonymize  # noqa: E402
import bundle  # noqa: E402

FILES = {
    "b.md": b"# B\r\n\r\ntrailing space \n",
    "a/z.md": b"\xff\xfe not text \x00",
    "a.txt": b"",
    "arm-C/07-TASK-C-r1/spec.md": b"The plugin wrote this for arm C.\n",
    "notes.weird-suffix!": b"n",
}


class BundleCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="spec-eval-bundle-")).resolve()
        self.src, self.run = self.tmp / "src", self.tmp / "run"
        self.run.mkdir()
        for name, data in FILES.items():
            (self.src / name).parent.mkdir(parents=True, exist_ok=True)
            (self.src / name).write_bytes(data)

    def collect(self):
        return bundle.collect(self.src, self.run)


class TestCollect(BundleCase):
    def test_the_files_are_listed_in_the_order_of_their_paths(self):
        paths = [f["path"] for f in self.collect()["files"]]
        self.assertEqual(paths, sorted(FILES, key=str.encode))
        self.assertEqual(json.loads((self.run / bundle.MANIFEST).read_text())["files"][0]["path"],
                         paths[0])  # fmt: skip

    def test_every_file_is_kept_byte_for_byte_with_its_hash(self):
        for f in self.collect()["files"]:
            data = (self.run / bundle.ARTIFACTS / f["path"]).read_bytes()
            self.assertEqual(data, FILES[f["path"]])
            self.assertEqual(f["sha256"], hashlib.sha256(data).hexdigest())
            self.assertEqual(f["bytes"], len(data))

    def test_the_bundle_digest_moves_with_a_path_and_with_a_byte(self):
        first = self.collect()["bundle_sha256"]
        files = json.loads((self.run / bundle.MANIFEST).read_text())["files"]
        self.assertEqual(first, bundle.digest(files))
        renamed = [dict(files[0], path="other.md"), *files[1:]]
        changed = [dict(files[0], sha256="0" * 64), *files[1:]]
        self.assertEqual(len({first, bundle.digest(renamed), bundle.digest(changed)}), 3)

    def test_a_link_is_named_and_not_followed(self):
        secret = self.tmp / "secret.md"
        secret.write_text("OUTSIDE")
        (self.src / "link.md").symlink_to(secret)
        (self.src / "linked").symlink_to(self.tmp)
        manifest = self.collect()
        self.assertEqual(manifest["skipped"], ["link.md", "linked"])
        self.assertEqual(len(manifest["files"]), len(FILES))
        self.assertFalse((self.run / bundle.ARTIFACTS / "link.md").exists())

    def test_no_source_is_an_empty_bundle(self):
        manifest = bundle.collect(self.tmp / "absent", self.run)
        self.assertEqual(manifest["files"], [])
        self.assertTrue((self.run / bundle.ARTIFACTS).is_dir())


class TestSeal(BundleCase):
    def setUp(self):
        super().setUp()
        self.collect()
        (self.run / "outcome.json").write_text("{}")
        bundle.seal(self.run)

    def unlock(self, path):
        os.chmod(path, 0o755 if path.is_dir() else 0o644)

    def test_a_sealed_directory_verifies(self):
        self.assertEqual(bundle.verify(self.run), [])

    def test_a_sealed_file_and_directory_refuse_a_write(self):
        with self.assertRaises(PermissionError):
            open(self.run / "outcome.json", "w")
        with self.assertRaises(PermissionError):
            open(self.run / bundle.ARTIFACTS / "b.md", "ab")
        with self.assertRaises(PermissionError):
            open(self.run / "new.json", "x")
        with self.assertRaises(PermissionError):
            open(self.run / bundle.ARTIFACTS / "a" / "new.md", "x")

    def test_a_changed_byte_is_found(self):
        path = self.run / "outcome.json"
        self.unlock(path)
        path.write_text("{ }")
        self.assertEqual(bundle.verify(self.run), ["outcome.json: changed after the seal"])

    def test_a_changed_artifact_is_found(self):
        path = self.run / bundle.ARTIFACTS / "b.md"
        self.unlock(path)
        path.write_bytes(b"# B\n")
        self.assertIn("artifacts/b.md: not the file the manifest lists", bundle.verify(self.run))

    def test_an_added_and_a_missing_file_are_found(self):
        self.unlock(self.run)
        (self.run / "late.json").write_text("{}")
        (self.run / "outcome.json").unlink()
        self.assertEqual(
            bundle.verify(self.run),
            ["late.json: added after the seal", "outcome.json: missing"],
        )

    def test_a_directory_with_no_seal_does_not_verify(self):
        other = self.tmp / "other"
        other.mkdir()
        self.assertEqual(bundle.verify(other), ["not sealed"])

    def test_a_seal_is_written_once(self):
        self.unlock(self.run)
        with self.assertRaises(FileExistsError):
            bundle.seal(self.run)

    def test_a_link_cannot_be_sealed(self):
        other = self.tmp / "other"
        other.mkdir()
        (other / "link").symlink_to(self.tmp / "src")
        with self.assertRaises(ValueError):
            bundle.seal(other)


class TestView(BundleCase):
    def setUp(self):
        super().setUp()
        self.collect()
        self.docs, self.mapping = anonymize.view(self.run)

    def test_the_names_say_nothing_of_the_paths(self):
        names = [d["name"] for d in self.docs]
        self.assertEqual(names, ["doc-01.txt", "doc-02.md", "doc-03.md", "doc-04.md", "doc-05"])
        for word in ("arm", "TASK", "r1", "07", "weird"):
            self.assertNotIn(word, " ".join(names))

    def test_the_content_is_the_artifacts(self):
        for d in self.docs:
            self.assertEqual(d["bytes"], FILES[self.mapping[d["name"]]])

    def test_the_mapping_leads_back_to_every_file(self):
        self.assertEqual(sorted(self.mapping.values()), sorted(FILES))

    def test_mentions_are_counted_and_nothing_is_altered(self):
        before = [d["bytes"] for d in self.docs]
        found = anonymize.mentions(self.docs, ["Arm C", "plugin", "oracle"])
        self.assertEqual(found, {"Arm C": 1, "plugin": 1, "oracle": 0})
        self.assertEqual([d["bytes"] for d in self.docs], before)


if __name__ == "__main__":
    unittest.main()

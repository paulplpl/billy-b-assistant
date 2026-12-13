"""UTR gate tests against disposable Git repositories only."""
import contextlib
import io
from pathlib import Path
import subprocess
import tempfile
import unittest

from tools import check_upstream_traceability as utr


class TraceabilityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Synthetic UTR test")
        self.git("config", "user.email", "utr@example.invalid")
        self.git("config", "commit.gpgsign", "false")
        self.git("config", "core.filemode", "true")
        self.write("native.py", "original\n")
        self.write("other.py", "unchanged\n")
        self.base = self.commit()
        self.write("native.py", "approved change\n")
        self.write("extension.py", "isolated extension\n")
        self.reviewed = self.commit()
        self.data = {
            "schema": 1, "upstream_repository": "Thokoop/billy-b-assistant",
            "upstream_sha": self.base, "reviewed_candidate": self.reviewed,
            "groups": {"X": {"requirement": "synthetic"}},
            "files": {
                "native.py": {"status": "M", "groups": ["X"], "review_ref": self.reviewed},
                "extension.py": {"status": "A", "groups": ["X"], "review_ref": self.reviewed},
            },
        }

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root).decode().strip()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "synthetic checkpoint")
        return self.git("rev-parse", "HEAD")

    def check(self, head):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return utr.check(self.root, self.data, head)

    def test_registered_snapshot_passes(self):
        self.assertTrue(self.check(self.reviewed))

    def test_unregistered_native_path_fails(self):
        self.write("other.py", "changed\n")
        self.assertFalse(self.check(self.commit()))

    def test_same_length_drift_fails(self):
        self.write("native.py", "approved CHANGE\n")
        self.assertFalse(self.check(self.commit()))

    def test_mode_drift_fails(self):
        (self.root / "native.py").chmod(0o755)
        self.assertFalse(self.check(self.commit()))

    def test_stale_entry_fails(self):
        self.write("native.py", "original\n")
        self.assertFalse(self.check(self.commit()))

    def test_unapproved_governance_exception_fails(self):
        self.data["files"]["native.py"]["review_ref"] = None
        self.assertFalse(self.check(self.reviewed))

    def test_explicit_review_ref_update(self):
        self.write("native.py", "subsequent reviewed change\n")
        head = self.commit()
        self.data["files"]["native.py"]["review_ref"] = head
        self.assertTrue(self.check(head))

    def test_unknown_requirement_fails(self):
        self.data["files"]["native.py"]["groups"] = ["unknown"]
        self.assertFalse(self.check(self.reviewed))

    def test_nonancestor_review_ref_rejected(self):
        self.git("checkout", "--detach", self.base)
        self.write("unrelated.py", "different history\n")
        unrelated = self.commit()
        self.data["files"]["native.py"]["review_ref"] = unrelated
        with self.assertRaises(ValueError):
            self.check(self.reviewed)


if __name__ == "__main__":
    unittest.main()

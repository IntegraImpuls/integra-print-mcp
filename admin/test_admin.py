import hashlib
import json
import os
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

CLI = Path(__file__).with_name("integra-print")


class AdminCLITests(unittest.TestCase):
    def test_stage_local_archive_writes_manifest_without_switching_current(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td); src = base / "integra-print-mcp-9.8.7"; src.mkdir()
            (src / "pyproject.toml").write_text('[project]\nname="test"\nversion="9.8.7"\n')
            (src / "requirements.txt").write_text("")
            archive = base / "integra-print-mcp-9.8.7.tar.gz"
            with tarfile.open(archive, "w:gz") as tf: tf.add(src, arcname=src.name)
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            paths = {k: str(base / k) for k in ("current", "releases", "data", "backups", "state", "lock")}
            conf = base / "admin.json"; conf.write_text(json.dumps({"services": [], "paths": paths, "hooks": {}}))
            env = dict(os.environ, INTEGRA_PRINT_ADMIN_CONFIG=str(conf))
            r = subprocess.run([str(CLI), "stage", "--archive", str(archive), "--sha256", digest], env=env, text=True, capture_output=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            staged = Path(r.stdout.strip())
            self.assertEqual(staged.name, "9.8.7")
            self.assertFalse(Path(paths["current"]).exists())
            self.assertEqual(json.loads((staged / ".integra-print-release.json").read_text())["version"], "9.8.7")
            Path(paths["current"]).symlink_to(staged)
            (staged / "requirements.txt").write_text("changed")
            r = subprocess.run([str(CLI), "doctor"], env=env, text=True, capture_output=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("requirements.txt", r.stdout)

    def test_archive_rejects_parent_traversal(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td); archive = base / "bad.tar.gz"
            with tarfile.open(archive, "w:gz") as tf:
                info = tarfile.TarInfo("root/../../escape")
                info.size = 1
                import io
                tf.addfile(info, io.BytesIO(b"x"))
            conf = base / "admin.json"
            paths = {k: str(base / k) for k in ("current", "releases", "data", "backups", "state", "lock")}
            conf.write_text(json.dumps({"services": [], "paths": paths, "hooks": {}}))
            env = dict(os.environ, INTEGRA_PRINT_ADMIN_CONFIG=str(conf))
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            r = subprocess.run([str(CLI), "stage", "--archive", str(archive), "--sha256", digest], env=env, text=True, capture_output=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("unsafe archive member", r.stderr)


if __name__ == "__main__": unittest.main()

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.name == "posix" and shutil.which("node"),
                     "Rehearsal requires POSIX permissions and Node.js.")
class OfflineReleaseCheckTests(unittest.TestCase):
    def test_real_entrypoints_work_even_through_a_symlink_tmpdir(self):
        with TemporaryDirectory() as temporary:
            directory = Path(temporary).resolve()
            target = directory / "real"
            target.mkdir()
            alias = directory / "alias"
            alias.symlink_to(target, target_is_directory=True)
            result = subprocess.run(
                [sys.executable, "scripts/offline-release-check.py"], cwd=ROOT,
                env=dict(os.environ, TMPDIR=str(alias), TEMP=str(alias), TMP=str(alias)),
                text=True, capture_output=True, timeout=30, check=True,
            )
            report = json.loads(result.stdout)
            self.assertIn("offline Telegram topic and send handling", report["passed"])
            self.assertIn("ordered and deduplicated alert restart", report["passed"])
            self.assertIn("real messaging accounts", report["not_verified"])
            self.assertIn("public hosting", report["not_verified"])
            self.assertEqual(list(target.iterdir()), [])


if __name__ == "__main__":
    unittest.main()

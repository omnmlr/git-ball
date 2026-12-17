import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
DEMO = Path(ROOT, "examples", "transfer-evidence-synthetic.json")


class TransferEvidenceTest(unittest.TestCase):
    def run_cli(self, cutoff="2025-08-15", *, path=DEMO, player="Ife Adeyemi", json_mode=True):
        command = [sys.executable, str(ROOT / "gitball_transfer_evidence.py"),
                   "--records", str(path), "--official-host", "lagoon.example",
                   "--reporting-host", "football-desk.example", "--player", player,
                   "--from-club", "Savanna FC", "--to-club", "Lagoon United",
                   "--as-of", cutoff]
        return subprocess.run(command + (["--json"] if json_mode else []),
                              capture_output=True, text=True, check=False)

    def test_dated_evidence_not_live(self):
        for day, status, count in [
            ("2025-08-09", "unsupported", 0),
            ("2025-08-10", "reported_only", 1),
            ("2025-08-15", "recorded_club_announcement", 1),
        ]:
            with self.subTest(day=day):
                result = self.run_cli(day)
                self.assertEqual(result.returncode, 0, result.stderr)
                payload = json.loads(result.stdout)
                self.assertEqual(payload["status"], status)
                self.assertTrue(payload["synthetic"])
                self.assertIn("SYNTHETIC EXAMPLE", payload["label"])
                self.assertEqual(len(payload["evidence"]), count)
                self.assertIn("not checked live", payload["caveat"])
        self.assertIn("does not disprove", self.run_cli(player="Someone Else", json_mode=False).stdout)
        self.assertIn("https://lagoon.example/announcements/ife-adeyemi",
                      self.run_cli(json_mode=False).stdout)

    def test_no_origin_spoofing_or_unexpected_fields(self):
        row = json.loads(DEMO.read_text())["records"][-1]
        with tempfile.TemporaryDirectory() as tmp:
            catalog = Path(tmp) / "catalog.json"
            for bad in [
                row | {"url": "https://lagoon.example.other.example/announcement"},
                row | {"url": "https://lagoon.example@football-desk.example/announcement"},
                row | {"url": "https://lagoon.example/announcement?private=token"},
                row | {"url": "https://football-desk.example/announcement"},
                row | {"ignored": "a private secret"},
                row | {"published": "2025-02-30"},
            ]:
                with self.subTest(row=bad):
                    catalog.write_text(json.dumps({"synthetic": True, "records": [bad]}))
                    result = self.run_cli(path=catalog)
                    self.assertEqual(result.returncode, 2)
                    self.assertEqual(result.stdout, "")
                    self.assertNotIn("token", result.stderr)
                    self.assertNotIn("private secret", result.stderr)
            catalog.write_text('{"synthetic":true,"records":[' + json.dumps(row)[:-1] + ', "type":"media_report"}]}')
            self.assertEqual(self.run_cli(path=catalog).returncode, 2)

    def test_duplicate_sources_not_double_counted(self):
        row = json.loads(DEMO.read_text())["records"][-1]
        with tempfile.TemporaryDirectory() as tmp:
            catalog = Path(tmp) / "catalog.json"
            catalog.write_text(json.dumps({"synthetic": True, "records": [row, row]}))
            self.assertEqual(len(json.loads(self.run_cli(path=catalog).stdout)["evidence"]), 1)

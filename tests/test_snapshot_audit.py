import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


def row(home, away, day, clock, score):
    return dict(team1=home, team2=away, date=day, time=clock, score=score)


class SnapshotAuditTest(unittest.TestCase):
    def invoke(self, left, right, aliases=None, authorized=True):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory)
            aliases = aliases or {"left": {"H FC": "Home", "A FC": "Away"},
                                  "right": {"H": "Home", "A": "Away"}}
            for name, obj in (("left", {"matches": left}), ("right", {"matches": right}),
                              ("aliases", aliases)):
                (p / name).write_text(json.dumps(obj), encoding="utf-8")
            flags = ["--authorized-local-data"] if authorized else []
            return subprocess.run(
                [sys.executable, "-m", "gitball_snapshot_audit", *flags,
                 "--left", str(p / "left"), "--right", str(p / "right"),
                 "--aliases", str(p / "aliases"), "--left-label", "synthetic UTC",
                 "--right-label", "synthetic WAT", "--competition", "synthetic competition",
                 "--left-zone", "UTC", "--right-zone", "Africa/Lagos",
                 "--audit-zone", "Africa/Lagos", "--start", "2026-05-02", "--end", "2026-05-07"],
                capture_output=True, text=True, check=False)

    def test_cross_midnight_conflicts_and_coverage(self):
        same = row("H FC", "A FC", "2026-05-01", "23:30", [2, 1])
        r = self.invoke(
            [same, same,
             row("H FC", "A FC", "2026-05-03", "15:00", [2, 1]),
             row("H FC", "A FC", "2026-05-04", "15:00", [2, 0]),
             row("H FC", "A FC", "2026-05-04", "15:00", [3, 0]),
             row("H FC", "A FC", "2026-05-05", None, [0, 0]),
             row("H FC", "Unmapped", "2026-05-06", "16:00", None),
             row("H FC", "A FC", "2026-05-07", "15:00", [2, 0])],
            [row("H", "A", "2026-05-02", "00:30", {"ft": [2, 1]}),
             row("H", "A", "2026-05-03", "16:00", [1, 1]),
             row("H", "A", "2026-05-04", "16:00", [3, 0]),
             row("A", "H", "2026-05-06", None, [0, 0]),
             row("H", "A", "2026-05-07", "19:00", [2, 0])])
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        for key in ("agreed_final", "divergent_final", "ambiguous", "right_only",
                    "kickoff_disagreement"):
            self.assertEqual(out["counts"][key], 1, key)
        self.assertFalse(out["live"])
        self.assertEqual(out["sources"]["left"]["omissions"]["unalignable_rows"], 1)
        self.assertEqual(out["sources"]["left"]["omissions"]["unmapped_rows"], 1)
        self.assertEqual(len(out["aliases_sha256"]), 64)

    def test_fail_closed(self):
        for r in (self.invoke([], [], authorized=False),
                  self.invoke([], [], {"left": {"one": "x", "two": "x"},
                                       "right": {"a": "x", "b": "y"}}),
                  self.invoke([row("H FC", "A FC", "2026-05-02", "15:00", [True, 4])], [])):
            self.assertEqual(r.returncode, 2)
            self.assertEqual(r.stdout, "")


if __name__ == "__main__":
    unittest.main()

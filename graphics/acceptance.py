"""Check GitBall's opt-in Relay graphics through their local command entry points."""

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from xml.etree import ElementTree as ET

from .png import RasterizerError


ROOT = Path(__file__).resolve().parents[1]
NS = {"s": "http://www.w3.org/2000/svg"}
TITLE = "./s:title"
DESC = "./s:desc"
SHAPES = (826, 837)
SOURCE = "Synthetic acceptance fixture"
WIDTHS = (320, 390)


@dataclass(frozen=True)
class Case:
    role: str
    source_kind: str
    args: tuple[str, ...]
    text_args: tuple[str, ...]
    dimensions: tuple[int, int]
    title_contains: str
    required: tuple[str, ...]
    pixels_text: tuple[str, ...]


def _run(role, args):
    child = subprocess.run([sys.executable, "-m", *args], cwd=ROOT, capture_output=True,
                           check=False, text=True, encoding="utf-8", timeout=12)
    if child.returncode or len(child.stdout) > 256_000:
        raise ValueError(f"{role}: local renderer did not emit a bounded result.")
    return child.stdout


def _require(fields, words, role):
    if any(word.casefold() not in fields.casefold() for word in words):
        raise ValueError(f"{role}: expected source, qualification or score text is missing.")


def _svg(case, svg, text):
    root = ET.fromstring(svg)
    expected = tuple(str(n) for n in case.dimensions)
    if (root.tag != f"{{{NS['s']}}}svg" or root.get("role") != "img"
            or (root.get("width"), root.get("height")) != expected
            or tuple(root.get("viewBox", "").split()) != ("0", "0", *expected)):
        raise ValueError(f"{case.role}: SVG geometry or role changed.")
    title = root.find(TITLE, NS)
    desc = root.find(DESC, NS)
    label_ids = root.get("aria-labelledby", "").split()
    if (title is None or desc is None or not title.text or not desc.text
            or not title.get("id") or not desc.get("id")
            or not {title.get("id"), desc.get("id")} <= set(label_ids)):
        raise ValueError(f"{case.role}: accessible title or description is missing.")
    _require(title.text, (case.title_contains,), case.role)
    _require(desc.text, case.required, case.role)
    _require(text, case.required, case.role)
    text_nodes = root.findall(".//s:text", NS)
    visible_labels = ["".join(e.itertext()).strip() for e in text_nodes]
    visible = " ".join(visible_labels)
    _require(visible, case.pixels_text, case.role)
    if case.role == "full_time":
        for slot, expected_score in (("home-score", "2"), ("away-score", "1")):
            matches = [value for node, value in zip(text_nodes, visible_labels) if node.get("id") == slot]
            if matches != [expected_score]:
                raise ValueError(f"full_time: expected visible {slot}={expected_score}.")
    if case.role == "goal":
        if "1–0" not in visible_labels:
            raise ValueError("goal: the expected visible score is missing.")
        if re.search(r"\d[′']", visible):
            raise ValueError("goal: an unknown minute was inferred.")
    if case.role == "lineup" and (any(c.get("r") in {"34", "97"} for c in root.findall(".//s:circle", NS))
                                  or "Formation schematic" in visible):
        raise ValueError("lineup: an unverified formation was drawn.")


def _fixtures(root):
    snapshot = root / "synthetic-table.json"
    snapshot.write_text(json.dumps({"matches": [
        {"date": "2025-05-20", "team1": "Northbridge FC", "team2": "Harbour City", "score": {"ft": [2, 1]}},
    ]}), encoding="utf-8")
    source = ("--data", str(snapshot), "--source", SOURCE, "--competition", "Demo Cup",
              "--as-of", "2025-05-27T00:00:00Z", "--synthetic")
    result = ("graphics.archive_result", *source, "--date", "2025-05-20",
              "--home", "Northbridge FC", "--away", "Harbour City")
    standings = ("graphics.standings_card", *source, "--through", "2025-05-20")
    replay = json.loads((ROOT / "examples/match-events-demo.json").read_text(encoding="utf-8"))
    goal = root / "synthetic-goal.json"
    goal.write_text(json.dumps({
        "fixture": {"provider": "synthetic-demo", "match_id": "demo-match-a",
                    "competition": "Demo Cup", "home": "Northbridge FC", "away": "Harbour City"},
        "source": SOURCE, "data_mode": "synthetic", "target_sequence": 2,
        # Stop at the known goal; the subsequent original fixture overturns it.
        "events": replay[:2],
    }), encoding="utf-8")
    return result, standings, goal


def check(raster, rollup):
    rasterizer = None
    if raster:
        from .png import _rasterize
        rasterizer = _rasterize
    with tempfile.TemporaryDirectory(prefix="gitball-graphics-check-") as directory:
        result, standings, goal = _fixtures(Path(directory))
        lineup = ("graphics.editorial_lineup", str(ROOT / "design/templates/lineup-roster-demo.json"))
        cases = [
            Case("full_time", "synthetic", (*result, "--style", "reference-dark"),
                 (*result, "--format", "text"), SHAPES, "Full time: Northbridge FC 2–1 Harbour City",
                 (SOURCE, "Not live"), ("Scorers not available",)),
            Case("goal", "synthetic", ("graphics.editorial_goal", str(goal), "--style", "reference"),
                 ("graphics.editorial_goal", str(goal), "--format", "text"), SHAPES, "Northbridge FC",
                 (SOURCE, "Scorer unavailable", "Not live", "1–0"), ("GOAL", "Scorer unavailable")),
            Case("lineup", "synthetic", lineup, (*lineup, "--text"), (1080, 1350), "Kano Foundry XI",
                 ("Fictional teams and players", "Formation not verified", "Ijeoma Ogbuehi-Nwankwo", "Not live"),
                 ("Formation not verified", "No positions shown")),
            Case("standings", "synthetic", standings, (*standings, "--format", "text"), SHAPES, "Demo Cup",
                 (SOURCE, "Not live or official", "Northbridge FC", "3 points"),
                 ("DEMO SNAPSHOT", "Northbridge FC", "Not official or live")),
        ]
        if rollup is not None:
            pair = ("graphics.player_card", "--player-rollup", str(rollup), "--presentation", "relay-dark",
                    "L. Messi", "Cristiano Ronaldo")
            cases.append(Case("comparison", "pinned_archive", pair, (*pair, "--format", "text"),
                              SHAPES, "L. Messi vs Cristiano Ronaldo",
                              ("Recorded by Wyscout", "not official totals", "Shots: 18 · Goals: 1",
                               "Shots: 21 · Goals: 4", "CC BY 4.0"),
                              ("SHOTS", "GOALS", "ARCHIVE", "Recorded by Wyscout")))
        report = {}
        for case in cases:
            svg = _run(case.role, case.args)
            _svg(case, svg, _run(case.role, case.text_args))
            if case.role == "full_time":
                legacy = _run(case.role, result)
                if legacy == svg or legacy != _run(case.role, (*result, "--style", "legacy")):
                    raise ValueError("The default full-time command no longer selects legacy.")
            sizes = []
            if rasterizer:
                for width in WIDTHS:
                    rasterizer(svg, width=width, source_width=case.dimensions[0],
                               source_height=case.dimensions[1])
                    sizes.append(width)
            report[case.role] = {"status": "passed", "source": case.source_kind, "png_widths": sizes}
        if rollup is None:
            report["comparison"] = {"status": "skipped", "reason": "Pass a qualified local --player-rollup."}
        return {"graphics": report, "legacy_default_control": "passed",
                "scope": "Local archive or synthetic evidence; not visual or live-client qualification."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raster", action="store_true",
                        help="Require actual 320/390px PNG generation using a locally installed Inkscape.")
    parser.add_argument("--player-rollup", type=Path,
                        help="Optional absolute path to the already qualified local World Cup rollup.")
    args = parser.parse_args()
    try:
        if args.player_rollup is not None and (not args.player_rollup.is_absolute()
                                              or not args.player_rollup.is_file()):
            raise ValueError("Use the absolute path to a qualified local rollup.")
        outcome = check(args.raster, args.player_rollup)
    except (OSError, ValueError, ET.ParseError, RasterizerError, subprocess.TimeoutExpired) as exc:
        parser.exit(2, f"Graphics acceptance failed: {exc}\n")
    print(json.dumps(outcome, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()

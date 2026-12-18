#!/usr/bin/env python3
"""Run GitBall's opt-in lineup design from a source checkout."""
from pathlib import Path
import sys

# Preserve the direct reference command documented with the design masters.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from graphics.editorial_lineup import main

if __name__ == "__main__":
    raise SystemExit(main())

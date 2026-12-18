"""Offline guard: the optional MCP renderer needs an installed sandboxed browser."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest


@unittest.skipUnless(shutil.which("node") and sys.platform != "win32", "requires Node and POSIX")
class MCPBrowserPreflight(unittest.TestCase):
    def test_fails_before_reading_sdk_or_starting_local_server(self):
        root = Path(__file__).resolve().parents[1]
        for executable in ("/does-not-exist-gitball/chromium", "/bin/false", "/bin/true"):
            with self.subTest(executable=executable):
                result = subprocess.run(
                    ["node", "scripts/check-mcp-app.mjs", "--standings"], cwd=root,
                    env={**os.environ, "GITBALL_HEADLESS_CHROMIUM": executable,
                         "GITBALL_TEST_MCP_SDK": "/does-not-exist-gitball/mcp-sdk"},
                    capture_output=True, text=True, timeout=12,
                )
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("working, sandboxed Chromium is required", result.stderr)
                self.assertNotIn("ERR_MODULE_NOT_FOUND", result.stderr)
                self.assertEqual(result.stdout, "")

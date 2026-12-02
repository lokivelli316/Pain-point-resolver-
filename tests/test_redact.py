"""Secrets must never reach the error register, REPORT.md or the AI handoff
(Duet review 2026-12-02)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from pain_point_resolver.core.redact import MASK, redact_text, redact_url

FAKE = {
    "gh": "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2",
    "openai": "sk-proj-" + "Z9y8X7w6V5u4T3s2R1q0P9o8",
    "nv": "nvapi-" + "Q" * 30,
    "aws": "AKIA" + "ABCDEFGHIJKLMNOP",
}


class Redaction(unittest.TestCase):
    def test_remote_with_token_loses_credentials(self):
        url = f"https://lokivelli:{FAKE['gh']}@github.com/lokivelli316/x.git"
        out = redact_url(url)
        self.assertEqual(out, "https://github.com/lokivelli316/x.git")
        self.assertEqual(redact_url("git@github.com:lokivelli316/x.git"), "git@github.com:lokivelli316/x.git")
        self.assertIsNone(redact_url(None))

    def test_known_token_shapes_and_named_values(self):
        cases = [
            f"curl -H 'Authorization: Bearer {FAKE['openai']}' https://api.example.com",
            f"OPENAI_API_KEY={FAKE['openai']} python app.py",
            f"export GH_TOKEN={FAKE['gh']}",
            f"tool --api-key {FAKE['nv']} --verbose",
            f"tool --password=hunter2hunter2",
            f"aws configure set aws_access_key_id {FAKE['aws']}",
            f"git push https://u:{FAKE['gh']}@github.com/a/b",
        ]
        for c in cases:
            out = redact_text(c)
            for v in list(FAKE.values()) + ["hunter2hunter2"]:
                self.assertNotIn(v, out, c)
            self.assertNotEqual(out, c, c)

    def test_ordinary_commands_untouched(self):
        for c in ["npm install", "python -m pytest -q tests", "pip install --break-system-packages requests",
                  "ppr doctor . --port 8765", "git push origin main"]:
            self.assertEqual(redact_text(c), c)


class EndToEnd(unittest.TestCase):
    """Run the real CLI; scan everything it writes."""

    def run_ppr(self, *args, cwd, out):
        env = {**os.environ, "PPR_OUT": str(out), "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")}
        return subprocess.run([sys.executable, "-m", "pain_point_resolver", *args], cwd=cwd, env=env,
                              capture_output=True, text=True, timeout=120)

    def assert_clean(self, root: Path, *also: str):
        for f in root.rglob("*"):
            if f.is_file() and f.name != "output.log":      # raw local log stays as-is, by design
                text = f.read_text(errors="replace")
                for v in list(FAKE.values()) + list(also):
                    self.assertNotIn(v, text, f"{v[:6]}… leaked into {f.relative_to(root)}")

    def test_hunt_register_and_handoff_hold_no_secrets(self):
        with tempfile.TemporaryDirectory() as t:
            proj, out = Path(t) / "proj", Path(t) / "out"
            proj.mkdir()
            subprocess.run(["git", "init", "-q", str(proj)], check=True)
            subprocess.run(["git", "-C", str(proj), "remote", "add", "origin",
                            f"https://lokivelli:{FAKE['gh']}@github.com/lokivelli316/proj.git"], check=True)
            (proj / "README.md").write_text("# proj\n")
            # a failing command with a key in it, which also echoes the key
            self.run_ppr("hunt", "--", sys.executable, "-c",
                         f"import sys; print('using {FAKE['openai']}'); sys.exit(3)",
                         "--api-key", FAKE["nv"], cwd=proj, out=out)
            self.run_ppr("docs", ".", cwd=proj, out=out)
            written = [p for p in out.rglob("*") if p.is_file()]
            self.assertTrue(any(p.name == "REPORT.md" for p in written), [p.name for p in written])
            self.assertTrue(any("errors" in p.name for p in written))
            self.assert_clean(out)
            # the handoff still says which repo it is
            handoff = "\n".join(p.read_text() for p in written if p.suffix == ".md")
            self.assertIn("github.com/lokivelli316/proj.git", handoff)


if __name__ == "__main__":
    unittest.main()

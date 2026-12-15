"""The single-source version gate and the artifact guard, on this tree."""

import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "version_state.py"


def run(*arguments, cwd=ROOT):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *arguments],
        cwd=cwd, capture_output=True, text=True, check=False,
    )


class VersionStateGateTests(unittest.TestCase):
    def test_committed_tree_carries_the_placeholder(self):
        result = run("check")
        self.assertEqual(result.returncode, 0, result.stderr)
        evidence = json.loads(result.stdout)
        self.assertEqual(evidence[0]["authored"], "VERSION")
        placeholders = {entry["path"]: entry["placeholder"] for entry in evidence[0]["placeholders"]}
        self.assertTrue(placeholders)
        for path, placeholder in placeholders.items():
            self.assertIn(placeholder, (ROOT / path).read_text(), path)

    def test_a_hand_edited_manifest_fails_and_names_the_rule(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as temporary:
            tree = Path(temporary)
            (tree / "scripts").mkdir()
            for item in (ROOT / "scripts").iterdir():
                if item.is_file():
                    (tree / "scripts" / item.name).write_bytes(item.read_bytes())
            (tree / "VERSION").write_bytes((ROOT / "VERSION").read_bytes())
            policy = json.loads((ROOT / ".release-policy.json").read_text())
            (tree / ".release-policy.json").write_text(json.dumps(policy))
            declarations = policy["versioning"]["files"]
            for declaration in declarations:
                path = tree / declaration["path"]
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes((ROOT / declaration["path"]).read_bytes())
            placeholder = None
            for declaration in declarations:
                text = (tree / declaration["path"]).read_text()
                for candidate in ("0.0.0+state", "0.0.0-state"):
                    if candidate in text:
                        placeholder = candidate
                        break
                if placeholder:
                    break
            self.assertIsNotNone(placeholder)
            target = tree / declaration["path"]
            target.write_text(target.read_text().replace(placeholder, "1.2.3"))
            result = run("check", cwd=tree)
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn(placeholder, result.stderr)

    def test_guard_refuses_a_placeholder_artifact(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as temporary:
            artifact = Path(temporary) / "demo-0.0.0+state-py3-none-any.whl"
            with zipfile.ZipFile(artifact, "w") as archive:
                archive.writestr(
                    "demo-0.0.0+state.dist-info/METADATA",
                    "Metadata-Version: 2.1\nName: demo\nVersion: 0.0.0+state\n",
                )
            result = run("guard", str(artifact))
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn("placeholder", result.stderr)

    def test_guard_accepts_a_channel_artifact(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as temporary:
            artifact = Path(temporary) / "demo-0.2.23b3-py3-none-any.whl"
            with zipfile.ZipFile(artifact, "w") as archive:
                archive.writestr(
                    "demo-0.2.23b3.dist-info/METADATA",
                    "Metadata-Version: 2.1\nName: demo\nVersion: 0.2.23b3\n",
                )
            result = run("guard", str(artifact))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)[0]["version"], "0.2.23b3")


if __name__ == "__main__":
    unittest.main()

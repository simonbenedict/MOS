"""Check CLI output when a launcher renames a downloaded script."""

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = {
    "mp3.py": ROOT / "ConvertAudioToMp3/mp3.py",
    "llmskill.py": ROOT / "llmstxtToClaudeSkill/llmskill.py",
}


class ScriptHelpTests(unittest.TestCase):
    def run_script(self, name, *args):
        with tempfile.TemporaryDirectory() as directory:
            script = Path(directory) / f"{Path(name).stem}PXXd1O.py"
            shutil.copyfile(SCRIPTS[name], script)
            return subprocess.run(
                [sys.executable, str(script), *args],
                capture_output=True, text=True, timeout=10,
            )

    def test_missing_arguments_show_stable_names(self):
        for name in SCRIPTS:
            with self.subTest(script=name):
                result = self.run_script(name)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn(f"sage: {name} ", result.stderr)
                self.assertNotIn("PXXd1O", result.stderr)
                self.assertNotIn("uv run", result.stderr)
                self.assertNotIn("bundle_skill", result.stderr)

    def test_help_works_without_running_the_script(self):
        for name in SCRIPTS:
            with self.subTest(script=name):
                result = self.run_script(name, "--help")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f"sage: {name} ", result.stdout)
                self.assertNotIn("PXXd1O", result.stdout)
                self.assertNotIn("uv run", result.stdout)

    def test_llmskill_example_uses_current_name(self):
        result = self.run_script("llmskill.py", "--help")
        self.assertIn(
            "Example: llmskill.py https://docs.anthropic.com/llms.txt",
            result.stdout,
        )

    def test_llmskill_rejects_extra_arguments_before_fetching(self):
        result = self.run_script("llmskill.py", "https://example.com", "extra")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("unrecognized arguments: extra", result.stderr)
        self.assertNotIn("Fetching", result.stdout)


if __name__ == "__main__":
    unittest.main()

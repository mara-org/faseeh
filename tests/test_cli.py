import json
import subprocess
import sys
import unittest
from pathlib import Path


FIXTURES = Path(__file__).resolve().parent.parent / "examples"


def run_cli(*args):
    return subprocess.run(
        [sys.executable, "-m", "faseeh.cli", *args],
        check=False,
        capture_output=True,
        text=True,
    )


class CliTests(unittest.TestCase):
    def test_text_report_returns_review_exit_code_for_findings(self):
        result = run_cli(str(FIXTURES / "broken-checkout.html"))

        self.assertEqual(result.returncode, 1)
        self.assertIn("FASEEH BLOCK", result.stdout)
        self.assertIn("rtl_direction", result.stdout)

    def test_json_report_is_machine_readable(self):
        result = run_cli(str(FIXTURES / "broken-checkout.html"), "--format", "json")

        self.assertEqual(result.returncode, 1)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["status"], "block")

    def test_directory_json_report_contains_results(self):
        result = run_cli(str(FIXTURES), "--format", "json")

        self.assertEqual(result.returncode, 1)
        payload = json.loads(result.stdout)
        self.assertIn("results", payload)
        self.assertGreaterEqual(len(payload["results"]), 3)

    def test_csv_report_includes_target_column(self):
        result = run_cli(str(FIXTURES / "broken-checkout.html"), "--format", "csv")

        self.assertEqual(result.returncode, 1)
        self.assertTrue(result.stdout.startswith("target,severity,category"))

    def test_fail_on_high_returns_block_code(self):
        result = run_cli(str(FIXTURES / "broken-checkout.html"), "--fail-on", "high")

        self.assertEqual(result.returncode, 2)

    def test_clean_page_returns_zero(self):
        result = run_cli(str(FIXTURES / "clean-checkout.html"))

        self.assertEqual(result.returncode, 0, result.stdout)

    def test_missing_target_returns_clear_error(self):
        result = run_cli("not-found.html")

        self.assertEqual(result.returncode, 2)
        self.assertIn("could not read target", result.stderr)

    def test_rendered_flag_is_accepted_by_parser(self):
        result = run_cli("--help")

        self.assertEqual(result.returncode, 0)
        self.assertIn("--rendered", result.stdout)
        self.assertIn("--viewport", result.stdout)


if __name__ == "__main__":
    unittest.main()

import json
import unittest
from pathlib import Path

from faseeh.models import ProjectResult
from faseeh.rendered import _target_url, _viewport_names, scan_rendered_any, sync_playwright
from faseeh.scanner import scan_any, scan_target


FIXTURES = Path(__file__).resolve().parent.parent / "examples"


class ScannerTests(unittest.TestCase):
    def test_broken_checkout_reports_local_arabic_release_risks(self):
        result = scan_target(str(FIXTURES / "broken-checkout.html"))

        categories = {finding.category for finding in result.findings}
        self.assertEqual(result.status, "block")
        self.assertIn("document_language", categories)
        self.assertIn("rtl_direction", categories)
        self.assertIn("mixed_direction", categories)
        self.assertIn("saudi_phone_hint", categories)
        self.assertIn("text_overflow_risk", categories)
        self.assertIn("currency_format", categories)

    def test_clean_checkout_passes_current_rules(self):
        result = scan_target(str(FIXTURES / "clean-checkout.html"))

        self.assertEqual(result.status, "pass")
        self.assertEqual(result.findings, [])

    def test_result_is_json_serializable(self):
        result = scan_target(str(FIXTURES / "broken-checkout.html"))

        payload = result.as_dict()
        encoded = json.dumps(payload, ensure_ascii=False)
        self.assertIn("rtl_direction", encoded)

    def test_directory_scan_aggregates_html_files(self):
        result = scan_any(str(FIXTURES))

        self.assertIsInstance(result, ProjectResult)
        self.assertEqual(result.status, "block")
        self.assertGreaterEqual(len(result.results), 3)
        self.assertGreater(result.summary["high"], 0)

    def test_local_address_hints_catch_generic_placeholders(self):
        result = scan_target(str(FIXTURES / "address-form.html"))

        categories = [finding.category for finding in result.findings]
        self.assertIn("local_address_hint", categories)

    def test_rendered_helpers_are_stable(self):
        self.assertEqual(_viewport_names("both"), ["desktop", "mobile"])
        self.assertEqual(_viewport_names("mobile"), ["mobile"])
        self.assertTrue(_target_url(str(FIXTURES / "clean-checkout.html")).startswith("file://"))

    @unittest.skipIf(sync_playwright is None, "Playwright is not installed")
    def test_rendered_scan_detects_visual_overflow(self):
        result = scan_rendered_any(
            str(FIXTURES / "rendered-overflow.html"),
            artifact_dir="/tmp/faseeh-test-artifacts",
            viewport_mode="mobile",
            include_static=False,
        )

        categories = {finding.category for finding in result.findings}
        self.assertIn("rendered_text_overflow", categories)


if __name__ == "__main__":
    unittest.main()

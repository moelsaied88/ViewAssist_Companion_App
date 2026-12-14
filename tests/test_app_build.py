"""Run with python -m unittest discover -s tests without installing HA."""

import sys
from pathlib import Path
from unittest import TestCase

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "custom_components" / "vaca"))
try:
    from app_build import parse_app_build
finally:
    sys.path.pop(0)


class AppBuildTest(TestCase):
    def setUp(self):
        self.local = {
            "version_code": 5150,
            "built_at_ms": 1797190000000,
            "started_at_ms": 1797194000000,
            "wave_to_stop": False,
        }
        self.release = {**self.local, "release": "jarvis-99", "commit": "ab" * 20}

    def test_accept_report_without_exposing_unknown_fields(self):
        actual = parse_app_build({**self.release, "extra": "ignore"})
        self.assertEqual(actual, self.release)
        self.assertIsNot(actual, self.release)

    def test_legacy_devices_have_no_build_proof(self):
        for value in (None, [], {}, "0.14.1-jarvis", {"release": "jarvis-99"}):
            self.assertIsNone(parse_app_build(value))

    def test_local_build_never_inherits_release(self):
        self.assertEqual(parse_app_build(self.local), self.local)
        for commit in ("bad", "aa" * 19, "x" * 40, None, 42):
            self.assertEqual(parse_app_build({**self.release, "commit": commit}), self.local)

    def test_rejects_invalid_run_labels(self):
        for label in ("jarvis-0", "jarvis-1\n", "jarvis-latest", "other-42", 1, {}):
            self.assertNotIn("release", parse_app_build({**self.release, "release": label}))

    def test_unknown_wave_state_is_never_treated_as_disabled(self):
        for value in (0, "false", None, "off", []):
            self.assertIsNone(parse_app_build({**self.release, "wave_to_stop": value}))
        self.assertIs(parse_app_build({**self.local, "wave_to_stop": True})["wave_to_stop"], True)

    def test_rejects_invalid_numbers(self):
        for key in ("version_code", "built_at_ms", "started_at_ms"):
            for value in (None, True, -2, 0, "5", 3.0, 2**60):
                self.assertIsNone(parse_app_build({**self.release, key: value}))

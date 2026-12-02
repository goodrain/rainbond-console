"""Version precedence and compatibility are independent of Django or a live cluster."""
import unittest

from console.utils.platform_version import compatibility, normalize_minimum


class PlatformVersionRequirementTests(unittest.TestCase):
    def test_numeric_and_prerelease_precedence(self):
        cases = [
            ("6.11.0", "6.11.0", True),
            ("v6.11.1", "6.11.0", True),
            ("6.9.9", "6.10.0", False),
            ("6.10.10", "6.10.9", True),
            ("6.11.0-dev", "6.11.0", False),
            ("6.11.0", "6.11.0-dev", True),
            ("6.11.0-rc.2", "6.11.0-rc.10", False),
            ("6.11.0-dev.2", "6.11.0-dev.1", True),
            ("6.11.0+build.147", "6.11.0", True),
        ]
        for current, minimum, allowed in cases:
            with self.subTest(current=current, minimum=minimum):
                result = compatibility(minimum, current, current)
                self.assertEqual(result['compatible'], allowed)

    def test_region_and_console_must_both_meet_requirement(self):
        for console, region in [("6.10.0", "6.11.0"), ("6.11.0", "6.10.0"), ("6.11.0", "")]:
            with self.subTest(console=console, region=region):
                self.assertFalse(compatibility("6.11.0", console, region)['compatible'])

    def test_legacy_versions_remain_unrestricted(self):
        self.assertTrue(compatibility("", "public-cloud", "")['compatible'])
        self.assertTrue(compatibility(None, "", "")['compatible'])

    def test_invalid_requirements_and_unknown_platform_fail_closed(self):
        for minimum in [True, False, 6.11, {}, "v", "6.11", ">=6.11.0", "6.11.0-01", "06.11.0"]:
            with self.subTest(minimum=minimum):
                with self.assertRaises(ValueError):
                    normalize_minimum(minimum)
                self.assertFalse(compatibility(minimum, "6.11.0", "6.11.0")['compatible'])
        self.assertFalse(compatibility("6.11.0", "public-cloud", "6.11.0")['compatible'])

    def test_normalize_optional_v_prefix(self):
        self.assertEqual(normalize_minimum(" v6.11.0 "), "6.11.0")

    def test_real_rainbond_release_and_build_descriptions(self):
        self.assertEqual(normalize_minimum("v6.11.0-release"), "6.11.0")
        for current, allowed in [
            ("v6.11.0-release", True),
            ("v6.11.0-release+build.147", True),
            ("v6.11.0-release-abc1234-2026-12-02-11", True),
            ("v6.10.0-release-abc1234-2026-12-02-11", False),
            ("v6.11.0-dev-abc1234-2026-12-02-11", False),
        ]:
            with self.subTest(current=current):
                self.assertEqual(compatibility("6.11.0", current, current)['compatible'], allowed)

from unittest import TestCase

from console.utils.cnb_build import build_cnb_version_policy, policy_summary_to_snapshot


# capability_id: console.cnb.architecture-policy
class CNBArchitecturePolicyTests(TestCase):
    @staticmethod
    def record(architectures=None, **kwargs):
        result = {
            "lang": "php",
            "version": "8.3",
            "build_strategy": "cnb",
            "show": True,
            "is_allowed": True,
            "first_choice": True
        }
        if architectures is not None:
            result["supported_architectures"] = architectures
        result.update(kwargs)
        return result

    def test_php_capability_and_arm_target_are_preserved_without_hiding_versions(self):
        policy = build_cnb_version_policy("PHP", [self.record(["amd64"])], [], target_architecture="arm64")
        runtime = policy["php"]["php"]
        self.assertEqual(runtime["visible_versions"], ["8.3"])
        self.assertEqual(runtime["allowed_versions"], ["8.3"])
        self.assertEqual(runtime["supported_architectures"], ["amd64"])
        self.assertEqual(runtime["target_architecture"], "arm64")
        snapshot = policy_summary_to_snapshot("PHP", policy)
        self.assertEqual(snapshot["languages"]["php"]["supported_architectures"], ["amd64"])
        self.assertEqual(snapshot["languages"]["php"]["target_architecture"], "arm64")

    def test_amd64_target_and_architecture_aliases_are_normalized(self):
        policy = build_cnb_version_policy("PHP", [self.record(["x86_64", "amd64"])], [], target_architecture="x86_64")
        self.assertEqual(policy["php"]["php"]["supported_architectures"], ["amd64"])
        self.assertEqual(policy["php"]["php"]["target_architecture"], "amd64")

    def test_legacy_region_without_metadata_keeps_legacy_shape(self):
        policy = build_cnb_version_policy("PHP", [self.record()], [], target_architecture="arm64")
        self.assertNotIn("supported_architectures", policy["php"]["php"])
        self.assertNotIn("target_architecture", policy["php"]["php"])
        self.assertNotIn("supported_architectures", policy_summary_to_snapshot("PHP", policy)["languages"]["php"])

    def test_empty_and_malformed_declared_metadata_never_claim_support(self):
        for architectures in ([], "amd64", ["armv7"], [None]):
            with self.subTest(architectures=architectures):
                policy = build_cnb_version_policy("PHP", [self.record(architectures)], [], target_architecture="arm64")
                self.assertEqual(policy["php"]["php"]["supported_architectures"], [])

    def test_mixed_record_capabilities_use_only_common_supported_architectures(self):
        policy = build_cnb_version_policy("PHP", [self.record(["amd64", "arm64"]), self.record(["amd64"], version="8.4")], [])
        self.assertEqual(policy["php"]["php"]["supported_architectures"], ["amd64"])

    def test_unrelated_slug_or_invalid_record_does_not_change_capability(self):
        policy = build_cnb_version_policy(
            "PHP", [self.record(["amd64"]),
                    self.record(["arm64"], build_strategy="slug"),
                    self.record(["arm64"], version="")], [])
        self.assertEqual(policy["php"]["php"]["supported_architectures"], ["amd64"])

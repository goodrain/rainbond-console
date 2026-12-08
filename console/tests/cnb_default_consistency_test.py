from unittest import TestCase

from console.utils.cnb_build import (build_cnb_version_policy, policy_summary_to_snapshot,
                                     reconcile_cnb_runtime_envs, extract_cnb_envs_from_runtime_info,
                                     sanitize_build_env_dict_for_language, normalize_source_build_config)


# capability_id: rainbond-console.cnb-runtime.default-consistency
class CNBDefaultConsistencyTests(TestCase):
    def test_saved_allowed_versions_do_not_follow_later_defaults(self):
        for language, key, saved, default in [
                ("java-maven", "BP_JVM_VERSION", "8", "17"), ("Node.js", "CNB_NODE_VERSION", "22.22.0", "24.13.0"),
                ("Golang", "BP_GO_VERSION", "1.24", "1.25"), ("Python", "BP_CPYTHON_VERSION", "3.13", "3.14"),
                (".NETCore", "BP_DOTNET_FRAMEWORK_VERSION", "8.0", "10.0"), ("PHP", "BP_PHP_VERSION", "8.2", "8.3")]:
            for source in ("default", "user", ""):
                with self.subTest(language=language, source=source):
                    envs = {key: saved, "CNB_RUNTIME_VERSION_SOURCE": source}
                    result = reconcile_cnb_runtime_envs(language, envs, self.policy(language, saved, default))
                    self.assertEqual(result[key], saved)

    def policy(self, language, old, current, state="verified", allowed=True, architectures=None, available=None):
        rows = [{"version": version, "build_strategy": "cnb", "show": True, "is_allowed": allowed,
                 "first_choice": version == current, "is_available": available is None or version in available,
                 "supported_architectures": architectures or ["amd64", "arm64"],
                 "cnb_runtime": {"state": state, "identity": "a" * 64}}
                for version in (old, current)]
        return build_cnb_version_policy(language, rows, [], target_architecture="arm64")

    def test_retired_detected_version_upgrade_and_rollback_across_six_languages(self):
        for language, key, old, current in [
                ("Node.js", "CNB_NODE_VERSION", "24.13.0", "24.23.0"), ("java-maven", "BP_JVM_VERSION", "11", "17"),
                ("Python", "BP_CPYTHON_VERSION", "3.13", "3.14"), ("Golang", "BP_GO_VERSION", "1.24", "1.25"),
                (".NETCore", "BP_DOTNET_FRAMEWORK_VERSION", "8.0", "10.0"), ("PHP", "BP_PHP_VERSION", "8.2", "8.3")]:
            for cached, actual in [(old, current), (current, old)]:
                with self.subTest(language=language, cached=cached):
                    result = reconcile_cnb_runtime_envs(language, {key: cached, "CNB_RUNTIME_VERSION_SOURCE": "default"},
                                                        self.policy(language, cached, actual, available=[actual]))
                    self.assertEqual(result[key], actual)
                    self.assertEqual(result["CNB_RUNTIME_VERSION_SOURCE"], "default")

    def test_provenance_survives_read_save_language_normalization(self):
        for language in ("java-maven", "Python", "Golang", ".NETCore", "PHP", "Node.js"):
            envs = {"CNB_RUNTIME_VERSION_SOURCE": "default", "BUILD_RUNTIMES_SOURCE": "default"}
            sanitized = sanitize_build_env_dict_for_language(envs, language)
            self.assertEqual(sanitized["CNB_RUNTIME_VERSION_SOURCE"], "default")
            strategy, saved = normalize_source_build_config(language, build_strategy="cnb", build_env_dict=sanitized)
            self.assertEqual(strategy, "cnb")
            self.assertEqual(saved["CNB_RUNTIME_VERSION_SOURCE"], "default")
        self.assertNotIn("CNB_RUNTIME_VERSION_SOURCE", sanitize_build_env_dict_for_language(envs, "Ruby"))

    def test_unknown_and_updating_never_claim_an_automatic_default(self):
        for state in ("unknown", "updating"):
            envs = {"CNB_NODE_VERSION": "24.13.0", "BUILD_NODE_VERSION_SOURCE": "default"}
            summary = self.policy("Node.js", "24.13.0", "24.23.0", state=state, available=["24.23.0"])
            with self.assertRaisesRegex(ValueError, "尚未确认|更新"):
                reconcile_cnb_runtime_envs("Node.js", envs, summary)
            self.assertEqual(reconcile_cnb_runtime_envs("Node.js", envs, summary, validate=False)["CNB_NODE_VERSION"], "24.13.0")
            explicit = {"CNB_NODE_VERSION": "24.23.0"}
            self.assertEqual(reconcile_cnb_runtime_envs("Node.js", explicit, summary)["CNB_NODE_VERSION"], "24.23.0")

    def test_old_browser_cannot_silently_convert_auto_into_user_pin(self):
        current = {"CNB_NODE_VERSION": "24.13.0", "CNB_RUNTIME_VERSION_SOURCE": "default"}
        summary = self.policy("Node.js", "24.13.0", "24.23.0")
        result = reconcile_cnb_runtime_envs("Node.js", {"CNB_NODE_VERSION": "24.13.0"}, summary, current_envs=current)
        self.assertEqual(result["CNB_NODE_VERSION"], "24.13.0")
        self.assertEqual(result["CNB_RUNTIME_VERSION_SOURCE"], "default")
        with self.assertRaisesRegex(ValueError, "刷新"):
            reconcile_cnb_runtime_envs("Node.js", {"CNB_NODE_VERSION": "22.22.0"}, summary, current_envs=current)
        explicit = reconcile_cnb_runtime_envs("Node.js", {"CNB_NODE_VERSION": "24.13.0", "CNB_RUNTIME_VERSION_SOURCE": "user"},
                                              summary, current_envs=current)
        self.assertEqual(explicit["CNB_NODE_VERSION"], "24.13.0")

    def test_admin_architecture_and_missing_default_are_not_bypassed(self):
        envs = {"CNB_NODE_VERSION": "24.13.0", "CNB_RUNTIME_VERSION_SOURCE": "default"}
        for summary in (self.policy("Node.js", "24.13.0", "24.23.0", allowed=False),
                        self.policy("Node.js", "24.13.0", "24.23.0", architectures=["amd64"]),
                        self.policy("Node.js", "24.13.0", "", available=[])):
            with self.assertRaises(ValueError):
                reconcile_cnb_runtime_envs("Node.js", envs, summary)
        with self.assertRaises(ValueError):
            reconcile_cnb_runtime_envs("Node.js", {"CNB_NODE_VERSION": "24.13.0", "CNB_RUNTIME_VERSION_SOURCE": "user"},
                                       self.policy("Node.js", "24.13.0", "24.23.0", allowed=False))

    def test_actual_identity_reaches_worker_and_detection_keeps_provenance(self):
        summary = self.policy("Node.js", "24.13.0", "24.23.0")
        self.assertEqual(policy_summary_to_snapshot("Node.js", summary)["languages"]["nodejs"]["runtime_identity"], "a" * 64)
        envs = extract_cnb_envs_from_runtime_info({
            "language": "Node.js", "language_version": "24.13.0", "version_source": "default"})
        self.assertEqual(envs["CNB_RUNTIME_VERSION_SOURCE"], "default")
        self.assertEqual(envs["BUILD_NODE_VERSION_SOURCE"], "default")
        self.assertEqual(reconcile_cnb_runtime_envs("Ruby", {"CUSTOM": "value"}, {}), {"CUSTOM": "value"})

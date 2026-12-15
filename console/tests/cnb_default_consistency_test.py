from unittest import TestCase

from console.utils.cnb_build import (build_cnb_version_policy, policy_summary_to_snapshot,
                                     reconcile_cnb_runtime_envs, select_allowed_cnb_default_version,
                                     extract_cnb_envs_from_runtime_info,
                                     sanitize_build_env_dict_for_language, normalize_source_build_config)


# capability_id: console.cnb-build.static-runtime-independent
class CNBStaticRuntimeTests(TestCase):
    def test_static_does_not_require_or_inject_a_node_runtime(self):
        envs = {"BUILD_TYPE": "cnb", "CNB_OUTPUT_DIR": "."}
        for state in ("verified", "unknown", "updating"):
            for default in ("", "24.13.0"):
                for allowed in ([], ["24.13.0"]):
                    with self.subTest(state=state, default=default, allowed=allowed):
                        summary = {"nodejs": {"nodejs": {
                            "runtime_state": state, "visible_versions": ["24.13.0"],
                            "available_versions": ["24.13.0"], "allowed_versions": allowed,
                            "default_version": default, "supported_architectures": ["amd64"],
                            "target_architecture": "amd64"}}}
                        if state == "verified":
                            self.assertEqual(reconcile_cnb_runtime_envs("static", envs, summary), envs)
                        else:
                            with self.assertRaisesRegex(ValueError, "构建环境"):
                                reconcile_cnb_runtime_envs("static", envs, summary)
                        self.assertEqual(reconcile_cnb_runtime_envs("static", envs, summary, validate=False), envs)

    def test_static_without_policy_preserves_configuration_for_display_and_rejects_submission(self):
        envs = {"CNB_OUTPUT_DIR": "public"}
        current = {"CNB_NODE_VERSION": "24.13.0", "CNB_RUNTIME_VERSION_SOURCE": "default"}
        for language in ("static", " Static ", "dockerfile,static"):
            with self.subTest(language=language):
                self.assertEqual(reconcile_cnb_runtime_envs(language, envs, {}, current_envs=current, validate=False), envs)
                with self.assertRaisesRegex(ValueError, "构建环境"):
                    reconcile_cnb_runtime_envs(language, envs, {}, current_envs=current)

    def test_static_still_rejects_a_known_unsupported_architecture(self):
        envs = {"CNB_OUTPUT_DIR": "."}
        summary = {"nodejs": {"nodejs": {
            "runtime_state": "verified", "supported_architectures": ["amd64"], "target_architecture": "arm64"}}}
        with self.assertRaisesRegex(ValueError, "不支持目标架构"):
            reconcile_cnb_runtime_envs("static", envs, summary)
        self.assertEqual(reconcile_cnb_runtime_envs("static", envs, summary, validate=False), envs)

    def test_node_static_projects_still_require_a_node_default(self):
        summary = {"nodejs": {"nodejs": {
            "runtime_state": "verified", "default_version": "", "allowed_versions": [],
            "available_versions": [], "visible_versions": []}}}
        for language in ("Node.js", "Node.js,static", "static,Node.js"):
            with self.subTest(language=language):
                with self.assertRaisesRegex(ValueError, "没有允许且适用于目标架构的默认版本"):
                    reconcile_cnb_runtime_envs(language, {}, summary)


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
            with self.assertRaisesRegex(ValueError, "构建环境"):
                reconcile_cnb_runtime_envs("Node.js", envs, summary)
            self.assertEqual(reconcile_cnb_runtime_envs("Node.js", envs, summary, validate=False)["CNB_NODE_VERSION"], "24.13.0")
            explicit = {"CNB_NODE_VERSION": "24.23.0"}
            with self.assertRaisesRegex(ValueError, "构建环境"):
                reconcile_cnb_runtime_envs("Node.js", explicit, summary)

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

    def test_select_allowed_default_when_builder_default_disabled(self):
        rows = [
            {"version": "20.20.1", "build_strategy": "cnb", "show": True, "is_allowed": True,
             "first_choice": False, "is_available": True, "supported_architectures": ["amd64"],
             "cnb_runtime": {"state": "verified", "identity": "a" * 64}},
            {"version": "20.20.2", "build_strategy": "cnb", "show": True, "is_allowed": True,
             "first_choice": False, "is_available": True, "supported_architectures": ["amd64"],
             "cnb_runtime": {"state": "verified", "identity": "a" * 64}},
            {"version": "24.23.0", "build_strategy": "cnb", "show": False, "is_allowed": False,
             "first_choice": False, "is_available": True, "supported_architectures": ["amd64"],
             "cnb_runtime": {"state": "verified", "identity": "a" * 64}},
        ]
        summary = build_cnb_version_policy("Node.js", rows, [], target_architecture="amd64")
        detected = {
            "CNB_NODE_VERSION": "24.23.0",
            "BUILD_RUNTIMES": "24.23.0",
            "CNB_RUNTIME_VERSION_SOURCE": "default",
            "BUILD_NODE_VERSION_SOURCE": "default",
        }
        initialized = reconcile_cnb_runtime_envs(
            "Node.js", detected, summary, validate=False, prefer_allowed_default=True)
        self.assertEqual(initialized["CNB_NODE_VERSION"], "20.20.2")
        self.assertEqual(initialized["BUILD_RUNTIMES"], "20.20.2")
        self.assertEqual(initialized["CNB_RUNTIME_VERSION_SOURCE"], "default")
        # Build-time validation accepts the initialized allowed default without 409.
        validated = reconcile_cnb_runtime_envs("Node.js", initialized, summary, validate=True)
        self.assertEqual(validated["CNB_NODE_VERSION"], "20.20.2")

    def test_select_allowed_default_priority_order(self):
        def make_summary(rows, arch="amd64"):
            full_rows = [{
                "build_strategy": "cnb",
                "is_available": True,
                "supported_architectures": ["amd64", "arm64"],
                "cnb_runtime": {"state": "verified", "identity": "a" * 64},
                **row,
            } for row in rows]
            return build_cnb_version_policy("Node.js", full_rows, [], target_architecture=arch)

        # 1. Admin first_choice allowed+available wins over Builder default and higher versions.
        summary = make_summary([
            {"version": "20.20.1", "show": True, "is_allowed": True, "first_choice": True},
            {"version": "20.20.2", "show": True, "is_allowed": True, "first_choice": False},
            {"version": "24.23.0", "show": True, "is_allowed": True, "first_choice": False},
        ])
        self.assertEqual(
            select_allowed_cnb_default_version("Node.js", summary, requested="24.23.0", source="default"),
            "20.20.1")

        # 2. Builder declared default wins when no first_choice and it is allowed+available.
        summary = make_summary([
            {"version": "20.20.2", "show": True, "is_allowed": True, "first_choice": False},
            {"version": "24.23.0", "show": True, "is_allowed": True, "first_choice": False},
            {"version": "26.0.0", "show": True, "is_allowed": True, "first_choice": False},
        ])
        self.assertEqual(
            select_allowed_cnb_default_version("Node.js", summary, requested="24.23.0", source="default"),
            "24.23.0")

        # 3. Disallowed first_choice falls back to highest allowed+available visible version.
        summary = make_summary([
            {"version": "20.20.1", "show": True, "is_allowed": True, "first_choice": False},
            {"version": "20.20.2", "show": True, "is_allowed": True, "first_choice": False},
            {"version": "24.23.0", "show": False, "is_allowed": False, "first_choice": True},
        ])
        self.assertEqual(
            select_allowed_cnb_default_version("Node.js", summary, requested="24.23.0", source="default"),
            "20.20.2")

        # 4. Target architecture filtering only considers versions available on the target arch.
        summary = make_summary([
            {"version": "20.20.2", "show": True, "is_allowed": True, "first_choice": False,
             "supported_architectures": ["amd64", "arm64"]},
            {"version": "24.23.0", "show": True, "is_allowed": True, "first_choice": True,
             "supported_architectures": ["amd64"]},
        ], arch="arm64")
        self.assertEqual(
            select_allowed_cnb_default_version("Node.js", summary, requested="24.23.0", source="default"),
            "20.20.2")

        # 5. Hidden allowed version is used only when no visible allowed version exists.
        summary = make_summary([
            {"version": "20.20.1", "show": False, "is_allowed": True, "first_choice": False},
            {"version": "20.20.2", "show": False, "is_allowed": True, "first_choice": False},
            {"version": "24.23.0", "show": False, "is_allowed": False, "first_choice": False},
        ])
        self.assertEqual(
            select_allowed_cnb_default_version("Node.js", summary, requested="24.23.0", source="default"),
            "20.20.2")

    def test_prefer_allowed_default_preserves_explicit_constraints_and_zero_allowed_policy(self):
        rows = [
            {"version": "20.20.2", "build_strategy": "cnb", "show": True, "is_allowed": True,
             "first_choice": False, "is_available": True, "supported_architectures": ["amd64"],
             "cnb_runtime": {"state": "verified", "identity": "a" * 64}},
            {"version": "24.23.0", "build_strategy": "cnb", "show": False, "is_allowed": False,
             "first_choice": False, "is_available": True, "supported_architectures": ["amd64"],
             "cnb_runtime": {"state": "verified", "identity": "a" * 64}},
        ]
        summary = build_cnb_version_policy("Node.js", rows, [], target_architecture="amd64")
        for explicit_source in ("engines.node", "project", "user"):
            with self.subTest(source=explicit_source):
                envs = {"CNB_NODE_VERSION": "24.23.0", "CNB_RUNTIME_VERSION_SOURCE": explicit_source}
                result = reconcile_cnb_runtime_envs(
                    "Node.js", envs, summary, validate=False, prefer_allowed_default=True)
                self.assertEqual(result["CNB_NODE_VERSION"], "24.23.0")
                with self.assertRaisesRegex(ValueError, "已被管理员禁止"):
                    reconcile_cnb_runtime_envs("Node.js", result, summary, validate=True)

        zero_allowed_rows = [dict(row, is_allowed=False) for row in rows]
        zero_summary = build_cnb_version_policy("Node.js", zero_allowed_rows, [], target_architecture="amd64")
        default_envs = {"CNB_NODE_VERSION": "24.23.0", "CNB_RUNTIME_VERSION_SOURCE": "default"}
        unchanged = reconcile_cnb_runtime_envs(
            "Node.js", default_envs, zero_summary, validate=False, prefer_allowed_default=True)
        self.assertEqual(unchanged["CNB_NODE_VERSION"], "24.23.0")
        with self.assertRaisesRegex(ValueError, "已被管理员禁止"):
            reconcile_cnb_runtime_envs("Node.js", unchanged, zero_summary, validate=True)

    def test_retired_nodejs_patch_smoothly_migrates_within_same_major(self):
        rows = [
            {"version": "22.22.0", "build_strategy": "cnb", "show": True, "is_allowed": True,
             "first_choice": True, "is_available": True, "supported_architectures": ["amd64", "arm64"],
             "cnb_runtime": {"state": "verified", "identity": "a" * 64}},
            {"version": "24.23.0", "build_strategy": "cnb", "show": True, "is_allowed": True,
             "first_choice": False, "is_available": True, "supported_architectures": ["amd64", "arm64"],
             "cnb_runtime": {"state": "verified", "identity": "a" * 64}},
        ]
        summary = build_cnb_version_policy("Node.js", rows, [], target_architecture="arm64")
        for source in ("user", ""):
            with self.subTest(source=source):
                envs = {"CNB_NODE_VERSION": "24.13.0", "BUILD_RUNTIMES": "24.13.0"}
                if source:
                    envs["CNB_RUNTIME_VERSION_SOURCE"] = source
                result = reconcile_cnb_runtime_envs("Node.js", envs, summary, validate=True)
                self.assertEqual(result["CNB_NODE_VERSION"], "24.23.0")
                self.assertEqual(result["BUILD_RUNTIMES"], "24.23.0")

    def test_retired_nodejs_cross_major_or_forbidden_same_major_still_rejects_with_clear_message(self):
        rows = [
            {"version": "22.22.0", "build_strategy": "cnb", "show": True, "is_allowed": True,
             "first_choice": True, "is_available": True, "supported_architectures": ["amd64", "arm64"],
             "cnb_runtime": {"state": "verified", "identity": "a" * 64}},
            {"version": "24.23.0", "build_strategy": "cnb", "show": False, "is_allowed": False,
             "first_choice": False, "is_available": True, "supported_architectures": ["amd64", "arm64"],
             "cnb_runtime": {"state": "verified", "identity": "a" * 64}},
        ]
        summary = build_cnb_version_policy("Node.js", rows, [], target_architecture="arm64")
        with self.assertRaisesRegex(ValueError, "18\\.20\\.0.*构建源"):
            reconcile_cnb_runtime_envs(
                "Node.js", {"CNB_NODE_VERSION": "18.20.0", "CNB_RUNTIME_VERSION_SOURCE": "user"}, summary, validate=True)
        with self.assertRaisesRegex(ValueError, "24\\.13\\.0.*构建源"):
            reconcile_cnb_runtime_envs(
                "Node.js", {"CNB_NODE_VERSION": "24.13.0", "CNB_RUNTIME_VERSION_SOURCE": "user"}, summary, validate=True)

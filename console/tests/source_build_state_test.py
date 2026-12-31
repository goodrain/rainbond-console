from unittest import TestCase

from console.utils.source_build_state import (build_compile_env_payload, is_java_maven_language,
                                              normalize_detected_languages, pick_preferred_language,
                                              read_compile_env_state, restore_language_snapshot,
                                              update_auto_ports)


class SourceBuildStateTests(TestCase):
    def test_normalize_detected_languages_moves_dockerfile_after_non_dockerfile(self):
        self.assertEqual(normalize_detected_languages("dockerfile,Java-maven"), "Java-maven,dockerfile")
        self.assertEqual(normalize_detected_languages("dockerfile, Python"), "Python,dockerfile")

    def test_normalize_detected_languages_keeps_non_dockerfile_relative_order(self):
        self.assertEqual(normalize_detected_languages("dockerfile,Python,Go"), "Python,Go,dockerfile")

    def test_pick_preferred_language_prefers_non_dockerfile_candidate(self):
        self.assertEqual(pick_preferred_language("dockerfile,Java-maven"), "Java-maven")
        self.assertEqual(pick_preferred_language("dockerfile"), "dockerfile")

    def test_is_java_maven_language_supports_composite_detection(self):
        self.assertTrue(is_java_maven_language("Java-maven"))
        self.assertTrue(is_java_maven_language("dockerfile,Java-maven"))
        self.assertFalse(is_java_maven_language("dockerfile"))
        self.assertFalse(is_java_maven_language("dockerfile,Node.js"))

    def test_restore_language_snapshot_prefers_user_saved_and_backfills_detected_defaults(self):
        state = {
            "detected_defaults": {
                "Java-maven": {
                    "compile_env": {
                        "language": "Java-maven",
                        "runtimes": "1.8",
                        "procfile": "",
                        "dependencies": {}
                    },
                    "build_env_dict": {
                        "BUILD_RUNTIMES": "17",
                        "BUILD_MAVEN_BUILT_MODULE": "service-a",
                    },
                    "build_strategy": "cnb",
                    "cmd": "start web"
                }
            },
            "user_saved": {
                "Java-maven": {
                    "compile_env": {
                        "language": "Java-maven",
                        "runtimes": "21",
                        "procfile": "",
                        "dependencies": {}
                    },
                    "build_env_dict": {
                        "BUILD_RUNTIMES": "21",
                    },
                    "build_strategy": "cnb",
                }
            }
        }

        restored = restore_language_snapshot(
            state,
            "Java-maven",
            fallback_compile_env={
                "language": "Java-maven",
                "runtimes": "1.8",
                "procfile": "",
                "dependencies": {}
            })

        self.assertEqual(restored["compile_env"]["runtimes"], "21")
        self.assertEqual(restored["build_env_dict"]["BUILD_RUNTIMES"], "21")
        self.assertEqual(restored["build_env_dict"]["BUILD_MAVEN_BUILT_MODULE"], "service-a")
        self.assertEqual(restored["build_strategy"], "cnb")
        self.assertEqual(restored["cmd"], "start web")

    def test_build_compile_env_payload_preserves_legacy_fields_and_embeds_state(self):
        payload = build_compile_env_payload(
            {
                "language": "Java-maven",
                "runtimes": "17",
                "procfile": "",
                "dependencies": {}
            },
            {
                "detected_defaults": {
                    "Java-maven": {
                        "build_env_dict": {
                            "BUILD_RUNTIMES": "17"
                        }
                    }
                }
            })

        parsed_compile_env, parsed_state = read_compile_env_state(payload)
        self.assertEqual(parsed_compile_env["language"], "Java-maven")
        self.assertEqual(parsed_compile_env["runtimes"], "17")
        self.assertIn("Java-maven", parsed_state["detected_defaults"])

    def test_restore_language_snapshot_preserves_detected_ports_and_dockerfile_ports(self):
        state = {
            "detected_defaults": {
                "static": {
                    "compile_env": {"language": "static"},
                    "build_env_dict": {},
                    "build_strategy": "cnb",
                    "cmd": "",
                    "ports": [{"container_port": 8080, "protocol": "http"}],
                },
                "dockerfile": {
                    "compile_env": {"language": "dockerfile"},
                    "build_env_dict": {},
                    "build_strategy": "",
                    "cmd": "",
                    "ports": [{"container_port": 80, "protocol": "http"}],
                    "dockerfile_ports": {
                        "Dockerfile": [{"container_port": 80, "protocol": "http"}],
                        "docker/Dockerfile.alt": [{"container_port": 9000, "protocol": "http"}],
                    },
                },
            }
        }
        payload = build_compile_env_payload({"language": "static"}, state)
        _, parsed_state = read_compile_env_state(payload)

        restored_df = restore_language_snapshot(parsed_state, "dockerfile", fallback_compile_env={"language": "dockerfile"})
        self.assertEqual(restored_df["ports"], [{"container_port": 80, "protocol": "http"}])
        self.assertEqual(restored_df["dockerfile_ports"]["docker/Dockerfile.alt"], [{"container_port": 9000, "protocol": "http"}])

        restored_static = restore_language_snapshot(parsed_state, "static", fallback_compile_env={"language": "static"})
        self.assertEqual(restored_static["ports"], [{"container_port": 8080, "protocol": "http"}])

    def test_auto_ports_round_trip_in_compile_env_state(self):
        state = update_auto_ports({}, [{"container_port": 8080, "protocol": "http"}])
        payload = build_compile_env_payload({"language": "static"}, state)
        _, parsed_state = read_compile_env_state(payload)
        self.assertEqual(parsed_state["auto_ports"], [{"container_port": 8080, "protocol": "http"}])

        cleared = update_auto_ports(parsed_state, [])
        payload_cleared = build_compile_env_payload({"language": "dockerfile"}, cleared)
        _, parsed_cleared = read_compile_env_state(payload_cleared)
        self.assertEqual(parsed_cleared["auto_ports"], [])

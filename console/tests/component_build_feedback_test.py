# -*- coding: utf-8 -*-
from types import SimpleNamespace
from unittest import TestCase, mock

from console.services.build_feedback import (
    BuildFeedbackError,
    ComponentBuildFeedbackService,
    build_deploy_response_bean,
    capture_deploy_submission,
    diagnose_failed_build_logs,
    evaluate_build_preflight,
    extract_observed_stages,
    map_region_event_to_build_state,
    map_version_status_to_build_state,
    record_deploy_submission,
    sanitize_log_text,
    select_latest_build_summary,
    validate_event_id,
    verify_event_belongs_to_component,
)


class BuildFeedbackContractTests(TestCase):
    def test_deploy_response_bean_only_populates_eligible_manual_builds_from_actual_action(self):
        source_svc = SimpleNamespace(service_source="source_code", extend_method="stateless_multiple")
        with capture_deploy_submission() as sub:
            record_deploy_submission("evt-123", "upgrade", "build_from_source_code")
        self.assertEqual(
            build_deploy_response_bean(source_svc, "evt-123", submission=sub),
            {"event_id": "evt-123", "upgrade_requested": True},
        )

        image_svc = SimpleNamespace(service_source="docker_image", extend_method="stateless_multiple")
        with capture_deploy_submission() as sub2:
            record_deploy_submission("evt-456", "deploy", "build_from_image")
        self.assertEqual(
            build_deploy_response_bean(image_svc, "evt-456", submission=sub2),
            {"event_id": "evt-456", "upgrade_requested": False},
        )

        # Market upgrade (with group_version), VM, KubeBlocks, market, package_build stay empty.
        self.assertEqual(build_deploy_response_bean(source_svc, "evt-1", submission=sub, group_version="1.0"), {})
        for excluded_source in ("market", "vm_run", "kubeblocks", "third_party", "package_build"):
            svc = SimpleNamespace(service_source=excluded_source, extend_method="stateless_multiple")
            self.assertEqual(build_deploy_response_bean(svc, "evt-1", submission=sub), {})

        # Missing event_id or unknown action must be omitted rather than guessed.
        self.assertEqual(build_deploy_response_bean(source_svc, "", submission={}), {})
        self.assertEqual(build_deploy_response_bean(source_svc, "evt-only", submission={}), {"event_id": "evt-only"})

    def test_select_latest_build_summary_runs_before_pagination_and_rejects_ambiguous_ties(self):
        raw_versions = [
            {
                "event_id": "evt-old",
                "build_version": "20261228191022",
                "create_time": "2026-12-28T19:10:22+08:00",
                "final_status": "success",
            },
            {
                "event_id": "evt-latest",
                "build_version": "20261230142018",
                "create_time": "2026-12-30T14:20:18+08:00",
                "final_status": "failure",
            },
            {
                "event_id": "evt-mid",
                "build_version": "20261229100000",
                "create_time": "2026-12-29T10:00:00+08:00",
                "final_status": "",
            },
        ]
        summary = select_latest_build_summary(raw_versions)
        self.assertEqual(summary, {
            "event_id": "evt-latest",
            "build_version": "20261230142018",
            "created_at": "2026-12-30T14:20:18+08:00",
            "state": "failed",
        })
        self.assertIsInstance(summary["build_version"], str)

        # Identical timestamp & identical build_version with distinct event_ids -> return None instead of guessing.
        ambiguous = [
            {
                "event_id": "evt-a",
                "build_version": "20261230142018",
                "create_time": "2026-12-30T14:20:18+08:00",
                "final_status": "success",
            },
            {
                "event_id": "evt-b",
                "build_version": "20261230142018",
                "create_time": "2026-12-30T14:20:18+08:00",
                "final_status": "failure",
            },
        ]
        self.assertIsNone(select_latest_build_summary(ambiguous))
        self.assertIsNone(select_latest_build_summary([]))

    def test_event_and_version_state_mappings_are_kept_strictly_separate(self):
        self.assertEqual(map_version_status_to_build_state("success"), "succeeded")
        self.assertEqual(map_version_status_to_build_state("failure"), "failed")
        self.assertEqual(map_version_status_to_build_state(""), "running")
        self.assertEqual(map_version_status_to_build_state("lost"), "unconfirmed")

        # Region ServiceEvent: final_status=complete alone is NOT success.
        self.assertEqual(map_region_event_to_build_state({"final_status": "complete", "status": "failure"}), "failed")
        self.assertEqual(map_region_event_to_build_state({"final_status": "complete", "status": "success"}), "succeeded")
        self.assertEqual(map_region_event_to_build_state({"final_status": "complete", "status": ""}), "unconfirmed")
        self.assertEqual(map_region_event_to_build_state({"final_status": "", "status": "", "start_time": ""}), "submitted")
        self.assertEqual(
            map_region_event_to_build_state({"final_status": "", "status": "", "start_time": "2026-12-30T14:20:01+08:00"}),
            "running",
        )

    def test_event_ownership_and_type_verification(self):
        valid_event = {
            "event_id": "evt-1",
            "tenant_id": "region-tenant-1",
            "service_id": "svc-1",
            "target": "service",
            "target_id": "svc-1",
            "opt_type": "build-service",
        }
        self.assertTrue(verify_event_belongs_to_component(valid_event, "evt-1", "svc-1", ["region-tenant-1"]))
        # Wrong tenant / wrong service / non-build opt_type must all be rejected.
        self.assertFalse(verify_event_belongs_to_component(valid_event, "evt-1", "svc-1", ["region-tenant-2"]))
        self.assertFalse(verify_event_belongs_to_component(valid_event, "evt-1", "svc-2", ["region-tenant-1"]))
        upgrade_event = dict(valid_event, opt_type="upgrade")
        self.assertFalse(verify_event_belongs_to_component(upgrade_event, "evt-1", "svc-1", ["region-tenant-1"]))

        with self.assertRaises(BuildFeedbackError) as ctx:
            validate_event_id("../bad")
        self.assertEqual(ctx.exception.status_code, 400)


class BuildDiagnosisRulesTests(TestCase):
    def test_target_push_denied_requires_both_push_action_and_denial_and_respects_permission(self):
        logs = [
            {"time": "2026-12-30T14:20:06+08:00", "message": "[git] pull or clone code successfully"},
            {"time": "2026-12-30T14:21:24+08:00", "message": "[INFO] BUILD SUCCESS"},
            {
                "time": "2026-12-30T14:21:29+08:00",
                "step": "pushimage",
                "message": "POST https://user:secret@goodrain.me/v2/app/blobs/uploads/?token=abc -> 401 Unauthorized",
            },
            {
                "time": "2026-12-30T14:21:30+08:00",
                "step": "pushimage",
                "message": "failed to push image goodrain.me/app:v1: unauthorized: authentication required",
            },
        ]
        stage, last_out, diag_admin = diagnose_failed_build_logs(logs, can_manage_registry=True)
        self.assertEqual(stage, "push_image")
        self.assertEqual(last_out, "2026-12-30T14:21:30+08:00")
        self.assertEqual(diag_admin["kind"], "target_push_denied")
        self.assertEqual(diag_admin["next_action"], "check_registry")
        self.assertTrue(len(diag_admin["evidence"]) >= 1)
        # Ensure credentials & query params were redacted.
        combined_ev = " ".join(item["message"] for item in diag_admin["evidence"])
        self.assertNotIn("secret", combined_ev)
        self.assertNotIn("token=abc", combined_ev)

        _, _, diag_dev = diagnose_failed_build_logs(logs, can_manage_registry=False)
        self.assertEqual(diag_dev["next_action"], "contact_admin")

        # Standalone 401 without push or pull context must NOT falsely classify as push denied.
        standalone_401 = [{"time": "2026-12-30T14:20:10+08:00", "message": "HTTP 401 Unauthorized"}]
        _, _, diag_ambiguous = diagnose_failed_build_logs(standalone_401)
        self.assertEqual(diag_ambiguous["kind"], "unknown")

    def test_source_image_pull_failed_matches_pull_action_and_failure(self):
        logs = [
            {"time": "2026-12-30T14:20:01+08:00", "message": "Start with the image build application task"},
            {
                "time": "2026-12-30T14:20:09+08:00",
                "step": "pullimage",
                "message": (
                    "Error response from daemon: pull access denied for "
                    "registry.corp.local/app:v1 (HTTP 401 unauthorized)"
                ),
            },
        ]
        stage, _, diag = diagnose_failed_build_logs(logs)
        self.assertEqual(stage, "pull_image")
        self.assertEqual(diag["kind"], "source_image_pull_failed")
        self.assertEqual(diag["next_action"], "check_source")
        self.assertNotIn("过期", diag["summary"])

    def test_source_image_pull_failed_identifies_arch_mismatch_before_generic_or_not_found(self):
        # Raw containerd error contains both "no match for platform" and "not found".
        raw_logs = [
            {"time": "2026-12-31T17:31:09+08:00", "message": "start get image:m.daocloud.io/docker.io/arm64v8/nginx:alpine"},
            {
                "time": "2026-12-31T17:31:09+08:00",
                "step": "pullimage",
                "message": "no match for platform in manifest sha256:504518cc: not found",
            },
        ]
        stage, _, diag = diagnose_failed_build_logs(raw_logs)
        self.assertEqual(stage, "pull_image")
        self.assertEqual(diag["kind"], "source_image_pull_failed")
        self.assertIn("架构", diag["summary"])
        self.assertNotIn("未找到对应镜像或标签", diag["summary"])

        # Enhanced Chinese arch mismatch line must win even if a generic pull-failed line precedes it.
        reordered_logs = [
            {"time": "2026-12-31T17:31:09+08:00", "message": "start get image:m.daocloud.io/docker.io/arm64v8/nginx:alpine"},
            {
                "time": "2026-12-31T17:31:09+08:00",
                "step": "builder-exector",
                "message": "拉取镜像失败，请排查镜像是否可以访问: m.daocloud.io/docker.io/arm64v8/nginx:alpine",
            },
            {
                "time": "2026-12-31T17:31:09+08:00",
                "step": "pullimage",
                "message": "镜像架构不匹配（当前构建节点架构为 amd64）: 请更换支持 amd64 的镜像（或多架构镜像），或在对应架构节点上构建部署",
            },
        ]
        stage2, _, diag2 = diagnose_failed_build_logs(reordered_logs)
        self.assertEqual(stage2, "pull_image")
        self.assertEqual(diag2["kind"], "source_image_pull_failed")
        self.assertEqual(diag2["summary"], "拉取源镜像失败，镜像架构与当前构建环境不匹配")
        self.assertIn("当前架构", diag2["first_responder"])
        self.assertEqual(diag2["next_action"], "check_source")

    def test_dependency_timeout_requires_dependency_action_and_distinguishes_dockerfile_and_whole_build_timeout(self):
        maven_logs = [
            {
                "time": "2026-12-30T14:20:10+08:00",
                "message": "[INFO] Downloading from central: https://repo.maven.apache.org/maven2/a.pom",
            },
            {
                "time": "2026-12-30T14:23:16+08:00",
                "message": "[ERROR] Connect to repo.maven.apache.org:443 failed: connect timed out",
            },
            {"time": "2026-12-30T14:23:18+08:00", "message": "Compiling the source code failure"},
        ]
        stage, _, diag = diagnose_failed_build_logs(maven_logs)
        self.assertEqual(stage, "dependencies")
        self.assertEqual(diag["kind"], "dependency_timeout")
        self.assertEqual(diag["next_action"], "check_source")

        dockerfile_logs = [
            {"time": "2026-12-30T14:20:07+08:00", "message": "Start parse Dockerfile"},
            {"time": "2026-12-30T14:20:13+08:00", "message": "[buildkit] RUN npm ci"},
            {
                "time": "2026-12-30T14:21:50+08:00",
                "message": "npm ERR! network request to https://registry.npmjs.org/a.tgz failed, reason: connect ETIMEDOUT",
            },
        ]
        _, _, diag_df = diagnose_failed_build_logs(dockerfile_logs)
        self.assertEqual(diag_df["kind"], "dependency_timeout")
        self.assertIn("Dockerfile", diag_df["summary"])
        self.assertEqual(diag_df["next_action"], "view_log")

        # Whole build timeout alone must NOT match dependency_timeout.
        whole_timeout = [
            {
                "time": "2026-12-30T15:20:00+08:00",
                "message": "Build timeout, exceeded maximum build time of 60 minutes, please check build logs",
            },
        ]
        _, _, diag_whole = diagnose_failed_build_logs(whole_timeout)
        self.assertEqual(diag_whole["kind"], "unknown")

    def test_ignores_recovered_earlier_retry_and_uses_final_failing_step(self):
        logs = [
            {"time": "2026-12-30T14:20:02+08:00", "message": "Start with the image build application task"},
            {"time": "2026-12-30T14:20:05+08:00", "step": "pullimage", "message": "pull image failed: timed out"},
            {
                "time": "2026-12-30T14:20:06+08:00",
                "message": "The application task to build from the mirror failed to execute，will try",
            },
            {
                "time": "2026-12-30T14:20:15+08:00",
                "step": "pushimage",
                "message": "failed to push image goodrain.me/app:v2: 401 unauthorized",
            },
        ]
        stage, _, diag = diagnose_failed_build_logs(logs, can_manage_registry=True)
        self.assertEqual(stage, "push_image")
        self.assertEqual(diag["kind"], "target_push_denied")

    def test_unknown_with_no_concrete_evidence_returns_empty_evidence_and_none_action(self):
        logs = [
            {"time": "2026-12-30T14:20:06+08:00", "message": "pull or clone code successfully"},
            {"time": "2026-12-30T14:20:48+08:00", "message": "Build failed, please check build logs"},
        ]
        _, _, diag = diagnose_failed_build_logs(logs)
        self.assertEqual(diag["kind"], "unknown")
        self.assertEqual(diag["evidence"], [])
        self.assertEqual(diag["next_action"], "none")

    def test_sanitize_log_text_strips_credentials_and_query_params(self):
        raw = "\x1b[31mAuthorization: Bearer topsecret123 https://u:p@example.com/repo?token=xyz password=mysecret\x1b[0m"
        cleaned = sanitize_log_text(raw)
        self.assertNotIn("topsecret123", cleaned)
        self.assertNotIn("u:p@", cleaned)
        self.assertNotIn("token=xyz", cleaned)
        self.assertNotIn("mysecret", cleaned)
        self.assertNotIn("\x1b", cleaned)

    def test_git_fetch_failed_replays_real_screenshot_and_merges_repeated_evidence(self):
        logs = [
            {"time": "2026-12-30T16:24:06+08:00", "message": "Build app version from source code start"},
            {
                "time": "2026-12-30T16:24:06+08:00",
                "message": "Start clone source code from https://gitee.com/rainbond/sourcecode-exaples.git",
            },
            {
                "time": "2026-12-30T16:24:06+08:00",
                "message": "访问仓库失败。可能的原因：① 仓库地址错误或不存在；② 仓库为私有，需要配置访问凭证；③ 分支名称错误。请检查仓库地址和分支名称，或配置用户名和密码/Access Token",
            },
            {
                "time": "2026-12-30T16:24:06+08:00",
                "message": "访问仓库失败。可能的原因：① 仓库地址错误或不存在；② 仓库为私有，需要配置访问凭证；③ 分支名称错误。请检查仓库地址和分支名称，或配置用户名和密码/Access Token",
            },
            {
                "time": "2026-12-30T16:24:06+08:00",
                "message": "访问仓库失败。可能的原因：① 仓库地址错误或不存在；② 仓库为私有，需要配置访问凭证；③ 分支名称错误。请检查仓库地址和分支名称，或配置用户名和密码/Access Token",
            },
        ]
        stage, _, diag = diagnose_failed_build_logs(logs)
        self.assertEqual(stage, "fetch_source")
        self.assertEqual(diag["kind"], "git_fetch_failed")
        self.assertEqual(diag["summary"], "拉取代码失败，无法访问 Git 仓库")
        self.assertEqual(diag["next_action"], "check_source")
        self.assertIn("核对仓库地址", diag["first_responder"])
        self.assertEqual(diag["handoff"], "")
        self.assertNotIn("反馈 Rainbond", diag["first_responder"])
        self.assertNotIn("反馈 Rainbond", diag["handoff"])
        primary_items = [e for e in diag["evidence"] if e.get("is_primary")]
        self.assertEqual(len(primary_items), 1)
        self.assertEqual(primary_items[0]["count"], 3)

    def test_bare_http_numbers_without_request_context_do_not_false_match(self):
        logs = [
            {"time": "2026-12-30T14:20:01+08:00", "step": "pushimage", "message": "开始推送镜像：goodrain.me/app:v401"},
            {"time": "2026-12-30T14:20:02+08:00", "step": "pushimage", "message": "layer sha256:403abcd401 uploaded"},
            {"time": "2026-12-30T14:20:05+08:00", "message": "Build failed, please check build logs"},
        ]
        stage, _, diag = diagnose_failed_build_logs(logs)
        self.assertEqual(stage, "push_image")
        self.assertEqual(diag["kind"], "unknown")
        self.assertIn("推送镜像", diag["summary"])

    def test_scheduling_oom_disk_version_and_compile_rules_respect_strict_guardrails(self):
        # 1. Scheduling failure
        sched_logs = [
            {
                "time": "2026-12-30T14:20:01+08:00",
                "message": (
                    "[BUILD STATUS] Kubernetes event: FailedScheduling: "
                    "0/3 nodes are available: 3 Insufficient memory."
                ),
            },
        ]
        stage, _, diag = diagnose_failed_build_logs(sched_logs)
        self.assertEqual(stage, "scheduling")
        self.assertEqual(diag["kind"], "pod_scheduling_failed")
        self.assertEqual(diag["next_action"], "contact_admin")

        # 2. Explicit OOM vs bare exit code 137
        oom_logs = [
            {"time": "2026-12-30T14:20:01+08:00", "message": "===> BUILDING"},
            {
                "time": "2026-12-30T14:20:30+08:00",
                "message": "[BUILD STATUS] build container state: Failed; build: OOMKilled (exit code 137)",
            },
        ]
        stage, _, diag = diagnose_failed_build_logs(oom_logs)
        self.assertEqual(stage, "compile")
        self.assertEqual(diag["kind"], "build_oom_killed")

        bare_137_logs = [
            {"time": "2026-12-30T14:20:01+08:00", "message": "===> BUILDING"},
            {"time": "2026-12-30T14:20:30+08:00", "message": "command exited with code 137"},
        ]
        stage, _, diag = diagnose_failed_build_logs(bare_137_logs)
        self.assertEqual(stage, "compile")
        self.assertEqual(diag["kind"], "unknown")

        # 3. Disk full does not blame whole node blindly
        disk_logs = [
            {"time": "2026-12-30T14:20:01+08:00", "message": "===> EXPORTING"},
            {"time": "2026-12-30T14:20:30+08:00", "message": "write /cache/layer.tar: no space left on device"},
        ]
        stage, _, diag = diagnose_failed_build_logs(disk_logs)
        self.assertEqual(stage, "push_image")
        self.assertEqual(diag["kind"], "build_disk_full")
        self.assertNotIn("整台节点", diag["summary"])

        # 4. Tool version mismatch
        ver_logs = [
            {"time": "2026-12-30T14:20:01+08:00", "message": "Start compiling the source code"},
            {"time": "2026-12-30T14:20:10+08:00", "message": "[ERROR] Fatal error compiling: error: invalid target release: 21"},
        ]
        stage, _, diag = diagnose_failed_build_logs(ver_logs)
        self.assertEqual(stage, "compile")
        self.assertEqual(diag["kind"], "tool_version_mismatch")
        self.assertEqual(diag["next_action"], "check_source")

        # 5. Concrete compile error anchors on first error; bare exit code 1 stays unknown
        comp_logs = [
            {"time": "2026-12-30T14:20:01+08:00", "message": "Start compiling the source code"},
            {"time": "2026-12-30T14:20:10+08:00", "message": "[ERROR] /src/App.java:[12,5] cannot find symbol"},
            {"time": "2026-12-30T14:20:11+08:00", "message": "[ERROR] /src/App.java:[20,5] cannot find symbol"},
            {"time": "2026-12-30T14:20:12+08:00", "message": "exit status 1"},
        ]
        stage, _, diag = diagnose_failed_build_logs(comp_logs)
        self.assertEqual(stage, "compile")
        self.assertEqual(diag["kind"], "compile_error")
        primary = [e for e in diag["evidence"] if e.get("is_primary")][0]
        self.assertIn("[12,5]", primary["message"])

        bare_exit_logs = [
            {"time": "2026-12-30T14:20:01+08:00", "message": "Start compiling the source code"},
            {"time": "2026-12-30T14:20:12+08:00", "message": "exit status 1"},
        ]
        stage, _, diag = diagnose_failed_build_logs(bare_exit_logs)
        self.assertEqual(stage, "compile")
        self.assertEqual(diag["kind"], "unknown")

    def test_observed_stages_only_includes_evidenced_stages(self):
        entries = [
            {"clean": "Build app version from source code start", "step": ""},
            {"clean": "Start clone source code from https://example.com/a.git", "step": "clone_code"},
        ]
        self.assertEqual(extract_observed_stages(entries), ["fetch_source"])

    def test_npm_timeout_retried_successfully_then_ts_compile_error(self):
        logs = [
            {"time": "2026-12-30T17:00:01+08:00", "message": "npm ci"},
            {
                "time": "2026-12-30T17:00:15+08:00",
                "message": "npm warn retry will retry, error on last attempt: Error: connect ETIMEDOUT registry.npmjs.org",
            },
            {"time": "2026-12-30T17:00:30+08:00", "message": "added 420 packages in 28s"},
            {"time": "2026-12-30T17:00:31+08:00", "message": "> tsc && vite build"},
            {
                "time": "2026-12-30T17:00:35+08:00",
                "message": "src/App.tsx(12,5): error TS2322: Type 'string' is not assignable to type 'number'.",
            },
        ]
        stage, _, diag = diagnose_failed_build_logs(logs)
        self.assertEqual(stage, "compile")
        self.assertEqual(diag["kind"], "compile_error")
        primary = [e for e in diag["evidence"] if e.get("is_primary")][0]
        self.assertIn("TS2322", primary["message"])

    def test_dependency_fetch_failed_target_push_failed_and_language_detect_failed(self):
        # 1. Dependency 401/404/checksum
        dep_404 = [
            {"time": "2026-12-30T17:01:01+08:00", "message": "npm install"},
            {"time": "2026-12-30T17:01:03+08:00", "message": "npm ERR! code E404"},
            {
                "time": "2026-12-30T17:01:03+08:00",
                "message": "npm ERR! 404 Not Found - GET https://registry.npmjs.org/@corp/pkg",
            },
        ]
        stage, _, diag = diagnose_failed_build_logs(dep_404)
        self.assertEqual(stage, "dependencies")
        self.assertEqual(diag["kind"], "dependency_fetch_failed")
        self.assertEqual(diag["next_action"], "check_source")

        # 2. Target push 5xx / cert
        push_503 = [
            {"time": "2026-12-30T17:02:01+08:00", "step": "pushimage", "message": "开始推送镜像：goodrain.me/app:v1"},
            {
                "time": "2026-12-30T17:02:05+08:00",
                "step": "pushimage",
                "message": "received unexpected HTTP 503 Service Unavailable",
            },
        ]
        stage, _, diag = diagnose_failed_build_logs(push_503, can_manage_registry=True)
        self.assertEqual(stage, "push_image")
        self.assertEqual(diag["kind"], "target_push_failed")
        self.assertIn("5xx", diag["summary"])
        self.assertEqual(diag["next_action"], "check_registry")

        # 3. Language detection failure
        lang_fail = [
            {"time": "2026-12-30T17:03:01+08:00", "message": "===> DETECTING"},
            {"time": "2026-12-30T17:03:02+08:00", "message": "ERROR: No buildpack groups passed detection."},
        ]
        stage, _, diag = diagnose_failed_build_logs(lang_fail)
        self.assertEqual(stage, "compile")
        self.assertEqual(diag["kind"], "language_detect_failed")
        self.assertEqual(diag["next_action"], "check_source")

    def test_evaluate_build_preflight_blocks_only_deterministic_errors_and_never_blocks_warnings(self):
        invalid_git = SimpleNamespace(
            service_source="source_code", extend_method="stateless_multiple", git_url="not a valid url", code_version="main"
        )
        res_err = evaluate_build_preflight(invalid_git)
        self.assertTrue(res_err["eligible"])
        self.assertFalse(res_err["can_proceed"])
        self.assertEqual(res_err["items"][0]["code"], "invalid_git_url")

        warn_branch = SimpleNamespace(
            service_source="source_code",
            extend_method="stateless_multiple",
            git_url="https://git.internal.corp/team/app.git",
            code_version="",
        )
        res_warn = evaluate_build_preflight(warn_branch)
        self.assertTrue(res_warn["can_proceed"])
        self.assertEqual(res_warn["items"][0]["level"], "warning")

        latest_img = SimpleNamespace(
            service_source="docker_image", extend_method="stateless_multiple", image="nginx:latest"
        )
        res_img = evaluate_build_preflight(latest_img)
        self.assertTrue(res_img["can_proceed"])
        self.assertEqual(res_img["items"][0]["code"], "mutable_image_tag")

        ok_img = SimpleNamespace(
            service_source="docker_image", extend_method="stateless_multiple", image="nginx:1.25.4"
        )
        res_ok = evaluate_build_preflight(ok_img)
        self.assertTrue(res_ok["can_proceed"])
        self.assertEqual(res_ok["items"], [])

        market = SimpleNamespace(service_source="market", extend_method="stateless_multiple", git_url="")
        self.assertFalse(evaluate_build_preflight(market)["eligible"])


class ComponentBuildFeedbackServiceTests(TestCase):
    def setUp(self):
        self.svc = ComponentBuildFeedbackService()
        self.user = SimpleNamespace(user_id=101, enterprise_id="ent-1", nick_name="zhangsan")
        self.tenant = SimpleNamespace(tenant_id="t-1", tenant_name="team-1", enterprise_id="ent-1")
        self.service = SimpleNamespace(
            service_id="svc-1",
            service_alias="gr-order",
            service_region="region-1",
            service_source="source_code",
            extend_method="stateless_multiple",
        )
        self.region_repo = mock.Mock()
        self.region_repo.get_team_region_by_tenant_and_region.return_value = SimpleNamespace(region_tenant_id="rt-1")
        self.region_api = mock.Mock()
        self.region_api.get_service_build_versions.return_value = {
            "bean": {"list": [{"event_id": "evt-1", "build_version": "20261230142018", "final_status": "failure"}]}
        }

    def test_default_status_query_does_not_read_logs_and_diagnose_caches_per_scope(self):
        self.region_api.get_tenant_events.return_value = {
            "list": [{
                "event_id": "evt-1",
                "tenant_id": "rt-1",
                "service_id": "svc-1",
                "target": "service",
                "target_id": "svc-1",
                "opt_type": "build-service",
                "final_status": "complete",
                "status": "failure",
                "start_time": "2026-12-30T14:20:01+08:00",
                "end_time": "2026-12-30T14:21:30+08:00",
            }]
        }
        self.region_api.get_events_log.return_value = (
            SimpleNamespace(status=200),
            {"list": [
                {"time": "2026-12-30T14:21:29+08:00", "step": "pushimage", "message": "failed to push image: 401 unauthorized"},
            ]},
        )

        with mock.patch.object(self.svc, "_get_region_clients", return_value=(self.region_repo, self.region_api)):
            # Default query must NOT touch get_events_log.
            status_only = self.svc.get_build_detail(self.user, self.tenant, self.service, "evt-1", diagnose=False)
            self.assertEqual(status_only["state"], "failed")
            self.assertIsNone(status_only["diagnosis"])
            self.region_api.get_events_log.assert_not_called()

            # diagnose=1 with registry admin vs viewer must isolate caches by visibility scope.
            diag_admin = self.svc.get_build_detail(
                self.user, self.tenant, self.service, "evt-1", diagnose=True, can_manage_registry=True)
            self.assertEqual(diag_admin["diagnosis"]["next_action"], "check_registry")
            self.assertEqual(self.region_api.get_events_log.call_count, 1)

            # Repeat same scope -> hits cache (no second log read).
            diag_admin_2 = self.svc.get_build_detail(
                self.user, self.tenant, self.service, "evt-1", diagnose=True, can_manage_registry=True)
            self.assertEqual(diag_admin_2["diagnosis"]["next_action"], "check_registry")
            self.assertEqual(self.region_api.get_events_log.call_count, 1)

            # Different visibility scope -> cache isolated, produces contact_admin.
            diag_viewer = self.svc.get_build_detail(
                self.user, self.tenant, self.service, "evt-1", diagnose=True, can_manage_registry=False)
            self.assertEqual(diag_viewer["diagnosis"]["next_action"], "contact_admin")
            self.assertEqual(self.region_api.get_events_log.call_count, 2)

    def test_empty_logs_are_not_permanently_cached(self):
        self.region_api.get_tenant_events.return_value = {
            "list": [{
                "event_id": "evt-empty",
                "tenant_id": "rt-1",
                "service_id": "svc-1",
                "target": "service",
                "target_id": "svc-1",
                "opt_type": "build-service",
                "final_status": "complete",
                "status": "failure",
            }]
        }
        self.region_api.get_service_build_versions.return_value = {"bean": {"list": []}}
        self.region_api.get_events_log.side_effect = [
            (SimpleNamespace(status=200), {"list": []}),
            (SimpleNamespace(status=200), {"list": [
                {"time": "2026-12-30T14:21:29+08:00", "step": "pullimage", "message": "pull image failed: 404 not found"},
            ]}),
        ]

        with mock.patch.object(self.svc, "_get_region_clients", return_value=(self.region_repo, self.region_api)):
            first = self.svc.get_build_detail(self.user, self.tenant, self.service, "evt-empty", diagnose=True)
            self.assertEqual(first["diagnosis"]["kind"], "unknown")
            second = self.svc.get_build_detail(self.user, self.tenant, self.service, "evt-empty", diagnose=True)
            self.assertEqual(second["diagnosis"]["kind"], "source_image_pull_failed")
            self.assertEqual(self.region_api.get_events_log.call_count, 2)

    def test_upgrade_dispatch_failure_preserves_succeeded_artifact_and_flags_dispatch_error(self):
        self.region_api.get_tenant_events.return_value = {
            "list": [{
                "event_id": "evt-dispatch",
                "tenant_id": "rt-1",
                "service_id": "svc-1",
                "target": "service",
                "target_id": "svc-1",
                "opt_type": "build-service",
                "final_status": "complete",
                "status": "failure",
                "message": "Send upgrade action failed",
            }]
        }
        self.region_api.get_service_build_versions.return_value = {
            "bean": {"list": [{"event_id": "evt-dispatch", "build_version": "20261230142018", "final_status": "success"}]}
        }
        with mock.patch.object(self.svc, "_get_region_clients", return_value=(self.region_repo, self.region_api)):
            res = self.svc.get_build_detail(self.user, self.tenant, self.service, "evt-dispatch", diagnose=False)
            self.assertEqual(res["state"], "succeeded")
            self.assertTrue(res.get("upgrade_dispatch_failed"))

    def test_foreign_or_non_build_event_returns_404_and_rate_limit_returns_429(self):
        self.region_api.get_tenant_events.return_value = {
            "list": [{
                "event_id": "evt-foreign",
                "tenant_id": "rt-OTHER",
                "service_id": "svc-1",
                "target": "service",
                "opt_type": "build-service",
            }]
        }
        with mock.patch.object(self.svc, "_get_region_clients", return_value=(self.region_repo, self.region_api)):
            with self.assertRaises(BuildFeedbackError) as ctx:
                self.svc.get_build_detail(self.user, self.tenant, self.service, "evt-foreign")
            self.assertEqual(ctx.exception.status_code, 404)

        # Rate limit check
        with mock.patch.object(self.svc.cache, "check_rate_limit", return_value=False):
            self.region_api.get_tenant_events.return_value = {
                "list": [{
                    "event_id": "evt-1",
                    "tenant_id": "rt-1",
                    "service_id": "svc-1",
                    "target": "service",
                    "opt_type": "build-service",
                    "final_status": "complete",
                    "status": "failure",
                }]
            }
            with mock.patch.object(self.svc, "_get_region_clients", return_value=(self.region_repo, self.region_api)):
                with self.assertRaises(BuildFeedbackError) as ctx:
                    self.svc.get_build_detail(self.user, self.tenant, self.service, "evt-1", diagnose=True)
                self.assertEqual(ctx.exception.status_code, 429)

    def test_upstream_failure_returns_502_or_503_without_fabricating_build_state(self):
        self.region_api.get_tenant_events.side_effect = RuntimeError("region unreachable")
        with mock.patch.object(self.svc, "_get_region_clients", return_value=(self.region_repo, self.region_api)):
            with self.assertRaises(BuildFeedbackError) as ctx:
                self.svc.get_build_detail(self.user, self.tenant, self.service, "evt-1", diagnose=False)
            self.assertEqual(ctx.exception.status_code, 502)

        self.region_api.get_tenant_events.side_effect = None
        self.region_api.get_tenant_events.return_value = {
            "list": [{
                "event_id": "evt-log-err",
                "tenant_id": "rt-1",
                "service_id": "svc-1",
                "target": "service",
                "opt_type": "build-service",
                "final_status": "complete",
                "status": "failure",
            }]
        }
        self.region_api.get_events_log.side_effect = RuntimeError("log storage down")
        with mock.patch.object(self.svc, "_get_region_clients", return_value=(self.region_repo, self.region_api)):
            with self.assertRaises(BuildFeedbackError) as ctx:
                self.svc.get_build_detail(self.user, self.tenant, self.service, "evt-log-err", diagnose=True)
            self.assertEqual(ctx.exception.status_code, 503)

    def test_buildkit_fsverity_warning_does_not_hijack_compile_error_or_exit_137(self):
        compile_logs = [
            {"message": "Start parse Dockerfile", "time": "2026-12-31T17:55:15+08:00"},
            {
                "message": (
                    'time="2026-12-31T09:55:27Z" level=warning msg="failed check for fsverity support" '
                    'error="enable fsverity failed: operation not supported" path=/cache/buildkit/abc'
                ),
                "time": "2026-12-31T17:55:27+08:00",
            },
            {
                "message": "#2 [internal] load metadata for registry.cn-hangzhou.aliyuncs.com/goodrain/nginx:alpine",
                "time": "2026-12-31T17:55:27+08:00",
            },
            {"message": "#2 DONE 0.6s", "time": "2026-12-31T17:55:27+08:00"},
            {
                "message": "#4 [1/2] FROM registry.cn-hangzhou.aliyuncs.com/goodrain/nginx:alpine@sha256:abc",
                "time": "2026-12-31T17:55:27+08:00",
            },
            {"message": "#4 DONE 1.6s", "time": "2026-12-31T17:55:29+08:00"},
            {"message": '#5 [2/2] RUN echo "INFO: https://example.invalid/check?case=qa-log-38" && exit 1', "time": "2026-12-31T17:55:29+08:00"},
            {"message": "#5 0.104 ERROR: Demo.java:42: error: cannot find symbol", "time": "2026-12-31T17:55:29+08:00"},
            {"message": "#5 0.104 INFO: sample URL https://example.invalid/check?case=qa-log-38", "time": "2026-12-31T17:55:29+08:00"},
            {"message": "#5 0.105 ERROR: Demo.java:42: error: cannot find symbol", "time": "2026-12-31T17:55:29+08:00"},
            {
                "message": '#5 ERROR: process "/bin/sh -c exit 1" did not complete successfully: exit code: 1',
                "time": "2026-12-31T17:55:29+08:00",
            },
        ]
        stage, _, diag = diagnose_failed_build_logs(compile_logs)
        self.assertEqual(stage, "compile")
        self.assertEqual(diag["kind"], "compile_error")
        primary = next((e for e in diag["evidence"] if e.get("is_primary")), {})
        self.assertIn("Demo.java:42: error: cannot find symbol", primary.get("message", ""))
        self.assertNotIn("fsverity", str(diag["evidence"]))
        self.assertNotIn("case=qa-log-38", str(diag["evidence"]))

        exit_137_logs = [
            {"message": "Start parse Dockerfile", "time": "2026-12-31T17:55:15+08:00"},
            {
                "message": (
                    'time="2026-12-31T09:55:27Z" level=warning msg="failed check for fsverity support" '
                    'error="enable fsverity failed: operation not supported" path=/cache/buildkit/abc'
                ),
                "time": "2026-12-31T17:55:27+08:00",
            },
            {
                "message": "#2 [internal] load metadata for registry.cn-hangzhou.aliyuncs.com/goodrain/nginx:alpine",
                "time": "2026-12-31T17:55:27+08:00",
            },
            {"message": "#2 DONE 0.6s", "time": "2026-12-31T17:55:27+08:00"},
            {
                "message": "#4 [1/2] FROM registry.cn-hangzhou.aliyuncs.com/goodrain/nginx:alpine@sha256:abc",
                "time": "2026-12-31T17:55:27+08:00",
            },
            {"message": "#4 DONE 1.0s", "time": "2026-12-31T17:55:28+08:00"},
            {"message": '#5 [2/2] RUN echo "intentional exit 137" && exit 137', "time": "2026-12-31T17:55:28+08:00"},
            {"message": "#5 0.101 intentional exit 137", "time": "2026-12-31T17:55:28+08:00"},
            {
                "message": '#5 ERROR: process "/bin/sh -c exit 137" did not complete successfully: exit code: 137',
                "time": "2026-12-31T17:55:28+08:00",
            },
        ]
        stage_137, _, diag_137 = diagnose_failed_build_logs(exit_137_logs)
        self.assertEqual(stage_137, "compile")
        self.assertEqual(diag_137["kind"], "unknown")
        self.assertNotIn("fsverity", str(diag_137["evidence"]))

        real_pull_fail_logs = [
            {"message": "Start parse Dockerfile", "time": "2026-12-31T17:55:15+08:00"},
            {
                "message": (
                    'time="2026-12-31T09:55:27Z" level=warning msg="failed check for fsverity support" '
                    'error="enable fsverity failed: operation not supported" path=/cache/buildkit/abc'
                ),
                "time": "2026-12-31T17:55:27+08:00",
            },
            {
                "message": "#2 [internal] load metadata for docker.io/private/missing:no-such-tag",
                "time": "2026-12-31T17:55:27+08:00",
            },
            {
                "message": "#2 ERROR: docker.io/private/missing:no-such-tag: not found (manifest unknown)",
                "time": "2026-12-31T17:55:28+08:00",
            },
        ]
        stage_pull, _, diag_pull = diagnose_failed_build_logs(real_pull_fail_logs)
        self.assertEqual(stage_pull, "pull_image")
        self.assertEqual(diag_pull["kind"], "source_image_pull_failed")
        self.assertNotIn("fsverity", str(diag_pull["evidence"]))

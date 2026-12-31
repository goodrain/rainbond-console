import collections
import collections.abc
import os
import sys
from types import ModuleType, SimpleNamespace
from unittest import TestCase
from unittest import mock

import yaml

for attr in ("Mapping", "MutableMapping", "Sequence", "Iterable", "Iterator"):
    if not hasattr(collections, attr):
        setattr(collections, attr, getattr(collections.abc, attr))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "goodrain_web.settings")

sys.modules.setdefault("MySQLdb", ModuleType("MySQLdb"))

import django  # noqa: E402

django.setup()

from console.services.app_check_service import AppCheckService  # noqa: E402


class AppCheckK8sAttributeTests(TestCase):

    def setUp(self):
        self.tenant = SimpleNamespace(tenant_id="tenant-a")
        self.service = SimpleNamespace(service_id="service-a")

    # capability_id: console.app-check.cmd-args-yaml
    def test_save_k8s_command_persists_cmd_as_yaml_sequence(self):
        service = AppCheckService()
        existing = mock.Mock()
        existing.exists.return_value = False

        with mock.patch("console.services.app_check_service.k8s_attribute_repo.get_by_component_id_name",
                        return_value=existing), \
                mock.patch("console.services.app_check_service.k8s_attribute_repo.create") as repo_create:
            service._AppCheckService__save_k8s_command(self.tenant, self.service, ["/entrypoint.sh"])

        repo_create.assert_called_once_with(
            tenant_id="tenant-a",
            component_id="service-a",
            name="cmd",
            save_type="yaml",
            attribute_value=yaml.safe_dump(["/entrypoint.sh"], default_flow_style=False, allow_unicode=True),
        )

    def test_save_k8s_attribute_persists_args_as_yaml_sequence(self):
        service = AppCheckService()
        existing = mock.Mock()
        existing.exists.return_value = False
        args = ["/bin/sh", "-c", "echo hello world"]

        with mock.patch("console.services.app_check_service.k8s_attribute_repo.get_by_component_id_name",
                        return_value=existing), \
                mock.patch("console.services.app_check_service.k8s_attribute_repo.create") as repo_create:
            service._AppCheckService__save_k8s_attribute(self.tenant, self.service, "args", args, save_type="yaml")

        repo_create.assert_called_once_with(
            tenant_id="tenant-a",
            component_id="service-a",
            name="args",
            save_type="yaml",
            attribute_value=yaml.safe_dump(args, default_flow_style=False, allow_unicode=True),
        )

    def test_save_k8s_attribute_converts_compose_args_items_to_strings(self):
        service = AppCheckService()
        existing = mock.Mock()
        existing.exists.return_value = False

        with mock.patch("console.services.app_check_service.k8s_attribute_repo.get_by_component_id_name",
                        return_value=existing), \
                mock.patch("console.services.app_check_service.k8s_attribute_repo.create") as repo_create:
            service._AppCheckService__save_k8s_attribute(
                self.tenant,
                self.service,
                "args",
                ["sleep", 10],
                save_type="yaml"
            )

        attribute_value = repo_create.call_args.kwargs["attribute_value"]
        self.assertEqual(yaml.safe_load(attribute_value), ["sleep", "10"])


    def test_save_service_info_docker_run_uses_k8s_attributes_without_legacy_cmd(self):
        service_helper = AppCheckService()
        service = SimpleNamespace(
            service_id="service-run",
            service_cname="qa-run",
            service_source="docker_run",
            language="",
            build_strategy="",
            min_memory=512,
            min_cpu=0,
            extend_method="stateless_multiple",
            cmd="stale-legacy-cmd",
            image="",
            version="",
        )
        check_info = {
            "image": {"name": "registry.example.com/nginx", "tag": "alpine"},
            "command": ["/bin/sh"],
            "args": ["-c", "echo QA-RUN-START-OK && nginx -g 'daemon off;'"],
            "working_dir": "/srv/app",
            "ports": [],
            "envs": [],
            "volumes": [],
            "os": "linux",
        }
        existing = mock.Mock()
        existing.exists.return_value = False

        with mock.patch("console.services.app_check_service.k8s_attribute_repo.get_by_component_id_name",
                        return_value=existing), \
                mock.patch("console.services.app_check_service.k8s_attribute_repo.create") as repo_create, \
                mock.patch("console.services.app_check_service.source_build_state_service.build_snapshot", return_value={}), \
                mock.patch("console.services.app_check_service.source_build_state_service.save_detected_defaults"), \
                mock.patch.object(service_helper, "_AppCheckService__save_compile_env"), \
                mock.patch.object(service_helper, "_AppCheckService__save_env"), \
                mock.patch.object(service_helper, "sync_cnb_build_envs"), \
                mock.patch.object(service_helper, "_AppCheckService__save_port"), \
                mock.patch.object(service_helper, "_AppCheckService__save_volume"):
            service_helper.save_service_info(self.tenant, service, check_info)

        self.assertEqual(service.cmd, "")
        created_by_name = {call.kwargs["name"]: call.kwargs for call in repo_create.call_args_list}
        self.assertEqual(set(created_by_name.keys()), {"args", "cmd", "workingDir"})
        self.assertEqual(yaml.safe_load(created_by_name["cmd"]["attribute_value"]), ["/bin/sh"])
        self.assertEqual(
            yaml.safe_load(created_by_name["args"]["attribute_value"]),
            ["-c", "echo QA-RUN-START-OK && nginx -g 'daemon off;'"],
        )
        self.assertEqual(created_by_name["workingDir"]["attribute_value"], "/srv/app")

    def test_save_service_info_docker_run_recheck_clears_stale_k8s_command_attributes(self):
        service_helper = AppCheckService()
        service = SimpleNamespace(
            service_id="service-run",
            service_cname="qa-run",
            service_source="docker_run",
            language="",
            build_strategy="",
            min_memory=512,
            min_cpu=0,
            extend_method="stateless_multiple",
            cmd="stale",
            image="",
            version="",
        )
        existing = mock.Mock()
        existing.exists.return_value = True

        with mock.patch("console.services.app_check_service.k8s_attribute_repo.get_by_component_id_name",
                        return_value=existing), \
                mock.patch("console.services.app_check_service.k8s_attribute_repo.delete") as repo_delete, \
                mock.patch("console.services.app_check_service.source_build_state_service.build_snapshot", return_value={}), \
                mock.patch("console.services.app_check_service.source_build_state_service.save_detected_defaults"), \
                mock.patch.object(service_helper, "_AppCheckService__save_compile_env"), \
                mock.patch.object(service_helper, "_AppCheckService__save_env"), \
                mock.patch.object(service_helper, "sync_cnb_build_envs"), \
                mock.patch.object(service_helper, "_AppCheckService__save_port"), \
                mock.patch.object(service_helper, "_AppCheckService__save_volume"):
            service_helper.save_service_info(self.tenant, service, {"ports": [], "envs": [], "volumes": []})

        self.assertEqual(service.cmd, "")
        deleted = [call.args for call in repo_delete.call_args_list]
        self.assertEqual(deleted, [("service-run", "args"), ("service-run", "cmd"), ("service-run", "workingDir")])

    def test_wrap_check_info_displays_parsed_command_args_and_working_dir_without_service_cmd(self):
        service_helper = AppCheckService()
        service = SimpleNamespace(
            service_source="docker_run",
            image="nginx:alpine",
            cmd="",
        )
        attrs = service_helper.wrap_check_info(service, {
            "ports": [],
            "volumes": [],
            "language": "",
            "command": ["/bin/sh"],
            "args": ["-c", "echo QA-RUN-START-OK"],
            "working_dir": "/srv/app",
        })
        by_key = {item["key"]: item["value"] for item in attrs}
        self.assertEqual(by_key["镜像名称"], "nginx:alpine")
        self.assertEqual(by_key["镜像入口命令"], "/bin/sh")
        self.assertEqual(by_key["镜像启动命令"], "-c 'echo QA-RUN-START-OK'")
        self.assertEqual(by_key["工作目录"], "/srv/app")

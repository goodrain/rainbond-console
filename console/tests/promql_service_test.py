# -*- coding: utf-8 -*-
import os
import sys
from types import ModuleType
from unittest import TestCase, mock

import django

sys.modules.setdefault("MySQLdb", ModuleType("MySQLdb"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "goodrain_web.settings")
django.setup()

from console.services.app_config.promql_service import PromQLService  # noqa: E402


class PromQLServiceParserSelectionTests(TestCase):
    def test_linux_arm64_host_uses_arm64_binary_even_for_amd64_component(self):
        with mock.patch("console.services.app_config.promql_service.platform.system", return_value="Linux"), \
                mock.patch("console.services.app_config.promql_service.platform.machine", return_value="aarch64"), \
                mock.patch("console.services.app_config.promql_service.subprocess.Popen") as popen:
            popen.return_value.communicate.return_value = (b'up{service_id="svc-1"}', b"")
            result = PromQLService.add_or_update_label("svc-1", "up", component_arch="amd64")

        self.assertEqual('up{service_id="svc-1"}', result)
        cmd = popen.call_args.args[0]
        self.assertTrue(cmd[0].endswith("/bin/linux/promql-parser-arm64"))

    def test_linux_x86_host_uses_x86_binary_even_for_arm64_component(self):
        with mock.patch("console.services.app_config.promql_service.platform.system", return_value="Linux"), \
                mock.patch("console.services.app_config.promql_service.platform.machine", return_value="x86_64"), \
                mock.patch("console.services.app_config.promql_service.subprocess.Popen") as popen:
            popen.return_value.communicate.return_value = (b'up{service_id="svc-1"}', b"")
            result = PromQLService.add_or_update_label("svc-1", "up", component_arch="arm64")

        self.assertEqual('up{service_id="svc-1"}', result)
        cmd = popen.call_args.args[0]
        self.assertTrue(cmd[0].endswith("/bin/linux/promql-parser"))

    def test_darwin_host_uses_darwin_binary(self):
        with mock.patch("console.services.app_config.promql_service.platform.system", return_value="Darwin"), \
                mock.patch("console.services.app_config.promql_service.platform.machine", return_value="arm64"):
            path = PromQLService._resolve_promql_parser_path()

        self.assertTrue(path.endswith("/bin/darwin/promql-parser"))

    def test_env_override_wins(self):
        with mock.patch("console.services.app_config.promql_service.os.getenv", return_value="/custom/promql-parser"), \
                mock.patch("console.services.app_config.promql_service.subprocess.Popen") as popen:
            popen.return_value.communicate.return_value = (b'up{service_id="svc-1"}', b"")
            PromQLService.add_or_update_label("svc-1", "up", component_arch="arm64")

        self.assertEqual("/custom/promql-parser", popen.call_args.args[0][0])

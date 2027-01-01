# -*- coding: utf-8 -*-
import collections
import os
import sys
from contextlib import nullcontext
from types import ModuleType, SimpleNamespace
from unittest import TestCase, mock

for attr in ("Mapping", "MutableMapping", "Sequence", "Iterable", "Iterator"):
    if not hasattr(collections, attr):
        setattr(collections, attr, getattr(collections.abc, attr))

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "src", "openapi-client")))
sys.modules.setdefault("MySQLdb", ModuleType("MySQLdb"))
if "openapi_client" not in sys.modules:
    openapi_client_module = ModuleType("openapi_client")
    configuration_module = ModuleType("openapi_client.configuration")
    rest_module = ModuleType("openapi_client.rest")

    class _DummyConfiguration(object):
        def __init__(self):
            self.client_side_validation = False
            self.host = ""
            self.api_key = {}

    class _DummyApiException(Exception):
        status = 500
        body = ""

    openapi_client_module.ApiClient = object
    openapi_client_module.MarketOpenapiApi = object
    configuration_module.Configuration = _DummyConfiguration
    rest_module.ApiException = _DummyApiException
    sys.modules["openapi_client"] = openapi_client_module
    sys.modules["openapi_client.configuration"] = configuration_module
    sys.modules["openapi_client.rest"] = rest_module

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "goodrain_web.settings")

import django  # noqa: E402

django.setup()

from django.db import OperationalError  # noqa: E402
from rest_framework import exceptions  # noqa: E402
from console.exception.main import NoPermissionsError  # noqa: E402
from console.services.delivery_templates import DeliveryService  # noqa: E402
from console.utils import perms_route_config as perms  # noqa: E402
from console.views.base import JWTAuthApiView, custom_exception_handler  # noqa: E402
from console.views.delivery_templates import DeliveryAPI  # noqa: E402


class BuildSourcePermissionTests(TestCase):
    def test_buildsource_and_image_routes_enforce_read_vs_write_permissions(self):
        from console import urls as console_urls

        matched = {}
        for pattern in console_urls.urlpatterns:
            raw = str(pattern.pattern)
            if "serviceAlias" in raw and (raw.endswith("/buildsource$") or raw.endswith("/image")):
                matched[raw] = pattern.default_args

        self.assertEqual(len(matched), 2)
        for route_args in matched.values():
            self.assertEqual(route_args, perms.APP_OVERVIEW_BUILD_SOURCE)

        view = JWTAuthApiView()
        view.user_perms = [300002]  # readonly observer
        view.check_perms(SimpleNamespace(META={"REQUEST_METHOD": "GET"}), **perms.APP_OVERVIEW_BUILD_SOURCE)
        with self.assertRaises(NoPermissionsError):
            view.check_perms(SimpleNamespace(META={"REQUEST_METHOD": "PUT"}), **perms.APP_OVERVIEW_BUILD_SOURCE)

        view.user_perms = [300002, 300021]  # developer/maintainer
        view.check_perms(SimpleNamespace(META={"REQUEST_METHOD": "PUT"}), **perms.APP_OVERVIEW_BUILD_SOURCE)


class ExceptionSanitizationAndDeliveryLockTests(TestCase):
    def test_permission_denied_does_not_leak_traceback_and_uses_chinese_msg(self):
        exc = exceptions.PermissionDenied("enterprise administrator access required")
        resp = custom_exception_handler(exc, {})
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(resp.data["msg_show"], "仅平台管理员可执行该操作")
        self.assertNotIn("error_trace", resp.data)

    def test_unhandled_500_does_not_leak_traceback_in_msg_show(self):
        resp = custom_exception_handler(RuntimeError("sensitive db lock timeout"), {})
        self.assertEqual(resp.status_code, 500)
        self.assertEqual(resp.data["msg_show"], "服务器内部错误，请稍后重试")
        self.assertNotIn("Traceback", resp.data["msg_show"])
        self.assertNotIn("error_trace", resp.data)

    def test_delivery_api_handles_operational_error_cleanly(self):
        api = DeliveryAPI()
        resp = api.handle_exception(OperationalError(1205, "Lock wait timeout exceeded"))
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.data["msg_show"], "当前存在并发交付任务，请稍后重试")
        self.assertNotIn("1205", resp.data["msg_show"])

    def test_delivery_advance_locks_only_task_row_without_select_related_join(self):
        models = mock.Mock()
        models.DeliveryTask.objects.filter.return_value.exists.return_value = False
        models.DeliveryTask.objects.filter.return_value.first.return_value = SimpleNamespace(kind="delivery", version_id=None)
        task = SimpleNamespace(id="t1", kind="delivery", status="succeeded")
        models.DeliveryTask.objects.select_for_update.return_value.get.return_value = task

        service = DeliveryService(models=models, gateway=mock.Mock())
        with mock.patch("console.services.delivery_templates.transaction.atomic", return_value=nullcontext()):
            service.advance("t1")

        models.DeliveryTask.objects.select_for_update.return_value.get.assert_called_once_with(id="t1")
        models.DeliveryTask.objects.select_for_update.return_value.select_related.assert_not_called()

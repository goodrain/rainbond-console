# -*- coding: utf-8 -*-
import json
import os
import sys
from types import ModuleType, SimpleNamespace
from unittest import mock

import django
from django.test import RequestFactory, SimpleTestCase

sys.modules.setdefault("MySQLdb", ModuleType("MySQLdb"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "goodrain_web.settings")
django.setup()

from console.repositories.app import AppMarketRepository  # noqa: E402
from console.views.app_server_proxy import AppServerProxyView  # noqa: E402
from console.views.logos import ConfigRUDView  # noqa: E402


class AppServerProxyOfflineTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def test_blocks_proxy_when_disable_cloud_market_enabled(self):
        request = self.factory.get("/app-server/marketui/recommendedApps")
        with mock.patch.dict(os.environ, {"DISABLE_CLOUD_MARKET": "true", "DISABLE_DEFAULT_APP_MARKET": ""}, clear=False), \
                mock.patch("console.views.app_server_proxy.requests.request") as req:
            response = AppServerProxyView.as_view()(request)

        req.assert_not_called()
        self.assertEqual(403, response.status_code)
        body = json.loads(response.content.decode("utf-8"))
        self.assertEqual(403, body["code"])

    def test_blocks_proxy_when_disable_default_app_market_enabled(self):
        request = self.factory.get("/app-server/marketui/test/classifications")
        with mock.patch.dict(os.environ, {"DISABLE_DEFAULT_APP_MARKET": "true", "DISABLE_CLOUD_MARKET": ""}, clear=False), \
                mock.patch("console.views.app_server_proxy.requests.request") as req:
            response = AppServerProxyView.as_view()(request)

        req.assert_not_called()
        self.assertEqual(403, response.status_code)


class ConfigCloudMarketFlagTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def test_config_info_exposes_disable_cloud_market_and_overrides_cloud_market(self):
        request = self.factory.get("/console/config/info")
        request.user = SimpleNamespace(is_authenticated=False)
        base_config = {
            "enterprise_id": "eid-1",
            "shadow": {"enable": True, "value": "true"},
            "cloud_market": {"enable": True, "value": None},
        }
        with mock.patch.dict(os.environ, {"DISABLE_CLOUD_MARKET": "true", "DISABLE_DEFAULT_APP_MARKET": ""}, clear=False), \
                mock.patch("console.views.logos.perms_repo.initialize_permission_settings"), \
                mock.patch("console.services.config_service.PlatformConfigService.initialization_or_get_config",
                           new_callable=mock.PropertyMock, return_value=dict(base_config)), \
                mock.patch("console.views.logos.login_security_config_service.get_config", return_value={}), \
                mock.patch("console.views.logos.apply_login_security_to_platform_config", side_effect=lambda d, _c: d), \
                mock.patch("console.views.logos.platform_first_app_service.is_deployed", return_value=False):
            response = ConfigRUDView().get(request)

        self.assertEqual(200, response.status_code)
        bean = response.data["data"]["bean"]
        self.assertTrue(bean["disable_cloud_market"])
        self.assertEqual({"enable": False, "value": None}, bean["cloud_market"])

    def test_create_default_app_market_respects_disable_cloud_market_and_false_string(self):
        repo = AppMarketRepository()
        markets_all = mock.Mock()
        markets_all.filter.return_value = []

        with mock.patch.dict(os.environ, {"DISABLE_CLOUD_MARKET": "true", "DISABLE_DEFAULT_APP_MARKET": ""}, clear=False), \
                mock.patch("console.repositories.app.AppMarket.objects.create") as create:
            repo.create_default_app_market_if_not_exists(markets_all, "eid-1")
        create.assert_not_called()

        with mock.patch.dict(os.environ, {"DISABLE_CLOUD_MARKET": "false", "DISABLE_DEFAULT_APP_MARKET": "false"}, clear=False), \
                mock.patch("console.repositories.app.AppMarket.objects.create") as create:
            repo.create_default_app_market_if_not_exists(markets_all, "eid-1")
        create.assert_called_once()

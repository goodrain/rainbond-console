import copy
import importlib
import os
from types import SimpleNamespace
from unittest import TestCase, mock

# Reuse the repository's isolated Django/API-client bootstrap.
from console.tests import platform_plugin_service_test  # noqa: F401
from console.exception.main import ServiceHandleException
from console.services import platform_plugin_compatibility as guard
from console.services.share_services import ShareService
from console.services.market_app.app_upgrade import AppUpgrade
from console.services.market_app_preflight_service import MarketInstallPreflightService
from console.services.platform_plugin_service import platform_plugin_service

plugin_module = importlib.import_module('console.services.platform_plugin_service')
upgrade_module = importlib.import_module('console.services.market_app.app_upgrade')
TEMPLATE = {'platform_plugin': {'is_platform_plugin': True, 'plugin_id': 'rainbond-test', 'min_rainbond_version': '6.11.0'}}


class PlatformPluginVersionGuardTests(TestCase):
    def test_template_publication_roundtrip_preserves_requirement(self):
        import json
        from console.services.delivery_manifest import prepare, DeliveryError
        source = {
            'apps': [{
                'service_id': 'web',
                'service_key': 'web',
                'service_share_uuid': 'web+web',
                'service_cname': 'Web',
                'extend_method': 'stateless_multiple',
                'extend_method_map': {
                    'init_memory': 128,
                    'container_cpu': 100,
                    'min_node': 1,
                    'max_node': 1,
                    'step_node': 1
                }
            }]
        }
        payload = {
            'template_name': 'Plugin',
            'version': '2.0.0',
            'service_ids': ['web'],
            'is_platform_plugin': True,
            'plugin': {
                'plugin_id': 'rainbond-test',
                'plugin_name': 'Test',
                'plugin_type': 'JSInject',
                'entry_path': '/static/main.js',
                'min_rainbond_version': 'v6.11.0'
            }
        }
        exported = json.loads(json.dumps(prepare(source, payload, 'template')))
        self.assertEqual(exported['platform_plugin']['min_rainbond_version'], '6.11.0')
        payload['plugin']['min_rainbond_version'] = 'latest'
        with self.assertRaises(DeliveryError):
            prepare(source, payload, 'template')

    def test_install_http_endpoint_blocks_before_team_or_application_creation(self):
        import json
        from rest_framework.test import APIRequestFactory
        from console.views.platform_plugin import PlatformPluginInstallView
        sku = {'plugin_id': 'rainbond-test', 'app_key': 'app', 'app_level': 'free', 'latest_version': '2.0.0'}
        version = SimpleNamespace(app_template=json.dumps(TEMPLATE), update_time=None, arch='amd64')
        region = mock.patch.object(plugin_module.region_repo,
                                   'get_enterprise_region_by_region_name',
                                   return_value=SimpleNamespace(region_name='region'))
        template = mock.patch.object(plugin_module.app_market_service,
                                     'cloud_app_model_to_db_model',
                                     return_value=(None, version))
        with mock.patch.object(PlatformPluginInstallView, 'initial', lambda view, *a, **kw: setattr(view, 'user', None)), \
                mock.patch.object(platform_plugin_service, '_get_license_bean', return_value={}), \
                mock.patch.object(platform_plugin_service, '_get_region_arches', return_value={'amd64'}), \
                mock.patch.object(platform_plugin_service, '_get_market_platform_plugins', return_value=(None, [sku])), \
                region, template, \
                mock.patch.object(platform_plugin_service, '_ensure_plugin_team') as teams, \
                mock.patch.object(platform_plugin_service, '_ensure_plugin_app') as apps, \
                mock.patch.object(guard, 'platform_versions', return_value=('6.10.0', '6.10.0')):
            request = APIRequestFactory().post('/install', {}, format='json')
            response = PlatformPluginInstallView.as_view()(request,
                                                           enterprise_id='enterprise',
                                                           region_name='region',
                                                           plugin_id='rainbond-test')
        self.assertEqual(response.status_code, 412)
        teams.assert_not_called()
        apps.assert_not_called()

    def test_publication_preserves_and_normalizes_requirement(self):
        published = ShareService._build_platform_plugin_config({
            'is_platform_plugin': True,
            'plugin_id': 'rainbond-test',
            'min_rainbond_version': ' v6.11.0 '
        })
        self.assertEqual(published['min_rainbond_version'], '6.11.0')

    def test_publication_rejects_invalid_requirement(self):
        with self.assertRaises(ServiceHandleException):
            ShareService._build_platform_plugin_config({'is_platform_plugin': True, 'min_rainbond_version': 'latest'})

    def test_common_install_and_upgrade_constructor_blocks_before_side_effects(self):
        response = ({'status': 200}, {'raw': '6.11.0'})
        with mock.patch.dict(os.environ, {'RELEASE_DESC': '6.10.0'}), \
                mock.patch.object(guard.region_api, 'get_enterprise_api_version_v2', return_value=response), \
                mock.patch.object(upgrade_module, 'ComponentGroup') as groups, \
                mock.patch.object(upgrade_module, 'OriginalApp') as original:
            with self.assertRaises(ServiceHandleException) as rejected:
                AppUpgrade('enterprise', SimpleNamespace(tenant_id='team'), SimpleNamespace(region_name='region'), None, None,
                           '2.0.0', None, TEMPLATE, False, '')
            self.assertEqual(rejected.exception.status_code, 412)
            groups.assert_not_called()
            original.assert_not_called()

    def test_legacy_template_does_not_require_region_version_lookup(self):
        with mock.patch.object(guard, 'platform_versions') as lookup:
            self.assertTrue(guard.ensure_compatible({'apps': []}, 'enterprise', 'region')['compatible'])
            lookup.assert_not_called()

    def test_region_lookup_failure_blocks_constrained_template(self):
        with mock.patch.dict(os.environ, {'RELEASE_DESC': '6.11.0'}), \
                mock.patch.object(guard.region_api, 'get_enterprise_api_version_v2', side_effect=TimeoutError):
            with self.assertRaises(ServiceHandleException) as rejected:
                guard.ensure_compatible(TEMPLATE, 'enterprise', 'region')
            self.assertEqual(rejected.exception.bean['platform_compatibility']['reason'], 'platform_version_unknown')

    def test_resource_warning_mode_cannot_bypass_version_requirement(self):
        service = MarketInstallPreflightService()
        with mock.patch.object(service, '_check_resource_capacity', return_value={'status': 'pass'}), \
                mock.patch.object(service, '_check_architecture', return_value={'status': 'pass'}), \
                mock.patch.object(guard, 'platform_versions', return_value=('6.10.0', '6.10.0')):
            result = service.run(SimpleNamespace(enterprise_id='enterprise'),
                                 SimpleNamespace(region_name='region'),
                                 TEMPLATE,
                                 mode='warn',
                                 check_images=False)
        self.assertTrue(result['should_block'])
        self.assertEqual(result['checks'][0]['name'], 'platform_version')

    def test_plugin_catalog_exposes_blocked_install_and_upgrade(self):
        sku = {
            'plugin_id': 'rainbond-test',
            'app_key': 'app',
            'appLevel': 'free',
            'latest_version': '2.0.0',
            'min_rainbond_version': '6.11.0'
        }
        installations = mock.patch.object(plugin_module.tenant_service_group_repo,
                                          'get_latest_groups_by_app_ids',
                                          return_value={})
        with mock.patch.object(platform_plugin_service, '_get_license_bean', return_value={}), \
                mock.patch.object(platform_plugin_service, '_get_installed_plugins', return_value={}) as installed, \
                mock.patch.object(platform_plugin_service, '_get_region_app_id_map', return_value={}) as mappings, \
                mock.patch.object(platform_plugin_service, '_get_region_arches', return_value={'amd64'}), \
                mock.patch.object(platform_plugin_service, '_get_market_platform_plugins_cached', return_value=(None, [sku])), \
                installations as groups, \
                mock.patch.object(guard, 'platform_versions', return_value=('6.10.0', '6.10.0')):
            plugin = platform_plugin_service.list_platform_plugins('enterprise', 'region')[0]
            installed.return_value = {'rainbond-test': {'region_app_id': 'installed', 'status': 'RUNNING'}}
            mappings.return_value = {'installed': 42}
            groups.return_value = {42: SimpleNamespace(group_key='app', group_version='1.0.0')}
            upgrade = platform_plugin_service.list_platform_plugins('enterprise', 'region')[0]
        self.assertFalse(plugin['can_install'])
        self.assertFalse(plugin['can_upgrade'])
        self.assertEqual(plugin['platform_compatibility']['min_rainbond_version'], '6.11.0')
        self.assertTrue(upgrade['upgradeable'])
        self.assertFalse(upgrade['can_upgrade'])
        self.assertFalse(upgrade['can_install'])
        self.assertEqual(upgrade['status'], 'RUNNING')

    def test_delivery_test_install_cannot_drop_requirement_before_validation(self):
        from console.services.delivery_gateway import DeliveryGateway
        from www.models.main import Tenants, Users
        from console.models.main import RegionConfig, EnterpriseUserPerm
        gateway = DeliveryGateway()
        template = copy.deepcopy(TEMPLATE)
        task = SimpleNamespace(kind='test',
                               actor_id=1,
                               template=SimpleNamespace(enterprise_id='enterprise'),
                               payload={'target': {
                                   'team_name': 'team',
                                   'region_name': 'region'
                               }})
        tenant = SimpleNamespace(enterprise_id='enterprise')
        with mock.patch.object(gateway, 'installation_manifest', return_value=(template, '')), \
                mock.patch.object(Tenants.objects, 'get', return_value=tenant), \
                mock.patch.object(RegionConfig.objects, 'get', return_value=SimpleNamespace(region_name='region')), \
                mock.patch.object(Users.objects, 'get', return_value=SimpleNamespace(user_id=1)), \
                mock.patch.object(EnterpriseUserPerm.objects, 'filter') as permissions, \
                mock.patch.object(guard, 'platform_versions', return_value=('6.10.0', '6.10.0')):
            permissions.return_value.exists.return_value = True
            with self.assertRaises(ServiceHandleException):
                gateway.install(task)
        self.assertIn('platform_plugin', template)

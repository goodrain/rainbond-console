import json
import unittest
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch


class RegionEnvironmentError(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.body = {'msg': message}


class ManagedCleanupInstallationTests(unittest.TestCase):
    def _prepare_with_region_drift(self, update_error=None, create_error=None):
        from console.services.cleanup_managed_installation import prepare_managed_installation

        api = Mock(CallApiError=RegionEnvironmentError)
        api.prepare_cleanup_installation.return_value = (200, {'bean': {
            'protocol': 1, 'phase': 'prepared',
            'scope': {'enterprise': 'enterprise', 'region': 'region', 'namespace': 'target',
                      'consoleUrl': 'https://console.example'},
            'serviceAccount': 'rainbond-enterprise-base', 'stateClaim': 'state'}})
        api.prepare_cleanup_registry_view.return_value = (200, {'bean': {
            'protocol': 1, 'mount': {'claim': 'registry', 'subPath': 'docker/registry/v2'},
            'authSecret': 'registry-auth', 'binding': {'storage_id': 'storage', 'generation': 'generation'},
            'url': 'http://registry.test:5000', 'aliases': ['registry.test']}})
        existing = SimpleNamespace(ID=1, attr_value='region', scope='inner', container_port=0)
        region_env = {}
        env = Mock()
        env.get_env_by_attr_name.side_effect = lambda tenant, backend, name: existing if name == 'REGION_NAME' else None

        def update(tenant, backend, env_id, name, value, operator):
            if update_error:
                raise RegionEnvironmentError(update_error)
            if name not in region_env:
                raise RegionEnvironmentError('update env error, record not found')
            region_env[name] = value
            return 200, '', existing

        def create(region, tenant_name, alias, body):
            if create_error == 'record already exist':
                # Another installer restored this row between the failed update and create.
                region_env[body['env_name']] = body['env_value']
            if create_error:
                raise RegionEnvironmentError(create_error)
            region_env[body['env_name']] = body['env_value']

        def add(**kwargs):
            region_env[kwargs['attr_name']] = kwargs['attr_value']
            return 200, '', None

        env.update_env_by_env_id.side_effect = update
        env.add_service_env_var.side_effect = add
        api.add_service_env.side_effect = create
        attrs = Mock()
        attrs.get_by_component_ids_and_name.return_value = []
        modules = {}
        for name, values in {
                'www.apiclient.regionapi': {'RegionInvokeApi': lambda: api},
                'console.services.app_config': {'env_var_service': env},
                'console.services.k8s_attribute': {'k8s_attribute_service': attrs},
        }.items():
            module = ModuleType(name)
            module.__dict__.update(values)
            modules[name] = module
        tenant = SimpleNamespace(tenant_name='team', enterprise_id='enterprise', namespace='target')
        backend = SimpleNamespace(service_id='backend', service_alias='component')
        with patch.dict('sys.modules', modules):
            try:
                prepare_managed_installation(tenant, SimpleNamespace(region_name='region'), backend,
                                             'rainbond-enterprise-base', 'app', 'https://console.example')
            except RegionEnvironmentError:
                self.assertFalse(attrs.create_k8s_attribute.called)
                raise
        return region_env, api, env

    def test_retry_restores_missing_region_env_even_when_console_value_matches(self):
        region_env, api, env = self._prepare_with_region_drift()
        self.assertEqual(region_env['REGION_NAME'], 'region')
        self.assertEqual(region_env['CLEANUP_SOURCE_ENTERPRISE_ID'], 'enterprise')
        self.assertEqual(api.add_service_env.call_count, 1)
        self.assertEqual(env.update_env_by_env_id.call_count, 2)

    def test_retry_accepts_concurrent_creation_of_the_missing_region_env(self):
        region_env, _, _ = self._prepare_with_region_drift(create_error='record already exist')
        self.assertEqual(region_env['REGION_NAME'], 'region')

    def test_retry_does_not_hide_other_region_failures(self):
        for update_error, create_error in [('permission denied', None), (None, 'permission denied')]:
            with self.subTest(update_error=update_error, create_error=create_error):
                with self.assertRaisesRegex(RegionEnvironmentError, 'permission denied'):
                    self._prepare_with_region_drift(update_error=update_error, create_error=create_error)

    def test_old_base_versions_are_not_silently_enabled_by_a_platform_upgrade(self):
        from console.services.cleanup_installation import requires_managed_cleanup
        template = {'platform_plugin': {'plugin_id': 'rainbond-enterprise-base', 'bundled_disk_cleanup': True}}
        self.assertFalse(requires_managed_cleanup(template))
        template['platform_plugin']['cleanup_installation_protocol'] = 1
        self.assertTrue(requires_managed_cleanup(template))
        template['platform_plugin']['plugin_id'] = 'other-plugin'
        self.assertFalse(requires_managed_cleanup(template))

    def test_predeployment_initialization_uses_target_scope_and_installs_required_references(self):
        from console.services.cleanup_managed_installation import prepare_managed_installation
        api = Mock()
        api.prepare_cleanup_installation.return_value = (200, {
            'bean': {
                'protocol': 1,
                'phase': 'prepared',
                'scope': {
                    'enterprise': 'enterprise',
                    'region': 'region',
                    'namespace': 'target',
                    'consoleUrl': 'https://console.example'
                },
                'serviceAccount': 'rainbond-enterprise-base',
                'stateClaim': 'enterprise-base-disk-state'
            }
        })
        api.prepare_cleanup_registry_view.return_value = (200, {
            'bean': {
                'protocol': 1,
                'mount': {
                    'claim': 'rainbond-disk-registry-target',
                    'subPath': 'registry/docker/registry/v2',
                    'nodeSelector': {
                        'kubernetes.io/hostname': 'target-node'
                    }
                },
                'authSecret': 'enterprise-base-registry-auth',
                'binding': {
                    'storage_id': 'registry-storage',
                    'generation': 'original-generation'
                },
                'url': 'http://rbd-hub.system.svc.cluster.local:5000',
                'aliases': ['registry.test']
            }
        })
        env = Mock()
        env.get_env_by_attr_name.return_value = None
        env.add_service_env_var.return_value = (200, '', None)
        attrs = Mock()
        previous = {
            'volumes': [{
                'name': 'legacy-registry',
                'persistentVolumeClaim': {
                    'claimName': 'old-registry'
                }
            }, {
                'name': 'legacy-state',
                'persistentVolumeClaim': {
                    'claimName': 'existing-journal'
                }
            }, {
                'name': 'business',
                'configMap': {
                    'name': 'business'
                }
            }],
            'volumeMounts': [{
                'name': 'legacy-registry',
                'mountPath': '/registry',
                'readOnly': True
            }, {
                'name': 'legacy-state',
                'mountPath': '/data/disk-cleanup'
            }, {
                'name': 'business',
                'mountPath': '/business'
            }]
        }
        attrs.get_by_component_ids_and_name.side_effect = lambda component, name: (
            [SimpleNamespace(attribute_value=json.dumps(previous[name]))] if name in previous else [])
        modules = {}
        for name, values in {
                'www.apiclient.regionapi': {
                    'RegionInvokeApi': lambda: api
                },
                'console.services.app_config': {
                    'env_var_service': env
                },
                'console.services.k8s_attribute': {
                    'k8s_attribute_service': attrs
                },
        }.items():
            module = ModuleType(name)
            module.__dict__.update(values)
            modules[name] = module
        tenant = SimpleNamespace(enterprise_id='enterprise', namespace='target')
        region = SimpleNamespace(region_name='region')
        backend = SimpleNamespace(service_id='backend')
        with patch.dict('sys.modules', modules):
            prepare_managed_installation(tenant, region, backend, 'rainbond-enterprise-base', 'app', 'https://console.example')
        api.prepare_cleanup_installation.assert_called_once_with('enterprise', 'region', 'rainbond-enterprise-base', 'app',
                                                                 'https://console.example')
        values = {call.kwargs['attr_name']: call.kwargs['attr_value'] for call in env.add_service_env_var.call_args_list}
        self.assertEqual(values['CLEANUP_SOURCE_ENTERPRISE_ID'], 'enterprise')
        self.assertEqual(values['REGION_NAME'], 'region')
        self.assertEqual(values['CLEANUP_CONSOLE_URL'], 'https://console.example')
        self.assertEqual(values['CLEANUP_CONSOLE_ALLOW_HTTP'], 'false')
        self.assertEqual(values['CLEANUP_MANAGED_INSTALLATION'], 'true')
        self.assertEqual(values['CLEANUP_RECORD_RETIREMENT'], 'true')
        self.assertEqual(values['CLEANUP_REGISTRY_STORAGE_ROOT'], '/registry')
        self.assertEqual(values['CLEANUP_REGISTRY_URL'], 'http://rbd-hub.system.svc.cluster.local:5000')
        calls = attrs.update_k8s_attribute.call_args_list + attrs.create_k8s_attribute.call_args_list
        updated = {call.args[3]['name']: call.args[3]['attribute_value'] for call in calls}
        self.assertTrue(attrs.create_k8s_attribute.called)
        self.assertEqual(updated['serviceAccountName'], 'rainbond-enterprise-base')
        self.assertIn('-cleanup-scan-only=false', json.loads(updated['args']))
        self.assertIn('-plugin-id=rainbond-enterprise-base', json.loads(updated['args']))
        self.assertIn('existing-journal', updated['volumes'])
        self.assertIn('/data/disk-cleanup', updated['volumeMounts'])
        volumes = {item['name']: item for item in json.loads(updated['volumes'])}
        mounts = {item['name']: item for item in json.loads(updated['volumeMounts'])}
        self.assertNotIn('legacy-registry', mounts)
        self.assertNotIn('legacy-state', volumes)
        self.assertIn('business', volumes)
        self.assertTrue(volumes['enterprise-base-disk-registry']['persistentVolumeClaim']['readOnly'])
        self.assertTrue(mounts['enterprise-base-disk-registry']['readOnly'])
        self.assertEqual(mounts['enterprise-base-disk-registry']['subPath'], 'registry/docker/registry/v2')
        self.assertEqual(json.loads(updated['nodeSelector'])['kubernetes.io/hostname'], 'target-node')

    def test_foreign_scope_in_initialization_response_is_not_applied(self):
        from console.services.cleanup_managed_installation import validate_installation_response
        tenant = SimpleNamespace(enterprise_id='enterprise', namespace='target')
        region = SimpleNamespace(region_name='region')
        with self.assertRaises(ValueError):
            validate_installation_response(
                tenant, region, {
                    'bean': {
                        'protocol': 1,
                        'phase': 'prepared',
                        'scope': {
                            'enterprise': 'foreign',
                            'region': 'region',
                            'namespace': 'target'
                        }
                    }
                })

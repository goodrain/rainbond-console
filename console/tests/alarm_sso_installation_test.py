import copy
import unittest

from console.services.alarm_sso_installation import (
    alarm_binding_environment,
    configure_alarm_host_sso,
    console_authority,
    portable_alarm_template,
    requires_alarm_host_sso,
)


class AlarmSSOInstallationTests(unittest.TestCase):
    def setUp(self):
        self.pod = {
            'metadata': {
                'name': 'console-0',
                'uid': 'console-uid',
                'namespace': 'system',
                'labels': {
                    'name': 'rbd-app-ui'
                }
            }
        }
        self.inventory = {'list': [{'name': 'rbd-app-ui', 'pods': [self.pod]}]}
        self.template = {
            'platform_plugin': {
                'plugin_id': 'rainbond-enterprise-alarm'
            },
            'annotations': {
                'rainbond.io/alarm-host-sso-protocol': '1'
            },
            'apps': [{
                'service_env_map_list': [{
                    'attr_name': 'RAINBOND_SSO_CONTEXT_URL',
                    'attr_value': 'source'
                }, {
                    'attr_name': 'BUSINESS_ENV',
                    'attr_value': 'retained'
                }],
                'service_connect_info_map_list': [{
                    'attr_name': 'RAINBOND_SSO_ENTERPRISE_ID'
                }],
            }]
        }
        self.expected = alarm_binding_environment('enterprise', 'region', 'app',
                                                  console_authority(self.inventory, 'console-0', 'console-uid'))
        self.template['apps'][0]['service_id'] = 'backend-id'
        self.template['apps'][0]['service_env_map_list'] = [{
            'attr_name': name,
            'attr_value': value
        } for name, value in self.expected.items()] + [{
            'attr_name': 'BUSINESS_ENV',
            'attr_value': 'retained'
        }]
        self.template['apps'][0]['service_connect_info_map_list'] = []

    def test_inventory_proves_this_console_before_deriving_fixed_service_origin(self):
        authority = console_authority(self.inventory, 'console-0', 'console-uid')
        result = alarm_binding_environment('enterprise', 'region', 'app', authority)
        self.assertEqual(
            result,
            dict(RAINBOND_SSO_ENABLED='true',
                 RAINBOND_SSO_PROTOCOL='1',
                 RAINBOND_SSO_CONTEXT_URL='http://rbd-app-ui.system.svc.cluster.local:7070/console/regions/region/plugins/'
                 'rainbond-enterprise-alarm/session-context',
                 RAINBOND_SSO_ENTERPRISE_ID='enterprise',
                 RAINBOND_SSO_REGION_NAME='region',
                 RAINBOND_SSO_REGION_APP_ID='app'))

    def test_other_region_console_or_missing_runtime_identity_never_gets_local_url(self):
        for name, uid in (('other', 'console-uid'), ('console-0', 'other-uid'), ('', ''), ('console-0', '')):
            with self.assertRaises(ValueError):
                console_authority(self.inventory, name, uid)
        self.pod['metadata']['deletionTimestamp'] = 'deleting'
        with self.assertRaises(ValueError):
            console_authority(self.inventory, 'console-0', 'console-uid')

    def test_ambiguous_or_malformed_metadata_cannot_be_authority(self):
        self.inventory['list'][0]['pods'].append(copy.deepcopy(self.pod))
        with self.assertRaises(ValueError):
            console_authority(self.inventory, 'console-0', 'console-uid')
        for inventory in ({}, {'list': None}, {'list': [{'name': 'rbd-app-ui', 'pods': [None]}]}):
            with self.assertRaises(ValueError):
                console_authority(inventory, 'console-0', 'console-uid')
        for namespace in ('../other', 'https://foreign', '', 'x' * 64):
            self.pod['metadata']['namespace'] = namespace
            with self.assertRaises(ValueError):
                console_authority({'list': [{'name': 'rbd-app-ui', 'pods': [self.pod]}]}, 'console-0', 'console-uid')

    def test_bindings_reject_unvalidated_or_client_selected_authority(self):
        for authority in ({}, {'namespace': 'system', 'url': 'https://foreign'}, {'namespace': 'system'}):
            with self.assertRaises(ValueError):
                alarm_binding_environment('enterprise', 'region', 'app', authority)

    def test_only_explicit_alarm_capability_is_enabled(self):
        self.assertTrue(requires_alarm_host_sso(self.template))
        self.assertFalse(requires_alarm_host_sso({'platform_plugin': {'plugin_id': 'rainbond-enterprise-alarm'}}))
        for protocol in (1, True, '2'):
            self.template['annotations']['rainbond.io/alarm-host-sso-protocol'] = protocol
            self.assertFalse(requires_alarm_host_sso(self.template))
        self.template['platform_plugin']['plugin_id'] = 'other-plugin'
        self.assertFalse(requires_alarm_host_sso(self.template))

    def test_export_retains_only_capability_and_business_environment(self):
        before = copy.deepcopy(self.template)
        result = portable_alarm_template(self.template, self.expected, 'backend-id')
        self.assertEqual(result['apps'][0]['service_env_map_list'], [{'attr_name': 'BUSINESS_ENV', 'attr_value': 'retained'}])
        self.assertEqual(result['apps'][0]['service_connect_info_map_list'], [])
        self.assertEqual(result['annotations'], before['annotations'])
        self.assertEqual(self.template, before)

    def test_export_also_strips_sso_from_embedded_environment_attributes(self):
        import json
        self.template['apps'][0]['service_env_map_list'] = []
        self.template['apps'][0]['component_k8s_attributes'] = [{
            'name':
            'env',
            'attribute_value':
            json.dumps([{
                'name': name,
                'value': value
            } for name, value in self.expected.items()] + [{
                'name': 'BUSINESS_ENV',
                'value': 'kept'
            }])
        }]
        result = portable_alarm_template(self.template, self.expected, 'backend-id')
        self.assertNotIn('source', result['apps'][0]['component_k8s_attributes'][0]['attribute_value'])
        self.assertIn('BUSINESS_ENV', result['apps'][0]['component_k8s_attributes'][0]['attribute_value'])
        other = copy.deepcopy(self.template)
        other['platform_plugin']['plugin_id'] = 'other-plugin'
        self.assertEqual(portable_alarm_template(other), other)

    def test_ordinary_share_requires_complete_six_bindings_and_source_proof(self):
        template = copy.deepcopy(self.template)
        template.pop('annotations')
        before = copy.deepcopy(template)
        result = portable_alarm_template(template, self.expected, 'backend-id')
        self.assertEqual(result['annotations'], {'rainbond.io/alarm-host-sso-protocol': '1'})
        self.assertEqual(result['apps'][0]['service_env_map_list'], [{'attr_name': 'BUSINESS_ENV', 'attr_value': 'retained'}])
        self.assertEqual(template, before)
        template['annotations'] = None
        self.assertEqual(
            portable_alarm_template(template, self.expected, 'backend-id')['annotations'],
            {'rainbond.io/alarm-host-sso-protocol': '1'})
        for enabled, protocol in (('true', ''), (True, '1'), ('true', 1), ('false', '1')):
            candidate = copy.deepcopy(template)
            values = candidate['apps'][0]['service_env_map_list']
            next(item for item in values if item['attr_name'] == 'RAINBOND_SSO_ENABLED')['attr_value'] = enabled
            next(item for item in values if item['attr_name'] == 'RAINBOND_SSO_PROTOCOL')['attr_value'] = protocol
            with self.assertRaises(ValueError):
                portable_alarm_template(candidate, self.expected, 'backend-id')

    def test_normal_configuration_uses_server_identity_and_saves_current_instance_bindings(self):
        from types import ModuleType, SimpleNamespace
        from unittest.mock import Mock, patch
        api, env, attributes = Mock(), Mock(), Mock()
        attributes.get_by_component_ids_and_name.return_value = []
        api.get_rainbond_components.return_value = ({'status': 200}, self.inventory)
        state = {}
        env.get_env_by_attr_name.side_effect = lambda tenant, backend, name: (SimpleNamespace(ID=3, attr_value=state[name])
                                                                              if name in state else None)

        def add(**kwargs):
            state[kwargs['attr_name']] = kwargs['attr_value']
            return 200, '', None

        def update(*args):
            state[args[3]] = args[4]
            return 200, '', None

        env.add_service_env_var.side_effect = add
        env.update_env_by_env_id.side_effect = update
        env.get_env_var.side_effect = lambda backend: [
            SimpleNamespace(ID=3, attr_name=name, attr_value=value) for name, value in state.items()
        ]
        tenant = SimpleNamespace(enterprise_id='enterprise')
        region = SimpleNamespace(enterprise_id='enterprise', region_name='region')
        backend = SimpleNamespace(service_id='backend-id')
        modules = {}
        for name, values in {
                'www.apiclient.regionapi': {
                    'RegionInvokeApi': lambda: api
                },
                'console.services.app_config': {
                    'env_var_service': env
                },
                'console.services.k8s_attribute': {
                    'k8s_attribute_service': attributes
                }
        }.items():
            module = ModuleType(name)
            module.__dict__.update(values)
            modules[name] = module
        with patch.dict('sys.modules', modules), patch.dict('os.environ', {
                'POD_NAME': 'console-0',
                'POD_UID': 'console-uid'
        },
                                                            clear=True):
            configure_alarm_host_sso(tenant, region, backend, 'app')
            self.assertEqual(env.add_service_env_var.call_count, 6)
            state.update({name: 'previous' for name in state})
            state['RAINBOND_SSO_ENABLED'] = 'false'
            configure_alarm_host_sso(tenant, region, backend, 'app')
            self.assertEqual(env.update_env_by_env_id.call_count, 6)
            state['RAINBOND_SSO_ENABLED'] = 'false'
            env.update_env_by_env_id.side_effect = lambda *args: (500, '', None)
            with self.assertRaises(ValueError):
                configure_alarm_host_sso(tenant, region, backend, 'app')
            env.reset_mock()
            api.get_rainbond_components.return_value = ({'status': 503}, self.inventory)
            with self.assertRaises(ValueError):
                configure_alarm_host_sso(tenant, region, backend, 'app')
            self.assertFalse(env.mock_calls)
        with patch.dict('sys.modules', modules), patch.dict('os.environ', {}, clear=True), self.assertRaises(ValueError):
            configure_alarm_host_sso(tenant, region, backend, 'app')

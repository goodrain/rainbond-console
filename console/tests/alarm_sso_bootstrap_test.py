from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from console.services.alarm_sso_bootstrap import alarm_source_bootstrap
from console.tests.alarm_session_context_test import AlarmSessionContextTests


class AlarmSourceBootstrapTests(unittest.TestCase):
    def setUp(self):
        self.fixture = AlarmSessionContextTests()
        self.fixture.setUp()
        self.args = dict(team_name='plugins-team', region_name='region', app_id=7)
        self.fixture.mapping.get_region_app.return_value = SimpleNamespace(region_app_id='region-app')
        self.fixture.registration['backend_service'] = 'n9e.plugins.svc.cluster.local:17000'
        self.backend = SimpleNamespace(service_id='backend-id',
                                       tenant_id='tenant',
                                       service_region='region',
                                       service_alias='n9e',
                                       create_status='complete')
        models = self.fixture.modules['www.models.main']
        models.TenantServicesPort = Mock()
        models.TenantServicesPort.objects.filter.return_value = [SimpleNamespace(service_id='backend-id')]
        models.TenantServiceInfo = Mock()
        models.TenantServiceInfo.objects.filter.return_value.first.return_value = self.backend
        models.ServiceGroupRelation = Mock()
        models.ServiceGroupRelation.objects.filter.return_value.exists.return_value = True
        self.fixture.api.get_rainbond_components.return_value = ({
            'status': 200
        }, {
            'list': [{
                'name':
                'rbd-app-ui',
                'pods': [{
                    'metadata': {
                        'name': 'console-0',
                        'uid': 'console-uid',
                        'namespace': 'system',
                        'labels': {
                            'name': 'rbd-app-ui'
                        }
                    }
                }]
            }]
        })
        self.state, self.writes, self.env = {}, [], Mock()
        self.env.get_env_by_attr_name.side_effect = lambda tenant, backend, name: (SimpleNamespace(ID=1,
                                                                                                   attr_value=self.state[name])
                                                                                   if name in self.state else None)

        def add(**kwargs):
            self.writes.append(kwargs['attr_name'])
            self.state[kwargs['attr_name']] = kwargs['attr_value']
            return 200, '', None

        def update(*args):
            self.writes.append(args[3])
            self.state[args[3]] = args[4]
            return 200, '', None

        self.env.get_env_var.side_effect = lambda backend: [
            SimpleNamespace(ID=index, attr_name=name, attr_value=value)
            for index, (name, value) in enumerate(self.state.items(), 1)
        ]
        self.env.add_service_env_var.side_effect = add
        self.env.update_env_by_env_id.side_effect = update
        env_module = ModuleType('console.services.app_config')
        env_module.env_var_service = self.env
        self.fixture.modules[env_module.__name__] = env_module
        self.attributes = Mock()
        self.attributes.get_by_component_ids_and_name.return_value = []
        attributes = ModuleType('console.services.k8s_attribute')
        attributes.k8s_attribute_service = self.attributes
        self.fixture.modules[attributes.__name__] = attributes

    def call(self, prepare=False, arguments=None):
        with patch.dict('sys.modules', self.fixture.modules), patch.dict('os.environ', {
                'POD_NAME': 'console-0',
                'POD_UID': 'console-uid'
        },
                                                                         clear=True):
            return alarm_source_bootstrap(self.fixture.user, self.args if arguments is None else arguments, prepare)

    def test_preflight_has_authoritative_identity_and_never_writes(self):
        result = self.call()
        self.assertEqual(
            result,
            dict(protocol=1,
                 phase='unprepared',
                 binding_matches=False,
                 enterprise_id='enterprise',
                 team_name='plugins-team',
                 region_name='region',
                 plugin_id='rainbond-enterprise-alarm',
                 app_id=7,
                 region_app_id='region-app',
                 backend_service_id='backend-id'))
        self.assertEqual(self.writes, [])
        self.assertFalse(any('URL' in key or key.startswith('RAINBOND_') for key in result))

    def test_prepare_is_scoped_enabled_last_and_complete_readback_is_idempotent(self):
        result = self.call(prepare=True)
        self.assertEqual(result['phase'], 'prepared')
        self.assertTrue(result['binding_matches'])
        self.assertEqual(len(self.writes), 6)
        self.assertEqual(self.writes[-1], 'RAINBOND_SSO_ENABLED')
        self.writes.clear()
        self.assertEqual(self.call(prepare=True), result)
        self.assertEqual(self.call(), result)
        self.assertEqual(self.writes, [])
        self.fixture.api.create_rbdplugin.assert_not_called()

    def test_every_partial_write_failure_leaves_enabled_unset_and_readback_unprepared(self):
        for fail_at in range(1, 7):
            self.setUp()
            original = self.env.add_service_env_var.side_effect
            counter = [0]

            def add(**kwargs):
                counter[0] += 1
                if counter[0] == fail_at:
                    raise RuntimeError('private-marker')
                return original(**kwargs)

            self.env.add_service_env_var.side_effect = add
            with self.assertRaises(Exception):
                self.call(prepare=True)
            self.assertNotEqual(self.state.get('RAINBOND_SSO_ENABLED'), 'true')
            self.assertFalse(self.call()['binding_matches'])

    def test_existing_enabled_mixed_binding_is_a_conflict_before_any_write(self):
        self.state.update(RAINBOND_SSO_ENABLED='true', RAINBOND_SSO_CONTEXT_URL='old')
        with self.assertRaises(Exception):
            self.call(prepare=True)
        self.assertEqual(self.writes, [])
        self.assertFalse(self.call()['binding_matches'])

    def test_lost_final_ack_is_resolved_only_by_readback_without_replaying_prepare(self):
        original = self.env.add_service_env_var.side_effect

        def add(**kwargs):
            result = original(**kwargs)
            if kwargs['attr_name'] == 'RAINBOND_SSO_ENABLED':
                raise TimeoutError('synthetic acknowledgement lost')
            return result

        self.env.add_service_env_var.side_effect = add
        with self.assertRaises(Exception):
            self.call(prepare=True)
        self.assertTrue(self.call()['binding_matches'])
        self.assertEqual(len(self.writes), 6)

    def test_duplicate_or_unknown_sso_rows_never_read_as_prepared_and_reject_before_write(self):
        self.call(prepare=True)
        self.writes.clear()
        original = self.env.get_env_var.side_effect
        for extra in (SimpleNamespace(ID=88, attr_name='RAINBOND_SSO_CONTEXT_URL', attr_value='shadow'),
                      SimpleNamespace(ID=89, attr_name='RAINBOND_SSO_UNKNOWN', attr_value='untrusted')):
            self.env.get_env_var.side_effect = lambda backend: original(backend) + [extra]
            self.assertFalse(self.call()['binding_matches'])
            with self.assertRaises(Exception):
                self.call(prepare=True)
            self.assertEqual(self.writes, [])

    def test_low_level_sso_override_is_not_prepared_and_cannot_be_overwritten_by_prepare(self):
        self.call(prepare=True)
        self.writes.clear()
        self.attributes.get_by_component_ids_and_name.return_value = [
            SimpleNamespace(attribute_value='[{"name":"RAINBOND_SSO_ENABLED","value":"false"}]')
        ]
        self.assertFalse(self.call()['binding_matches'])
        with self.assertRaises(Exception):
            self.call(prepare=True)
        self.assertEqual(self.writes, [])

    def test_unrelated_environment_values_are_neither_read_nor_changed(self):
        self.call(prepare=True)
        self.writes.clear()

        class Unrelated:
            attr_name = 'BUSINESS_SECRET'

            @property
            def attr_value(self):
                raise AssertionError('unrelated environment value was read')

        original = self.env.get_env_var.side_effect
        self.env.get_env_var.side_effect = lambda backend: original(backend) + [Unrelated()]
        self.assertTrue(self.call()['binding_matches'])
        self.call(prepare=True)
        self.assertEqual(self.writes, [])

    def test_extra_target_or_credential_fields_and_delegated_identity_cannot_write(self):
        for name in ('url', 'token', 'secret', 'backend_service_id', 'enterprise_id', 'plugin_id'):
            with self.assertRaises(Exception):
                self.call(prepare=True, arguments={**self.args, name: 'forbidden'})
        self.fixture.user.agent_group_mcp_context = {'enterprise_id': 'enterprise'}
        with self.assertRaises(Exception):
            self.call(prepare=True)
        self.assertEqual(self.writes, [])

    def test_wrong_owner_target_backend_or_remote_console_fails_before_write(self):
        changes = [
            lambda: setattr(self.fixture.admin.is_admin, 'return_value', False), lambda: self.args.update(team_name='foreign'),
            lambda: self.args.update(app_id=8), lambda: self.fixture.registration.update(region_app_id='foreign'),
            lambda: self.fixture.registration.update(backend_service='http://foreign.example:17000'),
            lambda: setattr(self.fixture.modules['www.models.main'].ServiceGroupRelation.objects.filter.return_value.exists,
                            'return_value', False), lambda: self.fixture.api.get_rainbond_components.return_value[1]['list'][0][
                                'pods'][0]['metadata'].update(uid='remote')
        ]
        for change in changes:
            self.setUp()
            change()
            with self.assertRaises(Exception):
                self.call(prepare=True)
            self.assertEqual(self.writes, [])

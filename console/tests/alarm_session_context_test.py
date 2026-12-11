"""Session authorization uses synthetic collaborators and never loads site settings."""
import copy
import unittest
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch

from console.services.alarm_sso import AlarmSessionError, alarm_session_context


class AlarmSessionContextTests(unittest.TestCase):
    def setUp(self):
        self.user = SimpleNamespace(user_id=17, nick_name='operator', enterprise_id='enterprise', is_active=True)
        self.region = SimpleNamespace(region_name='region', enterprise_id='enterprise')
        self.app = SimpleNamespace(ID=7, tenant_id='tenant', region_name='region')
        self.tenant = SimpleNamespace(tenant_id='tenant',
                                      tenant_name='plugins-team',
                                      namespace='plugins',
                                      enterprise_id='enterprise')
        self.users, self.apps, self.tenants = Mock(), Mock(), Mock()
        self.users.objects.filter.return_value.first.return_value = self.user
        self.apps.objects.filter.return_value.first.return_value = self.app
        self.tenants.objects.filter.return_value.first.return_value = self.tenant
        self.admin, self.regions, self.mapping, self.api = Mock(), Mock(), Mock(), Mock()
        self.admin.is_admin.return_value = True
        self.regions.get_enterprise_region_by_region_name.return_value = self.region
        self.mapping.get_app_id.return_value = 7
        self.registration = dict(name='rainbond-enterprise-alarm',
                                 region_app_id='region-app',
                                 namespace='plugins',
                                 team_name='plugins-team')
        self.api.list_plugins.return_value = ({'status': 200}, {'list': [self.registration]})
        self.modules = {}
        for name, fields in {
                'www.models.main': {
                    'Users': self.users,
                    'ServiceGroup': self.apps,
                    'Tenants': self.tenants
                },
                'www.apiclient.regionapi': {
                    'RegionInvokeApi': lambda: self.api
                },
                'console.repositories.enterprise_repo': {
                    'enterprise_user_perm_repo': self.admin
                },
                'console.repositories.region_repo': {
                    'region_repo': self.regions
                },
                'console.repositories.region_app': {
                    'region_app_repo': self.mapping
                },
        }.items():
            module = ModuleType(name)
            module.__dict__.update(fields)
            self.modules[name] = module

    def call(self, body=None, region='region'):
        with patch.dict('sys.modules', self.modules):
            return alarm_session_context(self.user, region, {'region_app_id': 'region-app'} if body is None else body)

    def denied(self, expected_status, **kwargs):
        with self.assertRaises(AlarmSessionError) as caught:
            self.call(**kwargs)
        self.assertEqual(caught.exception.status, expected_status)
        self.assertNotIn('private-marker', str(caught.exception))

    def test_owned_installation_returns_only_flat_protocol_identity_and_permission(self):
        result = self.call()
        self.assertEqual(
            result,
            dict(protocol=1,
                 user_id=17,
                 username='operator',
                 enterprise_id='enterprise',
                 region_name='region',
                 plugin_id='rainbond-enterprise-alarm',
                 region_app_id='region-app',
                 access=True,
                 role='Admin'))
        self.assertIs(type(result['protocol']), int)
        self.assertIs(type(result['user_id']), int)
        self.api.list_plugins.assert_called_once_with('enterprise', 'region', False, timeout=5, connect_timeout=2, retries=0)
        self.apps.objects.filter.assert_called_once_with(ID=7, tenant_id='tenant', region_name='region')

    def test_body_rejects_all_extra_authority_and_identity_inputs(self):
        for key in ('username', 'role', 'enterprise_id', 'url', 'region_name', 'plugin_id'):
            with self.subTest(key=key):
                self.denied(400, body={'region_app_id': 'region-app', key: 'private-marker'})
        for body in ([], 'invalid', {}, {
                'region_app_id': True
        }, {
                'region_app_id': ''
        }, {
                'region_app_id': '../other'
        }, {
                'region_app_id': 'x' * 65
        }):
            with self.subTest(body_type=type(body).__name__):
                self.denied(400, body=body)
        self.api.list_plugins.assert_not_called()

    def test_invalid_region_is_rejected_before_repository_or_network(self):
        for region in ('../other', '', 'x' * 65, None):
            self.denied(400, region=region)
        self.regions.get_enterprise_region_by_region_name.assert_not_called()

    def test_deleted_or_disabled_user_cannot_use_a_previously_valid_session(self):
        for current in (None, SimpleNamespace(user_id=17, is_active=False)):
            self.users.objects.filter.return_value.first.return_value = current
            self.denied(401)
        self.api.list_plugins.assert_not_called()

    def test_current_admin_and_region_ownership_are_required_each_time(self):
        self.call()
        self.admin.is_admin.return_value = False
        self.denied(403)
        self.assertEqual(self.admin.is_admin.call_count, 2)
        self.admin.is_admin.return_value = True
        for region in (None, SimpleNamespace(enterprise_id='foreign')):
            self.regions.get_enterprise_region_by_region_name.return_value = region
            self.denied(403)

    def test_missing_and_ambiguous_registration_fail_closed(self):
        self.api.list_plugins.return_value = ({'status': 200}, {'list': []})
        self.denied(404)
        self.api.list_plugins.return_value = ({'status': 200}, {'list': [self.registration, self.registration]})
        self.denied(503)
        for payload in ({}, {'list': None}, {'list': [None]}):
            self.api.list_plugins.return_value = ({'status': 200}, payload)
            self.denied(503)

    def test_other_app_namespace_team_or_enterprise_is_not_an_owned_instance(self):
        for key in ('region_app_id', 'namespace', 'team_name'):
            registration = copy.copy(self.registration)
            registration[key] = 'foreign'
            self.api.list_plugins.return_value = ({'status': 200}, {'list': [registration]})
            self.denied(403)
        self.api.list_plugins.return_value = ({'status': 200}, {'list': [self.registration]})
        self.tenants.objects.filter.return_value.first.return_value = None
        self.denied(403)
        self.tenants.objects.filter.return_value.first.return_value = self.tenant
        self.apps.objects.filter.return_value.first.return_value = None
        self.denied(403)

    def test_lookup_or_transport_failure_has_fixed_503_without_retry_or_private_data(self):
        for collaborator in (self.users.objects.filter, self.admin.is_admin, self.regions.get_enterprise_region_by_region_name,
                             self.api.list_plugins, self.mapping.get_app_id, self.tenants.objects.filter,
                             self.apps.objects.filter):
            with self.subTest(collaborator=collaborator._mock_name):
                collaborator.side_effect = RuntimeError('private-marker')
                self.denied(503)
                collaborator.side_effect = None

    def test_invalid_or_non_integer_user_identity_is_not_promoted_to_admin(self):
        for value in (True, '17', 0, None):
            self.user.user_id = value
            self.denied(401)

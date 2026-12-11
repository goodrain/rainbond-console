import ast
import copy
from pathlib import Path
import unittest
from unittest.mock import patch

from console.services.alarm_sso_installation import portable_alarm_source_template, portable_alarm_template
from console.tests.alarm_sso_bootstrap_test import AlarmSourceBootstrapTests


class AlarmSSOExportProofTests(unittest.TestCase):
    def setUp(self):
        self.fixture = AlarmSourceBootstrapTests()
        self.fixture.setUp()
        self.fixture.call(prepare=True)
        self.fixture.writes.clear()
        self.template = {
            'platform_plugin': {
                'plugin_id': 'rainbond-enterprise-alarm'
            },
            'apps': [{
                'service_id':
                'backend-id',
                'service_env_map_list': [{
                    'attr_name': name,
                    'attr_value': value
                } for name, value in self.fixture.state.items()]
            }]
        }

    def export(self, template=None):
        f = self.fixture.fixture
        with patch.dict('sys.modules', f.modules), patch.dict('os.environ', {
                'POD_NAME': 'console-0',
                'POD_UID': 'console-uid'
        },
                                                              clear=True):
            return portable_alarm_source_template(self.template if template is None else template, f.tenant, 'region', 7)

    def test_real_source_proof_accepts_string_share_record_group_id(self):
        f = self.fixture.fixture
        with patch.dict('sys.modules', f.modules), patch.dict('os.environ', {
                'POD_NAME': 'console-0',
                'POD_UID': 'console-uid'
        }, clear=True):
            result = portable_alarm_source_template(self.template, f.tenant, 'region', '7')
        self.assertEqual(result['annotations']['rainbond.io/alarm-host-sso-protocol'], '1')
        self.assertEqual(result['apps'][0]['service_env_map_list'], [])

    def test_real_source_proof_produces_portable_frozen_copy_without_touching_private_snapshot(self):
        before = copy.deepcopy(self.template)
        result = self.export()
        self.assertEqual(result['annotations']['rainbond.io/alarm-host-sso-protocol'], '1')
        self.assertEqual(result['apps'][0]['service_env_map_list'], [])
        self.assertEqual(self.template, before)
        self.assertEqual(self.fixture.writes, [])
        self.fixture.fixture.api.create_rbdplugin.assert_not_called()

    def test_two_flags_are_not_a_complete_source_preparation_proof(self):
        self.template['apps'][0]['service_env_map_list'] = [{
            'attr_name': 'RAINBOND_SSO_ENABLED',
            'attr_value': 'true'
        }, {
            'attr_name': 'RAINBOND_SSO_PROTOCOL',
            'attr_value': '1'
        }]
        with self.assertRaises(ValueError):
            self.export()
        with self.assertRaises(ValueError):
            portable_alarm_template(self.template)

    def test_handwritten_complete_but_wrong_binding_or_backend_cannot_be_blessed(self):
        for name in ('RAINBOND_SSO_CONTEXT_URL', 'RAINBOND_SSO_ENTERPRISE_ID', 'RAINBOND_SSO_REGION_NAME',
                     'RAINBOND_SSO_REGION_APP_ID'):
            candidate = copy.deepcopy(self.template)
            next(item for item in candidate['apps'][0]['service_env_map_list']
                 if item['attr_name'] == name)['attr_value'] = 'foreign'
            with self.assertRaises(ValueError):
                self.export(candidate)
        candidate = copy.deepcopy(self.template)
        candidate['apps'][0]['service_id'] = 'other-backend'
        with self.assertRaises(ValueError):
            self.export(candidate)
        self.fixture.state['RAINBOND_SSO_REGION_APP_ID'] = 'drifted'
        with self.assertRaises(ValueError):
            self.export()
        self.assertEqual(self.fixture.writes, [])

    def test_already_portable_software_is_idempotent_but_real_publish_still_requires_source_proof(self):
        portable = self.export()
        self.assertEqual(portable_alarm_template(portable), portable)
        self.assertEqual(self.export(portable), portable)
        other = copy.deepcopy(portable)
        other['apps'][0]['service_id'] = 'other-backend'
        with self.assertRaises(ValueError):
            self.export(other)
        self.fixture.state.clear()
        with self.assertRaises(ValueError):
            self.export(portable)

    def test_normal_snapshot_market_publish_sanitizes_before_any_market_request(self):
        root = Path(__file__).resolve().parents[2]
        tree = ast.parse((root / 'console/services/mcp_query_service.py').read_text())
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'MCPQueryService')
        method = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == 'publish_snapshot_to_store')
        calls = [n for n in ast.walk(method) if isinstance(n, ast.Call)]
        sanitize = [n.lineno for n in calls if ast.unparse(n.func) == 'portable_alarm_source_template']
        network = [n.lineno for n in calls if ast.unparse(n.func) == 'http_requests.post']
        self.assertEqual(len(sanitize), 1)
        self.assertLess(sanitize[0], min(network))

    def test_actual_snapshot_publish_method_freezes_verified_portable_body_and_bad_source_never_posts(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        root = Path(__file__).resolve().parents[2]
        tree = ast.parse((root / 'console/services/mcp_query_service.py').read_text())
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'MCPQueryService')
        method = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == 'publish_snapshot_to_store')
        method.returns = None
        for arg in method.args.args:
            arg.annotation = None
        f = self.fixture.fixture
        market = SimpleNamespace(url='https://market.example', domain='market.example', name='market', access_key=None)
        requests = Mock()
        requests.post.return_value = SimpleNamespace(status_code=200, json=lambda: {'id': 77})
        versions = SimpleNamespace(get_snapshot_detail=lambda *args: {'template': self.template})
        scope = {
            'copy': copy,
            'http_requests': requests,
            'app_version_service': versions,
            'app_market_repo': SimpleNamespace(get_app_market=lambda *args, **kwargs: market),
            'ServiceHandleException': ValueError
        }
        exec(compile(ast.Module(body=[method], type_ignores=[]), '<actual-snapshot-publisher>', 'exec'), scope)
        manager = SimpleNamespace(_get_team_app_context=lambda *args: (f.tenant, f.app),
                                  _require_int=lambda args, name: args[name],
                                  _require_string=lambda args, name: args[name],
                                  _parse_bool_with_default=lambda value, default: value)
        arguments = dict(team_name='plugins-team',
                         region_name='region',
                         app_id=7,
                         version_id=3,
                         market_id=1,
                         app_name='Alarm',
                         version='next',
                         store_app_id='selected-sku',
                         rewrite_images=False)
        before = copy.deepcopy(self.template)
        with patch.dict('sys.modules', f.modules), patch.dict('os.environ', {
                'POD_NAME': 'console-0',
                'POD_UID': 'console-uid'
        },
                                                              clear=True):
            scope['publish_snapshot_to_store'](manager, f.user, arguments)
            frozen = requests.post.call_args.kwargs['json']['template']
            self.assertEqual(frozen['apps'][0]['service_env_map_list'], [])
            self.assertEqual(frozen['annotations']['rainbond.io/alarm-host-sso-protocol'], '1')
            self.assertEqual(self.template, before)
            requests.reset_mock()
            self.fixture.state['RAINBOND_SSO_REGION_APP_ID'] = 'drifted'
            with self.assertRaises(ValueError):
                scope['publish_snapshot_to_store'](manager, f.user, arguments)
            requests.post.assert_not_called()

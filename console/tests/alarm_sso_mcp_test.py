import ast
from pathlib import Path
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from console.services.mcp_alarm_sso_tools import mcp_alarm_sso_tools
from console.tests.alarm_sso_bootstrap_test import AlarmSourceBootstrapTests


class AlarmSSOMCPTests(unittest.TestCase):
    def setUp(self):
        self.fixture = AlarmSourceBootstrapTests()
        self.fixture.setUp()
        self.user = self.fixture.fixture.user
        self.user.is_authenticated = True

    def scope(self):
        return patch.dict('sys.modules', self.fixture.fixture.modules)

    def test_admin_catalog_has_strict_source_only_schemas_and_correct_read_write_annotations(self):
        with self.scope():
            tools = mcp_alarm_sso_tools.list_tools(self.user)
            self.assertEqual([tool['name'] for tool in tools],
                             ['rainbond_prepare_alarm_host_sso', 'rainbond_get_alarm_host_sso_status'])
            for tool in tools:
                self.assertFalse(tool['inputSchema']['additionalProperties'])
                self.assertEqual(set(tool['inputSchema']['properties']), {'team_name', 'region_name', 'app_id'})
            self.assertFalse(tools[0]['annotations']['readOnlyHint'])
            self.assertTrue(tools[1]['annotations']['readOnlyHint'])
            self.user.agent_group_mcp_context = {}
            self.assertEqual(mcp_alarm_sso_tools.list_tools(self.user), [])

    def test_existing_real_rpc_dispatcher_discovers_and_calls_prepare_then_readback(self):
        root = Path(__file__).resolve().parents[2]
        query_tree = ast.parse((root / 'console/services/mcp_query_service.py').read_text())
        query = next(n for n in query_tree.body if isinstance(n, ast.ClassDef) and n.name == 'MCPQueryService')
        query.body = [n for n in query.body if isinstance(n, ast.FunctionDef) and n.name in ('list_tools', 'call_tool')]
        rpc_tree = ast.parse((root / 'console/views/mcp_query.py').read_text())
        rpc = next(n for n in rpc_tree.body if isinstance(n, ast.ClassDef) and n.name == 'MCPQueryRPCMixin')
        rpc.body = [n for n in rpc.body if isinstance(n, ast.FunctionDef)]
        for node in ast.walk(ast.Module(body=[query, rpc], type_ignores=[])):
            if isinstance(node, ast.FunctionDef):
                node.returns = None
                for arg in node.args.args + node.args.kwonlyargs:
                    arg.annotation = None
        import json

        class ServiceError(Exception):
            def __init__(self, msg, msg_show, status_code):
                self.msg, self.msg_show, self.status_code = msg, msg_show, status_code
                self.error_code = status_code

        errors = ModuleType('console.exception.main')
        errors.ServiceHandleException = ServiceError
        self.fixture.fixture.modules[errors.__name__] = errors
        scope = {
            'mcp_alarm_sso_tools': mcp_alarm_sso_tools,
            'is_rainskills_invocation': lambda: False,
            'mcp_platform_plugin_tools': SimpleNamespace(handles=lambda name: False, list_tools=lambda user: []),
            'mcp_ai_engine_tools': SimpleNamespace(handles=lambda name: False, list_tools=lambda user: []),
            'render_result_text': lambda result: 'synthetic result',
            'logger': Mock(),
            'ServiceHandleException': ServiceError,
            'json': json
        }
        exec(compile(ast.Module(body=[query], type_ignores=[]), '<actual-query-methods>', 'exec'), scope)
        service = scope['MCPQueryService']()
        service.__class__.__getattr__ = lambda self, name: lambda *args: {'name': name}
        service._is_enterprise_admin = lambda user: False
        service.assert_tool_visible = lambda name: None
        scope['mcp_query_service'] = service
        exec(compile(ast.Module(body=[rpc], type_ignores=[]), '<actual-rpc-methods>', 'exec'), scope)
        handler = scope['MCPQueryRPCMixin']()
        with self.scope(), patch.dict('os.environ', {'POD_NAME': 'console-0', 'POD_UID': 'console-uid'}, clear=True):
            catalog = handler._dispatch_rpc({'id': 1, 'jsonrpc': '2.0', 'method': 'tools/list'}, self.user)
            names = {item['name'] for item in catalog['result']['tools']}
            self.assertIn('rainbond_prepare_alarm_host_sso', names)
            for tool in ('rainbond_prepare_alarm_host_sso', 'rainbond_get_alarm_host_sso_status'):
                result = handler._dispatch_rpc(
                    {
                        'id': 2,
                        'jsonrpc': '2.0',
                        'method': 'tools/call',
                        'params': {
                            'name': tool,
                            'arguments': self.fixture.args
                        }
                    }, self.user)
                self.assertFalse(result['result']['isError'])
                self.assertEqual(result['result']['structuredContent']['phase'], 'prepared')
                self.assertEqual(result['result']['structuredContent']['backend_service_id'], 'backend-id')
            writes = len(self.fixture.writes)
            # Execute the real MCP authentication context propagation, not just
            # a role flag: the group-delegated token is never a source grant.
            import copy
            auth = next(n for n in rpc_tree.body if isinstance(n, ast.ClassDef) and n.name == 'MCPJSONWebTokenAuthentication')
            auth.body = [
                n for n in auth.body if isinstance(n, ast.FunctionDef) and n.name in ('authenticate', '_group_context')
            ]
            for node in ast.walk(auth):
                if isinstance(node, ast.FunctionDef):
                    node.returns = None
                    for argument in node.args.args:
                        argument.annotation = None
            ordinary_user = self.user

            class ExistingMCPAuth:
                def authenticate(self, request):
                    return ordinary_user, 'opaque-fixture'

            scope.update(JSONWebTokenAuthentication=ExistingMCPAuth,
                         copy=copy,
                         jwt_issuer=SimpleNamespace(GROUP_MCP_TOKEN_PURPOSE='agent_group_mcp',
                                                    decode_jwt=lambda value: {
                                                        'token_purpose': 'agent_group_mcp',
                                                        'enterprise_id': 'enterprise',
                                                        'operator_user_id': '17',
                                                        'delegated_by_user_id': '9',
                                                        'group_policy_id': 'policy',
                                                        'member_grant_id': 'grant',
                                                        'policy_revision': 1
                                                    }))
            exec(compile(ast.Module(body=[auth], type_ignores=[]), '<actual-mcp-auth>', 'exec'), scope)
            delegated, _ = scope['MCPJSONWebTokenAuthentication']().authenticate(SimpleNamespace())
            denied = handler._dispatch_rpc(
                {
                    'id': 3,
                    'jsonrpc': '2.0',
                    'method': 'tools/call',
                    'params': {
                        'name': 'rainbond_prepare_alarm_host_sso',
                        'arguments': self.fixture.args
                    }
                }, delegated)
            self.assertTrue(denied['result']['isError'])
            self.assertEqual(denied['result']['structuredContent']['status_code'], 403)
            self.assertEqual(len(self.fixture.writes), writes)
            http = next(n for n in rpc_tree.body if isinstance(n, ast.ClassDef) and n.name == 'MCPQueryHTTPView')
            http.bases = []
            http.body = [n for n in http.body if isinstance(n, ast.FunctionDef) and n.name == '_get_http_session_user']
            for node in ast.walk(http):
                if isinstance(node, ast.FunctionDef):
                    node.returns = None
                    for argument in node.args.args:
                        argument.annotation = None
            scope['user_services'] = SimpleNamespace(get_user_by_user_id=lambda user_id: ordinary_user)
            exec(compile(ast.Module(body=[http], type_ignores=[]), '<actual-http-session>', 'exec'), scope)
            session_user = scope['MCPQueryHTTPView']._get_http_session_user({'user_id': 17})
            self.assertFalse(getattr(ordinary_user, 'alarm_source_session_only', False))
            denied = handler._dispatch_rpc(
                {
                    'id': 4,
                    'jsonrpc': '2.0',
                    'method': 'tools/call',
                    'params': {
                        'name': 'rainbond_prepare_alarm_host_sso',
                        'arguments': self.fixture.args
                    }
                }, session_user)
            self.assertTrue(denied['result']['isError'])
            self.assertEqual(denied['result']['structuredContent']['status_code'], 401)
            self.assertEqual(len(self.fixture.writes), writes)

    def test_normal_audit_policy_classifies_prepare_as_write_and_readback_as_read(self):
        from console.services.rainskills_tool_audit_policy import classify_tool
        self.assertEqual(classify_tool('rainbond_prepare_alarm_host_sso', self.fixture.args).operation_class, 'write')
        self.assertEqual(classify_tool('rainbond_get_alarm_host_sso_status', self.fixture.args).operation_class, 'read')

    def test_catalog_hint_is_not_authorization_and_unknown_actions_never_prepare(self):
        class Failure(Exception):
            def __init__(self, msg, msg_show, status_code):
                self.status_code = status_code

        errors = ModuleType('console.exception.main')
        errors.ServiceHandleException = Failure
        self.fixture.fixture.modules[errors.__name__] = errors
        with self.scope():
            self.user.is_enterprise_admin = True
            self.fixture.fixture.admin.is_admin.return_value = False
            self.assertEqual(len(mcp_alarm_sso_tools.list_tools(self.user)), 2)
            with self.assertRaises(Failure) as denied:
                mcp_alarm_sso_tools.call_tool(self.user, 'rainbond_prepare_alarm_host_sso', self.fixture.args)
            self.assertEqual(denied.exception.status_code, 403)
            with self.assertRaises(Failure) as unknown:
                mcp_alarm_sso_tools.call_tool(self.user, 'rainbond_other_action', self.fixture.args)
            self.assertEqual(unknown.exception.status_code, 404)
            self.user.is_enterprise_admin = False
            self.assertEqual(mcp_alarm_sso_tools.list_tools(self.user), [])
            del self.user.is_enterprise_admin
            self.fixture.fixture.users.objects.filter.side_effect = RuntimeError('unavailable')
            self.assertEqual(mcp_alarm_sso_tools.list_tools(self.user), [])
            self.assertEqual(self.fixture.writes, [])

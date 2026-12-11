"""SSE source actions require current authentication; only synthetic collaborators."""
import ast
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from console.services.mcp_alarm_sso_tools import mcp_alarm_sso_tools
from console.tests import alarm_sso_bootstrap_test as bootstrap_fixture

ROOT = Path(__file__).resolve().parents[2]
PARENT_SHA256 = '666986ad43e8c74ff7402d6fb1fed55c9aebe367be000b022d3e62c61810defc'
TOOLS = ('rainbond_prepare_alarm_host_sso', 'rainbond_get_alarm_host_sso_status')


def _isolated_class(source, name, methods, bases=None):
    node = next(n for n in ast.parse(source).body if isinstance(n, ast.ClassDef) and n.name == name)
    node.bases = [] if bases is None else [ast.Name(id=base, ctx=ast.Load()) for base in bases]
    node.body = [n for n in node.body if isinstance(n, ast.FunctionDef) and n.name in methods]
    for method in node.body:
        method.returns = None
        for argument in method.args.args + method.args.kwonlyargs:
            argument.annotation = None
        if method.args.vararg:
            method.args.vararg.annotation = None
        if method.args.kwarg:
            method.args.kwarg.annotation = None
    return ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[]))


class AlarmSSEFreshAuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.fixture = bootstrap_fixture.AlarmSourceBootstrapTests()
        self.fixture.setUp()
        self.user = self.fixture.fixture.user
        self.user.is_authenticated = True

    def harness(self, architecture):
        parent = Path('/private/tmp/alarm-sso-parent-auth-programs-20261210') / architecture / 'console/views/mcp_query.py'
        if parent.exists():
            source = parent.read_text()
            self.assertEqual(hashlib.sha256(source.encode()).hexdigest(), PARENT_SHA256)
            path = ROOT / 'deploy/alarm-host-sso/install_mcp_session.py'
            spec = importlib.util.spec_from_file_location('sse_source_overlay', path)
            overlay = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(overlay)
            source = overlay.updated_mcp_session(source)
        else:
            # Repository CI still exercises the real route; release verification
            # uses the independently extracted fixed parent above on both arches.
            source = (ROOT / 'console/views/mcp_query.py').read_text()

        class ServiceError(Exception):
            def __init__(self, msg, msg_show, status_code):
                self.msg, self.msg_show, self.status_code = msg, msg_show, status_code
                self.error_code = status_code

        class HTTPResult:
            def __init__(self, data=None, status=200):
                self.data, self.status_code = data, status

        errors = ModuleType('console.exception.main')
        errors.ServiceHandleException = ServiceError
        self.fixture.fixture.modules[errors.__name__] = errors
        stored_user = copy.copy(self.user)
        session = SimpleNamespace(user=stored_user, send=Mock())
        scope = {
            'mcp_alarm_sso_tools': mcp_alarm_sso_tools,
            'mcp_platform_plugin_tools': SimpleNamespace(handles=lambda name: False),
            'mcp_ai_engine_tools': SimpleNamespace(handles=lambda name: False),
            'is_rainskills_invocation': lambda: False,
            'render_result_text': lambda result: 'synthetic result',
            'logger': Mock(),
            'ServiceHandleException': ServiceError,
            'json': json,
            'copy': copy,
            'never_cache': lambda function: function,
            'Response': HTTPResult,
            'HttpResponse': HTTPResult,
            '_get_mcp_sse_session': lambda session_id: session if session_id == 'synthetic-session' else None,
        }
        query = (ROOT / 'console/services/mcp_query_service.py').read_text()
        exec(
            compile(_isolated_class(query, 'MCPQueryService', {'call_tool', 'get_current_user'}), '<real-query-dispatch>',
                    'exec'), scope)
        service = scope['MCPQueryService']()
        service.assert_tool_visible = lambda name: None
        service._is_enterprise_admin = lambda user: True
        scope['mcp_query_service'] = service
        rpc_methods = {
            '_parse_request_payload', '_dispatch_rpc', '_call_tool', '_jsonrpc_result', '_jsonrpc_error',
            '_is_authenticated_user', '_describe_tool_exception', '_extract_tool_error_reason'
        }
        exec(compile(_isolated_class(source, 'MCPQueryRPCMixin', rpc_methods), '<real-rpc-route>', 'exec'), scope)
        exec(
            compile(_isolated_class(source, 'MCPQueryMessageView', {'post'}, ['MCPQueryRPCMixin']), '<fixed-parent-sse-post>',
                    'exec'), scope)
        return scope, scope['MCPQueryMessageView'](), session

    def invoke(self, handler, session, tool, user=None):
        payload = {
            'id': 17,
            'jsonrpc': '2.0',
            'method': 'tools/call',
            'params': {
                'name': tool,
                'arguments': self.fixture.args if tool in TOOLS else {}
            }
        }
        request = SimpleNamespace(GET={'session_id': 'synthetic-session'},
                                  data=payload,
                                  user=user if user is not None else SimpleNamespace(is_authenticated=False))
        session.send.reset_mock()
        original = session.user
        before = dict(vars(original))
        with patch.dict('sys.modules', self.fixture.fixture.modules), patch.dict('os.environ', {
                'POD_NAME': 'console-0',
                'POD_UID': 'console-uid'
        },
                                                                                 clear=True):
            response = handler.post(request)
        self.assertEqual(response.status_code, 202)
        session.send.assert_called_once()
        self.assertIs(session.user, original)
        self.assertEqual(vars(session.user), before, 'SSE session user was polluted')
        return session.send.call_args.args[0]['result']

    def test_session_only_prepare_is_401_before_any_configuration_write(self):
        for architecture in ('arm64', 'amd64'):
            self.setUp()
            _, handler, session = self.harness(architecture)
            result = self.invoke(handler, session, TOOLS[0])
            self.assertEqual(self.fixture.writes, [], 'session-only prepare changed configuration')
            self.assertTrue(result['isError'])
            self.assertEqual(result['structuredContent']['status_code'], 401)

    def test_session_only_readback_is_also_401_and_never_writes(self):
        for architecture in ('arm64', 'amd64'):
            _, handler, session = self.harness(architecture)
            result = self.invoke(handler, session, TOOLS[1])
            self.assertTrue(result['isError'])
            self.assertEqual(result['structuredContent']['status_code'], 401)
            self.assertEqual(self.fixture.writes, [])

    def test_fresh_administrator_can_prepare_and_read_back_the_same_owned_source(self):
        for architecture in ('arm64', 'amd64'):
            self.setUp()
            _, handler, session = self.harness(architecture)
            for tool in TOOLS:
                result = self.invoke(handler, session, tool, self.user)
                self.assertFalse(result['isError'])
                self.assertEqual(result['structuredContent']['phase'], 'prepared')
                self.assertTrue(result['structuredContent']['binding_matches'])
            self.assertEqual(len(self.fixture.writes), 6)

    def test_group_delegated_direct_and_session_contexts_remain_denied(self):
        for architecture in ('arm64', 'amd64'):
            scope, handler, session = self.harness(architecture)
            ordinary = self.user

            class ExistingMCPAuth:
                def authenticate(self, request):
                    return ordinary, 'opaque-fixture'

            scope.update(JSONWebTokenAuthentication=ExistingMCPAuth,
                         jwt_issuer=SimpleNamespace(GROUP_MCP_TOKEN_PURPOSE='agent_group_mcp',
                                                    decode_jwt=lambda _: {
                                                        'token_purpose': 'agent_group_mcp',
                                                        'enterprise_id': 'enterprise',
                                                        'operator_user_id': '17',
                                                        'delegated_by_user_id': '9',
                                                        'group_policy_id': 'policy',
                                                        'member_grant_id': 'grant',
                                                        'policy_revision': 1
                                                    }))
            source = (Path('/private/tmp/alarm-sso-parent-auth-programs-20261210') / architecture /
                      'console/views/mcp_query.py')
            auth_source = source.read_text() if source.exists() else (ROOT / 'console/views/mcp_query.py').read_text()
            exec(
                compile(
                    _isolated_class(auth_source, 'MCPJSONWebTokenAuthentication', {'authenticate', '_group_context'},
                                    ['JSONWebTokenAuthentication']), '<real-group-context-propagation>', 'exec'), scope)
            delegated, _ = scope['MCPJSONWebTokenAuthentication']().authenticate(SimpleNamespace())
            for fresh in (True, False):
                session.user = delegated
                for tool in TOOLS:
                    result = self.invoke(handler, session, tool, delegated if fresh else None)
                    self.assertTrue(result['isError'])
                    self.assertEqual(result['structuredContent']['status_code'], 403)
                    self.assertEqual(self.fixture.writes, [])

    def test_legacy_sse_identity_read_keeps_its_existing_session_behavior(self):
        for architecture in ('arm64', 'amd64'):
            _, handler, session = self.harness(architecture)
            result = self.invoke(handler, session, 'rainbond_get_current_user')
            self.assertFalse(result['isError'])
            self.assertEqual(result['structuredContent']['user_id'], 17)
            self.assertEqual(self.fixture.writes, [])

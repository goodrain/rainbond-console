"""Run the real HTTP view in a process with synthetic Django/auth collaborators."""
import os
from pathlib import Path
import subprocess
import sys
import unittest


class AlarmSessionHTTPTests(unittest.TestCase):
    def test_http_authentication_protocol_and_bounded_body(self):
        code = r'''
import json
import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock
from django.conf import settings
settings.configure(INSTALLED_APPS=[], USE_I18N=False, REST_FRAMEWORK={
    'UNAUTHENTICATED_USER': None, 'DEFAULT_AUTHENTICATION_CLASSES': [],
    'DEFAULT_PERMISSION_CLASSES': [], 'DEFAULT_RENDERER_CLASSES': ['rest_framework.renderers.JSONRenderer']})
import django
django.setup()
from rest_framework.authentication import BaseAuthentication
from rest_framework.test import APIRequestFactory
import jwt
auth = ModuleType('console.login.jwt_authentication')
class Expired(BaseException): pass
resolved_user = SimpleNamespace(user_id=17, nick_name='operator', is_active=True, is_authenticated=True)
class ExistingUserJWT(BaseAuthentication):
    def authenticate_credentials(self, payload):
        raise AssertionError('legacy username fallback must not run')
auth.JSONWebTokenAuthentication = ExistingUserJWT
sys.modules[auth.__name__] = auth
models = ModuleType('www.models.main')
models.Users = SimpleNamespace(objects=Mock())
models.Users.objects.filter.return_value.first.side_effect = lambda: resolved_user
sys.modules[models.__name__] = models
errors = ModuleType('console.exception.exceptions')
errors.AuthenticationInfoHasExpiredError = Expired
sys.modules[errors.__name__] = errors
issuer = ModuleType('console.utils.jwt_issuer')
issuer.JWT_AUTH_COOKIE = 'token'
issuer.decode_jwt = Mock(return_value={'user_id': 17, 'username': 'operator', 'exp': 4102444800})
sys.modules[issuer.__name__] = issuer
import console.utils
console.utils.jwt_issuer = issuer
from console.views import alarm_sso
service = Mock(return_value={'protocol': 1, 'user_id': 17, 'username': 'operator'})
alarm_sso.alarm_session_context = service
factory = APIRequestFactory()
view = alarm_sso.AlarmSessionContextView.as_view()
def call(body='{"region_app_id":"instance"}', authorization='GRJWT opaque-fixture', method='post', **extra):
    headers = {} if authorization is None else {'HTTP_AUTHORIZATION': authorization}
    request = getattr(factory, method)('/console/regions/region/plugins/rainbond-enterprise-alarm/session-context',
        data=body, content_type='application/json', **headers, **extra)
    response = view(request, region_name='region')
    assert response['Cache-Control'] == 'no-store'
    return response
assert call().status_code == 200
models.Users.objects.filter.assert_called_with(user_id=17, nick_name='operator', is_active=True)
assert call(authorization='JWT opaque-fixture').status_code == 200
assert call(authorization=None, HTTP_COOKIE='token=opaque-fixture').status_code == 200
assert call(authorization='Bearer invalid', HTTP_COOKIE='token=opaque-fixture').status_code == 401
assert call(authorization=None, QUERY_STRING='token=opaque-fixture').status_code == 401
issuer.decode_jwt.reset_mock()
assert call(authorization='GRJWT ' + 'x' * 16385).status_code == 401
assert call(authorization=None, HTTP_COOKIE='token=' + 'x' * 16385).status_code == 401
issuer.decode_jwt.assert_not_called()
issuer.decode_jwt.return_value['token_type'] = 'access'
assert call().status_code == 200
issuer.decode_jwt.return_value = {'user_id': '17', 'username': 'operator', 'token_type': 'access', 'exp': 4102444800}
assert call(authorization=None, HTTP_COOKIE='token=opaque-fixture').status_code == 200
models.Users.objects.filter.assert_called_with(user_id=17, nick_name='operator', is_active=True)
issuer.decode_jwt.return_value = {'user_id': 17, 'username': 'operator', 'exp': 4102444800}
for token_type in ('refresh', 'mcp', True, 1, None):
    issuer.decode_jwt.return_value['token_type'] = token_type
    assert call().status_code == 401
issuer.decode_jwt.return_value.pop('token_type')
for header in ('', 'Bearer opaque-fixture', 'Token opaque-fixture', 'GRJWT', 'GRJWT one two'):
    service.reset_mock()
    assert call(authorization=header).status_code == 401
    service.assert_not_called()
for claims in ({'token_use': 'mcp'}, {'scope': 'mcp'}, {'aud': 'rainbond-mcp'},
               {'token_purpose': 'agent_service'}, {'token_purpose': 'agent_group_mcp'},
               {'user_id': True, 'username': 'operator'}, {'user_id': 0, 'username': 'operator'},
               {'user_id': -1, 'username': 'operator'}, {'user_id': '', 'username': 'operator'},
               {'user_id': '0', 'username': 'operator'}, {'user_id': '017', 'username': 'operator'},
               {'user_id': ' 17', 'username': 'operator'}, {'user_id': '17a', 'username': 'operator'},
               {'user_id': 17, 'username': ''}):
    issuer.decode_jwt.return_value = {'user_id': 17, 'username': 'operator', 'exp': 4102444800, **claims}
    service.reset_mock()
    assert call().status_code == 401
    assert call(authorization=None, HTTP_COOKIE='token=opaque-fixture').status_code == 401
    service.assert_not_called()
issuer.decode_jwt.return_value = {'user_id': 17, 'username': 'operator', 'exp': 4102444800}
for exc in (jwt.ExpiredSignatureError(), jwt.DecodeError(), Expired()):
    issuer.decode_jwt.side_effect = exc
    assert call().status_code == 401
issuer.decode_jwt.side_effect = RuntimeError('private-marker')
assert call().status_code == 503
issuer.decode_jwt.side_effect = None
for user in (SimpleNamespace(user_id=18, nick_name='operator', is_active=True),
             SimpleNamespace(user_id=17, nick_name='other', is_active=True),
             SimpleNamespace(user_id=17, nick_name='operator', is_active=False)):
    previous, resolved_user = resolved_user, user
    assert call().status_code == 401
    resolved_user = previous
for body in ('x', '{"region_app_id":"a","region_app_id":"b"}', 'x' * 4097, '{"region_app_id":NaN}'):
    service.reset_mock()
    assert call(body).status_code == 400
    service.assert_not_called()
for status in (400, 401, 403, 404, 503):
    service.side_effect = alarm_sso.AlarmSessionError(status, 'FIXED_FAILURE')
    assert call().status_code == status
service.side_effect = RuntimeError('private-marker')
response = call()
assert response.status_code == 503 and 'private-marker' not in str(response.data)
print('HTTP source integration PASS')
'''
        root = Path(__file__).resolve().parents[2]
        environment = {'PATH': os.defpath, 'PYTHONPATH': str(root), 'PYTHONDONTWRITEBYTECODE': '1'}
        result = subprocess.run([sys.executable, '-B', '-c', code],
                                cwd=root,
                                env=environment,
                                stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE,
                                text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('HTTP source integration PASS', result.stdout)

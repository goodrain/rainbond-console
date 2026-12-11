"""User-only, bounded authorization context for the alarm plugin."""
import json
from typing import Any, Dict, List, Mapping, Optional, Tuple, Union

import jwt
from rest_framework import exceptions
from rest_framework.authentication import get_authorization_header
from rest_framework.parsers import JSONParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from console.exception.exceptions import AuthenticationInfoHasExpiredError
from console.login.jwt_authentication import JSONWebTokenAuthentication
from console.services.alarm_sso import AlarmSessionError, alarm_session_context
from console.utils import jwt_issuer

MAX_CREDENTIAL_SIZE = 16384


class AlarmSessionAuthentication(JSONWebTokenAuthentication):
    """Reuse Console verification/user lookup without login or token-store writes."""
    def get_jwt_value(self, request: Any) -> Union[str, bytes]:
        if 'HTTP_AUTHORIZATION' not in request.META:
            value = request.COOKIES.get(jwt_issuer.JWT_AUTH_COOKIE)
            if not isinstance(value, str) or not value or len(value) > MAX_CREDENTIAL_SIZE:
                raise exceptions.AuthenticationFailed('ALARM_SESSION_EXPIRED')
            return value
        parts = get_authorization_header(request).split()
        if (len(parts) != 2 or parts[0].lower() not in (b'grjwt', b'jwt')
                or len(parts[1]) > MAX_CREDENTIAL_SIZE):
            raise exceptions.AuthenticationFailed('ALARM_SESSION_EXPIRED')
        return parts[1]

    def authenticate_header(self, request: Any) -> str:
        return 'GRJWT realm="alarm-session"'

    @staticmethod
    def _parse_positive_user_id(raw_user_id: Any) -> int:
        if type(raw_user_id) is int and raw_user_id > 0:
            return raw_user_id
        if isinstance(raw_user_id, str) and raw_user_id.isascii() and raw_user_id.isdigit():
            parsed = int(raw_user_id)
            if parsed > 0 and str(parsed) == raw_user_id:
                return parsed
        raise exceptions.AuthenticationFailed('ALARM_SESSION_EXPIRED')

    def validate_token_payload(self, payload: Any) -> None:
        if (not isinstance(payload, dict) or any(key in payload for key in ('token_purpose', 'token_use', 'scope', 'aud'))
                or ('token_type' in payload and payload['token_type'] != 'access') or type(payload.get('exp')) is not int
                or not isinstance(payload.get('username'), str) or not payload['username']):
            raise exceptions.AuthenticationFailed('ALARM_SESSION_EXPIRED')
        self._parse_positive_user_id(payload.get('user_id'))

    def authenticate(self, request: Any) -> Tuple[Any, Union[str, bytes]]:
        try:
            value = self.get_jwt_value(request)
            payload = jwt_issuer.decode_jwt(value)
            self.validate_token_payload(payload)
            user_id = self._parse_positive_user_id(payload.get('user_id'))
            from www.models.main import Users
            # The general authenticator has a username fallback and logs name
            # mismatches. This endpoint resolves only the exact signed identity.
            user = Users.objects.filter(user_id=user_id, nick_name=payload['username'], is_active=True).first()
            if (getattr(user, 'user_id', None) != user_id or getattr(user, 'nick_name', None) != payload['username']
                    or not getattr(user, 'is_active', False)):
                raise exceptions.AuthenticationFailed('ALARM_SESSION_EXPIRED')
            return user, value
        except (jwt.InvalidTokenError, AuthenticationInfoHasExpiredError, exceptions.AuthenticationFailed):
            raise exceptions.AuthenticationFailed('ALARM_SESSION_EXPIRED') from None
        except Exception:
            raise exceptions.APIException('ALARM_SESSION_UNAVAILABLE', code='unavailable') from None


class AlarmSessionJSONParser(JSONParser):
    def parse(self, stream: Any, media_type: Optional[str] = None, parser_context: Optional[Mapping[str, Any]] = None) -> Any:
        raw = stream.read(4097)
        if len(raw) > 4096:
            raise exceptions.ParseError('INVALID_ALARM_SESSION_CONTEXT')

        def unique_pairs(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
            result: Dict[str, Any] = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError()
                result[key] = value
            return result

        def invalid_constant(value: str) -> Any:
            raise ValueError()

        try:
            return json.loads(raw, object_pairs_hook=unique_pairs, parse_constant=invalid_constant)
        except (ValueError, UnicodeError):
            raise exceptions.ParseError('INVALID_ALARM_SESSION_CONTEXT') from None


class AlarmSessionContextView(APIView):
    authentication_classes = (AlarmSessionAuthentication, )
    permission_classes = (IsAuthenticated, )
    parser_classes = (AlarmSessionJSONParser, )
    http_method_names = ['post']

    def handle_exception(self, exc: Exception) -> Response:
        if isinstance(exc, (exceptions.AuthenticationFailed, exceptions.NotAuthenticated)):
            status, code = 401, 'ALARM_SESSION_EXPIRED'
        elif isinstance(exc, (exceptions.ParseError, exceptions.UnsupportedMediaType)):
            status, code = 400, 'INVALID_ALARM_SESSION_CONTEXT'
        elif isinstance(exc, exceptions.MethodNotAllowed):
            status, code = 405, 'METHOD_NOT_ALLOWED'
        else:
            status, code = 503, 'ALARM_SESSION_UNAVAILABLE'
        return Response({'code': status, 'msg': code}, status=status)

    def finalize_response(self, request: Any, response: Response, *args: Any, **kwargs: Any) -> Response:
        response = super().finalize_response(request, response, *args, **kwargs)
        response['Cache-Control'] = 'no-store'
        if response.status_code == 401:
            response['WWW-Authenticate'] = 'GRJWT realm="alarm-session"'
        return response

    def post(self, request: Any, region_name: str) -> Response:
        try:
            context = alarm_session_context(request.user, region_name, request.data)
        except AlarmSessionError as exc:
            return Response({'code': exc.status, 'msg': exc.code}, status=exc.status)
        return Response({'code': 200, 'msg': 'success', 'bean': context})

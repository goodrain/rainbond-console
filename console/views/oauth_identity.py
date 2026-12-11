# -*- coding: utf-8 -*-
"""Console external identity endpoints; no upstream credentials reach the browser."""
import os
from typing import Any

from django.http import HttpResponse, HttpResponseRedirect
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from console.login.jwt_manager import JwtManager
from console.services.oauth_identity_accounts import IdentityError, IDENTITY_ERRORS
from console.services.oauth_identity_flow import (
    BROWSER_COOKIE,
    BROWSER_TTL,
    COOKIE_PATH,
    RESULT_COOKIE,
    RESULT_TTL,
    callback_identity,
    complete_identity,
    start_identity,
)
from console.utils.jwt_issuer import issue_jwt
from console.views.base import AlowAnyApiView, BaseApiView, JWTAuthApiView
from www.utils.return_message import general_message


def identity_error_response(error: IdentityError) -> Response:
    data = general_message(400, error.code, IDENTITY_ERRORS[error.code])
    data["identity_error"] = error.code
    return Response(data, status=400)


def _set_cookie(response: HttpResponse, name: str, value: str, ttl: int) -> None:
    response.set_cookie(name, value, max_age=ttl, path=COOKIE_PATH, secure=True, httponly=True, samesite="Lax")
    response["Cache-Control"] = "no-store"
    response["Referrer-Policy"] = "no-referrer"


class OAuthIdentityLogin(AlowAnyApiView):
    def get(self, request: Request, service_id: str, *args: Any, **kwargs: Any) -> HttpResponse:
        try:
            url, cookie = start_identity(request, service_id)
        except IdentityError as exc:
            return identity_error_response(exc)
        response = HttpResponseRedirect(url)
        _set_cookie(response, BROWSER_COOKIE, cookie, BROWSER_TTL)
        return response


class OAuthIdentityBind(JWTAuthApiView):
    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        # This endpoint needs standard DRF authentication/permissions; account
        # and enterprise eligibility are checked by the identity service.
        APIView.initial(self, request, *args, **kwargs)

    def post(self, request: Request, service_id: str, *args: Any, **kwargs: Any) -> Response:
        try:
            url, cookie = start_identity(request, service_id, purpose="bind")
        except IdentityError as exc:
            return identity_error_response(exc)
        response = Response(general_message(200, "success", "请完成第三方授权", bean={"authorize_url": url}))
        _set_cookie(response, BROWSER_COOKIE, cookie, BROWSER_TTL)
        return response


class OAuthIdentityCallback(AlowAnyApiView):
    def get(self, request: Request, *args: Any, **kwargs: Any) -> HttpResponseRedirect:
        route = "/oauth/callback" if os.getenv("ROUTE_MODE", "hash") == "history" else "/#/oauth/callback"
        response = HttpResponseRedirect(route + "?identity_result=1")
        try:
            result_cookie = callback_identity(request)
        except IdentityError:
            response.delete_cookie(RESULT_COOKIE, path=COOKIE_PATH, samesite="Lax")
        else:
            _set_cookie(response, RESULT_COOKIE, result_cookie, RESULT_TTL)
        response["Cache-Control"] = "no-store"
        response["Referrer-Policy"] = "no-referrer"
        return response


class OAuthIdentityComplete(BaseApiView):
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        try:
            purpose, user = complete_identity(request)
            if purpose == "bind":
                bean = {"result": "bound"}
            else:
                token = issue_jwt(user)
                JwtManager().set(token, user.pk)
                bean = {"token": token}
            response = Response(general_message(200, "success", "认证成功", bean=bean))
        except IdentityError as exc:
            response = identity_error_response(exc)
        response.delete_cookie(RESULT_COOKIE, path=COOKIE_PATH, samesite="Lax")
        response["Cache-Control"] = "no-store"
        return response

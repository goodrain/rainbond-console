# -*- coding: utf8 -*-
import logging
import re
from typing import Any
from urllib.parse import unquote

from django.http import JsonResponse
from django.views import View
from console.utils.cache_decorators import never_cache

from rest_framework import exceptions
from rest_framework.request import Request
from rest_framework.response import Response

from console.exception.exceptions import AuthenticationInfoHasExpiredError
from console.login.jwt_authentication import JSONWebTokenAuthentication
from console.repositories.region_app import region_app_repo
from console.services.build_feedback import (
    BuildFeedbackError,
    component_build_feedback_service,
)
from www.apiclient.regionapi import RegionInvokeApi

from console.views.base import JWTAuthApiView
from www.utils.return_message import general_message

logger = logging.getLogger("default")
region_api = RegionInvokeApi()

SSE_EVENT_STREAM_PATH_RE = re.compile(r"^/v2/events/([^/?]+)/stream(?:\?.*)?$")


class ProxySSEView(View):
    @never_cache
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Any:
        path = request.get_full_path().replace("/console/sse", "")
        region_name = request.GET.get("region_name")
        match = SSE_EVENT_STREAM_PATH_RE.match(path)
        if match:
            try:
                auth_result = JSONWebTokenAuthentication().authenticate(request)
                user = auth_result[0] if auth_result else None
            except (exceptions.APIException, AuthenticationInfoHasExpiredError) as exc:
                detail = getattr(exc, "detail", None) or (exc.args[0] if exc.args else "未提供验证信息")
                return JsonResponse(general_message(401, "unauthorized", str(detail)), status=401)
            if not user:
                return JsonResponse(general_message(401, "unauthorized", "未提供验证信息"), status=401)
            try:
                component_build_feedback_service.verify_sse_event_stream_access(
                    user=user,
                    region_name=str(region_name or ""),
                    event_id=unquote(match.group(1)),
                )
            except BuildFeedbackError as exc:
                return JsonResponse(general_message(exc.status_code, exc.msg, exc.msg_show), status=exc.status_code)
        # NOTE: GET params are Optional[str] but region API expects str (systemic mismatch; backlog).
        return region_api.sse_proxy(region_name, path)  # type: ignore[arg-type]


class ProxyPassView(JWTAuthApiView):
    @never_cache
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        from console.views.tcp_traffic_policy import guard_tcp_policy_proxy
        guard_tcp_policy_proxy(request)
        path = request.get_full_path().replace("/console", "")
        app_id = request.GET.get("appID")
        region_name = request.GET.get("region_name")
        if app_id and "routes/tcp?" in path:
            region_app_id = region_app_repo.get_region_app_id(region_name, app_id)  # type: ignore[arg-type]
            path = path.replace("appID=" + str(app_id), "appID=" + region_app_id) + "&intID=" + str(app_id)
        resp = region_api.post_proxy(request.GET.get("region_name"), path, request.data)  # type: ignore[arg-type]
        # NOTE: region API result may be None; indexing it is a latent risk (backlog).
        result = general_message(200, "success", "请求成功", bean=resp['bean'], list=resp['list'])  # type: ignore[index]
        return Response(result, status=result["code"])

    @never_cache
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        path = request.get_full_path().replace("/console", "")
        resp = region_api.get_proxy(
            request.GET.get("region_name"), path, app_id=request.GET.get("appID"))  # type: ignore[arg-type]
        result = general_message(200, "success", "请求成功", bean=resp['bean'], list=resp['list'])  # type: ignore[index]
        return Response(result, status=result["code"])

    @never_cache
    def delete(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        path = request.get_full_path().replace("/console", "")
        resp = region_api.delete_proxy(request.GET.get("region_name"), path)  # type: ignore[arg-type]
        result = general_message(200, "success", "请求成功", bean=resp['bean'], list=resp['list'])  # type: ignore[index]
        return Response(result, status=result["code"])

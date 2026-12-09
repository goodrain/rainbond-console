"""Platform administrator endpoints for one enterprise-owned Region at a time."""
import json
import re
from typing import Any

from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.request import Request

from console.repositories.region_repo import region_repo
from console.services.offline_upgrade import MAX_CHUNK_BYTES, MAX_JSON_BYTES, allowed_request, collect_runtime_usage
from console.views.base import JWTAuthApiView
from www.apiclient.regionapi import RegionInvokeApi
from www.utils.return_message import general_message

region_api = RegionInvokeApi()


class OfflineUpgradeView(JWTAuthApiView):
    parser_classes = (JSONParser, )

    def check_region(self, region_name: str) -> str:
        if not self.is_enterprise_admin or not self.user or not self.user.enterprise_id:
            raise PermissionDenied("platform administrator required")
        enterprise_id = self.user.enterprise_id
        if not region_repo.get_enterprise_region_by_region_name(enterprise_id, region_name):
            raise NotFound("region not found")
        return enterprise_id

    def _forward(self, request: Request, region_name: str, resource: str, method: str) -> Response:
        enterprise_id = self.check_region(region_name)
        path = "/" + resource
        if not allowed_request(method, path):
            return Response(general_message(400, "unsupported offline operation", "不支持的升级操作"), status=400)
        headers = {}
        body = None
        if method == "PUT":
            length = request.META.get("CONTENT_LENGTH", "")
            offset = request.META.get("HTTP_UPLOAD_OFFSET", "")
            valid_length = re.fullmatch(r"[0-9]{1,10}", str(length)) and 1 <= int(length) <= MAX_CHUNK_BYTES
            if not valid_length or not re.fullmatch(r"[0-9]{1,19}", str(offset)):
                return Response(general_message(400, "invalid upload chunk", "上传分片大小或位置无效"), status=400)
            body = request.stream
            headers = {"Content-Length": str(length), "Upload-Offset": str(offset)}
        elif method == "POST":
            try:
                length = int(request.META.get("CONTENT_LENGTH", "0") or 0)
            except (TypeError, ValueError):
                length = MAX_JSON_BYTES + 1
            if length > MAX_JSON_BYTES:
                return Response(general_message(413, "metadata too large", "升级元数据过大"), status=413)
            data = request.data
            if not isinstance(data, dict):
                return Response(general_message(400, "invalid metadata", "升级参数必须是对象"), status=400)
            data = dict(data)
            data.pop("runtime_usage", None)
            requires_runtime_usage = any((
                path == "/operations", path.startswith("/build-environments/"),
                path.startswith("/operations/") and path.endswith("/retry"),
                path.endswith("/plans") and data.get("action") in ("import", "activate")))
            if requires_runtime_usage:
                data["runtime_usage"] = collect_runtime_usage(enterprise_id, region_name)
            body = json.dumps(data, separators=(",", ":")).encode("utf-8")
            if len(body) > MAX_JSON_BYTES:
                return Response(general_message(413, "metadata too large", "升级元数据过大"), status=413)
            attempt = request.META.get("HTTP_IDEMPOTENCY_KEY", "")
            if attempt:
                if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", attempt):
                    return Response(general_message(400, "invalid operation attempt", "操作标识无效"), status=400)
                headers["Idempotency-Key"] = attempt
        status, result = region_api.offline_upgrade_request(enterprise_id,
                                                            region_name,
                                                            method,
                                                            path,
                                                            body=body,
                                                            headers=headers)
        payload = result.get("data", result)
        if not isinstance(payload, dict):
            payload = {}
        message = result.get("msg") or ("success" if 200 <= status < 300 else "offline operation failed")
        response = general_message(status, message, message, bean=payload.get("bean"), list=payload.get("list"))
        return Response(response, status=status)

    def get(self, request: Request, region_name: str, resource: str, **kwargs: Any) -> Response:
        return self._forward(request, region_name, resource, "GET")

    def post(self, request: Request, region_name: str, resource: str, **kwargs: Any) -> Response:
        return self._forward(request, region_name, resource, "POST")

    def put(self, request: Request, region_name: str, resource: str, **kwargs: Any) -> Response:
        return self._forward(request, region_name, resource, "PUT")

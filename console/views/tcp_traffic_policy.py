from typing import Any
import re
from urllib.parse import urlencode

from rest_framework.request import Request
from rest_framework.response import Response

from console.exception.main import AbortRequest
from console.repositories.group import group_repo
from console.repositories.region_app import region_app_repo
from console.views.base import RegionTenantHeaderView
from www.apiclient.regionapi import RegionInvokeApi
from www.utils.return_message import general_message

region_api = RegionInvokeApi()


def guard_tcp_policy_proxy(request: Request) -> None:
    """Prevent generic proxy aliases from bypassing the scoped policy endpoint."""
    path = getattr(request, "path", "")
    if not isinstance(path, str):
        return
    if "/routes/tcp/" in path and "/traffic-policy" in path:
        raise AbortRequest("use scoped traffic policy endpoint", "请使用流量策略设置接口", status_code=400)
    if not isinstance(request.data, dict) or "externalTrafficPolicy" not in request.data:
        return
    match = re.search(r"/(?:v2/proxy-pass/gateway|api-gateway/v1)/([\w-]+)/routes/tcp/?$", path)
    if match is None:
        return
    scope = TCPTrafficPolicyView()
    scope.initial(request, tenantName=match.group(1))
    app_id = request.query_params.get("appID", "")
    creating = request.query_params.get("action") == "create"
    scope.has_perms([321002 if creating else 321003] if app_id else [410002 if creating else 410003])
    scope.region_app_id(app_id)


class TCPTrafficPolicyView(RegionTenantHeaderView):
    """Apply gateway edit permissions before forwarding a traffic policy change."""

    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        # The gateway UI uses appID; the common permission loader expects app_id.
        if request.query_params.get("appID"):
            kwargs["app_id"] = request.query_params["appID"]
        super().initial(request, *args, **kwargs)

    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        app_id = request.query_params.get("appID", "")
        self.has_perms([321003] if app_id else [410003])
        body = request.data
        if not isinstance(body, dict) or body.get("externalTrafficPolicy") not in ("Local", "Cluster"):
            raise AbortRequest("invalid traffic policy", "流量策略必须为 Local 或 Cluster", status_code=400)
        region_app_id = self.region_app_id(app_id)
        path = "/v2/proxy-pass/gateway/{}/routes/tcp/{}/traffic-policy?{}".format(
            self.tenant_name, kwargs["name"], urlencode({"appID": region_app_id}))
        try:
            result = region_api.post_proxy(self.region_name, path, {"externalTrafficPolicy": body["externalTrafficPolicy"]})
        except region_api.CallApiError as error:
            error_body = error.body if isinstance(error.body, dict) else {}
            if error.status == 503 and "policy saved but not applied" in str(error_body.get("msg", "")):
                raise AbortRequest("policy saved but not applied", "配置已保存，尚未生效，请刷新查看实际状态后重试", status_code=503)
            raise
        if not isinstance(result, dict) or not isinstance(result.get("bean"), dict):
            raise AbortRequest("invalid traffic policy response", "获取流量策略结果失败", status_code=502)
        return Response(general_message(200, "success", "保存成功", bean=result["bean"]))

    def region_app_id(self, app_id: str) -> str:
        if app_id:
            group = group_repo.get_group_by_pk(self.tenant.tenant_id, self.region_name, app_id)
            if group is None:
                raise AbortRequest("application not found", "应用不存在", status_code=404)
            region_app_id = region_app_repo.get_region_app_id(self.region_name, app_id)
            if not region_app_id:
                raise AbortRequest("region application not found", "数据中心应用不存在", status_code=404)
            return region_app_id
        return ""

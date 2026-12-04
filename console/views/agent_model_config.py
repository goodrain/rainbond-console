from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from console.exception.main import ServiceHandleException
from console.services.agent_model_config_service import AgentModelConfigService, CONNECTION_ID
from console.services.auth.authentication import EnterpriseBoundAgentRuntimeAuthentication
from console.services.platform_plugin_service import platform_plugin_service
from console.utils.plugin_identity import normalize_plugin_base_id
from console.views.base import JWTAuthApiView
from www.apiclient.regionapi import RegionInvokeApi
from www.utils.return_message import general_message

region_api = RegionInvokeApi()


def success(data):
    return Response(general_message(200, "success", "操作成功", bean=data))


def invalid_revision():
    return Response(general_message(400, "invalid_revision", "版本格式无效"), status=400)


class AgentModelAdminView(JWTAuthApiView):
    def _ensure_enterprise_admin(self, enterprise_id):
        if not self.is_enterprise_admin or str(self.user.enterprise_id) != enterprise_id:
            return Response(general_message(403, "forbidden", "无权限操作模型配置"), status=403)
        return None

    @staticmethod
    def installed_agent_plugin(enterprise_id, region, requested):
        if requested and normalize_plugin_base_id(requested) != "rainbond-agent":
            raise ServiceHandleException("invalid_agent_plugin", "插件名称不是 AI 助手", status_code=400)
        installed = platform_plugin_service.list_installed_platform_plugins(
            enterprise_id, region, region_api_client=region_api,
        )
        names = {plugin["name"] for plugin in installed if normalize_plugin_base_id(plugin.get("name")) == "rainbond-agent"}
        if requested:
            if requested in names:
                return requested
            raise ServiceHandleException("agent_plugin_not_installed", "该集群未安装指定的 AI 助手", status_code=404)
        if len(names) == 1:
            return names.pop()
        if names:
            raise ServiceHandleException("agent_plugin_required", "请从要配置的 AI 助手插件进入", status_code=409)
        raise ServiceHandleException("agent_plugin_not_installed", "该集群未安装 AI 助手", status_code=404)

    def service(self, request, enterprise_id):
        def validate(connection, selection):
            region = request.headers.get("X-Region-Name", "").strip()
            if not region:
                raise ServiceHandleException("model_validation_region_required", "需要 AI 助手安装集群", status_code=400)
            requested = request.headers.get("X-Rainbond-Agent-Plugin", "").strip()
            plugin_name = self.installed_agent_plugin(enterprise_id, region, requested)
            profile = {key: connection[key] for key in ("id", "provider", "display_name", "profile")}
            if connection.get("legacy_model"):
                profile["legacy_model"] = connection["legacy_model"]
            try:
                status, result = region_api.validate_agent_model_config(enterprise_id, region, plugin_name, self.user, {
                    "connection": profile,
                    "selection": selection,
                })
            except Exception:
                raise ServiceHandleException("model_validation_unavailable", "AI 助手模型校验服务不可用", status_code=503)
            if status in (400, 422):
                raise ServiceHandleException("invalid_model_config", "DSH 不支持该模型配置或默认推理等级", status_code=422)
            if status != 200 or not isinstance(result, dict) or result.get("data") != {"valid": True}:
                raise ServiceHandleException("model_validation_unavailable", "AI 助手模型校验服务不可用", status_code=503)

        return AgentModelConfigService(enterprise_id, validate_connection=validate)


class AgentModelProvidersView(AgentModelAdminView):
    http_method_names = ["get", "post", "options"]

    def get(self, request, eid):
        denied = self._ensure_enterprise_admin(eid)
        return denied if denied is not None else success(AgentModelConfigService(eid).list_providers())

    def post(self, request, eid):
        denied = self._ensure_enterprise_admin(eid)
        return denied if denied is not None else success(self.service(request, eid).save_provider(request.data))


class AgentModelProviderView(AgentModelAdminView):
    http_method_names = ["put", "delete", "options"]

    def put(self, request, eid, connection_id):
        denied = self._ensure_enterprise_admin(eid)
        return denied if denied is not None else success(self.service(request, eid).save_provider(request.data, connection_id))

    def delete(self, request, eid, connection_id):
        denied = self._ensure_enterprise_admin(eid)
        if denied is not None:
            return denied
        try:
            revision = int(request.query_params.get("expected_revision", ""))
        except ValueError:
            return invalid_revision()
        AgentModelConfigService(eid).delete_provider(connection_id, revision)
        return success({})


class AgentModelDefaultsView(AgentModelAdminView):
    http_method_names = ["get", "put", "options"]

    def get(self, request, eid):
        denied = self._ensure_enterprise_admin(eid)
        return denied if denied is not None else success(AgentModelConfigService(eid).defaults())

    def put(self, request, eid):
        denied = self._ensure_enterprise_admin(eid)
        if denied is not None:
            return denied
        if not isinstance(request.data, dict) or "selection" not in request.data:
            return Response(general_message(400, "invalid_selection", "请选择默认模型"), status=400)
        return success(self.service(request, eid).set_default(request.data["selection"], request.data.get("expected_revision")))


class AgentModelRuntimeView(APIView):
    authentication_classes = (EnterpriseBoundAgentRuntimeAuthentication,)
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        connection_id = request.query_params.get("connection_id")
        revision_text = request.query_params.get("revision")
        if (connection_id is None) != (revision_text is None):
            return invalid_revision()
        revision = None
        if connection_id is not None:
            if not CONNECTION_ID.fullmatch(connection_id) or not revision_text.isascii() or not revision_text.isdecimal():
                return invalid_revision()
            if len(revision_text) > 12 or int(revision_text) <= 0:
                return invalid_revision()
            revision = int(revision_text)
        try:
            response = success(AgentModelConfigService(request.audit_enterprise_id).runtime(connection_id, revision))
        except ServiceHandleException as exc:
            response = Response(general_message(exc.error_code, exc.msg, exc.msg_show), status=exc.status_code)
        response["Cache-Control"] = "no-store"
        return response

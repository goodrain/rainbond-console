from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.response import Response

from console.repositories.team_repo import team_repo
from console.services.agent_scope import application_scope, find_application_component
from console.views.base import ApplicationView
from www.utils.return_message import general_message


class AgentApplicationScopeView(ApplicationView):
    """Use the existing team/app permission boundary with DB-only scope lookup."""

    def get(self, request, *args, **kwargs):
        if self.tenant.enterprise_id != self.user.enterprise_id:
            raise PermissionDenied("应用不属于当前企业")
        if not team_repo.get_team_region_by_name(self.tenant.tenant_id, self.region_name):
            raise NotFound("团队集群不可用")
        reference = request.GET.get("component_id")
        component = None
        if reference:
            if len(reference) > 128:
                raise NotFound("组件不存在")
            component = find_application_component(self.tenant.tenant_id, self.region_name, self.app.ID, reference)
            if component is None:
                raise NotFound("组件不存在")
        scope = application_scope(self.tenant, self.region_name, self.app, component)
        return Response(general_message(200, "success", "查询成功", bean=scope))

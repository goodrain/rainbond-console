# -*- coding: utf-8 -*-
"""Read-only component build status and on-demand failure diagnosis view."""
from typing import Any

from rest_framework.request import Request
from rest_framework.response import Response

from console.services.build_feedback import (
    BuildFeedbackError,
    component_build_feedback_service,
    evaluate_build_preflight,
)
from console.utils.cache_decorators import never_cache
from console.views.app_config.base import AppBaseView
from www.utils.return_message import general_message


def parse_diagnose_flag(raw_value: Any) -> bool:
    if raw_value is None:
        return False
    text = str(raw_value).strip().lower()
    if text in ("", "0", "false"):
        return False
    if text in ("1", "true"):
        return True
    raise BuildFeedbackError(400, "invalid diagnose parameter", "diagnose 参数仅支持 0 或 1")


class ComponentBuildDetailView(AppBaseView):
    @never_cache
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        event_id = kwargs.get("event_id", "")
        try:
            diagnose = parse_diagnose_flag(request.GET.get("diagnose"))
            bean = component_build_feedback_service.get_build_detail(
                user=self.user,
                tenant=self.tenant,
                service=self.service,
                event_id=event_id,
                diagnose=diagnose,
                can_manage_registry=bool(getattr(self, "is_enterprise_admin", False)),
            )
            result = general_message(200, "success", "查询成功", bean=bean)
            return Response(result, status=200)
        except BuildFeedbackError as exc:
            result = general_message(exc.status_code, exc.msg, exc.msg_show)
            return Response(result, status=exc.status_code)


class ComponentBuildPreflightView(AppBaseView):
    @never_cache
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        bean = evaluate_build_preflight(self.service)
        result = general_message(200, "success", "查询成功", bean=bean)
        return Response(result, status=200)

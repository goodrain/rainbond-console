# -*- coding: utf-8 -*-
from typing import Any

from rest_framework.request import Request
from rest_framework.response import Response

from console.services.user_deletion import user_deletion_service
from console.views.base import EnterpriseAdminView
from www.utils.return_message import general_message


class UserDeletionPreviewView(EnterpriseAdminView):
    def get(self, request: Request, enterprise_id: str, user_id: str, *args: Any, **kwargs: Any) -> Response:
        preview = user_deletion_service.preview(enterprise_id, user_id, self.user)
        return Response(general_message(200, "success", "获取用户交接信息成功", bean=preview), status=200)


class UserDeletionCandidatesView(EnterpriseAdminView):
    def get(self, request: Request, enterprise_id: str, user_id: str, *args: Any, **kwargs: Any) -> Response:
        candidates = user_deletion_service.candidates(enterprise_id,
                                                      user_id,
                                                      self.user,
                                                      query=request.GET.get("query", ""),
                                                      page=request.GET.get("page", 1),
                                                      page_size=request.GET.get("page_size", 20))
        return Response(general_message(200, "success", "获取团队接收人成功", **candidates), status=200)

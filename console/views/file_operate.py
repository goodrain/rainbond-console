# -*- coding: utf-8 -*-
import logging
import re
from typing import Any

from django.http import HttpResponseBase, HttpResponseNotFound
from django.core.exceptions import ObjectDoesNotExist
from rest_framework.exceptions import NotAuthenticated, PermissionDenied
from rest_framework.request import Request

from console.repositories.tenant_region_repo import tenant_region_repo
from console.utils.realtime_proxy import proxy_http_request
from console.views.app_config.base import AppBaseView

logger = logging.getLogger("default")


class ComponentFileAccessView(AppBaseView):
    """Authorize file access using the component resolved from the URL."""
    def check_perms(self, request: Request, *args: Any, **kwargs: Any) -> None:
        super().check_perms(request, *args, **kwargs)
        if not self.is_team_owner and not self.is_enterprise_admin:
            self.has_perms([300018])

    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        # Explicit credentials prevent cookie-only cross-site file writes.
        if not request.META.get("HTTP_AUTHORIZATION"):
            raise NotAuthenticated()
        self.perform_authentication(request)
        self.check_permissions(request)
        super().initial(request, *args, **kwargs)
        if self.tenant.enterprise_id != self.user.enterprise_id:
            raise PermissionDenied()
        if self.service.service_region != self.region_name:
            raise PermissionDenied()


class FileOperateProxyView(ComponentFileAccessView):
    # TenantHeaderView probes request.data during setup. No parser is selected,
    # so that probe cannot consume or rewrite the raw multipart upload stream.
    parser_classes = ()
    http_method_names = ["get", "post"]

    def _proxy(self, request: Request, proxy_path: str) -> HttpResponseBase:
        read_operation = proxy_path == "v2/file-operate/list" or re.fullmatch(r"v2/file-operate/download/[^/]+", proxy_path)
        write_operation = proxy_path in (
            "v2/file-operate/upload", "v2/file-operate/mkdir", "v2/file-operate/archive", "v2/file-operate/delete")
        allowed = (request.method == "GET" and read_operation) or (request.method == "POST" and write_operation)
        if not allowed:
            return HttpResponseNotFound()
        try:
            tenant_region = tenant_region_repo.get_by_tenant_id_and_region_name(self.tenant.tenant_id,
                                                                                self.service.service_region)
        except ObjectDoesNotExist:
            return HttpResponseNotFound()
        if not tenant_region.region_tenant_id:
            raise PermissionDenied()
        logger.info("component file operation: user_id=%s tenant_id=%s service_id=%s method=%s operation=%s",
                    self.user.user_id, self.tenant.tenant_id, self.service.service_id, request.method, proxy_path)
        return proxy_http_request(
            request._request,
            self.service.service_region,
            proxy_path,
            file_scope=(tenant_region.region_tenant_id, self.service.service_id),
            file_actor=self.user.user_id,
        )

    def get(self, request: Request, *args: Any, **kwargs: Any) -> HttpResponseBase:
        return self._proxy(request, kwargs.get("proxy_path", ""))

    def post(self, request: Request, *args: Any, **kwargs: Any) -> HttpResponseBase:
        return self._proxy(request, kwargs.get("proxy_path", ""))
